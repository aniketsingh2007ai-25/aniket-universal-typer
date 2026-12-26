"""
Windows SendInput implementation of BaseInputBackend for Aniket Universal Typer.
Uses Python standard library ctypes and user32.SendInput directly (no third-party
dependencies). Preserves Unicode verbatim via KEYEVENTF_UNICODE including Hindi,
smart quotes, symbols, and non-BMP emoji (UTF-16 surrogate pairs).

Safety note: Respects Windows User Interface Privilege Isolation (UIPI). Does not
attempt to elevate privileges or bypass UIPI; surfaces clear error messages via
`last_error` when SendInput returns fewer events than submitted.
"""

import ctypes
import logging
import sys
import threading
import time
from typing import Dict, List, Optional, Set, Tuple

from .base import BaseInputBackend

logger = logging.getLogger("UniversalTyper.WindowsSendInput")

# Pointer-sized unsigned integer matching Win32 ULONG_PTR on both 32-bit and 64-bit
ULONG_PTR = ctypes.c_size_t
DWORD = ctypes.c_uint32
LONG = ctypes.c_int32
WORD = ctypes.c_uint16

# SendInput event types
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

# Keyboard flags
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

# Mouse flags
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x01000
WHEEL_DELTA = 120

# Common Win32 error code for UIPI / privilege denial
ERROR_ACCESS_DENIED = 5

# Virtual-Key Codes
VK_BACK = 0x08
VK_TAB = 0x09
VK_RETURN = 0x0D
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_CAPITAL = 0x14
VK_ESCAPE = 0x1B
VK_SPACE = 0x20
VK_PRIOR = 0x21   # Page Up
VK_NEXT = 0x22    # Page Down
VK_END = 0x23
VK_HOME = 0x24
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_INSERT = 0x2D
VK_DELETE = 0x2E
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_F1 = 0x70
VK_F2 = 0x71
VK_F3 = 0x72
VK_F4 = 0x73
VK_F5 = 0x74
VK_F6 = 0x75
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79
VK_F11 = 0x7A
VK_F12 = 0x7B
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LMENU = 0xA4
VK_RMENU = 0xA5

VK_NAME_MAP: Dict[str, int] = {
    "ESC": VK_ESCAPE, "ESCAPE": VK_ESCAPE,
    "ENTER": VK_RETURN, "RETURN": VK_RETURN,
    "BACKSPACE": VK_BACK, "BKSP": VK_BACK,
    "TAB": VK_TAB, "SPACE": VK_SPACE, "SPACEBAR": VK_SPACE,
    "CAPSLOCK": VK_CAPITAL,
    "CTRL": VK_CONTROL, "CONTROL": VK_CONTROL,
    "LEFTCTRL": VK_LCONTROL, "RIGHTCTRL": VK_RCONTROL,
    "SHIFT": VK_SHIFT, "LEFTSHIFT": VK_LSHIFT, "RIGHTSHIFT": VK_RSHIFT,
    "ALT": VK_MENU, "LEFTALT": VK_LMENU, "RIGHTALT": VK_RMENU,
    "WIN": VK_LWIN, "SUPER": VK_LWIN, "META": VK_LWIN, "RWIN": VK_RWIN,
    "UP": VK_UP, "DOWN": VK_DOWN, "LEFT": VK_LEFT, "RIGHT": VK_RIGHT,
    "HOME": VK_HOME, "END": VK_END,
    "PAGEUP": VK_PRIOR, "PGUP": VK_PRIOR,
    "PAGEDOWN": VK_NEXT, "PGDN": VK_NEXT,
    "INSERT": VK_INSERT, "DELETE": VK_DELETE, "DEL": VK_DELETE,
    "F1": VK_F1, "F2": VK_F2, "F3": VK_F3, "F4": VK_F4,
    "F5": VK_F5, "F6": VK_F6, "F7": VK_F7, "F8": VK_F8,
    "F9": VK_F9, "F10": VK_F10, "F11": VK_F11, "F12": VK_F12,
}

# Keys that require KEYEVENTF_EXTENDEDKEY on Windows
EXTENDED_VKS: Set[int] = {
    VK_PRIOR, VK_NEXT, VK_END, VK_HOME,
    VK_LEFT, VK_UP, VK_RIGHT, VK_DOWN,
    VK_INSERT, VK_DELETE,
    VK_RCONTROL, VK_RMENU,
    VK_LWIN, VK_RWIN,
}

MOUSE_BUTTON_FLAGS: Dict[str, Tuple[int, int]] = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
    "middle": (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP),
}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", LONG),
        ("dy", LONG),
        ("mouseData", DWORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", WORD),
        ("wScan", WORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", DWORD),
        ("wParamL", WORD),
        ("wParamH", WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_union",)
    _fields_ = [
        ("type", DWORD),
        ("_union", _INPUT_UNION),
    ]


def _make_key_input(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    return INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0),
    )


def _make_mouse_input(dx: int = 0, dy: int = 0, mouse_data: int = 0, flags: int = 0) -> INPUT:
    return INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(
            dx=dx,
            dy=dy,
            mouseData=ctypes.c_uint32(mouse_data).value,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        ),
    )


def _load_user32():
    if sys.platform != "win32":
        raise RuntimeError(
            f"WindowsSendInputBackend requires Windows (current platform: {sys.platform})."
        )
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendInput.argtypes = (ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int)
    user32.SendInput.restype = ctypes.c_uint
    if hasattr(user32, "VkKeyScanW"):
        user32.VkKeyScanW.argtypes = (ctypes.c_wchar,)
        user32.VkKeyScanW.restype = ctypes.c_short
    return user32


class WindowsSendInputBackend(BaseInputBackend):
    """
    Native Win32 SendInput backend for keyboard and mouse events on Windows 10/11.
    Accepts an optional injected `user32` handle for unit testing on non-Windows hosts.
    """

    def __init__(self, user32=None, get_last_error_fn=None, set_last_error_fn=None):
        self._lock = threading.RLock()
        self._closed = False
        self.last_error: Optional[str] = None

        self._user32 = user32 if user32 is not None else _load_user32()
        self._get_last_error = (
            get_last_error_fn
            if get_last_error_fn is not None
            else getattr(ctypes, "get_last_error", lambda: 0)
        )
        self._set_last_error = (
            set_last_error_fn
            if set_last_error_fn is not None
            else getattr(ctypes, "set_last_error", lambda _code: None)
        )

        # Track held keys as (vk, extended_flag) and held mouse buttons as button names
        self._pressed_keys: Set[Tuple[int, int]] = set()
        self._pressed_buttons: Set[str] = set()

        # Sub-pixel fractional remainder accumulator for smooth touchpad movement
        self._move_rem_x = 0.0
        self._move_rem_y = 0.0

        logger.info("Initialized WindowsSendInputBackend (SendInput ABI size=%d bytes)", ctypes.sizeof(INPUT))

    def _send_inputs(self, events: List[INPUT]) -> bool:
        if not events:
            return True
        count = len(events)
        arr = (INPUT * count)(*events)
        try:
            self._set_last_error(0)
            sent = int(self._user32.SendInput(count, arr, ctypes.sizeof(INPUT)))
        except Exception as e:
            self.last_error = f"SendInput API exception: {e}"
            logger.error(self.last_error)
            return False

        if sent != count:
            err_code = 0
            try:
                err_code = int(self._get_last_error() or 0)
            except Exception:
                pass
            if sent == 0 or err_code == ERROR_ACCESS_DENIED:
                uipi_note = (
                    " (blocked by UIPI if the target window runs as Administrator; "
                    "focus a standard window or run the receiver as Administrator)"
                )
            else:
                uipi_note = ""
            self.last_error = (
                f"SendInput inserted {sent}/{count} events (Win32 error {err_code}){uipi_note}"
            )
            logger.error(self.last_error)
            return False

        self.last_error = None
        return True

    def _resolve_vk(self, key: str) -> Optional[Tuple[int, int]]:
        """Resolve a protocol key name or single character to (vk_code, extended_flag)."""
        if not isinstance(key, str) or not key:
            return None
        upper = key.upper()
        if upper in VK_NAME_MAP:
            vk = VK_NAME_MAP[upper]
            return vk, (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0)

        if len(key) == 1:
            ch = key
            if "a" <= ch.lower() <= "z" or "0" <= ch <= "9":
                return ord(ch.upper()), 0
            vk_scan = getattr(self._user32, "VkKeyScanW", None)
            if vk_scan is not None:
                try:
                    res = int(vk_scan(ch))
                    if res != -1:
                        vk = res & 0xFF
                        if 0 < vk < 0xFF:
                            return vk, (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0)
                except Exception as e:
                    logger.debug("VkKeyScanW failed for %r: %s", ch, e)
        return None

    def mouse_move(self, dx: float, dy: float) -> None:
        with self._lock:
            if self._closed:
                return
            total_x = dx + self._move_rem_x
            total_y = dy + self._move_rem_y
            ix = int(round(total_x))
            iy = int(round(total_y))
            self._move_rem_x = total_x - ix
            self._move_rem_y = total_y - iy
            if ix == 0 and iy == 0:
                return
            self._send_inputs([_make_mouse_input(dx=ix, dy=iy, flags=MOUSEEVENTF_MOVE)])

    def mouse_button(self, button: str, down: bool) -> None:
        b_lower = button.lower() if isinstance(button, str) else ""
        flags = MOUSE_BUTTON_FLAGS.get(b_lower)
        if flags is None:
            self.last_error = f"Unsupported mouse button: {button!r}"
            logger.warning(self.last_error)
            return

        flag = flags[0] if down else flags[1]
        with self._lock:
            if self._closed:
                return
            ok = self._send_inputs([_make_mouse_input(flags=flag)])
            if ok:
                if down:
                    self._pressed_buttons.add(b_lower)
                else:
                    self._pressed_buttons.discard(b_lower)
            elif not down:
                self._pressed_buttons.discard(b_lower)

    def mouse_click(self, button: str = "left") -> None:
        self.mouse_button(button, True)
        time.sleep(0.015)
        self.mouse_button(button, False)

    def mouse_double_click(self, button: str = "left") -> None:
        self.mouse_click(button)
        time.sleep(0.08)
        self.mouse_click(button)

    def mouse_scroll(self, dx: int, dy: int) -> None:
        events: List[INPUT] = []
        if dy != 0:
            events.append(_make_mouse_input(mouse_data=int(dy) * WHEEL_DELTA, flags=MOUSEEVENTF_WHEEL))
        if dx != 0:
            events.append(_make_mouse_input(mouse_data=int(dx) * WHEEL_DELTA, flags=MOUSEEVENTF_HWHEEL))
        if not events:
            return
        with self._lock:
            if self._closed:
                return
            self._send_inputs(events)

    def key_down(self, key: str) -> None:
        resolved = self._resolve_vk(key)
        if resolved is None:
            self.last_error = f"Unknown key name: {key!r}"
            logger.warning(self.last_error)
            return
        vk, ext = resolved
        with self._lock:
            if self._closed:
                return
            if self._send_inputs([_make_key_input(vk=vk, flags=ext)]):
                self._pressed_keys.add((vk, ext))

    def key_up(self, key: str) -> None:
        resolved = self._resolve_vk(key)
        if resolved is None:
            self.last_error = f"Unknown key name: {key!r}"
            logger.warning(self.last_error)
            return
        vk, ext = resolved
        with self._lock:
            if self._closed:
                return
            self._send_inputs([_make_key_input(vk=vk, flags=ext | KEYEVENTF_KEYUP)])
            self._pressed_keys.discard((vk, ext))

    def key_tap(self, key: str) -> None:
        resolved = self._resolve_vk(key)
        if resolved is None:
            self.last_error = f"Unknown key name: {key!r}"
            logger.warning(self.last_error)
            return
        vk, ext = resolved
        with self._lock:
            if self._closed:
                return
            events = [
                _make_key_input(vk=vk, flags=ext),
                _make_key_input(vk=vk, flags=ext | KEYEVENTF_KEYUP),
            ]
            if not self._send_inputs(events):
                # Best-effort release if partial SendInput succeeded on key-down
                self._send_inputs([_make_key_input(vk=vk, flags=ext | KEYEVENTF_KEYUP)])
            self._pressed_keys.discard((vk, ext))

    def key_shortcut(self, modifiers: List[str], key: str) -> None:
        mod_vks = [r for m in modifiers if (r := self._resolve_vk(m)) is not None]
        main_vk = self._resolve_vk(key)
        if not mod_vks and main_vk is None:
            self.last_error = f"Unable to resolve shortcut modifiers={modifiers!r} key={key!r}"
            logger.warning(self.last_error)
            return

        with self._lock:
            if self._closed:
                return
            pressed_here: List[Tuple[int, int]] = []
            try:
                for vk, ext in mod_vks:
                    if self._send_inputs([_make_key_input(vk=vk, flags=ext)]):
                        self._pressed_keys.add((vk, ext))
                        pressed_here.append((vk, ext))
                    else:
                        return

                if main_vk is not None:
                    vk, ext = main_vk
                    tap_events = [
                        _make_key_input(vk=vk, flags=ext),
                        _make_key_input(vk=vk, flags=ext | KEYEVENTF_KEYUP),
                    ]
                    if not self._send_inputs(tap_events):
                        self._send_inputs([_make_key_input(vk=vk, flags=ext | KEYEVENTF_KEYUP)])
            finally:
                if pressed_here:
                    release_events = [
                        _make_key_input(vk=vk, flags=ext | KEYEVENTF_KEYUP)
                        for vk, ext in reversed(pressed_here)
                    ]
                    self._send_inputs(release_events)
                    for item in pressed_here:
                        self._pressed_keys.discard(item)

    def type_char(self, char: str) -> bool:
        if not isinstance(char, str) or len(char) != 1:
            self.last_error = f"Expected single character, got {char!r}"
            logger.warning(self.last_error)
            return False

        code = ord(char)
        if 0xD800 <= code <= 0xDFFF:
            self.last_error = f"Rejected lone UTF-16 surrogate code point: U+{code:04X}"
            logger.warning(self.last_error)
            return False

        # Control keys must use virtual keys so editors handle them reliably
        if char in ("\n", "\r"):
            events = [
                _make_key_input(vk=VK_RETURN),
                _make_key_input(vk=VK_RETURN, flags=KEYEVENTF_KEYUP),
            ]
        elif char == "\t":
            events = [
                _make_key_input(vk=VK_TAB),
                _make_key_input(vk=VK_TAB, flags=KEYEVENTF_KEYUP),
            ]
        elif char == "\b":
            events = [
                _make_key_input(vk=VK_BACK),
                _make_key_input(vk=VK_BACK, flags=KEYEVENTF_KEYUP),
            ]
        else:
            # Preserve all Unicode verbatim via UTF-16 code units (supports BMP & surrogate pairs)
            raw_utf16 = char.encode("utf-16-le")
            units = [
                int.from_bytes(raw_utf16[i:i + 2], "little")
                for i in range(0, len(raw_utf16), 2)
            ]
            events = [
                _make_key_input(vk=0, scan=unit, flags=KEYEVENTF_UNICODE)
                for unit in units
            ] + [
                _make_key_input(vk=0, scan=unit, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)
                for unit in units
            ]

        with self._lock:
            if self._closed:
                self.last_error = "WindowsSendInputBackend is closed"
                return False
            return self._send_inputs(events)

    def release_all(self) -> None:
        """Thread-safe, idempotent release of all tracked held keys and mouse buttons."""
        with self._lock:
            events: List[INPUT] = []
            for vk, ext in list(self._pressed_keys):
                events.append(_make_key_input(vk=vk, flags=ext | KEYEVENTF_KEYUP))
            self._pressed_keys.clear()

            for btn in list(self._pressed_buttons):
                flags = MOUSE_BUTTON_FLAGS.get(btn)
                if flags is not None:
                    events.append(_make_mouse_input(flags=flags[1]))
            self._pressed_buttons.clear()

            if events:
                self._send_inputs(events)

    def close(self) -> None:
        """Release any held inputs and mark backend closed (thread-safe, idempotent)."""
        with self._lock:
            if self._closed:
                return
            self.release_all()
            self._closed = True
            logger.info("Closed WindowsSendInputBackend")
