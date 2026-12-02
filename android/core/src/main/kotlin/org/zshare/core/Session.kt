package org.zshare.core
import java.io.*
import java.net.InetSocketAddress
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLSocket

object Session {
    fun send(host: String, port: Int, context: SSLContext, fingerprint: ByteArray,
             file: File, progress: (Long) -> Unit = {}): Boolean {
        (context.socketFactory.createSocket() as SSLSocket).use { socket ->
            socket.connect(InetSocketAddress(host, port), 10000)
            Security.authenticate(socket, fingerprint, false)
            return Transfer.send(DataInputStream(socket.inputStream),
                DataOutputStream(socket.outputStream), file, progress)
        }
    }
    fun sendSource(host: String, port: Int, context: SSLContext, fingerprint: ByteArray,
                   name: String, length: Long, open: () -> InputStream,
                   progress: (Long) -> Unit = {}): Boolean {
        (context.socketFactory.createSocket() as SSLSocket).use { socket ->
            socket.connect(InetSocketAddress(host, port), 10000)
            Security.authenticate(socket, fingerprint, false)
            return Transfer.sendSource(DataInputStream(socket.inputStream),
                DataOutputStream(socket.outputStream), name, length, open, progress)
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
