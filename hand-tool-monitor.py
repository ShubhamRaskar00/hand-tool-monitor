#!/usr/bin/env python3
"""Hand Tool Monitor.

Run on the Pi:        python3 hand-tool-monitor.py
Test buttons only:    python3 hand-tool-monitor.py --buttontest
Fake sensor values:   python3 hand-tool-monitor.py --demo
In a window:          python3 hand-tool-monitor.py --window

Keyboard keys 1-5 act like the five buttons (GPIO 17, 22, 27, 23, 24).
ESC quits.
"""
import os
import struct
import sys
import threading
import time

import pygame

try:
    import cv2
except ImportError:
    cv2 = None
    print("WARNING: OpenCV not found, videos will be skipped")

try:
    import RPi.GPIO as GPIO
except (ImportError, RuntimeError) as e:
    GPIO = None
    print(f"WARNING: GPIO not available ({e}), use keys 1-5")

try:
    import serial
except ImportError:
    serial = None
    print("WARNING: pyserial not found")

# --- Settings ---
MEDIA_FOLDER = os.path.expanduser("~/media")
MODBUS_PORT = "/dev/ttyUSB0"
BUTTON_PINS = [17, 22, 27, 23, 24]
BUTTON_MEDIA_MAP = {17: 0, 22: 1, 23: 2, 24: 3}
BUTTON_VOLTAGE_DISPLAY = 27
BUTTON_ACTIVE_HIGH = True  # True: button to 3.3V. False: button to GND.
STARTUP_MEDIA_COUNT = 4
STARTUP_TIMEOUT = 15
DEBOUNCE_TIME = 0.05
READ_INTERVAL = 0.8
CURRENT_BLINK_THRESHOLD = 10.0

IMAGE_EXT = (".png", ".jpg", ".jpeg")
VIDEO_EXT = (".mp4", ".avi", ".mov")
KEY_TO_PIN = {pygame.K_1: 17, pygame.K_2: 22, pygame.K_3: 27,
              pygame.K_4: 23, pygame.K_5: 24}

DEMO = "--demo" in sys.argv
BUTTON_TEST = "--buttontest" in sys.argv
WINDOWED = "--window" in sys.argv


# --- Buttons ---
class Buttons:
    """Reports each press once, even if the button is held down."""

    def __init__(self):
        if GPIO:
            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            pull = GPIO.PUD_DOWN if BUTTON_ACTIVE_HIGH else GPIO.PUD_UP
            for pin in BUTTON_PINS:
                GPIO.setup(pin, GPIO.IN, pull_up_down=pull)
        now = time.monotonic()
        self.raw = {p: self.is_down(p) for p in BUTTON_PINS}
        self.stable = dict(self.raw)
        self.changed = {p: now for p in BUTTON_PINS}

    def is_down(self, pin):
        if not GPIO:
            return False
        active = GPIO.HIGH if BUTTON_ACTIVE_HIGH else GPIO.LOW
        return GPIO.input(pin) == active

    def poll(self):
        """Return a pin number, "QUIT" or None. Never blocks."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return "QUIT"
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    return "QUIT"
                if event.key in KEY_TO_PIN:
                    print(f"Key -> GPIO {KEY_TO_PIN[event.key]}")
                    return KEY_TO_PIN[event.key]
        now = time.monotonic()
        for pin in BUTTON_PINS:
            down = self.is_down(pin)
            if down != self.raw[pin]:
                self.raw[pin] = down
                self.changed[pin] = now
            elif down != self.stable[pin] and now - self.changed[pin] >= DEBOUNCE_TIME:
                self.stable[pin] = down
                if down:
                    print(f"Button pressed: GPIO {pin}")
                    return pin
        return None


# --- Sensor (read in the background so buttons never freeze) ---
class Sensor:
    COMMAND = b"\x01\x04\x00\x00\x00\x0A\x70\x0D"

    def __init__(self):
        self.data = None
        self.ser = None
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _read(self):
        if DEMO:
            return {"voltage": 230.0, "current": 11.25, "power": 2450.0,
                    "energy": 1234, "frequency": 50.0, "pf": 0.95}
        if serial is None:
            return None
        try:
            if self.ser is None:
                self.ser = serial.Serial(MODBUS_PORT, 9600, timeout=0.5)
            self.ser.reset_input_buffer()
            self.ser.write(self.COMMAND)
            response = self.ser.read(25)
            if len(response) != 25:
                print(f"PZEM: got {len(response)} of 25 bytes")
                return None
            r = struct.unpack(">10H", response[3:23])
            return {"voltage": r[0] / 10.0,
                    "current": (r[1] + (r[2] << 16)) / 1000.0,
                    "power": (r[3] + (r[4] << 16)) / 10.0,
                    "energy": r[5] + (r[6] << 16),
                    "frequency": r[7] / 10.0,
                    "pf": r[8] / 100.0}
        except Exception as e:
            print(f"PZEM error: {e}")
            if self.ser:
                self.ser.close()
                self.ser = None  # reconnect on next try
            return None

    def _run(self):
        while not self.stop.is_set():
            self.data = self._read()
            self.stop.wait(READ_INTERVAL)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
        if self.ser:
            self.ser.close()


class App:
    def __init__(self):
        pygame.init()
        pygame.display.init()  # if the screen fails, this shows the real reason
        if WINDOWED:
            self.screen = pygame.display.set_mode((800, 480))
        else:
            pygame.mouse.set_visible(False)
            self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        self.w, self.h = self.screen.get_size()

        def font(size, bold=True):
            return pygame.font.SysFont("Arial", int(self.h * size), bold=bold)

        self.f_title = font(0.08)
        self.f_label = font(0.035)
        self.f_value = font(0.08)
        self.f_unit = font(0.03, False)

        self.buttons = Buttons()
        self.sensor = None if BUTTON_TEST else Sensor()
        self.media = []
        self.images = {}
        self.load_media()

    def load_media(self):
        try:
            names = sorted(os.listdir(MEDIA_FOLDER))
        except OSError as e:
            print(f"Media folder error: {e}")
            return
        self.media = [n for n in names if n.lower().endswith(IMAGE_EXT + VIDEO_EXT)]
        for name in self.media:
            if name.lower().endswith(IMAGE_EXT):
                try:  # one bad file must not stop the others
                    img = pygame.image.load(os.path.join(MEDIA_FOLDER, name)).convert()
                    self.images[name] = pygame.transform.scale(img, (self.w, self.h))
                except pygame.error as e:
                    print(f"Cannot load {name}: {e}")
        print(f"Media files: {self.media}")

    def text(self, value, font, color, **pos):
        surf = font.render(value, True, color)
        self.screen.blit(surf, surf.get_rect(**pos))

    def message(self, line1, line2=""):
        self.screen.fill((20, 20, 20))
        self.text(line1, self.f_title, (255, 255, 255), center=(self.w // 2, self.h // 2 - 30))
        self.text(line2, self.f_label, (180, 180, 180), center=(self.w // 2, self.h // 2 + 50))
        pygame.display.flip()

    # --- Screens: each returns a pin, "QUIT", or None on timeout ---
    def wait_input(self, timeout):
        end = None if timeout is None else time.monotonic() + timeout
        while end is None or time.monotonic() < end:
            pressed = self.buttons.poll()
            if pressed is not None:
                return pressed
            pygame.time.wait(10)
        return None

    def show_media(self, index, timeout=None):
        if index >= len(self.media):
            self.message(f"No media file #{index + 1}", f"Add files to {MEDIA_FOLDER}")
            return self.wait_input(timeout)
        name = self.media[index]
        print(f"Showing #{index + 1}: {name}")
        if name.lower().endswith(VIDEO_EXT):
            return self.play_video(name, timeout)
        if name in self.images:
            self.screen.blit(self.images[name], (0, 0))
            pygame.display.flip()
        else:
            self.message("Cannot load image", name)
        return self.wait_input(timeout)

    def play_video(self, name, timeout):
        cap = cv2.VideoCapture(os.path.join(MEDIA_FOLDER, name)) if cv2 else None
        if cap is None or not cap.isOpened():
            self.message("Cannot play video", name)
            return self.wait_input(timeout)
        frame_time = 1.0 / (cap.get(cv2.CAP_PROP_FPS) or 30.0)
        end = None if timeout is None else time.monotonic() + timeout
        frames = 0
        try:
            while end is None or time.monotonic() < end:
                start = time.monotonic()
                ok, frame = cap.read()
                if not ok:
                    if frames == 0:  # broken file: do not loop forever
                        self.message("Cannot read video", name)
                        return self.wait_input(timeout)
                    frames = 0
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                frames += 1
                frame = cv2.cvtColor(cv2.resize(frame, (self.w, self.h)), cv2.COLOR_BGR2RGB)
                surf = pygame.image.frombuffer(frame.tobytes(), (self.w, self.h), "RGB")
                self.screen.blit(surf, (0, 0))
                pygame.display.flip()
                pressed = self.buttons.poll()
                if pressed is not None:
                    return pressed
                left = frame_time - (time.monotonic() - start)
                pygame.time.wait(max(1, int(left * 1000)))
            return None
        finally:
            cap.release()

    def show_sensor(self):
        cards = [("voltage", "VOLTAGE", "V", ".1f"), ("current", "CURRENT", "A", ".2f"),
                 ("power", "POWER", "W", ".0f"), ("energy", "ENERGY", "Wh", ".0f"),
                 ("frequency", "FREQ", "Hz", ".1f"), ("pf", "PF", "PF", ".2f")]
        mx, my = int(self.w * 0.06), int(self.h * 0.20)
        gx, gy = int(self.w * 0.05), int(self.h * 0.05)
        cw = (self.w - 2 * mx - gx) // 2
        ch = (self.h - my - 2 * gy - int(self.h * 0.05)) // 3

        while True:
            data = self.sensor.data
            self.screen.fill((240, 242, 245))
            title = "Hand Tool Monitor" + (" (DEMO)" if DEMO else "")
            self.text(title, self.f_title, (20, 20, 20), center=(self.w // 2, my // 2))
            if data is None:
                self.text("SENSOR NOT CONNECTED", self.f_label, (220, 0, 0),
                          center=(self.w // 2, int(my * 0.85)))

            for i, (key, label, unit, fmt) in enumerate(cards):
                x = mx + (i // 3) * (cw + gx)
                y = my + (i % 3) * (ch + gy)
                for off, shade in ((12, (225, 227, 235)), (8, (210, 212, 220)), (4, (190, 192, 200))):
                    pygame.draw.rect(self.screen, shade, (x + off, y + off, cw, ch), border_radius=20)
                alarm = (data is not None and key == "current"
                         and data[key] > CURRENT_BLINK_THRESHOLD
                         and (pygame.time.get_ticks() // 400) % 2 == 0)
                bg = (255, 50, 50) if alarm else (255, 255, 255)
                fg = (255, 255, 255) if alarm else (0, 0, 0)
                grey = fg if alarm else (120, 120, 120)
                pygame.draw.rect(self.screen, bg, (x, y, cw, ch), border_radius=20)
                self.text(label, self.f_label, grey, topleft=(x + 25, y + 12))
                value = "--" if data is None else format(data[key], fmt)
                self.text(value, self.f_value, fg, center=(x + cw // 2, y + ch // 2 + 10))
                self.text(unit, self.f_unit, grey, bottomright=(x + cw - 25, y + ch - 10))

            pygame.display.flip()
            pressed = self.buttons.poll()
            if pressed is not None and pressed != BUTTON_VOLTAGE_DISPLAY:
                return pressed
            pygame.time.wait(30)

    def button_test(self):
        counts = {p: 0 for p in BUTTON_PINS}
        last = "none"
        while True:
            self.screen.fill((20, 20, 20))
            self.text("BUTTON TEST", self.f_title, (255, 255, 255),
                      center=(self.w // 2, int(self.h * 0.1)))
            for i, pin in enumerate(BUTTON_PINS):
                down = self.buttons.is_down(pin)
                line = f"GPIO {pin}:  {'PRESSED' if down else 'released'}   count {counts[pin]}"
                self.text(line, self.f_title, (0, 220, 0) if down else (180, 180, 180),
                          center=(self.w // 2, int(self.h * (0.27 + 0.13 * i))))
            self.text(f"Last: {last}    ESC = quit", self.f_label, (255, 255, 0),
                      center=(self.w // 2, int(self.h * 0.93)))
            pygame.display.flip()
            pressed = self.buttons.poll()
            if pressed == "QUIT":
                return
            if pressed is not None:
                counts[pressed] += 1
                last = f"GPIO {pressed}"
            pygame.time.wait(20)

    # --- Startup and main logic ---
    def run_startup_sequence(self):
        """Show each file for STARTUP_TIMEOUT. A button press stops it."""
        for i in range(min(STARTUP_MEDIA_COUNT, len(self.media))):
            pressed = self.show_media(i, timeout=STARTUP_TIMEOUT)
            if pressed is not None:
                return pressed
        return BUTTON_VOLTAGE_DISPLAY

    def run(self):
        if BUTTON_TEST:
            self.button_test()
            return
        action = self.run_startup_sequence()
        while action != "QUIT":
            if action == BUTTON_VOLTAGE_DISPLAY:
                action = self.show_sensor()
            elif action in BUTTON_MEDIA_MAP:
                action = self.show_media(BUTTON_MEDIA_MAP[action])

    def close(self):
        if self.sensor:
            self.sensor.close()
        if GPIO:
            GPIO.cleanup()
        pygame.quit()


if __name__ == "__main__":
    app = App()
    try:
        app.run()
    except KeyboardInterrupt:
        pass
    finally:
        app.close()
