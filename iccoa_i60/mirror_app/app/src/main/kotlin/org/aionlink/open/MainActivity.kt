package org.aionlink.open

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.bluetooth.BluetoothDevice
import android.content.DialogInterface
import android.content.Intent
import android.content.pm.PackageManager
import android.media.projection.MediaProjectionConfig
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.InputType
import android.view.ViewGroup
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.aionlink.bluetooth.BluetoothDiscovery
import org.aionlink.bluetooth.BleNegotiator
import org.aionlink.bluetooth.BootstrapStage
import org.aionlink.iccoa.AddressDisclosure
import org.aionlink.iccoa.ClientInfo
import org.aionlink.iccoa.NetworkMode
import org.aionlink.wifi.AuthProbeStage
import org.aionlink.wifi.LocalP2p
import org.aionlink.wifi.NetworkStage
import org.aionlink.wifi.P2pConnector
import java.util.UUID

class MainActivity : Activity() {
    private companion object {
        const val REQUEST_CAPTURE = 4101
        const val REQUEST_PERMISSIONS = 4102
    }

    private val main = Handler(Looper.getMainLooper())
    private val discovery by lazy { BluetoothDiscovery(applicationContext) }
    private val bootstrap by lazy { BleNegotiator(applicationContext) }
    private val network by lazy { P2pConnector(applicationContext) }
    private val session by lazy { MirrorSession(applicationContext, ::log) }
    private lateinit var statusView: TextView
    private lateinit var logView: TextView
    private var pendingDevice: BluetoothDevice? = null
    private var pendingDeviceName: String? = null
    private var pendingPin: String? = null
    private var clientId: String = loadClientId()
    @Volatile private var connecting = false
    @Volatile private var authStarted = false
    private var destroyed = false
    private var lastNetworkStage: NetworkStage? = null
    private var lastBootstrapStage: BootstrapStage? = null
    private var lastAuthStage: AuthProbeStage? = null

    private val refreshRunnable = object : Runnable {
        override fun run() {
            refresh()
            if (!destroyed) main.postDelayed(this, 500)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val scroll = ScrollView(this)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(48, 32, 48, 32)
        }
        statusView = textView("ICCOA Mirror experimental. Find the car, enter its six-digit code, and allow screen capture.")
        layout.addView(statusView)
        layout.addView(textView("Phone-side connection only. No ADB, root, USB, dashboard, or head-unit installation."),
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = 24 })
        addButton(layout, "Find car") { findCar() }
        addButton(layout, "Select car") { showDevices() }
        addButton(layout, "Stop") { stopAll("USER_STOP") }
        addButton(layout, "Enable vehicle touch") {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }
        addButton(layout, "Wi-Fi settings") {
            startActivity(Intent(Settings.ACTION_WIFI_SETTINGS))
        }
        logView = textView("Log:")
        logView.setPadding(0, 32, 0, 0)
        layout.addView(logView)
        scroll.addView(layout)
        setContentView(scroll)
        network.onSessionAuthenticated = { local, key ->
            session.onAuthenticated(local, key)
            connecting = false
        }
        main.post(refreshRunnable)
    }

    private fun textView(value: String): TextView = TextView(this).apply {
        text = value
        textSize = 17f
        setPadding(0, 12, 0, 12)
    }

    private fun addButton(layout: LinearLayout, label: String, action: () -> Unit) {
        layout.addView(Button(this).apply {
            text = label
            setOnClickListener { action() }
        }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = 16
        })
    }

    private fun log(message: String) {
        main.post {
            if (destroyed) return@post
            statusView.text = message
            val lines = (logView.text.toString() + "\n" + message).lines().filter { it.isNotBlank() }
            logView.text = lines.takeLast(16).joinToString("\n")
        }
    }

    private fun loadClientId(): String {
        val preferences = getSharedPreferences("mirror_client", MODE_PRIVATE)
        return preferences.getString("id", null) ?: UUID.randomUUID().toString().replace("-", "").take(6).also {
            preferences.edit().putString("id", it).apply()
        }
    }

    private fun ensurePermissions(action: () -> Unit) {
        val required = linkedSetOf<String>()
        required += discovery.requiredPermissions()
        required += network.requiredPermissions()
        required += Manifest.permission.RECORD_AUDIO
        if (Build.VERSION.SDK_INT >= 33) required += Manifest.permission.POST_NOTIFICATIONS
        val missing = required.filter { checkSelfPermission(it) != PackageManager.PERMISSION_GRANTED }
        if (missing.isEmpty()) {
            action()
        } else {
            log("Grant nearby devices, location/Wi-Fi, microphone, and notification permissions")
            requestPermissions(missing.toTypedArray(), REQUEST_PERMISSIONS)
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQUEST_PERMISSIONS) {
            if (grantResults.all { it == PackageManager.PERMISSION_GRANTED }) log("Permissions granted")
            else log("Some permissions were denied; the connection was not started")
        }
    }

    private fun findCar() = ensurePermissions {
        log("Scanning for ICCOA Bluetooth LE advertisements")
        discovery.start(iccoaOnly = true) { error ->
            if (error != null) log("Scan failed: $error")
            else {
                log("Scan finished: ${discovery.devices.value.size} device(s)")
                showDevices()
            }
        }
    }

    private fun showDevices() {
        val devices = discovery.devices.value.filter { it.transport == "BLE" }
        if (devices.isEmpty()) {
            log("No car found yet; tap Find car first")
            return
        }
        val names = devices.map { device -> "${device.name} (${device.rssi ?: 0} dBm)" }.toTypedArray()
        AlertDialog.Builder(this)
            .setTitle("Select ICCOA car")
            .setItems(names) { _, which ->
                val selected = devices[which]
                pendingDevice = discovery.observedBleDevice(selected.id)
                pendingDeviceName = selected.name
                if (pendingDevice == null) log("The BLE device is no longer available; scan again")
                else askPin()
            }
            .show()
    }

    private fun askPin() {
        val input = EditText(this).apply {
            hint = "Six-digit car code"
            inputType = InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD
            maxLines = 1
        }
        val dialog = AlertDialog.Builder(this)
            .setTitle("ICCOA car code")
            .setMessage("Enter the code shown by the car. It is used only for this connection.")
            .setView(input)
            .setPositiveButton("Continue", null)
            .setNegativeButton("Cancel", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener {
                val pin = input.text.toString()
                if (!pin.matches(Regex("[0-9]{6}"))) {
                    input.error = "Enter exactly six digits"
                    return@setOnClickListener
                }
                pendingPin = pin
                dialog.dismiss()
                requestCapture()
            }
        }
        dialog.show()
    }

    private fun captureIntent(manager: MediaProjectionManager): Intent =
        if (Build.VERSION.SDK_INT >= 34) {
            manager.createScreenCaptureIntent(MediaProjectionConfig.createConfigForDefaultDisplay())
        } else {
            manager.createScreenCaptureIntent()
        }

    private fun requestCapture() {
        val manager = getSystemService(MediaProjectionManager::class.java)
        if (manager == null) {
            log("Screen capture is unavailable on this phone")
            return
        }
        try {
            startActivityForResult(captureIntent(manager), REQUEST_CAPTURE)
        } catch (error: Exception) {
            log("Could not open screen capture: ${error.javaClass.simpleName}")
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQUEST_CAPTURE) return
        if (resultCode != RESULT_OK || data == null) {
            clearPending()
            log("Screen capture was declined; no car connection was made")
            return
        }
        ProjectionService.start(this, resultCode, data)
        startNetwork()
    }

    private fun startNetwork() {
        val device = pendingDevice ?: return
        if (pendingPin == null) return
        if (!network.hasPermissions()) {
            log("Wi-Fi permissions are missing")
            return
        }
        connecting = true
        authStarted = false
        log("Preparing Wi-Fi Direct for ${pendingDeviceName ?: "the selected car"}")
        network.prepare { local -> beginNetwork(device, local) }
    }

    private fun beginNetwork(device: BluetoothDevice, local: LocalP2p) {
        if (!connecting) return
        when (local.platformAddress.disclosure) {
            AddressDisclosure.UNAVAILABLE -> failConnection("Android did not provide usable local Wi-Fi Direct metadata")
            AddressDisclosure.ANDROID_ANONYMIZED -> confirmAnonymousMetadata(local)
            AddressDisclosure.AVAILABLE -> beginBle(device, local, consentToAnonymized = false)
        }
    }

    private fun confirmAnonymousMetadata(local: LocalP2p) {
        AlertDialog.Builder(this)
            .setTitle("Anonymized local metadata")
            .setMessage("Android returned an anonymized Wi-Fi Direct address. Allow this experimental anonymous metadata for the ICCOA exchange?")
            .setPositiveButton("Allow") { _, _ ->
                val device = pendingDevice
                if (device != null) beginBle(device, local, consentToAnonymized = true)
            }
            .setNegativeButton("Cancel") { _, _ -> failConnection("Anonymous metadata was not accepted") }
            .show()
    }

    private fun beginBle(device: BluetoothDevice, local: LocalP2p, consentToAnonymized: Boolean) {
        val pin = pendingPin ?: return
        try {
            val hello = ClientInfo(
                clientId,
                Build.MODEL,
                pin,
                local.platformAddress,
                local.supports5Ghz,
                consentToAnonymized,
            )
            log("Exchanging BLE ClientInfo; the code is not logged")
            bootstrap.start(device, hello) { info ->
                log("BLE ServerInfo received; joining ${info.mode}")
                network.connect(info)
            }
        } catch (error: IllegalArgumentException) {
            failConnection("Invalid local ClientInfo: ${error.message ?: "invalid data"}")
        }
    }

    private fun refresh() {
        val networkState = network.state.value
        if (networkState.stage != lastNetworkStage) {
            lastNetworkStage = networkState.stage
            log("Network: ${networkState.stage} — ${networkState.message}")
        }
        val bootstrapState = bootstrap.state.value
        if (bootstrapState.stage != lastBootstrapStage) {
            lastBootstrapStage = bootstrapState.stage
            if (bootstrapState.stage in setOf(BootstrapStage.ERROR, BootstrapStage.CANCELLED)) {
                log("BLE: ${bootstrapState.message}")
            }
        }
        val authState = network.authExchange.value
        if (authState.stage != lastAuthStage) {
            lastAuthStage = authState.stage
            log("AUTH: ${authState.stage} ${authState.detail}")
        }
        if (connecting && networkState.stage == NetworkStage.CONNECTED && networkState.mode == NetworkMode.P2P && !authStarted) {
            val pin = pendingPin
            if (pin != null) {
                authStarted = true
                pendingPin = null
                log("Wi-Fi Direct connected; requesting ICCOA AUTH")
                network.startAuthExchange(
                    pin.toByteArray(Charsets.US_ASCII),
                    clientId.toByteArray(Charsets.US_ASCII),
                    Build.MODEL,
                )
            }
        }
        if (connecting && networkState.stage == NetworkStage.CONNECTED && networkState.mode != NetworkMode.P2P) {
            failConnection("This minimal client currently requires Wi-Fi Direct (P2P), not access-point mode")
        }
        if (connecting && networkState.stage in setOf(NetworkStage.ERROR, NetworkStage.CANCELLED)) {
            failConnection(networkState.message)
        }
        if (connecting && bootstrapState.stage in setOf(BootstrapStage.ERROR, BootstrapStage.CANCELLED)) {
            failConnection(bootstrapState.message)
        }
        if (connecting && authState.stage in setOf(AuthProbeStage.UNAVAILABLE, AuthProbeStage.CANCELLED)) {
            failConnection(authState.detail)
        }
        if (connecting && authState.stage == AuthProbeStage.FINISHED && !session.isActive &&
            !authState.detail.contains("VERIFIED_PROOF_AND_SIGNATURE")) {
            failConnection(authState.detail)
        }
        if (session.isActive) statusView.text = session.status
    }

    private fun clearPending() {
        pendingDevice = null
        pendingDeviceName = null
        pendingPin = null
        connecting = false
        authStarted = false
    }

    private fun failConnection(reason: String) {
        if (!connecting && !session.isActive) return
        clearPending()
        discovery.stop()
        bootstrap.cancel()
        network.stop(reason)
        session.stop(reason)
        ProjectionService.stop(this)
        log("Connection failed: $reason")
    }

    private fun stopAll(reason: String) {
        clearPending()
        discovery.stop()
        bootstrap.cancel()
        network.stop(reason)
        session.stop(reason)
        ProjectionService.stop(this)
        log("Stopped: $reason")
    }

    override fun onDestroy() {
        destroyed = true
        main.removeCallbacks(refreshRunnable)
        discovery.stop()
        bootstrap.cancel()
        network.stop("ACTIVITY_CLOSED")
        session.stop("ACTIVITY_CLOSED")
        ProjectionService.stop(this)
        super.onDestroy()
    }
}
