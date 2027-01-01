package org.aionlink.open

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.graphics.Path
import android.os.Build
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import org.aionlink.projection.UibcEvent

/**
 * Turns the receiver's touchscreen events into gestures on the phone. Samsung injects with a system-only
 * API; a regular app must use the user-enabled accessibility gesture API instead. Build 76: every finger
 * is followed as its own stroke, so a pinch replays as a two-stroke gesture when the last finger lifts
 * (the dashboard path is live multi-touch; accessibility gestures cannot stream). Keys map to global
 * actions (back, home, recents). Nothing is read from the screen or other apps.
 */
class TouchInjectionService : AccessibilityService() {
    companion object {
        @Volatile var instance: TouchInjectionService? = null; private set
        private const val ACTION_DOWN = 0
        private const val ACTION_UP = 1
        private const val ACTION_MOVE = 2
        private const val ACTION_CANCEL = 3
    }

    private class Stroke(val path: Path, val startedAt: Long, var lastX: Float, var lastY: Float) {
        var endedAt: Long = 0L
    }
    private val strokes = mutableMapOf<Int, Stroke>()
    private var gestureStartedAt = 0L

    override fun onServiceConnected() { instance = this }
    override fun onDestroy() { if (instance === this) instance = null; super.onDestroy() }
    override fun onAccessibilityEvent(event: AccessibilityEvent?) = Unit
    override fun onInterrupt() = Unit

    /**
     * Build 66: the back/home pill used to live here as a system-overlay
     * window (a TYPE_ACCESSIBILITY_OVERLAY added through the phone's
     * WindowManager). It is gone: that window could never be placed on
     * the car's virtual display — its END|BOTTOM gravity landed it at
     * the left edge, mid-screen, in Naomi's build-65 car photo — and
     * its text glyph rendered as a plain X there. Build 76 removed the
     * pill altogether (the car's own ADiGO pill does back/close); this
     * service only still performs the back action and opens the car
     * launcher. In mirror mode the car's own floating back/close
     * buttons (the [X | back] pill in Naomi's photos, drawn by the head
     * unit over any projection) cover the same job.
     */

    /**
     * Build 76 — all fingers, one stroke each. [pointers] are (id, x, y)
     * in phone-screen pixels. Strokes accumulate until the last finger
     * lifts, then dispatch as one gesture with per-stroke start offsets,
     * so a pinch lands as a pinch. Returns false when the gesture cannot
     * be sent. Called on the main thread.
     */
    fun touchMulti(action: Int, pointers: List<Triple<Int, Float, Float>>): Boolean =
        touchMultiOnDisplay(null, action, pointers)

    /**
     * Build 81: the same gesture replay, aimed at a virtual display
     * (mini-app screen) instead of the phone screen. Needs API 34+
     * (GestureDescription.Builder.setDisplayId); older Android returns
     * false and the mini-app stays view-only.
     */
    fun touchMultiDisplay(displayId: Int, action: Int, pointers: List<Triple<Int, Float, Float>>): Boolean {
        if (Build.VERSION.SDK_INT < 34) return false
        return touchLiveOnDisplay(displayId, action, pointers)
    }

    private class LiveStroke(var desc: GestureDescription.StrokeDescription, var lastX: Float, var lastY: Float)
    private val liveStrokes = mutableMapOf<Int, LiveStroke>()

    /**
     * Build 86: live touch for the mini-app screen. Each move is
     * dispatched immediately as a continuing stroke segment, so the
     * map follows the finger instead of landing on lift (build 85
     * replay felt slow). Tap, drag and pinch all stream.
     */
    private fun touchLiveOnDisplay(displayId: Int, action: Int, pointers: List<Triple<Int, Float, Float>>): Boolean {
        val masked = action and 0xFF
        val segments = mutableListOf<GestureDescription.StrokeDescription>()
        fun segment(id: Int, x: Float, y: Float, willContinue: Boolean) {
            val live = liveStrokes[id] ?: return
            val path = Path().apply { moveTo(live.lastX, live.lastY); lineTo(x, y) }
            val next = live.desc.continueStroke(path, 0L, 16L, willContinue)
            live.desc = next; live.lastX = x; live.lastY = y
            segments += next
        }
        when (masked) {
            ACTION_DOWN -> {
                liveStrokes.clear()
                pointers.forEach { (id, x, y) ->
                    val desc = GestureDescription.StrokeDescription(
                        Path().apply { moveTo(x, y) }, 0L, 16L, true)
                    liveStrokes[id] = LiveStroke(desc, x, y)
                    segments += desc
                }
            }
            TOUCH_POINTER_DOWN -> {
                pointers.forEach { (id, x, y) ->
                    if (id !in liveStrokes) {
                        val desc = GestureDescription.StrokeDescription(
                            Path().apply { moveTo(x, y) }, 0L, 16L, true)
                        liveStrokes[id] = LiveStroke(desc, x, y)
                        segments += desc
                    } else segment(id, x, y, true)
                }
            }
            ACTION_MOVE -> pointers.forEach { (id, x, y) -> segment(id, x, y, true) }
            TOUCH_POINTER_UP -> {
                val listed = pointers.map { it.first }.toSet()
                val lifting = liveStrokes.keys.filter { it !in listed }
                    .ifEmpty { listOfNotNull(pointers.lastOrNull()?.first) }.toSet()
                pointers.forEach { (id, x, y) -> segment(id, x, y, id !in lifting) }
                lifting.forEach { id ->
                    if (pointers.none { it.first == id }) {
                        liveStrokes[id]?.let { segment(id, it.lastX, it.lastY, false) }
                    }
                    liveStrokes.remove(id)
                }
            }
            ACTION_UP, ACTION_CANCEL -> {
                pointers.forEach { (id, x, y) -> segment(id, x, y, false) }
                liveStrokes.keys.filter { id -> pointers.none { it.first == id } }
                    .forEach { id -> liveStrokes[id]?.let { segment(id, it.lastX, it.lastY, false) } }
                liveStrokes.clear()
            }
            else -> return true
        }
        if (segments.isEmpty()) return true
        val builder = GestureDescription.Builder()
        if (Build.VERSION.SDK_INT >= 34) builder.setDisplayId(displayId)
        segments.forEach { builder.addStroke(it) }
        return dispatchGesture(builder.build(), null, null)
    }

    private fun touchMultiOnDisplay(displayId: Int?, action: Int, pointers: List<Triple<Int, Float, Float>>): Boolean {
        val now = SystemClock.uptimeMillis()
        when (action and 0xFF) {
            ACTION_DOWN -> {
                strokes.clear()
                gestureStartedAt = now
                pointers.forEach { (id, x, y) ->
                    strokes[id] = Stroke(Path().apply { moveTo(x, y) }, now, x, y)
                }
            }
            TOUCH_POINTER_DOWN -> pointers.forEach { (id, x, y) ->
                if (id !in strokes) strokes[id] = Stroke(Path().apply { moveTo(x, y) }, now, x, y)
            }
            ACTION_MOVE -> pointers.forEach { (id, x, y) ->
                strokes[id]?.let { if (it.lastX != x || it.lastY != y) { it.path.lineTo(x, y); it.lastX = x; it.lastY = y } }
            }
            TOUCH_POINTER_UP -> {
                // The lifting finger may be omitted from the event; any
                // stroke not listed ends, else the last listed one does.
                val listed = pointers.map { it.first }.toSet()
                val lifting = strokes.keys.filter { it !in listed }
                    .ifEmpty { listOfNotNull(pointers.lastOrNull()?.first) }
                lifting.forEach { id ->
                    strokes[id]?.let { s ->
                        pointers.firstOrNull { it.first == id }?.let { (_, x, y) ->
                            if (s.lastX != x || s.lastY != y) { s.path.lineTo(x, y); s.lastX = x; s.lastY = y }
                        }
                        if (s.endedAt == 0L) s.endedAt = now
                    }
                }
            }
            ACTION_UP -> {
                pointers.forEach { (id, x, y) ->
                    strokes[id]?.let { if (it.lastX != x || it.lastY != y) it.path.lineTo(x, y) }
                }
                val done = strokes.values.toList()
                strokes.clear()
                if (done.isEmpty()) return true
                val builder = GestureDescription.Builder()
                if (displayId != null && Build.VERSION.SDK_INT >= 34) builder.setDisplayId(displayId)
                done.forEach { s ->
                    val start = (s.startedAt - gestureStartedAt).coerceAtLeast(0L)
                    val end = if (s.endedAt > 0L) s.endedAt else now
                    val duration = (end - s.startedAt).coerceIn(1L, GestureDescription.getMaxGestureDuration())
                    builder.addStroke(GestureDescription.StrokeDescription(s.path, start, duration))
                }
                return dispatchGesture(builder.build(), null, null)
            }
            ACTION_CANCEL -> strokes.clear()
        }
        return true
    }

    fun key(event: UibcEvent.Key) {
        if (event.action != ACTION_UP) return
        when (event.keyCode) {
            4 -> performGlobalAction(GLOBAL_ACTION_BACK)
            3 -> performGlobalAction(GLOBAL_ACTION_HOME)
            187 -> performGlobalAction(GLOBAL_ACTION_RECENTS)
        }
    }
}
