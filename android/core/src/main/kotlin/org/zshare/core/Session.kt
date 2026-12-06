package org.zshare.core
import java.io.*
import java.net.InetSocketAddress
import javax.net.SocketFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket

object Session {
    fun send(host: String, port: Int, context: SSLContext, fingerprint: ByteArray,
             file: File, progress: (Long) -> Unit = {}, more: Int = 0, networkSockets: SocketFactory? = null, onPrepared: (Long) -> Unit = {}): Boolean {
        return sendSource(host, port, context, fingerprint, file.name, file.length(), { file.inputStream() }, progress, more, networkSockets, onPrepared)
    }
    fun sendSource(host: String, port: Int, context: SSLContext, fingerprint: ByteArray,
                   name: String, length: Long, open: () -> InputStream,
                   progress: (Long) -> Unit = {}, more: Int = 0, networkSockets: SocketFactory? = null, onPrepared: (Long) -> Unit = {}): Boolean {
        val prepared = Transfer.prepare(name, length, open)
        onPrepared(prepared.length)
        fun sendPrepared(socket: SSLSocket): Boolean {
            Security.authenticate(socket, fingerprint, false)
            return Transfer.sendPrepared(DataInputStream(socket.inputStream),
                DataOutputStream(socket.outputStream), prepared, progress, more)
        }
        if (networkSockets == null) {
            (context.socketFactory.createSocket() as SSLSocket).use { socket ->
                socket.connect(InetSocketAddress(host, port), 10000)
                return sendPrepared(socket)
            }
        }
        networkSockets.createSocket().use { raw ->
            raw.connect(InetSocketAddress(host, port), 10000)
            (context.socketFactory.createSocket(raw, host, port, true) as SSLSocket).use { socket ->
                return sendPrepared(socket)
            }
        }
    }
    fun receive(socket: SSLSocket, fingerprint: ByteArray, directory: File,
                approve: (String, Long) -> Boolean, progress: (Long) -> Unit = {}): File? {
        socket.use {
            Security.authenticate(it, fingerprint, true)
            return Transfer.receive(DataInputStream(it.inputStream),
                DataOutputStream(it.outputStream), directory, approve, progress)
        }
    }
}
