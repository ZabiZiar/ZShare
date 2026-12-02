package org.zshare.app

import android.app.Activity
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
    private val worker = Executors.newSingleThreadExecutor()
    private lateinit var status: TextView
    private lateinit var host: EditText
    private lateinit var port: EditText
    private lateinit var bundle: EditText
    private lateinit var fingerprint: EditText
    private var selected: Uri? = null
    private var busy = false
    private var picker: AlertDialog? = null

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
        button("Scan peer QR") {
            if (!busy) IntentIntegrator(this)
                .setDesiredBarcodeFormats(listOf(IntentIntegrator.QR_CODE))
                .setPrompt("Scan the peer's ZShare certificate")
                .setBeepEnabled(false).setBarcodeImageEnabled(false).initiateScan()
        }
        button("Find nearby receiver") { if (!busy) findReceiver() }
        button("Select file") {
            if (!busy) startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "*/*"
            }, 10)
        }
        button("Send selected file") { startTransfer(false) }
        button("Receive one file") { startTransfer(true) }
        layout.addView(status)
        setContentView(ScrollView(this).apply { addView(layout) })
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

    private fun startTransfer(receive: Boolean) {
        if (busy) return
        val endpoint = host.text.toString().trim()
        val p = port.text.toString().toIntOrNull()
        val peer = bundle.text.toString()
        val fp = runCatching {
            val raw = fingerprint.text.toString().trim()
            PairingPayload.parse(if (raw.startsWith("zshare:")) raw else "zshare:pair:v1:" + raw)
        }.getOrNull()
        val uri = selected
        if (p == null || p !in 1..65535 || fp == null || peer.isBlank() ||
            (!receive && (endpoint.isBlank() || uri == null))) {
            status.text = "Complete peer details and select a file before sending."
            return
        }
        runJob {
            var lastUpdate = 0L
            val progress: (Long) -> Unit = { bytes ->
                val now = SystemClock.elapsedRealtime()
                if (now - lastUpdate >= 200) {
                    lastUpdate = now
                    runOnUiThread { status.text = "Transferred: ${bytes / 1024} KiB" }
                }
            }
            if (receive) {
                val file = ReceiveBridge(this).receive("0.0.0.0", p, peer, fp, { name, size ->
                    val answer = java.util.concurrent.CompletableFuture<Boolean>()
                    runOnUiThread {
                        if (isFinishing || isDestroyed) answer.complete(false)
                        else AlertDialog.Builder(this).setTitle("Accept incoming file?")
                            .setMessage("$name ($size bytes)")
                            .setPositiveButton("Accept") { _, _ -> answer.complete(true) }
                            .setNegativeButton("Reject") { _, _ -> answer.complete(false) }
                            .setOnCancelListener { answer.complete(false) }.show()
                    }
                    runCatching { answer.get(20, java.util.concurrent.TimeUnit.SECONDS) }.getOrDefault(false)
                }, progress)
                if (file == null) "Rejected" else {
                    "Saved to Downloads/ZShare"
                }
            } else {
                val source = requireNotNull(uri)
                val name = contentResolver.query(source, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                    if (it.moveToFirst()) it.getString(0) else null
                } ?: "file.bin"
                if (TransferBridge(this).send(source, name, Endpoint(endpoint, endpoint, p), peer, fp, progress)) "Transfer complete" else "Rejected or incomplete"
            }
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
                if (it.length in 1..24000) {
                    bundle.setText(it)
                    fingerprint.setText("")
                    status.text = "Certificate loaded. Enter the independently verified fingerprint."
                }
            }
            return
        }
        if (requestCode == 10 && resultCode == RESULT_OK) {
            selected = data?.data
            status.text = "File selected"
        }
    }
    override fun onDestroy() {
        picker?.dismiss()
        worker.shutdownNow()
        super.onDestroy()
    }
}
