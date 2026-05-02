#!/usr/bin/env python3
"""
preview.py — renders a fake telemetry frame to preview.png so you can
check the layout on your dev machine before deploying to the Pi.

Usage:
    MOCK_DISPLAY=true python preview.py
    # or just:
    python preview.py   (MOCK_DISPLAY is forced true here)
"""

import os
os.environ["MOCK_DISPLAY"] = "true"

from display_renderer import EinkRenderer

FAKE_DATA = {
    "URINE TANK":  "72.4%",
    "WASTE WATER": "54.1%",
    "CLEAN WATER": "68.9%",
    "UPA STATE":   "PROCESSING",
}

FAKE_TIMESTAMP = "04/28 14:30Z"

if __name__ == "__main__":
    renderer = EinkRenderer()

    print("Rendering boot screen -> preview_boot.png")
    renderer.show_boot_screen()
    import shutil; shutil.copy("preview.png", "preview_boot.png")

    print("Rendering telemetry screen -> preview_telemetry.png")
    renderer.render_telemetry(FAKE_DATA, FAKE_TIMESTAMP)
    shutil.copy("preview.png", "preview_telemetry.png")

    print("Rendering fetch screen -> preview_fetch.png")
    renderer.show_fetching_screen()
    shutil.copy("preview.png", "preview_fetch.png")

    print("Rendering error screen -> preview_error.png")
    renderer.show_error_screen("Connection timed out after 45s waiting for Lightstreamer")
    shutil.copy("preview.png", "preview_error.png")

    print("\nDone! Check preview_*.png files.")
