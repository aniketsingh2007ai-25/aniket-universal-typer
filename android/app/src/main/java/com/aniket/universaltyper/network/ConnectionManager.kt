package com.aniket.universaltyper.network

import android.content.Context
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.os.Build
import com.aniket.universaltyper.data.ConnectionStatus
import com.aniket.universaltyper.data.ConnectionType
import com.aniket.universaltyper.data.DiscoveredLaptop
import com.aniket.universaltyper.data.TypingState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

class ConnectionManager(
    private val context: Context,
    private val scope: CoroutineScope
) {
    val wifiClient = WifiClient(scope)
    val btClient = BluetoothClient(scope)
    val discoveryService = DiscoveryService(context)

    private val _activeTransport = MutableStateFlow(ConnectionType.WIFI)
    val activeTransport: StateFlow<ConnectionType> = _activeTransport.asStateFlow()

    private val _connectionStatus = MutableStateFlow<ConnectionStatus>(ConnectionStatus.Disconnected)
    val connectionStatus: StateFlow<ConnectionStatus> = _connectionStatus.asStateFlow()

    private val _typingState = MutableStateFlow<TypingState>(TypingState.Idle)
    val typingState: StateFlow<TypingState> = _typingState.asStateFlow()

    private var vibrator: Vibrator? = null

    init {
        // Init Vibrator
        vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val vm = context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
            vm?.defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            context.getSystemService(Context.VIBRATOR_SERVICE) as? Vibrator
        }

        // Bridge state flows
        scope.launch {
            wifiClient.connectionStatus.collect { st ->
                if (_activeTransport.value == ConnectionType.WIFI) {
                    _connectionStatus.value = st
                }
            }
        }
        scope.launch {
            btClient.connectionStatus.collect { st ->
                if (_activeTransport.value == ConnectionType.BLUETOOTH) {
                    _connectionStatus.value = st
                }
            }
        }
        scope.launch {
            wifiClient.typingState.collect { st ->
                if (_activeTransport.value == ConnectionType.WIFI) {
                    _typingState.value = st
                }
            }
        }
        scope.launch {
            btClient.typingState.collect { st ->
                if (_activeTransport.value == ConnectionType.BLUETOOTH) {
                    _typingState.value = st
                }
            }
        }
    }

    fun setTransport(transport: ConnectionType) {
        if (_activeTransport.value != transport) {
            disconnect()
            _activeTransport.value = transport
        }
    }

    suspend fun connect(laptop: DiscoveredLaptop, pin: String): Boolean {
        disconnect()
        return if (laptop.isBluetooth) {
            _activeTransport.value = ConnectionType.BLUETOOTH
            btClient.connect(laptop.btAddress ?: "", pin)
        } else {
            _activeTransport.value = ConnectionType.WIFI
            wifiClient.connect(laptop.ip, laptop.port, pin)
        }
    }

    suspend fun connectManualWifi(ip: String, port: Int, pin: String): Boolean {
        disconnect()
        _activeTransport.value = ConnectionType.WIFI
        return wifiClient.connect(ip, port, pin)
    }

    fun disconnect() {
        wifiClient.disconnect()
        btClient.disconnect()
        _connectionStatus.value = ConnectionStatus.Disconnected
        _typingState.value = TypingState.Idle
    }

    fun isConnected(): Boolean {
        return _connectionStatus.value is ConnectionStatus.Connected
    }

    private fun send(msg: String) {
        if (_activeTransport.value == ConnectionType.WIFI) {
            wifiClient.send(msg)
        } else {
            btClient.send(msg)
        }
    }

    // Mouse Commands
    fun sendMouseMove(dx: Float, dy: Float) {
        send(Protocol.createMouseMoveMessage(dx, dy))
    }

    fun sendMouseClick(button: String = "left", haptic: Boolean = true) {
        if (haptic) triggerHapticClick()
        send(Protocol.createMouseClickMessage(button))
    }

    fun sendMouseDoubleClick(button: String = "left", haptic: Boolean = true) {
        if (haptic) triggerHapticClick()
        send(Protocol.createMouseDoubleClickMessage(button))
    }

    fun sendMouseButton(button: String, isDown: Boolean) {
        send(Protocol.createMouseButtonMessage(button, isDown))
    }

    fun sendMouseScroll(dx: Int, dy: Int) {
        send(Protocol.createMouseScrollMessage(dx, dy))
    }

    // Keyboard Commands
    fun sendKeyTap(key: String, haptic: Boolean = true) {
        if (haptic) triggerHapticClick()
        send(Protocol.createKeyTapMessage(key))
    }

    fun sendKeyUpDown(key: String, isDown: Boolean) {
        send(Protocol.createKeyUpDownMessage(key, isDown))
    }

    fun sendShortcut(modifiers: List<String>, key: String, haptic: Boolean = true) {
        if (haptic) triggerHapticClick()
        send(Protocol.createShortcutMessage(modifiers, key))
    }

    fun sendTypeChar(char: String) {
        send(Protocol.createTypeCharMessage(char))
    }

    // Smart Text Typing Engine
    fun startTyping(text: String, cps: Int, startDelay: Int = 0) {
        send(Protocol.createTypingStartMessage(text, cps, startDelay))
    }

    fun pauseTyping() {
        send(Protocol.createSimpleMessage(Protocol.MSG_TYPING_PAUSE))
    }

    fun resumeTyping() {
        send(Protocol.createSimpleMessage(Protocol.MSG_TYPING_RESUME))
    }

    fun stopTyping() {
        send(Protocol.createSimpleMessage(Protocol.MSG_TYPING_STOP))
    }

    private fun triggerHapticClick() {
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                vibrator?.vibrate(VibrationEffect.createPredefined(VibrationEffect.EFFECT_CLICK))
            } else {
                @Suppress("DEPRECATION")
                vibrator?.vibrate(15)
            }
        } catch (e: Exception) {
            // Ignore if vibration unavailable
        }
    }
}
