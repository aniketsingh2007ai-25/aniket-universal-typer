#!/usr/bin/env python3
"""
Stage 1 Automated Tests for Aniket Universal Typer Shared Core.
Tests:
1. Lazy platform imports (simulated Windows with fcntl blocked)
2. Byte-buffered UTF-8 NDJSON framing & chunk boundaries (in-memory & real TCP)
3. Strict MessageHandler validation & security invariants
4. SecurityManager per-IP lockout, HMAC challenge-response, type validation
5. TypingWorker start, countdown, pause, resume, stop, restart, CPS, error & release_all
6. WifiServer lifecycle, wrong-PIN isolation, reconnect, abrupt disconnect, malformed frames
7. config.py persistence & --noconsole logging safety
8. network_utils.py IP/broadcast enumeration & Windows SO_EXCLUSIVEADDRUSE check
9. LinuxUInputBackend single-char guard & release_all() (mocked fd, no /dev/uinput needed)
"""

import json
import logging
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

RECEIVER_DIR = Path(__file__).resolve().parent.parent / "laptop-receiver"
if str(RECEIVER_DIR) not in sys.path:
    sys.path.insert(0, str(RECEIVER_DIR))

from core.auth import SecurityManager
from core.config import AppConfig, get_resource_path, load_config, save_config, setup_logging
from core.message_handler import MessageHandler
from core.network_utils import (
    configure_tcp_server_socket,
    get_broadcast_addresses,
    get_local_ipv4_addresses,
    get_primary_local_ip,
)
from core.protocol import (
    MAX_HANDSHAKE_LINE_BYTES,
    MAX_TYPING_TEXT_CHARS,
    MSG_AUTH,
    MSG_AUTH_FAIL,
    MSG_AUTH_OK,
    MSG_HELLO,
    MSG_TYPING_ACCEPTED,
    MSG_TYPING_COMPLETE,
    MSG_TYPING_COUNTDOWN,
    MSG_TYPING_ERROR,
    MSG_TYPING_PAUSE,
    MSG_TYPING_PAUSED,
    MSG_TYPING_PROGRESS,
    MSG_TYPING_RESUME,
    MSG_TYPING_RESUMED,
    MSG_TYPING_START,
    MSG_TYPING_STOP,
    MSG_TYPING_STOPPED,
    LineStreamBuffer,
    decode_message,
    decode_message_bytes,
    encode_message,
)
from core.server_bluetooth import BluetoothServer
from core.server_wifi import WifiServer
from core.typing_worker import TypingWorker
from input_backend.mock_backend import MockInputBackend


class FailingBackend(MockInputBackend):
    def __init__(self, fail_at: int):
        super().__init__()
        self.fail_at = fail_at
        self.count = 0

    def type_char(self, char: str) -> bool:
        if self.count >= self.fail_at:
            self.last_error = "SendInput returned 0 (UIPI blocked)"
            return False
        self.count += 1
        return super().type_char(char)


class TestLazyPlatformImports(unittest.TestCase):
    def test_windows_never_imports_fcntl_or_linux_uinput(self):
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(RECEIVER_DIR)!r})\n"
            "sys.modules['fcntl'] = None\n"
            "sys.platform = 'win32'\n"
            "import input_backend\n"
            "from input_backend.manager import get_input_backend\n"
            "from core.server_wifi import WifiServer\n"
            "from core.server_bluetooth import BluetoothServer\n"
            "from core.auth import SecurityManager\n"
            "b = get_input_backend(force_mock=True)\n"
            "assert b.__class__.__name__ == 'MockInputBackend', b\n"
            "try:\n"
            "    get_input_backend(force_mock=False)\n"
            "    raise AssertionError('Expected RuntimeError when Windows SendInput unavailable')\n"
            "except RuntimeError as exc:\n"
            "    assert 'SendInput' in str(exc) or 'Windows' in str(exc)\n"
            "bt = BluetoothServer(b, SecurityManager('1234'))\n"
            "assert bt.start() is False\n"
            "assert 'input_backend.linux_uinput' not in sys.modules\n"
            "print('WIN_IMPORT_OK')\n"
        )
        res = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True)
        self.assertIn("WIN_IMPORT_OK", res.stdout)


class TestProtocolAndFraming(unittest.TestCase):
    def test_decode_message_rejects_non_dict(self):
        for raw in ("[]", '"hello"', "123", "null", "true", "{bad json", "   "):
            self.assertIsNone(decode_message(raw), f"Should reject {raw!r}")
        self.assertEqual(decode_message('{"type":"PING"}'), {"type": "PING"})

    def test_line_stream_buffer_byte_by_byte_utf8(self):
        payload = {
            "type": MSG_TYPING_START,
            "text": "Hello “smart” ‘quotes’ — café नमस्ते 🚀\r\n\tindented();",
            "cps": 3,
        }
        raw = encode_message(payload)
        buf = LineStreamBuffer()
        collected = []
        for i in range(len(raw)):
            lines, overflow = buf.feed(raw[i:i + 1])
            self.assertFalse(overflow)
            collected.extend(lines)
        self.assertEqual(len(collected), 1)
        decoded = decode_message_bytes(collected[0])
        self.assertEqual(decoded, payload)

    def test_line_stream_buffer_crlf_and_overflow(self):
        buf = LineStreamBuffer(max_line_bytes=32)
        lines, overflow = buf.feed(b'{"a":1}\r\n{"b":2}\n')
        self.assertFalse(overflow)
        self.assertEqual(lines, [b'{"a":1}', b'{"b":2}'])

        # Unterminated overflow
        lines, overflow = buf.feed(b"x" * 40)
        self.assertTrue(overflow)
        self.assertEqual(len(buf), 0)

        # Terminated single-line overflow
        lines, overflow = buf.feed(b"y" * 40 + b"\n")
        self.assertTrue(overflow)
        self.assertEqual(len(buf), 0)

    def test_invalid_utf8_bytes_rejected(self):
        self.assertIsNone(decode_message_bytes(b'{"text":"\xff\xfe"}'))


class TestSecurityManager(unittest.TestCase):
    def test_per_client_lockout_and_hmac(self):
        sec = SecurityManager(pin="4321")

        # 5 wrong attempts from attacker IP
        for _ in range(5):
            salt = sec.generate_challenge()
            ok, msg = sec.verify_auth(salt, raw_pin="0000", client_id="10.0.0.9")
            self.assertFalse(ok)
            self.assertEqual(msg, "Invalid PIN")

        # Attacker IP is locked out
        salt = sec.generate_challenge()
        ok, msg = sec.verify_auth(salt, raw_pin="4321", client_id="10.0.0.9")
        self.assertFalse(ok)
        self.assertIn("Locked out", msg)

        # Legitimate phone IP is NOT locked out
        salt = sec.generate_challenge()
        ok, token = sec.verify_auth(salt, raw_pin="4321", client_id="10.0.0.2")
        self.assertTrue(ok)
        self.assertTrue(sec.is_session_valid(token))
        sec.revoke_session(token)
        self.assertFalse(sec.is_session_valid(token))

    def test_non_string_pin_rejected_and_hmac_single_use(self):
        import hashlib
        import hmac

        sec = SecurityManager(pin="1234")
        salt = sec.generate_challenge()
        self.assertFalse(sec.verify_auth(salt, raw_pin=1234, client_id="1.2.3.4")[0])
        self.assertFalse(sec.verify_auth(salt, raw_pin=True, client_id="1.2.3.4")[0])

        salt2 = sec.generate_challenge()
        good_hmac = hmac.new(b"1234", salt2.encode("utf-8"), hashlib.sha256).hexdigest()
        ok, _ = sec.verify_auth(salt2, provided_token=good_hmac, client_id="1.2.3.5")
        self.assertTrue(ok)
        # Reusing the same salt must fail
        ok2, _ = sec.verify_auth(salt2, provided_token=good_hmac, client_id="1.2.3.5")
        self.assertFalse(ok2)


class TestMessageHandler(unittest.TestCase):
    def setUp(self):
        self.backend = MockInputBackend()
        self.worker = TypingWorker(self.backend)
        self.sent = []
        self.disconnected = False
        self.errors = []
        self.handler = MessageHandler(
            backend=self.backend,
            typing_worker=self.worker,
            send_fn=lambda p: (self.sent.append(p), True)[1],
            on_disconnect_requested=lambda: setattr(self, "disconnected", True),
            on_error=lambda e: self.errors.append(e),
        )

    def tearDown(self):
        self.worker.stop()

    def test_rejects_malformed_and_invalid_payloads(self):
        bad_msgs = [
            ["not", "a", "dict"],
            "raw string",
            {"no_type": 1},
            {"type": 123},
            {"type": "MOUSE_MOVE", "dx": float("nan"), "dy": 1.0},
            {"type": "MOUSE_MOVE", "dx": float("inf"), "dy": 1.0},
            {"type": "MOUSE_MOVE", "dx": True, "dy": 1.0},
            {"type": "MOUSE_CLICK", "button": "super"},
            {"type": "MOUSE_SCROLL", "dx": 0, "dy": True},
            {"type": "MOUSE_SCROLL", "dx": 0, "dy": 9999},
            {"type": "KEY_TAP", "key": ""},
            {"type": "KEY_TAP", "key": "X" * 64},
            {"type": "KEY_SHORTCUT", "modifiers": "CTRL", "key": "c"},
            {"type": "KEY_SHORTCUT", "modifiers": ["CTRL"], "key": 123},
            {"type": "TYPE_CHAR", "char": "ab"},
            {"type": "TYPE_CHAR", "char": ""},
            {"type": "TYPE_CHAR", "char": "\ud83d"},
            {"type": "TYPING_START", "text": ""},
            {"type": "TYPING_START", "text": 42},
            {"type": "TYPING_START", "text": "a" * (MAX_TYPING_TEXT_CHARS + 1)},
            {"type": "TYPING_START", "text": "ok", "cps": 0},
            {"type": "TYPING_START", "text": "ok", "cps": -5},
            {"type": "TYPING_START", "text": "ok", "cps": True},
            {"type": "TYPING_START", "text": "ok", "cps": "fast"},
            {"type": "TYPING_START", "text": "ok", "start_delay": -1},
            {"type": "TYPING_START", "text": "ok", "start_delay": 1.5},
            {"type": "UNKNOWN_FUTURE_MSG"},
        ]
        for msg in bad_msgs:
            self.assertFalse(self.handler.handle_message(msg), f"Should reject {msg!r}")

    def test_valid_commands_and_shell_text_is_literal(self):
        self.assertTrue(self.handler.handle_message({"type": "MOUSE_MOVE", "dx": 10.5, "dy": -3}))
        self.assertTrue(self.handler.handle_message({"type": "MOUSE_CLICK", "button": "LEFT"}))
        self.assertTrue(self.handler.handle_message({"type": "MOUSE_SCROLL", "dx": 0, "dy": 2}))
        self.assertTrue(self.handler.handle_message({"type": "KEY_SHORTCUT", "modifiers": ["CTRL"], "key": "c"}))
        self.assertTrue(self.handler.handle_message({"type": "TYPE_CHAR", "char": "🚀"}))
        self.assertIn(("type_char", "🚀"), self.backend.log_history)
        self.assertTrue(self.handler.handle_message({"type": "PING"}))
        self.assertEqual(self.sent[-1]["type"], "PONG")

        self.backend.log_history.clear()
        shell_like = "$(rm -rf /); `whoami` && echo hi"
        done = threading.Event()
        self.worker.on_complete = lambda total, elapsed: done.set()
        self.assertTrue(self.handler.handle_message({"type": "TYPING_START", "text": shell_like, "cps": 150}))
        # Clamped to 100 CPS in TYPING_ACCEPTED
        accepted = [m for m in self.sent if m["type"] == MSG_TYPING_ACCEPTED]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["cps"], 100)
        self.assertEqual(accepted[0]["total_chars"], len(shell_like))
        self.assertTrue(done.wait(timeout=3.0))
        typed = "".join(item[1] for item in self.backend.log_history if item[0] == "type_char")
        self.assertEqual(typed, shell_like)

    def test_second_typing_start_while_active_sends_error_not_accepted(self):
        self.assertTrue(self.handler.handle_message({"type": "TYPING_START", "text": "hello world", "cps": 2}))
        self.assertFalse(self.handler.handle_message({"type": "TYPING_START", "text": "second", "cps": 5}))
        accepted = [m for m in self.sent if m["type"] == MSG_TYPING_ACCEPTED]
        errors = [m for m in self.sent if m["type"] == MSG_TYPING_ERROR]
        self.assertEqual(len(accepted), 1)
        self.assertEqual(len(errors), 1)
        self.handler.handle_message({"type": "TYPING_STOP"})

    def test_disconnect_command_invokes_callback(self):
        self.assertTrue(self.handler.handle_message({"type": "DISCONNECT"}))
        self.assertTrue(self.disconnected)


class TestTypingWorker(unittest.TestCase):
    def test_accepted_ordering_and_crlf_unicode_preservation(self):
        backend = MockInputBackend()
        worker = TypingWorker(backend)
        events = []
        done = threading.Event()
        worker.on_countdown = lambda r, t: events.append(("countdown", r, t))
        worker.on_progress = lambda typed, total, pct: events.append(("progress", typed, total))
        worker.on_complete = lambda total, elapsed: (events.append(("complete", total)), done.set())

        text = "line1\r\n\t“quoted”\rनमस्ते 🚀\nline4"
        expected = "line1\n\t“quoted”\nनमस्ते 🚀\nline4"

        ok = worker.start_typing(
            text,
            cps=100,
            start_delay=1,
            on_accepted=lambda n, c, d: events.append(("accepted", n, c, d)),
        )
        self.assertTrue(ok)
        self.assertTrue(done.wait(timeout=5.0))
        self.assertEqual(events[0], ("accepted", len(expected), 100, 1))
        self.assertEqual(events[1], ("countdown", 1, 1))
        self.assertEqual(events[-1], ("complete", len(expected)))
        typed = "".join(item[1] for item in backend.log_history if item[0] == "type_char")
        self.assertEqual(typed, expected)
        self.assertFalse(worker.is_running)
        self.assertEqual(worker.get_status()["phase"], "idle")

    def test_pause_resume_no_missing_or_duplicate_chars(self):
        backend = MockInputBackend()
        worker = TypingWorker(backend)
        done = threading.Event()
        worker.on_complete = lambda total, elapsed: done.set()

        text = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        worker.start_typing(text, cps=50, start_delay=0)
        time.sleep(0.2)
        worker.pause()
        self.assertTrue(worker.is_paused)
        self.assertEqual(worker.get_status()["phase"], "paused")
        snapshot_len = len(backend.log_history)
        time.sleep(0.25)
        self.assertEqual(len(backend.log_history), snapshot_len, "Chars typed while paused!")

        worker.resume()
        self.assertFalse(worker.is_paused)
        self.assertTrue(done.wait(timeout=5.0))
        typed = "".join(item[1] for item in backend.log_history if item[0] == "type_char")
        self.assertEqual(typed, text)

    def test_stop_mid_countdown_and_immediate_restart(self):
        backend = MockInputBackend()
        worker = TypingWorker(backend)
        stopped = []
        completed = []
        worker.on_stopped = lambda: stopped.append(True)
        worker.on_complete = lambda t, e: completed.append(t)

        worker.start_typing("should never type", cps=10, start_delay=5)
        time.sleep(0.15)
        t0 = time.monotonic()
        worker.stop()
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertEqual(len(stopped), 1)
        self.assertEqual(len(completed), 0)
        self.assertEqual(len(backend.log_history), 0)

        # Immediate restart after stop
        done = threading.Event()
        worker.on_complete = lambda t, e: (completed.append(t), done.set())
        self.assertTrue(worker.start_typing("restarted!", cps=100, start_delay=0))
        self.assertTrue(done.wait(timeout=3.0))
        typed = "".join(item[1] for item in backend.log_history if item[0] == "type_char")
        self.assertEqual(typed, "restarted!")

    def test_stop_mid_typing_emits_stopped_not_complete(self):
        backend = MockInputBackend()
        worker = TypingWorker(backend)
        stopped = []
        completed = []
        worker.on_stopped = lambda: stopped.append(True)
        worker.on_complete = lambda t, e: completed.append(t)

        worker.start_typing("x" * 100, cps=10, start_delay=0)
        time.sleep(0.25)
        worker.stop()
        time.sleep(0.1)
        self.assertEqual(len(stopped), 1)
        self.assertEqual(len(completed), 0)
        self.assertFalse(worker.is_running)

    def test_backend_failure_emits_error_and_releases(self):
        backend = FailingBackend(fail_at=3)
        worker = TypingWorker(backend)
        errors = []
        completed = []
        err_evt = threading.Event()
        worker.on_error = lambda m: (errors.append(m), err_evt.set())
        worker.on_complete = lambda t, e: completed.append(t)

        worker.start_typing("abcdef", cps=100, start_delay=0)
        self.assertTrue(err_evt.wait(timeout=3.0))
        self.assertEqual(len(errors), 1)
        self.assertIn("UIPI", errors[0])
        self.assertEqual(len(completed), 0)
        self.assertIn(("release_all",), backend.log_history)
        self.assertFalse(worker.is_running)

    def test_cps_pacing_accuracy(self):
        backend = MockInputBackend()
        worker = TypingWorker(backend)
        done = threading.Event()
        elapsed_holder = []
        worker.on_complete = lambda t, e: (elapsed_holder.append(e), done.set())

        # 10 chars at 10 CPS -> ~1.0s
        worker.start_typing("0123456789", cps=10, start_delay=0)
        self.assertTrue(done.wait(timeout=4.0))
        self.assertGreaterEqual(elapsed_holder[0], 0.85)
        self.assertLessEqual(elapsed_holder[0], 1.5)

    def test_on_accepted_exception_rolls_back_state(self):
        backend = MockInputBackend()
        worker = TypingWorker(backend)

        def boom(_total, _cps, _delay):
            raise RuntimeError("send failed during accept")

        with self.assertRaises(RuntimeError):
            worker.start_typing("hello", cps=5, start_delay=1, on_accepted=boom)

        self.assertFalse(worker.is_running)
        self.assertEqual(worker.get_status()["phase"], "idle")

        # Worker must accept a subsequent job cleanly
        done = threading.Event()
        worker.on_complete = lambda _t, _e: done.set()
        self.assertTrue(worker.start_typing("ok", cps=100, start_delay=0))
        self.assertTrue(done.wait(timeout=3.0))

    def test_stale_timed_out_worker_cannot_release_newer_job(self):
        class WedgedOnceBackend(MockInputBackend):
            def __init__(self):
                super().__init__()
                self.first_entered = threading.Event()
                self.allow_first_return = threading.Event()
                self.release_calls = 0
                self.calls = 0

            def type_char(self, char: str) -> bool:
                self.calls += 1
                if self.calls == 1:
                    self.first_entered.set()
                    self.allow_first_return.wait(timeout=5.0)
                    self.last_error = "late failure from stale job"
                    return False
                return super().type_char(char)

            def release_all(self) -> None:
                self.release_calls += 1
                super().release_all()

        backend = WedgedOnceBackend()
        worker = TypingWorker(backend)
        worker.start_typing("A", cps=10, start_delay=0)
        self.assertTrue(backend.first_entered.wait(timeout=2.0))

        # Stop job #1 with shorter join timeout simulated via patch so thread #1 stays alive
        with mock.patch.object(threading.Thread, "join", lambda self, timeout=None: None):
            worker.stop()
        self.assertFalse(worker.is_running)

        # Start job #2 while thread #1 is still blocked inside type_char()
        done2 = threading.Event()
        worker.on_complete = lambda _t, _e: done2.set()
        self.assertTrue(worker.start_typing("BC", cps=100, start_delay=0))
        self.assertTrue(done2.wait(timeout=3.0))

        # Now let stale thread #1 return False; it MUST NOT call release_all()
        backend.allow_first_return.set()
        time.sleep(0.15)
        self.assertEqual(backend.release_calls, 0)


class TestWifiServerIntegration(unittest.TestCase):
    def _connect_and_auth(self, port: int, pin: str, pipelined: bytes = b""):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3.0)
        sock.connect(("127.0.0.1", port))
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
                self.assertFalse(ov)
                if lines:
                    return decode_message_bytes(lines[0])

        hello = recv_msg()
        self.assertEqual(hello["type"], MSG_HELLO)
        auth_bytes = encode_message({"type": MSG_AUTH, "device_name": "UnitTest", "pin": pin})
        sock.sendall(auth_bytes + pipelined)
        resp = recv_msg()
        return sock, resp, recv_msg

    def test_utf8_split_chunks_malformed_lines_and_pipelining(self):
        backend = MockInputBackend()
        sec = SecurityManager(pin="2468")
        server = WifiServer(backend, sec, host="127.0.0.1", port=0)
        statuses = []
        server.on_client_status_change = lambda st, d: statuses.append((st, d))
        server.start()
        try:
            pipelined = encode_message({"type": "KEY_TAP", "key": "ENTER"})
            sock, resp, recv_msg = self._connect_and_auth(server.port, "2468", pipelined=pipelined)
            self.assertEqual(resp["type"], MSG_AUTH_OK)

            # Send garbage JSON + invalid UTF-8 bytes; connection must stay alive
            sock.sendall(b"{broken json\n")
            sock.sendall(b'{"type":"TYPE_CHAR","char":"\xff\xfe"}\n')

            # Send Unicode TYPING_START 1 byte at a time across TCP chunks
            text = "“Hi” — नमस्ते 🚀\n\tend"
            raw = encode_message({"type": MSG_TYPING_START, "text": text, "cps": 100, "start_delay": 0})
            for i in range(0, len(raw), 1):
                sock.sendall(raw[i:i + 1])

            completed = False
            while not completed:
                evt = recv_msg()
                self.assertIsNotNone(evt)
                if evt["type"] == MSG_TYPING_COMPLETE:
                    completed = True

            typed = "".join(item[1] for item in backend.log_history if item[0] == "type_char")
            self.assertEqual(typed, text)
            self.assertIn(("key_tap", "ENTER"), backend.log_history)
            sock.close()
        finally:
            server.stop()

    def test_wrong_pin_cannot_kick_active_client_and_reconnect_works(self):
        backend = MockInputBackend()
        sec = SecurityManager(pin="7777")
        server = WifiServer(backend, sec, host="127.0.0.1", port=0)
        server.start()
        try:
            # Legitimate client 1 connects
            s1, r1, recv1 = self._connect_and_auth(server.port, "7777")
            self.assertEqual(r1["type"], MSG_AUTH_OK)

            # Wrong-PIN attacker tries connecting
            s_bad, r_bad, _ = self._connect_and_auth(server.port, "0000")
            self.assertEqual(r_bad["type"], MSG_AUTH_FAIL)
            s_bad.close()

            # Client 1 MUST still be connected and responsive to PING
            s1.sendall(encode_message({"type": "PING"}))
            self.assertEqual(recv1()["type"], "PONG")

            # Client 1 starts slow typing; Client 2 authenticates and replaces it
            s1.sendall(encode_message({"type": MSG_TYPING_START, "text": "x" * 50, "cps": 5}))
            self.assertEqual(recv1()["type"], MSG_TYPING_ACCEPTED)

            s2, r2, recv2 = self._connect_and_auth(server.port, "7777")
            self.assertEqual(r2["type"], MSG_AUTH_OK)
            self.assertIn(("release_all",), backend.log_history)
            s2.sendall(encode_message({"type": "PING"}))
            self.assertEqual(recv2()["type"], "PONG")

            # Old client token revoked
            self.assertFalse(sec.is_session_valid(r1["session_token"]))
            self.assertTrue(sec.is_session_valid(r2["session_token"]))
            s1.close()
            s2.close()
        finally:
            server.stop()

    def test_stop_and_restart_same_port_and_oversize_disconnect(self):
        backend = MockInputBackend()
        sec = SecurityManager(pin="9999")
        server = WifiServer(backend, sec, host="127.0.0.1", port=0)
        server.start()
        bound_port = server.port
        try:
            # Oversized handshake should fail cleanly
            s_big = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s_big.settimeout(3.0)
            s_big.connect(("127.0.0.1", bound_port))
            s_big.recv(4096)  # HELLO
            s_big.sendall(b"A" * (MAX_HANDSHAKE_LINE_BYTES + 200) + b"\n")
            resp = s_big.recv(4096)
            self.assertIn(b"AUTH_FAIL", resp)
            s_big.close()
        finally:
            server.stop()

        # Immediate restart on exact same port
        server2 = WifiServer(backend, sec, host="127.0.0.1", port=bound_port)
        server2.start()
        try:
            s, r, recv_fn = self._connect_and_auth(bound_port, "9999")
            self.assertEqual(r["type"], MSG_AUTH_OK)
            s.sendall(encode_message({"type": "PING"}))
            self.assertEqual(recv_fn()["type"], "PONG")
            s.close()
        finally:
            server2.stop()

    def test_pipelined_disconnect_blocks_trailing_commands_wifi_and_bt(self):
        # 1. Wi-Fi pipelined DISCONNECT + trailing MOUSE_CLICK in same packet as AUTH
        backend_wifi = MockInputBackend()
        sec_wifi = SecurityManager(pin="1357")
        server_wifi = WifiServer(backend_wifi, sec_wifi, host="127.0.0.1", port=0)
        server_wifi.start()
        try:
            pipelined = (
                encode_message({"type": "DISCONNECT"})
                + encode_message({"type": "MOUSE_CLICK", "button": "left"})
            )
            sock, resp, _ = self._connect_and_auth(server_wifi.port, "1357", pipelined=pipelined)
            self.assertEqual(resp["type"], MSG_AUTH_OK)
            time.sleep(0.15)
            self.assertNotIn(("mouse_click", "left"), backend_wifi.log_history)
            sock.close()
        finally:
            server_wifi.stop()

        # 2. Bluetooth _process_stream pipelined DISCONNECT + trailing MOUSE_CLICK
        backend_bt = MockInputBackend()
        sec_bt = SecurityManager(pin="1357")
        server_bt = BluetoothServer(backend_bt, sec_bt)
        fake_sock = mock.MagicMock()
        server_bt.is_running = True
        server_bt.client_sock = fake_sock
        server_bt._active_conn_id = 1
        pipelined_bt = (
            encode_message({"type": "DISCONNECT"})
            + encode_message({"type": "MOUSE_CLICK", "button": "right"})
        )
        server_bt._process_stream(1, fake_sock, initial_bytes=pipelined_bt)
        self.assertNotIn(("mouse_click", "right"), backend_bt.log_history)


class TestConfigAndNetworkUtils(unittest.TestCase):
    def test_config_roundtrip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            self.assertEqual(load_config(cfg_path), AppConfig())

            cfg = AppConfig(pin="5678", port=55555, server_name="MyWinPC", verbose=True)
            self.assertTrue(save_config(cfg, cfg_path))
            self.assertEqual(load_config(cfg_path), cfg)

            cfg_path.write_text("{not valid json", encoding="utf-8")
            self.assertEqual(load_config(cfg_path), AppConfig())

            cfg_path.write_text(json.dumps({"pin": "", "port": 99999, "server_name": 123}), encoding="utf-8")
            fallback = load_config(cfg_path)
            self.assertEqual(fallback.pin, "1234")
            self.assertEqual(fallback.port, 54322)
            self.assertEqual(fallback.server_name, "")

    def test_resource_path_and_noconsole_logging(self):
        self.assertTrue(str(get_resource_path("receiver.py")).endswith("receiver.py"))
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "receiver.log"
            orig_stderr = sys.stderr
            root = logging.getLogger()
            orig_handlers = list(root.handlers)
            try:
                sys.stderr = None
                logger = setup_logging(verbose=True, log_file=log_file)
                setup_logging(verbose=True, log_file=log_file)  # idempotent
                logger.info("hello noconsole")
                for h in root.handlers:
                    h.flush()
                self.assertTrue(log_file.exists())
                self.assertIn("hello noconsole", log_file.read_text(encoding="utf-8"))
                file_handlers = [h for h in root.handlers if isinstance(h, logging.FileHandler) and h.baseFilename == str(log_file.resolve())]
                self.assertEqual(len(file_handlers), 1)
            finally:
                for h in list(root.handlers):
                    if h not in orig_handlers:
                        root.removeHandler(h)
                        h.close()
                sys.stderr = orig_stderr

    def test_network_utils_and_windows_exclusive_addr_use(self):
        ip = get_primary_local_ip()
        self.assertIsInstance(ip, str)
        self.assertGreater(len(ip.split(".")), 3)
        ips = get_local_ipv4_addresses()
        self.assertIsInstance(ips, list)

        bcasts = get_broadcast_addresses(["192.168.10.42", "127.0.0.1", "169.254.1.2", "10.0.0.5"])
        self.assertIn("<broadcast>", bcasts)
        self.assertIn("192.168.10.255", bcasts)
        self.assertIn("10.0.0.255", bcasts)
        self.assertNotIn("127.0.0.255", bcasts)

        fake_sock = mock.MagicMock()
        with mock.patch("core.network_utils.sys.platform", "win32"), \
             mock.patch("core.network_utils.socket.SO_EXCLUSIVEADDRUSE", 999, create=True):
            configure_tcp_server_socket(fake_sock)
            fake_sock.setsockopt.assert_called_once_with(socket.SOL_SOCKET, 999, 1)


class TestLinuxUInputGuards(unittest.TestCase):
    def test_type_char_guards_and_release_all(self):
        from input_backend.linux_uinput import KEY_LEFTCTRL, BTN_LEFT, LinuxUInputBackend

        backend = LinuxUInputBackend.__new__(LinuxUInputBackend)
        backend.dev_path = "/dev/uinput"
        backend.fd = 999
        backend.last_error = None
        backend._lock = threading.RLock()
        backend._pressed_keys = {KEY_LEFTCTRL}
        backend._pressed_buttons = {BTN_LEFT}

        self.assertFalse(backend.type_char(""))
        self.assertFalse(backend.type_char("ab"))
        self.assertFalse(backend.type_char(123))

        emitted = []
        backend._emit = lambda t, c, v: emitted.append((t, c, v))
        backend.release_all()
        self.assertEqual(len(backend._pressed_keys), 0)
        self.assertEqual(len(backend._pressed_buttons), 0)
        codes_released = {c for (t, c, v) in emitted if v == 0 and t == 0x01}
        self.assertEqual(codes_released, {KEY_LEFTCTRL, BTN_LEFT})


if __name__ == "__main__":
    unittest.main(verbosity=2)
