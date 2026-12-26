package com.aniket.universaltyper.network

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.content.Context
import android.net.wifi.WifiManager
import android.util.Log
import com.aniket.universaltyper.data.DiscoveredLaptop
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetSocketAddress

class DiscoveryService(private val context: Context) {
    private val TAG = "DiscoveryService"

    private val _laptops = MutableStateFlow<List<DiscoveredLaptop>>(emptyList())
    val laptops: StateFlow<List<DiscoveredLaptop>> = _laptops.asStateFlow()

    private var multicastLock: WifiManager.MulticastLock? = null
    private var isDiscovering = false
    private var socket: DatagramSocket? = null

    suspend fun startDiscovery() = withContext(Dispatchers.IO) {
        if (isDiscovering) return@withContext
        isDiscovering = true

        // 1. Discover Paired Bluetooth Devices first
        loadPairedBluetoothDevices()

        // 2. Discover Wi-Fi Beacons via UDP
        try {
            val wifi = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
            multicastLock = wifi?.createMulticastLock("UniversalTyperMulticastLock")?.apply {
                setReferenceCounted(true)
                acquire()
            }

            socket = DatagramSocket(null).apply {
                reuseAddress = true
                bind(InetSocketAddress(Protocol.DISCOVERY_PORT))
                soTimeout = 2000
            }

            val buffer = ByteArray(2048)
            val packet = DatagramPacket(buffer, buffer.size)

            while (isDiscovering) {
                try {
                    socket?.receive(packet)
                    val text = String(packet.data, 0, packet.length)
                    val json = JSONObject(text)
                    if (json.optString("type") == "DISCOVERY_BEACON") {
                        val name = json.optString("name", "Unknown Laptop")
                        val ip = json.optString("ip", packet.address.hostAddress ?: "")
                        val port = json.optInt("port", Protocol.DEFAULT_PORT)

                        val laptop = DiscoveredLaptop(name = name, ip = ip, port = port, isBluetooth = false)
                        addOrUpdateLaptop(laptop)
                    }
                } catch (e: Exception) {
                    // Timeout or socket closed, continue loop if still discovering
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "Discovery error: ${e.message}", e)
        } finally {
            cleanup()
        }
    }

    @SuppressLint("MissingPermission")
    fun loadPairedBluetoothDevices() {
        try {
            val btAdapter = BluetoothAdapter.getDefaultAdapter() ?: return
            if (btAdapter.isEnabled) {
                val pairedDevices: Set<BluetoothDevice>? = btAdapter.bondedDevices
                pairedDevices?.forEach { dev ->
                    val laptop = DiscoveredLaptop(
                        name = dev.name ?: "Bluetooth Device",
                        ip = "",
                        port = 1,
                        isBluetooth = true,
                        btAddress = dev.address
                    )
                    addOrUpdateLaptop(laptop)
                }
            }
        } catch (e: Exception) {
            Log.w(TAG, "Bluetooth discovery skipped: ${e.message}")
        }
    }

    private fun addOrUpdateLaptop(newLaptop: DiscoveredLaptop) {
        val current = _laptops.value.toMutableList()
        val index = current.indexOfFirst {
            if (newLaptop.isBluetooth) {
                it.isBluetooth && it.btAddress == newLaptop.btAddress
            } else {
                !it.isBluetooth && it.ip == newLaptop.ip && it.port == newLaptop.port
            }
        }

        if (index >= 0) {
            current[index] = newLaptop
        } else {
            current.add(0, newLaptop)
        }
        _laptops.value = current
    }

    fun stopDiscovery() {
        isDiscovering = false
        cleanup()
    }

    private fun cleanup() {
        try {
            socket?.close()
        } catch (e: Exception) {
            // Ignore
        }
        socket = null

        try {
            if (multicastLock?.isHeld == true) {
                multicastLock?.release()
            }
        } catch (e: Exception) {
            // Ignore
        }
        multicastLock = null
    }
}
