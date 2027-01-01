package org.aionlink.open

/** Build 216: steering-wheel key dedupe. The same press may arrive
 * twice — CONTROL method 12 CUSTOM_KEY_EVENT and UIBC type-2 key —
 * and must skip once, not twice. A DOWN for the same keycode within
 * [WINDOW_MS] of the last accepted DOWN is a duplicate; UP always
 * passes (media sessions need the pair). Rapid genuine presses
 * (>WINDOW apart) pass. Pure policy, unit-tested. */
object WheelKeyDedupe {
    const val WINDOW_MS = 250L
    private var lastDownCode = -1
    private var lastDownAtMs = 0L
    @Synchronized fun accept(action: Int, keyCode: Int, nowMs: Long): Boolean {
        if (action != 0) return true // UP (1) / other: never dedupe
        if (keyCode == lastDownCode && nowMs - lastDownAtMs in 0 until WINDOW_MS) return false
        lastDownCode = keyCode; lastDownAtMs = nowMs; return true
    }
    @Synchronized fun reset() { lastDownCode = -1; lastDownAtMs = 0L }
}
