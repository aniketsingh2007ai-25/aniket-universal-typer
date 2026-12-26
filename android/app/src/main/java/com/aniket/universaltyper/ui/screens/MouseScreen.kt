package com.aniket.universaltyper.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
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
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.aniket.universaltyper.ui.theme.BgDark
import com.aniket.universaltyper.ui.theme.KeyBg
import com.aniket.universaltyper.ui.theme.KeyBorder
import com.aniket.universaltyper.ui.theme.PrimaryBlue
import com.aniket.universaltyper.ui.theme.SurfaceCard
import com.aniket.universaltyper.ui.theme.SurfaceCardBorder
import com.aniket.universaltyper.ui.theme.SurfaceEditor
import com.aniket.universaltyper.ui.theme.TextMuted
import com.aniket.universaltyper.ui.theme.TextPrimary
import com.aniket.universaltyper.ui.theme.TextSecondary

@Composable
fun MouseScreen(
    sensitivity: Float,
    tapToClick: Boolean,
    onSensitivityChanged: (Float) -> Unit,
    onMouseMove: (Float, Float) -> Unit,
    onMouseClick: (String) -> Unit,
    onMouseDoubleClick: (String) -> Unit,
    onMouseButton: (String, Boolean) -> Unit,
    onMouseScroll: (Int, Int) -> Unit,
    modifier: Modifier = Modifier
) {
    var curSensitivity by remember { mutableFloatStateOf(sensitivity) }
    var scrollAccumulator by remember { mutableFloatStateOf(0f) }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(BgDark)
            .padding(14.dp)
    ) {
        // Sensitivity Controls Header
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "Wireless Touchpad",
                fontWeight = FontWeight.Bold,
                fontSize = 18.sp,
                color = TextPrimary
            )
            Text(
                text = "Sensitivity: ${String.format("%.1f", curSensitivity)}x",
                fontSize = 12.sp,
                color = TextSecondary
            )
        }

        Slider(
            value = curSensitivity,
            onValueChange = {
                curSensitivity = it
                onSensitivityChanged(it)
            },
            valueRange = 0.5f..3.0f,
            colors = SliderDefaults.colors(
                thumbColor = PrimaryBlue,
                activeTrackColor = PrimaryBlue,
                inactiveTrackColor = SurfaceCardBorder
            ),
            modifier = Modifier.fillMaxWidth()
        )

        Spacer(modifier = Modifier.height(8.dp))

        // Main Touchpad Area with Right Scroll Strip
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
        ) {
            // Touchpad Surface
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxSize()
                    .clip(RoundedCornerShape(14.dp))
                    .background(SurfaceEditor)
                    .border(1.dp, SurfaceCardBorder, RoundedCornerShape(14.dp))
                    .pointerInput(tapToClick) {
                        if (tapToClick) {
                            detectTapGestures(
                                onTap = { onMouseClick("left") },
                                onDoubleTap = { onMouseDoubleClick("left") }
                            )
                        }
                    }
                    .pointerInput(curSensitivity) {
                        detectDragGestures { change, dragAmount ->
                            change.consume()
                            val dx = dragAmount.x * curSensitivity
                            val dy = dragAmount.y * curSensitivity
                            onMouseMove(dx, dy)
                        }
                    },
                contentAlignment = Alignment.Center
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(
                        text = "Touchpad Surface",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.Medium,
                        color = TextMuted
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = if (tapToClick) "Drag to move cursor • Tap to click" else "Drag to move cursor",
                        fontSize = 12.sp,
                        color = TextMuted
                    )
                }
            }

            Spacer(modifier = Modifier.width(10.dp))

            // Dedicated Scroll Strip
            Box(
                modifier = Modifier
                    .width(44.dp)
                    .fillMaxSize()
                    .clip(RoundedCornerShape(14.dp))
                    .background(SurfaceCard)
                    .border(1.dp, SurfaceCardBorder, RoundedCornerShape(14.dp))
                    .pointerInput(Unit) {
                        detectDragGestures { change, dragAmount ->
                            change.consume()
                            scrollAccumulator += dragAmount.y
                            if (Math.abs(scrollAccumulator) >= 15f) {
                                val steps = (-scrollAccumulator / 15f).toInt()
                                onMouseScroll(0, steps)
                                scrollAccumulator = 0f
                            }
                        }
                    },
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "S\nC\nR\nO\nL\nL",
                    fontSize = 11.sp,
                    fontWeight = FontWeight.Bold,
                    color = TextMuted,
                    lineHeight = 18.sp
                )
            }
        }

        Spacer(modifier = Modifier.height(14.dp))

        // Mouse Action Buttons
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(64.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            // Left Click Button
            Button(
                onClick = { onMouseClick("left") },
                shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.buttonColors(containerColor = KeyBg),
                modifier = Modifier
                    .weight(1.2f)
                    .fillMaxSize()
                    .border(1.dp, KeyBorder, RoundedCornerShape(12.dp))
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("LEFT CLICK", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = TextPrimary)
                    Text("Primary", fontSize = 11.sp, color = TextMuted)
                }
            }

            // Middle Click Button
            Button(
                onClick = { onMouseClick("middle") },
                shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.buttonColors(containerColor = KeyBg),
                modifier = Modifier
                    .weight(0.8f)
                    .fillMaxSize()
                    .border(1.dp, KeyBorder, RoundedCornerShape(12.dp))
            ) {
                Text("MID", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = TextSecondary)
            }

            // Right Click Button
            Button(
                onClick = { onMouseClick("right") },
                shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.buttonColors(containerColor = KeyBg),
                modifier = Modifier
                    .weight(1.2f)
                    .fillMaxSize()
                    .border(1.dp, KeyBorder, RoundedCornerShape(12.dp))
            ) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) {
                    Text("RIGHT CLICK", fontWeight = FontWeight.Bold, fontSize = 14.sp, color = TextPrimary)
                    Text("Context Menu", fontSize = 11.sp, color = TextMuted)
                }
            }
        }

        Spacer(modifier = Modifier.height(4.dp))
    }
}
