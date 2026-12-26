# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for Aniket Universal Typer (Windows Terminal Receiver).

Primary build (default):
    AUT_BUILD_MODE=onefile pyinstaller --noconfirm --clean AniketUniversalTyper.spec
Fallback build:
    AUT_BUILD_MODE=onedir pyinstaller --noconfirm --clean AniketUniversalTyper.spec

Always builds in console mode (console=True) so the terminal UI remains visible.
"""

import os
from pathlib import Path

BASE_DIR = Path(SPECPATH).resolve() if "SPECPATH" in globals() else Path.cwd().resolve()
BUILD_MODE = os.environ.get("AUT_BUILD_MODE", "onefile").strip().lower()
if BUILD_MODE not in ("onefile", "onedir"):
    raise ValueError(f"Unsupported AUT_BUILD_MODE={BUILD_MODE!r}; expected 'onefile' or 'onedir'.")

# Include all receiver Python modules explicitly (especially lazy-imported Windows backend).
# Note: core.server_bluetooth is pure stdlib and imported by core/__init__.py, so it must NOT
# be excluded; it cleanly disables itself on win32 at runtime.
HIDDEN_IMPORTS = [
    "core",
    "core.auth",
    "core.config",
    "core.message_handler",
    "core.network_utils",
    "core.protocol",
    "core.server_bluetooth",
    "core.server_wifi",
    "core.typing_worker",
    "input_backend",
    "input_backend.base",
    "input_backend.manager",
    "input_backend.mock_backend",
    "input_backend.windows_sendinput",
    "ui.status_display",
    "ctypes",
    "ctypes.wintypes",
]

# Strictly exclude Linux-only input modules and unused GUI/tray frameworks.
EXCLUDES = [
    "fcntl",
    "termios",
    "input_backend.linux_uinput",
    "tkinter",
    "_tkinter",
    "pystray",
    "PIL",
]

a = Analysis(
    [str(BASE_DIR / "windows_receiver.py")],
    pathex=[str(BASE_DIR)],
    binaries=[],
    datas=[],
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
)

pyz = PYZ(a.pure)

if BUILD_MODE == "onefile":
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="AniketUniversalTyper",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,  # Disabled to reduce Windows Defender false positives
        upx_exclude=[],
        runtime_tmpdir=None,
        console=True,  # Terminal receiver: keep console visible
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="AniketUniversalTyper",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,  # Disabled to reduce Windows Defender false positives
        console=True,  # Terminal receiver: keep console visible
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="AniketUniversalTyper",
    )
