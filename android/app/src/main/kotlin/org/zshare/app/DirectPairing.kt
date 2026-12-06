package org.zshare.app

import org.json.JSONObject
import org.zshare.core.Framing
import java.io.Closeable
import java.io.DataInputStream
import java.io.DataOutputStream
import java.net.Inet4Address
import java.net.NetworkInterface
import java.net.SocketTimeoutException
import java.security.MessageDigest
import java.security.SecureRandom
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLServerSocket
import javax.net.ssl.SSLSocket

data class DirectPeer(
    val host: String, val bundle: String, val fingerprint: ByteArray,
    val wifi: PcWifiLink? = null, val route: PcWifiLink.Route? = null
)

class DirectPairing : Closeable {
    val token = ByteArray(24).also { SecureRandom().nextBytes(it) }
        .joinToString("") { "%02x".format(it.toInt() and 255) }
    private val listener = makeListener()
    val port: Int get() = listener.localPort

    private fun makeListener(): SSLServerSocket {
        val keys = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
        keys.init(DeviceIdentity.ensure(), null)
        val tls = SSLContext.getInstance("TLS").apply { init(keys.keyManagers, null, null) }
        return (tls.serverSocketFactory.createServerSocket(0) as SSLServerSocket).apply {
            enabledProtocols = arrayOf("TLSv1.3")
            soTimeout = 1000
        }
    }

    fun awaitPeer(): DirectPeer {
        val expires = android.os.SystemClock.elapsedRealtime() + 120_000
        while (android.os.SystemClock.elapsedRealtime() < expires) {
            val incoming = try { listener.accept() as SSLSocket } catch (_: SocketTimeoutException) { continue }
            incoming.use { socket ->
                val candidate = runCatching {
                    socket.soTimeout = 3000
                    socket.startHandshake()
                    val request = JSONObject(Framing.readFrame(DataInputStream(socket.inputStream)))
                    require(request.getString("type") == "direct-pair")
                    require(MessageDigest.isEqual(request.getString("token").toByteArray(), token.toByteArray()))
                    val bundle = request.getString("bundle")
                    val peer = DirectPeer(socket.inetAddress.hostAddress!!, bundle, PairingBundle.fingerprint(bundle))
                    Framing.writeFrame(DataOutputStream(socket.outputStream), """{"type":"paired"}""")
                    peer
                }.getOrNull()
                if (candidate != null) return candidate
            }
        }
        error("Connection QR expired. Open Connect to PC to try again.")
    }

    override fun close() = listener.close()

    companion object {
        fun addresses(): List<String> = NetworkInterface.getNetworkInterfaces().toList()
            .flatMap { it.inetAddresses.toList() }
            .filterIsInstance<Inet4Address>().filter { it.isSiteLocalAddress }
            .mapNotNull { it.hostAddress }.distinct().take(12)
    }
}
