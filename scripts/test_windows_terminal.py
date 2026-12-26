#!/usr/bin/env python3
"""
Tests for Windows terminal receiver entrypoint (windows_receiver.py)
and cross-platform terminal status display (ui/status_display.py).
"""

import io
import logging
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

RECEIVER_DIR = Path(__file__).resolve().parent.parent / "laptop-receiver"
if str(RECEIVER_DIR) not in sys.path:
    sys.path.insert(0, str(RECEIVER_DIR))

from core.config import AppConfig, load_config, save_config
from core.protocol import (
    MSG_AUTH,
    MSG_AUTH_OK,
    MSG_HELLO,
    MSG_TYPING_COMPLETE,
    MSG_TYPING_START,
    LineStreamBuffer,
    decode_message_bytes,
    encode_message,
)
from input_backend.mock_backend import MockInputBackend
from ui import status_display as sd
import windows_receiver as wr


class AsciiStream(io.StringIO):
    encoding = "ascii"

    def isatty(self):
        return False

    def write(self, s):
        s.encode("ascii")  # Raises UnicodeEncodeError if non-ASCII slips through
        return super().write(s)


class TestStatusDisplay(unittest.TestCase):
    def tearDown(self):
        sd.refresh_terminal_capabilities()

    def test_ansi_disabled_for_non_tty_and_no_color(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            sd.refresh_terminal_capabilities(force_ansi=sd._supports_ansi(), force_unicode=False)
        self.assertFalse(sd._ANSI)
        self.assertEqual(sd.CYAN, "")
        self.assertEqual(sd.RESET, "")

    def test_windows_terminal_vt_detection(self):
        fake_tty = mock.MagicMock()
        fake_tty.isatty.return_value = True
        with mock.patch.object(sys, "stdout", fake_tty), \
             mock.patch.object(sys, "platform", "win32"), \
             mock.patch.dict(os.environ, {"WT_SESSION": "abc-123"}, clear=False):
            os.environ.pop("NO_COLOR", None)
            self.assertTrue(sd._supports_ansi())

    def test_legacy_ascii_console_fallback_zero_escapes_and_readable(self):
        out = AsciiStream()
        err = AsciiStream()
        sd.refresh_terminal_capabilities(force_ansi=False, force_unicode=False)
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
            sd.print_banner(
                name="WinLaptop",
                ip="192.168.1.50",
                port=54322,
                pin="4321",
                bt_status="Disabled on Windows (Wi-Fi mode)",
                backend_name="WindowsSendInputBackend",
                local_ips=["192.168.1.50", "10.0.0.2"],
                status_text="Running (Listening)",
                log_path="C:\\AppData\\receiver.log",
                show_firewall_hint=True,
            )
            sd.print_status_change("CONNECTED", "Pixel 8 (192.168.1.25)")
            sd.print_typing_event({"type": "TYPING_COUNTDOWN", "seconds_remaining": 2, "total_seconds": 2})
            sd.print_typing_event({"type": "TYPING_PROGRESS", "typed_chars": 5, "total_chars": 10, "percent": 50})
            sd.print_typing_event({"type": "TYPING_PAUSED"})
            sd.print_typing_event({"type": "TYPING_RESUMED"})
            sd.print_typing_event({"type": "TYPING_STOPPED"})
            sd.print_typing_event({"type": "TYPING_COMPLETE", "total_chars": 10, "elapsed_seconds": 1.2})
            sd.print_typing_event({"type": "TYPING_ERROR", "message": "UIPI blocked 🚀"})
            sd.print_status_change("DISCONNECTED", None)
            sd.print_error("Bind failed 🚀")

        stdout_text = out.getvalue()
        stderr_text = err.getvalue()
        self.assertNotIn("\033[", stdout_text)
        self.assertNotIn("\033[", stderr_text)
        for token in (
            "ANIKET UNIVERSAL TYPER",
            "Running (Listening)",
            "192.168.1.50",
            "10.0.0.2",
            "54322",
            "4321",
            "Connected Device:",
            "C:\\AppData\\receiver.log",
            "Firewall tip:",
            "[CONNECTED]",
            "Pixel 8",
            "50%",
            "Complete: 10 chars in 1.2s.",
            "[DISCONNECTED]",
        ):
            self.assertIn(token, stdout_text)
        self.assertIn("[TYPING ERROR]", stderr_text)
        self.assertIn("[ERROR]", stderr_text)


class TestWindowsTerminalEntrypoint(unittest.TestCase):
    def setUp(self):
        self._orig_handlers = list(logging.getLogger().handlers)
        sd.refresh_terminal_capabilities(force_ansi=False, force_unicode=False)

    def tearDown(self):
        root = logging.getLogger()
        for h in list(root.handlers):
            if h not in self._orig_handlers:
                root.removeHandler(h)
                h.close()
        sd.refresh_terminal_capabilities()

    def test_no_gui_or_linux_modules_imported_on_simulated_win32(self):
        script = (
            "import sys, types\n"
            f"sys.path.insert(0, {str(RECEIVER_DIR)!r})\n"
            "sys.modules['fcntl'] = None\n"
            "sys.modules['_winapi'] = types.ModuleType('_winapi')\n"
            "sys.platform = 'win32'\n"
            "import windows_receiver\n"
            "assert 'tkinter' not in sys.modules\n"
            "assert 'pystray' not in sys.modules\n"
            "assert 'input_backend.linux_uinput' not in sys.modules\n"
            "print('WIN_TERM_IMPORT_OK')\n"
        )
        res = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
        self.assertIn("WIN_TERM_IMPORT_OK", res.stdout)

    def test_invalid_cli_args_and_save_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            log_path = Path(tmp) / "receiver.log"

            out = io.StringIO()
            err = io.StringIO()
            with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
                rc_port = wr.run_receiver(
                    ["--port", "70000", "--mock"],
                    config_path=cfg_path,
                    log_path=log_path,
                    install_signals=False,
                )
                rc_port_zero = wr.run_receiver(
                    ["--port", "0", "--mock"],
                    config_path=cfg_path,
                    log_path=log_path,
                    install_signals=False,
                )
                rc_pin = wr.run_receiver(
                    ["--pin", "   ", "--mock"],
                    config_path=cfg_path,
                    log_path=log_path,
                    install_signals=False,
                )
            self.assertEqual(rc_port, 1)
            self.assertEqual(rc_port_zero, 1)
            self.assertEqual(rc_pin, 1)

            # Save config via CLI and verify reload
            stop_evt = threading.Event()
            stop_evt.set()
            with mock.patch.object(sys, "stdout", io.StringIO()), mock.patch.object(sys, "stderr", io.StringIO()):
                rc = wr.run_receiver(
                    ["--pin", "5566", "--port", "54396", "--name", "DeskPC", "--save-config", "--mock"],
                    config_path=cfg_path,
                    log_path=log_path,
                    shutdown_event=stop_evt,
                    install_signals=False,
                )
            self.assertEqual(rc, 0)
            saved = load_config(cfg_path)
            self.assertEqual(saved.pin, "5566")
            self.assertEqual(saved.port, 54396)
            self.assertEqual(saved.server_name, "DeskPC")

    def test_backend_init_failure_exits_loudly_no_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            err = io.StringIO()
            with mock.patch.object(wr, "get_input_backend", side_effect=RuntimeError("SendInput unavailable")), \
                 mock.patch.object(sys, "stderr", err), \
                 mock.patch.object(sys, "stdout", io.StringIO()):
                rc = wr.run_receiver(
                    ["--port", "54398"],
                    config_path=Path(tmp) / "config.json",
                    log_path=Path(tmp) / "receiver.log",
                    install_signals=False,
                )
            self.assertEqual(rc, 1)
            self.assertIn("SendInput unavailable", err.getvalue())

    def test_port_in_use_exits_cleanly_and_releases_backend(self):
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("0.0.0.0", 0))
        blocker.listen(1)
        busy_port = blocker.getsockname()[1]
        backend = MockInputBackend()
        err = io.StringIO()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with mock.patch.object(sys, "stderr", err), mock.patch.object(sys, "stdout", io.StringIO()):
                    rc = wr.run_receiver(
                        ["--port", str(busy_port), "--pin", "1234"],
                        config_path=Path(tmp) / "config.json",
                        log_path=Path(tmp) / "receiver.log",
                        backend_override=backend,
                        install_signals=False,
                    )
            self.assertEqual(rc, 1)
            self.assertIn(("release_all",), backend.log_history)
            self.assertIn(str(busy_port), err.getvalue())
        finally:
            blocker.close()

    def test_full_terminal_lifecycle_typing_and_clean_shutdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            log_path = Path(tmp) / "receiver.log"
            save_config(AppConfig(pin="8080", port=54397, server_name="WinTestBox"), cfg_path)

            backend = MockInputBackend()
            stop_evt = threading.Event()
            started_evt = threading.Event()
            server_ref = []
            out = io.StringIO()
            err = io.StringIO()

            def runner():
                with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err):
                    return wr.run_receiver(
                        [],
                        config_path=cfg_path,
                        log_path=log_path,
                        shutdown_event=stop_evt,
                        backend_override=backend,
                        install_signals=False,
                        on_started=lambda srv: (server_ref.append(srv), started_evt.set()),
                    )

            rc_holder = []
            t = threading.Thread(target=lambda: rc_holder.append(runner()))
            t.start()
            self.assertTrue(started_evt.wait(timeout=3.0))
            srv = server_ref[0]

            # Connect, authenticate, type text with Unicode, then shut down cleanly
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(3.0)
            sock.connect(("127.0.0.1", srv.port))
            buf = LineStreamBuffer()

            def recv_msg():
                while True:
                    lines, ov = buf.feed(b"")
                    if lines:
                        return decode_message_bytes(lines[0])
                    chunk = sock.recv(4096)
                    if not chunk:
                        return None
                    lines, ov = buf.feed(chunk)
                    assert not ov
                    if lines:
                        return decode_message_bytes(lines[0])

            hello = recv_msg()
            self.assertEqual(hello["type"], MSG_HELLO)
            sock.sendall(encode_message({"type": MSG_AUTH, "device_name": "AniketPhone", "pin": "8080"}))
            self.assertEqual(recv_msg()["type"], MSG_AUTH_OK)

            text = "Hello नमस्ते 🚀"
            sock.sendall(encode_message({"type": MSG_TYPING_START, "text": text, "cps": 100, "start_delay": 0}))
            while True:
                evt = recv_msg()
                if evt["type"] == MSG_TYPING_COMPLETE:
                    break
            sock.close()

            # Trigger clean Ctrl+C-equivalent shutdown
            stop_evt.set()
            t.join(timeout=5.0)
            self.assertFalse(t.is_alive())
            self.assertEqual(rc_holder, [0])

            # Verify release_all() called and port immediately rebindable
            self.assertIn(("release_all",), backend.log_history)
            rebind = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            rebind.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            rebind.bind(("0.0.0.0", 54397))
            rebind.close()

            terminal_output = out.getvalue()
            for expected in (
                "ANIKET UNIVERSAL TYPER",
                "WinTestBox",
                "54397",
                "8080",
                "AniketPhone",
                "Progress:",
                "Complete:",
                "Receiver stopped cleanly.",
            ):
                self.assertIn(expected, terminal_output)
            self.assertTrue(log_path.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
