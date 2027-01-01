package org.aionlink.open

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.KeyEvent
import android.view.WindowManager
import org.aionlink.iccoa.ExperimentalAuthCrypto
import org.aionlink.iccoa.UCarFrameWriter
import org.aionlink.projection.TsRtpStreamer
import org.aionlink.projection.UibcEvent
import org.aionlink.projection.UibcMapper
import org.aionlink.projection.UibcMediaKeys
import org.aionlink.projection.UibcServer
import org.aionlink.projection.WfdFormats
import org.aionlink.projection.WfdPlay
import org.aionlink.projection.WfdSource
import org.aionlink.wifi.CarFrame
import org.aionlink.wifi.SessionControlServer
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.Inet4Address
import java.net.InetSocketAddress
import java.net.SocketException

class MirrorSession(
    private val context: Context,
    private val event: (String) -> Unit,
) {
    @Volatile
    var status: String = "IDLE"
        private set

    private val main = Handler(Looper.getMainLooper())
    @Volatile private var active = false
    @Volatile private var localAddress: Inet4Address? = null
    @Volatile private var controlServer: SessionControlServer? = null
    @Volatile private var mediaServer: SessionControlServer? = null
    @Volatile private var sensorServer: SessionControlServer? = null
    @Volatile private var uibcServer: UibcServer? = null
    @Volatile private var source: WfdSource? = null
    @Volatile private var encoder: ScreenEncoder? = null
    @Volatile private var audioCapture: AudioCapture? = null
    @Volatile private var datagrams: DatagramSocket? = null
    @Volatile private var uibcKey: ByteArray? = null
    @Volatile private var videoWidth = 0
    @Volatile private var videoHeight = 0

    val isActive: Boolean get() = active

    fun onAuthenticated(local: Inet4Address, sessionKey: ByteArray) {
        closeListeners()
        stopStream("NEW_SESSION")
        WheelKeyDedupe.reset()
        localAddress = local
        uibcKey = sessionKey.copyOf()
        active = true
        status = "AUTHENTICATED"
        event("ICCOA AUTH verified; starting Mirror listeners")

        try {
            SessionControlServer(
                local,
                sessionKey.copyOf(),
                port = SessionControlServer.MEDIA_PORT,
                active = false,
                onStatus = { },
            ).also {
                it.start()
                mediaServer = it
            }
        } catch (error: Exception) {
            event("MEDIA listener failed: ${error.javaClass.simpleName}")
        }
        try {
            SessionControlServer(
                local,
                sessionKey.copyOf(),
                port = SessionControlServer.SENSOR_PORT,
                active = false,
                onStatus = { },
            ).also {
                it.start()
                sensorServer = it
            }
        } catch (error: Exception) {
            event("SENSOR listener failed: ${error.javaClass.simpleName}")
        }
        try {
            SessionControlServer(
                local,
                sessionKey,
                onFrame = ::onControlFrame,
                onEvent = event,
                onKeyEvent = { key -> handleWheelKey(key.action, key.keyCode, key.metaState) },
                onStatus = { },
            ).also {
                it.start()
                controlServer = it
            }
        } catch (error: Exception) {
            event("CONTROL listener failed: ${error.javaClass.simpleName}")
        }
        try {
            UibcServer(
                local,
                onEvent = ::onUibc,
                onStatus = { stage -> event("UIBC: $stage") },
                decrypt = { data ->
                    uibcKey?.let { key ->
                        try {
                            ExperimentalAuthCrypto.sessionOpen(key, data)
                        } catch (_: Exception) {
                            null
                        }
                    }
                },
            ).also {
                it.start()
                uibcServer = it
            }
        } catch (error: Exception) {
            event("UIBC listener failed: ${error.javaClass.simpleName}")
        }
        try {
            WfdSource(
                local,
                onStatus = { status -> event("RTSP: ${status.stage} ${status.detail}".trim()) },
                onPlay = ::play,
                onIdrRequest = { encoder?.requestKeyframe() },
                onStop = { reason -> main.post { if (active) stop("RTSP_$reason") } },
                onLog = event,
            ).also {
                it.start()
                source = it
            }
        } catch (error: Exception) {
            event("RTSP listener failed: ${error.javaClass.simpleName}")
        }
    }

    private fun onControlFrame(frame: CarFrame) {
        if (frame.category != UCarFrameWriter.CATEGORY_CONTROL) return
        when (frame.method) {
            SessionControlServer.METHOD_DISCONNECT -> main.post { stop("CAR_DISCONNECT") }
            SessionControlServer.METHOD_CAR_TO_FOREGROUND,
            SessionControlServer.METHOD_INVOKE_APP,
            -> encoder?.requestKeyframe()
        }
    }

    private fun play(play: WfdPlay) {
        if (!active) return
        val granted = ProjectionService.takeProjection()
        if (granted == null) {
            event("PLAY received without a fresh screen-capture grant")
            return
        }
        try {
            val local = localAddress ?: return
            val target = WfdFormats.encodeTarget(play.mode, null, false)
            if (!ScreenEncoder.supports(target.width, target.height, target.fps)) {
                event("Encoder does not support ${target.width}x${target.height}p${target.fps}")
                stop("UNSUPPORTED_VIDEO_MODE")
                return
            }
            val audioRequested = play.audioCodec == WfdFormats.AAC_48K_STEREO && hasAudioPermission()
            val streamer = TsRtpStreamer(rtpSender(local, play), audio = audioRequested)
            videoWidth = target.width
            videoHeight = target.height
            encoder = ScreenEncoder(
                granted,
                target.width,
                target.height,
                target.fps,
                target.bitrate,
                onAccessUnit = { unit, pts, key -> streamer.onAccessUnit(unit, pts, key) },
                onError = { error -> main.post { if (active) stop("VIDEO_$error") } },
            ).also { it.start(context.resources.displayMetrics.densityDpi) }
            if (audioRequested) {
                audioCapture = AudioCapture(
                    granted,
                    onFrame = { frame, pts -> streamer.onAudioFrame(frame, pts) },
                    onError = { error -> event("Audio capture: $error") },
                ).also { it.start() }
            }
            status = "STREAMING ${target.width}x${target.height}p${target.fps}"
            event("Mirror PLAY started: ${target.width}x${target.height}p${target.fps}; audio=$audioRequested")
        } catch (error: Exception) {
            event("PLAY start failed: ${error.javaClass.simpleName}")
            stop("PLAY_START_FAILED")
        }
    }

    private fun rtpSender(local: Inet4Address, play: WfdPlay): (ByteArray) -> Unit {
        play.rtpTcp?.let { socket ->
            val output = socket.getOutputStream()
            return { bytes ->
                output.write(TsRtpStreamer.tcpFrame(bytes))
                output.flush()
            }
        }
        val socket = DatagramSocket(null).apply { reuseAddress = true }
        try {
            socket.bind(InetSocketAddress(local, WfdSource.RTP_SERVER_PORT))
        } catch (_: SocketException) {
            socket.bind(InetSocketAddress(local, 0))
        }
        datagrams = socket
        val target = InetSocketAddress(play.sink, play.rtpPort)
        return { bytes ->
            try {
                socket.send(DatagramPacket(bytes, bytes.size, target))
            } catch (error: Exception) {
                event("RTP send failed: ${error.javaClass.simpleName}")
            }
        }
    }

    private fun hasAudioPermission(): Boolean =
        context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    private fun onUibc(input: UibcEvent) {
        when (input) {
            is UibcEvent.Key -> {
                if (UibcMediaKeys.isMedia(input.keyCode)) {
                    handleWheelKey(input.action, input.keyCode, input.metaState)
                } else {
                    main.post { TouchInjectionService.instance?.key(input) }
                }
            }
            is UibcEvent.Touch -> {
                if (input.pointers.isEmpty()) return
                main.post {
                    val service = TouchInjectionService.instance
                    if (service == null) {
                        event("Touch unavailable: enable ICCOA Mirror vehicle touch in accessibility settings")
                        return@post
                    }
                    val metrics = android.util.DisplayMetrics()
                    @Suppress("DEPRECATION")
                    context.getSystemService(WindowManager::class.java)?.defaultDisplay?.getRealMetrics(metrics)
                    val width = videoWidth.takeIf { it > 0 } ?: input.width
                    val height = videoHeight.takeIf { it > 0 } ?: input.height
                    val mapped = input.pointers.mapNotNull { pointer ->
                        UibcMapper.map(pointer.x, pointer.y, width, height, metrics.widthPixels, metrics.heightPixels)
                            ?.let { point -> Triple(pointer.id, point.first, point.second) }
                    }
                    if (mapped.isNotEmpty()) service.touchMulti(input.action, mapped)
                }
            }
        }
    }

    private fun handleWheelKey(action: Int, keyCode: Int, metaState: Int) {
        if (!UibcMediaKeys.isMedia(keyCode)) return
        if (!WheelKeyDedupe.accept(action, keyCode, SystemClock.uptimeMillis())) return
        if (action != KeyEvent.ACTION_DOWN && action != KeyEvent.ACTION_UP) return
        main.post {
            val audio = context.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return@post
            val now = SystemClock.uptimeMillis()
            audio.dispatchMediaKeyEvent(KeyEvent(now, now, action, keyCode, 0, metaState))
        }
    }

    @Synchronized
    private fun stopStream(reason: String) {
        audioCapture?.close()
        audioCapture = null
        encoder?.close()
        encoder = null
        datagrams?.close()
        datagrams = null
        if (status.startsWith("STREAMING")) status = "STOPPED: $reason"
    }

    private fun closeListeners() {
        controlServer?.close()
        controlServer = null
        mediaServer?.close()
        mediaServer = null
        sensorServer?.close()
        sensorServer = null
        uibcServer?.close()
        uibcServer = null
        source?.close()
        source = null
        uibcKey?.fill(0)
        uibcKey = null
    }

    fun stop(reason: String) {
        active = false
        closeListeners()
        stopStream(reason)
        localAddress = null
        ProjectionService.stop(context)
        status = "IDLE"
        event("Mirror session stopped: $reason")
    }
}
