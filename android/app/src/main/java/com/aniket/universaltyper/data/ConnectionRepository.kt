package com.aniket.universaltyper.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Process-wide state holder decoupled from Activity and Compose lifecycles.
 * Updated by ConnectionForegroundService / ConnectionManager and observed by UI.
 * Never holds references to Activity or View instances.
 */
object ConnectionRepository {
    private val _connectionStatus = MutableStateFlow<ConnectionStatus>(ConnectionStatus.Disconnected)
    val connectionStatus: StateFlow<ConnectionStatus> = _connectionStatus.asStateFlow()

    private val _typingState = MutableStateFlow<TypingState>(TypingState.Idle)
    val typingState: StateFlow<TypingState> = _typingState.asStateFlow()

    private val _activeTransport = MutableStateFlow(ConnectionType.WIFI)
    val activeTransport: StateFlow<ConnectionType> = _activeTransport.asStateFlow()

    private val _activeTarget = MutableStateFlow<ConnectionTarget?>(null)
    val activeTarget: StateFlow<ConnectionTarget?> = _activeTarget.asStateFlow()

    private val _isServiceRunning = MutableStateFlow(false)
    val isServiceRunning: StateFlow<Boolean> = _isServiceRunning.asStateFlow()

    private val _discoveredLaptops = MutableStateFlow<List<DiscoveredLaptop>>(emptyList())
    val discoveredLaptops: StateFlow<List<DiscoveredLaptop>> = _discoveredLaptops.asStateFlow()

    fun updateConnectionStatus(status: ConnectionStatus) {
        _connectionStatus.value = status
    }

    fun updateTypingState(state: TypingState) {
        _typingState.value = state
    }

    fun updateActiveTransport(transport: ConnectionType) {
        _activeTransport.value = transport
    }

    fun updateActiveTarget(target: ConnectionTarget?) {
        _activeTarget.value = target
    }

    fun updateServiceRunning(running: Boolean) {
        _isServiceRunning.value = running
    }

    fun updateDiscoveredLaptops(laptops: List<DiscoveredLaptop>) {
        _discoveredLaptops.value = laptops
    }

    fun resetConnectionState() {
        _connectionStatus.value = ConnectionStatus.Disconnected
        _typingState.value = TypingState.Idle
        _activeTarget.value = null
    }
}
