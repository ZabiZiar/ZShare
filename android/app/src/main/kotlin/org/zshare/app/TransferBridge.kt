package org.zshare.app

import android.content.Context
import android.net.Uri
import org.zshare.core.Session
import java.io.File
import java.io.IOException
import javax.net.ssl.SSLContext
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.TrustManagerFactory

/** Blocking operations: invoke only on a background worker. */
class TransferBridge(private val context: Context) {
    fun tls(peerBundle: String, verifiedFingerprint: ByteArray): SSLContext {
        val trust = PairingBundle.importVerified(peerBundle, verifiedFingerprint)
        val keys = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
        keys.init(DeviceIdentity.ensure(), null)
        val managers = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
        managers.init(trust)
        return SSLContext.getInstance("TLS").apply {
            init(keys.keyManagers, managers.trustManagers, null)
        }
    }

    fun send(uri: Uri, filename: String, endpoint: Endpoint, peerBundle: String,
             fingerprint: ByteArray, progress: (Long) -> Unit = {}, more: Int = 0, network: android.net.Network? = null, onPrepared: (Long) -> Unit = {}): Boolean {
        require(filename.isNotBlank() && filename.length <= 120)
        require(filename.none { it == '/' || it == '\\' || it.code < 32 })
        require(filename != "." && filename != "..")
        val size = context.contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.SIZE), null, null, null)?.use {
            if (it.moveToFirst() && !it.isNull(0)) it.getLong(0) else -1L
        } ?: -1L
        if (size >= 0) {
            return Session.sendSource(endpoint.host, endpoint.port, tls(peerBundle, fingerprint),
                fingerprint, filename, size, {
                    context.contentResolver.openInputStream(uri) ?: throw IOException("Cannot reopen document")
                }, progress, more, network?.socketFactory, onPrepared)
        }
        val folder = java.nio.file.Files.createTempDirectory(context.cacheDir.toPath(), "zshare-").toFile()
        try {
            val file = File(folder, filename)
            val input = context.contentResolver.openInputStream(uri) ?: throw IOException("Cannot open document")
            input.use { source ->
                file.outputStream().use { output ->
                    val buffer = ByteArray(256 * 1024)
                    while (true) {
                        val count = source.read(buffer)
                        if (count < 0) break
                        if (folder.usableSpace < count.toLong()) throw IOException("Insufficient cache space")
                        output.write(buffer, 0, count)
                    }
                }
            }
            return Session.send(endpoint.host, endpoint.port, tls(peerBundle, fingerprint), fingerprint, file, progress, more, network?.socketFactory, onPrepared)
        } finally {
            folder.deleteRecursively()
        }
    }
}
