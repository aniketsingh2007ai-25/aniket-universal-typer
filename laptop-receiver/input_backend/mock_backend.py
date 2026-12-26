"""
Mock / Test Input Backend for Aniket Universal Typer.
Used for testing, diagnostics, and running in restricted test environments.
"""

import logging
from typing import List, Optional
from .base import BaseInputBackend

logger = logging.getLogger("UniversalTyper.MockBackend")


class MockInputBackend(BaseInputBackend):
    def __init__(self):
        self.log_history = []
        self.last_error: Optional[str] = None
        logger.info("Initialized Mock/Simulation Input Backend")

    def mouse_move(self, dx: float, dy: float) -> None:
        self.log_history.append(("mouse_move", dx, dy))

    def mouse_button(self, button: str, down: bool) -> None:
        self.log_history.append(("mouse_button", button, down))

    def mouse_click(self, button: str = "left") -> None:
        self.log_history.append(("mouse_click", button))

    def mouse_double_click(self, button: str = "left") -> None:
        self.log_history.append(("mouse_double_click", button))

    def mouse_scroll(self, dx: int, dy: int) -> None:
        self.log_history.append(("mouse_scroll", dx, dy))

    def key_down(self, key: str) -> None:
        self.log_history.append(("key_down", key))

    def key_up(self, key: str) -> None:
        self.log_history.append(("key_up", key))

    def key_tap(self, key: str) -> None:
        self.log_history.append(("key_tap", key))

    def key_shortcut(self, modifiers: List[str], key: str) -> None:
        self.log_history.append(("key_shortcut", modifiers, key))

    def type_char(self, char: str) -> bool:
        if not isinstance(char, str) or len(char) != 1:
            self.last_error = f"Expected single character, got {char!r}"
            return False
        self.log_history.append(("type_char", char))
        return True

    def release_all(self) -> None:
        self.log_history.append(("release_all",))

    def close(self) -> None:
        self.release_all()
        logger.info("Closed Mock Input Backend")
