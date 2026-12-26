"""
Cross-platform configuration persistence and logging setup for
Aniket Universal Typer Receiver.

Stores user configuration and logs under:
  - Windows: %APPDATA%\\AniketUniversalTyper\\
  - Linux/POSIX: $XDG_CONFIG_HOME/aniket-universal-typer/ (or ~/.config/...)

Safe for PyInstaller --onefile/--noconsole builds (never writes inside _MEIPASS).
"""

from dataclasses import dataclass, asdict
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import tempfile
from typing import Optional

from .protocol import DEFAULT_TCP_PORT

logger = logging.getLogger("UniversalTyper.Config")

CONFIG_FILENAME = "config.json"
LOG_FILENAME = "receiver.log"


@dataclass
class AppConfig:
    pin: str = "1234"
    port: int = DEFAULT_TCP_PORT
    server_name: str = ""
    verbose: bool = False


def get_config_dir(app_name: str = "AniketUniversalTyper") -> Path:
    """Return platform-appropriate writable configuration directory."""
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else (Path.home() / "AppData" / "Roaming")
        return base / app_name

    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else (Path.home() / ".config")
    return base / "aniket-universal-typer"


def get_config_path() -> Path:
    return get_config_dir() / CONFIG_FILENAME


def get_log_path() -> Path:
    return get_config_dir() / LOG_FILENAME


def get_resource_path(relative_path: str) -> Path:
    """
    Resolve read-only bundled resource paths cleanly both from source
    and when frozen with PyInstaller.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base = Path(getattr(sys, "_MEIPASS"))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / relative_path


def load_config(path: Optional[Path] = None) -> AppConfig:
    """Load and validate JSON configuration, falling back to safe defaults."""
    cfg_path = Path(path) if path is not None else get_config_path()
    if not cfg_path.exists():
        return AppConfig()

    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            logger.warning("Config file %s is not a JSON object; using defaults.", cfg_path)
            return AppConfig()

        pin = raw.get("pin", "1234")
        if not isinstance(pin, str) or not pin.strip():
            pin = "1234"
        else:
            pin = pin.strip()

        port = raw.get("port", DEFAULT_TCP_PORT)
        if isinstance(port, bool) or not isinstance(port, int) or not (1 <= port <= 65535):
            port = DEFAULT_TCP_PORT

        server_name = raw.get("server_name", "")
        if not isinstance(server_name, str):
            server_name = ""

        verbose = raw.get("verbose", False)
        if not isinstance(verbose, bool):
            verbose = False

        return AppConfig(pin=pin, port=port, server_name=server_name, verbose=verbose)
    except Exception as e:
        logger.warning("Failed to load config from %s (%s); using defaults.", cfg_path, e)
        return AppConfig()


def save_config(config: AppConfig, path: Optional[Path] = None) -> bool:
    """Persist configuration atomically to disk."""
    cfg_path = Path(path) if path is not None else get_config_path()
    tmp_path: Optional[Path] = None
    try:
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(config), indent=2, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".config_", suffix=".tmp", dir=str(cfg_path.parent))
        tmp_path = Path(tmp_name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(str(tmp_path), str(cfg_path))
        return True
    except Exception as e:
        logger.error("Failed to save config to %s: %s", cfg_path, e)
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        return False


def setup_logging(
    verbose: bool = False,
    log_file: Optional[Path] = None,
    enable_console: Optional[bool] = None,
) -> logging.Logger:
    """
    Configure application logging safely for both CLI and GUI (--noconsole) modes.
    Avoids duplicate handlers if called multiple times.
    """
    level = logging.DEBUG if verbose else logging.INFO
    root = logging.getLogger()
    root.setLevel(level)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    if enable_console is None:
        enable_console = sys.stderr is not None

    # Attach console handler only if a valid stream exists and none is attached yet
    if enable_console and sys.stderr is not None:
        has_console = any(
            isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
            for h in root.handlers
        )
        if not has_console:
            console_handler = logging.StreamHandler(sys.stderr)
            console_handler.setLevel(level)
            console_handler.setFormatter(fmt)
            root.addHandler(console_handler)

    # Always attach rotating file handler when log_file is requested or no console exists
    target_log = Path(log_file) if log_file is not None else (get_log_path() if not enable_console else None)
    if target_log is not None:
        resolved = str(target_log.resolve())
        has_file = any(
            isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", None) == resolved
            for h in root.handlers
        )
        if not has_file:
            try:
                target_log.parent.mkdir(parents=True, exist_ok=True)
                file_handler = RotatingFileHandler(
                    resolved,
                    maxBytes=2 * 1024 * 1024,
                    backupCount=3,
                    encoding="utf-8",
                )
                file_handler.setLevel(level)
                file_handler.setFormatter(fmt)
                root.addHandler(file_handler)
            except Exception:
                # Never crash startup solely because log file path is unwritable
                pass

    return logging.getLogger("UniversalTyper")
