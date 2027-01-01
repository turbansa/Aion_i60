package org.aionlink.wifi

import org.aionlink.iccoa.UCarFrameWriter
import java.io.ByteArrayOutputStream

/**
 * Independently encoded app messages of fusion cast, from the UCarProto field numbers in MiAuto. AionLink exposes
 * one app, the phone's mirrored screen, in the category UCarAdapter uses for its normal cast stand-in.
 * Only fixed labels leave the phone: never the installed apps, their names or their icons.
 */
object CarAppMessages {
    /** Not 0, the id of the normal cast stand-in, nor [PRODUCT_ID]. */
    const val APP_ID = 2
    /** ControlManager.getAppDetailInfo always requests this id and reads it as the product icon and name. */
    const val PRODUCT_ID = 1
    /** Real AionLink Open X logo, 48x48 PNG (resized from docs/assets/aionlink-open-x.png).
     * 48x48 is the size the car's parser is proven to accept (the original was a 48x48 solid
     * #2196F3 square); the small white "P" badge in the car's app list is drawn by the head
     * unit itself, not part of this image, so it may remain. */
    const val ICON_PNG_BASE64 = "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"
    private const val LABEL = "AionLink"
    private const val PACKAGE = "org.aionlink.open"
    private const val CATEGORY_MEDIA = 1L
    private const val INVOKE_START = 0L
    private const val INVOKE_RESUME = 3L
    private const val INVOKE_UPDATE = 4L
    private const val STATE_RESUMED = 3L
    private val icon: ByteArray by lazy { java.util.Base64.getDecoder().decode(ICON_PNG_BASE64) }

    /** GetAppListResponse{total(1), appInfo(2)}. The car discards the list unless total equals the entries sent. */
    fun appList(): ByteArray = message {
        number(1, 1)
        bytes(2, message { number(1, APP_ID.toLong()); text(2, LABEL); number(3, CATEGORY_MEDIA) })
    }

    /** GetAppDetailInfoResponse{total(1), appDetailInfo(2)} with both known ids, whatever ids the request lists. */
    fun appDetail(): ByteArray = message {
        number(1, 2)
        for (id in listOf(APP_ID, PRODUCT_ID)) {
            bytes(2, message { number(1, id.toLong()); text(2, LABEL); number(3, CATEGORY_MEDIA); text(4, PACKAGE); bytes(5, icon) })
        }
    }

    /**
     * AppStateChanged{id(1), isNeedShow(2), displayMode(3), state(4), timestamp(5)} answering
     * InvokeApp{id(1), invokeState(3), displayMode(4)}; null for a malformed message or an unknown invocation.
     * VideoPlayerV2 compares timestamp with the stream's presentation time, so it stays 0, as in UCarAdapter's normal
     * cast stand-in. Sent only in answer: the AION closed the session 84 ms after an unrequested one (diagnostic 27).
     */
    /** Build 215: decoded InvokeApp, so diagnostics can name the state
     *  the reply asserts instead of logging bare field numbers. The
     *  echo semantics were unverified until now: [echoState] is what
     *  [appState] would assert back to the car. */
    data class Invoke(
        val id: Long, val invocation: Long, val displayMode: Long,
        val echoState: Long, val echoShow: Boolean,
    )

    fun decodeInvoke(invokeApp: ByteArray): Invoke? {
        var id = 0L; var invocation = INVOKE_START; var displayMode = 0L
        try {
            ProtoScan.walk(invokeApp, onVarint = { field, value ->
                when (field) { 1 -> id = value; 3 -> invocation = value; 4 -> displayMode = value }
            })
        } catch (_: IllegalArgumentException) { return null }
        if (invocation !in INVOKE_START..INVOKE_UPDATE) return null
        // Invocation and state enums share START..RESUME; UPDATE only changes the display mode of a visible app.
        val state = if (invocation == INVOKE_UPDATE) STATE_RESUMED else invocation
        val show = invocation == INVOKE_START || invocation == INVOKE_RESUME || invocation == INVOKE_UPDATE
        return Invoke(id, invocation, displayMode, state, show)
    }

    /** App-state enum name for diagnostics (215): 0 STARTED, 1 STOPPED,
     *  2 PAUSED, 3 RESUMED, 4 UPDATE. */
    fun stateName(state: Long): String = when (state) {
        0L -> "STARTED"; 1L -> "STOPPED"; 2L -> "PAUSED"; 3L -> "RESUMED"; 4L -> "UPDATE"
        else -> "UNKNOWN($state)"
    }

    fun appState(invokeApp: ByteArray): ByteArray? {
        val invoke = decodeInvoke(invokeApp) ?: return null
        return message {
            number(1, invoke.id); number(2, if (invoke.echoShow) 1 else 0)
            number(3, invoke.displayMode); number(4, invoke.echoState)
        }
    }

    /** RESUMED + isNeedShow for a previously invoked app (foreground return / touch handshake retry). */
    fun appResumed(id: Long, displayMode: Long): ByteArray =
        message { number(1, id); number(2, 1); number(3, displayMode); number(4, STATE_RESUMED) }

    /** PAUSED + hide (state 2, as answered to invokeState=2): first half of the
     * build-154 exit/enter cycle when first-entry touch never arrives. */
    fun appPaused(id: Long, displayMode: Long): ByteArray =
        message { number(1, id); number(3, displayMode); number(4, 2) }

    private class Writer(val out: ByteArrayOutputStream) {
        /** Proto3 omits default values. */
        fun number(field: Int, value: Long) { if (value != 0L) out.write(UCarFrameWriter.varintField(field, value)) }
        fun text(field: Int, value: String) = bytes(field, value.toByteArray(Charsets.UTF_8))
        fun bytes(field: Int, value: ByteArray) {
            UCarFrameWriter.varint(out, ((field shl 3) or 2).toLong()); UCarFrameWriter.varint(out, value.size.toLong()); out.write(value)
        }
    }

    private fun message(build: Writer.() -> Unit): ByteArray = ByteArrayOutputStream().also { Writer(it).build() }.toByteArray()
}
