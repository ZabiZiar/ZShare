package org.zshare.app

import android.content.Context
import org.json.JSONObject
import org.zshare.core.Framing
import java.io.DataInputStream
import java.io.DataOutputStream
import java.io.IOException
import java.net.Inet4Address
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.security.MessageDigest
import javax.net.ssl.SSLSocket

object PcPairing {
    private const val PREFIX = "zshare:pc:v1:"

    fun isPcCode(payload: String) = payload.startsWith(PREFIX) && payload.length <= 8000

    fun connect(context: Context, payload: String): DirectPeer {
        require(isPcCode(payload)) { "Scan the QR shown in ZShare on your PC." }
        val data = JSONObject(payload.removePrefix(PREFIX))
        val bundle = data.getString("bundle")
        val pin = PairingBundle.fingerprint(bundle)
        val hosts = data.getJSONArray("hosts")
        require(hosts.length() in 1..12)
        val port = data.getInt("port")
        require(port in 1..65535)
        val token = data.getString("token")
        require(token.matches(Regex("[0-9a-f]{48}")))
        val tls = TransferBridge(context).tls(bundle, pin)
        for (index in 0 until hosts.length()) {
            val host = hosts.getString(index)
            require(host.matches(Regex("[0-9]{1,3}(\\.[0-9]{1,3}){3}")))
            val address = InetAddress.getByName(host)
            if (address !is Inet4Address || !address.isSiteLocalAddress) continue
            try {
                Socket().use { raw ->
                    raw.connect(InetSocketAddress(address, port), 1000)
                    raw.soTimeout = 3000
                    (tls.socketFactory.createSocket(raw, host, port, true) as SSLSocket).use { socket ->
                        socket.enabledProtocols = arrayOf("TLSv1.3")
                        socket.startHandshake()
                        val actual = MessageDigest.getInstance("SHA-256").digest(socket.session.peerCertificates.first().encoded)
                        require(MessageDigest.isEqual(actual, pin)) { "PC certificate did not match its QR." }
                        val request = JSONObject().put("type", "direct-pair").put("token", token)
                            .put("bundle", PairingBundle.export())
                        Framing.writeFrame(DataOutputStream(socket.outputStream), request.toString())
                        val reply = JSONObject(Framing.readFrame(DataInputStream(socket.inputStream)))
                        require(reply.getString("type") == "paired") { "PC declined pairing. Open a new QR." }
                        return DirectPeer(host, bundle, pin)
                    }
                }
            } catch (_: IOException) {
                // Try the other local interfaces advertised in the QR.
            }
        }
        throw IOException("Could not reach the PC. Keep its QR open and check both devices are on the same Wi-Fi.")
    }
}
