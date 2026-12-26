"""
Wi-Fi Server (TCP + UDP Discovery) for Aniket Universal Typer.
Uses byte-buffered UTF-8 NDJSON framing, per-client handshake threads,
TCP keepalive, safe Windows/Linux socket options, and unified MessageHandler.
"""

import json
import logging
import socket
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set

from input_backend.base import BaseInputBackend
from .auth import SecurityManager
from .message_handler import MessageHandler
from .network_utils import (
    configure_tcp_client_socket,
    configure_tcp_server_socket,
    get_broadcast_addresses,
    get_local_ipv4_addresses,
    get_primary_local_ip,
)
from .protocol import (
    DEFAULT_TCP_PORT,
    DISCOVERY_PORT,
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

logger = logging.getLogger("UniversalTyper.WifiServer")

HANDSHAKE_TIMEOUT_SEC = 15.0
STREAM_READ_TIMEOUT_SEC = 1.0
BEACON_INTERVAL_SEC = 2.0


def get_local_ip() -> str:
    """Retrieve primary local network IP address (backward-compatible helper)."""
    return get_primary_local_ip()


class WifiServer:
    def __init__(
        self,
        backend: BaseInputBackend,
        security: SecurityManager,
        host: str = "0.0.0.0",
        port: int = DEFAULT_TCP_PORT,
        server_name: Optional[str] = None,
    ):
        self.backend = backend
        self.security = security
        self.host = host
        self.port = port
        self.server_name = server_name or socket.gethostname()
        self.local_ip = get_primary_local_ip()
        self.local_ips: List[str] = get_local_ipv4_addresses()

        self.typing_worker = TypingWorker(self.backend)
        self._setup_typing_callbacks()

        self._client_lock = threading.RLock()
        self._promote_lock = threading.Lock()
        self.send_lock = threading.Lock()
        self._stop_event = threading.Event()

        self.tcp_server_sock: Optional[socket.socket] = None
        self.udp_broadcast_sock: Optional[socket.socket] = None

        self.client_sock: Optional[socket.socket] = None
        self.client_addr = None
        self.active_session_token: Optional[str] = None
        self._active_conn_id = 0
        self._next_conn_id = 0
        self._all_client_socks: Set[socket.socket] = set()
        self._client_threads: Set[threading.Thread] = set()

        self.is_running = False
        self.tcp_thread: Optional[threading.Thread] = None
        self.udp_thread: Optional[threading.Thread] = None

        # Observer callbacks
        self.on_client_status_change: Optional[Callable[[str, Optional[str]], None]] = None
        self.on_typing_status_change: Optional[Callable[[Dict[str, Any]], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None

    def _emit_error(self, message: str) -> None:
        if self.on_error:
            self.on_error(message)

    def _emit_typing_event(self, payload: Dict[str, Any]) -> None:
        self.send_to_client(payload)
        if self.on_typing_status_change:
            self.on_typing_status_change(payload)

    def _setup_typing_callbacks(self) -> None:
        def on_countdown(rem: int, total: int) -> None:
            self._emit_typing_event({
                "type": MSG_TYPING_COUNTDOWN,
                "seconds_remaining": rem,
                "total_seconds": total,
            })

        def on_prog(typed: int, total: int, pct: int) -> None:
            self._emit_typing_event({
                "type": MSG_TYPING_PROGRESS,
                "typed_chars": typed,
                "total_chars": total,
                "percent": pct,
            })

        def on_comp(total: int, elapsed: float) -> None:
            self._emit_typing_event({
                "type": MSG_TYPING_COMPLETE,
                "total_chars": total,
                "elapsed_seconds": round(elapsed, 2),
            })

        def on_pause() -> None:
            self._emit_typing_event({"type": MSG_TYPING_PAUSED})

        def on_res() -> None:
            self._emit_typing_event({"type": MSG_TYPING_RESUMED})

        def on_stop() -> None:
            self._emit_typing_event({"type": MSG_TYPING_STOPPED})

        def on_err(err_msg: str) -> None:
            self._emit_typing_event({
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

    def start(self) -> None:
        if self.is_running:
            return

        self.local_ip = get_primary_local_ip()
        self.local_ips = get_local_ipv4_addresses()
        self._stop_event.clear()

        # Bind TCP server first so failures leave is_running=False cleanly
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            configure_tcp_server_socket(server_sock)
            server_sock.bind((self.host, self.port))
            server_sock.listen(5)
            # Keep bound port accurate if port=0 was passed in tests
            self.port = server_sock.getsockname()[1]
        except Exception:
            try:
                server_sock.close()
            except OSError:
                pass
            raise

        self.tcp_server_sock = server_sock
        self.is_running = True
        logger.info("TCP Server listening on %s:%d", self.host, self.port)

        self.tcp_thread = threading.Thread(
            target=self._run_tcp_accept_loop,
            name="WifiAcceptLoop",
            daemon=True,
        )
        self.tcp_thread.start()

        self.udp_thread = threading.Thread(
            target=self._run_udp_beacon_loop,
            name="WifiUdpBeacon",
            daemon=True,
        )
        self.udp_thread.start()

    def _run_udp_beacon_loop(self) -> None:
        """Broadcasts server presence to local subnets so Android can discover it automatically."""
        sock: Optional[socket.socket] = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.settimeout(1.0)
            self.udp_broadcast_sock = sock
            logger.info("UDP Discovery beacon active on port %d", DISCOVERY_PORT)

            while not self._stop_event.is_set() and self.is_running:
                # Refresh IP list dynamically so Wi-Fi/DHCP changes never leave stale beacons
                current_ip = get_primary_local_ip()
                current_ips = get_local_ipv4_addresses()
                self.local_ip = current_ip
                self.local_ips = current_ips

                beacon_data = json.dumps({
                    "type": "DISCOVERY_BEACON",
                    "name": self.server_name,
                    "ip": current_ip,
                    "port": self.port,
                    "version": "1.0",
                    "auth_required": True,
                }).encode("utf-8")

                for target in get_broadcast_addresses(current_ips):
                    if self._stop_event.is_set():
                        break
                    try:
                        sock.sendto(beacon_data, (target, DISCOVERY_PORT))
                    except OSError:
                        pass

                self._stop_event.wait(BEACON_INTERVAL_SEC)
        except Exception as e:
            if not self._stop_event.is_set():
                msg = f"UDP Beacon loop error: {e}"
                logger.error(msg)
                self._emit_error(msg)
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            if self.udp_broadcast_sock is sock:
                self.udp_broadcast_sock = None

    def _run_tcp_accept_loop(self) -> None:
        """Accepts incoming TCP connections and spawns per-client handshake threads."""
        while not self._stop_event.is_set() and self.is_running:
            server_sock = self.tcp_server_sock
            if server_sock is None:
                break
            try:
                sock, addr = server_sock.accept()
            except OSError as e:
                if not self._stop_event.is_set() and self.is_running:
                    logger.error("Error accepting connection: %s", e)
                break

            logger.info("New incoming connection from %s:%d", addr[0], addr[1])
            configure_tcp_client_socket(sock)

            with self._client_lock:
                self._next_conn_id += 1
                conn_id = self._next_conn_id
                self._all_client_socks.add(sock)
                thread = threading.Thread(
                    target=self._handle_client_connection,
                    args=(conn_id, sock, addr),
                    name=f"WifiClient-{conn_id}",
                    daemon=True,
                )
                self._client_threads.add(thread)
            thread.start()

    def _handle_client_connection(self, conn_id: int, sock: socket.socket, addr) -> None:
        """Authenticate a client before replacing any existing active session."""
        session_token: Optional[str] = None
        client_ip = addr[0] if isinstance(addr, tuple) and addr else str(addr)
        try:
            sock.settimeout(HANDSHAKE_TIMEOUT_SEC)
            salt = self.security.generate_challenge()

            # Step 1: Send HELLO
            hello_msg = {
                "type": MSG_HELLO,
                "server_name": self.server_name,
                "version": "1.0",
                "salt": salt,
                "local_ip": self.local_ip,
            }
            if not self._raw_send(sock, hello_msg):
                return

            # Step 2: Read AUTH line with byte-buffered framing & size bound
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
            raw_device_name = req.get("device_name", "Android Device")
            device_name = raw_device_name.strip()[:80] if isinstance(raw_device_name, str) and raw_device_name.strip() else "Android Device"

            ok, session_or_err = self.security.verify_auth(
                salt,
                provided_token=token,
                raw_pin=raw_pin,
                client_id=client_ip,
            )
            if not ok:
                logger.warning("Authentication failed for client %s: %s", addr, session_or_err)
                self._raw_send(sock, {"type": MSG_AUTH_FAIL, "message": session_or_err})
                return

            session_token = session_or_err

            if self._stop_event.is_set() or not self.is_running:
                self.security.revoke_session(session_token)
                return

            # Promote only after authentication succeeds (so bad probes can't kick active phone)
            with self._promote_lock:
                if self._stop_event.is_set() or not self.is_running:
                    self.security.revoke_session(session_token)
                    return

                prev_sock = None
                prev_token = None
                with self._client_lock:
                    prev_sock = self.client_sock
                    prev_token = self.active_session_token
                    had_prev = prev_sock is not None

                if had_prev:
                    logger.info("Replacing previous client session with newly authenticated %s", addr)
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

            logger.info("Client authenticated successfully (%s): %s", device_name, addr)

            # Step 3: Send AUTH_OK
            if not self._raw_send(sock, {
                "type": MSG_AUTH_OK,
                "session_token": session_token,
                "server_name": self.server_name,
                "message": "Authenticated successfully",
            }):
                return

            if self.on_client_status_change:
                self.on_client_status_change("CONNECTED", f"{device_name} ({client_ip})")

            # Switch to continuous byte-buffered command stream
            sock.settimeout(STREAM_READ_TIMEOUT_SEC)
            self._process_client_stream(conn_id, sock, leftover)

        except socket.timeout:
            logger.warning("Client %s handshake timed out", addr)
        except Exception as e:
            if not self._stop_event.is_set():
                logger.error("Error during client session %s: %s", addr, e)
        finally:
            self._disconnect_if_active(conn_id)
            with self._client_lock:
                self._all_client_socks.discard(sock)
                self._client_threads.discard(threading.current_thread())
            self._safe_close_socket(sock)

    def _process_client_stream(self, conn_id: int, sock: socket.socket, initial_bytes: bytes = b"") -> None:
        """Processes continuous commands from an authenticated client using byte-buffered framing."""
        stream_buf = LineStreamBuffer(max_line_bytes=MAX_MESSAGE_BYTES)
        handler = MessageHandler(
            backend=self.backend,
            typing_worker=self.typing_worker,
            send_fn=lambda payload: self._send_for_conn(conn_id, payload),
            on_disconnect_requested=lambda: self._disconnect_if_active(conn_id),
            transport_name="Wi-Fi",
            on_error=self._emit_error,
        )

        # Drain any pipelined bytes received during handshake read
        if initial_bytes:
            lines, overflowed = stream_buf.feed(initial_bytes)
            if overflowed:
                self._emit_error("Client exceeded maximum message size; disconnecting.")
                return
            for raw_line in lines:
                if not raw_line.strip():
                    continue
                msg = decode_message_bytes(raw_line)
                if msg is None:
                    logger.warning("Ignored malformed JSON or invalid UTF-8 line from client")
                    continue
                handler.handle_message(msg)
                if not self._is_active_conn(conn_id):
                    return

        while not self._stop_event.is_set() and self.is_running and self._is_active_conn(conn_id):
            try:
                chunk = sock.recv(4096)
                if not chunk:
                    logger.info("Client disconnected cleanly")
                    break

                lines, overflowed = stream_buf.feed(chunk)
                if overflowed:
                    msg = f"Client message exceeded {MAX_MESSAGE_BYTES} bytes limit; disconnecting."
                    logger.warning(msg)
                    self._emit_error(msg)
                    break

                for raw_line in lines:
                    if not raw_line.strip():
                        continue
                    msg = decode_message_bytes(raw_line)
                    if msg is None:
                        logger.warning("Ignored malformed JSON or invalid UTF-8 line from client")
                        continue
                    handler.handle_message(msg)
                    if not self._is_active_conn(conn_id):
                        return
            except socket.timeout:
                continue
            except OSError as e:
                if not self._stop_event.is_set() and self._is_active_conn(conn_id):
                    logger.info("Socket read ended: %s", e)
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
                logger.error("Socket write error: %s", e)
            return False

    def send_to_client(self, payload: dict) -> bool:
        """Thread-safe dispatch to the currently active authenticated client."""
        with self._client_lock:
            sock = self.client_sock
        if sock is None:
            return False
        return self._raw_send(sock, payload)

    def _safe_close_socket(self, sock: socket.socket) -> None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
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
        """Disconnect whichever authenticated client is currently active."""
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

        # Unblock accept() and UDP loop immediately
        server_sock = self.tcp_server_sock
        self.tcp_server_sock = None
        if server_sock is not None:
            self._safe_close_socket(server_sock)

        udp_sock = self.udp_broadcast_sock
        self.udp_broadcast_sock = None
        if udp_sock is not None:
            try:
                udp_sock.close()
            except OSError:
                pass

        # Disconnect active client and close any in-flight handshake sockets
        self._disconnect_client()
        with self._client_lock:
            pending_socks = list(self._all_client_socks)
            client_threads = list(self._client_threads)
        for sock in pending_socks:
            self._safe_close_socket(sock)

        # Join worker threads cleanly so immediate restart on the same port succeeds
        cur = threading.current_thread()
        for t in (self.tcp_thread, self.udp_thread, *client_threads):
            if t is not None and t is not cur and t.is_alive():
                t.join(timeout=2.0)

        self.tcp_thread = None
        self.udp_thread = None
