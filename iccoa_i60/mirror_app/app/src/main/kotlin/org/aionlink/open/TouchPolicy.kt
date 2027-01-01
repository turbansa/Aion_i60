package org.aionlink.open

/**
 * Build 76 — multi-touch (pinch) policy. Pure, so the JVM tests cover it.
 *
 * The car sends every finger over UIBC (trackID + x/y per pointer, Android
 * action codes), and Lite always forwarded them all — but the dashboard
 * injection synthesized single-pointer MotionEvents and the mirror
 * accessibility path followed only the first pointer, so two-finger zoom
 * never reached the Home map or GNav. These helpers decide the MotionEvent
 * action for a UIBC touch: the masked action plus, for pointer down/up,
 * WHICH pointer changed. The car may or may not encode the action index in
 * the high bits the way Android does (action = masked | index shl 8); when
 * it does not, the changed pointer is inferred from the id set difference
 * against the previous event.
 */
const val TOUCH_DOWN = 0
const val TOUCH_UP = 1
const val TOUCH_MOVE = 2
const val TOUCH_CANCEL = 3
const val TOUCH_POINTER_DOWN = 5
const val TOUCH_POINTER_UP = 6

/**
 * The full MotionEvent action for a UIBC [rawAction] carrying
 * [pointerIds] (in event order), given the previous event's ids.
 * Pointer down/up get their index bits; everything else is the masked
 * action. An unresolvable index falls back to the last pointer, which is
 * where a newly landed finger sits in every sender we have seen.
 */
fun touchEventAction(rawAction: Int, pointerIds: List<Int>, previousIds: List<Int>): Int {
    val masked = rawAction and 0xFF
    if (masked != TOUCH_POINTER_DOWN && masked != TOUCH_POINTER_UP) return masked
    // Index bits present only when the raw action carries high bits; a
    // bare 5/6 is inferred below (an Android-encoded index 0 is the
    // same value, and inference names the new finger correctly anyway).
    val encodedIndex = (rawAction shr 8) and 0xFF
    if (rawAction > 0xFF && encodedIndex in pointerIds.indices) return masked or (encodedIndex shl 8)
    // Pointer down: the new id. Pointer up: the caller appends a lifting
    // finger the car omitted, last, so the last index is the lifting one;
    // if the car listed it in place with no index bits, last is the best
    // guess and the map recovers either way.
    val changedId = if (masked == TOUCH_POINTER_DOWN)
        pointerIds.firstOrNull { it !in previousIds } else null
    val index = changedId?.let { pointerIds.indexOf(it) }?.takeIf { it >= 0 }
        ?: pointerIds.lastIndex.coerceAtLeast(0)
    return masked or (index shl 8)
}

/**
 * Build 213: dynamic car-touch mapping. The car declares the frame
 * its coordinates are in (owner log: 1920x972) while the encoded
 * dashboard display is a different size (1920x960, or any
 * negotiated mode). Dashboard dispatch used raw frame coords, so
 * Y drifted up to 12px at the bottom (scroll offset) and any
 * smaller negotiated mode mis-scaled badly. Rescale frame ->
 * target per axis, clamped inside the target. Unknown frame
 * (<=0) = identity (coords already in target space).
 */
fun mapFramePoint(x: Float, y: Float, frameW: Int, frameH: Int, targetW: Int, targetH: Int): Pair<Float, Float> {
    if (frameW <= 0 || frameH <= 0 || targetW <= 0 || targetH <= 0) return x to y
    val mx = x * targetW / frameW
    val my = y * targetH / frameH
    return mx.coerceIn(0f, (targetW - 1).coerceAtLeast(0).toFloat()) to
        my.coerceIn(0f, (targetH - 1).coerceAtLeast(0).toFloat())
}

/** Build 213: mini-app local point -> virtual-display point, any sizes. */
fun mapMiniPoint(x: Float, y: Float, viewW: Int, viewH: Int, displayW: Int, displayH: Int): Pair<Float, Float> =
    mapFramePoint(x, y, viewW, viewH, displayW, displayH)
