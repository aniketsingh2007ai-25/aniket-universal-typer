"""
Terminal Status Display for Aniket Universal Typer Receiver.
Safely handles ANSI color rendering and Unicode/ASCII fallback across
Ubuntu terminals, Windows Terminal, and legacy Windows Command Prompt.
"""

import os
import shutil
import sys
import threading
from typing import Any, Dict, List, Optional

_print_lock = threading.Lock()
_active_progress_line = False


def configure_console_encoding() -> bool:
    """
    Attempt to configure stdout/stderr for UTF-8 on Windows consoles so Unicode
    device names and text errors render cleanly instead of raising UnicodeEncodeError.
    Returns True if stdout supports UTF-8 afterward.
    """
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    return _supports_unicode()


def _supports_unicode() -> bool:
    if sys.stdout is None:
        return False
    enc = getattr(sys.stdout, "encoding", None) or ""
    if "utf" in enc.lower():
        return True
    try:
        "\u2713".encode(enc or "ascii")
        return True
    except (LookupError, UnicodeEncodeError):
        return False


def _supports_ansi() -> bool:
    if sys.stdout is None or not hasattr(sys.stdout, "isatty"):
        return False
    try:
        if not sys.stdout.isatty():
            return False
    except Exception:
        return False
    if os.environ.get("NO_COLOR"):
        return False
    if sys.platform == "win32":
        # Windows Terminal sets WT_SESSION and natively supports VT sequences
        if os.environ.get("WT_SESSION"):
            return True
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
            mode = ctypes.c_uint32()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
        except Exception:
            return False
        return False
    return True


def _apply_palette(ansi_enabled: bool, unicode_enabled: bool) -> None:
    global _ANSI, _UNICODE
    global CYAN, BLUE, GREEN, YELLOW, RED, MAGENTA, BOLD, DIM, RESET

    _ANSI = ansi_enabled
    _UNICODE = unicode_enabled
    CYAN = "\033[96m" if ansi_enabled else ""
    BLUE = "\033[94m" if ansi_enabled else ""
    GREEN = "\033[92m" if ansi_enabled else ""
    YELLOW = "\033[93m" if ansi_enabled else ""
    RED = "\033[91m" if ansi_enabled else ""
    MAGENTA = "\033[95m" if ansi_enabled else ""
    BOLD = "\033[1m" if ansi_enabled else ""
    DIM = "\033[2m" if ansi_enabled else ""
    RESET = "\033[0m" if ansi_enabled else ""


_ANSI = False
_UNICODE = False
CYAN = BLUE = GREEN = YELLOW = RED = MAGENTA = BOLD = DIM = RESET = ""
_apply_palette(_supports_ansi(), _supports_unicode())


def refresh_terminal_capabilities(
    force_ansi: Optional[bool] = None,
    force_unicode: Optional[bool] = None,
) -> None:
    """Re-evaluate terminal ANSI and Unicode capabilities (e.g. after reconfigure)."""
    ansi = _supports_ansi() if force_ansi is None else force_ansi
    uni = _supports_unicode() if force_unicode is None else force_unicode
    _apply_palette(ansi, uni)


def _platform_label() -> str:
    if sys.platform.startswith("linux"):
        return "Ubuntu Linux"
    if sys.platform == "win32":
        return "Windows"
    return sys.platform


def _safe_write(text: str, stream=None, end: str = "\n", flush: bool = True) -> None:
    target = sys.stdout if stream is None else stream
    if target is None:
        return
    try:
        target.write(text + end)
    except UnicodeEncodeError:
        enc = getattr(target, "encoding", None) or "ascii"
        safe = (text + end).encode(enc, errors="replace").decode(enc, errors="replace")
        target.write(safe)
    if flush:
        try:
            target.flush()
        except Exception:
            pass


def _break_progress_line_locked() -> None:
    global _active_progress_line
    if _active_progress_line:
        _safe_write("", end="\n")
        _active_progress_line = False


def WHITE_NAME(text: str) -> str:
    return f"{BOLD}{text}{RESET}"


def print_banner(
    name: str,
    ip: str,
    port: int,
    pin: str,
    bt_status: str,
    backend_name: str,
    local_ips: Optional[List[str]] = None,
    status_text: str = "Running (Listening)",
    log_path: Optional[str] = None,
    show_firewall_hint: bool = False,
) -> None:
    width = min(72, shutil.get_terminal_size((72, 20)).columns)
    border = "=" * width
    title_prefix = "🚀 " if _UNICODE else ""

    extra_ips = [addr for addr in (local_ips or []) if addr != ip]

    with _print_lock:
        _break_progress_line_locked()
        _safe_write(f"\n{BLUE}{BOLD}{border}{RESET}")
        _safe_write(f"{CYAN}{BOLD}   {title_prefix}ANIKET UNIVERSAL TYPER — RECEIVER{RESET}")
        _safe_write(f"{MAGENTA}      Wireless Keyboard, Mouse & Smart Text Engine for {_platform_label()}{RESET}")
        _safe_write(f"{BLUE}{border}{RESET}")
        _safe_write(f"  {BOLD}Receiver Status:{RESET}    {GREEN}{status_text}{RESET}")
        _safe_write(f"  {BOLD}Hostname / Device:{RESET}  {WHITE_NAME(name)}")
        _safe_write(f"  {BOLD}Local IP Address:{RESET}   {GREEN}{ip}{RESET}")
        if extra_ips:
            _safe_write(f"  {BOLD}Other IPv4 Addrs:{RESET}   {DIM}{', '.join(extra_ips)}{RESET}")
        _safe_write(f"  {BOLD}TCP Port:{RESET}           {GREEN}{port}{RESET}  {DIM}(UDP Discovery 54321){RESET}")
        _safe_write(f"  {BOLD}Bluetooth Status:{RESET}   {bt_status}")
        _safe_write(f"  {BOLD}Input Engine:{RESET}       {backend_name}")
        _safe_write(f"  {BOLD}Authentication PIN:{RESET} {YELLOW}{BOLD}{pin}{RESET}  {DIM}(Enter this PIN in Android App){RESET}")
        if log_path:
            _safe_write(f"  {BOLD}Log File:{RESET}           {DIM}{log_path}{RESET}")
        _safe_write(f"{BLUE}{border}{RESET}")
        if show_firewall_hint:
            _safe_write(
                f"{DIM}  Firewall tip: If Windows prompts, allow access on Private networks.{RESET}"
            )
        _safe_write(f"{DIM}  Connected Device:   None (waiting for Android app...){RESET}")
        _safe_write(f"{DIM}  Press Ctrl+C to stop cleanly.{RESET}\n")


def print_status_change(status: str, detail: Optional[str]) -> None:
    with _print_lock:
        _break_progress_line_locked()
        if status.startswith("CONNECTED"):
            icon = "🟢 " if _UNICODE else ""
            suffix = f" {detail}" if detail else ""
            _safe_write(f"\n{GREEN}{BOLD}{icon}[CONNECTED]{RESET}{suffix}")
        elif status == "DISCONNECTED":
            icon = "🔴 " if _UNICODE else ""
            _safe_write(f"\n{RED}{BOLD}{icon}[DISCONNECTED]{RESET} Waiting for Android app...")
        else:
            suffix = f": {detail}" if detail else ""
            _safe_write(f"\n{YELLOW}[STATUS]{RESET} {status}{suffix}")


def print_typing_event(event: Dict[str, Any]) -> None:
    """Render live typing engine events cleanly in both TTY and plain consoles."""
    global _active_progress_line
    etype = event.get("type", "")
    is_tty = bool(sys.stdout is not None and hasattr(sys.stdout, "isatty") and sys.stdout.isatty())

    with _print_lock:
        if etype == "TYPING_COUNTDOWN":
            rem = event.get("seconds_remaining", 0)
            total = event.get("total_seconds", 0)
            if rem > 0:
                line = f"{YELLOW}[TYPING]{RESET} Starting in {rem}s / {total}s (focus target window)..."
            else:
                line = f"{CYAN}[TYPING]{RESET} Starting now..."
            if is_tty and _ANSI:
                _safe_write(f"\r{line}\033[K", end="")
                _active_progress_line = True
            else:
                _break_progress_line_locked()
                _safe_write(line)

        elif etype == "TYPING_PROGRESS":
            typed = event.get("typed_chars", 0)
            total = event.get("total_chars", 0)
            pct = event.get("percent", 0)
            line = f"{CYAN}[TYPING]{RESET} Progress: {pct:3d}% ({typed}/{total} chars)"
            if is_tty and _ANSI:
                _safe_write(f"\r{line}\033[K", end="")
                _active_progress_line = True
            else:
                _break_progress_line_locked()
                _safe_write(line)

        elif etype == "TYPING_PAUSED":
            _break_progress_line_locked()
            _safe_write(f"{YELLOW}[TYPING]{RESET} Paused by user.")

        elif etype == "TYPING_RESUMED":
            _break_progress_line_locked()
            _safe_write(f"{CYAN}[TYPING]{RESET} Resumed.")

        elif etype == "TYPING_STOPPED":
            _break_progress_line_locked()
            _safe_write(f"{RED}[TYPING]{RESET} Stopped.")

        elif etype == "TYPING_COMPLETE":
            _break_progress_line_locked()
            total = event.get("total_chars", 0)
            elapsed = event.get("elapsed_seconds", 0.0)
            _safe_write(f"{GREEN}[TYPING]{RESET} Complete: {total} chars in {elapsed}s.")

        elif etype == "TYPING_ERROR":
            _break_progress_line_locked()
            msg = event.get("message", "Unknown typing error")
            _safe_write(f"{RED}[TYPING ERROR]{RESET} {msg}", stream=sys.stderr)


def print_error(message: str) -> None:
    """Display an error message clearly without colliding with progress output."""
    with _print_lock:
        _break_progress_line_locked()
        _safe_write(f"{RED}{BOLD}[ERROR]{RESET} {message}", stream=sys.stderr)
