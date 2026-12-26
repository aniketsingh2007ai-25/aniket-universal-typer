"""
Linux uinput implementation of BaseInputBackend for Aniket Universal Typer.
Works natively on Ubuntu Wayland (GNOME, Sway, KDE) and X11 by creating a
kernel-level virtual input device via /dev/uinput.
"""

import os
import time
import fcntl
import struct
import threading
import logging
from typing import List, Dict, Tuple, Optional, Set
from .base import BaseInputBackend

logger = logging.getLogger("UniversalTyper.UInput")

# Linux Input Event Constants
EV_SYN = 0x00
EV_KEY = 0x01
EV_REL = 0x02

SYN_REPORT = 0

# Relative axes
REL_X = 0x00
REL_Y = 0x01
REL_HWHEEL = 0x06
REL_WHEEL = 0x08

# Mouse buttons
BTN_LEFT = 0x110
BTN_RIGHT = 0x111
BTN_MIDDLE = 0x112

# Standard Keycodes
KEY_RESERVED = 0
KEY_ESC = 1
KEY_1 = 2
KEY_2 = 3
KEY_3 = 4
KEY_4 = 5
KEY_5 = 6
KEY_6 = 7
KEY_7 = 8
KEY_8 = 9
KEY_9 = 10
KEY_0 = 11
KEY_MINUS = 12
KEY_EQUAL = 13
KEY_BACKSPACE = 14
KEY_TAB = 15
KEY_Q = 16
KEY_W = 17
KEY_E = 18
KEY_R = 19
KEY_T = 20
KEY_Y = 21
KEY_U = 22
KEY_I = 23
KEY_O = 24
KEY_P = 25
KEY_LEFTBRACE = 26
KEY_RIGHTBRACE = 27
KEY_ENTER = 28
KEY_LEFTCTRL = 29
KEY_A = 30
KEY_S = 31
KEY_D = 32
KEY_F = 33
KEY_G = 34
KEY_H = 35
KEY_J = 36
KEY_K = 37
KEY_L = 38
KEY_SEMICOLON = 39
KEY_APOSTROPHE = 40
KEY_GRAVE = 41
KEY_LEFTSHIFT = 42
KEY_BACKSLASH = 43
KEY_Z = 44
KEY_X = 45
KEY_C = 46
KEY_V = 47
KEY_B = 48
KEY_N = 49
KEY_M = 50
KEY_COMMA = 51
KEY_DOT = 52
KEY_SLASH = 53
KEY_RIGHTSHIFT = 54
KEY_LEFTALT = 56
KEY_SPACE = 57
KEY_CAPSLOCK = 58
KEY_F1 = 59
KEY_F2 = 60
KEY_F3 = 61
KEY_F4 = 62
KEY_F5 = 63
KEY_F6 = 64
KEY_F7 = 65
KEY_F8 = 66
KEY_F9 = 67
KEY_F10 = 68
KEY_F11 = 87
KEY_F12 = 88
KEY_RIGHTCTRL = 97
KEY_RIGHTALT = 100
KEY_HOME = 102
KEY_UP = 103
KEY_PAGEUP = 104
KEY_LEFT = 105
KEY_RIGHT = 106
KEY_END = 107
KEY_DOWN = 108
KEY_PAGEDOWN = 109
KEY_INSERT = 110
KEY_DELETE = 111

# Ioctls
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502

# Key name lookup
KEY_NAME_MAP: Dict[str, int] = {
    "ESC": KEY_ESC, "ESCAPE": KEY_ESC,
    "ENTER": KEY_ENTER, "RETURN": KEY_ENTER,
    "BACKSPACE": KEY_BACKSPACE, "TAB": KEY_TAB,
    "SPACE": KEY_SPACE, "CAPSLOCK": KEY_CAPSLOCK,
    "CTRL": KEY_LEFTCTRL, "LEFTCTRL": KEY_LEFTCTRL, "RIGHTCTRL": KEY_RIGHTCTRL,
    "SHIFT": KEY_LEFTSHIFT, "LEFTSHIFT": KEY_LEFTSHIFT, "RIGHTSHIFT": KEY_RIGHTSHIFT,
    "ALT": KEY_LEFTALT, "LEFTALT": KEY_LEFTALT, "RIGHTALT": KEY_RIGHTALT,
    "UP": KEY_UP, "DOWN": KEY_DOWN, "LEFT": KEY_LEFT, "RIGHT": KEY_RIGHT,
    "HOME": KEY_HOME, "END": KEY_END, "PAGEUP": KEY_PAGEUP, "PAGEDOWN": KEY_PAGEDOWN,
    "INSERT": KEY_INSERT, "DELETE": KEY_DELETE,
    "F1": KEY_F1, "F2": KEY_F2, "F3": KEY_F3, "F4": KEY_F4,
    "F5": KEY_F5, "F6": KEY_F6, "F7": KEY_F7, "F8": KEY_F8,
    "F9": KEY_F9, "F10": KEY_F10, "F11": KEY_F11, "F12": KEY_F12,
}

# Mapping printable character to (keycode, requires_shift)
CHAR_MAP: Dict[str, Tuple[int, bool]] = {
    'a': (KEY_A, False), 'A': (KEY_A, True),
    'b': (KEY_B, False), 'B': (KEY_B, True),
    'c': (KEY_C, False), 'C': (KEY_C, True),
    'd': (KEY_D, False), 'D': (KEY_D, True),
    'e': (KEY_E, False), 'E': (KEY_E, True),
    'f': (KEY_F, False), 'F': (KEY_F, True),
    'g': (KEY_G, False), 'G': (KEY_G, True),
    'h': (KEY_H, False), 'H': (KEY_H, True),
    'i': (KEY_I, False), 'I': (KEY_I, True),
    'j': (KEY_J, False), 'J': (KEY_J, True),
    'k': (KEY_K, False), 'K': (KEY_K, True),
    'l': (KEY_L, False), 'L': (KEY_L, True),
    'm': (KEY_M, False), 'M': (KEY_M, True),
    'n': (KEY_N, False), 'N': (KEY_N, True),
    'o': (KEY_O, False), 'O': (KEY_O, True),
    'p': (KEY_P, False), 'P': (KEY_P, True),
    'q': (KEY_Q, False), 'Q': (KEY_Q, True),
    'r': (KEY_R, False), 'R': (KEY_R, True),
    's': (KEY_S, False), 'S': (KEY_S, True),
    't': (KEY_T, False), 'T': (KEY_T, True),
    'u': (KEY_U, False), 'U': (KEY_U, True),
    'v': (KEY_V, False), 'V': (KEY_V, True),
    'w': (KEY_W, False), 'W': (KEY_W, True),
    'x': (KEY_X, False), 'X': (KEY_X, True),
    'y': (KEY_Y, False), 'Y': (KEY_Y, True),
    'z': (KEY_Z, False), 'Z': (KEY_Z, True),

    '0': (KEY_0, False), ')': (KEY_0, True),
    '1': (KEY_1, False), '!': (KEY_1, True),
    '2': (KEY_2, False), '@': (KEY_2, True),
    '3': (KEY_3, False), '#': (KEY_3, True),
    '4': (KEY_4, False), '$': (KEY_4, True),
    '5': (KEY_5, False), '%': (KEY_5, True),
    '6': (KEY_6, False), '^': (KEY_6, True),
    '7': (KEY_7, False), '&': (KEY_7, True),
    '8': (KEY_8, False), '*': (KEY_8, True),
    '9': (KEY_9, False), '(': (KEY_9, True),

    ' ': (KEY_SPACE, False),
    '\t': (KEY_TAB, False),
    '\n': (KEY_ENTER, False),
    '\r': (KEY_ENTER, False),

    '-': (KEY_MINUS, False), '_': (KEY_MINUS, True),
    '=': (KEY_EQUAL, False), '+': (KEY_EQUAL, True),
    '[': (KEY_LEFTBRACE, False), '{': (KEY_LEFTBRACE, True),
    ']': (KEY_RIGHTBRACE, False), '}': (KEY_RIGHTBRACE, True),
    '\\': (KEY_BACKSLASH, False), '|': (KEY_BACKSLASH, True),
    ';': (KEY_SEMICOLON, False), ':': (KEY_SEMICOLON, True),
    "'": (KEY_APOSTROPHE, False), '"': (KEY_APOSTROPHE, True),
    '`': (KEY_GRAVE, False), '~': (KEY_GRAVE, True),
    ',': (KEY_COMMA, False), '<': (KEY_COMMA, True),
    '.': (KEY_DOT, False), '>': (KEY_DOT, True),
    '/': (KEY_SLASH, False), '?': (KEY_SLASH, True),
}


class LinuxUInputBackend(BaseInputBackend):
    """
    Direct virtual input device controller using Linux /dev/uinput ioctls.
    Requires read/write access to /dev/uinput.
    """

    def __init__(self, dev_path: str = "/dev/uinput"):
        self.dev_path = dev_path
        self.fd: Optional[int] = None
        self.last_error: Optional[str] = None
        self._lock = threading.RLock()
        self._pressed_keys: Set[int] = set()
        self._pressed_buttons: Set[int] = set()
        self._init_device()

    def _init_device(self) -> None:
        try:
            self.fd = os.open(self.dev_path, os.O_WRONLY | os.O_NONBLOCK)
        except PermissionError:
            raise PermissionError(
                f"Permission denied accessing {self.dev_path}.\n"
                "To grant non-root access, run:\n"
                "  echo 'KERNEL==\"uinput\", SUBSYSTEM==\"misc\", TAG+=\"uaccess\"' | sudo tee /etc/udev/rules.d/99-uinput.rules\n"
                "  sudo udevadm trigger\n"
                "Or run the receiver with sudo."
            )
        except FileNotFoundError:
            raise FileNotFoundError(f"{self.dev_path} not found. Is uinput kernel module loaded?")

        # 1. Enable Event types
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_SYN)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)

        # 2. Enable Relative axes for mouse
        fcntl.ioctl(self.fd, UI_SET_RELBIT, REL_X)
        fcntl.ioctl(self.fd, UI_SET_RELBIT, REL_Y)
        fcntl.ioctl(self.fd, UI_SET_RELBIT, REL_WHEEL)
        fcntl.ioctl(self.fd, UI_SET_RELBIT, REL_HWHEEL)

        # 3. Enable Mouse buttons
        fcntl.ioctl(self.fd, UI_SET_KEYBIT, BTN_LEFT)
        fcntl.ioctl(self.fd, UI_SET_KEYBIT, BTN_RIGHT)
        fcntl.ioctl(self.fd, UI_SET_KEYBIT, BTN_MIDDLE)

        # 4. Enable Keyboard keys
        for keycode in range(1, 128):
            try:
                fcntl.ioctl(self.fd, UI_SET_KEYBIT, keycode)
            except OSError:
                pass

        # 5. Setup user dev struct
        # struct uinput_user_dev:
        # char name[80]; struct input_id id (bustype, vendor, product, version: 4 x uint16);
        # uint32 ff_effects_max; int32 absmax[64], absmin[64], absfuzz[64], absflat[64];
        name = b"Aniket Universal Typer Virtual Device"
        uinput_user_dev_format = "80s HHHH I 64i 64i 64i 64i"
        name_padded = name.ljust(80, b'\x00')
        dev_struct = struct.pack(
            uinput_user_dev_format,
            name_padded,
            0x03,  # BUS_USB
            0x1234,  # Vendor ID
            0x5678,  # Product ID
            1,       # Version
            0,       # ff_effects_max
            *( [0] * (64 * 4) )  # abs arrays
        )

        os.write(self.fd, dev_struct)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        # Allow kernel device creation settle
        time.sleep(0.1)
        logger.info("Created virtual uinput device: %s", name.decode())

    def _emit(self, event_type: int, code: int, value: int) -> None:
        if self.fd is None:
            raise OSError("uinput device is closed")
        # struct input_event: timeval (tv_sec: long, tv_usec: long), type: uint16, code: uint16, value: int32
        event_struct = struct.pack("llHHi", 0, 0, event_type, code, value)
        os.write(self.fd, event_struct)

    def _sync(self) -> None:
        self._emit(EV_SYN, SYN_REPORT, 0)

    def mouse_move(self, dx: float, dy: float) -> None:
        idx = int(round(dx))
        idy = int(round(dy))
        if idx == 0 and idy == 0:
            return
        with self._lock:
            if self.fd is None:
                return
            try:
                if idx != 0:
                    self._emit(EV_REL, REL_X, idx)
                if idy != 0:
                    self._emit(EV_REL, REL_Y, idy)
                self._sync()
            except OSError as e:
                self.last_error = str(e)
                logger.error("uinput mouse_move error: %s", e)

    def mouse_button(self, button: str, down: bool) -> None:
        btn_code = BTN_LEFT
        b_lower = button.lower()
        if b_lower == "right":
            btn_code = BTN_RIGHT
        elif b_lower == "middle":
            btn_code = BTN_MIDDLE

        val = 1 if down else 0
        with self._lock:
            if self.fd is None:
                return
            try:
                self._emit(EV_KEY, btn_code, val)
                self._sync()
                if down:
                    self._pressed_buttons.add(btn_code)
                else:
                    self._pressed_buttons.discard(btn_code)
            except OSError as e:
                self.last_error = str(e)
                logger.error("uinput mouse_button error: %s", e)

    def mouse_click(self, button: str = "left") -> None:
        self.mouse_button(button, True)
        time.sleep(0.015)
        self.mouse_button(button, False)

    def mouse_double_click(self, button: str = "left") -> None:
        self.mouse_click(button)
        time.sleep(0.08)
        self.mouse_click(button)

    def mouse_scroll(self, dx: int, dy: int) -> None:
        if dy == 0 and dx == 0:
            return
        with self._lock:
            if self.fd is None:
                return
            try:
                if dy != 0:
                    # Positive dy scrolls up in most Linux setups
                    self._emit(EV_REL, REL_WHEEL, dy)
                if dx != 0:
                    self._emit(EV_REL, REL_HWHEEL, dx)
                self._sync()
            except OSError as e:
                self.last_error = str(e)
                logger.error("uinput mouse_scroll error: %s", e)

    def key_down(self, key: str) -> None:
        code = self._resolve_keycode(key)
        if not code:
            return
        with self._lock:
            if self.fd is None:
                return
            try:
                self._emit(EV_KEY, code, 1)
                self._sync()
                self._pressed_keys.add(code)
            except OSError as e:
                self.last_error = str(e)
                logger.error("uinput key_down error: %s", e)

    def key_up(self, key: str) -> None:
        code = self._resolve_keycode(key)
        if not code:
            return
        with self._lock:
            if self.fd is None:
                return
            try:
                self._emit(EV_KEY, code, 0)
                self._sync()
                self._pressed_keys.discard(code)
            except OSError as e:
                self.last_error = str(e)
                logger.error("uinput key_up error: %s", e)

    def key_tap(self, key: str) -> None:
        code = self._resolve_keycode(key)
        if not code:
            return
        with self._lock:
            if self.fd is None:
                return
            try:
                self._emit(EV_KEY, code, 1)
                self._sync()
                self._pressed_keys.add(code)
                time.sleep(0.005)
                self._emit(EV_KEY, code, 0)
                self._sync()
                self._pressed_keys.discard(code)
            except OSError as e:
                self.last_error = str(e)
                logger.error("uinput key_tap error: %s", e)

    def key_shortcut(self, modifiers: List[str], key: str) -> None:
        mod_codes = [c for m in modifiers if (c := self._resolve_keycode(m))]
        main_code = self._resolve_keycode(key)
        if not mod_codes and not main_code:
            return

        with self._lock:
            if self.fd is None:
                return
            pressed_here: List[int] = []
            try:
                for mc in mod_codes:
                    self._emit(EV_KEY, mc, 1)
                    self._pressed_keys.add(mc)
                    pressed_here.append(mc)
                if mod_codes:
                    self._sync()

                if main_code:
                    self._emit(EV_KEY, main_code, 1)
                    self._pressed_keys.add(main_code)
                    self._sync()
                    time.sleep(0.01)
                    self._emit(EV_KEY, main_code, 0)
                    self._pressed_keys.discard(main_code)
                    self._sync()
            except OSError as e:
                self.last_error = str(e)
                logger.error("uinput key_shortcut error: %s", e)
            finally:
                for mc in reversed(pressed_here):
                    try:
                        self._emit(EV_KEY, mc, 0)
                        self._pressed_keys.discard(mc)
                    except OSError:
                        pass
                if pressed_here:
                    try:
                        self._sync()
                    except OSError:
                        pass

    def type_char(self, char: str) -> bool:
        if not isinstance(char, str) or len(char) != 1:
            self.last_error = f"Expected single character, got {char!r}"
            logger.warning(self.last_error)
            return False

        # Normalize common typographic substitutes for coding accuracy
        if char == '\u00a0':
            char = ' '
        elif char in ('\u201c', '\u201d'):
            char = '"'
        elif char in ('\u2018', '\u2019'):
            char = "'"
        elif char in ('\u2013', '\u2014'):
            char = '-'

        with self._lock:
            if self.fd is None:
                self.last_error = "uinput device is not open"
                return False

            if char in CHAR_MAP:
                code, shift = CHAR_MAP[char]
                shift_held = False
                key_held = False
                try:
                    if shift:
                        self._emit(EV_KEY, KEY_LEFTSHIFT, 1)
                        self._pressed_keys.add(KEY_LEFTSHIFT)
                        shift_held = True
                        self._sync()
                        time.sleep(0.006)
                    self._emit(EV_KEY, code, 1)
                    self._pressed_keys.add(code)
                    key_held = True
                    self._sync()
                    time.sleep(0.012)  # Maintain stable keypress duration
                    self._emit(EV_KEY, code, 0)
                    self._pressed_keys.discard(code)
                    key_held = False
                    self._sync()
                    if shift:
                        time.sleep(0.006)
                        self._emit(EV_KEY, KEY_LEFTSHIFT, 0)
                        self._pressed_keys.discard(KEY_LEFTSHIFT)
                        shift_held = False
                        self._sync()
                    return True
                except OSError as e:
                    self.last_error = f"uinput write failed: {e}"
                    logger.error(self.last_error)
                    try:
                        if key_held:
                            self._emit(EV_KEY, code, 0)
                            self._pressed_keys.discard(code)
                        if shift_held:
                            self._emit(EV_KEY, KEY_LEFTSHIFT, 0)
                            self._pressed_keys.discard(KEY_LEFTSHIFT)
                        self._sync()
                    except OSError:
                        pass
                    return False
            else:
                # Type Unicode using Ctrl+Shift+U <hex> Enter sequence (Linux standard)
                hex_val = f"{ord(char):x}"
                return self._type_unicode_hex(hex_val)

    def _type_unicode_hex(self, hex_val: str) -> bool:
        try:
            # Press Ctrl+Shift+U
            self._emit(EV_KEY, KEY_LEFTCTRL, 1)
            self._emit(EV_KEY, KEY_LEFTSHIFT, 1)
            self._sync()
            self._emit(EV_KEY, KEY_U, 1)
            self._sync()
            self._emit(EV_KEY, KEY_U, 0)
            self._emit(EV_KEY, KEY_LEFTSHIFT, 0)
            self._emit(EV_KEY, KEY_LEFTCTRL, 0)
            self._sync()

            time.sleep(0.01)
            # Type the hex digits
            for h in hex_val:
                if h in CHAR_MAP:
                    code, _ = CHAR_MAP[h]
                    self._emit(EV_KEY, code, 1)
                    self._sync()
                    self._emit(EV_KEY, code, 0)
                    self._sync()

            # Press Enter
            self._emit(EV_KEY, KEY_ENTER, 1)
            self._sync()
            self._emit(EV_KEY, KEY_ENTER, 0)
            self._sync()
            return True
        except OSError as e:
            self.last_error = f"uinput unicode write failed: {e}"
            logger.error(self.last_error)
            return False

    def release_all(self) -> None:
        with self._lock:
            if self.fd is None:
                self._pressed_keys.clear()
                self._pressed_buttons.clear()
                return
            changed = False
            for code in list(self._pressed_keys):
                try:
                    self._emit(EV_KEY, code, 0)
                    changed = True
                except OSError:
                    pass
            self._pressed_keys.clear()
            for btn in list(self._pressed_buttons):
                try:
                    self._emit(EV_KEY, btn, 0)
                    changed = True
                except OSError:
                    pass
            self._pressed_buttons.clear()
            if changed:
                try:
                    self._sync()
                except OSError:
                    pass

    def _resolve_keycode(self, key: str) -> Optional[int]:
        upper = key.upper()
        if upper in KEY_NAME_MAP:
            return KEY_NAME_MAP[upper]
        if len(key) == 1 and key.lower() in CHAR_MAP:
            return CHAR_MAP[key.lower()][0]
        return None

    def close(self) -> None:
        with self._lock:
            if self.fd is not None:
                self.release_all()
                try:
                    fcntl.ioctl(self.fd, UI_DEV_DESTROY)
                    os.close(self.fd)
                    logger.info("Destroyed virtual uinput device")
                except Exception as e:
                    logger.error("Error closing uinput device: %s", e)
                self.fd = None
