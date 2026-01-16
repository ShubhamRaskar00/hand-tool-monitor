# Raspberry Pi Hand Tool Monitor & Media Kiosk  
### (PZEM-004T Edition)

A **professional-grade monitoring and media kiosk solution** for Raspberry Pi.  
This application uses **Pygame** to display real-time electrical data from a **PZEM-004T V3.0** sensor with a modern, high-depth user interface.  
It also functions as a **media kiosk**, allowing safety videos and instruction images to be displayed via physical button triggers.

![UI Badge](https://img.shields.io/badge/UI-Modern_White-brightgreen)
![Sensor Badge](https://img.shields.io/badge/Sensor-PZEM--004T-blue)
![Autostart Badge](https://img.shields.io/badge/Autostart-systemd-orange)

---

## 🌟 Key Features

- **PZEM-004T V3.0 Integration**  
  Real-time monitoring of:
  - Voltage (V)
  - Current (A)
  - Power (W)
  - Energy (kWh)
  - Frequency (Hz)
  - Power Factor

- **Modern “Floating Card” UI**  
  - Clean white background  
  - Layered drop shadows for a premium look  

- **Dual-Column Dashboard**  
  - 2×3 grid layout for maximum readability  

- **Media Kiosk Mode**  
  - Play `.mp4` videos  
  - Display `.jpg` / `.png` images  
  - Media triggered via physical buttons  

- **Safety Alerts**  
  - Current card flashes **bold red** when exceeding a configurable threshold (default: `10A`)  

- **Startup Sequence**  
  - Automatically cycles through intro media with a configurable timeout  

- **Systemd Integration**  
  - Runs as a background service  
  - Starts instantly on boot  
  - No desktop environment required  

---

## 🛠 Hardware Setup

### Required Hardware
- **Raspberry Pi**: 3B+ or 4 (Recommended)
- **PZEM-004T V3.0**
- **USB-to-TTL Adapter**
- **5× Push Buttons**

### GPIO Button Mapping
- BCM 4
- BCM 17
- BCM 27
- BCM 23
- BCM 24

### Wiring

#### PZEM to USB-TTL Adapter
PZEM TX ➜ Adapter RX
PZEM RX ➜ Adapter TX


#### Buttons
- Connect each button between:
  - GPIO pin
  - 3.3V
- Internal **pull-down resistors** are enabled in software

---

## 📽 Media Preparation

The application scans the following directory:

/home/pi/media


### 🎬 Video Guidelines
- **Resolution**: 1920×1080 (or match screen resolution)
- **Format**: `.mp4` (H.264)
- **Frame Rate**: Maximum 30 FPS
- **Optimization**:  
  Use **HandBrake** to optimize videos for the Raspberry Pi to prevent lag

### 🖼 Image Guidelines
- **Formats**: `.png`, `.jpg`
- **Size**: Pre-scale images to screen resolution for instant loading

---

## 🚀 Installation & Autostart (systemd Method)

This is the **fastest and most stable** method.  
The application starts **before the desktop loads**.

---

### 1️⃣ Install Dependencies

```bash
sudo apt update
sudo apt install -y python3-pip libopencv-dev python3-opencv
pip3 install pygame pyserial opencv-python RPi.GPIO
2️⃣ Configure Boot to Console

sudo raspi-config
Navigate to:
System Options ➜ Boot / Auto Login ➜ Console Autologin

sudo reboot

3️⃣ Create the systemd Service
sudo nano /etc/systemd/system/handtool.service
Paste the following:

[Unit]
Description=Hand Tool Monitor Service
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/hand-tool-monitor

# Environment variables allow Pygame to render without a desktop
Environment=SDL_VIDEODRIVER=kmsdrm
Environment=SDL_FBDEV=/dev/fb0

ExecStart=/usr/bin/python3 /home/pi/hand-tool-monitor/hand_tool_monitor.py
Restart=always
RestartSec=3
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
4️⃣ Enable and Start the Service

sudo systemctl daemon-reload
sudo systemctl enable handtool.service
sudo systemctl start handtool.service
📋 Troubleshooting
View Real-Time Logs

sudo journalctl -u handtool.service -f
PZEM Read Error
Ensure the AC side of the PZEM is powered

The USB-to-TTL adapter alone does not power the Modbus chip

Verify device presence:

ls /dev/ttyUSB*
(Default: /dev/ttyUSB0)

UI Customization
To change the current safety limit, edit in hand_tool_monitor.py:

CURRENT_BLINK_THRESHOLD = 10.0  # Set desired amperage
⌨ Interaction & Controls
Input	Action
Button 1–4	Play specific media files
Button 5 (GPIO 27)	Return to live sensor dashboard
ESC key	Exit application (keyboard required)
