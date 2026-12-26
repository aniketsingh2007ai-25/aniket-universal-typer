#!/usr/bin/env python3
"""
Aniket Universal Typer — Desktop Receiver Main Entrypoint.
Accepts connections over Wi-Fi (and Bluetooth on Linux), dispatches native
keyboard and mouse input events.
"""

import argparse
import os
import signal
import sys
import threading

# Ensure package directory is in sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from core.auth import SecurityManager
from core.config import setup_logging
from core.protocol import DEFAULT_TCP_PORT
from core.server_bluetooth import BluetoothServer
from core.server_wifi import WifiServer
from input_backend.manager import get_input_backend
from ui.status_display import print_banner, print_error, print_status_change, print_typing_event


def main():
    parser = argparse.ArgumentParser(
        description="Aniket Universal Typer — Cross-Platform Laptop Receiver"
    )
    parser.add_argument("--pin", default="1234", help="Security PIN for pairing (default: 1234)")
    parser.add_argument("--port", type=int, default=DEFAULT_TCP_PORT, help=f"TCP Port for Wi-Fi (default: {DEFAULT_TCP_PORT})")
    parser.add_argument("--name", default=None, help="Custom laptop broadcast name")
    parser.add_argument("--no-bt", action="store_true", help="Disable Bluetooth RFCOMM server")
    parser.add_argument("--mock", action="store_true", help="Force mock input backend for simulation")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose debug logging")

    args = parser.parse_args()

    setup_logging(verbose=args.verbose)

    # 1. Initialize Input Backend
    try:
        backend = get_input_backend(force_mock=args.mock)
    except Exception as e:
        print(f"ERROR: Could not initialize input backend: {e}", file=sys.stderr)
        sys.exit(1)
    backend_name = backend.__class__.__name__

    # 2. Security Manager
    security = SecurityManager(pin=args.pin)

    # 3. Wi-Fi Server
    wifi_server = WifiServer(
        backend=backend,
        security=security,
        port=args.port,
        server_name=args.name,
    )
    wifi_server.on_client_status_change = print_status_change
    wifi_server.on_typing_status_change = print_typing_event
    wifi_server.on_error = print_error
    try:
        wifi_server.start()
    except OSError as e:
        print(f"ERROR: Could not start Wi-Fi server on port {args.port}: {e}", file=sys.stderr)
        backend.close()
        sys.exit(1)

    # 4. Bluetooth Server (Linux only)
    bt_server = None
    if args.no_bt:
        bt_status_text = "Disabled by flag (--no-bt)"
    elif sys.platform == "win32":
        bt_status_text = "Unavailable on Windows (Wi-Fi mode)"
    else:
        bt_server = BluetoothServer(
            backend=backend,
            security=security,
            server_name=args.name,
        )
        bt_server.on_client_status_change = print_status_change
        bt_ok = bt_server.start()
        bt_status_text = "Active (Channel 1)" if bt_ok else "Unavailable / No Adapter"

    # Print Interactive Banner
    print_banner(
        name=wifi_server.server_name,
        ip=wifi_server.local_ip,
        port=wifi_server.port,
        pin=args.pin,
        bt_status=bt_status_text,
        backend_name=backend_name,
    )

    shutdown_event = threading.Event()

    def handle_exit(sig, frame):
        shutdown_event.set()

    signal.signal(signal.SIGINT, handle_exit)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_exit)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, handle_exit)

    # Keep main thread alive until shutdown signal
    try:
        while not shutdown_event.is_set():
            shutdown_event.wait(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        print("\nStopping Aniket Universal Typer Receiver...")
        wifi_server.stop()
        if bt_server:
            bt_server.stop()
        backend.close()
        print("Receiver stopped cleanly.")


if __name__ == "__main__":
    main()
