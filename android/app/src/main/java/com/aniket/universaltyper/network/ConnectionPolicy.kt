package com.aniket.universaltyper.network

import com.aniket.universaltyper.data.ConnectionStatus
import com.aniket.universaltyper.data.ConnectionTarget

/**
 * Pure Kotlin connection policy helpers (no Android framework dependencies)
 * for heartbeat timeouts, bounded reconnect backoff, and duplicate guards.
 */
object ConnectionPolicy {
    const val HEARTBEAT_INTERVAL_MS = 10_000L
    const val HEARTBEAT_TIMEOUT_MS = 25_000L
    const val SOCKET_READ_TIMEOUT_MS = 5_000
    const val CONNECT_TIMEOUT_MS = 5_000
    const val MAX_RECONNECT_ATTEMPTS = 8

    private val BACKOFF_DELAYS_MS = listOf(2_000L, 4_000L, 8_000L, 15_000L, 30_000L)

    fun reconnectDelayMs(attempt: Int): Long {
        if (attempt <= 0) return BACKOFF_DELAYS_MS.first()
        val index = (attempt - 1).coerceAtMost(BACKOFF_DELAYS_MS.lastIndex)
        return BACKOFF_DELAYS_MS[index]
    }

    fun isHeartbeatTimedOut(
        lastReceivedMs: Long,
        nowMs: Long,
        timeoutMs: Long = HEARTBEAT_TIMEOUT_MS
    ): Boolean {
        return (nowMs - lastReceivedMs) >= timeoutMs
    }

    fun isDuplicateTarget(
        currentStatus: ConnectionStatus,
        currentTarget: ConnectionTarget?,
        newTarget: ConnectionTarget
    ): Boolean {
        if (currentTarget == null) return false
        val isActiveOrPending =
            currentStatus is ConnectionStatus.Connected ||
                currentStatus is ConnectionStatus.Connecting ||
                currentStatus is ConnectionStatus.Reconnecting
        return isActiveOrPending &&
            currentTarget.key == newTarget.key &&
            currentTarget.pin == newTarget.pin
    }

    fun isAuthFailureMessage(message: String): Boolean {
        val lower = message.lowercase()
        return lower.contains("invalid pin") ||
            lower.contains("locked out") ||
            lower.contains("expected auth") ||
            lower.contains("authentication failed")
    }
}
