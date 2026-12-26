#!/usr/bin/env python3
"""
Mocked Windows SendInput backend tests runnable on Ubuntu/Linux.
Verifies ABI struct layout, Unicode/surrogate pair preservation, control keys,
shortcuts, mouse operations, thread safety, release_all/close idempotency,
partial SendInput / UIPI errors, API exceptions, and backend manager integration.
"""

import ctypes
import sys
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

RECEIVER_DIR = Path(__file__).resolve().parent.parent / "laptop-receiver"
if str(RECEIVER_DIR) not in sys.path:
    sys.path.insert(0, str(RECEIVER_DIR))

from input_backend import windows_sendinput as ws
from input_backend.manager import get_input_backend
from input_backend.windows_sendinput import (
    INPUT,
    INPUT_KEYBOARD,
    INPUT_MOUSE,
    KEYBDINPUT,
    KEYEVENTF_EXTENDEDKEY,
    KEYEVENTF_KEYUP,
    KEYEVENTF_UNICODE,
    MOUSEEVENTF_HWHEEL,
    MOUSEEVENTF_LEFTDOWN,
    MOUSEEVENTF_LEFTUP,
    MOUSEEVENTF_MIDDLEDOWN,
    MOUSEEVENTF_MIDDLEUP,
    MOUSEEVENTF_MOVE,
    MOUSEEVENTF_RIGHTDOWN,
    MOUSEEVENTF_RIGHTUP,
    MOUSEEVENTF_WHEEL,
    MOUSEINPUT,
    ULONG_PTR,
    VK_BACK,
    VK_CONTROL,
    VK_DELETE,
    VK_END,
    VK_HOME,
    VK_LEFT,
    VK_MENU,
    VK_NEXT,
    VK_PRIOR,
    VK_RCONTROL,
    VK_RETURN,
    VK_SHIFT,
    VK_TAB,
    WHEEL_DELTA,
    WindowsSendInputBackend,
)


class FakeUser32:
    def __init__(self):
        self.calls = []  # list of captured INPUT snapshots
        self.send_behavior = None  # optional callable(count, events) -> int
        self.vk_map = {";": 0xBA, "/": 0xBF}
        self._lock = threading.Lock()

    def SendInput(self, n_inputs, p_inputs, cb_size):
        assert cb_size == ctypes.sizeof(INPUT), f"Unexpected cbSize={cb_size}"
        captured = []
        for i in range(n_inputs):
            item = p_inputs[i]
            if item.type == INPUT_KEYBOARD:
                captured.append({
                    "type": INPUT_KEYBOARD,
                    "vk": item.ki.wVk,
                    "scan": item.ki.wScan,
                    "flags": item.ki.dwFlags,
                })
            elif item.type == INPUT_MOUSE:
                captured.append({
                    "type": INPUT_MOUSE,
                    "dx": item.mi.dx,
                    "dy": item.mi.dy,
                    "mouseData": ctypes.c_int32(item.mi.mouseData).value,
                    "flags": item.mi.dwFlags,
                })
            else:
                captured.append({"type": item.type})
        with self._lock:
            self.calls.append(captured)
        if self.send_behavior is not None:
            return self.send_behavior(n_inputs, captured)
        return n_inputs

    def VkKeyScanW(self, ch):
        return self.vk_map.get(ch, -1)

    def flat_events(self):
        with self._lock:
            return [e for batch in self.calls for e in batch]


class TestWindowsSendInputABI(unittest.TestCase):
    def test_struct_sizes_and_alignment(self):
        ptr_size = ctypes.sizeof(ctypes.c_void_p)
        self.assertEqual(ctypes.sizeof(ULONG_PTR), ptr_size)
        if ptr_size == 8:
            self.assertEqual(ctypes.sizeof(MOUSEINPUT), 32)
            self.assertEqual(ctypes.sizeof(KEYBDINPUT), 24)
            self.assertEqual(ctypes.sizeof(INPUT), 40)
            self.assertEqual(INPUT._union.offset, 8)
        elif ptr_size == 4:
            self.assertEqual(ctypes.sizeof(MOUSEINPUT), 24)
            self.assertEqual(ctypes.sizeof(KEYBDINPUT), 16)
            self.assertEqual(ctypes.sizeof(INPUT), 28)
            self.assertEqual(INPUT._union.offset, 4)


class TestWindowsSendInputBackend(unittest.TestCase):
    def setUp(self):
        self.user32 = FakeUser32()
        self.last_err = 0
        self.backend = WindowsSendInputBackend(
            user32=self.user32,
            get_last_error_fn=lambda: self.last_err,
            set_last_error_fn=lambda v: setattr(self, "last_err", v),
        )

    def test_unicode_verbatim_ascii_hindi_smart_quotes_symbols_emoji(self):
        samples = [
            ("A", [0x0041]),
            ("न", [0x0928]),
            ("म", [0x092E]),
            ("“", [0x201C]),
            ("”", [0x201D]),
            ("‘", [0x2018]),
            ("’", [0x2019]),
            ("—", [0x2014]),
            ("₹", [0x20B9]),
            ("€", [0x20AC]),
            ("🚀", [0xD83D, 0xDE80]),
        ]
        for ch, expected_units in samples:
            self.user32.calls.clear()
            self.assertTrue(self.backend.type_char(ch), f"Failed for {ch!r}")
            events = self.user32.flat_events()
            expected = (
                [{"type": INPUT_KEYBOARD, "vk": 0, "scan": u, "flags": KEYEVENTF_UNICODE} for u in expected_units]
                + [{"type": INPUT_KEYBOARD, "vk": 0, "scan": u, "flags": KEYEVENTF_UNICODE | KEYEVENTF_KEYUP} for u in expected_units]
            )
            self.assertEqual(events, expected, f"Mismatch for {ch!r}")

    def test_control_chars_newline_tab_backspace(self):
        cases = [
            ("\n", VK_RETURN),
            ("\r", VK_RETURN),
            ("\t", VK_TAB),
            ("\b", VK_BACK),
        ]
        for ch, vk in cases:
            self.user32.calls.clear()
            self.assertTrue(self.backend.type_char(ch))
            self.assertEqual(
                self.user32.flat_events(),
                [
                    {"type": INPUT_KEYBOARD, "vk": vk, "scan": 0, "flags": 0},
                    {"type": INPUT_KEYBOARD, "vk": vk, "scan": 0, "flags": KEYEVENTF_KEYUP},
                ],
            )

    def test_invalid_type_char_inputs(self):
        for bad in ("", "ab", "\ud83d", "\ude80", 123, None):
            self.assertFalse(self.backend.type_char(bad))
            self.assertIsNotNone(self.backend.last_error)

    def test_keyboard_keys_extended_flags_and_shortcuts(self):
        # Extended key tap
        for name, vk in (("LEFT", VK_LEFT), ("HOME", VK_HOME), ("END", VK_END),
                         ("PAGEUP", VK_PRIOR), ("PAGEDOWN", VK_NEXT), ("DELETE", VK_DELETE),
                         ("RIGHTCTRL", VK_RCONTROL)):
            self.user32.calls.clear()
            self.backend.key_tap(name)
            self.assertEqual(
                self.user32.flat_events(),
                [
                    {"type": INPUT_KEYBOARD, "vk": vk, "scan": 0, "flags": KEYEVENTF_EXTENDEDKEY},
                    {"type": INPUT_KEYBOARD, "vk": vk, "scan": 0, "flags": KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP},
                ],
            )

        # Ctrl+C shortcut
        self.user32.calls.clear()
        self.backend.key_shortcut(["CTRL"], "c")
        self.assertEqual(
            self.user32.flat_events(),
            [
                {"type": INPUT_KEYBOARD, "vk": VK_CONTROL, "scan": 0, "flags": 0},
                {"type": INPUT_KEYBOARD, "vk": ord("C"), "scan": 0, "flags": 0},
                {"type": INPUT_KEYBOARD, "vk": ord("C"), "scan": 0, "flags": KEYEVENTF_KEYUP},
                {"type": INPUT_KEYBOARD, "vk": VK_CONTROL, "scan": 0, "flags": KEYEVENTF_KEYUP},
            ],
        )

        # Alt+Tab & VkKeyScanW punctuation shortcut (Ctrl+/)
        self.user32.calls.clear()
        self.backend.key_shortcut(["ALT"], "TAB")
        self.assertEqual([e["vk"] for e in self.user32.flat_events()], [VK_MENU, VK_TAB, VK_TAB, VK_MENU])

        self.user32.calls.clear()
        self.backend.key_shortcut(["CTRL"], "/")
        self.assertEqual([e["vk"] for e in self.user32.flat_events()], [VK_CONTROL, 0xBF, 0xBF, VK_CONTROL])

    def test_shortcut_releases_held_modifiers_on_main_key_failure(self):
        self.backend.key_down("SHIFT")
        # Fail only the 2-event tap batch (main key 'c')
        self.user32.send_behavior = lambda n, _e: 0 if n == 2 else n
        self.backend.key_shortcut(["CTRL"], "c")
        # CTRL from shortcut must have been released, SHIFT from prior key_down remains tracked
        self.assertEqual(self.backend._pressed_keys, {(VK_SHIFT, 0)})
        self.user32.send_behavior = None
        self.backend.release_all()
        self.assertEqual(self.backend._pressed_keys, set())

    def test_mouse_operations_and_fractional_move(self):
        # Fractional moves accumulate smoothly
        self.backend.mouse_move(0.4, 0.3)
        self.assertEqual(self.user32.flat_events(), [])
        self.backend.mouse_move(0.4, 0.4)
        self.assertEqual(
            self.user32.flat_events(),
            [{"type": INPUT_MOUSE, "dx": 1, "dy": 1, "mouseData": 0, "flags": MOUSEEVENTF_MOVE}],
        )

        self.user32.calls.clear()
        self.backend.mouse_button("left", True)
        self.backend.mouse_button("right", True)
        self.backend.mouse_button("middle", True)
        self.assertEqual(
            [e["flags"] for e in self.user32.flat_events()],
            [MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_MIDDLEDOWN],
        )

        self.user32.calls.clear()
        self.backend.mouse_click("left")
        self.assertEqual([e["flags"] for e in self.user32.flat_events()], [MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP])

        self.user32.calls.clear()
        self.backend.mouse_double_click("left")
        self.assertEqual(
            [e["flags"] for e in self.user32.flat_events()],
            [MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP],
        )

        self.user32.calls.clear()
        self.backend.mouse_scroll(2, -3)
        self.assertEqual(
            self.user32.flat_events(),
            [
                {"type": INPUT_MOUSE, "dx": 0, "dy": 0, "mouseData": -3 * WHEEL_DELTA, "flags": MOUSEEVENTF_WHEEL},
                {"type": INPUT_MOUSE, "dx": 0, "dy": 0, "mouseData": 2 * WHEEL_DELTA, "flags": MOUSEEVENTF_HWHEEL},
            ],
        )

    def test_release_all_and_close_are_idempotent(self):
        self.backend.key_down("CTRL")
        self.backend.key_down("LEFT")  # extended key
        self.backend.mouse_button("right", True)
        self.user32.calls.clear()

        self.backend.release_all()
        released = self.user32.flat_events()
        self.assertEqual(len(released), 3)
        self.assertIn({"type": INPUT_KEYBOARD, "vk": VK_CONTROL, "scan": 0, "flags": KEYEVENTF_KEYUP}, released)
        self.assertIn({"type": INPUT_KEYBOARD, "vk": VK_LEFT, "scan": 0, "flags": KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP}, released)
        self.assertIn({"type": INPUT_MOUSE, "dx": 0, "dy": 0, "mouseData": 0, "flags": MOUSEEVENTF_RIGHTUP}, released)

        # Second release_all emits nothing
        self.user32.calls.clear()
        self.backend.release_all()
        self.assertEqual(self.user32.flat_events(), [])

        # close() releases any remaining inputs, blocks future input, and is idempotent
        self.backend.key_down("SHIFT")
        self.user32.calls.clear()
        self.backend.close()
        self.assertEqual(len(self.user32.flat_events()), 1)
        self.user32.calls.clear()
        self.backend.close()
        self.assertEqual(self.user32.flat_events(), [])
        self.assertFalse(self.backend.type_char("a"))
        self.assertIn("closed", self.backend.last_error.lower())

    def test_partial_sendinput_uipi_error_and_api_exception(self):
        # Simulate UIPI block: SendInput returns 0 with ERROR_ACCESS_DENIED (5)
        def uipi_block(_n, _e):
            self.last_err = 5
            return 0

        self.user32.send_behavior = uipi_block
        self.assertFalse(self.backend.type_char("x"))
        self.assertIn("0/2", self.backend.last_error)
        self.assertIn("5", self.backend.last_error)
        self.assertIn("UIPI", self.backend.last_error)

        # Partial SendInput on emoji surrogate pair (1/4 events inserted)
        def partial(_n, _e):
            self.last_err = 0
            return 1

        self.user32.send_behavior = partial
        self.assertFalse(self.backend.type_char("🚀"))
        self.assertIn("1/4", self.backend.last_error)

        # SendInput raising an unexpected API exception
        def explode(_n, _e):
            raise OSError("kernel failure")

        self.user32.send_behavior = explode
        self.assertFalse(self.backend.type_char("z"))
        self.assertIn("kernel failure", self.backend.last_error)

    def test_thread_safety_concurrent_operations(self):
        errors = []

        def worker(idx):
            try:
                for i in range(50):
                    self.backend.type_char("a" if i % 2 == 0 else "🚀")
                    self.backend.mouse_move(1.2, -0.7)
                    self.backend.key_tap("ENTER")
                    if i % 10 == 0:
                        self.backend.key_down("SHIFT")
                        self.backend.release_all()
            except Exception as e:
                errors.append((idx, e))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5.0)

        self.assertEqual(errors, [])
        self.backend.release_all()
        self.assertEqual(self.backend._pressed_keys, set())
        self.assertEqual(self.backend._pressed_buttons, set())

    def test_manager_initializes_windows_backend_and_does_not_fallback_on_error(self):
        fake_backend = mock.MagicMock(spec=WindowsSendInputBackend)
        with mock.patch("input_backend.manager.sys.platform", "win32"):
            with mock.patch.object(ws, "WindowsSendInputBackend", return_value=fake_backend):
                self.assertIs(get_input_backend(force_mock=False), fake_backend)

            with mock.patch.object(ws, "WindowsSendInputBackend", side_effect=OSError("user32 missing")):
                with self.assertRaises(RuntimeError) as ctx:
                    get_input_backend(force_mock=False)
                self.assertIn("user32 missing", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
