"""
Base abstract input backend for Aniket Universal Typer.
Allows plugging in Linux uinput, Wayland tools, X11, or Windows SendInput backends.
"""

from abc import ABC, abstractmethod
from typing import List, Optional


class BaseInputBackend(ABC):
    """Abstract interface for mouse and keyboard event dispatch."""

    last_error: Optional[str] = None

    @abstractmethod
    def mouse_move(self, dx: float, dy: float) -> None:
        """Move cursor relatively by (dx, dy)."""
        pass

    @abstractmethod
    def mouse_button(self, button: str, down: bool) -> None:
        """Press or release a mouse button ('left', 'right', 'middle')."""
        pass

    @abstractmethod
    def mouse_click(self, button: str = "left") -> None:
        """Click a mouse button."""
        pass

    @abstractmethod
    def mouse_double_click(self, button: str = "left") -> None:
        """Double click a mouse button."""
        pass

    @abstractmethod
    def mouse_scroll(self, dx: int, dy: int) -> None:
        """Scroll vertically (dy) and horizontally (dx)."""
        pass

    @abstractmethod
    def key_down(self, key: str) -> None:
        """Press down a key (e.g. 'CTRL', 'SHIFT', 'ALT', 'ENTER')."""
        pass

    @abstractmethod
    def key_up(self, key: str) -> None:
        """Release a key."""
        pass

    @abstractmethod
    def key_tap(self, key: str) -> None:
        """Tap (down and up) a key."""
        pass

    @abstractmethod
    def key_shortcut(self, modifiers: List[str], key: str) -> None:
        """Execute a keyboard shortcut such as Ctrl+C, Ctrl+V, Ctrl+Z, Ctrl+A."""
        pass

    @abstractmethod
    def type_char(self, char: str) -> bool:
        """Type a single character. Returns False if dispatch failed."""
        pass

    def release_all(self) -> None:
        """Release any currently held keys or mouse buttons (safe default no-op)."""
        pass

    @abstractmethod
    def close(self) -> None:
        """Clean up and release any created virtual devices."""
        pass
