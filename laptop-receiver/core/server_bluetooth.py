"""
Bluetooth RFCOMM Server for Aniket Universal Typer.
Uses native Linux AF_BLUETOOTH RFCOMM sockets from the standard library.
Reuses shared LineStreamBuffer and MessageHandler for parity with WifiServer.
Disabled automatically on Windows (where Wi-Fi mode is used).
"""

import logging
import socket
import sys
import threading
from typing import Callable, Optional, Set

from input_backend.base import BaseInputBackend
from .auth import SecurityManager
from .message_handler import MessageHandler
from .protocol import (
    BT_RFCOMM_CHANNEL,
    MAX_HANDSHAKE_LINE_BYTES,
    MAX_MESSAGE_BYTES,
    MSG_AUTH,
    MSG_AUTH_FAIL,
    MSG_AUTH_OK,
    MSG_HELLO,
    MSG_TYPING_COMPLETE,
    MSG_TYPING_COUNTDOWN,
    MSG_TYPING_ERROR,
    MSG_TYPING_PAUSED,
    MSG_TYPING_PROGRESS,
    MSG_TYPING_RESUMED,
    MSG_TYPING_STOPPED,
    LineStreamBuffer,
    decode_message_bytes,
    encode_message,
    read_handshake_line,
)
from .typing_worker import TypingWorker

logger = logging.getLogger("UniversalTyper.BluetoothServer")

HANDSHAKE_TIMEOUT_SEC = 15.0
STREAM_READ_TIMEOUT_SEC = 1.0


class BluetoothServer:
    def __init__(
        self,
        backend: BaseInputBackend,
        security: SecurityManager,
        channel: int = BT_RFCOMM_CHANNEL,
        server_name: Optional[str] = None,
    ):
        self.backend = backend
        self.security = security
        self.channel = channel
        self.server_name = server_name or socket.gethostname()

        self.typing_worker = TypingWorker(self.backend)
        self._setup_typing_callbacks()

        self._client_lock = threading.RLock()
        self._promote_lock = threading.Lock()
        self.send_lock = threading.Lock()
        self._stop_event = threading.Event()

        self.server_sock: Optional[socket.socket] = None
        self.client_sock: Optional[socket.socket] = None
        self.client_addr = None
        self.active_session_token: Optional[str] = None
        self._active_conn_id = 0
        self._next_conn_id = 0
        self._all_client_socks: Set[socket.socket] = set()
        self._client_threads: Set[threading.Thread] = set()

        self.is_running = False
        self.listen_thread: Optional[threading.Thread] = None

        self.on_client_status_change: Optional[Callable[[str, Optional[str]], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None

    def _emit_error(self, message: str) -> None:
        if self.on_error:
            self.on_error(message)

    def _setup_typing_callbacks(self) -> None:
        def on_countdown(rem: int, total: int) -> None:
            self.send_to_client({
                "type": MSG_TYPING_COUNTDOWN,
                "seconds_remaining": rem,
                "total_seconds": total,
            })

        def on_prog(typed: int, total: int, pct: int) -> None:
            self.send_to_client({
                "type": MSG_TYPING_PROGRESS,
                "typed_chars": typed,
                "total_chars": total,
                "percent": pct,
            })

        def on_comp(total: int, elapsed: float) -> None:
            self.send_to_client({
                "type": MSG_TYPING_COMPLETE,
                "total_chars": total,
                "elapsed_seconds": round(elapsed, 2),
            })

        def on_pause() -> None:
            self.send_to_client({"type": MSG_TYPING_PAUSED})

        def on_res() -> None:
            self.send_to_client({"type": MSG_TYPING_RESUMED})

        def on_stop() -> None:
            self.send_to_client({"type": MSG_TYPING_STOPPED})

        def on_err(err_msg: str) -> None:
            self.send_to_client({
                "type": MSG_TYPING_ERROR,
                "message": err_msg,
            })
            self._emit_error(err_msg)

        self.typing_worker.on_countdown = on_countdown
        self.typing_worker.on_progress = on_prog
        self.typing_worker.on_complete = on_comp
        self.typing_worker.on_paused = on_pause
        self.typing_worker.on_resumed = on_res
        self.typing_worker.on_stopped = on_stop
        self.typing_worker.on_error = on_err

    def start(self) -> bool:
        if sys.platform == "win32":
            logger.info("Bluetooth RFCOMM server is disabled on Windows (use Wi-Fi mode).")
            return False

        if not hasattr(socket, "AF_BLUETOOTH") or not hasattr(socket, "BTPROTO_RFCOMM"):
            logger.warning("AF_BLUETOOTH not supported on this platform/kernel.")
            return False

        self._stop_event.clear()
        try:
            self.server_sock = socket.socket(
                socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM
            )
            # Bind to BDADDR_ANY on channel
            self.server_sock.bind(("00:00:00:00:00:00", self.channel))
            self.server_sock.listen(1)
            self.is_running = True
            logger.info("Bluetooth RFCOMM Server listening on channel %d", self.channel)

            self.listen_thread = threading.Thread(
                target=self._run_accept_loop,
                name="BluetoothAcceptLoop",
                daemon=True,
            )
            self.listen_thread.start()
            return True
        except Exception as e:
            logger.warning(
                "Could not start Bluetooth RFCOMM server: %s. "
                "(Ensure bluetoothd is running & adapter is powered)",
                e,
            )
            if self.server_sock:
                try:
                    self.server_sock.close()
                except OSError:
                    pass
                self.server_sock = None
            return False

    def _run_accept_loop(self) -> None:
        while not self._stop_event.is_set() and self.is_running:
            server_sock = self.server_sock
            if server_sock is None:
                break
            try:
                sock, addr = server_sock.accept()
            except OSError as e:
                if not self._stop_event.is_set() and self.is_running:
                    logger.error("Bluetooth accept error: %s", e)
                break

            logger.info("Bluetooth client connected from %s", addr)
            with self._client_lock:
                self._next_conn_id += 1
                conn_id = self._next_conn_id
                self._all_client_socks.add(sock)
                thread = threading.Thread(
                    target=self._handle_connection,
                    args=(conn_id, sock, addr),
                    name=f"BluetoothClient-{conn_id}",
                    daemon=True,
                )
                self._client_threads.add(thread)
            thread.start()

    def _handle_connection(self, conn_id: int, sock: socket.socket, addr) -> None:
        session_token: Optional[str] = None
        client_id = addr[0] if isinstance(addr, tuple) and addr else str(addr)
        try:
            sock.settimeout(HANDSHAKE_TIMEOUT_SEC)
            salt = self.security.generate_challenge()
            hello_msg = {
                "type": MSG_HELLO,
                "server_name": self.server_name,
                "version": "1.0",
                "salt": salt,
                "transport": "bluetooth",
            }
            if not self._raw_send(sock, hello_msg):
                return

            line_bytes, overflowed, leftover = read_handshake_line(
                sock, max_bytes=MAX_HANDSHAKE_LINE_BYTES
            )
            if overflowed:
                self._raw_send(sock, {"type": MSG_AUTH_FAIL, "message": "Handshake message too large"})
                return
            if not line_bytes:
                return

            req = decode_message_bytes(line_bytes)
            if not req or req.get("type") != MSG_AUTH:
                self._raw_send(sock, {"type": MSG_AUTH_FAIL, "message": "Expected AUTH"})
                return

            raw_pin = req.get("pin")
            token = req.get("token")
            raw_device_name = req.get("device_name", "Bluetooth Client")
            device_name = (
                raw_device_name.strip()[:80]
                if isinstance(raw_device_name, str) and raw_device_name.strip()
                else "Bluetooth Client"
            )

            ok, session_or_err = self.security.verify_auth(
                salt,
                provided_token=token,
                raw_pin=raw_pin,
                client_id=client_id,
            )
            if not ok:
                logger.warning("BT auth failed for %s: %s", addr, session_or_err)
                self._raw_send(sock, {"type": MSG_AUTH_FAIL, "message": session_or_err})
                return

            session_token = session_or_err
            if self._stop_event.is_set() or not self.is_running:
                self.security.revoke_session(session_token)
                return

            with self._promote_lock:
                with self._client_lock:
                    prev_sock = self.client_sock
                    prev_token = self.active_session_token
                    had_prev = prev_sock is not None

                if had_prev:
                    self.typing_worker.stop()
                    self._safe_release_all()

                with self._client_lock:
                    if self._stop_event.is_set() or not self.is_running:
                        self.security.revoke_session(session_token)
                        return
                    self.client_sock = sock
                    self.client_addr = addr
                    self.active_session_token = session_token
                    self._active_conn_id = conn_id

                if prev_token:
                    self.security.revoke_session(prev_token)
                if prev_sock is not None and prev_sock is not sock:
                    self._safe_close_socket(prev_sock)

            logger.info("BT client authenticated (%s): %s", device_name, addr)

            if not self._raw_send(sock, {
                "type": MSG_AUTH_OK,
                "session_token": session_token,
                "server_name": self.server_name,
                "message": "Authenticated successfully over Bluetooth",
            }):
                return

            if self.on_client_status_change:
                self.on_client_status_change("CONNECTED_BT", f"{device_name} ({addr})")

            sock.settimeout(STREAM_READ_TIMEOUT_SEC)
            self._process_stream(conn_id, sock, leftover)
        except socket.timeout:
            logger.warning("BT client %s handshake timed out", addr)
        except Exception as e:
            if not self._stop_event.is_set():
                logger.error("Error in BT handshake/session: %s", e)
        finally:
            self._disconnect_if_active(conn_id)
            with self._client_lock:
                self._all_client_socks.discard(sock)
                self._client_threads.discard(threading.current_thread())
            self._safe_close_socket(sock)

    def _process_stream(self, conn_id: int, sock: socket.socket, initial_bytes: bytes = b"") -> None:
        stream_buf = LineStreamBuffer(max_line_bytes=MAX_MESSAGE_BYTES)
        handler = MessageHandler(
            backend=self.backend,
            typing_worker=self.typing_worker,
            send_fn=lambda payload: self._send_for_conn(conn_id, payload),
            on_disconnect_requested=lambda: self._disconnect_if_active(conn_id),
            transport_name="Bluetooth",
            on_error=self._emit_error,
        )

        if initial_bytes:
            lines, overflowed = stream_buf.feed(initial_bytes)
            if overflowed:
                self._emit_error("BT client exceeded maximum message size; disconnecting.")
                return
            for raw_line in lines:
                if not raw_line.strip():
                    continue
                msg = decode_message_bytes(raw_line)
                if msg is not None:
                    handler.handle_message(msg)
                    if not self._is_active_conn(conn_id):
                        return

        while not self._stop_event.is_set() and self.is_running and self._is_active_conn(conn_id):
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                lines, overflowed = stream_buf.feed(chunk)
                if overflowed:
                    self._emit_error("BT client exceeded maximum message size; disconnecting.")
                    break
                for raw_line in lines:
                    if not raw_line.strip():
                        continue
                    msg = decode_message_bytes(raw_line)
                    if msg is None:
                        logger.warning("Ignored malformed JSON or invalid UTF-8 line from BT client")
                        continue
                    handler.handle_message(msg)
                    if not self._is_active_conn(conn_id):
                        return
            except socket.timeout:
                continue
            except OSError as e:
                if not self._stop_event.is_set() and self._is_active_conn(conn_id):
                    logger.error("BT socket read error: %s", e)
                break

    def _is_active_conn(self, conn_id: int) -> bool:
        with self._client_lock:
            return self._active_conn_id == conn_id and self.client_sock is not None

    def _send_for_conn(self, conn_id: int, payload: dict) -> bool:
        with self._client_lock:
            if self._active_conn_id != conn_id or self.client_sock is None:
                return False
            sock = self.client_sock
        return self._raw_send(sock, payload)

    def _raw_send(self, sock: socket.socket, payload: dict) -> bool:
        try:
            data = encode_message(payload)
            with self.send_lock:
                sock.sendall(data)
            return True
        except OSError as e:
            if not self._stop_event.is_set():
                logger.error("BT socket write error: %s", e)
            return False

    def send_to_client(self, payload: dict) -> bool:
        with self._client_lock:
            sock = self.client_sock
        if sock is None:
            return False
        return self._raw_send(sock, payload)

    def _safe_close_socket(self, sock: socket.socket) -> None:
        try:
            sock.close()
        except OSError:
            pass

    def _safe_release_all(self) -> None:
        try:
            self.backend.release_all()
        except Exception as e:
            logger.debug("Error releasing backend inputs: %s", e)

    def _disconnect_if_active(self, conn_id: int) -> None:
        with self._client_lock:
            if self._active_conn_id != conn_id or self.client_sock is None:
                return
            sock = self.client_sock
            token = self.active_session_token
            self.client_sock = None
            self.client_addr = None
            self.active_session_token = None
            self._active_conn_id = 0

        self.typing_worker.stop()
        self._safe_release_all()
        self._safe_close_socket(sock)
        if token:
            self.security.revoke_session(token)
        if self.on_client_status_change:
            self.on_client_status_change("DISCONNECTED", None)

    def _disconnect_client(self) -> None:
        with self._client_lock:
            conn_id = self._active_conn_id
            has_client = self.client_sock is not None
        if has_client and conn_id:
            self._disconnect_if_active(conn_id)
        else:
            if self.typing_worker.is_running:
                self.typing_worker.stop()
            self._safe_release_all()

    def stop(self) -> None:
        self._stop_event.set()
        self.is_running = False

        server_sock = self.server_sock
        self.server_sock = None
        if server_sock is not None:
            self._safe_close_socket(server_sock)

        self._disconnect_client()
        with self._client_lock:
            pending_socks = list(self._all_client_socks)
            client_threads = list(self._client_threads)
        for sock in pending_socks:
            self._safe_close_socket(sock)

        cur = threading.current_thread()
        for t in (self.listen_thread, *client_threads):
            if t is not None and t is not cur and t.is_alive():
                t.join(timeout=2.0)

        self.listen_thread = None
