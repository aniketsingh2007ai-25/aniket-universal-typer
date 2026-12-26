#!/usr/bin/env python3
"""
Aniket Universal Typer — Windows Terminal Receiver Entrypoint.

Terminal-based (no GUI framework) Wi-Fi receiver reusing the shared
WifiServer, TypingWorker, MessageHandler, WindowsSendInputBackend,
config/logging management, and ui.status_display terminal UI.
"""

import argparse
import os
import signal
import sys
import threading
from pathlib import Path
from typing import Callable, List, Optional

# Ensure package directory is importable both from source and frozen builds
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.auth import SecurityManager
from core.config import (
    AppConfig,
    get_config_path,
    get_log_path,
    load_config,
    save_config,
    setup_logging,
)
from core.server_wifi import WifiServer
from input_backend.base import BaseInputBackend
from input_backend.manager import get_input_backend
from ui.status_display import (
    configure_console_encoding,
    print_banner,
    print_error,
    print_status_change,
    print_typing_event,
    refresh_terminal_capabilities,
)


def _set_console_title(title: str) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(title)
    except Exception:
        pass


def _register_windows_console_handler(on_close: Callable[[], None]):
    """
    Register Win32 SetConsoleCtrlHandler so closing the Command Prompt window
    or pressing Ctrl+Break / Ctrl+C triggers clean shutdown & release_all().
    Returns a handle reference that must stay alive for the process lifetime.
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        handler_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)

        def _ctrl_handler(_ctrl_type: int) -> bool:
            on_close()
            return True

        cb = handler_type(_ctrl_handler)
        if ctypes.windll.kernel32.SetConsoleCtrlHandler(cb, True):
            return (cb, handler_type)
    except Exception:
        pass
    return None


def _unregister_windows_console_handler(handle) -> None:
    if sys.platform != "win32" or handle is None:
        return
    try:
        import ctypes
        cb, _ = handle
        ctypes.windll.kernel32.SetConsoleCtrlHandler(cb, False)
    except Exception:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Aniket Universal Typer — Windows Terminal Receiver (Wi-Fi)"
    )
    parser.add_argument("--pin", default=None, help="Authentication PIN (overrides saved config)")
    parser.add_argument("--port", type=int, default=None, help="TCP port for Wi-Fi (overrides saved config)")
    parser.add_argument("--name", default=None, help="Custom receiver broadcast name")
    parser.add_argument("--mock", action="store_true", help="Force mock input backend for testing")
    parser.add_argument("--save-config", action="store_true", help="Save CLI PIN/port/name overrides to config")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose debug logging")
    return parser


def _maybe_pause_on_error() -> None:
    """When run as a frozen double-clicked console exe, pause so errors remain readable."""
    if getattr(sys, "frozen", False) and sys.stdin is not None and sys.stdin.isatty():
        try:
            input("\nPress Enter to exit...")
        except EOFError:
            pass


def run_receiver(
    argv: Optional[List[str]] = None,
    *,
    config_path: Optional[Path] = None,
    log_path: Optional[Path] = None,
    shutdown_event: Optional[threading.Event] = None,
    backend_override: Optional[BaseInputBackend] = None,
    install_signals: bool = True,
    on_started: Optional[Callable[[WifiServer], None]] = None,
) -> int:
    """Run the terminal Wi-Fi receiver lifecycle and return a process exit code."""
    configure_console_encoding()
    refresh_terminal_capabilities()
    _set_console_title("Aniket Universal Typer — Receiver")

    parser = build_parser()
    args = parser.parse_args(argv)

    cfg_path = Path(config_path) if config_path is not None else get_config_path()
    target_log = Path(log_path) if log_path is not None else get_log_path()

    cfg = load_config(cfg_path)
    pin = cfg.pin if args.pin is None else args.pin.strip()
    port = cfg.port if args.port is None else args.port
    server_name = (cfg.server_name or None) if args.name is None else args.name.strip()
    verbose = cfg.verbose or args.verbose

    if not pin:
        print_error("Authentication PIN cannot be empty.")
        return 1
    if not (1 <= port <= 65535):
        print_error(f"Invalid TCP port: {port} (must be between 1 and 65535).")
        return 1

    if args.save_config:
        updated = AppConfig(pin=pin, port=port, server_name=server_name or "", verbose=verbose)
        if not save_config(updated, cfg_path):
            print_error(f"Could not save configuration to {cfg_path}")
            return 1

    setup_logging(verbose=verbose, log_file=target_log, enable_console=True)

    # 1. Initialize Input Backend (do not silently mask real Windows init failures)
    try:
        backend = backend_override if backend_override is not None else get_input_backend(force_mock=args.mock)
    except Exception as e:
        print_error(f"Could not initialize input backend: {e}")
        return 1

    backend_name = backend.__class__.__name__
    security = SecurityManager(pin=pin)

    # 2. Initialize Wi-Fi Server (shared core, zero duplicated networking/typing logic)
    wifi_server = WifiServer(
        backend=backend,
        security=security,
        port=port,
        server_name=server_name or None,
    )
    wifi_server.on_client_status_change = print_status_change
    wifi_server.on_typing_status_change = print_typing_event
    wifi_server.on_error = print_error

    try:
        wifi_server.start()
    except OSError as e:
        print_error(f"Could not start Wi-Fi server on port {port}: {e}")
        if sys.platform == "win32":
            print_error("Check if another receiver is already running or allow the port in Windows Firewall.")
        try:
            backend.release_all()
        except Exception:
            pass
        try:
            backend.close()
        except Exception:
            pass
        return 1

    stop_evt = shutdown_event if shutdown_event is not None else threading.Event()
    stopped_once = threading.Lock()
    cleaned_up = False

    def trigger_stop() -> None:
        stop_evt.set()

    def cleanup() -> None:
        nonlocal cleaned_up
        with stopped_once:
            if cleaned_up:
                return
            cleaned_up = True
        print("\nStopping Aniket Universal Typer Receiver...")
        wifi_server.stop()
        try:
            backend.release_all()
        except Exception:
            pass
        try:
            backend.close()
        except Exception:
            pass
        print("Receiver stopped cleanly.")

    # Install signal & Windows console close handlers
    prev_handlers = {}
    win_ctrl_handle = None
    if install_signals:
        def _sig_handler(_sig, _frame) -> None:
            trigger_stop()

        for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
            sig = getattr(signal, sig_name, None)
            if sig is not None:
                try:
                    prev_handlers[sig] = signal.getsignal(sig)
                    signal.signal(sig, _sig_handler)
                except (ValueError, OSError):
                    pass
        win_ctrl_handle = _register_windows_console_handler(trigger_stop)

    bt_status = "Disabled on Windows (Wi-Fi mode)" if sys.platform == "win32" else "Disabled (Wi-Fi mode)"
    print_banner(
        name=wifi_server.server_name,
        ip=wifi_server.local_ip,
        port=wifi_server.port,
        pin=pin,
        bt_status=bt_status,
        backend_name=backend_name,
        local_ips=wifi_server.local_ips,
        status_text="Running (Listening)",
        log_path=str(target_log),
        show_firewall_hint=(sys.platform == "win32"),
    )

    if on_started is not None:
        on_started(wifi_server)

    try:
        while not stop_evt.is_set():
            stop_evt.wait(0.5)
    except KeyboardInterrupt:
        stop_evt.set()
    finally:
        cleanup()
        _unregister_windows_console_handler(win_ctrl_handle)
        for sig, prev in prev_handlers.items():
            try:
                signal.signal(sig, prev)
            except (ValueError, OSError):
                pass

    return 0


def main() -> None:
    exit_code = run_receiver()
    if exit_code != 0:
        _maybe_pause_on_error()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
