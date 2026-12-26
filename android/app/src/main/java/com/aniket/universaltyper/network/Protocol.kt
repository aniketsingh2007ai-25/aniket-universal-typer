package com.aniket.universaltyper.network

import org.json.JSONArray
import org.json.JSONObject

object Protocol {
    // Protocol Messages
    const val MSG_HELLO = "HELLO"
    const val MSG_AUTH = "AUTH"
    const val MSG_AUTH_OK = "AUTH_OK"
    const val MSG_AUTH_FAIL = "AUTH_FAIL"
    const val MSG_PING = "PING"
    const val MSG_PONG = "PONG"
    const val MSG_DISCONNECT = "DISCONNECT"

    // Mouse Messages
    const val MSG_MOUSE_MOVE = "MOUSE_MOVE"
    const val MSG_MOUSE_DOWN = "MOUSE_DOWN"
    const val MSG_MOUSE_UP = "MOUSE_UP"
    const val MSG_MOUSE_CLICK = "MOUSE_CLICK"
    const val MSG_MOUSE_DOUBLE_CLICK = "MOUSE_DOUBLE_CLICK"
    const val MSG_MOUSE_SCROLL = "MOUSE_SCROLL"

    // Keyboard Messages
    const val MSG_KEY_DOWN = "KEY_DOWN"
    const val MSG_KEY_UP = "KEY_UP"
    const val MSG_KEY_TAP = "KEY_TAP"
    const val MSG_KEY_SHORTCUT = "KEY_SHORTCUT"
    const val MSG_TYPE_CHAR = "TYPE_CHAR"

    // Smart Typing Engine Messages
    const val MSG_TYPING_START = "TYPING_START"
    const val MSG_TYPING_ACCEPTED = "TYPING_ACCEPTED"
    const val MSG_TYPING_COUNTDOWN = "TYPING_COUNTDOWN"
    const val MSG_TYPING_PROGRESS = "TYPING_PROGRESS"
    const val MSG_TYPING_PAUSE = "TYPING_PAUSE"
    const val MSG_TYPING_PAUSED = "TYPING_PAUSED"
    const val MSG_TYPING_RESUME = "TYPING_RESUME"
    const val MSG_TYPING_RESUMED = "TYPING_RESUMED"
    const val MSG_TYPING_STOP = "TYPING_STOP"
    const val MSG_TYPING_STOPPED = "TYPING_STOPPED"
    const val MSG_TYPING_COMPLETE = "TYPING_COMPLETE"
    const val MSG_TYPING_ERROR = "TYPING_ERROR"

    const val DISCOVERY_PORT = 54321
    const val DEFAULT_PORT = 54322

    fun createAuthMessage(deviceName: String, pin: String): String {
        val obj = JSONObject()
        obj.put("type", MSG_AUTH)
        obj.put("device_name", deviceName)
        obj.put("pin", pin)
        return obj.toString() + "\n"
    }

    fun createMouseMoveMessage(dx: Float, dy: Float): String {
        val obj = JSONObject()
        obj.put("type", MSG_MOUSE_MOVE)
        obj.put("dx", dx.toDouble())
        obj.put("dy", dy.toDouble())
        return obj.toString() + "\n"
    }

    fun createMouseClickMessage(button: String): String {
        val obj = JSONObject()
        obj.put("type", MSG_MOUSE_CLICK)
        obj.put("button", button)
        return obj.toString() + "\n"
    }

    fun createMouseDoubleClickMessage(button: String): String {
        val obj = JSONObject()
        obj.put("type", MSG_MOUSE_DOUBLE_CLICK)
        obj.put("button", button)
        return obj.toString() + "\n"
    }

    fun createMouseButtonMessage(button: String, isDown: Boolean): String {
        val obj = JSONObject()
        obj.put("type", if (isDown) MSG_MOUSE_DOWN else MSG_MOUSE_UP)
        obj.put("button", button)
        return obj.toString() + "\n"
    }

    fun createMouseScrollMessage(dx: Int, dy: Int): String {
        val obj = JSONObject()
        obj.put("type", MSG_MOUSE_SCROLL)
        obj.put("dx", dx)
        obj.put("dy", dy)
        return obj.toString() + "\n"
    }

    fun createKeyTapMessage(key: String): String {
        val obj = JSONObject()
        obj.put("type", MSG_KEY_TAP)
        obj.put("key", key)
        return obj.toString() + "\n"
    }

    fun createKeyUpDownMessage(key: String, isDown: Boolean): String {
        val obj = JSONObject()
        obj.put("type", if (isDown) MSG_KEY_DOWN else MSG_KEY_UP)
        obj.put("key", key)
        return obj.toString() + "\n"
    }

    fun createShortcutMessage(modifiers: List<String>, key: String): String {
        val obj = JSONObject()
        obj.put("type", MSG_KEY_SHORTCUT)
        val arr = JSONArray()
        modifiers.forEach { arr.put(it) }
        obj.put("modifiers", arr)
        obj.put("key", key)
        return obj.toString() + "\n"
    }

    fun createTypeCharMessage(char: String): String {
        val obj = JSONObject()
        obj.put("type", MSG_TYPE_CHAR)
        obj.put("char", char)
        return obj.toString() + "\n"
    }

    fun createTypingStartMessage(text: String, cps: Int, startDelay: Int = 0): String {
        val obj = JSONObject()
        obj.put("type", MSG_TYPING_START)
        obj.put("text", text)
        obj.put("cps", cps)
        obj.put("start_delay", startDelay)
        obj.put("total_chars", text.length)
        return obj.toString() + "\n"
    }

    fun createSimpleMessage(type: String): String {
        val obj = JSONObject()
        obj.put("type", type)
        return obj.toString() + "\n"
    }
}
