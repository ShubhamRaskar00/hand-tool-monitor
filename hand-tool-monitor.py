import pygame
import sys
import os
import cv2
import RPi.GPIO as GPIO
import time
import traceback
import serial
import struct

# --- PZEM Class ---
class PZEM:
    def __init__(self, port="/dev/ttyUSB0"):
        self.port = port
        self.baud = 9600
        self.ser = serial.Serial(self.port, self.baud, timeout=0.5)

    def get_data(self):
        data_command = b"\x01\x04\x00\x00\x00\x0A\x70\x0D"
        try:
            self.ser.reset_input_buffer()
            self.ser.write(data_command)
            response = self.ser.read(25)
            if len(response) == 25:
                res = struct.unpack('>HHHHHHHHHH', response[3:23])
                return {
                    'voltage': res[0] / 10.0,
                    'current': (res[1] + (res[2] << 16)) / 1000.0,
                    'power': (res[3] + (res[4] << 16)) / 10.0,
                    'energy': (res[5] + (res[6] << 16)),
                    'frequency': res[7] / 10.0,
                    'pf': res[8] / 100.0
                }
        except Exception as e:
            print(f"PZEM Read Error: {e}")
        return None

    def close(self):
        self.ser.close()

# --- Constants ---
MEDIA_FOLDER = "/home/pi/media"
BUTTON_PINS = [4, 17, 27, 23, 24]
MODBUS_PORT = "/dev/ttyUSB0"
MODBUS_READ_INTERVAL = 0.8 
BUTTON_MEDIA_MAP = {4: 0, 17: 1, 23: 2, 24: 3}
BUTTON_VOLTAGE_DISPLAY = 27 
STARTUP_MEDIA_COUNT = 4
STARTUP_TIMEOUT = 15 
DEBOUNCE_TIME = 0.15  
MAIN_LOOP_WAIT_MS = 30 
SENSOR_DISPLAY_WAIT_MS = 50 
VIDEO_FRAME_WAIT_SAFETY_MARGIN_MS = 5 
MEDIA_WAIT_MS = 50 

# Colors for modern high-depth UI
COLOR_WHITE = (255, 255, 255)
COLOR_BG = (240, 242, 245)     # Slightly blue-gray background
COLOR_BLACK = (0, 0, 0)
COLOR_TEXT_MAIN = (20, 20, 20)
COLOR_RED_ALARM = (255, 50, 50)
COLOR_SHADOW_DEEP = (190, 192, 200)   # Outer shadow
COLOR_SHADOW_MID = (210, 212, 220)    # Middle shadow
COLOR_SHADOW_LIGHT = (225, 227, 235)  # Softest shadow
CURRENT_BLINK_THRESHOLD = 10.0 

# --- Pygame Initialization ---
pygame.init()
pygame.mouse.set_visible(False)
info = pygame.display.Info()
screen_width, screen_height = info.current_w, info.current_h
screen = pygame.display.set_mode((screen_width, screen_height), pygame.FULLSCREEN | pygame.DOUBLEBUF)

# --- GPIO Setup ---
GPIO.setwarnings(False)
GPIO.cleanup()
GPIO.setmode(GPIO.BCM)
for pin in BUTTON_PINS:
    GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_DOWN)

sensor = PZEM(port=MODBUS_PORT)

# --- Media Loading (Keep Original) ---
media_files = []
preloaded_images = {}
try:
    all_files = sorted([f for f in os.listdir(MEDIA_FOLDER) if os.path.isfile(os.path.join(MEDIA_FOLDER, f))])
    media_files = [f for f in all_files if f.lower().endswith((".png", ".jpg", ".jpeg", ".mp4", ".avi", ".mov"))]
    for f in media_files:
        if f.lower().endswith((".png", ".jpg", ".jpeg")):
            img_path = os.path.join(MEDIA_FOLDER, f)
            image = pygame.image.load(img_path).convert()
            image = pygame.transform.scale(image, (screen_width, screen_height))
            preloaded_images[f] = image
except Exception as e:
    print(f"Error loading media: {e}")

# --- Font Initialization ---
font_title = pygame.font.SysFont("Arial", int(screen_height * 0.08), bold=True)
font_label = pygame.font.SysFont("Arial", int(screen_height * 0.035), bold=True)
font_value = pygame.font.SysFont("Arial", int(screen_height * 0.08), bold=True) # Bold values
font_unit = pygame.font.SysFont("Arial", int(screen_height * 0.03), bold=False)

# --- Helper Functions (Keep Original) ---
def play_video_cv(video_path, interrupt_pins):
    cap = cv2.VideoCapture(video_path)
    try:
        if not cap.isOpened(): return None
        frame_rate = cap.get(cv2.CAP_PROP_FPS) or 30.0
        frame_time_ms = int(1000.0 / frame_rate)
        while True:
            ret, frame = cap.read()
            if not ret: cap.set(cv2.CAP_PROP_POS_FRAMES, 0); continue
            for event in pygame.event.get():
                if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE): return "QUIT"
            for pin in interrupt_pins:
                if GPIO.input(pin) == GPIO.HIGH: return pin
            frame = cv2.resize(frame, (screen_width, screen_height))
            frame_surface = pygame.image.frombuffer(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes(), (screen_width, screen_height), "RGB")
            screen.blit(frame_surface, (0, 0))
            pygame.display.flip()
            pygame.time.wait(max(1, frame_time_ms - VIDEO_FRAME_WAIT_SAFETY_MARGIN_MS))
    finally:
        cap.release()

def display_static_image(image_filename, interrupt_pins):
    if image_filename in preloaded_images:
        screen.blit(preloaded_images[image_filename], (0, 0))
        pygame.display.flip()
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE): return "QUIT"
        for pin in interrupt_pins:
            if GPIO.input(pin) == GPIO.HIGH: return pin
        pygame.time.wait(MEDIA_WAIT_MS)

def display_media(media_path):
    filename = os.path.basename(media_path)
    return display_static_image(filename, BUTTON_PINS) if filename.lower().endswith((".png", ".jpg", ".jpeg")) else play_video_cv(media_path, BUTTON_PINS)

# --- UPDATED: SENSOR UI WITH LAYERED SHADOWS ---
def display_voltage_current():
    running = True
    last_read_time = 0
    vals = {'voltage': 0.0, 'current': 0.0, 'power': 0.0, 'energy': 0.0, 'frequency': 0.0, 'pf': 0.0}
    
    keys = [['voltage', 'current', 'power'], ['energy', 'frequency', 'pf']]
    labels = [['VOLTAGE', 'CURRENT', 'POWER'], ['ENERGY', 'FREQ', 'PF']]
    units = [['V', 'A', 'W'], ['Wh', 'Hz', 'PF']]

    # Grid Layout
    margin_x = int(screen_width * 0.06)
    margin_y = int(screen_height * 0.20)
    card_spacing_x = int(screen_width * 0.05)
    card_spacing_y = int(screen_height * 0.05)
    card_w = (screen_width - (2 * margin_x) - card_spacing_x) // 2
    card_h = (screen_height - margin_y - (2 * card_spacing_y) - int(screen_height * 0.05)) // 3

    while running:
        loop_start = time.monotonic()
        for event in pygame.event.get():
            if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE): return "QUIT"
        for pin in BUTTON_PINS:
            if GPIO.input(pin) == GPIO.HIGH:
                time.sleep(0.02)
                if GPIO.input(pin) == GPIO.HIGH: return pin

        if time.monotonic() - last_read_time >= MODBUS_READ_INTERVAL:
            data = sensor.get_data()
            if data:
                vals = data
                print(f"PZEM Data: {vals}")
            else:
                vals = {k: 0.0 for k in vals}
                print("Read Error: Resetting to 0")
            last_read_time = time.monotonic()

        screen.fill(COLOR_BG)
        
        # Header
        t_surf = font_title.render("Hand Tool Monitor", True, COLOR_TEXT_MAIN)
        screen.blit(t_surf, t_surf.get_rect(center=(screen_width // 2, margin_y // 2)))

        for col in range(2):
            for row in range(3):
                key = keys[col][row]
                val = vals[key]
                x = margin_x + (col * (card_w + card_spacing_x))
                y = margin_y + (row * (card_h + card_spacing_y))

                # --- Layered Complex Shadows ---
                pygame.draw.rect(screen, COLOR_SHADOW_LIGHT, (x+12, y+12, card_w, card_h), border_radius=20)
                pygame.draw.rect(screen, COLOR_SHADOW_MID, (x+8, y+8, card_w, card_h), border_radius=20)
                pygame.draw.rect(screen, COLOR_SHADOW_DEEP, (x+4, y+4, card_w, card_h), border_radius=20)
                
                # --- Main Card ---
                card_color = COLOR_WHITE
                text_color = COLOR_BLACK
                
                # Alarm Blinking
                if key == 'current' and val > CURRENT_BLINK_THRESHOLD:
                    if (pygame.time.get_ticks() // 400) % 2 == 0:
                        card_color = COLOR_RED_ALARM
                        text_color = COLOR_WHITE
                
                pygame.draw.rect(screen, card_color, (x, y, card_w, card_h), border_radius=20)

                # --- Content ---
                # Label
                l_surf = font_label.render(labels[col][row], True, text_color if card_color == COLOR_RED_ALARM else (100, 100, 100))
                screen.blit(l_surf, (x + 25, y + 20))

                # Value (Bold Black, no box)
                fmt = ".0f" if key in ['energy', 'power'] else (".2f" if key == 'current' else ".1f")
                v_surf = font_value.render(f"{val:{fmt}}", True, text_color)
                v_rect = v_surf.get_rect(center=(x + card_w // 2, y + card_h // 2 + 10))
                screen.blit(v_surf, v_rect)

                # Unit
                u_surf = font_unit.render(units[col][row], True, text_color if card_color == COLOR_RED_ALARM else (150, 150, 150))
                screen.blit(u_surf, (x + card_w - u_surf.get_width() - 25, y + card_h - 40))

        pygame.display.flip()
        pygame.time.wait(max(1, SENSOR_DISPLAY_WAIT_MS - int((time.monotonic() - loop_start) * 1000)))

# --- STARTUP & MAIN LOGIC (Keep Original) ---
def run_startup_sequence():
    global next_action
    startup_interrupted = False
    for i in range(STARTUP_MEDIA_COUNT):
        if i >= len(media_files): break
        media_path = os.path.join(MEDIA_FOLDER, media_files[i])
        filename = media_files[i]
        pressed_pin = None
        start_time = time.monotonic()
        
        if filename.lower().endswith((".png", ".jpg", ".jpeg")):
            if filename in preloaded_images:
                screen.blit(preloaded_images[filename], (0,0))
                pygame.display.flip()
                while time.monotonic() - start_time < STARTUP_TIMEOUT:
                    for event in pygame.event.get():
                        if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE): pressed_pin = "QUIT"; break
                    if pressed_pin: break
                    for pin in BUTTON_PINS:
                        if GPIO.input(pin) == GPIO.HIGH:
                            time.sleep(0.02)
                            if GPIO.input(pin) == GPIO.HIGH: pressed_pin = pin; break
                    if pressed_pin: break
                    pygame.time.wait(50)
        elif filename.lower().endswith((".mp4", ".avi", ".mov")):
            cap = cv2.VideoCapture(media_path)
            if cap.isOpened():
                frame_rate = cap.get(cv2.CAP_PROP_FPS) or 30.0
                frame_time_ms = int(1000.0 / frame_rate)
                while time.monotonic() - start_time < STARTUP_TIMEOUT:
                    ret, frame = cap.read()
                    if not ret: cap.set(cv2.CAP_PROP_POS_FRAMES, 0); continue
                    for event in pygame.event.get():
                        if event.type == pygame.QUIT or (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE): pressed_pin = "QUIT"; break
                    if pressed_pin: break
                    for pin in BUTTON_PINS:
                        if GPIO.input(pin) == GPIO.HIGH:
                            time.sleep(0.02)
                            if GPIO.input(pin) == GPIO.HIGH: pressed_pin = pin; break
                    if pressed_pin: break
                    frame = cv2.resize(frame, (screen_width, screen_height))
                    screen.blit(pygame.image.frombuffer(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).tobytes(), (screen_width, screen_height), "RGB"), (0,0))
                    pygame.display.flip()
                    pygame.time.wait(max(1, frame_time_ms - 5))
                cap.release()

        if pressed_pin:
            handle_button_press(pressed_pin)
            startup_interrupted = True; break
            
    if not startup_interrupted: next_action = display_voltage_current

def handle_button_press(pin):
    global next_action
    if pin == "QUIT": next_action = "QUIT"
    elif pin == BUTTON_VOLTAGE_DISPLAY: next_action = display_voltage_current
    elif pin in BUTTON_MEDIA_MAP:
        idx = BUTTON_MEDIA_MAP[pin]
        if idx < len(media_files):
            path = os.path.join(MEDIA_FOLDER, media_files[idx])
            next_action = lambda: display_media(path)

running = True
next_action = None
try:
    run_startup_sequence()
    while running:
        action = next_action
        next_action = None
        if action == "QUIT": break
        if callable(action):
            res = action()
            if res: handle_button_press(res)
        if next_action is None:
            for event in pygame.event.get():
                if event.type == pygame.QUIT: running = False
            for pin in BUTTON_PINS:
                if GPIO.input(pin) == GPIO.HIGH:
                    time.sleep(0.02)
                    handle_button_press(pin); break
            pygame.time.wait(MAIN_LOOP_WAIT_MS)
finally:
    sensor.close()
    GPIO.cleanup()
    pygame.quit()
