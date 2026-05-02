# ISS PISS TRACKER — E-Ink Edition

Displays live ISS water/urine telemetry on a **Waveshare 2.13" V4** e-ink
display connected to a Raspberry Pi Zero.

```
┌──────────────────────────────────────────────┐
│ * ISS PISS TRACKER              04/28 14:30Z │
├──────────────────────────────────────────────┤
│ URINE TANK    ██████████░░░░  72.4%          │
│ WASTE WATER   ████████░░░░░░  54.1%          │
│ CLEAN WATER   █████████░░░░░  68.9%          │
├──────────────────────────────────────────────┤
│ UPA STATE:  PROCESSING                       │
│ LIVE  ISS telemetry / Lightstreamer          │
└──────────────────────────────────────────────┘
```

---

## Hardware

| Part | Notes |
|------|-------|
| Raspberry Pi Zero W / 2W | Any Pi with SPI works |
| Waveshare 2.13" e-Paper HAT (V4) | 250×122, partial refresh |

**GPIO wiring** (HAT plugs directly into 40-pin header — nothing to wire):

| EPD pin | Pi GPIO (BCM) |
|---------|---------------|
| VCC     | 3.3V          |
| GND     | GND           |
| DIN     | MOSI (GPIO10) |
| CLK     | SCLK (GPIO11) |
| CS      | CE0  (GPIO8)  |
| DC      | GPIO25        |
| RST     | GPIO17        |
| BUSY    | GPIO24        |

---

## Software Setup

### 1. Enable SPI on the Pi

```bash
sudo raspi-config
# Interface Options -> SPI -> Enable
sudo reboot
```

### 2. Clone this project

```bash
git clone <your-repo> ~/iss-eink
cd ~/iss-eink
```

### 3. Get the Waveshare library

The Waveshare repo is large — use wget to grab only the two files needed:

```bash
mkdir -p ~/iss-eink/waveshare_epd

BASE="https://raw.githubusercontent.com/waveshare/e-Paper/master/RaspberryPi_JetsonNano/python/lib/waveshare_epd"
wget -P ~/iss-eink/waveshare_epd $BASE/epd2in13_V4.py
wget -P ~/iss-eink/waveshare_epd $BASE/epdconfig.py
touch ~/iss-eink/waveshare_epd/__init__.py
```

Then replace `epdconfig.py` with the included one — the stock Waveshare version uses
`gpiozero` which has edge-detection bugs on kernel 6.x. The included `epdconfig.py`
uses `lgpio` directly and works correctly on Pi Zero W with kernel 6.12+.

### 4. Install Python dependencies

```bash
sudo apt update
sudo apt install -y python3-venv fonts-dejavu-core
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 5. Configure

```bash
cp config.env.example config.env  # or edit config.env directly
```

Key settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `UPDATE_INTERVAL_MINUTES` | `85` | How often to poll telemetry |
| `SAMPLE_WAIT_SECONDS` | `45` | Timeout waiting for all nodes |
| `MOCK_DISPLAY` | `false` | `true` = save PNG, no hardware needed |
| `LOG_LEVEL` | `INFO` | DEBUG for verbose output |

### 6. Test without hardware (any machine)

```bash
MOCK_DISPLAY=true python preview.py
# Generates preview_boot.png, preview_telemetry.png, etc.
```

### 7. Run

```bash
source venv/bin/activate
python iss_display.py
```

---

## Auto-start on boot (systemd)

```bash
# Edit the service file to confirm your username and path
nano iss-display.service

sudo cp iss-display.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable iss-display
sudo systemctl start iss-display

# Check logs
journalctl -u iss-display -f
```

---

## Display refresh behaviour

The first telemetry frame does a full refresh and seeds both display RAM buffers.
All subsequent updates use partial refresh — only changed pixels redraw with no
black flash. Every 20 cycles a full refresh runs automatically to clear any
ghosting buildup.

---

## Notes on epdconfig.py

The stock Waveshare `epdconfig.py` uses `gpiozero.Button` for the BUSY pin which
triggers edge-detection errors on Linux kernel 6.x (Pi Zero W ships with 6.12+).
The included replacement uses `lgpio` directly:

```bash
pip install lgpio
```

If you ever re-download `epdconfig.py` from Waveshare, replace it again with the
included version.

---

## Files

```
iss-eink/
├── iss_display.py        Main entry point (telemetry fetch loop)
├── display_renderer.py   PIL rendering + EPD abstraction
├── telemetry_labels.py   UPA state code -> text mapping
├── epdconfig.py          Replacement GPIO driver (lgpio, kernel 6.x compatible)
├── config.env            Runtime config
├── requirements.txt      Python deps
├── iss-display.service   systemd unit
└── waveshare_epd/        Waveshare library (epd2in13_V4.py + epdconfig.py)
```
