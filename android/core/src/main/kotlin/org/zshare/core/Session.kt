package org.zshare.core
import java.io.*
import java.net.InetSocketAddress
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket

object Session {
    fun send(host: String, port: Int, context: SSLContext, fingerprint: ByteArray,
             file: File, progress: (Long) -> Unit = {}): Boolean {
        return sendSource(host, port, context, fingerprint, file.name, file.length(), { file.inputStream() }, progress)
    }
    fun sendSource(host: String, port: Int, context: SSLContext, fingerprint: ByteArray,
                   name: String, length: Long, open: () -> InputStream,
                   progress: (Long) -> Unit = {}): Boolean {
        val prepared = Transfer.prepare(name, length, open)
        (context.socketFactory.createSocket() as SSLSocket).use { socket ->
            socket.connect(InetSocketAddress(host, port), 10000)
            Security.authenticate(socket, fingerprint, false)
            return Transfer.sendPrepared(DataInputStream(socket.inputStream),
                DataOutputStream(socket.outputStream), prepared, progress)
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
