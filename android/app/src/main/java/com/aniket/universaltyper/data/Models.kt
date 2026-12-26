package com.aniket.universaltyper.data

enum class ConnectionType {
    WIFI,
    BLUETOOTH
}

data class DiscoveredLaptop(
    val name: String,
    val ip: String,
    val port: Int = 54322,
    val isBluetooth: Boolean = false,
    val btAddress: String? = null
)

data class ConnectionTarget(
    val name: String,
    val ip: String = "",
    val port: Int = 54322,
    val isBluetooth: Boolean = false,
    val btAddress: String? = null,
    val pin: String
) {
    val key: String
        get() = if (isBluetooth) "bt:${btAddress.orEmpty()}" else "wifi:$ip:$port"

    val displayAddress: String
        get() = if (isBluetooth) "BT: ${btAddress.orEmpty()}" else "$ip:$port"
}

sealed class ConnectionStatus {
    object Disconnected : ConnectionStatus()
    data class Connecting(val target: String) : ConnectionStatus()
    data class Reconnecting(
        val target: String,
        val attempt: Int,
        val maxAttempts: Int
    ) : ConnectionStatus()
    data class Connected(
        val name: String,
        val address: String,
        val transport: ConnectionType
    ) : ConnectionStatus()
    data class Error(val message: String) : ConnectionStatus()
}

sealed class TypingState {
    object Idle : TypingState()
    data class Countdown(val secondsRemaining: Int, val totalSeconds: Int) : TypingState()
    data class Active(
        val typedChars: Int,
        val totalChars: Int,
        val percent: Int,
        val isPaused: Boolean = false
    ) : TypingState()
    data class Completed(val totalChars: Int, val elapsedSeconds: Double) : TypingState()
    data class Stopped(val typedChars: Int, val totalChars: Int) : TypingState()
    data class Error(val message: String) : TypingState()
}
