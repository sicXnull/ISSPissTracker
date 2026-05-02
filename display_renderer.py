"""
display_renderer.py — Waveshare 2.13" V2 e-ink rendering layer.

Display specs:
  Resolution : 250 x 122 pixels (landscape)
  Colors     : Black + White (1-bit)
  Partial    : Yes (fast 0.3s update, limited area)
  Full       : ~2s full refresh

Layout (landscape 250w × 122h):
  ┌──────────────────────────────────────────────┐
  │  ★ ISS PISS TRACKER           12/25 14:30Z  │  ← header  (h=18)
  ├──────────────────────────────────────────────┤
  │  URINE TANK          █████████░░  72.4%      │  ← row 1   (h=23)
  │  WASTE WATER         ██████░░░░░  54.1%      │  ← row 2   (h=23)
  │  CLEAN WATER         ████████░░░  68.9%      │  ← row 3   (h=23)
  ├──────────────────────────────────────────────┤
  │  UPA STATE:  PROCESSING                      │  ← status  (h=18)
  │  ● LIVE  ISS telemetry via Lightstreamer     │  ← footer  (h=17)
  └──────────────────────────────────────────────┘

On Pi Zero without display hardware (or when MOCK_DISPLAY=true in config.env),
the renderer falls back to a MockEPD that saves PNG previews to ./preview.png.
"""

import os
import logging
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

# ── Display constants ──────────────────────────────────────────────────────────
EPD_WIDTH  = 250
EPD_HEIGHT = 122

# Black-on-white (Waveshare convention: 0=black, 255=white for PIL)
BLACK = 0
WHITE = 255

# Layout geometry
HEADER_H   = 18
ROW_H      = 23
STATUS_H   = 18
FOOTER_H   = 17
PADDING_X  = 4
BAR_START  = 110   # x-start of progress bar
BAR_END    = 200   # x-end of progress bar
BAR_W      = BAR_END - BAR_START
BAR_H      = 10
PCT_X      = BAR_END + 4


def _load_fonts() -> dict[str, ImageFont.FreeTypeFont | ImageFont.ImageFont]:
    """
    Try to load a monospace TTF; fall back to PIL's built-in bitmap font.
    To get a nicer font on the Pi:
        sudo apt install fonts-dejavu-core
    Or copy any .ttf into the project directory.
    """
    fonts: dict[str, Any] = {}
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
        # Local fallback — drop any .ttf next to this script
        str(Path(__file__).parent / "font.ttf"),
    ]

    def try_ttf(size: int) -> ImageFont.FreeTypeFont | None:
        for path in candidates:
            if Path(path).exists():
                try:
                    return ImageFont.truetype(path, size)
                except Exception:
                    continue
        return None

    fonts["header"]  = try_ttf(11) or ImageFont.load_default()
    fonts["label"]   = try_ttf(10) or ImageFont.load_default()
    fonts["value"]   = try_ttf(10) or ImageFont.load_default()
    fonts["small"]   = try_ttf(9)  or ImageFont.load_default()
    fonts["title"]   = try_ttf(12) or ImageFont.load_default()

    return fonts


def _draw_bar(draw: ImageDraw.Draw, x: int, y: int, pct: float) -> None:
    """Draw a filled progress bar at (x, y)."""
    pct = max(0.0, min(100.0, pct))
    # Outer border
    draw.rectangle([x, y, x + BAR_W, y + BAR_H], outline=BLACK, fill=WHITE)
    # Fill
    fill_w = int(BAR_W * pct / 100)
    if fill_w > 2:
        draw.rectangle([x + 1, y + 1, x + fill_w - 1, y + BAR_H - 1], fill=BLACK)


def _make_base_image() -> tuple[Image.Image, ImageDraw.Draw]:
    # Mode "1" = 1-bit black/white — required by Waveshare getbuffer().
    # Draw on a grayscale canvas first (anti-aliasing works better),
    # then convert to "1" at display time in _display().
    img = Image.new("L", (EPD_WIDTH, EPD_HEIGHT), WHITE)
    draw = ImageDraw.Draw(img)
    return img, draw


def _to_1bit(img: Image.Image) -> Image.Image:
    """Convert grayscale PIL image to 1-bit for Waveshare getbuffer()."""
    return img.convert("1")


def _build_telemetry_image(
    data: dict[str, str],
    timestamp: str,
    fonts: dict,
) -> Image.Image:
    """
    Render the main telemetry screen.

    Expected keys in data:
        "URINE TANK"   -> "72.4%"  or "N/A"
        "WASTE WATER"  -> "54.1%"  or "N/A"
        "CLEAN WATER"  -> "68.9%"  or "N/A"
        "UPA STATE"    -> "PROCESSING" etc.
    """
    img, draw = _make_base_image()

    # ── Header bar ────────────────────────────────────────────────────────────
    draw.rectangle([0, 0, EPD_WIDTH, HEADER_H], fill=BLACK)
    draw.text((PADDING_X, 2), "* ISS PISS TRACKER", font=fonts["title"], fill=WHITE)
    # Timestamp right-aligned
    ts_w = draw.textlength(timestamp, font=fonts["small"])
    draw.text((EPD_WIDTH - ts_w - PADDING_X, 3), timestamp, font=fonts["small"], fill=WHITE)

    # ── Divider ───────────────────────────────────────────────────────────────
    y = HEADER_H + 1
    draw.line([0, y, EPD_WIDTH, y], fill=BLACK, width=1)

    # ── Percentage rows ───────────────────────────────────────────────────────
    pct_keys = ["URINE TANK", "WASTE WATER", "CLEAN WATER"]
    for i, key in enumerate(pct_keys):
        row_y = HEADER_H + 2 + i * ROW_H
        val_str = data.get(key, "N/A")

        # Label
        draw.text((PADDING_X, row_y + 6), key, font=fonts["label"], fill=BLACK)

        # Progress bar + percentage
        try:
            pct = float(val_str.rstrip("%"))
            bar_y = row_y + (ROW_H - BAR_H) // 2
            _draw_bar(draw, BAR_START, bar_y, pct)
            draw.text((PCT_X, row_y + 5), val_str, font=fonts["value"], fill=BLACK)
        except ValueError:
            draw.text((BAR_START, row_y + 5), val_str, font=fonts["value"], fill=BLACK)

    # ── Divider before status ─────────────────────────────────────────────────
    status_divider_y = HEADER_H + 2 + len(pct_keys) * ROW_H
    draw.line([0, status_divider_y, EPD_WIDTH, status_divider_y], fill=BLACK, width=1)

    # ── UPA State row ─────────────────────────────────────────────────────────
    state_y = status_divider_y + 2
    state_val = data.get("UPA STATE", "N/A")
    draw.text((PADDING_X, state_y + 1), "UPA STATE:", font=fonts["label"], fill=BLACK)
    draw.text((74, state_y + 1), state_val, font=fonts["value"], fill=BLACK)

    # ── Footer ────────────────────────────────────────────────────────────────
    footer_y = EPD_HEIGHT - FOOTER_H
    draw.line([0, footer_y, EPD_WIDTH, footer_y], fill=BLACK, width=1)
    draw.text(
        (PADDING_X, footer_y + 2),
        "LIVE  ISS telemetry / Lightstreamer",
        font=fonts["small"],
        fill=BLACK,
    )

    return img


def _build_boot_image(fonts: dict) -> Image.Image:
    img, draw = _make_base_image()
    draw.rectangle([0, 0, EPD_WIDTH, EPD_HEIGHT], fill=BLACK)
    draw.text((20, 20), "* ISS PISS TRACKER", font=fonts["title"], fill=WHITE)
    draw.text((20, 40), "  V.4.0  E-INK EDITION", font=fonts["label"], fill=WHITE)
    draw.text((20, 60), "  Initializing...", font=fonts["small"], fill=WHITE)
    draw.text((20, 80), "  Node 3 / Tranquility", font=fonts["small"], fill=WHITE)
    draw.text((20, 100), "  UPA Telemetry Monitor", font=fonts["small"], fill=WHITE)
    return img


def _build_fetching_image(fonts: dict) -> Image.Image:
    img, draw = _make_base_image()
    draw.rectangle([0, 0, EPD_WIDTH, HEADER_H], fill=BLACK)
    draw.text((PADDING_X, 2), "* ISS PISS TRACKER", font=fonts["title"], fill=WHITE)
    draw.text((30, 40), "Fetching telemetry...", font=fonts["label"], fill=BLACK)
    draw.text((30, 60), "Connecting to", font=fonts["small"], fill=BLACK)
    draw.text((30, 72), "Lightstreamer / ISSLIVE", font=fonts["small"], fill=BLACK)
    # Spinner dots
    draw.text((30, 90), "o  o  o  o  o", font=fonts["small"], fill=BLACK)
    return img


def _build_error_image(message: str, fonts: dict) -> Image.Image:
    img, draw = _make_base_image()
    draw.rectangle([0, 0, EPD_WIDTH, HEADER_H], fill=BLACK)
    draw.text((PADDING_X, 2), "* ERROR", font=fonts["title"], fill=WHITE)
    draw.text((PADDING_X, HEADER_H + 4), "Telemetry fetch failed:", font=fonts["label"], fill=BLACK)
    # Word-wrap the error message crudely at ~35 chars
    words = message.split()
    line, lines = "", []
    for w in words:
        if len(line) + len(w) + 1 < 35:
            line += ("" if not line else " ") + w
        else:
            lines.append(line)
            line = w
    if line:
        lines.append(line)
    for i, l in enumerate(lines[:3]):
        draw.text((PADDING_X, HEADER_H + 18 + i * 14), l, font=fonts["small"], fill=BLACK)
    draw.text((PADDING_X, EPD_HEIGHT - 14), "Will retry next cycle.", font=fonts["small"], fill=BLACK)
    return img


def _build_goodbye_image(fonts: dict) -> Image.Image:
    img, draw = _make_base_image()
    draw.rectangle([0, 0, EPD_WIDTH, EPD_HEIGHT], fill=BLACK)
    draw.text((40, 40), "PISS TRACKER", font=fonts["title"], fill=WHITE)
    draw.text((60, 60), "offline.", font=fonts["label"], fill=WHITE)
    return img


# ── EPD backend (real or mock) ─────────────────────────────────────────────────

class MockEPD:
    """Saves images to ./preview.png — useful for development on non-Pi hardware."""
    width  = EPD_WIDTH
    height = EPD_HEIGHT

    def __init__(self):
        self._last_image: Image.Image | None = None

    def init(self):
        logger.info("[MockEPD] init()")

    def init_fast(self):
        logger.info("[MockEPD] init_fast()")

    def display(self, buf):
        logger.info("[MockEPD] display() — saving preview.png")
        if self._last_image is not None:
            self._last_image.save("preview.png")

    def displayPartial(self, buf):
        logger.info("[MockEPD] displayPartial() — saving preview.png")
        if self._last_image is not None:
            self._last_image.save("preview.png")

    def getbuffer(self, image: Image.Image):
        # Stash the image so display() can save it without re-parsing the buffer
        self._last_image = image.convert("RGB")
        return []  # buf is unused by MockEPD

    def sleep(self):
        logger.info("[MockEPD] sleep()")

    def Clear(self, color=0xFF):
        logger.info("[MockEPD] Clear()")


def _make_epd() -> Any:
    """Return a real EPD object or MockEPD depending on environment."""
    mock = os.getenv("MOCK_DISPLAY", "false").lower() in ("1", "true", "yes")
    if mock:
        logger.info("MOCK_DISPLAY=true — using MockEPD (no hardware needed)")
        return MockEPD()

    try:
        from waveshare_epd import epd2in13_V4
        epd = epd2in13_V4.EPD()
        logger.info("Waveshare 2.13\" V4 EPD loaded")
        return epd
    except ImportError as e:
        logger.warning("waveshare_epd import failed (%s) — falling back to MockEPD", e)
        return MockEPD()
    except Exception as e:
        logger.warning("EPD init failed (%s) — falling back to MockEPD", e)
        return MockEPD()


class EinkRenderer:
    """High-level renderer: owns the EPD instance and PIL font cache."""

    def __init__(self):
        self.epd = _make_epd()
        self.fonts = _load_fonts()
        self._initialized = False
        logger.info("EinkRenderer ready")

    def _ensure_init(self, fast: bool = False) -> None:
        if not self._initialized:
            try:
                if fast and hasattr(self.epd, "PART_UPDATE"):
                    self.epd.init(self.epd.PART_UPDATE)
                elif hasattr(self.epd, "FULL_UPDATE"):
                    self.epd.init(self.epd.FULL_UPDATE)
                elif fast and hasattr(self.epd, "init_fast"):
                    self.epd.init_fast()
                else:
                    self.epd.init()
            except TypeError:
                # Some builds don't accept arguments — fall back
                self.epd.init()
            self._initialized = True

    def _display(self, img: Image.Image, partial: bool = False) -> None:
        """Convert PIL image to EPD buffer and push to display."""
        # Waveshare getbuffer() requires a "1"-mode (1-bit) image.
        buf = self.epd.getbuffer(_to_1bit(img))
        if partial and hasattr(self.epd, "displayPartial"):
            self.epd.displayPartial(buf)
        else:
            self.epd.display(buf)

    # ── Public screen methods ──────────────────────────────────────────────────

    def render_telemetry(self, data: dict[str, str], timestamp: str) -> None:
        logger.info("Rendering telemetry: %s", data)
        # V2 requires re-init with FULL_UPDATE before each full refresh
        self._initialized = False
        self._ensure_init(fast=False)
        img = _build_telemetry_image(data, timestamp, self.fonts)
        self._display(img)

    def show_boot_screen(self) -> None:
        logger.info("Showing boot screen")
        self._initialized = False
        self._ensure_init()
        self.epd.Clear(0xFF)
        img = _build_boot_image(self.fonts)
        self._display(img)

    def show_fetching_screen(self) -> None:
        logger.info("Showing fetching screen")
        self._ensure_init(fast=True)
        img = _build_fetching_image(self.fonts)
        self._display(img, partial=True)

    def render_telemetry(self, data: dict[str, str], timestamp: str) -> None:
        logger.info("Rendering telemetry: %s", data)
        self._ensure_init()
        img = _build_telemetry_image(data, timestamp, self.fonts)
        self._display(img)

    def show_error_screen(self, message: str) -> None:
        logger.warning("Showing error screen: %s", message)
        self._ensure_init()
        img = _build_error_image(message, self.fonts)
        self._display(img)

    def show_goodbye_screen(self) -> None:
        logger.info("Showing goodbye screen")
        self._ensure_init()
        img = _build_goodbye_image(self.fonts)
        self._display(img)

    def sleep(self) -> None:
        """Put EPD into low-power sleep mode."""
        self.epd.sleep()
        self._initialized = False
        logger.info("EPD sleeping")