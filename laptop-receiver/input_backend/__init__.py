"""
Input backend package with lazy platform-specific imports so Windows never
imports Linux-only modules such as fcntl/linux_uinput.
"""

from .base import BaseInputBackend
from .mock_backend import MockInputBackend
from .manager import get_input_backend

__all__ = ["BaseInputBackend", "MockInputBackend", "get_input_backend"]


def __getattr__(name: str):
    if name == "LinuxUInputBackend":
        from .linux_uinput import LinuxUInputBackend
        return LinuxUInputBackend
    if name == "WindowsSendInputBackend":
        from .windows_sendinput import WindowsSendInputBackend
        return WindowsSendInputBackend
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
