"""
Input Backend Manager.
Detects platform and permissions lazily, ensuring Linux-only modules (fcntl,
/dev/uinput) are never imported on Windows and vice versa.
"""

import os
import sys
import logging
from .base import BaseInputBackend
from .mock_backend import MockInputBackend

logger = logging.getLogger("UniversalTyper.BackendManager")


def get_input_backend(force_mock: bool = False) -> BaseInputBackend:
    if force_mock:
        logger.info("Using forced MockInputBackend")
        return MockInputBackend()

    if sys.platform.startswith("linux"):
        if os.path.exists("/dev/uinput"):
            try:
                # Test opening before importing backend
                fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
                os.close(fd)
                from .linux_uinput import LinuxUInputBackend
                logger.info("Direct /dev/uinput access verified. Using LinuxUInputBackend.")
                return LinuxUInputBackend("/dev/uinput")
            except PermissionError:
                logger.warning(
                    "\n"
                    "==========================================================\n"
                    "⚠️  WARNING: /dev/uinput permission denied!\n"
                    "To allow normal users to simulate keyboard and mouse:\n"
                    "  Run: sudo ./setup_permissions.sh\n"
                    "Or launch receiver with: sudo python3 receiver.py\n"
                    "Falling back to diagnostic MockInputBackend for now.\n"
                    "==========================================================\n"
                )
                return MockInputBackend()
            except Exception as e:
                logger.error("Failed to initialize /dev/uinput: %s", e)
                return MockInputBackend()
        else:
            logger.warning("/dev/uinput not found! Ensure uinput kernel module is loaded (`sudo modprobe uinput`).")
            return MockInputBackend()

    if sys.platform == "win32":
        from .windows_sendinput import WindowsSendInputBackend
        try:
            backend = WindowsSendInputBackend()
            logger.info("Windows platform detected. Using WindowsSendInputBackend.")
            return backend
        except Exception as e:
            msg = (
                f"Failed to initialize Windows SendInput backend: {e}. "
                "Refusing to fall back silently to MockInputBackend."
            )
            logger.error(msg)
            raise RuntimeError(msg) from e

    logger.info("Unsupported platform detected (%s). Using MockInputBackend.", sys.platform)
    return MockInputBackend()
