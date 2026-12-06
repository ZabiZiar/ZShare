package org.zshare.app

import android.content.Context
import org.zshare.core.Security
import org.zshare.core.Transfer
import java.io.DataInputStream
import java.io.DataOutputStream
import java.net.InetSocketAddress
import javax.net.ssl.SSLServerSocket
import javax.net.ssl.SSLSocket

/** One explicitly approved incoming transfer. Run on a background worker. */
class ReceiveBridge(private val context: Context) {
    fun receiveBatch(bindHost: String, port: Int, peerBundle: String, fingerprint: ByteArray,
                stopped: () -> Boolean, saved: (String) -> Unit, approve: (String, Long) -> Boolean,
                progress: (Long) -> Unit = {}, onListening: (Int) -> Unit = {}, onBatchSize: (Int) -> Unit = {}): Boolean {
        require(port in 0..65535)
        val tls = TransferBridge(context).tls(peerBundle, fingerprint)
        val downloads = DownloadPublisher(context)
        (tls.serverSocketFactory.createServerSocket() as SSLServerSocket).use { listener ->
            listener.enabledProtocols = arrayOf("TLSv1.3")
            listener.needClientAuth = true
            listener.soTimeout = 500
            listener.bind(InetSocketAddress(bindHost, port))
            onListening(listener.localPort)
            ReceiverAdvertisement(context, listener.localPort,
                PairingPayload.encode(DeviceIdentity.fingerprint()).takeLast(16)).use {
                var completed = 0
                var count = 1
                while (completed < count) {
                    val deadline = android.os.SystemClock.elapsedRealtime() + 120000
                    var next: SSLSocket? = null
                    while (next == null) {
                        if (stopped()) return false
                        try {
                            next = listener.accept() as SSLSocket
                        } catch (timeout: java.net.SocketTimeoutException) {
                            if (android.os.SystemClock.elapsedRealtime() >= deadline) throw timeout
                        }
                    }
                    requireNotNull(next).use { socket ->
                        Security.authenticate(socket, fingerprint, true)
                        var savedName = ""
                        val result = Transfer.receivePublished(DataInputStream(socket.inputStream),
                            DataOutputStream(socket.outputStream), approve, progress, { more ->
                                if (completed == 0) {
                                    count = more + 1
                                    onBatchSize(count)
                                }
                                require(more == count - completed - 1) { "Unexpected batch count" }
                            }) { name, write ->
                                savedName = name
                                downloads.publish(name, write)
                            }
                        if (result == null) return false
                        completed++
                        saved(savedName)
                    }
                }
            }
        }
        return true
    }
}
