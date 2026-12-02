package org.zshare.app

import android.content.Context
import org.zshare.core.Session
import java.io.File
import java.net.InetSocketAddress
import javax.net.ssl.SSLServerSocket
import javax.net.ssl.SSLSocket

/** One explicitly approved incoming transfer. Run on a background worker. */
class ReceiveBridge(private val context: Context) {
    fun receive(bindHost: String, port: Int, peerBundle: String, fingerprint: ByteArray,
                approve: (String, Long) -> Boolean,
                progress: (Long) -> Unit = {}): File? {
        require(port in 1..65535)
        val tls = TransferBridge(context).tls(peerBundle, fingerprint)
        val directory = File(context.filesDir, "received")
        check(directory.isDirectory || directory.mkdirs())
        (tls.serverSocketFactory.createServerSocket() as SSLServerSocket).use { listener ->
            listener.enabledProtocols = arrayOf("TLSv1.3")
            listener.needClientAuth = true
            listener.soTimeout = 120000
            listener.bind(InetSocketAddress(bindHost, port))
            val socket = listener.accept() as SSLSocket
            socket.use {
                return Session.receive(it, fingerprint, directory, approve, progress)
            }
        }
    }
}
