#!/usr/bin/env python3
"""
ISS water / urine telemetry — Waveshare 2.13" V2 e-ink display driver.
Fetches Lightstreamer data on a configurable interval and renders to the EPD.
"""

import logging
import os
import time
from datetime import datetime, timezone
from typing import Any

from dotenv import load_dotenv

from telemetry_labels import format_upa_processor_state
from display_renderer import EinkRenderer

load_dotenv("config.env")

logging.basicConfig(
    level=getattr(logging, os.getenv("LOG_LEVEL", "INFO")),
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("iss_display.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

print(
    r"""
         ____________    _______   ____
   ___  /  _/ __/ __/___/ ___/ /  /  _/
  / _ \_/ /_\ \_\ \/___/ /__/ /___/ /
 / .__/___/___/___/    \___/____/___/  V.4.0 (E-INK)
/_/                                    """
)


# Lightstreamer item name -> (label, "float" | "text")
NODE_SPECS: dict[str, tuple[str, str]] = {
    "NODE3000005": ("URINE TANK",       "float"),
    "NODE3000004": ("UPA STATE",        "text"),
    "NODE3000008": ("WASTE WATER",      "float"),
    "NODE3000009": ("CLEAN WATER",      "float"),
}

NODE_IDS = list(NODE_SPECS.keys())


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def utc_now_display() -> str:
    return datetime.now(timezone.utc).strftime("%m/%d %H:%MZ")


def _parse_node_value(
    node_id: str, raw: str | None
) -> tuple[float | None, str | None]:
    if raw is None:
        return None, None
    kind = NODE_SPECS[node_id][1]
    if kind == "text":
        text = str(raw).strip()
        if not text:
            return None, None
        if node_id == "NODE3000004":
            text = format_upa_processor_state(text) or text
        return None, text
    try:
        return float(raw), None
    except ValueError:
        logger.warning("Expected numeric value for %s, got %r", node_id, raw)
        return None, None


def _item_name_from_update(update: Any) -> str | None:
    if isinstance(update, dict):
        return (
            update.get("itemName")
            or update.get("key")
            or update.get("name")
            or update.get("item")
        )
    try:
        return update.getItemName()
    except Exception:
        return None


class ISSDisplayMonitor:
    def __init__(self):
        self.update_interval = int(os.getenv("UPDATE_INTERVAL_MINUTES", "85"))
        self.sample_wait_seconds = int(os.getenv("SAMPLE_WAIT_SECONDS", "45"))
        self.last_sample_time: datetime | None = None
        self.last_data: dict[str, Any] = {}

        self.renderer = EinkRenderer()

        logger.info("ISS e-ink display monitor initialized")
        logger.info("Update interval: %s minutes", self.update_interval)

    def _should_sample(self) -> bool:
        if self.last_sample_time is None:
            return True
        elapsed = (datetime.now() - self.last_sample_time).total_seconds()
        return elapsed > (self.update_interval * 60)

    def _get_real_iss_data(self) -> dict[str, tuple[float | None, str | None]]:
        """Fetch latest snapshot for all NODE_* items via Lightstreamer."""
        try:
            from lightstreamer.client import LightstreamerClient, Subscription

            latest: dict[str, tuple[float | None, str | None]] = {
                nid: (None, None) for nid in NODE_IDS
            }

            class SubListener:
                def __init__(self):
                    self.connected = False

                def onStatusChange(self, status):
                    logger.info("LS status: %s", status)
                    if status.startswith("CONNECTED:"):
                        self.connected = True
                    elif status == "DISCONNECTED":
                        self.connected = False

                def onServerError(self, code, message):
                    logger.error("LS server error: %s - %s", code, message)

                def onItemUpdate(self, update):
                    try:
                        item_name = _item_name_from_update(update)
                        raw_value: str | None = None
                        timestamp = None
                        status = None

                        if isinstance(update, dict):
                            raw_value = update.get("Value")
                            timestamp = update.get("TimeStamp")
                            status = update.get("Status.Class")
                            if item_name is None:
                                return
                        else:
                            raw_value = update.getValue("Value")
                            timestamp = update.getValue("TimeStamp")
                            status = update.getValue("Status.Class")

                        if item_name is None or item_name not in NODE_SPECS:
                            return

                        vf, vt = _parse_node_value(item_name, raw_value)
                        if vf is not None or vt is not None:
                            latest[item_name] = (vf, vt)
                            logger.info(
                                "%s -> float=%s text=%r @ %s",
                                item_name, vf, vt, timestamp,
                            )
                        if status is not None and status != "24":
                            logger.warning("%s non-default Status.Class: %s", item_name, status)

                    except Exception as e:
                        logger.error("Error processing update: %s", e, exc_info=True)

                def onSubscription(self):
                    logger.info("Subscription established")

                def onSubscriptionError(self, code, message):
                    logger.error("Subscription error: %s - %s", code, message)

            listener = SubListener()
            client = LightstreamerClient("https://push.lightstreamer.com", "ISSLIVE")
            client.addListener(listener)

            subscription = Subscription(
                mode="MERGE",
                items=NODE_IDS,
                fields=["Value", "TimeStamp", "Status.Class"],
            )
            subscription.setRequestedSnapshot("yes")
            subscription.addListener(listener)

            logger.info("Connecting to Lightstreamer...")
            client.connect()

            for _ in range(30):
                if listener.connected:
                    client.subscribe(subscription)
                    logger.info("Connected — waiting for data...")
                    break
                time.sleep(1)

            deadline = time.monotonic() + self.sample_wait_seconds
            while time.monotonic() < deadline:
                if all(v != (None, None) for v in latest.values()):
                    break
                time.sleep(0.2)

            client.disconnect()

            received = [k for k, v in latest.items() if v != (None, None)]
            if not received:
                logger.warning("No ISS telemetry received for any node")
            else:
                missing = [k for k in NODE_IDS if k not in received]
                if missing:
                    logger.warning("Missing nodes after wait: %s", missing)

            return latest

        except Exception as e:
            logger.error("Failed to get ISS data: %s", e)
            return {nid: (None, None) for nid in NODE_IDS}

    def _build_display_data(
        self, latest: dict[str, tuple[float | None, str | None]]
    ) -> dict[str, str]:
        """Convert raw telemetry to display-ready strings."""
        out: dict[str, str] = {}
        for node_id, (vf, vt) in latest.items():
            label = NODE_SPECS[node_id][0]
            kind = NODE_SPECS[node_id][1]
            if kind == "float":
                out[label] = f"{vf:.1f}%" if vf is not None else "N/A"
            else:
                out[label] = vt if vt is not None else "N/A"
        return out

    def start_monitoring(self) -> None:
        # Show boot splash immediately
        self.renderer.show_boot_screen()
        time.sleep(2)

        try:
            logger.info("Monitoring started — Ctrl+C to stop")
            while True:
                if self._should_sample():
                    logger.info("Fetching ISS telemetry...")
                    self.renderer.show_fetching_screen()

                    latest = self._get_real_iss_data()
                    self.last_sample_time = datetime.now()

                    display_data = self._build_display_data(latest)
                    timestamp = utc_now_display()

                    logger.info("Rendering to e-ink display...")
                    self.renderer.render_telemetry(display_data, timestamp)

                    logger.info(
                        "Display updated. Next sample in %s min...",
                        self.update_interval,
                    )
                    time.sleep(self.update_interval * 60)
                else:
                    time.sleep(30)

        except KeyboardInterrupt:
            logger.info("Shutting down...")
            self.renderer.show_goodbye_screen()
            self.renderer.sleep()
        except Exception as e:
            logger.error("Monitoring failed: %s", e)
            self.renderer.show_error_screen(str(e))
            raise


def main() -> None:
    print("ISS telemetry — Waveshare 2.13\" V2 e-ink display")
    print("=" * 50)
    monitor = ISSDisplayMonitor()
    monitor.start_monitoring()


if __name__ == "__main__":
    main()
