package org.zshare.app

import android.Manifest
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothManager
import android.provider.Settings
import android.app.Activity
import android.content.pm.PackageManager
import android.net.wifi.WifiManager
import android.net.wifi.SoftApConfiguration
import android.os.Build
import android.os.Handler
import android.os.Looper
import org.json.JSONObject
import android.app.AlertDialog
import android.os.Bundle
import android.content.Intent
import android.net.Uri
import android.widget.ImageView
import android.widget.FrameLayout
import android.view.WindowInsets
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.provider.OpenableColumns
import java.util.concurrent.Executors
import android.os.SystemClock
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import android.graphics.Bitmap

class MainActivity : Activity() {
    private val history by lazy { TransferHistory(this) }
    private val storageWorker = Executors.newSingleThreadExecutor()
    private var loadingStorage = false
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var dashboard: WebView
    private var dashboardReady = false
    private var message = "Ready to connect."
    private var transferring = false
    private var paired: DirectPeer? = null
    @Volatile private var pairing: DirectPairing? = null
    private var selected = emptyList<Uri>()
    @Volatile private var stopBatch = false
    private var busy = false
    private var connectionDialog: AlertDialog? = null
    private var hotspot: WifiManager.LocalOnlyHotspotReservation? = null
    private var startingHotspot = false
    private var pendingPcQr: String? = null
    private var retryHotspot = false
    private companion object {
        const val SCAN_PC_QR = 31
    }

    @Suppress("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = 0xff0b0e18.toInt()
        window.navigationBarColor = 0xff0b0e18.toInt()
        window.setDecorFitsSystemWindows(false)
        dashboard = WebView(this).apply {
            setBackgroundColor(0xff0b0e18.toInt())
            settings.javaScriptEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.blockNetworkLoads = true
            addJavascriptInterface(DashboardActions(), "ZShare")
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest) = true
                override fun onPageFinished(view: WebView, url: String) {
                    dashboardReady = true
                    updateDashboard()
                    updateConnections()
                    refreshStorage()
                }
            }
        }
        setContentView(FrameLayout(this).apply {
            setBackgroundColor(0xff0b0e18.toInt())
            addView(dashboard)
            setOnApplyWindowInsetsListener { view, insets ->
                val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout())
                view.setPadding(bars.left, bars.top, bars.right, bars.bottom)
                insets
            }
        })
        val html = assets.open("dashboard.html").bufferedReader().use { it.readText() }
        dashboard.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null)
    }

    private fun updateDashboard(text: String = message) {
        message = text
        if (!dashboardReady || isDestroyed || isFinishing) return
        dashboard.evaluateJavascript(
            "window.renderDashboard(${JSONObject.quote(message)}, ${paired != null}, ${busy || startingHotspot}, $transferring)", null)
    }

    override fun onResume() {
        super.onResume()
        if (dashboardReady) updateConnections()
    }

    private fun updateConnections(): Boolean {
        val wifi = applicationContext.getSystemService(WifiManager::class.java)?.isWifiEnabled == true
        val adapter = getSystemService(BluetoothManager::class.java)?.adapter
        val bluetooth = if (adapter == null) "Unavailable" else runCatching {
            if (adapter.isEnabled) "On" else "Off"
        }.getOrDefault("Permission needed")
        if (dashboardReady && !isDestroyed) dashboard.evaluateJavascript(
            "window.showConnections($wifi, ${JSONObject.quote(bluetooth)})", null)
        return wifi
    }

    private fun showWifiPanel() {
        runCatching { startActivityForResult(Intent(Settings.Panel.ACTION_WIFI), 41) }
            .onFailure {
                retryHotspot = false
                pendingPcQr = null
                updateDashboard("Open Android Wi-Fi settings to enable Wi-Fi.")
            }
    }

    private fun enableBluetooth() {
        if (Build.VERSION.SDK_INT >= 31 &&
            checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.BLUETOOTH_CONNECT), 43)
            return
        }
        val adapter = getSystemService(BluetoothManager::class.java)?.adapter ?: return
        runCatching {
            if (!adapter.isEnabled) startActivityForResult(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE), 42)
            else updateConnections()
        }.onFailure { updateDashboard("Bluetooth controls are unavailable.") }
    }

    private fun storagePermissions(): Array<String> =
        if (Build.VERSION.SDK_INT >= 34) arrayOf(Manifest.permission.READ_MEDIA_IMAGES,
            Manifest.permission.READ_MEDIA_VIDEO, Manifest.permission.READ_MEDIA_AUDIO,
            Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED)
        else if (Build.VERSION.SDK_INT >= 33) arrayOf(Manifest.permission.READ_MEDIA_IMAGES,
            Manifest.permission.READ_MEDIA_VIDEO, Manifest.permission.READ_MEDIA_AUDIO)
        else arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)

    private fun refreshStorage() {
        if (loadingStorage) return
        loadingStorage = true
        storageWorker.execute {
            val result = runCatching { DeviceStorage.snapshot(this) }
            runOnUiThread {
                loadingStorage = false
                if (!dashboardReady || isDestroyed || isFinishing) return@runOnUiThread
                val script = result.fold(
                    { "window.showStorage($it)" },
                    { "window.showStorageError()" })
                dashboard.evaluateJavascript(script, null)
            }
        }
    }

    private inner class DashboardActions {
        @JavascriptInterface
        fun action(action: String) {
            runOnUiThread {
                if (isDestroyed || isFinishing) return@runOnUiThread
                if (action == "stop" && transferring) {
                    stopBatch = true
                    updateDashboard("Stopping after the current file…")
                }
                when (action) {
                    "wifi" -> { showWifiPanel(); return@runOnUiThread }
                    "bluetooth" -> { enableBluetooth(); return@runOnUiThread }
                    "storage" -> { refreshStorage(); return@runOnUiThread }
                    "media" -> {
                        requestPermissions(storagePermissions(), 44)
                        return@runOnUiThread
                    }
                }
                if (busy || startingHotspot) return@runOnUiThread
                when (action) {
                    "connect" -> if (paired == null) startDirectLink()
                    "scan" -> if (paired == null) scanPcQr()
                    "disconnect" -> {
                        hotspot?.close()
                        hotspot = null
                        paired?.wifi?.close()
                        paired = null
                        updateDashboard("Disconnected")
                    }
                    "send" -> if (paired != null) chooseFiles()
                    "receive" -> if (paired != null) startTransfer(true)
                    "history" -> showHistory()
                }
            }
        }
    }

    private fun scanPcQr() {
        hotspot?.close()
        hotspot = null
        startActivityForResult(Intent(this, LiveQrActivity::class.java), SCAN_PC_QR)
    }

    private fun chooseFiles() {
        try {
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "*/*"
                putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
            }, 10)
        } catch (_: android.content.ActivityNotFoundException) {
            updateDashboard("No file picker is available.")
        }
    }

    private fun showHistory() {
        val entries = history.recent()
        AlertDialog.Builder(this).setTitle("Recent transfers")
            .setItems(entries.ifEmpty { listOf("No completed transfers yet.") }.toTypedArray(), null)
            .setPositiveButton("Close", null).show()
    }

    private fun startDirectLink() {
        if (!updateConnections()) {
            retryHotspot = true
            updateDashboard("Wi-Fi is off. Turn it on to start Direct Link.")
            showWifiPanel()
            return
        }
        hotspot?.let { showDirectQr(it); return }
        if (startingHotspot) return
        val permission = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.NEARBY_WIFI_DEVICES
                         else Manifest.permission.ACCESS_FINE_LOCATION
        if (checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(permission), 21)
            return
        }
        startingHotspot = true
        updateDashboard("Starting Direct Link…")
        val manager = applicationContext.getSystemService(WifiManager::class.java)
        try {
            manager.startLocalOnlyHotspot(object : WifiManager.LocalOnlyHotspotCallback() {
                override fun onStarted(session: WifiManager.LocalOnlyHotspotReservation) {
                    startingHotspot = false
                    if (isDestroyed || isFinishing) {
                        session.close()
                        return
                    }
                    hotspot = session
                    showDirectQr(session)
                }
                override fun onStopped() {
                    hotspot = null
                    paired = null
                    pairing?.close()
                    if (!isDestroyed) updateDashboard("Direct Link stopped")
                }
                override fun onFailed(reason: Int) {
                    startingHotspot = false
                    if (!isDestroyed) updateDashboard("Could not start Direct Link (code $reason). Use Scan PC QR on the same Wi-Fi, or stop any other hotspot and retry.")
                }
            }, Handler(Looper.getMainLooper()))
        } catch (error: RuntimeException) {
            startingHotspot = false
            updateDashboard("Could not start Direct Link: ${error.message}")
        }
    }

    @Suppress("DEPRECATION")
    private fun showDirectQr(session: WifiManager.LocalOnlyHotspotReservation) {
        runJob {
            val config = session.softApConfiguration
            val security = when (config.securityType) {
                SoftApConfiguration.SECURITY_TYPE_WPA2_PSK,
                SoftApConfiguration.SECURITY_TYPE_WPA3_SAE_TRANSITION -> "wpa2"
                SoftApConfiguration.SECURITY_TYPE_WPA3_SAE -> "wpa3"
                else -> error("This hotspot security mode is unsupported")
            }
            val name = requireNotNull(config.ssid)
            DirectPairing().use { server ->
                pairing = server
                try {
                    val payload = "zshare:direct:v2:" + JSONObject()
                        .put("ssid", name).put("password", requireNotNull(config.passphrase))
                        .put("security", security).put("bundle", PairingBundle.export())
                        .put("hosts", org.json.JSONArray(DirectPairing.addresses()))
                        .put("port", server.port).put("token", server.token).toString()
                    val matrix = QRCodeWriter().encode(payload, BarcodeFormat.QR_CODE, 800, 800)
                    val pixels = IntArray(matrix.width * matrix.height) { pixel ->
                        if (matrix[pixel % matrix.width, pixel / matrix.width]) 0xff000000.toInt() else -1
                    }
                    val bitmap = Bitmap.createBitmap(pixels, matrix.width, matrix.height, Bitmap.Config.ARGB_8888)
                    runOnUiThread {
                        if (!isFinishing && !isDestroyed && hotspot === session) {
                            val image = ImageView(this).apply {
                                setImageBitmap(bitmap)
                                adjustViewBounds = true
                            }
                            connectionDialog = AlertDialog.Builder(this).setTitle("Connect to PC")
                                .setMessage("Scan this QR from ZShare on your PC.")
                                .setView(image).setNegativeButton("Cancel") { _, _ -> server.close() }
                                .setOnCancelListener { server.close() }.show()
                        }
                    }
                    val peer = ReceiverAdvertisement(this, server.port,
                        PairingPayload.encode(DeviceIdentity.fingerprint()).takeLast(16), "ZShare-Pair-").use {
                        server.awaitPeer()
                    }
                    runOnUiThread {
                        if (hotspot === session && !isFinishing && !isDestroyed) paired = peer
                    }
                } finally {
                    pairing = null
                    runOnUiThread { connectionDialog?.dismiss(); connectionDialog = null }
                }
            }
            "Connected to PC"
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>,
                                            grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 43) {
            updateConnections()
            if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) enableBluetooth()
        }
        if (requestCode == 44) refreshStorage()
        if (requestCode == 22) {
            val payload = pendingPcQr
            pendingPcQr = null
            if (payload != null && grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) connectPcQr(payload)
            else updateDashboard("Wi-Fi permission is needed to join the PC hotspot.")
        }
        if (requestCode == 21) {
            if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) startDirectLink()
            else updateDashboard("Wi-Fi permission is required for Direct Link.")
        }
    }

    private fun startTransfer(receive: Boolean) {
        if (busy) return
        val device = paired
        if (device == null) {
            updateDashboard("Tap Connect to PC first.")
            return
        }
        val sources = selected
        if (!receive && sources.isEmpty()) {
            updateDashboard("Select at least one file.")
            return
        }
        val endpoint = device.host
        val p = 8765
        val peer = device.bundle
        val fp = device.fingerprint
        stopBatch = false
        transferring = true
        runJob {
            if (receive) runOnUiThread { updateDashboard("Ready to receive. Send files from your PC.") }
            var count = if (receive) 1 else sources.size
            var completed = 0
            var fileSize = 0L
            var lastUpdate = 0L
            var lastBytes = 0L
            var rate = 0.0
            fun begin(bytes: Long) {
                fileSize = bytes
                lastBytes = 0
                lastUpdate = SystemClock.elapsedRealtime()
                rate = 0.0
                runOnUiThread { showTransfer(0, bytes, 0.0, true) }
            }
            val progress: (Long) -> Unit = { bytes ->
                val now = SystemClock.elapsedRealtime()
                val elapsed = now - lastUpdate
                if (elapsed >= 200 || bytes == fileSize) {
                    if (elapsed > 0) {
                        val sample = (bytes - lastBytes) * 1000.0 / elapsed
                        rate = if (rate == 0.0) sample else rate * 0.65 + sample * 0.35
                    }
                    lastUpdate = now
                    lastBytes = bytes
                    val speed = rate
                    val total = fileSize
                    val message = "File ${completed + 1}/$count"
                    runOnUiThread {
                        updateDashboard(message)
                        showTransfer(bytes, total, speed, false)
                    }
                }
            }
            try {
                if (receive) {
                    ReceiveBridge(this).receiveBatch(device.route?.localAddress ?: "0.0.0.0", p, peer, fp, { stopBatch }, {
                        history.record(it, "Received")
                        completed++
                        val message = "Saved $completed/$count to Downloads/ZShare"
                        runOnUiThread { updateDashboard(message) }
                    }, { name, bytes ->
                        approveOffer(name, bytes).also { if (it) begin(bytes) }
                    }, progress, onBatchSize = { count = it })
                    "Saved $completed/$count to Downloads/ZShare"
                } else {
                    val bridge = TransferBridge(this)
                    for (source in sources) {
                        if (stopBatch) return@runJob "Stopped. Sent $completed/$count."
                        val name = contentResolver.query(source, arrayOf(OpenableColumns.DISPLAY_NAME),
                            null, null, null)?.use {
                            if (it.moveToFirst()) it.getString(0) else null
                        } ?: "file.bin"
                        if (!bridge.send(source, name, Endpoint(endpoint, endpoint, p), peer, fp, progress, more = count - completed - 1,
                            network = device.route?.network, onPrepared = ::begin))
                            return@runJob "Sent $completed/$count. File rejected or incomplete."
                        history.record(name, "Sent")
                        completed++
                    }
                    "Sent $completed/$count"
                }
            } catch (error: Exception) {
                "Completed $completed/$count. Stopped: ${error.message ?: error.javaClass.simpleName}"
            }
        }
    }

    private fun showTransfer(bytes: Long, total: Long, speed: Double, reset: Boolean) {
        if (!dashboardReady || isDestroyed || isFinishing) return
        dashboard.evaluateJavascript("window.showTransfer($bytes,$total,$speed,$reset)", null)
    }

    private fun approveOffer(name: String, size: Long): Boolean {
        val answer = java.util.concurrent.CompletableFuture<Boolean>()
        runOnUiThread {
            if (isFinishing || isDestroyed || answer.isDone) answer.complete(false)
            else {
                val dialog = AlertDialog.Builder(this).setTitle("Accept incoming file?")
                    .setMessage("$name ($size bytes)")
                    .setPositiveButton("Accept") { _, _ -> answer.complete(true) }
                    .setNegativeButton("Reject") { _, _ -> answer.complete(false) }
                    .setOnCancelListener { answer.complete(false) }.show()
                answer.whenComplete { _, _ -> runOnUiThread { dialog.dismiss() } }
            }
        }
        try {
            return answer.get(20, java.util.concurrent.TimeUnit.SECONDS)
        } finally {
            answer.complete(false)
        }
    }

    private fun runJob(action: () -> String) {
        if (busy) return
        busy = true
        updateDashboard("Working…")
        worker.execute {
            val result = runCatching(action).getOrElse { "Failed: ${it.message ?: it.javaClass.simpleName}" }
            runOnUiThread { if (!isDestroyed && !isFinishing) { busy = false; transferring = false; updateDashboard(result) } }
        }
    }
    private fun connectPcQr(payload: String) {
        if (PcPairing.isDirectCode(payload)) {
            if (!updateConnections()) {
                pendingPcQr = payload
                updateDashboard("Turn on Wi-Fi to join the PC hotspot.")
                showWifiPanel()
                return
            }
            val required = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.NEARBY_WIFI_DEVICES
                           else Manifest.permission.ACCESS_FINE_LOCATION
            if (checkSelfPermission(required) != PackageManager.PERMISSION_GRANTED) {
                pendingPcQr = payload
                requestPermissions(arrayOf(required), 22)
                return
            }
        }
        runJob {
            if (PcPairing.isDirectCode(payload)) runOnUiThread { updateDashboard("Approve the PC hotspot connection in Android.") }
            val peer = PcPairing.connect(this, payload)
            runOnUiThread {
                if (!isDestroyed && !isFinishing) paired = peer else peer.wifi?.close()
            }
            "Connected to PC"
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode,resultCode,data)
        if (requestCode == 41 || requestCode == 42) {
            val wifi = updateConnections()
            if (requestCode == 41) {
                val payload = pendingPcQr
                pendingPcQr = null
                val startHotspot = retryHotspot
                retryHotspot = false
                if (wifi && payload != null) connectPcQr(payload)
                else if (wifi && startHotspot) startDirectLink()
                else if (wifi) updateDashboard("Wi-Fi is on. Ready to connect.")
            }
            return
        }
        if (requestCode == SCAN_PC_QR) {
            val payload = if (resultCode == RESULT_OK) data?.getStringExtra(LiveQrActivity.EXTRA_QR) else null
            if (payload != null) connectPcQr(payload)
            return
        }
        if (requestCode == 10 && resultCode == RESULT_OK) {
            val clip = data?.clipData
            if (clip != null && clip.itemCount > 100) {
                selected = emptyList()
                updateDashboard("Select at most 100 files per batch.")
                return
            }
            selected = if (clip == null) listOfNotNull(data?.data)
                       else (0 until clip.itemCount).mapNotNull { clip.getItemAt(it).uri }.distinct()
            if (selected.isNotEmpty()) startTransfer(false)
        }
    }
    override fun onDestroy() {
        stopBatch = true
        hotspot?.close()
        hotspot = null
        pairing?.close()
        connectionDialog?.dismiss()
        paired?.wifi?.close()
        worker.shutdownNow()
        storageWorker.shutdownNow()
        dashboardReady = false
        dashboard.removeJavascriptInterface("ZShare")
        dashboard.destroy()
        super.onDestroy()
    }
}
