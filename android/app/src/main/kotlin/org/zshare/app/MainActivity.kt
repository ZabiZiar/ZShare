package org.zshare.app

import android.Manifest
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
import android.widget.*
import android.provider.OpenableColumns
import java.util.concurrent.Executors
import android.os.SystemClock
import com.google.zxing.BarcodeFormat
import com.google.zxing.qrcode.QRCodeWriter
import com.journeyapps.barcodescanner.BarcodeEncoder
import com.google.zxing.integration.android.IntentIntegrator

class MainActivity : Activity() {
    private val history by lazy { TransferHistory(this) }
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var status: TextView
    private lateinit var host: EditText
    private lateinit var port: EditText
    private lateinit var bundle: EditText
    private lateinit var fingerprint: EditText
    private var selected = emptyList<Uri>()
    @Volatile private var stopBatch = false
    private var busy = false
    private var picker: AlertDialog? = null
    private var hotspot: WifiManager.LocalOnlyHotspotReservation? = null
    private var startingHotspot = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24,24,24,24)
        }
        fun label(value: String) = TextView(this).apply { text = value }
        fun field(hintText: String, initial: String = "") = EditText(this).apply {
            hint = hintText
            setText(initial)
            layout.addView(this)
        }
        fun button(value: String, action: () -> Unit) {
            layout.addView(Button(this).apply { text = value; setOnClickListener { action() } })
        }
        layout.addView(label("ZShare • Functional alpha").apply { textSize = 28f })
        layout.addView(label("Verify the peer fingerprint independently before transferring."))
        host = field("Peer IP (send only)")
        port = field("Port", "8765")
        bundle = field("Peer public certificate bundle")
        fingerprint = field("Verified peer SHA-256 fingerprint")
        status = label("Ready")
        button("Show my public identity") {
            runJob {
                val publicBundle = PairingBundle.export()
                val code = PairingPayload.encode(DeviceIdentity.fingerprint())
                runOnUiThread {
                    if (!isFinishing && !isDestroyed) {
                        val content = EditText(this).apply { setText(code + "\n" + publicBundle); isFocusable = false; setTextIsSelectable(true) }
                        AlertDialog.Builder(this).setTitle("Public identity").setView(content).setPositiveButton("Close", null).show()
                    }
                }
                "Identity ready"
            }
        }
        button("Show my pairing QR") {
            runJob {
                val bundleText = PairingBundle.export()
                val code = QRCodeWriter().encode(bundleText, BarcodeFormat.QR_CODE, 600, 600)
                val bitmap = BarcodeEncoder().createBitmap(code)
                val pin = PairingPayload.encode(DeviceIdentity.fingerprint())
                runOnUiThread {
                    if (!isFinishing && !isDestroyed) {
                        val image = ImageView(this).apply {
                            setImageBitmap(bitmap)
                            adjustViewBounds = true
                        }
                        AlertDialog.Builder(this).setTitle("My public certificate")
                            .setMessage(pin).setView(image).setPositiveButton("Close", null).show()
                    }
                }
                "Identity ready"
            }
        }
        button("Direct Link • show connection QR") { if (!busy) startDirectLink() }
        button("Stop Direct Link") {
            if (!busy) {
                hotspot?.close()
                hotspot = null
                status.text = "Direct Link stopped"
            }
        }
        button("Scan peer QR") {
            if (!busy) runCatching { IntentIntegrator(this)
                .setDesiredBarcodeFormats(listOf(IntentIntegrator.QR_CODE))
                .setPrompt("Scan the peer's ZShare certificate")
                .setBeepEnabled(false).setBarcodeImageEnabled(false).initiateScan()
            }.onFailure { status.text = "Cannot open camera: ${it.message}" }
        }
        button("Find nearby receiver") { if (!busy) findReceiver() }
        button("Select files") {
            if (!busy) startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "*/*"
                putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
            }, 10)
        }
        button("Send selected files") { startTransfer(false) }
        button("Receive files") {
            if (!busy) {
                val count = NumberPicker(this).apply { minValue = 1; maxValue = 100 }
                AlertDialog.Builder(this).setTitle("How many files will you receive?")
                    .setView(count).setNegativeButton("Cancel", null)
                    .setPositiveButton("Listen") { _, _ -> startTransfer(true, count.value) }.show()
            }
        }
        button("Stop after current file") {
            if (busy) {
                stopBatch = true
                status.text = "Stopping after the current file…"
            }
        }
        button("Recent transfers") {
            val entries = history.recent()
            AlertDialog.Builder(this).setTitle("Recent transfers")
                .setItems(entries.ifEmpty { listOf("No completed transfers yet.") }.toTypedArray(), null)
                .setPositiveButton("Close", null).show()
        }
        layout.addView(status)
        setContentView(ScrollView(this).apply { addView(layout) })
    }

    private fun startDirectLink() {
        hotspot?.let { showDirectQr(it); return }
        if (startingHotspot) return
        val permission = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.NEARBY_WIFI_DEVICES
                         else Manifest.permission.ACCESS_FINE_LOCATION
        if (checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(permission), 21)
            return
        }
        startingHotspot = true
        status.text = "Starting Direct Link…"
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
                    if (!isDestroyed) status.text = "Direct Link stopped"
                }
                override fun onFailed(reason: Int) {
                    startingHotspot = false
                    if (!isDestroyed) status.text = "Could not start Direct Link (code $reason). Turn on Wi-Fi and stop any other hotspot."
                }
            }, Handler(Looper.getMainLooper()))
        } catch (error: RuntimeException) {
            startingHotspot = false
            status.text = "Could not start Direct Link: ${error.message}"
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
            val payload = "zshare:direct:v1:" + JSONObject()
                .put("ssid", name).put("password", requireNotNull(config.passphrase))
                .put("security", security).put("bundle", PairingBundle.export()).toString()
            val matrix = QRCodeWriter().encode(payload, BarcodeFormat.QR_CODE, 700, 700)
            val bitmap = BarcodeEncoder().createBitmap(matrix)
            runOnUiThread {
                if (!isFinishing && !isDestroyed && hotspot === session) {
                    val image = ImageView(this).apply {
                        setImageBitmap(bitmap)
                        adjustViewBounds = true
                    }
                    AlertDialog.Builder(this).setTitle("Direct Link")
                        .setMessage("Scan with Direct Link on your PC. Keep this QR private.")
                        .setView(image).setPositiveButton("Close", null).show()
                }
            }
            "Direct Link is on"
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>,
                                            grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 21) {
            if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) startDirectLink()
            else status.text = "Wi-Fi permission is required for Direct Link."
        }
    }

    private fun findReceiver() {
        val names = ArrayAdapter<String>(this, android.R.layout.simple_list_item_1)
        val services = mutableMapOf<String, android.net.nsd.NsdServiceInfo>()
        val dialog = AlertDialog.Builder(this)
            .setTitle("Nearby receivers")
            .setAdapter(names) { _, index ->
                val service = names.getItem(index)?.let(services::get) ?: return@setAdapter
                PeerResolver(this).resolve(service) { result ->
                    runOnUiThread {
                        if (!isDestroyed && !isFinishing) {
                            result.onSuccess {
                                host.setText(it.host)
                                port.setText(it.port.toString())
                            }.onFailure { status.text = "Cannot resolve receiver. Enter its IP manually." }
                        }
                    }
                }
            }
            .setNegativeButton("Close", null).create()
        val discovery = Discovery(this, { service ->
            runOnUiThread {
                if (dialog.isShowing && services.put(service.serviceName, service) == null)
                    names.add(service.serviceName)
            }
        }, { runOnUiThread {
            if (dialog.isShowing) {
                dialog.dismiss()
                status.text = "Discovery unavailable. Enter the IP manually."
            }
        } }, { name -> runOnUiThread {
            services.remove(name)
            names.remove(name)
        } })
        dialog.setOnDismissListener {
            runCatching { discovery.stop() }
            picker = null
        }
        picker = dialog
        dialog.show()
        runCatching { discovery.start() }.onFailure {
            dialog.dismiss()
            status.text = "Discovery unavailable. Enter the IP manually."
        }
    }

    private fun startTransfer(receive: Boolean, receiveCount: Int = 1) {
        if (busy) return
        val endpoint = host.text.toString().trim()
        val p = port.text.toString().toIntOrNull()
        val peer = bundle.text.toString()
        val fp = runCatching {
            val raw = fingerprint.text.toString().trim()
            PairingPayload.parse(if (raw.startsWith("zshare:")) raw else "zshare:pair:v1:" + raw)
        }.getOrNull()
        val sources = selected
        if (p == null || p !in 1..65535 || fp == null || peer.isBlank() ||
            (!receive && (endpoint.isBlank() || sources.isEmpty()))) {
            status.text = "Complete peer details and select a file before sending."
            return
        }
        stopBatch = false
        val count = if (receive) receiveCount else sources.size
        runJob {
            var completed = 0
            var lastUpdate = 0L
            val progress: (Long) -> Unit = { bytes ->
                val now = SystemClock.elapsedRealtime()
                if (now - lastUpdate >= 200) {
                    lastUpdate = now
                    val message = "File ${completed + 1}/$count • ${bytes / 1024} KiB"
                    runOnUiThread { status.text = message }
                }
            }
            try {
                if (receive) {
                    ReceiveBridge(this).receiveBatch("0.0.0.0", p, peer, fp, count, { stopBatch }, {
                        history.record(it, "Received")
                        completed++
                        val message = "Saved $completed/$count to Downloads/ZShare"
                        runOnUiThread { status.text = message }
                    }, ::approveOffer, progress)
                    "Saved $completed/$count to Downloads/ZShare"
                } else {
                    val bridge = TransferBridge(this)
                    for (source in sources) {
                        if (stopBatch) return@runJob "Stopped. Sent $completed/$count."
                        val name = contentResolver.query(source, arrayOf(OpenableColumns.DISPLAY_NAME),
                            null, null, null)?.use {
                            if (it.moveToFirst()) it.getString(0) else null
                        } ?: "file.bin"
                        if (!bridge.send(source, name, Endpoint(endpoint, endpoint, p), peer, fp, progress))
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
        status.text = "Working…"
        worker.execute {
            val result = runCatching(action).getOrElse { "Failed: ${it.message ?: it.javaClass.simpleName}" }
            runOnUiThread { busy = false; status.text = result }
        }
    }
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode,resultCode,data)
        val scanned = IntentIntegrator.parseActivityResult(requestCode, resultCode, data)
        if (scanned != null) {
            scanned.contents?.let {
                runCatching { PairingBundle.fingerprint(it) }.onSuccess { scannedPin ->
                    AlertDialog.Builder(this).setTitle("Pair with this computer?")
                        .setMessage("Only approve if you just scanned the QR shown in ZShare on your PC.")
                        .setNegativeButton("Cancel", null)
                        .setPositiveButton("Pair") { _, _ ->
                            bundle.setText(it)
                            fingerprint.setText(PairingPayload.encode(scannedPin))
                            status.text = "Peer certificate verified by QR"
                        }.show()
                }.onFailure { status.text = "Scan the peer’s public certificate QR." }
            }
            return
        }
        if (requestCode == 10 && resultCode == RESULT_OK) {
            val clip = data?.clipData
            if (clip != null && clip.itemCount > 100) {
                selected = emptyList()
                status.text = "Select at most 100 files per batch."
                return
            }
            selected = if (clip == null) listOfNotNull(data?.data)
                       else (0 until clip.itemCount).mapNotNull { clip.getItemAt(it).uri }.distinct()
            status.text = "${selected.size} file(s) selected"
        }
    }
    override fun onDestroy() {
        stopBatch = true
        hotspot?.close()
        hotspot = null
        picker?.dismiss()
        worker.shutdownNow()
        super.onDestroy()
    }
}
