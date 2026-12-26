# Aniket Universal Typer — Windows Receiver Guide

This guide explains how to build and run the **terminal-based Windows receiver** for **Aniket Universal Typer** on Windows 10 and Windows 11.

Once built, `AniketUniversalTyper.exe` runs as a standalone console application—end users do **not** need Python installed to run it. It uses native Windows `SendInput` for keyboard and mouse control and connects to the existing Android app over Wi-Fi.

> **Note:** Bluetooth RFCOMM mode is only available on the Linux receiver. On Windows, the receiver operates in Wi-Fi mode using TCP port `54322` and UDP discovery port `54321`.

---

## 1. Prerequisites (For Building Only)

If you are building the `.exe` from source:

- **Windows 10 or Windows 11** (64-bit recommended)
- **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/windows/)
  - During setup, check **"Add Python to PATH"**.
- Internet access on the first build only (to install PyInstaller automatically if it is not already installed).
- Your Windows PC and Android phone must be connected to the **same private Wi-Fi network**.

*(No Python installation is required to run the built `AniketUniversalTyper.exe` on another Windows PC.)*

---

## 2. Building the Standalone Executable

Open **Command Prompt** or **Windows Terminal** inside the `laptop-receiver` folder and run:

### Primary Build (`--onefile` — Default)

```bat
build_windows.bat
```

Or explicitly:

```bat
build_windows.bat onefile
```

### Fallback Build (`--onedir`)

If your antivirus flags single-file executables or you prefer faster startup, build the folder distribution instead:

```bat
build_windows.bat onedir
```

The build script automatically:
- Checks that Python 3 is installed.
- Installs `pyinstaller` via `pip` if missing.
- Builds in **console mode** (`console=True`) using `AniketUniversalTyper.spec` with `windows_receiver.py` as the entry point.
- Stops immediately and displays an error if any step fails.

---

## 3. Where the Executable Is Generated

| Build Mode | Output Location |
|---|---|
| **`onefile` (default)** | `release\windows\AniketUniversalTyper.exe` |
| **`onedir` (fallback)** | `release\windows\AniketUniversalTyper\AniketUniversalTyper.exe` |

- For `onefile`, copy and share just `AniketUniversalTyper.exe`.
- For `onedir`, keep and distribute the **entire** `release\windows\AniketUniversalTyper\` folder together.

---

## 4. Running the Receiver

### Option A: Double-click
Double-click `AniketUniversalTyper.exe` to open it in a terminal window.

### Option B: Windows Terminal or Command Prompt
```bat
cd release\windows
AniketUniversalTyper.exe
```

You will see a terminal status display showing:
- **Aniket Universal Typer** header
- **Receiver Status** (`Running (Listening)`)
- **Local IP Address** (plus any additional IPv4 adapter addresses)
- **TCP Port** (default `54322`, UDP Discovery `54321`)
- **Input Engine** (`WindowsSendInputBackend`)
- **Authentication PIN** (default `1234`)
- **Log File** path
- Live **Connected Device**, **Typing Progress**, and **Error** messages

Colors are enabled automatically in Windows Terminal and VT-capable Command Prompt consoles; if ANSI colors or UTF-8 are unavailable, the receiver automatically falls back to clean plain text.

### Optional Command-Line Flags

```bat
AniketUniversalTyper.exe --pin 4321 --port 54322 --name "My-Windows-PC" --save-config
```

| Flag | Description |
|---|---|
| `--pin PIN` | Override authentication PIN |
| `--port PORT` | Override Wi-Fi TCP port (`1`–`65535`, default `54322`) |
| `--name NAME` | Set a custom broadcast name shown in the Android app |
| `--save-config` | Save `--pin`, `--port`, and `--name` permanently to config |
| `--mock` | Force mock input backend (for diagnostics/testing only) |
| `-v`, `--verbose` | Enable verbose debug logging |

---

## 5. Connecting the Android App

1. Start `AniketUniversalTyper.exe` on your Windows PC.
2. Connect your Android phone to the **same Wi-Fi network**.
3. Open **Aniket Universal Typer** on your phone and select **Wi-Fi**.
4. Tap **Select Laptop**:
   - **Auto-Discovery:** Wait a few seconds for your PC name to appear, tap it, verify the PIN matches the terminal, and connect.
   - **Manual IP (if discovery is blocked by the router):** Switch to the **Manual IP** tab, enter the **Local IP Address** and **TCP Port** displayed in the terminal, enter the PIN, and tap **Connect**.
5. Focus the target window on Windows (Notepad, VS Code, browser, etc.) before starting typing.

---

## 6. Configuring the Authentication PIN

- **Quick session override:**
  ```bat
  AniketUniversalTyper.exe --pin 5678
  ```
- **Change and save permanently:**
  ```bat
  AniketUniversalTyper.exe --pin 5678 --save-config
  ```
- Or edit `%APPDATA%\AniketUniversalTyper\config.json` directly:
  ```json
  {
    "pin": "5678",
    "port": 54322,
    "server_name": "My-Windows-PC",
    "verbose": false
  }
  ```

After changing the PIN on Windows, update the matching **Security PIN** in the Android app.

---

## 7. Stopping the Receiver Safely

Press **`Ctrl+C`** (or **`Ctrl+Break`**, or close the terminal window).

On shutdown, the receiver safely:
1. Stops any active typing job.
2. Calls `release_all()` so no modifier keys or mouse buttons remain stuck down.
3. Closes active client and listening sockets and joins background threads.
4. Closes the input backend and prints `Receiver stopped cleanly.`

---

## 8. Windows Firewall Troubleshooting

On first launch, Windows Defender Firewall will prompt you for network access:

1. Check **Private networks** and click **Allow access**.
2. Make sure your Wi-Fi connection in **Settings → Network & Internet → Wi-Fi → [Your Network]** is set to **Private** (Windows blocks inbound connections on **Public** networks by default).
3. If you accidentally clicked Cancel or auto-discovery/connection fails:
   - Open **Windows Defender Firewall → Allow an app or feature through Windows Defender Firewall**.
   - Locate `AniketUniversalTyper.exe` (or add it via **Allow another app...**) and enable **Private**.
4. Required ports:
   - **TCP `54322`** (control & typing connection) — or your custom `--port`
   - **UDP `54321`** (local network auto-discovery beacon)
5. Optional manual Firewall rule (run in **Administrator** Command Prompt only if needed):
   ```bat
   netsh advfirewall firewall add rule name="Aniket Universal Typer TCP" dir=in action=allow protocol=TCP localport=54322 profile=private
   netsh advfirewall firewall add rule name="Aniket Universal Typer UDP" dir=in action=allow protocol=UDP localport=54321 profile=private
   ```
6. If your PC has multiple virtual adapters (WSL, Hyper-V, VPN, Docker), the terminal displays **Other IPv4 Addrs**—try your Wi-Fi adapter's IP in the Android **Manual IP** tab.

---

## 9. Configuration & Log Locations

Both configuration and rotating logs are stored inside Windows user AppData (never inside PyInstaller's temporary folder):

- **Config file:** `%APPDATA%\AniketUniversalTyper\config.json`
- **Log file:** `%APPDATA%\AniketUniversalTyper\receiver.log` (rotates automatically at 2 MB, keeps 3 backups)

Paste `%APPDATA%\AniketUniversalTyper` into File Explorer's address bar to open the folder quickly.

---

## 10. Known Limitations & Notes

- **Administrator windows (UIPI):** Windows blocks a standard-privilege process from sending keyboard/mouse input into elevated (Run as Administrator) windows such as Admin Command Prompt or Task Manager. The receiver reports this error clearly instead of bypassing Windows security; focus a standard window, or run the receiver as Administrator only when targeting an elevated app.
- **SmartScreen warning:** Because community-built `.exe` files are unsigned, Windows SmartScreen may show *"Windows protected your PC"*. Click **More info → Run anyway** (or build locally from source with `build_windows.bat`).
- **Auto-indent in code editors:** Editors like VS Code or Notepad++ may auto-indent or auto-close braces/quotes when real keystrokes arrive; disable auto-indent/auto-closing temporarily if exact pasted formatting is affected.
- **Trusted private Wi-Fi only:** To maintain compatibility with the existing Android app, LAN TCP traffic (including the PIN) is unencrypted. Use only on trusted private networks.
- **DirectInput / full-screen games:** Some games ignore `KEYEVENTF_UNICODE` simulated input.
