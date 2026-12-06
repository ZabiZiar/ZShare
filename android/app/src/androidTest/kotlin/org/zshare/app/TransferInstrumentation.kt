package org.zshare.app

import android.app.Activity
import android.app.Instrumentation
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.MediaStore
import java.util.UUID
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/** Device integration check. Uses disposable files in the emulator's Downloads. */
class TransferInstrumentation : Instrumentation() {
    override fun onCreate(arguments: Bundle?) {
        super.onCreate(arguments)
        start()
    }

    override fun onStart() {
        val report = Bundle()
        val outcome = runCatching { checkApplication() }
        report.putString("zshare", outcome.exceptionOrNull()?.stackTraceToString() ?: "verified")
        finish(if (outcome.isSuccess) Activity.RESULT_OK else Activity.RESULT_CANCELED, report)
    }

    private fun checkApplication() {
        val app = targetContext
        val activity = startActivitySync(Intent(app, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        try {
            waitForIdleSync()
            check(!activity.isFinishing)
            val deadline = android.os.SystemClock.elapsedRealtime() + 25000
            while (true) {
                val result = CompletableFuture<String>()
                runOnMainSync {
                    val root = activity.findViewById<android.view.ViewGroup>(android.R.id.content)
                    val container = root.getChildAt(0) as android.view.ViewGroup
                    val web = container.getChildAt(0) as android.webkit.WebView
                    web.evaluateJavascript(
                        "document.title === 'ZShare Studio' && document.querySelectorAll('input').length === 0" +
                            " && typeof showStorage === 'function' && typeof showTransfer === 'function' && document.getElementById('send').disabled && document.getElementById('scan').dataset.action === 'scan' && typeof ZShare.action === 'function'"
                    ) { result.complete(it) }
                }
                if (runCatching { result.get(5, TimeUnit.SECONDS) }.getOrNull() == "true") break
                check(android.os.SystemClock.elapsedRealtime() < deadline) { "Dashboard failed to load" }
                Thread.sleep(100)
            }
            check(DeviceStorage.snapshot(app).length() > 0) { "No Android storage volumes reported" }
            uiAutomation.grantRuntimePermission(app.packageName, android.Manifest.permission.CAMERA)
            val monitor = addMonitor(LiveQrActivity::class.java.name, null, false)
            try {
                val clicked = CompletableFuture<String>()
                runOnMainSync {
                    val root = activity.findViewById<android.view.ViewGroup>(android.R.id.content)
                    val container = root.getChildAt(0) as android.view.ViewGroup
                    (container.getChildAt(0) as android.webkit.WebView).evaluateJavascript(
                        "document.getElementById('scan').click(); true"
                    ) { clicked.complete(it) }
                }
                check(clicked.get(10, TimeUnit.SECONDS) == "true") { "Dashboard scan action failed" }
                val scanner = waitForMonitorWithTimeout(monitor, 15000)
                    ?: error("Dashboard did not launch LiveQrActivity")
                runOnMainSync {
                    val content = scanner.findViewById<android.view.ViewGroup>(android.R.id.content)
                    val controls = ArrayList<android.view.View>()
                    content.findViewsWithText(controls, "Gallery", android.view.View.FIND_VIEWS_WITH_TEXT)
                    check(controls.isNotEmpty()) { "Scanner Gallery control is missing" }
                    scanner.finish()
                }
            } finally {
                removeMonitor(monitor)
            }
        } finally {
            runOnMainSync { activity.finish() }
        }

        val fixture = "ZSHARE3:SEGN-7RVLRVLRVLRVLRVLRVLRVLRVLRVLRVLRVL3WLZDL4606J7RVLRVLRVLRVLRVLRVL636IB010:"
        val compact = CompactPcQr.parse(fixture)
        check(PcPairing.isPcCode(fixture) && PcPairing.isDirectCode(fixture))
        check(compact.getInt("port") == 8766 && compact.getString("token") == "ab".repeat(24))
        check(compact.getJSONArray("hosts").getString(0) == "192.168.137.1")
        check(compact.getJSONObject("wifi").getString("ssid") == "DIRECT-ZShare-123ABC")
        check(compact.getJSONObject("wifi").getString("passphrase") == "AB".repeat(12))
        check(org.json.JSONObject(compact.getString("bundle")).getString("certificate") == "MAMCAQE=")
        check(runCatching { CompactPcQr.parse(fixture.dropLast(2)) }.isFailure)

        val pool = Executors.newSingleThreadExecutor()
        DirectPairing().use { pairing ->
            val result = pool.submit<DirectPeer> { pairing.awaitPeer() }
            val bundle = PairingBundle.export()
            val pin = DeviceIdentity.fingerprint()
            val tls = TransferBridge(app).tls(bundle, pin)
            fun exchange(token: String) {
                (tls.socketFactory.createSocket("127.0.0.1", pairing.port) as javax.net.ssl.SSLSocket).use { socket ->
                    socket.soTimeout = 4000
                    socket.startHandshake()
                    val request = org.json.JSONObject().put("type", "direct-pair")
                        .put("token", token).put("bundle", bundle)
                    org.zshare.core.Framing.writeFrame(java.io.DataOutputStream(socket.outputStream), request.toString())
                    val reply = org.zshare.core.Framing.readFrame(java.io.DataInputStream(socket.inputStream))
                    check(org.json.JSONObject(reply).getString("type") == "paired")
                }
            }
            check(runCatching { exchange("wrong-token") }.isFailure)
            exchange(pairing.token)
            check(result.get(5, TimeUnit.SECONDS).fingerprint.contentEquals(pin))
        }
        DirectPairing().use { pairing ->
            val hosts = DirectPairing.addresses()
            check(hosts.isNotEmpty()) { "Emulator has no local IPv4 address" }
            val listener = pool.submit<DirectPeer> { pairing.awaitPeer() }
            val payload = "zshare:pc:v1:" + org.json.JSONObject()
                .put("bundle", PairingBundle.export()).put("hosts", org.json.JSONArray(hosts))
                .put("port", pairing.port).put("token", pairing.token)
            val photo = java.io.File.createTempFile("pc-qr-", ".png", app.cacheDir)
            val decoded = try {
                val qr = com.google.zxing.qrcode.QRCodeWriter().encode(payload, com.google.zxing.BarcodeFormat.QR_CODE, 800, 800)
                val pixels = IntArray(qr.width * qr.height) { index ->
                    if (qr[index % qr.width, index / qr.width]) 0xff000000.toInt() else -1
                }
                val bitmap = android.graphics.Bitmap.createBitmap(pixels, qr.width, qr.height,
                    android.graphics.Bitmap.Config.ARGB_8888)
                try {
                    photo.outputStream().use { check(bitmap.compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it)) }
                } finally {
                    bitmap.recycle()
                }
                QrPhoto.read(app.contentResolver, Uri.fromFile(photo)).also { check(it == payload) }
            } finally {
                photo.delete()
            }
            val pc = PcPairing.connect(app, decoded)
            check(pc.fingerprint.contentEquals(DeviceIdentity.fingerprint()))
            check(listener.get(5, TimeUnit.SECONDS).fingerprint.contentEquals(pc.fingerprint))
        }
        val downloads = DownloadPublisher(app)
        val resolver = app.contentResolver
        val temp = mutableListOf<Uri>()
        val name = "ازموینه-" + UUID.randomUUID() + ".bin"
        val names = listOf(name, "second-$name")
        val bytes = ByteArray(700013) { (it * 7).toByte() }
        try {
            val source = downloads.publish("source-$name") { it.write(bytes) }
            temp.add(source)
            val ready = CompletableFuture<Int>()
            val bundle = PairingBundle.export()
            val fingerprint = DeviceIdentity.fingerprint()
            val receiving = pool.submit<Boolean> {
                ReceiveBridge(app).receiveBatch("127.0.0.1", 0, bundle, fingerprint,
                    { false }, {}, { incoming, size -> incoming in names && size == bytes.size.toLong() },
                    onListening = { ready.complete(it) })
            }
            val port = ready.get(15, TimeUnit.SECONDS)
            try {
                for ((index, filename) in names.withIndex()) {
                    check(TransferBridge(app).send(source, filename, Endpoint("loopback", "127.0.0.1", port),
                        bundle, fingerprint, more = names.lastIndex - index))
                }
            } catch (senderError: Exception) {
                try {
                    receiving.get(5, TimeUnit.SECONDS)
                } catch (receiverError: Exception) {
                    senderError.addSuppressed(receiverError.cause ?: receiverError)
                }
                throw senderError
            }
            check(receiving.get(15, TimeUnit.SECONDS))
            val collection = MediaStore.Downloads.EXTERNAL_CONTENT_URI
            for (fileName in names) {
                val id = resolver.query(collection, arrayOf(MediaStore.Downloads._ID),
                    "${MediaStore.Downloads.DISPLAY_NAME} = ?", arrayOf(fileName), null)!!.use {
                    check(it.moveToFirst())
                    it.getLong(0)
                }
                val received = android.content.ContentUris.withAppendedId(collection, id)
                temp.add(received)
                check(resolver.openInputStream(received)!!.use { it.readBytes() }.contentEquals(bytes))
            }
        } finally {
            pool.shutdownNow()
            for (uri in temp) resolver.delete(uri, null, null)
        }
    }
}
