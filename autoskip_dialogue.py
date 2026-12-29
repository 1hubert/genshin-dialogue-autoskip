import os
from math import pi, sin
from random import randint, uniform
from threading import Thread
from time import perf_counter, sleep
from typing import NamedTuple, Union

import win32gui  # type: ignore[import-untyped]
from dotenv import find_dotenv, load_dotenv, set_key  # type: ignore[import-not-found]
from PIL import ImageGrab  # type: ignore[import-untyped]
from pyautogui import click, moveTo, position, press  # type: ignore[import-untyped]
from pynput.keyboard import Key, KeyCode, Listener  # type: ignore[import-untyped]
from win32api import GetSystemMetrics  # type: ignore[import-untyped]

# Initial setup
os.system("cls")
load_dotenv()
print("\n" + "=" * 60)
print("  GENSHIN IMPACT - DIALOGUE AUTO-SKIPPER")
print("=" * 60)
print("  Version 1.0 | Keyboard & Mouse Edition")
print("=" * 60 + "\n")


COORDS = {
    "gamepad": {
        "default": {}
    },
    "mnk": {
        "default": {
            "PLAYING_ICON_X": ("width_adjust", 84),
            "PLAYING_ICON_Y": ("height_adjust", 46),

            "DIALOGUE_ICON_X": ("width_adjust", 1301),

            "LOADING_SCREEN_X": ("width_adjust", 1200),
            "LOADING_SCREEN_Y": ("height_adjust", 700)
        },
        "wide_screen": {
            "PLAYING_ICON_X": ("get_position_left", 84, 230),

            "DIALOGUE_ICON_X": ("get_position_right", 1301, 2770, 0.02)
        },
        (2880, 1800): {
            "PLAYING_ICON_X": ("static", 126),

            "DIALOGUE_ICON_X": ("static", 1947)
        }
    }
}


def width_adjust(x: int, screen_width: int) -> int:
    """Adjust variables to the width of the screen."""
    return int(x / 1920 * screen_width)


def height_adjust(y: int, screen_height: int) -> int:
    """Adjust variables to the height of the screen."""
    return int(y / 1080 * screen_height)


def get_position_right(
    hdpos_x: int, doublehdpos_x: int, SCREEN_WIDTH: int, extra: float
) -> int:
    """
    Use this if the pixel is bound to the right side.
    Calculates the distance of the pixel from the right side of the screen. Returns position of pixel on x.
    """
    if SCREEN_WIDTH <= 3840:  # above 3840 we need an extra multiplier
        extra = 0
    diff = doublehdpos_x - hdpos_x
    change_per_pixel = diff / 1920
    screen_diff = SCREEN_WIDTH - 1920
    extra_pixels = screen_diff * (change_per_pixel + extra)
    position = int(hdpos_x + extra_pixels)
    return position


def get_position_left(hdpos_x: int, doublehdpos_x: int, SCREEN_WIDTH: int) -> int:
    """
    Use this if the pixel is bound to the left side.
    Calculates the distance of the pixel from the left side of the screen. Returns position of pixel on x
    """
    diff = doublehdpos_x - hdpos_x
    change_per_pixel = diff / 1920
    screen_diff = SCREEN_WIDTH - 1920
    extra_pixels = screen_diff * change_per_pixel
    position = int(hdpos_x + extra_pixels)
    return position


# Check if screen is 16:9 ratio
def is_screen_default_ratio(screen_width: int, screen_height: int) -> bool:
    if screen_width > 1920 and float(int(screen_height) / int(screen_width)) != float(
        0.5625
    ):
        return False
    else:
        return True


def get_screen_pixel(x: int, y: int) -> tuple[int, int, int]:
    """Read a pixel from the virtual desktop, including secondary monitors."""
    image = ImageGrab.grab(bbox=(x, y, x + 1, y + 1), all_screens=True)
    return image.getpixel((0, 0))


def get_active_game_window() -> Union[tuple[int, int, int, int], None]:
    """Return client origin and size of the active Genshin Impact window."""
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd or win32gui.GetWindowText(hwnd) != "Genshin Impact":
        return None

    try:
        origin_x, origin_y = win32gui.ClientToScreen(hwnd, (0, 0))
        _, _, width, height = win32gui.GetClientRect(hwnd)
    except Exception:
        return None

    if width <= 0 or height <= 0:
        return None
    return origin_x, origin_y, width, height


def get_pixel(device: str, res: tuple[int, int], name: str):
    base = COORDS[device]["default"]
    override: dict = {}
    if res in COORDS[device]:
        override = COORDS[device].get(res, {})
    elif not is_screen_default_ratio(res[0], res[1]):
        override = COORDS[device].get("wide_screen", {})

    merged = {**base, **override}

    if merged[name][0] == "width_adjust":
        return width_adjust(merged[name][1], res[0])
    if merged[name][0] == "height_adjust":
        return height_adjust(merged[name][1], res[1])
    if merged[name][0] == "get_position_left":
        x = get_position_left(merged[name][1], merged[name][2], res[0])
        if x > 231:
            x = 230
        return x
    if merged[name][0] == "get_position_right":
        return get_position_right(
            merged[name][1], merged[name][2], res[0], merged[name][3]
        )
    if merged[name][0] == "static":
        return merged[name][1]

    raise ValueError(f"Unknown coord handler: {merged[name][0]} for {device}.{name}")


class DialogueOptionRow(NamedTuple):
    center_y: int
    height: int
    click_left: int
    click_right: int


def is_option_icon_pixel(r: int, g: int, b: int) -> bool:
    """Check if an RGB value matches the orange dialogue option icon."""
    return r >= 120 and g >= 55 and b <= 110 and r - b >= 60 and r - g >= 15


def is_option_text_pixel(r: int, g: int, b: int) -> bool:
    """Check if an RGB value matches bright dialogue option text."""
    return max(r, g, b) >= 185 and r + g + b >= 460


def find_dialogue_option_rows(
    origin_x: int, origin_y: int, res: tuple[int, int]
) -> list[DialogueOptionRow]:
    """Return validated dialogue option rows in screen coordinates."""
    scale_x = res[0] / 1920
    scale_y = res[1] / 1080
    icon_x = origin_x + get_pixel(DEVICE, res, "DIALOGUE_ICON_X")
    half_width = max(8, width_adjust(35, res[0]))
    window_right = origin_x + res[0]
    window_bottom = origin_y + res[1]

    left = max(origin_x, icon_x - half_width)
    right = min(window_right, icon_x + width_adjust(600, res[0]))
    top = max(origin_y, origin_y + height_adjust(420, res[1]))
    bottom = min(window_bottom, origin_y + height_adjust(860, res[1]))
    if right <= left or bottom <= top:
        return []

    image = ImageGrab.grab(bbox=(left, top, right, bottom), all_screens=True)
    pixels = image.load()
    width, height = image.size

    icon_left_idx = max(0, icon_x - half_width - left)
    icon_right_idx = min(width, icon_x + half_width - left)
    if icon_right_idx <= icon_left_idx:
        return []

    icon_rows: list[tuple[int, int, int, int]] = []
    for y in range(height):
        count = 0
        first_x = -1
        last_x = -1
        for x in range(icon_left_idx, icon_right_idx):
            r, g, b = pixels[x, y]
            if is_option_icon_pixel(r, g, b):
                count += 1
                if first_x == -1:
                    first_x = x
                last_x = x
        if count:
            icon_rows.append((top + y, count, left + first_x, left + last_x))

    if not icon_rows:
        return []

    max_gap = max(2, int(3 * scale_y))
    groups: list[list[tuple[int, int, int, int]]] = []
    for row in icon_rows:
        if groups and row[0] - groups[-1][-1][0] <= max_gap:
            groups[-1].append(row)
        else:
            groups.append([row])

    min_width = max(4, int(24 * scale_x))
    max_width = max(min_width + 1, int(55 * scale_x))
    min_height = max(4, int(22 * scale_y))
    max_height = max(min_height + 1, int(52 * scale_y))
    min_orange_pixels = max(20, int(90 * scale_x * scale_y))

    text_start_screen = min(
        window_right - 1,
        icon_x + max(4, width_adjust(18, res[0])),
    )
    text_end_screen = min(
        window_right - max(4, width_adjust(8, res[0])),
        icon_x + width_adjust(560, res[0]),
    )
    text_left_idx = max(0, text_start_screen - left)
    text_right_idx = min(width, text_end_screen - left)
    if text_right_idx <= text_left_idx:
        return []

    text_pad_y = max(4, height_adjust(12, res[1]))
    min_text_pixels = max(50, int(80 * scale_x * scale_y))
    min_text_columns = max(12, int(25 * scale_x))
    min_text_width = max(18, int(40 * scale_x))
    min_text_height = max(6, int(8 * scale_y))
    max_text_density = 0.4
    min_dark_ratio = 0.45
    min_center_offset = max(16 * scale_y, 1.0)

    rows: list[DialogueOptionRow] = []
    for group in groups:
        start_y = group[0][0]
        end_y = group[-1][0]
        icon_height = end_y - start_y + 1
        orange_pixels = sum(row[1] for row in group)
        first_x = min(row[2] for row in group)
        last_x = max(row[3] for row in group)
        icon_width = last_x - first_x + 1
        if not min_width <= icon_width <= max_width:
            continue
        if not min_height <= icon_height <= max_height:
            continue
        if not 0.75 <= icon_width / icon_height <= 1.35:
            continue
        if orange_pixels < min_orange_pixels:
            continue
        fill_ratio = orange_pixels / (icon_width * icon_height)
        if not 0.07 <= fill_ratio <= 0.4:
            continue

        center_left = first_x + icon_width * 3 // 10
        center_right = first_x + icon_width * 7 // 10
        center_top = start_y + icon_height * 3 // 10
        center_bottom = start_y + icon_height * 7 // 10
        center_orange = 0
        for check_y in range(center_top, center_bottom + 1):
            for check_x in range(center_left, center_right + 1):
                r, g, b = pixels[check_x - left, check_y - top]
                if is_option_icon_pixel(r, g, b):
                    center_orange += 1
        center_area = (center_right - center_left + 1) * (
            center_bottom - center_top + 1
        )
        if center_orange / center_area > 0.3:
            continue

        band_top = max(top, start_y - text_pad_y)
        band_bottom = min(bottom - 1, end_y + text_pad_y)
        top_idx = max(0, band_top - top)
        bottom_idx = min(height, band_bottom - top + 1)
        band_height = bottom_idx - top_idx
        if band_height <= 0:
            continue

        text_count = 0
        dark_count = 0
        text_columns = 0
        text_min_x = width
        text_max_x = -1
        text_min_y = height
        text_max_y = -1
        for x in range(text_left_idx, text_right_idx):
            column_has_text = False
            for y in range(top_idx, bottom_idx):
                r, g, b = pixels[x, y]
                if is_option_text_pixel(r, g, b):
                    text_count += 1
                    column_has_text = True
                    text_min_x = min(text_min_x, x)
                    text_max_x = max(text_max_x, x)
                    text_min_y = min(text_min_y, y)
                    text_max_y = max(text_max_y, y)
                elif max(r, g, b) < 150:
                    dark_count += 1
            if column_has_text:
                text_columns += 1

        if text_count < min_text_pixels or text_columns < min_text_columns:
            continue
        text_area = (text_right_idx - text_left_idx) * band_height
        if text_count / text_area > max_text_density:
            continue
        if dark_count / text_area < min_dark_ratio:
            continue
        if text_max_x < text_min_x or text_max_y < text_min_y:
            continue
        text_width = text_max_x - text_min_x + 1
        text_height = text_max_y - text_min_y + 1
        if text_width < min_text_width or text_height < min_text_height:
            continue

        icon_center_y = (start_y + end_y) / 2
        text_center_y = top + (text_min_y + text_max_y) / 2
        if abs(text_center_y - icon_center_y) > max(
            icon_height * 0.75, min_center_offset
        ):
            continue

        click_left = max(left, icon_x + width_adjust(60, res[0]))
        click_right = min(
            text_end_screen - 1,
            icon_x + width_adjust(340, res[0]),
        )
        if click_right <= click_left:
            continue
        rows.append(
            DialogueOptionRow(
                center_y=round(icon_center_y),
                height=icon_height,
                click_left=click_left,
                click_right=click_right,
            )
        )
    return rows


def move_cursor_smoothly(target_x: int, target_y: int) -> None:
    """Move the cursor to a target with a smooth, slightly curved path."""
    start_x, start_y = position()
    dx = target_x - start_x
    dy = target_y - start_y
    distance = (dx * dx + dy * dy) ** 0.5
    if distance < 1:
        return

    duration = min(0.38, max(0.12, distance / 2500 + uniform(0.05, 0.09)))
    steps = max(12, int(duration * 100))
    curve = uniform(-2.0, 2.0) if distance > 40 else 0.0
    perp_x = -dy / distance
    perp_y = dx / distance

    for step in range(1, steps + 1):
        progress = step / steps
        eased = progress * progress * (3 - 2 * progress)
        offset = sin(progress * pi) * curve
        moveTo(
            round(start_x + dx * eased + perp_x * offset),
            round(start_y + dy * eased + perp_y * offset),
            _pause=False,
        )
        sleep(duration / steps)


# Check if either screen dimension is missing from .env
if os.environ.get("WIDTH", "") == "" or os.environ.get("HEIGHT", "") == "" or os.environ.get("CONFIRM_BUTTON", "") == "" or os.environ.get("DEVICE", "") == "":
    # Detect and set screen dimensions
    SCREEN_WIDTH = GetSystemMetrics(0)
    SCREEN_HEIGHT = GetSystemMetrics(1)
    CONFIRM_BUTTON = "f" # F by default
    DEVICE = "mnk" # mouse n keyboard by default

    print(f"  Resolution: {SCREEN_WIDTH}x{SCREEN_HEIGHT}\n")

    #while True:
    #    temp_conf_device = str(input("Select device!\n1: Mouse and keyboard\n2: gamepad (xbox, dualshock) UNDER DEVELOPMENT\nEnter the number of your chosen device type: "))
    #    if temp_conf_device == "1":
    #        DEVICE = "mnk"
    #        break
    #    elif temp_conf_device == "2":
    #        DEVICE = "gamepad"
    #        break
    #    else:
    #        print("Incorrect format. Make sure it's only 1 character.")

    while True:
        temp_conf_btn = str(input("Enter your in game interaction key (f.e: F):"))
        if len(temp_conf_btn) == 1:
            CONFIRM_BUTTON = str(temp_conf_btn.lower())
            break
        else:
            print("Incorrect format. Make sure it's only 1 character.")

    # Write changes to .env file
    dotenv_file = find_dotenv()
    if dotenv_file:
        set_key(dotenv_file, "WIDTH", str(SCREEN_WIDTH), quote_mode="never")
        set_key(dotenv_file, "HEIGHT", str(SCREEN_HEIGHT), quote_mode="never")
        set_key(dotenv_file, "CONFIRM_BUTTON", str(CONFIRM_BUTTON), quote_mode="never")
        set_key(dotenv_file, "DEVICE", str(DEVICE), quote_mode="never")
    else:
        # Create .env file if it doesn't exist
        with open(".env", "w") as f:
            f.write(f"WIDTH={SCREEN_WIDTH}\n")
            f.write(f"HEIGHT={SCREEN_HEIGHT}\n")
            f.write(f"CONFIRM_BUTTON={CONFIRM_BUTTON}\n")
            f.write(f"DEVICE={DEVICE}\n")
else:
    # Read screen dimensions from .env
    width_str = os.getenv("WIDTH")
    height_str = os.getenv("HEIGHT")
    if width_str is None or height_str is None:
        raise ValueError("WIDTH or HEIGHT environment variable is None")
    SCREEN_WIDTH = int(width_str)
    SCREEN_HEIGHT = int(height_str)

    CONFIRM_BUTTON = os.getenv("CONFIRM_BUTTON")
    DEVICE = os.getenv("DEVICE")

    print(f"Current resolution: {SCREEN_WIDTH}x{SCREEN_HEIGHT}\nChosen device: {DEVICE}\nCurrent interaction key: {CONFIRM_BUTTON}")

res = (SCREEN_WIDTH, SCREEN_HEIGHT)


def random_f_key_interval() -> float:
    """
    Return a random interval between F key presses using original timing.
    Most of the time: 0.12-0.18 seconds
    Sometimes (1 in 6 chance): 0.18-0.2 seconds for variation
    :return: A random interval in seconds (same as original script)
    """
    return uniform(0.18, 0.2) if randint(1, 6) == 6 else uniform(0.12, 0.18)


def should_take_break() -> bool:
    """
    Determine if we should take an occasional break.
    1 in 25 chance (4%) of taking a break.
    :return: True if we should take a break
    """
    return randint(1, 25) == 1


def take_random_break() -> float:
    """
    Take a random break between 3-8 seconds.
    :return: Duration of the break in seconds
    """
    break_duration = uniform(3.0, 8.0)
    print(f"  Taking a {break_duration:.1f}s break...")
    return break_duration


class MainStatus:
    """Class to hold the status of the main loop."""

    def __init__(self) -> None:
        self.status: str = "pause"


main_status = MainStatus()


def on_press(key: Union[Key, KeyCode, None]) -> None:
    """
    Start, stop, or exit the program based on the key pressed.
    :param key: The key pressed.
    :return: None
    """
    key_pressed = str(key)

    if key_pressed == "Key.f8":
        main_status.status = "run"
        print("\n" + "=" * 50)
        print("  STATUS: RUNNING")
        print("  Auto-skip is now ACTIVE")
        print("=" * 50 + "\n")
    elif key_pressed == "Key.f9":
        main_status.status = "pause"
        print("\n" + "=" * 50)
        print("  STATUS: PAUSED")
        print("  Auto-skip is now INACTIVE")
        print("=" * 50 + "\n")
    elif key_pressed == "Key.f12":
        main_status.status = "exit"
        print("\n" + "=" * 50)
        print("  Shutting down... Goodbye!")
        print("=" * 50 + "\n")
        exit()


def main() -> None:
    """
    Automatically advance dialogue in Genshin Impact.
    Clicks the bottom dialogue option when choices appear and presses the
    interaction key otherwise. Includes random delays and occasional breaks.
    :return: None
    """
    origin_x = 0
    origin_y = 0
    res = (SCREEN_WIDTH, SCREEN_HEIGHT)

    def is_dialogue_playing() -> bool:
        """Check if dialogue is currently playing (autoplay button visible)."""
        try:
            x = origin_x + get_pixel(DEVICE, res, "PLAYING_ICON_X")
            y = origin_y + get_pixel(DEVICE, res, "PLAYING_ICON_Y")
            return get_screen_pixel(x, y) == (236, 229, 216)
        except Exception:
            return False

    def get_dialogue_option_rows() -> list[DialogueOptionRow]:
        """Return validated visible dialogue option rows."""
        try:
            # Confirm loading screen is not white
            loading_x = origin_x + get_pixel(DEVICE, res, "LOADING_SCREEN_X")
            loading_y = origin_y + get_pixel(DEVICE, res, "LOADING_SCREEN_Y")
            if get_screen_pixel(loading_x, loading_y) == (255, 255, 255):
                return []

            return find_dialogue_option_rows(origin_x, origin_y, res)
        except Exception:
            return []

    main_status.status = "pause"
    last_f_press = 0.0
    next_f_interval = random_f_key_interval()

    last_option_click = float("-inf")
    option_was_available = False
    option_clicks_for_menu = 0
    option_next_click_at = 0.0

    # Break tracking
    last_break_check = perf_counter()
    break_check_interval = 30.0  # Check for breaks every 30 seconds

    print("\n" + "=" * 60)
    print("  READY TO START")
    print("=" * 60)
    print("  Controls:")
    print("    [F8]  - Start Auto-Skip")
    print("    [F9]  - Pause Auto-Skip")
    print("    [F12] - Exit Program")
    print("=" * 60)
    print("\n  Waiting for input...\n")

    while True:
        current_time = perf_counter()

        # Handle pause state
        while main_status.status == "pause":
            sleep(0.5)
            current_time = perf_counter()  # Update time after pause
            last_f_press = current_time  # Reset timing after pause

        # Handle exit
        if main_status.status == "exit":
            break

        # Only proceed if Genshin Impact is active
        window = get_active_game_window()
        if window is None:
            option_was_available = False
            option_clicks_for_menu = 0
            option_next_click_at = 0.0
            sleep(0.5)
            continue

        origin_x, origin_y, screen_width, screen_height = window
        res = (screen_width, screen_height)

        # Check if dialogue is active (either playing or options available)
        option_rows = get_dialogue_option_rows()
        options_available = bool(option_rows)
        dialogue_active = options_available or is_dialogue_playing()

        if not dialogue_active:
            option_was_available = False
            option_clicks_for_menu = 0
            option_next_click_at = 0.0
            sleep(0.1)
            continue

        # Check if it's time for an occasional break
        if current_time - last_break_check > break_check_interval:
            last_break_check = current_time
            if should_take_break():
                break_duration = take_random_break()
                sleep(break_duration)
                # Reset timing after break
                last_f_press = perf_counter()
                next_f_interval = random_f_key_interval()
                continue

        if options_available:
            if not option_was_available:
                option_was_available = True
                option_clicks_for_menu = 0
                option_next_click_at = max(
                    current_time + 0.05,
                    last_option_click + 0.35,
                )

            should_click_option = (
                option_clicks_for_menu < 2
                and current_time >= option_next_click_at
            )
            if should_click_option:
                row = option_rows[-1]
                try:
                    if get_active_game_window() != window:
                        sleep(0.1)
                        continue

                    option_x = randint(row.click_left, row.click_right)
                    y_offset = max(
                        1,
                        min(height_adjust(8, res[1]), row.height // 4),
                    )
                    option_y = row.center_y + randint(-y_offset, y_offset)
                    move_cursor_smoothly(option_x, option_y)
                    sleep(uniform(0.04, 0.08))
                    if get_active_game_window() == window:
                        click()
                except Exception as e:
                    print(f"\n  Error selecting dialogue option: {e}")

                last_option_click = perf_counter()
                option_clicks_for_menu += 1
                if option_clicks_for_menu == 1:
                    option_next_click_at = last_option_click + uniform(0.9, 1.4)
                else:
                    option_next_click_at = float("inf")

            option_was_available = True
        else:
            option_was_available = False
            option_clicks_for_menu = 0
            option_next_click_at = 0.0

            # Check if it's time to press the interaction key
            if current_time - last_f_press >= next_f_interval:
                try:
                    press(CONFIRM_BUTTON)
                except Exception as e:
                    print(f"\n  Error pressing {CONFIRM_BUTTON} key: {e}")

                # Set up next press timing
                last_f_press = current_time
                next_f_interval = random_f_key_interval()

        # Small sleep to prevent excessive CPU usage
        sleep(0.05)


if __name__ == "__main__":
    Thread(target=main).start()

    with Listener(on_press=on_press) as listener:
        listener.join()
