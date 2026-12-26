package com.aniket.universaltyper.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.aniket.universaltyper.data.ConnectionStatus
import com.aniket.universaltyper.data.ConnectionType
import com.aniket.universaltyper.ui.theme.BgDark
import com.aniket.universaltyper.ui.theme.PrimaryBlue
import com.aniket.universaltyper.ui.theme.StatusGreen
import com.aniket.universaltyper.ui.theme.StatusRed
import com.aniket.universaltyper.ui.theme.SurfaceCard
import com.aniket.universaltyper.ui.theme.SurfaceCardBorder
import com.aniket.universaltyper.ui.theme.SurfaceEditor
import com.aniket.universaltyper.ui.theme.TextMuted
import com.aniket.universaltyper.ui.theme.TextPrimary
import com.aniket.universaltyper.ui.theme.TextSecondary

@Composable
fun SettingsScreen(
    currentPin: String,
    currentCps: Int,
    currentStartDelay: Int,
    currentSensitivity: Float,
    tapToClick: Boolean,
    connectionStatus: ConnectionStatus,
    onPinChanged: (String) -> Unit,
    onCpsChanged: (Int) -> Unit,
    onStartDelayChanged: (Int) -> Unit,
    onSensitivityChanged: (Float) -> Unit,
    onTapToClickChanged: (Boolean) -> Unit,
    onDisconnect: () -> Unit,
    modifier: Modifier = Modifier
) {
    var pin by remember { mutableStateOf(currentPin) }
    var cps by remember { mutableIntStateOf(currentCps) }
    var startDelay by remember { mutableIntStateOf(currentStartDelay) }
    var sens by remember { mutableFloatStateOf(currentSensitivity) }
    var tapClick by remember { mutableStateOf(tapToClick) }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(BgDark)
            .verticalScroll(rememberScrollState())
            .padding(16.dp)
    ) {
        Text(
            text = "Settings & Diagnostics",
            fontSize = 20.sp,
            fontWeight = FontWeight.Bold,
            color = TextPrimary
        )

        Spacer(modifier = Modifier.height(16.dp))

        // Security PIN Section
        SettingsCard(title = "Security & Pairing") {
            Text(
                text = "Pairing PIN must match the PIN displayed by receiver.py on your laptop.",
                fontSize = 12.sp,
                color = TextSecondary
            )
            Spacer(modifier = Modifier.height(8.dp))
            OutlinedTextField(
                value = pin,
                onValueChange = {
                    pin = it
                    onPinChanged(it)
                },
                label = { Text("Security PIN") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                colors = TextFieldDefaults.colors(
                    focusedContainerColor = SurfaceEditor,
                    unfocusedContainerColor = SurfaceEditor,
                    focusedTextColor = TextPrimary,
                    unfocusedTextColor = TextPrimary
                )
            )
        }

        Spacer(modifier = Modifier.height(16.dp))

        // Smart Text Typing Speed & Start Delay Section
        SettingsCard(title = "Smart Text Typing Speed") {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text("Typing Speed:", color = TextSecondary, fontSize = 13.sp)
                Text(
                    text = if (cps == 3) "$cps CPS (Conservative Default)" else "$cps CPS",
                    color = PrimaryBlue,
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.sp
                )
            }
            Slider(
                value = cps.toFloat(),
                onValueChange = {
                    cps = it.toInt().coerceIn(1, 50)
                    onCpsChanged(cps)
                },
                valueRange = 1f..50f,
                steps = 48,
                colors = SliderDefaults.colors(
                    thumbColor = PrimaryBlue,
                    activeTrackColor = PrimaryBlue
                )
            )

            // Preset Buttons for Speed
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf("1 CPS (Slow)" to 1, "3 CPS (Default)" to 3, "10 CPS" to 10, "25 CPS" to 25).forEach { (label, value) ->
                    Button(
                        onClick = {
                            cps = value
                            onCpsChanged(value)
                        },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = if (cps == value) PrimaryBlue else SurfaceEditor
                        ),
                        shape = RoundedCornerShape(8.dp),
                        modifier = Modifier
                            .weight(1f)
                            .height(34.dp)
                    ) {
                        Text(label.split(" ")[0] + if (value == 3) " ★" else "", fontSize = 11.sp, color = TextPrimary)
                    }
                }
            }

            Spacer(modifier = Modifier.height(14.dp))

            // Start Delay Countdown Setting
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text("Start Delay Countdown:", color = TextSecondary, fontSize = 13.sp)
                Text(
                    text = if (startDelay == 3) "${startDelay}s (Default)" else "${startDelay}s",
                    color = PrimaryBlue,
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.sp
                )
            }
            Text(
                text = "Allows time to click and focus your target laptop editor before typing begins.",
                fontSize = 11.sp,
                color = TextMuted
            )
            Slider(
                value = startDelay.toFloat(),
                onValueChange = {
                    startDelay = it.toInt().coerceIn(0, 10)
                    onStartDelayChanged(startDelay)
                },
                valueRange = 0f..10f,
                steps = 9,
                colors = SliderDefaults.colors(
                    thumbColor = PrimaryBlue,
                    activeTrackColor = PrimaryBlue
                )
            )

            // Preset Buttons for Delay
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf("0s (Instant)" to 0, "3s (Default)" to 3, "5s" to 5, "10s" to 10).forEach { (label, value) ->
                    Button(
                        onClick = {
                            startDelay = value
                            onStartDelayChanged(value)
                        },
                        colors = ButtonDefaults.buttonColors(
                            containerColor = if (startDelay == value) PrimaryBlue else SurfaceEditor
                        ),
                        shape = RoundedCornerShape(8.dp),
                        modifier = Modifier
                            .weight(1f)
                            .height(34.dp)
                    ) {
                        Text(label.split(" ")[0] + if (value == 3) " ★" else "", fontSize = 11.sp, color = TextPrimary)
                    }
                }
            }
        }

        Spacer(modifier = Modifier.height(16.dp))

        // Mouse Settings Section
        SettingsCard(title = "Wireless Touchpad") {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Text("Touchpad Sensitivity:", color = TextSecondary, fontSize = 13.sp)
                Text("${String.format("%.1f", sens)}x", color = PrimaryBlue, fontWeight = FontWeight.Bold, fontSize = 13.sp)
            }
            Slider(
                value = sens,
                onValueChange = {
                    sens = it
                    onSensitivityChanged(it)
                },
                valueRange = 0.5f..3.0f,
                colors = SliderDefaults.colors(
                    thumbColor = PrimaryBlue,
                    activeTrackColor = PrimaryBlue
                )
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column {
                    Text("Tap to Click", color = TextPrimary, fontSize = 14.sp)
                    Text("Tap surface to send left click", color = TextMuted, fontSize = 11.sp)
                }
                Switch(
                    checked = tapClick,
                    onCheckedChange = {
                        tapClick = it
                        onTapToClickChanged(it)
                    },
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = PrimaryBlue,
                        checkedTrackColor = PrimaryBlue.copy(alpha = 0.5f)
                    )
                )
            }
        }

        Spacer(modifier = Modifier.height(16.dp))

        // Connection Diagnostics Section
        SettingsCard(title = "Connection Diagnostics") {
            val statusStr = when (connectionStatus) {
                is ConnectionStatus.Connected -> "Connected to ${connectionStatus.name} via ${connectionStatus.transport} (${connectionStatus.address})"
                is ConnectionStatus.Connecting -> "Connecting to ${connectionStatus.target}..."
                is ConnectionStatus.Error -> "Error: ${connectionStatus.message}"
                else -> "Disconnected"
            }

            Text(
                text = statusStr,
                color = if (connectionStatus is ConnectionStatus.Connected) StatusGreen else TextSecondary,
                fontSize = 13.sp,
                fontWeight = FontWeight.Medium
            )

            if (connectionStatus is ConnectionStatus.Connected) {
                Spacer(modifier = Modifier.height(12.dp))
                Button(
                    onClick = onDisconnect,
                    colors = ButtonDefaults.buttonColors(containerColor = StatusRed),
                    shape = RoundedCornerShape(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Disconnect from Laptop", fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}

@Composable
fun SettingsCard(title: String, content: @Composable () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(SurfaceCard)
            .border(1.dp, SurfaceCardBorder, RoundedCornerShape(12.dp))
            .padding(14.dp)
    ) {
        Text(
            text = title,
            fontSize = 15.sp,
            fontWeight = FontWeight.Bold,
            color = PrimaryBlue
        )
        Spacer(modifier = Modifier.height(10.dp))
        content()
    }
}
