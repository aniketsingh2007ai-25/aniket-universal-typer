package com.aniket.universaltyper.network

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothSocket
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
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

class BluetoothClient(
    private val scope: CoroutineScope,
    private val onUnexpectedDisconnect: ((String) -> Unit)? = null,
    private val heartbeatIntervalMs: Long = ConnectionPolicy.HEARTBEAT_INTERVAL_MS,
    private val heartbeatTimeoutMs: Long = ConnectionPolicy.HEARTBEAT_TIMEOUT_MS,
    private val nowMs: () -> Long = { System.nanoTime() / 1_000_000L }
) {
    private val TAG = "BluetoothClient"
    private val SPP_UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")

    private val _connectionStatus = MutableStateFlow<ConnectionStatus>(ConnectionStatus.Disconnected)
    val connectionStatus: StateFlow<ConnectionStatus> = _connectionStatus.asStateFlow()

    private val _typingState = MutableStateFlow<TypingState>(TypingState.Idle)
    val typingState: StateFlow<TypingState> = _typingState.asStateFlow()

    @Volatile private var btSocket: BluetoothSocket? = null
    @Volatile private var reader: BufferedReader? = null
    @Volatile private var writer: BufferedWriter? = null
    private var readJob: Job? = null
    private var heartbeatJob: Job? = null
    private val sendMutex = Mutex()
    private val connGen = AtomicLong(0)
    private val explicitDisconnect = AtomicBoolean(false)
    @Volatile private var lastReceivedMs: Long = 0L

    fun isConnected(): Boolean = _connectionStatus.value is ConnectionStatus.Connected

    @SuppressLint("MissingPermission")
    suspend fun connect(
        macAddress: String,
        pin: String,
        emitConnecting: Boolean = true
    ): Boolean = withContext(Dispatchers.IO) {
        val myGen = connGen.incrementAndGet()
        explicitDisconnect.set(false)
        closeResourcesOnly(sendDisconnect = false)

        @Suppress("DEPRECATION")
        val adapter = BluetoothAdapter.getDefaultAdapter()
        if (adapter == null || !adapter.isEnabled) {
            _connectionStatus.value = ConnectionStatus.Error("Bluetooth is disabled or not available")
            return@withContext false
        }

        if (emitConnecting) {
            _connectionStatus.value = ConnectionStatus.Connecting("BT: $macAddress")
        }

        var localSocket: BluetoothSocket? = null
        try {
            val device: BluetoothDevice = adapter.getRemoteDevice(macAddress)
            adapter.cancelDiscovery()

            val socket: BluetoothSocket = try {
                device.createRfcommSocketToServiceRecord(SPP_UUID).also { it.connect() }
            } catch (_: Exception) {
                Log.w(TAG, "Standard SPP UUID connection failed, attempting RFCOMM channel 1 fallback...")
                val m = device.javaClass.getMethod("createRfcommSocket", Int::class.javaPrimitiveType)
                (m.invoke(device, 1) as BluetoothSocket).also { it.connect() }
            }
            localSocket = socket

            if (connGen.get() != myGen || explicitDisconnect.get()) {
                safeClose(socket)
                return@withContext false
            }

            val r = BufferedReader(InputStreamReader(socket.inputStream, Charsets.UTF_8))
            val w = BufferedWriter(OutputStreamWriter(socket.outputStream, Charsets.UTF_8))

            // Step 1: Read HELLO
            val helloLine = r.readLine() ?: throw Exception("Closed before HELLO")
            val helloJson = JSONObject(helloLine)
            val serverName = helloJson.optString("server_name", device.name ?: "BT Laptop")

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
                safeClose(socket)
                if (connGen.get() == myGen && !explicitDisconnect.get()) {
                    _connectionStatus.value = ConnectionStatus.Error(errMsg)
                }
                return@withContext false
            }

            if (connGen.get() != myGen || explicitDisconnect.get()) {
                sendRawDisconnect(w)
                safeClose(socket)
                return@withContext false
            }

            btSocket = socket
            reader = r
            writer = w
            lastReceivedMs = nowMs()
            _connectionStatus.value = ConnectionStatus.Connected(serverName, macAddress, ConnectionType.BLUETOOTH)

            startReading(myGen, r)
            startHeartbeat(myGen, socket)
            return@withContext true
        } catch (e: Exception) {
            Log.e(TAG, "Bluetooth connection failed: ${e.message}")
            safeClose(localSocket)
            if (connGen.get() == myGen && !explicitDisconnect.get()) {
                closeResourcesOnly(sendDisconnect = false)
                _connectionStatus.value = ConnectionStatus.Error(e.message ?: "Bluetooth connection failed")
            }
            return@withContext false
        }
    }

    private fun startReading(myGen: Long, r: BufferedReader) {
        readJob = scope.launch(Dispatchers.IO) {
            var disconnectReason: String? = null
            try {
                while (isActive && connGen.get() == myGen && !explicitDisconnect.get()) {
                    val line = r.readLine()
                    if (line == null) {
                        disconnectReason = "Bluetooth connection closed"
                        break
                    }
                    lastReceivedMs = nowMs()
                    if (line.isBlank()) continue
                    handleIncomingMessage(line)
                }
            } catch (e: Exception) {
                if (connGen.get() == myGen && !explicitDisconnect.get()) {
                    disconnectReason = e.message ?: "Bluetooth read error"
                    Log.w(TAG, "BT Read loop terminated: $disconnectReason")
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

    private fun startHeartbeat(myGen: Long, sock: BluetoothSocket) {
        heartbeatJob = scope.launch(Dispatchers.IO) {
            while (isActive && connGen.get() == myGen && !explicitDisconnect.get()) {
                delay(heartbeatIntervalMs)
                if (connGen.get() != myGen || explicitDisconnect.get()) break

                if (ConnectionPolicy.isHeartbeatTimedOut(lastReceivedMs, nowMs(), heartbeatTimeoutMs)) {
                    Log.w(TAG, "BT heartbeat timeout detected; closing socket")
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
            Log.e(TAG, "Error parsing BT message: $line", e)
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
                Log.e(TAG, "BT write error: ${e.message}")
                false
            }
        }
    }

    fun send(msg: String) {
        val myGen = connGen.get()
        scope.launch(Dispatchers.IO) {
            if (writer == null) {
                if (msg.contains("\"${Protocol.MSG_TYPING_START}\"")) {
                    _typingState.value = TypingState.Error("Transmission failed: Not connected over Bluetooth")
                }
                return@launch
            }
            val ok = writeMessageLocked(msg, myGen)
            if (!ok && connGen.get() == myGen && !explicitDisconnect.get()) {
                if (msg.contains("\"${Protocol.MSG_TYPING_START}\"")) {
                    _typingState.value = TypingState.Error("Transmission failed: Connection lost")
                }
                safeClose(btSocket)
            }
        }
    }

    fun disconnect(resetStatus: Boolean = true) {
        explicitDisconnect.set(true)
        connGen.incrementAndGet()
        val oldSock = btSocket
        val oldWriter = writer
        btSocket = null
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
        val oldSock = btSocket
        val oldWriter = writer
        btSocket = null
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

    private fun safeClose(sock: BluetoothSocket?) {
        if (sock == null) return
        try {
            sock.close()
        } catch (_: Exception) {
            // Ignore
        }
    }
}
