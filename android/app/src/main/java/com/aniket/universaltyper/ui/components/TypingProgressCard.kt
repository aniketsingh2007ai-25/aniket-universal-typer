package com.aniket.universaltyper.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.aniket.universaltyper.data.TypingState
import com.aniket.universaltyper.ui.theme.PrimaryBlue
import com.aniket.universaltyper.ui.theme.StatusGreen
import com.aniket.universaltyper.ui.theme.StatusRed
import com.aniket.universaltyper.ui.theme.StatusYellow
import com.aniket.universaltyper.ui.theme.SurfaceCard
import com.aniket.universaltyper.ui.theme.SurfaceCardBorder
import com.aniket.universaltyper.ui.theme.TextMuted
import com.aniket.universaltyper.ui.theme.TextPrimary
import com.aniket.universaltyper.ui.theme.TextSecondary

@Composable
fun TypingProgressCard(
    state: TypingState,
    onPause: () -> Unit,
    onResume: () -> Unit,
    onStop: () -> Unit,
    modifier: Modifier = Modifier
) {
    if (state is TypingState.Idle) return

    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(SurfaceCard)
            .border(1.dp, SurfaceCardBorder, RoundedCornerShape(12.dp))
            .padding(16.dp)
    ) {
        when (state) {
            is TypingState.Countdown -> {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column {
                        Text(
                            text = "⏳ Preparing to Type...",
                            fontWeight = FontWeight.Bold,
                            color = StatusYellow,
                            fontSize = 14.sp
                        )
                        Spacer(modifier = Modifier.height(2.dp))
                        Text(
                            text = "Starting in ${state.secondsRemaining}s • Focus target editor window",
                            color = TextSecondary,
                            fontSize = 12.sp
                        )
                    }
                    OutlinedButton(
                        onClick = onStop,
                        shape = RoundedCornerShape(8.dp),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = StatusRed),
                        modifier = Modifier.height(36.dp)
                    ) {
                        Text("Cancel", color = StatusRed, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }

            is TypingState.Active -> {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column {
                        Text(
                            text = if (state.isPaused) "⏸ Typing Paused" else "🔴 Transmitting Automatically",
                            fontWeight = FontWeight.Bold,
                            color = if (state.isPaused) StatusYellow else PrimaryBlue,
                            fontSize = 14.sp
                        )
                        Text(
                            text = if (state.isPaused) "User-paused" else "Sending keystrokes to focused window",
                            color = TextMuted,
                            fontSize = 11.sp
                        )
                    }
                    Text(
                        text = "${state.percent}% (${state.typedChars}/${state.totalChars})",
                        color = TextSecondary,
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Medium
                    )
                }

                Spacer(modifier = Modifier.height(10.dp))

                LinearProgressIndicator(
                    progress = { (state.percent / 100f).coerceIn(0f, 1f) },
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(6.dp)
                        .clip(RoundedCornerShape(3.dp)),
                    color = if (state.isPaused) StatusYellow else PrimaryBlue,
                    trackColor = Color(0xFF252936)
                )

                Spacer(modifier = Modifier.height(12.dp))

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End
                ) {
                    if (state.isPaused) {
                        Button(
                            onClick = onResume,
                            colors = ButtonDefaults.buttonColors(containerColor = StatusGreen),
                            shape = RoundedCornerShape(8.dp),
                            modifier = Modifier.height(36.dp)
                        ) {
                            Text("Resume", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                    } else {
                        OutlinedButton(
                            onClick = onPause,
                            shape = RoundedCornerShape(8.dp),
                            modifier = Modifier.height(36.dp)
                        ) {
                            Text("Pause", color = TextPrimary, fontSize = 12.sp)
                        }
                    }

                    Spacer(modifier = Modifier.width(8.dp))

                    OutlinedButton(
                        onClick = onStop,
                        shape = RoundedCornerShape(8.dp),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = StatusRed),
                        modifier = Modifier.height(36.dp)
                    ) {
                        Text("Stop", color = StatusRed, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    }
                }
            }

            is TypingState.Completed -> {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "✓ Typing Complete!",
                        fontWeight = FontWeight.Bold,
                        color = StatusGreen,
                        fontSize = 14.sp
                    )
                    Text(
                        text = "${state.totalChars} chars in ${state.elapsedSeconds}s",
                        color = TextSecondary,
                        fontSize = 12.sp
                    )
                }
            }

            is TypingState.Stopped -> {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "Typing Cancelled (${state.typedChars}/${state.totalChars} chars)",
                        color = StatusRed,
                        fontSize = 13.sp,
                        fontWeight = FontWeight.Medium
                    )
                    OutlinedButton(
                        onClick = onStop,
                        shape = RoundedCornerShape(8.dp),
                        modifier = Modifier.height(32.dp)
                    ) {
                        Text("Dismiss", color = TextSecondary, fontSize = 11.sp)
                    }
                }
            }

            is TypingState.Error -> {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "⚠️ Transmission Error",
                            fontWeight = FontWeight.Bold,
                            color = StatusRed,
                            fontSize = 14.sp
                        )
                        Text(
                            text = state.message,
                            color = TextSecondary,
                            fontSize = 12.sp
                        )
                    }
                    OutlinedButton(
                        onClick = onStop,
                        shape = RoundedCornerShape(8.dp),
                        modifier = Modifier.height(32.dp)
                    ) {
                        Text("Dismiss", color = TextSecondary, fontSize = 11.sp)
                    }
                }
            }

            else -> {}
        }
    }
}
