"""
Shared incoming command validator and dispatcher for Aniket Universal Typer.
Used by both WifiServer and BluetoothServer to eliminate duplication and
guarantee safe, validated handling of all client messages.

Security invariant: Received text is strictly dispatched to the OS input
backend or typing worker and is NEVER executed as shell commands.
"""

import logging
import math
import time
from typing import Any, Callable, Dict, List, Optional

from input_backend.base import BaseInputBackend
from .protocol import (
    ALLOWED_MOUSE_BUTTONS,
    DEFAULT_CPS,
    MAX_CPS,
    MAX_START_DELAY,
    MAX_TYPING_TEXT_CHARS,
    MIN_CPS,
    MIN_START_DELAY,
    MSG_DISCONNECT,
    MSG_KEY_DOWN,
    MSG_KEY_SHORTCUT,
    MSG_KEY_TAP,
    MSG_KEY_UP,
    MSG_MOUSE_CLICK,
    MSG_MOUSE_DOUBLE_CLICK,
    MSG_MOUSE_DOWN,
    MSG_MOUSE_MOVE,
    MSG_MOUSE_SCROLL,
    MSG_MOUSE_UP,
    MSG_PING,
    MSG_PONG,
    MSG_TYPE_CHAR,
    MSG_TYPING_ACCEPTED,
    MSG_TYPING_ERROR,
    MSG_TYPING_PAUSE,
    MSG_TYPING_RESUME,
    MSG_TYPING_START,
    MSG_TYPING_STOP,
)
from .typing_worker import TypingWorker

logger = logging.getLogger("UniversalTyper.MessageHandler")

MAX_MOUSE_DELTA = 10_000.0
MAX_SCROLL_DELTA = 500
MAX_KEY_NAME_LEN = 32
MAX_MODIFIERS = 8


class MessageHandler:
    """Validates and dispatches authenticated protocol messages."""

    def __init__(
        self,
        backend: BaseInputBackend,
        typing_worker: TypingWorker,
        send_fn: Callable[[Dict[str, Any]], bool],
        on_disconnect_requested: Callable[[], None],
        transport_name: str = "Wi-Fi",
        on_error: Optional[Callable[[str], None]] = None,
    ):
        self.backend = backend
        self.typing_worker = typing_worker
        self.send_fn = send_fn
        self.on_disconnect_requested = on_disconnect_requested
        self.transport_name = transport_name
        self.on_error = on_error

    def _report_error(self, message: str) -> None:
        logger.warning("[%s] %s", self.transport_name, message)
        if self.on_error:
            self.on_error(message)

    @staticmethod
    def _parse_finite_float(
        value: Any,
        min_val: float = -MAX_MOUSE_DELTA,
        max_val: float = MAX_MOUSE_DELTA,
    ) -> Optional[float]:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        fval = float(value)
        if not math.isfinite(fval):
            return None
        return max(min_val, min(max_val, fval))

    @staticmethod
    def _parse_int(
        value: Any,
        min_val: int,
        max_val: int,
    ) -> Optional[int]:
        if isinstance(value, bool) or not isinstance(value, int):
            return None
        if value < min_val or value > max_val:
            return None
        return value

    @staticmethod
    def _parse_button(value: Any) -> Optional[str]:
        if not isinstance(value, str):
            return None
        btn = value.strip().lower()
        return btn if btn in ALLOWED_MOUSE_BUTTONS else None

    @staticmethod
    def _parse_key(value: Any) -> Optional[str]:
        if not isinstance(value, str):
            return None
        key = value.strip()
        if not key or len(key) > MAX_KEY_NAME_LEN:
            return None
        return key

    @classmethod
    def _parse_modifiers(cls, value: Any) -> Optional[List[str]]:
        if not isinstance(value, list) or len(value) > MAX_MODIFIERS:
            return None
        mods: List[str] = []
        for item in value:
            key = cls._parse_key(item)
            if key is None:
                return None
            mods.append(key)
        return mods

    @staticmethod
    def _is_valid_single_char(value: Any) -> bool:
        if not isinstance(value, str) or len(value) != 1:
            return False
        code = ord(value)
        # Reject lone UTF-16 surrogates
        if 0xD800 <= code <= 0xDFFF:
            return False
        return True

    def handle_message(self, msg: Any) -> bool:
        """
        Validate and execute a single decoded command dictionary.
        Returns True if the message was valid and handled, False if rejected/ignored.
        """
        if not isinstance(msg, dict):
            self._report_error("Rejected non-object JSON message")
            return False

        mtype = msg.get("type")
        if not isinstance(mtype, str) or not mtype:
            self._report_error("Rejected message missing valid 'type' string")
            return False

        try:
            # --- Mouse Events ---
            if mtype == MSG_MOUSE_MOVE:
                dx = self._parse_finite_float(msg.get("dx", 0.0))
                dy = self._parse_finite_float(msg.get("dy", 0.0))
                if dx is None or dy is None:
                    self._report_error("Invalid MOUSE_MOVE coordinates")
                    return False
                self.backend.mouse_move(dx, dy)
                return True

            if mtype == MSG_MOUSE_CLICK:
                btn = self._parse_button(msg.get("button", "left"))
                if btn is None:
                    self._report_error("Invalid MOUSE_CLICK button")
                    return False
                self.backend.mouse_click(btn)
                return True

            if mtype == MSG_MOUSE_DOUBLE_CLICK:
                btn = self._parse_button(msg.get("button", "left"))
                if btn is None:
                    self._report_error("Invalid MOUSE_DOUBLE_CLICK button")
                    return False
                self.backend.mouse_double_click(btn)
                return True

            if mtype == MSG_MOUSE_DOWN:
                btn = self._parse_button(msg.get("button", "left"))
                if btn is None:
                    self._report_error("Invalid MOUSE_DOWN button")
                    return False
                self.backend.mouse_button(btn, True)
                return True

            if mtype == MSG_MOUSE_UP:
                btn = self._parse_button(msg.get("button", "left"))
                if btn is None:
                    self._report_error("Invalid MOUSE_UP button")
                    return False
                self.backend.mouse_button(btn, False)
                return True

            if mtype == MSG_MOUSE_SCROLL:
                dx = self._parse_int(msg.get("dx", 0), -MAX_SCROLL_DELTA, MAX_SCROLL_DELTA)
                dy = self._parse_int(msg.get("dy", 0), -MAX_SCROLL_DELTA, MAX_SCROLL_DELTA)
                if dx is None or dy is None:
                    self._report_error("Invalid MOUSE_SCROLL delta")
                    return False
                self.backend.mouse_scroll(dx, dy)
                return True

            # --- Keyboard Events ---
            if mtype == MSG_KEY_TAP:
                key = self._parse_key(msg.get("key", ""))
                if key is None:
                    self._report_error("Invalid KEY_TAP key")
                    return False
                self.backend.key_tap(key)
                return True

            if mtype == MSG_KEY_DOWN:
                key = self._parse_key(msg.get("key", ""))
                if key is None:
                    self._report_error("Invalid KEY_DOWN key")
                    return False
                self.backend.key_down(key)
                return True

            if mtype == MSG_KEY_UP:
                key = self._parse_key(msg.get("key", ""))
                if key is None:
                    self._report_error("Invalid KEY_UP key")
                    return False
                self.backend.key_up(key)
                return True

            if mtype == MSG_KEY_SHORTCUT:
                mods = self._parse_modifiers(msg.get("modifiers", []))
                key = self._parse_key(msg.get("key", ""))
                if mods is None or key is None:
                    self._report_error("Invalid KEY_SHORTCUT payload")
                    return False
                self.backend.key_shortcut(mods, key)
                return True

            if mtype == MSG_TYPE_CHAR:
                char = msg.get("char", "")
                if not self._is_valid_single_char(char):
                    self._report_error(f"Invalid TYPE_CHAR payload: {char!r}")
                    return False
                ok = self.backend.type_char(char)
                if not ok:
                    detail = getattr(self.backend, "last_error", None) or "Backend rejected character"
                    self._report_error(f"TYPE_CHAR failed: {detail}")
                    return False
                return True

            # --- Smart Text Typing Engine ---
            if mtype == MSG_TYPING_START:
                return self._handle_typing_start(msg)

            if mtype == MSG_TYPING_PAUSE:
                self.typing_worker.pause()
                return True

            if mtype == MSG_TYPING_RESUME:
                self.typing_worker.resume()
                return True

            if mtype == MSG_TYPING_STOP:
                self.typing_worker.stop()
                return True

            # --- Keepalive / Control ---
            if mtype == MSG_PING:
                self.send_fn({"type": MSG_PONG, "timestamp": time.time()})
                return True

            if mtype == MSG_DISCONNECT:
                logger.info("[%s] Client requested explicit disconnect", self.transport_name)
                self.on_disconnect_requested()
                return True

            logger.debug("[%s] Ignoring unknown message type: %s", self.transport_name, mtype)
            return False

        except Exception as e:
            err = f"Error handling message '{mtype}': {e}"
            logger.error("[%s] %s", self.transport_name, err, exc_info=True)
            if self.on_error:
                self.on_error(err)
            if mtype == MSG_TYPING_START:
                self.send_fn({"type": MSG_TYPING_ERROR, "message": err})
            return False

    def _handle_typing_start(self, msg: Dict[str, Any]) -> bool:
        text = msg.get("text")
        if not isinstance(text, str) or not text:
            err = "TYPING_START requires non-empty 'text' string"
            self.send_fn({"type": MSG_TYPING_ERROR, "message": err})
            self._report_error(err)
            return False

        if len(text) > MAX_TYPING_TEXT_CHARS:
            err = f"Text exceeds maximum supported length ({MAX_TYPING_TEXT_CHARS} chars)"
            self.send_fn({"type": MSG_TYPING_ERROR, "message": err})
            self._report_error(err)
            return False

        # Validate cps (default to DEFAULT_CPS only when omitted)
        if "cps" in msg:
            raw_cps = msg["cps"]
            if isinstance(raw_cps, bool) or not isinstance(raw_cps, int) or raw_cps < MIN_CPS:
                err = f"Invalid 'cps' value: {raw_cps!r} (expected integer >= {MIN_CPS})"
                self.send_fn({"type": MSG_TYPING_ERROR, "message": err})
                self._report_error(err)
                return False
            cps = min(MAX_CPS, raw_cps)
        else:
            cps = DEFAULT_CPS

        # Validate start_delay (default to 0 only when omitted)
        if "start_delay" in msg:
            raw_delay = msg["start_delay"]
            if isinstance(raw_delay, bool) or not isinstance(raw_delay, int) or raw_delay < MIN_START_DELAY:
                err = f"Invalid 'start_delay' value: {raw_delay!r} (expected integer >= {MIN_START_DELAY})"
                self.send_fn({"type": MSG_TYPING_ERROR, "message": err})
                self._report_error(err)
                return False
            start_delay = min(MAX_START_DELAY, raw_delay)
        else:
            start_delay = 0

        logger.info(
            "[%s] Received TYPING_START: %d characters, %d CPS, start delay: %ds",
            self.transport_name, len(text), cps, start_delay,
        )

        def on_accepted(norm_total: int, clamped_cps: int, clamped_delay: int) -> None:
            self.send_fn({
                "type": MSG_TYPING_ACCEPTED,
                "total_chars": norm_total,
                "cps": clamped_cps,
                "start_delay": clamped_delay,
            })

        accepted = self.typing_worker.start_typing(text, cps, start_delay, on_accepted=on_accepted)
        if not accepted:
            err = "A typing session is already in progress. Stop the current session first."
            self.send_fn({"type": MSG_TYPING_ERROR, "message": err})
            self._report_error(err)
            return False

        return True
