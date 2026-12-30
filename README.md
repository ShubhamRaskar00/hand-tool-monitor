# Hand Tool Monitor

Raspberry Pi kiosk that shows live PZEM-004T V3.0 readings and plays images or
videos from 5 push buttons. Starts automatically on boot.

## Features
- Voltage, current, power, energy (Wh), frequency and power factor
- Current card flashes red above 10 A
- Shows the first 4 media files at startup, then the sensor screen

## Hardware
- Raspberry Pi with a display
- PZEM-004T V3.0 with a USB-to-TTL adapter (`/dev/ttyUSB0`)
- 5 push buttons
- Optional: HY-M158 (PC817) optocoupler board

PZEM TX goes to adapter RX, and PZEM RX to adapter TX. The PZEM's AC side must
be powered.

## Buttons (3.3V trigger)

| GPIO (BCM) | Physical pin | Action |
|---|---|---|
| 17 | 11 | Media 1 |
| 22 | 15 | Media 2 |
| 27 | 13 | Sensor screen |
| 23 | 16 | Media 3 |
| 24 | 18 | Media 4 |

**Buttons wired directly:** connect each button between its GPIO pin and 3.3V
(pin 1). Never use 5V on a GPIO pin.

**Through the HY-M158 board:**

| Side | Connection |
|---|---|
| Input | Separate adapter + through each button to IN1-IN5 |
| Input | Adapter - to input G of channels 1-5 |
| Output | V1-V5 to Pi 3.3V |
| Output | Output G of channels 1-5 to GPIO 17, 22, 27, 23, 24 |
| Jumpers | Remove them |

## Installation

### Option 1: Online (from GitHub)
Connect the Pi to the internet, open a terminal and run:

```bash
sudo apt update
sudo apt install -y git
git clone https://github.com/ShubhamRaskar00/hand-tool-monitor.git
cd hand-tool-monitor
sudo bash install.sh
sudo reboot
```

To update later:

```bash
cd ~/hand-tool-monitor
git pull
sudo bash install.sh
sudo reboot
```

### Option 2: ZIP file
On any computer, download
[the ZIP of this repository](https://github.com/ShubhamRaskar00/hand-tool-monitor/archive/refs/heads/main.zip)
and copy it to the Pi with a USB drive. Then, in the folder holding the file:

```bash
unzip hand-tool-monitor-main.zip
cd hand-tool-monitor-main
sudo bash install.sh
sudo reboot
```

**Without internet:** this works only if the packages (pygame, OpenCV, pyserial
and RPi.GPIO) are already on the Pi. The ZIP does not contain them. Connect the
Pi to the internet once to install them, or use an SD card image that already
has them.

The installer sets up autostart and sets the Pi to boot to the console.

## Media
Copy `.png`, `.jpg`, `.mp4`, `.avi` or `.mov` files to `~/media`. They are used
in name order. Restart the program after changing them.

## Autostart

### Stop autostart
```bash
sudo systemctl disable --now handtool
```

If you ran `install.sh`, the Pi also boots to the console. To get the desktop back:

```bash
sudo systemctl set-default graphical.target
sudo reboot
```

### Turn autostart on again
```bash
sudo systemctl set-default multi-user.target
sudo systemctl enable handtool
sudo reboot
```

### Reset autostart
Use this after repeated crashes or after changing the service file. Run it
inside the folder you installed from:

```bash
sudo systemctl disable --now handtool
sudo systemctl reset-failed handtool
sudo bash install.sh
sudo reboot
```

### Restart after editing the code
The service runs the copy in `~/hand-tool-monitor`.

```bash
sudo systemctl restart handtool
```

## Troubleshooting

| Task | Command |
|---|---|
| Status | `systemctl status handtool` |
| Logs | `sudo journalctl -u handtool -b -n 50 --no-pager` |
| Check PZEM adapter | `ls /dev/ttyUSB*` |

Button test (shows on the Pi screen, Ctrl+C to quit):

```bash
sudo systemctl stop handtool
SDL_VIDEODRIVER=kmsdrm python3 ~/hand-tool-monitor/hand-tool-monitor.py --buttontest
```

## Keyboard
Keys 1-5 act as the buttons on GPIO 17, 22, 27, 23, 24. ESC closes the program.

## Uninstall autostart
```bash
sudo bash uninstall.sh
```
