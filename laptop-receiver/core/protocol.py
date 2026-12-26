"""
Communication Protocol specification for Aniket Universal Typer.
Defines message schemas, packet encoding/decoding, byte-buffered framing,
and size/range constants.
"""

import json
import socket
from typing import Dict, Any, Optional, List, Tuple

# Message Type Constants
MSG_HELLO = "HELLO"
MSG_AUTH = "AUTH"
MSG_AUTH_OK = "AUTH_OK"
MSG_AUTH_FAIL = "AUTH_FAIL"
MSG_PING = "PING"
MSG_PONG = "PONG"
MSG_DISCONNECT = "DISCONNECT"

# Mouse Messages
MSG_MOUSE_MOVE = "MOUSE_MOVE"
MSG_MOUSE_DOWN = "MOUSE_DOWN"
MSG_MOUSE_UP = "MOUSE_UP"
MSG_MOUSE_CLICK = "MOUSE_CLICK"
MSG_MOUSE_DOUBLE_CLICK = "MOUSE_DOUBLE_CLICK"
MSG_MOUSE_SCROLL = "MOUSE_SCROLL"

# Keyboard Messages
MSG_KEY_DOWN = "KEY_DOWN"
MSG_KEY_UP = "KEY_UP"
MSG_KEY_TAP = "KEY_TAP"
MSG_KEY_SHORTCUT = "KEY_SHORTCUT"
MSG_TYPE_CHAR = "TYPE_CHAR"

# Smart Typing Engine Messages
MSG_TYPING_START = "TYPING_START"
MSG_TYPING_ACCEPTED = "TYPING_ACCEPTED"
MSG_TYPING_COUNTDOWN = "TYPING_COUNTDOWN"
MSG_TYPING_PROGRESS = "TYPING_PROGRESS"
MSG_TYPING_PAUSE = "TYPING_PAUSE"
MSG_TYPING_PAUSED = "TYPING_PAUSED"
MSG_TYPING_RESUME = "TYPING_RESUME"
MSG_TYPING_RESUMED = "TYPING_RESUMED"
MSG_TYPING_STOP = "TYPING_STOP"
MSG_TYPING_STOPPED = "TYPING_STOPPED"
MSG_TYPING_COMPLETE = "TYPING_COMPLETE"
MSG_TYPING_ERROR = "TYPING_ERROR"

# Discovery & Transport Ports
DISCOVERY_PORT = 54321
DEFAULT_TCP_PORT = 54322
BT_RFCOMM_CHANNEL = 1

# Framing & Validation Limits (do not change wire schema)
MAX_HANDSHAKE_LINE_BYTES = 16 * 1024        # 16 KiB
MAX_MESSAGE_BYTES = 2 * 1024 * 1024         # 2 MiB
MAX_TYPING_TEXT_CHARS = 500_000             # 500k characters

MIN_CPS = 1
MAX_CPS = 100
DEFAULT_CPS = 3
MIN_START_DELAY = 0
MAX_START_DELAY = 30

ALLOWED_MOUSE_BUTTONS = frozenset({"left", "right", "middle"})


def encode_message(payload: Dict[str, Any]) -> bytes:
    """Encode payload as newline-delimited UTF-8 JSON bytes."""
    data = json.dumps(payload, ensure_ascii=False) + "\n"
    return data.encode("utf-8")


def decode_message(line: str) -> Optional[Dict[str, Any]]:
    """Decode a single JSON line into a dict. Rejects non-dict JSON values."""
    if not isinstance(line, str):
        return None
    stripped = line.strip()
    if not stripped:
        return None
    try:
        obj = json.loads(stripped)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


def decode_message_bytes(raw_line: bytes) -> Optional[Dict[str, Any]]:
    """Strictly decode a complete UTF-8 JSON line from raw bytes into a dict."""
    if not isinstance(raw_line, (bytes, bytearray)):
        return None
    try:
        text = bytes(raw_line).decode("utf-8")
    except UnicodeDecodeError:
        return None
    return decode_message(text)


class LineStreamBuffer:
    """
    Byte-buffered newline-delimited framing decoder.

    Accumulates raw TCP/RFCOMM bytes until b'\\n' before UTF-8 decoding,
    preventing multi-byte Unicode characters (e.g. emoji, Hindi, accents)
    from being corrupted when split across recv() chunk boundaries.
    Enforces a maximum line byte limit to prevent unbounded memory growth.
    """

    def __init__(self, max_line_bytes: int = MAX_MESSAGE_BYTES):
        self.max_line_bytes = max_line_bytes
        self._buf = bytearray()

    def feed(self, chunk: bytes) -> Tuple[List[bytes], bool]:
        """
        Append raw bytes and extract all complete newline-terminated lines.

        Returns:
            (lines, overflowed):
              - lines: list of raw line byte strings (without trailing \\r/\\n).
              - overflowed: True if any line or unterminated buffer exceeded
                max_line_bytes. On overflow, the offending buffer is cleared
                so callers should drop/reject the connection.
        """
        lines: List[bytes] = []
        if chunk:
            self._buf.extend(chunk)

        while True:
            nl_idx = self._buf.find(b"\n")
            if nl_idx == -1:
                if len(self._buf) > self.max_line_bytes:
                    self._buf.clear()
                    return lines, True
                break

            if nl_idx > self.max_line_bytes:
                self._buf.clear()
                return lines, True

            raw_line = bytes(self._buf[:nl_idx])
            del self._buf[:nl_idx + 1]
            if raw_line.endswith(b"\r"):
                raw_line = raw_line[:-1]
            lines.append(raw_line)

        return lines, False

    def clear(self) -> None:
        self._buf.clear()

    def __len__(self) -> int:
        return len(self._buf)


def read_handshake_line(
    sock: socket.socket,
    max_bytes: int = MAX_HANDSHAKE_LINE_BYTES,
) -> Tuple[Optional[bytes], bool, bytes]:
    """
    Read a single newline-delimited UTF-8 line from a socket during handshake.

    Reads in chunks via LineStreamBuffer and returns any leftover bytes
    so pipelined post-auth messages are never lost.

    Returns:
        (line_bytes, overflowed, leftover_bytes)
    """
    buf = LineStreamBuffer(max_line_bytes=max_bytes)
    leftover = bytearray()

    while True:
        chunk = sock.recv(4096)
        if not chunk:
            return None, False, b""

        lines, overflowed = buf.feed(chunk)
        if overflowed:
            return None, True, b""
        if lines:
            first_line = lines[0]
            for extra in lines[1:]:
                leftover.extend(extra)
                leftover.extend(b"\n")
            if len(buf) > 0:
                leftover.extend(buf._buf)
            return first_line, False, bytes(leftover)
