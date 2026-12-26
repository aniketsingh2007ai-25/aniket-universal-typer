package com.aniket.universaltyper.data

import android.content.Context
import android.content.SharedPreferences

class AppPreferences(context: Context) {
    private val prefs: SharedPreferences =
        context.getSharedPreferences("aniket_universal_typer_prefs", Context.MODE_PRIVATE)

    var lastLaptopName: String
        get() = prefs.getString("last_laptop_name", "") ?: ""
        set(value) = prefs.edit().putString("last_laptop_name", value).apply()

    var lastLaptopIp: String
        get() = prefs.getString("last_laptop_ip", "192.168.1.100") ?: "192.168.1.100"
        set(value) = prefs.edit().putString("last_laptop_ip", value).apply()

    var lastLaptopPort: Int
        get() = prefs.getInt("last_laptop_port", 54322)
        set(value) = prefs.edit().putInt("last_laptop_port", value).apply()

    var securityPin: String
        get() = prefs.getString("security_pin", "1234") ?: "1234"
        set(value) = prefs.edit().putString("security_pin", value).apply()

    var typingCps: Int
        get() = prefs.getInt("typing_cps", 3).coerceIn(1, 50)
        set(value) = prefs.edit().putInt("typing_cps", value.coerceIn(1, 50)).apply()

    var startDelaySeconds: Int
        get() = prefs.getInt("start_delay_seconds", 3)
        set(value) = prefs.edit().putInt("start_delay_seconds", value).apply()

    var mouseSensitivity: Float
        get() = prefs.getFloat("mouse_sensitivity", 1.2f)
        set(value) = prefs.edit().putFloat("mouse_sensitivity", value).apply()

    var tapToClick: Boolean
        get() = prefs.getBoolean("tap_to_click", true)
        set(value) = prefs.edit().putBoolean("tap_to_click", value).apply()

    var connectionType: ConnectionType
        get() {
            val name = prefs.getString("connection_type", ConnectionType.WIFI.name)
            return try {
                ConnectionType.valueOf(name ?: ConnectionType.WIFI.name)
            } catch (e: Exception) {
                ConnectionType.WIFI
            }
        }
        set(value) = prefs.edit().putString("connection_type", value.name).apply()
}
