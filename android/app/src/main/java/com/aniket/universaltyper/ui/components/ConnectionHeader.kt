package com.aniket.universaltyper.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.RadioButton
import androidx.compose.material3.RadioButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.aniket.universaltyper.data.ConnectionStatus
import com.aniket.universaltyper.data.ConnectionType
import com.aniket.universaltyper.ui.theme.PrimaryBlue
import com.aniket.universaltyper.ui.theme.StatusGreen
import com.aniket.universaltyper.ui.theme.StatusRed
import com.aniket.universaltyper.ui.theme.StatusYellow
import com.aniket.universaltyper.ui.theme.TextPrimary
import com.aniket.universaltyper.ui.theme.TextSecondary

@Composable
fun ConnectionHeader(
    selectedTransport: ConnectionType,
    connectionStatus: ConnectionStatus,
    onTransportSelected: (ConnectionType) -> Unit,
    modifier: Modifier = Modifier
) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 12.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        // App Title
        Row(verticalAlignment = Alignment.CenterVertically) {
            // Status dot
            val dotColor = when (connectionStatus) {
                is ConnectionStatus.Connected -> StatusGreen
                is ConnectionStatus.Connecting -> StatusYellow
                else -> StatusRed
            }
            Box(
                modifier = Modifier
                    .size(10.dp)
                    .clip(CircleShape)
                    .background(dotColor)
            )
            Spacer(modifier = Modifier.width(8.dp))
            Text(
                text = "Universal Typer",
                fontSize = 20.sp,
                fontWeight = FontWeight.Bold,
                color = TextPrimary
            )
        }

        // Transport Selectors (Bluetooth / Wi-Fi)
        Row(verticalAlignment = Alignment.CenterVertically) {
            // Bluetooth Radio
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.clickable { onTransportSelected(ConnectionType.BLUETOOTH) }
            ) {
                RadioButton(
                    selected = (selectedTransport == ConnectionType.BLUETOOTH),
                    onClick = { onTransportSelected(ConnectionType.BLUETOOTH) },
                    colors = RadioButtonDefaults.colors(
                        selectedColor = PrimaryBlue,
                        unselectedColor = TextSecondary
                    ),
                    modifier = Modifier.size(24.dp)
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Bluetooth",
                    fontSize = 13.sp,
                    color = if (selectedTransport == ConnectionType.BLUETOOTH) TextPrimary else TextSecondary
                )
            }

            Spacer(modifier = Modifier.width(12.dp))

            // Wi-Fi Radio
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.clickable { onTransportSelected(ConnectionType.WIFI) }
            ) {
                RadioButton(
                    selected = (selectedTransport == ConnectionType.WIFI),
                    onClick = { onTransportSelected(ConnectionType.WIFI) },
                    colors = RadioButtonDefaults.colors(
                        selectedColor = PrimaryBlue,
                        unselectedColor = TextSecondary
                    ),
                    modifier = Modifier.size(24.dp)
                )
                Spacer(modifier = Modifier.width(4.dp))
                Text(
                    text = "Wi-Fi",
                    fontSize = 13.sp,
                    color = if (selectedTransport == ConnectionType.WIFI) TextPrimary else TextSecondary
                )
            }
        }
    }
}
