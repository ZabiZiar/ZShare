package org.zshare.app

import android.content.Context
import android.net.Uri
import org.zshare.core.Security
import org.zshare.core.Transfer
import java.io.DataInputStream
import java.io.DataOutputStream
import java.net.InetSocketAddress
import javax.net.ssl.SSLServerSocket
import javax.net.ssl.SSLSocket

/** One explicitly approved incoming transfer. Run on a background worker. */
class ReceiveBridge(private val context: Context) {
    fun receive(bindHost: String, port: Int, peerBundle: String, fingerprint: ByteArray,
                approve: (String, Long) -> Boolean,
                progress: (Long) -> Unit = {}): Uri? {
        require(port in 1..65535)
        val tls = TransferBridge(context).tls(peerBundle, fingerprint)
        val downloads = DownloadPublisher(context)
        (tls.serverSocketFactory.createServerSocket() as SSLServerSocket).use { listener ->
            listener.enabledProtocols = arrayOf("TLSv1.3")
            listener.needClientAuth = true
            listener.soTimeout = 120000
            listener.bind(InetSocketAddress(bindHost, port))
            val socket = ReceiverAdvertisement(context, port).use { listener.accept() as SSLSocket }
            socket.use {
                Security.authenticate(it, fingerprint, true)
                return Transfer.receivePublished(DataInputStream(it.inputStream), DataOutputStream(it.outputStream),
                    approve, progress, downloads::publish)
            }
        }
    }
}
