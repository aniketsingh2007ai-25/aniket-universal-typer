package com.aniket.universaltyper

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.aniket.universaltyper.data.AppPreferences
import com.aniket.universaltyper.network.ConnectionManager
import com.aniket.universaltyper.ui.MainScreen
import com.aniket.universaltyper.ui.theme.AniketUniversalTyperTheme
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {

    private lateinit var prefs: AppPreferences
    private lateinit var connectionManager: ConnectionManager

    private val requestPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { permissions ->
        val granted = permissions.entries.all { it.value }
        if (granted) {
            connectionManager.discoveryService.loadPairedBluetoothDevices()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        prefs = AppPreferences(applicationContext)
        connectionManager = ConnectionManager(applicationContext, lifecycleScope)

        checkAndRequestPermissions()

        // Start background Wi-Fi discovery
        lifecycleScope.launch {
            connectionManager.discoveryService.startDiscovery()
        }

        setContent {
            AniketUniversalTyperTheme {
                MainScreen(
                    connectionManager = connectionManager,
                    prefs = prefs
                )
            }
        }
    }

    private fun checkAndRequestPermissions() {
        val permissionsToRequest = mutableListOf<String>()

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
                permissionsToRequest.add(Manifest.permission.BLUETOOTH_CONNECT)
            }
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.BLUETOOTH_SCAN) != PackageManager.PERMISSION_GRANTED) {
                permissionsToRequest.add(Manifest.permission.BLUETOOTH_SCAN)
            }
        }

        if (permissionsToRequest.isNotEmpty()) {
            requestPermissionLauncher.launch(permissionsToRequest.toTypedArray())
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        connectionManager.discoveryService.stopDiscovery()
        connectionManager.disconnect()
    }
}
