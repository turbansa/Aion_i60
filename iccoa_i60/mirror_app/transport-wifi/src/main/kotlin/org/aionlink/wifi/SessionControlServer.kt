package org.aionlink.wifi

import org.aionlink.iccoa.ExperimentalAuthCrypto
import org.aionlink.iccoa.UCarFrameReader
import org.aionlink.iccoa.UCarFrameWriter
import java.io.DataInputStream
import java.io.EOFException
import java.io.IOException
import java.io.OutputStream
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong

data class ControlChannelStatus(
    val stage: String = "IDLE", val received: Int = 0, val heartbeatsReceived: Int = 0,
    val heartbeatsSent: Int = 0, val acksSent: Int = 0, val lastMethods: List<Int> = emptyList(), val histogram: String = "",
    val decryptFailures: Int = 0, val carConfig: String = "no response"
)

/** Header of a frame received from the car; the payload stays inside the channel. */
data class CarFrame(val category: Int, val method: Int, val messageType: Int)

/** Build 216: decoded CONTROL method 12 CUSTOM_KEY_EVENT (Chinese
 * Touareg ICCOA implementation, verified 2026-12-29): protobuf
 * #1 action (0 DOWN, 1 UP), #2 keycode (Android KeyEvent code:
 * 87 next, 88 previous, 85 play/pause, 126 play, 127 pause),
 * #3 meta_state, #4 timestamp ms. Bluetooth disconnects during
 * ICCOA projection, so this channel is the wheel-key route. */
data class CarKeyEvent(val action: Int, val keyCode: Int, val metaState: Int, val timestampMs: Long)

object CustomKeyEvent {
    fun decode(plain: ByteArray): CarKeyEvent {
        var action = 0; var keyCode = 0; var meta = 0; var ts = 0L
        ProtoScan.walk(plain, onVarint = { field, value -> when (field) {
            1 -> action = value.toInt(); 2 -> keyCode = value.toInt()
            3 -> meta = value.toInt(); 4 -> ts = value } })
        return CarKeyEvent(action, keyCode, meta, ts)
    }
    fun keyName(keyCode: Int): String = when (keyCode) {
        85 -> "PLAY_PAUSE"; 86 -> "STOP"; 87 -> "NEXT"; 88 -> "PREVIOUS"
        89 -> "REWIND"; 90 -> "FAST_FORWARD"; 126 -> "PLAY"; 127 -> "PAUSE"
        else -> "KEY_$keyCode" }
}

/**
 * Phone-side CONTROL listener observed in Samsung (r5/f.java: SocketChannel(CONTROL, server=true, encrypted=true),
 * bound to the phone's group address on port 57219). Headers are clear; bodies use the AUTH session envelope.
 * Sends the observed 2 s heartbeat (method 1), an empty BluetoothMacInfo (method 22, SEND_SYNC) on connect and one
 * GetUCarConfigRequest (method 24, REQ, as in Samsung lb/g.d), acknowledges SEND_SYNC frames and answers the
 * fusion cast app requests with [CarAppMessages]. Payloads are never exported, except the allowlisted fields of
 * [CarConfigSummary].
 */
class SessionControlServer(
    private val local: InetAddress, sessionKey: ByteArray, private val port: Int = PORT,
    /** false = passive encrypted listener (Samsung MEDIA 57229 / SENSOR 57239 server channels): ACK only. */
    private val active: Boolean = true,
    private val onFrame: (CarFrame) -> Unit = {},
    private val onSent: (String) -> Unit = {},
    /** Plain-language notes for the app log (never raw payloads). */
    private val onEvent: (String) -> Unit = {},
    /** Build 216: decoded steering-wheel key (CONTROL method 12). */
    private val onKeyEvent: (CarKeyEvent) -> Unit = {},
    private val onStatus: (ControlChannelStatus) -> Unit
) : AutoCloseable {
    companion object {
        const val PORT = 57219
        const val MEDIA_PORT = 57229
        const val SENSOR_PORT = 57239
        const val METHOD_HEARTBEAT = 1
        const val METHOD_CAR_TO_FOREGROUND = 4
        const val METHOD_CAR_TO_BACKGROUND = 5
        /** The car sends its own keys here (steering wheel next/previous is the suspect). */
        const val METHOD_CUSTOM_KEY_EVENT = 12
        const val METHOD_DISCONNECT = 23
        const val METHOD_GET_CONFIG_REQUEST = 24
        const val METHOD_GET_CONFIG_RESPONSE = 25
        const val METHOD_GET_APP_LIST_REQUEST = 26
        const val METHOD_GET_APP_LIST_RESPONSE = 27
        const val METHOD_GET_APP_DETAIL_REQUEST = 28
        const val METHOD_GET_APP_DETAIL_RESPONSE = 29
        const val METHOD_INVOKE_APP = 30
        const val METHOD_APP_STATE_CHANGED = 31

        /** UCarControlProtocol names in MiAuto, matching xa/s in Samsung; for diagnostics only. */
        private val METHOD_NAMES = listOf("heartbeat", "get_port_request", "get_port_response", "notify_car_to_foreground",
            "notify_car_to_background", "notify_microphone_state", "notify_mirror_state", "notify_audio_player_state",
            "notify_phone_state", "notify_music_info", "notify_navigation_info", "custom_key_event", "vr_cmd_to_phone",
            "notify_call_hung_up", "notify_switch_day_or_night", "awaken_voice_assistant", "audio_player_control",
            "notify_add_camera", "notify_remove_camera", "set_camera_state", "camera_state", "bluetooth_mac_info",
            "disconnect", "get_ucar_config_request", "get_ucar_config_response", "get_app_list_request",
            "get_app_list_response", "get_app_detail_info_request", "get_app_detail_info_response", "invoke_app",
            "app_state_changed", "app_list_changed", "poi_address", "call_info", "pick_up_call")

        fun methodName(method: Int): String = if (method == 0) "ack" else METHOD_NAMES.getOrNull(method - 1) ?: "unknown"
    }
    private val key = sessionKey.copyOf().also { sessionKey.fill(0) }
    private val sequence = AtomicLong(1)
    private val received = AtomicInteger(); private val heartbeatsIn = AtomicInteger()
    private val heartbeatsOut = AtomicInteger(); private val acks = AtomicInteger(); private val failures = AtomicInteger()
    private val methods = java.util.Collections.synchronizedList(mutableListOf<Int>())
    @Volatile private var server: ServerSocket? = null
    @Volatile private var client: Socket? = null
    @Volatile private var closed = false
    @Volatile private var stage = "IDLE"
    @Volatile private var carConfig = "no response"
    @Volatile private var outputRef: OutputStream? = null
    @Volatile private var lastInvokeId: Long? = null
    @Volatile private var lastDisplayMode = 0L
    @Volatile var invokeCount = 0; private set
    /** Build 164: why the last PAUSED/RESUMED resend failed (was silent false). */
    @Volatile var lastSendFailure: String = "none"; private set
    /** Build 215 overlay diagnostics: transition timestamps (epoch ms,
     *  0 = never) and ACK tracking for app_state_changed. sent=true
     *  used to mean only "queued on a thread"; now the sent log fires
     *  after the write completes and the car's ACK (category ACK,
     *  sequence echoing our SEND_SYNC) is correlated by sequence. */
    @Volatile var lastInvokeAtMs = 0L; private set
    @Volatile var lastForegroundAtMs = 0L; private set
    @Volatile var lastAppStateSentLabel = "none"; private set
    @Volatile var lastAppStateSentAtMs = 0L; private set
    @Volatile var lastAppStateAckLabel = "none"; private set
    @Volatile var lastAppStateAckAtMs = 0L; private set
    /** Last foreground/background notice: true=foreground, false=background,
     *  null=neither seen yet. Guards the 215 PAUSED-echo override: a car
     *  that explicitly backgrounded us gets its PAUSED echo honoured. */
    @Volatile private var carForeground: Boolean? = null
    @Volatile private var unknownControlLogged = 0
    private val pendingAppStateAcks =
        java.util.concurrent.ConcurrentHashMap<Long, Pair<String, Long>>()

    private fun trackAppStateAck(sequence: Long, label: String) {
        pendingAppStateAcks[sequence] = label to System.currentTimeMillis()
        lastAppStateSentLabel = label
        lastAppStateSentAtMs = System.currentTimeMillis()
        // Bound the map: an un-ACKed entry is diagnostics, not state.
        if (pendingAppStateAcks.size > 16)
            pendingAppStateAcks.keys.minOrNull()?.let { pendingAppStateAcks.remove(it) }
    }

    private fun publish(next: String? = null) {
        if (next != null) stage = next
        onStatus(ControlChannelStatus(stage, received.get(), heartbeatsIn.get(), heartbeatsOut.get(), acks.get(),
            synchronized(methods) { methods.filter { it != 1001 }.takeLast(50) },
            synchronized(methods) { methods.groupingBy { it }.eachCount().entries.sortedBy { it.key }.joinToString(",") { "${it.key}x${it.value}" } },
            failures.get(), carConfig))
    }

    /** Binds synchronously so the listener exists before AuthConfirm is sent. */
    fun start() {
        val socket = ServerSocket()
        socket.reuseAddress = true
        socket.bind(InetSocketAddress(local, port), 1)
        server = socket
        publish("LISTENING")
        Thread({ acceptLoop(socket) }, "AionLink-control").apply { isDaemon = true; start() }
    }

    val boundPort: Int get() = server?.localPort ?: -1

    private fun acceptLoop(listener: ServerSocket) {
        try {
            listener.soTimeout = 30000
            val peer = listener.accept()
            client = peer
            peer.tcpNoDelay = true; peer.keepAlive = true
            publish("CONNECTED")
            val output = peer.getOutputStream(); outputRef = output
            if (active) {
                // Samsung r5/f.onConnect: BluetoothMacInfo{op=ADD(0), mac=""} when no adapter address is available.
                send(output, UCarFrameWriter.flags(1, UCarFrameWriter.FORMAT_PB3, UCarFrameWriter.TYPE_SEND_SYNC), 22, ByteArray(0))
                Thread({ heartbeatLoop(output) }, "AionLink-control-heartbeat").apply { isDaemon = true; start() }
            }
            readLoop(DataInputStream(peer.getInputStream()), output)
        } catch (_: java.net.SocketTimeoutException) { if (!closed) publish("NO_CONNECTION_30S") }
        catch (_: EOFException) { if (!closed) publish("CLOSED_BY_RECEIVER") }
        catch (_: Exception) { if (!closed) publish("IO_FAILURE") } // guard 174
        catch (_: IllegalArgumentException) { if (!closed) publish("INVALID_FRAME") }
        finally { close() }
    }

    private fun readLoop(input: DataInputStream, output: OutputStream) {
        val header = ByteArray(UCarFrameReader.HEADER_BYTES)
        while (!closed) {
            input.readFully(header)
            val parsed = UCarFrameReader.header(header, 1 shl 20)
            val body = ByteArray(parsed.totalBytes - UCarFrameReader.HEADER_BYTES)
            input.readFully(body)
            received.incrementAndGet()
            synchronized(methods) { methods += parsed.category * 1000 + parsed.method }
            // Proto3 omits defaults, so InvokeApp{id=0, START, displayMode=0} legitimately arrives with an empty body.
            val plain = if (body.isEmpty()) ByteArray(0) else try { ExperimentalAuthCrypto.sessionOpen(key, body) }
                catch (_: Exception) { failures.incrementAndGet(); null }
            body.fill(0)
            val control = parsed.category == UCarFrameWriter.CATEGORY_CONTROL
            if (control && parsed.method == METHOD_GET_CONFIG_RESPONSE && plain != null) carConfig = CarConfigSummary.of(plain)
            if (control && parsed.method == METHOD_HEARTBEAT) heartbeatsIn.incrementAndGet()
            if (control && parsed.method == METHOD_CAR_TO_FOREGROUND) {
                carForeground = true; lastForegroundAtMs = System.currentTimeMillis()
            }
            if (control && parsed.method == METHOD_CAR_TO_BACKGROUND) carForeground = false
            if (parsed.category == UCarFrameWriter.CATEGORY_ACK) {
                // 215: correlate the car's ACK with our app_state_changed
                // SEND_SYNC by sequence; latency proves the car handler
                // took the message (sent alone never did).
                pendingAppStateAcks.remove(parsed.sequence)?.let { (label, sentAt) ->
                    lastAppStateAckLabel = label
                    lastAppStateAckAtMs = System.currentTimeMillis()
                    onEvent("app_state ACK seq=${parsed.sequence} label=$label latencyMs=${lastAppStateAckAtMs - sentAt}")
                }
            }
            if (control && parsed.method == METHOD_CUSTOM_KEY_EVENT && plain != null) {
                // 216: decode + dispatch, not just log. Every method-12
                // frame is logged decoded so a wheel press (or its
                // absence) is provable from diagnostics alone.
                val key = CustomKeyEvent.decode(plain)
                onEvent("wheel-key CONTROL12 action=${key.action} keyCode=${key.keyCode} " +
                    "(${CustomKeyEvent.keyName(key.keyCode)}) meta=${key.metaState} ts=${key.timestampMs} seq=${parsed.sequence}")
                if (active) onKeyEvent(key)
            }
            if (control && parsed.method == METHOD_CUSTOM_KEY_EVENT && plain == null) {
                onEvent("wheel-key CONTROL12 DECRYPT-FAILED seq=${parsed.sequence} bodyBytes=${body.size}")
            }
            if (plain == null && body.isNotEmpty()) {
                onEvent("frame DECRYPT-FAILED category=${parsed.category} method=${parsed.method} seq=${parsed.sequence} bodyBytes=${body.size}")
            }
            if (methodName(parsed.method) == "unknown" && unknownControlLogged < 60) {
                // 216: unknown CONTROL methods logged (bounded) — a wheel
                // key arriving on an unmapped method must not be silent.
                unknownControlLogged++
                onEvent("frame unknown category=${parsed.category} method=${parsed.method} type=${parsed.messageType} " +
                    "seq=${parsed.sequence} bodyBytes=${plain?.size ?: -1}")
            }
            if (parsed.messageType == UCarFrameWriter.TYPE_SEND_SYNC) {
                // SocketChannel.onMessage → UCarMessage.obtainAckMessage(seq): RAW, RES, category ACK, method 0.
                val ack = UCarFrameWriter.frame(UCarFrameWriter.flags(1, UCarFrameWriter.FORMAT_RAW, UCarFrameWriter.TYPE_RES),
                    UCarFrameWriter.CATEGORY_ACK, 0, ByteArray(0), parsed.sequence, System.currentTimeMillis() / 1000)
                synchronized(output) { output.write(ack); output.flush() }
                acks.incrementAndGet()
            }
            if (active && control && plain != null) answerCarApp(parsed.method, parsed.messageType, parsed.sequence, plain, output)
            plain?.fill(0)
            publish()
            onFrame(CarFrame(parsed.category, parsed.method, parsed.messageType))
        }
    }

    /** Requests MiAuto's ControlManager sends in fusion cast. Its getAppList/getAppDetailInfo time out after 3 s. */
    private fun answerCarApp(method: Int, type: Int, sequence: Long, plain: ByteArray, output: OutputStream) {
        val pbResponse = UCarFrameWriter.flags(1, UCarFrameWriter.FORMAT_PB3, UCarFrameWriter.TYPE_RES)
        when {
            method == METHOD_GET_APP_LIST_REQUEST && type == UCarFrameWriter.TYPE_REQ ->
                send(output, pbResponse, METHOD_GET_APP_LIST_RESPONSE, CarAppMessages.appList(), sequence)
            method == METHOD_GET_APP_DETAIL_REQUEST && type == UCarFrameWriter.TYPE_REQ ->
                send(output, pbResponse, METHOD_GET_APP_DETAIL_RESPONSE, CarAppMessages.appDetail(), sequence)
            // UCarAdapter.startApp pauses the cast unless STARTED or RESUMED arrives within 3 s. The car's parser only
            // accepts SEND_SYNC here and acknowledges it, so a later ACK shows that its handler took the message.
            method == METHOD_INVOKE_APP -> { invokeCount++
                lastInvokeAtMs = System.currentTimeMillis()
                ProtoScan.walk(plain, onVarint = { f, v -> when (f) { 1 -> lastInvokeId = v; 4 -> lastDisplayMode = v } })
                val invoke = CarAppMessages.decodeInvoke(plain)
                if (invoke == null) {
                    onEvent("invoke_app #$invokeCount: undecodable/unknown invocation; no app_state reply")
                } else {
                    // 215: log the decoded state the echo would assert.
                    // If the echo asserts PAUSED while the car has not
                    // explicitly backgrounded us, reply RESUMED instead:
                    // echoing PAUSED at first entry is a suspect for the
                    // dark-blue overlay (touch layer never activates;
                    // manual exit/enter fixed it). A backgrounded car
                    // still gets its PAUSED echo honoured.
                    val overridePaused = invoke.echoState == 2L && carForeground != false
                    val body = if (overridePaused) CarAppMessages.appResumed(invoke.id, invoke.displayMode)
                        else CarAppMessages.appState(plain)!!
                    val replyState = if (overridePaused) 3L else invoke.echoState
                    val label = "invoke-reply-${CarAppMessages.stateName(replyState)}"
                    onEvent("invoke_app #$invokeCount id=${invoke.id} invocation=${CarAppMessages.stateName(invoke.invocation)} " +
                        "displayMode=${invoke.displayMode} echo=${CarAppMessages.stateName(invoke.echoState)} " +
                        "reply=${CarAppMessages.stateName(replyState)}${if (overridePaused) " (PAUSED echo overridden: car not backgrounded)" else ""} " +
                        "foreground=$carForeground")
                    val fields = mutableListOf<String>()
                    ProtoScan.walk(body, onVarint = { field, value -> fields += "$field=$value" })
                    val seq = send(output, UCarFrameWriter.flags(1, UCarFrameWriter.FORMAT_PB3, UCarFrameWriter.TYPE_SEND_SYNC), METHOD_APP_STATE_CHANGED, body)
                    trackAppStateAck(seq, label)
                    onSent("app_state_changed $label; type=3; seq=$seq; fields=$fields")
                }
            }
        }
    }

    /** Re-send RESUMED for the last invoked app only (never unrequested: diagnostic 27). Returns sent. */
    fun resendResumed(reason: String): Boolean = sendAppState(reason, resumed = true)

    /** Build 154: PAUSED half of exit/enter cycle (RESUMED follows via resendResumed). */
    fun sendPaused(reason: String): Boolean = sendAppState(reason, resumed = false)

    /** Build 164 root fix: touch cycles run on the main handler, and a
     * socket write there throws NetworkOnMainThreadException — every
     * cycle logged sent=false while foreground resends (control thread)
     * worked. Always write on a background thread; log the real reason. */
    private fun sendAppState(reason: String, resumed: Boolean): Boolean {
        val out = outputRef ?: run { lastSendFailure = "no control output yet"; return false }
        val id = lastInvokeId ?: run { lastSendFailure = "car has not invoked the app yet (invokes=$invokeCount)"; return false }
        if (closed) { lastSendFailure = "control channel closed"; return false }
        val body = if (resumed) CarAppMessages.appResumed(id, lastDisplayMode)
                   else CarAppMessages.appPaused(id, lastDisplayMode)
        val label = if (resumed) "RESUMED resend" else "PAUSED cycle"
        Thread({
            try {
                // 215: this log fires only after the socket write
                // completes; the Boolean return means "queued", and
                // the ACK line (trackAppStateAck) proves acceptance.
                val seq = send(out, UCarFrameWriter.flags(1, UCarFrameWriter.FORMAT_PB3, UCarFrameWriter.TYPE_SEND_SYNC),
                    METHOD_APP_STATE_CHANGED, body)
                trackAppStateAck(seq, "$label ($reason)")
                lastSendFailure = "none"
                onSent("app_state_changed $label ($reason); seq=$seq id=$id displayMode=$lastDisplayMode invokes=$invokeCount")
            } catch (e: Exception) {
                lastSendFailure = "${e.javaClass.simpleName}: ${e.message}"
                onEvent("app_state_changed $label FAILED ($reason): $lastSendFailure")
            }
        }, "AionLink-app-state").apply { isDaemon = true; start() }
        return true
    }

    private fun heartbeatLoop(output: OutputStream) {
        var configRequested = false
        try {
            while (!closed) {
                // Heartbeat{timestamp(1) = epoch milliseconds}, CONTROL method 1, PB3 SEND.
                send(output, UCarFrameWriter.flags(1, UCarFrameWriter.FORMAT_PB3, UCarFrameWriter.TYPE_SEND), METHOD_HEARTBEAT,
                    UCarFrameWriter.varintField(1, System.currentTimeMillis()))
                heartbeatsOut.incrementAndGet(); publish()
                if (!configRequested) {
                    configRequested = true
                    send(output, UCarFrameWriter.flags(1, UCarFrameWriter.FORMAT_PB3, UCarFrameWriter.TYPE_REQ), METHOD_GET_CONFIG_REQUEST, ByteArray(0))
                }
                Thread.sleep(2000)
            }
        } catch (_: Exception) { } // guard incl. NetworkOnMainThread (build 174)
    }

    /** A response passes the request's sequence, as UCarMessage.updateSeqId does; other frames take the next one. */
    /** Returns the frame sequence used (215: ACK correlation). */
    private fun send(output: OutputStream, flags: Int, method: Int, plain: ByteArray, responseTo: Long? = null): Long {
        val body = if (plain.isEmpty()) plain else ExperimentalAuthCrypto.sessionSeal(key, plain)
        val seq = responseTo ?: sequence.getAndIncrement().let { if (it > 0x7fffffffL) { sequence.set(2); 1L } else it }
        val frame = UCarFrameWriter.frame(flags, UCarFrameWriter.CATEGORY_CONTROL, method, body, seq, System.currentTimeMillis() / 1000)
        synchronized(output) { output.write(frame); output.flush() }
        plain.fill(0)
        return seq
    }

    override fun close() {
        if (closed) return
        closed = true
        try { client?.close() } catch (_: Exception) { }
        try { server?.close() } catch (_: Exception) { }
        key.fill(0)
        if (stage in setOf("LISTENING", "CONNECTED")) publish("CLOSED")
    }
}
