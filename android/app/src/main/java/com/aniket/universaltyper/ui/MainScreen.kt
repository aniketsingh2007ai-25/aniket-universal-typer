package com.aniket.universaltyper.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Code
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.Mouse
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.aniket.universaltyper.data.AppPreferences
import com.aniket.universaltyper.data.ConnectionStatus
import com.aniket.universaltyper.data.ConnectionType
import com.aniket.universaltyper.network.ConnectionManager
import com.aniket.universaltyper.ui.components.LaptopSelectDialog
import com.aniket.universaltyper.ui.screens.KeyboardScreen
import com.aniket.universaltyper.ui.screens.MouseScreen
import com.aniket.universaltyper.ui.screens.SettingsScreen
import com.aniket.universaltyper.ui.screens.UniversalTyperScreen
import com.aniket.universaltyper.ui.theme.BgDark
import com.aniket.universaltyper.ui.theme.PrimaryBlue
import com.aniket.universaltyper.ui.theme.SurfaceCard
import com.aniket.universaltyper.ui.theme.TextMuted
import com.aniket.universaltyper.ui.theme.TextPrimary
import com.aniket.universaltyper.ui.theme.TextSecondary
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MainScreen(
    connectionManager: ConnectionManager,
    prefs: AppPreferences
) {
    val scope = rememberCoroutineScope()
    var selectedTab by remember { mutableIntStateOf(0) } // 0: Typer, 1: Mouse, 2: Keyboard, 3: Settings
    var showSelectLaptopDialog by remember { mutableStateOf(false) }

    val connectionStatus by connectionManager.connectionStatus.collectAsState()
    val typingState by connectionManager.typingState.collectAsState()
    val activeTransport by connectionManager.activeTransport.collectAsState()
    val discoveredLaptops by connectionManager.discoveryService.laptops.collectAsState()

    var securityPin by remember { mutableStateOf(prefs.securityPin) }
    var typingCps by remember { mutableIntStateOf(prefs.typingCps) }
    var startDelaySeconds by remember { mutableIntStateOf(prefs.startDelaySeconds) }
    var mouseSensitivity by remember { mutableStateOf(prefs.mouseSensitivity) }
    var tapToClick by remember { mutableStateOf(prefs.tapToClick) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = "Aniket Universal Typer",
                        fontSize = 17.sp,
                        fontWeight = FontWeight.Bold,
                        color = TextPrimary
                    )
                },
                actions = {
                    IconButton(onClick = { selectedTab = if (selectedTab == 3) 0 else 3 }) {
                        Icon(
                            imageVector = Icons.Default.Settings,
                            contentDescription = "Settings",
                            tint = if (selectedTab == 3) PrimaryBlue else TextSecondary
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = BgDark)
            )
        },
        bottomBar = {
            NavigationBar(
                containerColor = SurfaceCard,
                contentColor = TextPrimary,
                tonalElevation = 4.dp
            ) {
                NavigationBarItem(
                    selected = selectedTab == 0,
                    onClick = { selectedTab = 0 },
                    icon = { Icon(Icons.Default.Code, contentDescription = "Universal Typer") },
                    label = { Text("Universal Typer", fontSize = 11.sp) },
                    colors = NavigationBarItemDefaults.colors(
                        selectedIconColor = PrimaryBlue,
                        selectedTextColor = PrimaryBlue,
                        unselectedIconColor = TextMuted,
                        unselectedTextColor = TextMuted,
                        indicatorColor = Color.Transparent
                    )
                )
                NavigationBarItem(
                    selected = selectedTab == 1,
                    onClick = { selectedTab = 1 },
                    icon = { Icon(Icons.Default.Mouse, contentDescription = "Mouse") },
                    label = { Text("Mouse", fontSize = 11.sp) },
                    colors = NavigationBarItemDefaults.colors(
                        selectedIconColor = PrimaryBlue,
                        selectedTextColor = PrimaryBlue,
                        unselectedIconColor = TextMuted,
                        unselectedTextColor = TextMuted,
                        indicatorColor = Color.Transparent
                    )
                )
                NavigationBarItem(
                    selected = selectedTab == 2,
                    onClick = { selectedTab = 2 },
                    icon = { Icon(Icons.Default.Keyboard, contentDescription = "Keyboard") },
                    label = { Text("Keyboard", fontSize = 11.sp) },
                    colors = NavigationBarItemDefaults.colors(
                        selectedIconColor = PrimaryBlue,
                        selectedTextColor = PrimaryBlue,
                        unselectedIconColor = TextMuted,
                        unselectedTextColor = TextMuted,
                        indicatorColor = Color.Transparent
                    )
                )
            }
        }
    ) { paddingValues ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
                .background(BgDark)
        ) {
            when (selectedTab) {
                0 -> UniversalTyperScreen(
                    connectionStatus = connectionStatus,
                    typingState = typingState,
                    selectedTransport = activeTransport,
                    securityPin = securityPin,
                    typingSpeedCps = typingCps,
                    startDelaySeconds = startDelaySeconds,
                    onTransportSelected = {
                        connectionManager.setTransport(it)
                        prefs.connectionType = it
                    },
                    onPinChanged = {
                        securityPin = it
                        prefs.securityPin = it
                    },
                    onSelectLaptopClicked = { showSelectLaptopDialog = true },
                    onSendTextToLaptop = { text ->
                        connectionManager.startTyping(text, typingCps, startDelaySeconds)
                    },
                    onPauseTyping = { connectionManager.pauseTyping() },
                    onResumeTyping = { connectionManager.resumeTyping() },
                    onStopTyping = { connectionManager.stopTyping() }
                )

                1 -> MouseScreen(
                    sensitivity = mouseSensitivity,
                    tapToClick = tapToClick,
                    onSensitivityChanged = {
                        mouseSensitivity = it
                        prefs.mouseSensitivity = it
                    },
                    onMouseMove = { dx, dy -> connectionManager.sendMouseMove(dx, dy) },
                    onMouseClick = { btn -> connectionManager.sendMouseClick(btn) },
                    onMouseDoubleClick = { btn -> connectionManager.sendMouseDoubleClick(btn) },
                    onMouseButton = { btn, isDown -> connectionManager.sendMouseButton(btn, isDown) },
                    onMouseScroll = { dx, dy -> connectionManager.sendMouseScroll(dx, dy) }
                )

                2 -> KeyboardScreen(
                    onKeyTap = { key -> connectionManager.sendKeyTap(key) },
                    onKeyUpDown = { key, isDown -> connectionManager.sendKeyUpDown(key, isDown) },
                    onShortcut = { mods, key -> connectionManager.sendShortcut(mods, key) },
                    onTypeChar = { char -> connectionManager.sendTypeChar(char) }
                )

                3 -> SettingsScreen(
                    currentPin = securityPin,
                    currentCps = typingCps,
                    currentStartDelay = startDelaySeconds,
                    currentSensitivity = mouseSensitivity,
                    tapToClick = tapToClick,
                    connectionStatus = connectionStatus,
                    onPinChanged = {
                        securityPin = it
                        prefs.securityPin = it
                    },
                    onCpsChanged = {
                        typingCps = it
                        prefs.typingCps = it
                    },
                    onStartDelayChanged = {
                        startDelaySeconds = it
                        prefs.startDelaySeconds = it
                    },
                    onSensitivityChanged = {
                        mouseSensitivity = it
                        prefs.mouseSensitivity = it
                    },
                    onTapToClickChanged = {
                        tapToClick = it
                        prefs.tapToClick = it
                    },
                    onDisconnect = { connectionManager.disconnect() }
                )
            }

            // Laptop Selection Dialog
            if (showSelectLaptopDialog) {
                LaptopSelectDialog(
                    discoveredLaptops = discoveredLaptops,
                    initialIp = prefs.lastLaptopIp,
                    initialPort = prefs.lastLaptopPort,
                    initialPin = securityPin,
                    onLaptopSelected = { laptop, pin ->
                        showSelectLaptopDialog = false
                        securityPin = pin
                        prefs.securityPin = pin
                        scope.launch {
                            connectionManager.connect(laptop, pin)
                        }
                    },
                    onManualConnect = { ip, port, pin ->
                        showSelectLaptopDialog = false
                        securityPin = pin
                        prefs.securityPin = pin
                        prefs.lastLaptopIp = ip
                        prefs.lastLaptopPort = port
                        scope.launch {
                            connectionManager.connectManualWifi(ip, port, pin)
                        }
                    },
                    onRefresh = {
                        scope.launch {
                            connectionManager.discoveryService.startDiscovery()
                        }
                    },
                    onDismiss = { showSelectLaptopDialog = false }
                )
            }
        }
    }
}
