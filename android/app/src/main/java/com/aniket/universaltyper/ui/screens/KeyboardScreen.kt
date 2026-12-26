package com.aniket.universaltyper.ui.screens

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
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Text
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
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.aniket.universaltyper.ui.theme.AccentPurple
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
fun KeyboardScreen(
    onKeyTap: (String) -> Unit,
    onKeyUpDown: (String, Boolean) -> Unit,
    onShortcut: (List<String>, String) -> Unit,
    onTypeChar: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    var ctrlActive by remember { mutableStateOf(false) }
    var altActive by remember { mutableStateOf(false) }
    var shiftActive by remember { mutableStateOf(false) }
    var liveInputText by remember { mutableStateOf("") }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(BgDark)
            .padding(14.dp)
    ) {
        // Header
        Text(
            text = "Wireless Remote Keyboard",
            fontWeight = FontWeight.Bold,
            fontSize = 18.sp,
            color = TextPrimary
        )
        Text(
            text = "Full physical keyboard simulation & live input",
            fontSize = 12.sp,
            color = TextMuted
        )

        Spacer(modifier = Modifier.height(10.dp))

        // Live Phone Keyboard Input Card
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .background(SurfaceEditor)
                .border(1.dp, SurfaceCardBorder, RoundedCornerShape(12.dp))
                .padding(12.dp)
        ) {
            BasicTextField(
                value = liveInputText,
                onValueChange = { newVal ->
                    if (newVal.length > liveInputText.length) {
                        // Added chars
                        val added = newVal.substring(liveInputText.length)
                        for (c in added) {
                            onTypeChar(c.toString())
                        }
                    } else if (newVal.length < liveInputText.length) {
                        // Backspace
                        onKeyTap("BACKSPACE")
                    }
                    liveInputText = newVal
                },
                textStyle = TextStyle(
                    color = TextPrimary,
                    fontSize = 14.sp,
                    fontFamily = FontFamily.Monospace
                ),
                cursorBrush = SolidColor(PrimaryBlue),
                modifier = Modifier.fillMaxWidth()
            )

            if (liveInputText.isEmpty()) {
                Text(
                    text = "Tap here to type using phone keyboard / voice...",
                    color = TextMuted,
                    fontSize = 13.sp
                )
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Row 1: Common Shortcuts
        Text(
            text = "Quick Shortcuts",
            color = TextSecondary,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium
        )
        Spacer(modifier = Modifier.height(4.dp))
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            val shortcuts = listOf(
                "Ctrl+C" to ("CTRL" to "c"),
                "Ctrl+V" to ("CTRL" to "v"),
                "Ctrl+Z" to ("CTRL" to "z"),
                "Ctrl+A" to ("CTRL" to "a"),
                "Ctrl+S" to ("CTRL" to "s"),
                "Ctrl+X" to ("CTRL" to "x"),
                "Alt+Tab" to ("ALT" to "TAB")
            )
            items(shortcuts) { (label, pair) ->
                KeyButton(
                    label = label,
                    onClick = { onShortcut(listOf(pair.first), pair.second) },
                    bg = AccentPurple,
                    textColor = Color.White
                )
            }
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Row 2: Modifiers (Toggleable)
        Text(
            text = "Modifiers",
            color = TextSecondary,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium
        )
        Spacer(modifier = Modifier.height(4.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            ToggleKeyButton(
                label = "CTRL",
                isActive = ctrlActive,
                onToggle = {
                    ctrlActive = it
                    onKeyUpDown("CTRL", it)
                },
                modifier = Modifier.weight(1f)
            )
            ToggleKeyButton(
                label = "ALT",
                isActive = altActive,
                onToggle = {
                    altActive = it
                    onKeyUpDown("ALT", it)
                },
                modifier = Modifier.weight(1f)
            )
            ToggleKeyButton(
                label = "SHIFT",
                isActive = shiftActive,
                onToggle = {
                    shiftActive = it
                    onKeyUpDown("SHIFT", it)
                },
                modifier = Modifier.weight(1f)
            )
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Row 3: Standard Control Keys
        Text(
            text = "Control Keys",
            color = TextSecondary,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium
        )
        Spacer(modifier = Modifier.height(4.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            KeyButton(label = "ESC", onClick = { onKeyTap("ESC") }, modifier = Modifier.weight(1f))
            KeyButton(label = "TAB", onClick = { onKeyTap("TAB") }, modifier = Modifier.weight(1f))
            KeyButton(label = "BKSP", onClick = { onKeyTap("BACKSPACE") }, modifier = Modifier.weight(1.2f))
            KeyButton(label = "ENTER", onClick = { onKeyTap("ENTER") }, bg = PrimaryBlue, textColor = Color.White, modifier = Modifier.weight(1.4f))
        }

        Spacer(modifier = Modifier.height(8.dp))

        // Spacebar
        KeyButton(
            label = "SPACEBAR",
            onClick = { onKeyTap("SPACE") },
            modifier = Modifier
                .fillMaxWidth()
                .height(42.dp)
        )

        Spacer(modifier = Modifier.height(12.dp))

        // Row 4: Arrow Cluster and Navigation
        Text(
            text = "Navigation Cluster",
            color = TextSecondary,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium
        )
        Spacer(modifier = Modifier.height(4.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            KeyButton(label = "Home", onClick = { onKeyTap("HOME") }, modifier = Modifier.weight(1f))
            KeyButton(label = "▲ UP", onClick = { onKeyTap("UP") }, modifier = Modifier.weight(1f))
            KeyButton(label = "PgUp", onClick = { onKeyTap("PAGEUP") }, modifier = Modifier.weight(1f))
        }

        Spacer(modifier = Modifier.height(6.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            KeyButton(label = "◄ LEFT", onClick = { onKeyTap("LEFT") }, modifier = Modifier.weight(1f))
            KeyButton(label = "▼ DOWN", onClick = { onKeyTap("DOWN") }, modifier = Modifier.weight(1f))
            KeyButton(label = "RIGHT ►", onClick = { onKeyTap("RIGHT") }, modifier = Modifier.weight(1f))
        }

        Spacer(modifier = Modifier.height(12.dp))

        // Row 5: Function Keys
        Text(
            text = "Function Keys",
            color = TextSecondary,
            fontSize = 11.sp,
            fontWeight = FontWeight.Medium
        )
        Spacer(modifier = Modifier.height(4.dp))
        LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            val fKeys = (1..12).map { "F$it" }
            items(fKeys) { fKey ->
                KeyButton(label = fKey, onClick = { onKeyTap(fKey) }, modifier = Modifier.width(52.dp))
            }
        }
    }
}

@Composable
fun KeyButton(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    bg: Color = KeyBg,
    textColor: Color = TextPrimary
) {
    Box(
        modifier = modifier
            .height(42.dp)
            .clip(RoundedCornerShape(8.dp))
            .background(bg)
            .border(1.dp, KeyBorder, RoundedCornerShape(8.dp))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            fontSize = 13.sp,
            fontWeight = FontWeight.SemiBold,
            color = textColor
        )
    }
}

@Composable
fun ToggleKeyButton(
    label: String,
    isActive: Boolean,
    onToggle: (Boolean) -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .height(42.dp)
            .clip(RoundedCornerShape(8.dp))
            .background(if (isActive) PrimaryBlue else KeyBg)
            .border(1.dp, if (isActive) PrimaryBlue else KeyBorder, RoundedCornerShape(8.dp))
            .clickable { onToggle(!isActive) },
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            fontSize = 13.sp,
            fontWeight = FontWeight.Bold,
            color = if (isActive) Color.White else TextSecondary
        )
    }
}
