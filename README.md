# Aniket Universal Typer 🚀

**Aniket Universal Typer** turns your Android smartphone into a high-performance wireless keyboard, precision touchpad mouse, and smart multiline text & code sender for your laptop.

Designed natively for **Ubuntu Linux** (supporting both modern **Wayland** and **X11**) with extensible architecture for Windows and macOS.

---

## 📸 Primary Interface Overview

The Android application features a sleek dark UI inspired directly by the reference design:

1. **Top Section**:
   - Application title: **Universal Typer**
   - Active transport radio pills: `( ) Bluetooth` and `(●) Wi-Fi`
   - Live multi-state connection indicator dot (🟢 Connected, 🟡 Connecting, 🔴 Disconnected).
2. **Laptop Connection Card**:
   - Displays selected laptop name (`No laptop selected` / `Aniket-Singh (172.16.12.187)`).
   - **Select Laptop** pill button opening auto-discovery and manual connection options.
   - **Security PIN**: Masked `••••` display and in-place PIN modification.
   - Live line and character counter (`0 lines, 0 chars`).
3. **Main Text & Code Editor**:
   - Monospace code styling preserving **indentations**, **tabs**, **spaces**, **newlines**, and **Unicode**.
   - Built for large Java programs, Python scripts, SQL queries, or arbitrary long text.
4. **Action Buttons**:
   - `Paste` (transfers clipboard contents into the editor)
   - `Sample Code` (loads a complete runnable Java program)
   - `Clear` (resets editor)
5. **Main Action Button**:
   - Full-width blue pill: `🚀 SEND TO LAPTOP`
   - Initiates buffered, throttled typing via OS-level keyboard events.
6. **Smart Progress Card**:
   - Displays progress bar, typed chars / total chars, percentage, elapsed time.
   - On-screen controls to **Pause**, **Resume**, or **Stop** typing at any moment.
7. **Bottom Navigation**:
   - **Universal Typer**: Main code and text typing interface.
   - **Mouse**: Touchpad with cursor dragging, tap-to-click, scroll strip, and dedicated mouse buttons.
   - **Keyboard**: Remote physical keys, Ctrl/Alt/Shift modifiers, arrow clusters, and live phone keyboard input.
   - **Settings**: Adjust typing speed (CPS), mouse sensitivity, PIN, and run diagnostics.

---

## 🏗️ Architecture

```mermaid
graph TD
    subgraph Android["📱 Android Phone (Jetpack Compose + Kotlin)"]
        UI["MainScreen (Typer / Mouse / Keyboard / Settings)"]
        CM["ConnectionManager"]
        WifiC["WifiClient (TCP Port 54322)"]
        BTC["BluetoothClient (RFCOMM Channel 1)"]
        Disc["DiscoveryService (UDP Broadcast 54321)"]
        UI --> CM
        CM --> WifiC
        CM --> BTC
        CM --> Disc
    end

    subgraph Laptop["💻 Ubuntu Laptop Receiver (Python 3)"]
        ServerWifi["WifiServer (TCP 54322 + UDP Beacon 54321)"]
        ServerBT["BluetoothServer (RFCOMM Channel 1)"]
        Auth["SecurityManager (PIN Challenge-Response)"]
        Worker["TypingWorker (Throttled CPS, Pause/Resume)"]
        UInput["LinuxUInputBackend (/dev/uinput ioctls)"]
        ServerWifi --> Auth
        ServerBT --> Auth
        ServerWifi --> Worker
        ServerBT --> Worker
        Worker --> UInput
        ServerWifi --> UInput
        ServerBT --> UInput
    end

    WifiC <==>|"Encrypted / JSON-RPC over TCP"| ServerWifi
    BTC <==>|"RFCOMM Stream"| ServerBT
    Disc <..-|"UDP Beacon 54321"| ServerWifi

    subgraph OS["🐧 Linux Kernel & Desktop"]
        VirtualDevice["/dev/input/event* (Virtual USB Keyboard & Mouse)"]
        UInput --> VirtualDevice
        VirtualDevice --> Wayland["GNOME Wayland Compositor"]
        VirtualDevice --> X11["X11 / Xorg"]
        Wayland --> TargetApp["Target App (VS Code, Terminal, Browser, IntelliJ)"]
        X11 --> TargetApp
    end
```

---

## ⚡ Quick Start: Running the Receiver on Ubuntu

### 1. Permissions Setup (One-time)
Wayland and modern Linux desktops restrict arbitrary simulated input for security. The receiver creates a true virtual kernel device via `/dev/uinput` which works across Wayland (GNOME, Sway, KDE) and X11:

```bash
cd laptop-receiver
sudo ./setup_permissions.sh
```

This adds a udev rule granting the desktop user non-root access to `/dev/uinput` and loads the `uinput` module.

### 2. Start the Receiver
```bash
python3 receiver.py --pin 1234
```

Console output will display:
```text
========================================================================
   🚀 ANIKET UNIVERSAL TYPER — LAPTOP RECEIVER
      Wireless Keyboard, Mouse & Smart Text Engine for Ubuntu
========================================================================
  Hostname / Device:  Aniket-Singh
  Wi-Fi IP Address:   172.16.12.187  (TCP Port 54322, UDP Discovery 54321)
  Bluetooth Status:   Active (Channel 1)
  Input Engine:       LinuxUInputBackend
  Security PIN:       1234  (Enter this PIN in Android App)
========================================================================
  Ready and listening for connections. Press Ctrl+C to terminate.
```

### 3. (Optional) Run as a Background Service
To keep the receiver running automatically in the background:
```bash
./install_service.sh
systemctl --user start aniket-universal-typer
```

---

## 📱 Building and Installing the Android App

### One-Click Build
Run the provided build script from the project root:
```bash
./scripts/build_apk.sh
```

The APK will be generated at:
```text
release/AniketUniversalTyper-debug.apk
```

### Install onto Phone via USB ADB:
```bash
adb install -r release/AniketUniversalTyper-debug.apk
```

Or copy the APK directly to your phone via USB cable, Google Drive, or local file sharing.

---

## 🔗 Connecting Your Phone to Your Laptop

### Option A: Wi-Fi (Recommended)
1. Ensure both your phone and laptop are on the same Wi-Fi network.
2. Open **Aniket Universal Typer** on your phone.
3. Select **Wi-Fi** at the top.
4. Tap **Select Laptop**:
   - The app will automatically discover your laptop via UDP broadcast.
   - Tap your laptop name, enter the PIN (default `1234`), and tap **Connect**.
   - If using a restricted Wi-Fi network where broadcasts are filtered, switch to the **Manual IP** tab, type the laptop IP address shown on the receiver terminal, and connect.

### Option B: Bluetooth
1. Pair your Android phone with your Ubuntu laptop in Ubuntu Bluetooth Settings.
2. In the app, select **Bluetooth** at the top.
3. Tap **Select Laptop**, choose your paired laptop from the list, enter PIN, and connect.

---

## ⌨️ Using the Smart Text Typing Engine

1. Switch to your desired laptop window (e.g., VS Code, Sublime Text, Terminal, or Browser).
2. On your phone:
   - Type or paste your code snippet.
   - Adjust typing speed in **Settings** (e.g. 35 CPS for natural typing, 150 CPS for rapid code paste).
   - Tap **🚀 SEND TO LAPTOP**.
3. Focus your target editor on your laptop. The phone will transmit the buffer and begin typing every character sequentially with full indentation and formatting preserved.
4. Use the on-screen **Pause**, **Resume**, and **Stop** buttons to control playback dynamically.

---

## 🖱️ Wireless Mouse Features

- **Smooth Touchpad**: Drag anywhere on the surface to glide the cursor across your screen.
- **Scroll Strip**: Slide your finger along the dedicated `SCROLL` bar on the right to scroll web pages and code documents up and down.
- **Click Actions**:
  - Tap on the touchpad surface for a left click (toggleable in Settings).
  - Double tap for double-click.
  - Dedicated **LEFT CLICK**, **MID**, and **RIGHT CLICK** buttons.
- **Sensitivity Slider**: Smoothly adjust cursor multiplier between 0.5x and 3.0x.

---

## ⌨️ Wireless Keyboard Features

- **Live Input Box**: Tap to activate your phone's soft keyboard (supports Gboard, SwiftKey, voice input, auto-correct).
- **Shortcut Bar**: One-tap buttons for `Ctrl+C`, `Ctrl+V`, `Ctrl+Z`, `Ctrl+A`, `Ctrl+S`, `Ctrl+X`, and `Alt+Tab`.
- **Toggle Modifiers**: Persistent toggles for `CTRL`, `ALT`, and `SHIFT`.
- **Navigation Cluster**: Full arrow keys (`▲`, `▼`, `◄`, `►`), `Home`, `End`, `PgUp`, `PgDn`.
- **Function Keys**: Complete `F1` through `F12` row.

---

## 🧪 Automated Testing

Run the included automated end-to-end test suite to verify the protocol, handshake, authentication, mouse dispatch, keyboard dispatch, and typing engine:

```bash
python3 scripts/test_receiver_e2e.py
```
