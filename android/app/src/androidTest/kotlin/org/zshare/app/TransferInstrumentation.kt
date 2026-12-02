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
        } finally {
            runOnMainSync { activity.finish() }
        }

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
        val downloads = DownloadPublisher(app)
        val resolver = app.contentResolver
        val temp = mutableListOf<Uri>()
        val name = "ازموینه-" + UUID.randomUUID() + ".bin"
        val bytes = ByteArray(700013) { (it * 7).toByte() }
        try {
            val source = downloads.publish("source-$name") { it.write(bytes) }
            temp.add(source)
            val ready = CompletableFuture<Int>()
            val bundle = PairingBundle.export()
            val fingerprint = DeviceIdentity.fingerprint()
            val receiving = pool.submit<Boolean> {
                ReceiveBridge(app).receiveBatch("127.0.0.1", 0, bundle, fingerprint, 1,
                    { false }, {}, { incoming, size -> incoming == name && size == bytes.size.toLong() },
                    onListening = { ready.complete(it) })
            }
            val port = ready.get(15, TimeUnit.SECONDS)
            try {
                check(TransferBridge(app).send(source, name, Endpoint("loopback", "127.0.0.1", port),
                    bundle, fingerprint))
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
            val id = resolver.query(collection, arrayOf(MediaStore.Downloads._ID),
                "${MediaStore.Downloads.DISPLAY_NAME} = ?", arrayOf(name), null)!!.use {
                check(it.moveToFirst())
                it.getLong(0)
            }
            val received = android.content.ContentUris.withAppendedId(collection, id)
            temp.add(received)
            check(resolver.openInputStream(received)!!.use { it.readBytes() }.contentEquals(bytes))
        } finally {
            pool.shutdownNow()
            for (uri in temp) resolver.delete(uri, null, null)
        }
    }
}
