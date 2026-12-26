package com.aniket.universaltyper.network

import android.os.Build
import android.util.Log
import com.aniket.universaltyper.data.ConnectionStatus
import com.aniket.universaltyper.data.ConnectionType
import com.aniket.universaltyper.data.TypingState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedReader
import java.io.BufferedWriter
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketTimeoutException
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

class WifiClient(
    private val scope: CoroutineScope,
    private val onUnexpectedDisconnect: ((String) -> Unit)? = null,
    private val heartbeatIntervalMs: Long = ConnectionPolicy.HEARTBEAT_INTERVAL_MS,
    private val heartbeatTimeoutMs: Long = ConnectionPolicy.HEARTBEAT_TIMEOUT_MS,
    private val readTimeoutMs: Int = ConnectionPolicy.SOCKET_READ_TIMEOUT_MS,
    private val nowMs: () -> Long = { System.nanoTime() / 1_000_000L }
) {
    private val TAG = "WifiClient"

    private val _connectionStatus = MutableStateFlow<ConnectionStatus>(ConnectionStatus.Disconnected)
    val connectionStatus: StateFlow<ConnectionStatus> = _connectionStatus.asStateFlow()

    private val _typingState = MutableStateFlow<TypingState>(TypingState.Idle)
    val typingState: StateFlow<TypingState> = _typingState.asStateFlow()

    @Volatile private var socket: Socket? = null
    @Volatile private var reader: BufferedReader? = null
    @Volatile private var writer: BufferedWriter? = null
    private var readJob: Job? = null
    private var heartbeatJob: Job? = null
    private val sendMutex = Mutex()
    private val connGen = AtomicLong(0)
    private val explicitDisconnect = AtomicBoolean(false)
    @Volatile private var lastReceivedMs: Long = 0L

    fun isConnected(): Boolean = _connectionStatus.value is ConnectionStatus.Connected

    suspend fun connect(
        ip: String,
        port: Int,
        pin: String,
        emitConnecting: Boolean = true
    ): Boolean = withContext(Dispatchers.IO) {
        // Close any prior socket without overwriting future status or firing reconnect
        val myGen = connGen.incrementAndGet()
        explicitDisconnect.set(false)
        closeResourcesOnly(sendDisconnect = false)

        if (emitConnecting) {
            _connectionStatus.value = ConnectionStatus.Connecting("$ip:$port")
        }

        var localSock: Socket? = null
        try {
            val sock = Socket()
            localSock = sock
            sock.tcpNoDelay = true
            sock.keepAlive = true
            sock.soTimeout = ConnectionPolicy.CONNECT_TIMEOUT_MS
            sock.connect(InetSocketAddress(ip, port), ConnectionPolicy.CONNECT_TIMEOUT_MS)

            if (connGen.get() != myGen || explicitDisconnect.get()) {
                safeClose(sock)
                return@withContext false
            }

            val r = BufferedReader(InputStreamReader(sock.getInputStream(), Charsets.UTF_8))
            val w = BufferedWriter(OutputStreamWriter(sock.getOutputStream(), Charsets.UTF_8))

            // Step 1: Read HELLO
            val helloLine = r.readLine() ?: throw Exception("Closed before HELLO")
            val helloJson = JSONObject(helloLine)
            val serverName = helloJson.optString("server_name", "Laptop")

            // Step 2: Send AUTH
            val deviceName = "${Build.MANUFACTURER ?: "Android"} ${Build.MODEL ?: "Phone"}".trim()
            val authMsg = Protocol.createAuthMessage(deviceName, pin)
            w.write(authMsg)
            w.flush()

            // Step 3: Read AUTH response
            val authRespLine = r.readLine() ?: throw Exception("Closed before AUTH response")
            val authRespJson = JSONObject(authRespLine)
            val respType = authRespJson.optString("type")

            if (respType != Protocol.MSG_AUTH_OK) {
                val errMsg = authRespJson.optString("message", "Authentication Failed (Check PIN)")
                safeClose(sock)
                if (connGen.get() == myGen && !explicitDisconnect.get()) {
                    _connectionStatus.value = ConnectionStatus.Error(errMsg)
                }
                return@withContext false
            }

            if (connGen.get() != myGen || explicitDisconnect.get()) {
                sendRawDisconnect(w)
                safeClose(sock)
                return@withContext false
            }

            // Switch to bounded read timeout so heartbeat checks execute reliably
            sock.soTimeout = readTimeoutMs
            socket = sock
            reader = r
            writer = w
            lastReceivedMs = nowMs()
            _connectionStatus.value = ConnectionStatus.Connected(serverName, ip, ConnectionType.WIFI)

            startReading(myGen, sock, r)
            startHeartbeat(myGen, sock)
            return@withContext true
        } catch (e: Exception) {
            Log.e(TAG, "Connection failed to $ip:$port: ${e.message}")
            safeClose(localSock)
            if (connGen.get() == myGen && !explicitDisconnect.get()) {
                closeResourcesOnly(sendDisconnect = false)
                _connectionStatus.value = ConnectionStatus.Error(e.message ?: "Connection failed")
            }
            return@withContext false
        }
    }

    private fun startReading(myGen: Long, sock: Socket, r: BufferedReader) {
        readJob = scope.launch(Dispatchers.IO) {
            var disconnectReason: String? = null
            try {
                while (isActive && connGen.get() == myGen && !explicitDisconnect.get()) {
                    val line = try {
                        r.readLine()
                    } catch (_: SocketTimeoutException) {
                        if (ConnectionPolicy.isHeartbeatTimedOut(lastReceivedMs, nowMs(), heartbeatTimeoutMs)) {
                            disconnectReason = "Heartbeat timed out"
                            break
                        }
                        continue
                    }
                    if (line == null) {
                        disconnectReason = "Connection closed by laptop"
                        break
                    }
                    lastReceivedMs = nowMs()
                    if (line.isBlank()) continue
                    handleIncomingMessage(line)
                }
            } catch (e: Exception) {
                if (connGen.get() == myGen && !explicitDisconnect.get()) {
                    disconnectReason = e.message ?: "Network read error"
                    Log.w(TAG, "Read loop terminated: $disconnectReason")
                }
            } finally {
                if (connGen.get() == myGen) {
                    closeResourcesOnly(sendDisconnect = false, cancelReadJob = false)
                    if (!explicitDisconnect.get()) {
                        _typingState.value = TypingState.Idle
                        if (_connectionStatus.value is ConnectionStatus.Connected) {
                            _connectionStatus.value = ConnectionStatus.Disconnected
                        }
                        if (disconnectReason != null) {
                            onUnexpectedDisconnect?.invoke(disconnectReason)
                        }
                    }
                }
            }
        }
    }

    private fun startHeartbeat(myGen: Long, sock: Socket) {
        heartbeatJob = scope.launch(Dispatchers.IO) {
            while (isActive && connGen.get() == myGen && !explicitDisconnect.get()) {
                delay(heartbeatIntervalMs)
                if (connGen.get() != myGen || explicitDisconnect.get()) break

                if (ConnectionPolicy.isHeartbeatTimedOut(lastReceivedMs, nowMs(), heartbeatTimeoutMs)) {
                    Log.w(TAG, "Heartbeat timeout detected; closing Wi-Fi socket")
                    safeClose(sock)
                    break
                }

                val ok = writeMessageLocked(
                    Protocol.createSimpleMessage(Protocol.MSG_PING),
                    myGen
                )
                if (!ok) {
                    safeClose(sock)
                    break
                }
            }
        }
    }

    private fun handleIncomingMessage(line: String) {
        try {
            val json = JSONObject(line)
            when (json.optString("type")) {
                Protocol.MSG_PONG -> {
                    // Heartbeat timestamp already updated on receipt
                }
                Protocol.MSG_TYPING_ACCEPTED -> {
                    val total = json.optInt("total_chars", 0)
                    val delaySec = json.optInt("start_delay", 0)
                    if (delaySec > 0) {
                        _typingState.value = TypingState.Countdown(delaySec, delaySec)
                    } else {
                        _typingState.value = TypingState.Active(0, total, 0, isPaused = false)
                    }
                }
                Protocol.MSG_TYPING_COUNTDOWN -> {
                    val rem = json.optInt("seconds_remaining", 0)
                    val total = json.optInt("total_seconds", 0)
                    if (rem > 0) {
                        _typingState.value = TypingState.Countdown(rem, total)
                    }
                }
                Protocol.MSG_TYPING_PROGRESS -> {
                    val typed = json.optInt("typed_chars", 0)
                    val total = json.optInt("total_chars", 0)
                    val pct = json.optInt("percent", 0)
                    _typingState.value = TypingState.Active(typed, total, pct, isPaused = false)
                }
                Protocol.MSG_TYPING_PAUSED -> {
                    val cur = _typingState.value
                    if (cur is TypingState.Active) {
                        _typingState.value = cur.copy(isPaused = true)
                    }
                }
                Protocol.MSG_TYPING_RESUMED -> {
                    val cur = _typingState.value
                    if (cur is TypingState.Active) {
                        _typingState.value = cur.copy(isPaused = false)
                    }
                }
                Protocol.MSG_TYPING_STOPPED -> {
                    val cur = _typingState.value
                    if (cur is TypingState.Active) {
                        _typingState.value = TypingState.Stopped(cur.typedChars, cur.totalChars)
                    } else if (cur is TypingState.Countdown) {
                        _typingState.value = TypingState.Stopped(0, 0)
                    } else {
                        _typingState.value = TypingState.Idle
                    }
                }
                Protocol.MSG_TYPING_COMPLETE -> {
                    val total = json.optInt("total_chars", 0)
                    val elapsed = json.optDouble("elapsed_seconds", 0.0)
                    _typingState.value = TypingState.Completed(total, elapsed)
                }
                Protocol.MSG_TYPING_ERROR -> {
                    val errMsg = json.optString("message", "Typing transmission error")
                    _typingState.value = TypingState.Error(errMsg)
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "Error parsing message: $line", e)
        }
    }

    private suspend fun writeMessageLocked(msg: String, expectedGen: Long): Boolean {
        return sendMutex.withLock {
            if (connGen.get() != expectedGen || explicitDisconnect.get()) return@withLock false
            val w = writer ?: return@withLock false
            try {
                w.write(msg)
                w.flush()
                true
            } catch (e: Exception) {
                Log.e(TAG, "Write error: ${e.message}")
                false
            }
        }
    }

    fun send(msg: String) {
        val myGen = connGen.get()
        scope.launch(Dispatchers.IO) {
            val activeWriter = writer
            if (activeWriter == null) {
                if (msg.contains("\"${Protocol.MSG_TYPING_START}\"")) {
                    _typingState.value = TypingState.Error("Transmission failed: Not connected to laptop")
                }
                return@launch
            }
            val ok = writeMessageLocked(msg, myGen)
            if (!ok && connGen.get() == myGen && !explicitDisconnect.get()) {
                if (msg.contains("\"${Protocol.MSG_TYPING_START}\"")) {
                    _typingState.value = TypingState.Error("Transmission failed: Connection lost")
                }
                // Closing socket unblocks reader and triggers clean reconnect
                safeClose(socket)
            }
        }
    }

    fun disconnect(resetStatus: Boolean = true) {
        explicitDisconnect.set(true)
        connGen.incrementAndGet()
        val oldSock = socket
        val oldWriter = writer
        socket = null
        reader = null
        writer = null
        readJob?.cancel()
        readJob = null
        heartbeatJob?.cancel()
        heartbeatJob = null
        if (resetStatus) {
            _connectionStatus.value = ConnectionStatus.Disconnected
        }
        _typingState.value = TypingState.Idle

        if (oldSock != null || oldWriter != null) {
            scope.launch(Dispatchers.IO) {
                sendRawDisconnect(oldWriter)
                safeClose(oldSock)
            }
        }
    }

    private fun closeResourcesOnly(sendDisconnect: Boolean, cancelReadJob: Boolean = true) {
        val oldSock = socket
        val oldWriter = writer
        socket = null
        reader = null
        writer = null
        heartbeatJob?.cancel()
        heartbeatJob = null
        if (cancelReadJob) {
            readJob?.cancel()
            readJob = null
        }
        if (sendDisconnect) {
            sendRawDisconnect(oldWriter)
        }
        safeClose(oldSock)
    }

    private fun sendRawDisconnect(w: BufferedWriter?) {
        if (w == null) return
        try {
            w.write(Protocol.createSimpleMessage(Protocol.MSG_DISCONNECT))
            w.flush()
        } catch (_: Exception) {
            // Best-effort
        }
    }

    private fun safeClose(sock: Socket?) {
        if (sock == null) return
        try {
            sock.close()
        } catch (_: Exception) {
            // Ignore
        }
    }
}
