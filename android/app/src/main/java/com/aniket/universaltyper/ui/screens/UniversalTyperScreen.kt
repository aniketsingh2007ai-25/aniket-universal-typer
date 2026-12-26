package com.aniket.universaltyper.ui.screens

import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.aniket.universaltyper.data.ConnectionStatus
import com.aniket.universaltyper.data.ConnectionType
import com.aniket.universaltyper.data.TypingState
import com.aniket.universaltyper.ui.components.ConnectionHeader
import com.aniket.universaltyper.ui.components.TypingProgressCard
import com.aniket.universaltyper.ui.theme.AccentPurple
import com.aniket.universaltyper.ui.theme.AccentPurpleBorder
import com.aniket.universaltyper.ui.theme.BgDark
import com.aniket.universaltyper.ui.theme.PrimaryBlue
import com.aniket.universaltyper.ui.theme.StatusGreen
import com.aniket.universaltyper.ui.theme.StatusRed
import com.aniket.universaltyper.ui.theme.StatusYellow
import com.aniket.universaltyper.ui.theme.SurfaceCard
import com.aniket.universaltyper.ui.theme.SurfaceCardBorder
import com.aniket.universaltyper.ui.theme.SurfaceEditor
import com.aniket.universaltyper.ui.theme.TextMuted
import com.aniket.universaltyper.ui.theme.TextPrimary
import com.aniket.universaltyper.ui.theme.TextSecondary

@Composable
fun UniversalTyperScreen(
    connectionStatus: ConnectionStatus,
    typingState: TypingState,
    selectedTransport: ConnectionType,
    securityPin: String,
    typingSpeedCps: Int,
    startDelaySeconds: Int,
    onTransportSelected: (ConnectionType) -> Unit,
    onPinChanged: (String) -> Unit,
    onSelectLaptopClicked: () -> Unit,
    onSendTextToLaptop: (String) -> Unit,
    onPauseTyping: () -> Unit,
    onResumeTyping: () -> Unit,
    onStopTyping: () -> Unit,
    modifier: Modifier = Modifier
) {
    val context = LocalContext.current
    val clipboardManager = LocalClipboardManager.current
    var textContent by remember { mutableStateOf("") }
    var isPinEditing by remember { mutableStateOf(false) }
    var showConfirmDialog by remember { mutableStateOf(false) }

    // Live counts
    val charCount = textContent.length
    val lineCount = if (textContent.isEmpty()) 0 else textContent.count { it == '\n' } + 1

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(BgDark)
            .padding(horizontal = 14.dp, vertical = 6.dp)
    ) {
        // 1. Header (Title + Transport Radios)
        ConnectionHeader(
            selectedTransport = selectedTransport,
            connectionStatus = connectionStatus,
            onTransportSelected = onTransportSelected
        )

        Spacer(modifier = Modifier.height(6.dp))

        // 2. Laptop Connection Card (Reference Image Style)
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(14.dp))
                .background(SurfaceCard)
                .border(1.dp, SurfaceCardBorder, RoundedCornerShape(14.dp))
                .padding(14.dp)
        ) {
            // Row 1: Selected Laptop Name + "Select Laptop" Pill Button
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                val laptopDisplayText = when (connectionStatus) {
                    is ConnectionStatus.Connected -> connectionStatus.name
                    is ConnectionStatus.Connecting -> "Connecting..."
                    else -> "No laptop selected"
                }

                Text(
                    text = laptopDisplayText,
                    color = TextPrimary,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Medium
                )

                Button(
                    onClick = onSelectLaptopClicked,
                    colors = ButtonDefaults.buttonColors(containerColor = AccentPurple),
                    shape = RoundedCornerShape(18.dp),
                    modifier = Modifier
                        .height(38.dp)
                        .border(1.dp, AccentPurpleBorder, RoundedCornerShape(18.dp))
                ) {
                    Text(
                        text = "Select Laptop",
                        color = Color.White,
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Medium
                    )
                }
            }

            Spacer(modifier = Modifier.height(10.dp))

            // Row 2: Security PIN + Counters
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.clickable { isPinEditing = !isPinEditing }
                ) {
                    Text(
                        text = "Security PIN: ",
                        color = TextSecondary,
                        fontSize = 13.sp
                    )
                    Spacer(modifier = Modifier.width(4.dp))

                    if (isPinEditing) {
                        BasicTextField(
                            value = securityPin,
                            onValueChange = {
                                if (it.length <= 8) onPinChanged(it)
                            },
                            textStyle = TextStyle(
                                color = TextPrimary,
                                fontSize = 14.sp,
                                fontFamily = FontFamily.Monospace,
                                fontWeight = FontWeight.Bold
                            ),
                            cursorBrush = SolidColor(PrimaryBlue),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword),
                            visualTransformation = PasswordVisualTransformation(),
                            modifier = Modifier
                                .width(60.dp)
                                .border(1.dp, PrimaryBlue, RoundedCornerShape(4.dp))
                                .padding(horizontal = 6.dp, vertical = 2.dp)
                        )
                    } else {
                        Text(
                            text = "•".repeat(securityPin.length.coerceAtLeast(4)),
                            color = TextPrimary,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.padding(horizontal = 4.dp)
                        )
                    }
                }

                Text(
                    text = "$lineCount lines, $charCount chars",
                    color = TextMuted,
                    fontSize = 12.sp
                )
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // 3. Main Text Editor Card (Preserves Indentation, Newlines, Tabs, Unicode)
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .clip(RoundedCornerShape(14.dp))
                .background(SurfaceEditor)
                .border(1.dp, SurfaceCardBorder, RoundedCornerShape(14.dp))
                .padding(14.dp)
        ) {
            BasicTextField(
                value = textContent,
                onValueChange = { textContent = it },
                textStyle = TextStyle(
                    fontFamily = FontFamily.Monospace,
                    fontSize = 13.sp,
                    color = TextPrimary,
                    lineHeight = 19.sp
                ),
                cursorBrush = SolidColor(PrimaryBlue),
                modifier = Modifier.fillMaxSize()
            )

            if (textContent.isEmpty()) {
                Column {
                    Text(
                        text = "Type or paste your code/text here...",
                        fontFamily = FontFamily.Monospace,
                        fontSize = 13.sp,
                        color = TextMuted
                    )
                    Spacer(modifier = Modifier.height(12.dp))
                    Text(
                        text = "Universal Typer preserves all indentation,\nnewlines, tabs, and Unicode characters.",
                        fontFamily = FontFamily.Monospace,
                        fontSize = 12.sp,
                        color = TextMuted,
                        lineHeight = 18.sp
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Speed & Delay Indicator Badge (Clearly display selected speed)
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 4.dp, vertical = 2.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "⚡ Typing Speed: $typingSpeedCps CPS",
                color = PrimaryBlue,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold
            )
            Text(
                text = "⏳ Start Delay: ${startDelaySeconds}s",
                color = TextMuted,
                fontSize = 12.sp
            )
        }

        Spacer(modifier = Modifier.height(4.dp))

        // 4. Action Buttons (Paste, Sample Code, Clear)
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedButton(
                onClick = {
                    val clip = clipboardManager.getText()?.text
                    if (!clip.isNullOrEmpty()) {
                        textContent = if (textContent.isEmpty()) clip else textContent + clip
                        Toast.makeText(context, "Pasted from clipboard", Toast.LENGTH_SHORT).show()
                    } else {
                        Toast.makeText(context, "Clipboard is empty", Toast.LENGTH_SHORT).show()
                    }
                },
                modifier = Modifier.weight(1f),
                shape = RoundedCornerShape(20.dp),
                border = androidx.compose.foundation.BorderStroke(1.dp, SurfaceCardBorder)
            ) {
                Text("Paste", color = PrimaryBlue, fontSize = 13.sp)
            }

            OutlinedButton(
                onClick = {
                    textContent = """
// Aniket Universal Typer Sample Code
package com.aniket.demo;

public class UniversalTyperDemo {
    public static void main(String[] args) {
        System.out.println("Hello Ubuntu Linux! 🚀");
        String message = "Indentations & Tabs preserved perfectly.";
        for (int i = 1; i <= 3; i++) {
            System.out.printf("Test #%d: %s\n", i, message);
        }
    }
}
                    """.trimIndent()
                },
                modifier = Modifier.weight(1.2f),
                shape = RoundedCornerShape(20.dp),
                border = androidx.compose.foundation.BorderStroke(1.dp, SurfaceCardBorder)
            ) {
                Text("Sample Code", color = PrimaryBlue, fontSize = 13.sp)
            }

            OutlinedButton(
                onClick = { textContent = "" },
                modifier = Modifier.weight(1f),
                shape = RoundedCornerShape(20.dp),
                border = androidx.compose.foundation.BorderStroke(1.dp, SurfaceCardBorder)
            ) {
                Text("Clear", color = PrimaryBlue, fontSize = 13.sp)
            }
        }

        Spacer(modifier = Modifier.height(10.dp))

        // Typing Progress Card (if typing active or completed)
        TypingProgressCard(
            state = typingState,
            onPause = onPauseTyping,
            onResume = onResumeTyping,
            onStop = onStopTyping,
            modifier = Modifier.padding(bottom = 10.dp)
        )

        // 5. Main Action Button: 🚀 SEND TO LAPTOP
        Button(
            onClick = {
                if (textContent.isBlank()) {
                    Toast.makeText(context, "Please enter or paste text first", Toast.LENGTH_SHORT).show()
                    return@Button
                }
                if (connectionStatus !is ConnectionStatus.Connected) {
                    Toast.makeText(context, "Please connect to your laptop first", Toast.LENGTH_SHORT).show()
                    onSelectLaptopClicked()
                    return@Button
                }
                // Explicit user confirmation required
                showConfirmDialog = true
            },
            colors = ButtonDefaults.buttonColors(containerColor = PrimaryBlue),
            shape = RoundedCornerShape(12.dp),
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp)
        ) {
            Text(
                text = "🚀 SEND TO LAPTOP",
                fontSize = 15.sp,
                fontWeight = FontWeight.Bold,
                color = Color.White
            )
        }

        // Safety & Transparency Confirmation Dialog
        if (showConfirmDialog) {
            AlertDialog(
                onDismissRequest = { showConfirmDialog = false },
                containerColor = SurfaceCard,
                title = {
                    Text(
                        text = "Confirm Automatic Typing",
                        fontSize = 18.sp,
                        fontWeight = FontWeight.Bold,
                        color = TextPrimary
                    )
                },
                text = {
                    Column {
                        Text(
                            text = "You are about to transmit $charCount characters ($lineCount lines) to your laptop.",
                            fontSize = 13.sp,
                            color = TextPrimary
                        )
                        Spacer(modifier = Modifier.height(8.dp))
                        Text(
                            text = "• Speed: $typingSpeedCps characters/second\n• Start Delay: ${startDelaySeconds}s countdown",
                            fontSize = 12.sp,
                            color = PrimaryBlue,
                            lineHeight = 18.sp
                        )
                        Spacer(modifier = Modifier.height(10.dp))
                        Text(
                            text = "Ensure your target application (e.g. Ubuntu Text Editor) is focused on your laptop before the countdown finishes.",
                            fontSize = 11.sp,
                            color = TextMuted,
                            lineHeight = 16.sp
                        )
                    }
                },
                confirmButton = {
                    Button(
                        onClick = {
                            showConfirmDialog = false
                            onSendTextToLaptop(textContent)
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = PrimaryBlue),
                        shape = RoundedCornerShape(8.dp)
                    ) {
                        Text("Start Typing", fontWeight = FontWeight.Bold)
                    }
                },
                dismissButton = {
                    TextButton(onClick = { showConfirmDialog = false }) {
                        Text("Cancel", color = TextSecondary)
                    }
                }
            )
        }

        Spacer(modifier = Modifier.height(8.dp))

        // 6. Bottom Status Indicator
        val statusText = when (connectionStatus) {
            is ConnectionStatus.Connected -> "Status: Connected (${connectionStatus.name})"
            is ConnectionStatus.Connecting -> "Status: Connecting..."
            is ConnectionStatus.Error -> "Status: ${connectionStatus.message}"
            else -> "Status: Ready"
        }
        val statusColor = when (connectionStatus) {
            is ConnectionStatus.Connected -> StatusGreen
            is ConnectionStatus.Connecting -> StatusYellow
            is ConnectionStatus.Error -> StatusRed
            else -> StatusGreen
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.Center
        ) {
            Text(
                text = statusText,
                color = statusColor,
                fontSize = 12.sp,
                fontWeight = FontWeight.Medium
            )
        }

        Spacer(modifier = Modifier.height(4.dp))
    }
}
