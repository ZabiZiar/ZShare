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
    private const val LAN_PREFIX = "zshare:pc:v1:"
    private const val DIRECT_PREFIX = "zshare:pc:v2:"

    fun isDirectCode(payload: String) = payload.startsWith(DIRECT_PREFIX) || CompactPcQr.isDirect(payload)
    fun isPcCode(payload: String) = payload.length <= 8000 &&
        (payload.startsWith(CompactPcQr.PREFIX) || isDirectCode(payload) || payload.startsWith(LAN_PREFIX))

    fun connect(context: Context, payload: String): DirectPeer {
        require(isPcCode(payload)) { "Scan the QR shown in ZShare on your PC." }
        val direct = isDirectCode(payload)
        val data = if (payload.startsWith(CompactPcQr.PREFIX)) CompactPcQr.parse(payload)
                   else JSONObject(payload.removePrefix(if (direct) DIRECT_PREFIX else LAN_PREFIX))
        val bundle = data.getString("bundle")
        val pin = PairingBundle.fingerprint(bundle)
        val hosts = data.getJSONArray("hosts")
        require(hosts.length() in (if (direct) 0 else 1)..12)
        val port = data.getInt("port")
        require(port in 1..65535)
        val token = data.getString("token")
        require(token.matches(Regex("[0-9a-f]{48}")))
        val wifi = if (direct) data.getJSONObject("wifi") else null
        val advertised = (0 until hosts.length()).map { hosts.getString(it) }
        val tls = TransferBridge(context).tls(bundle, pin)
        val (link, route) = if (wifi != null) {
            val ssid = wifi.getString("ssid")
            val passphrase = wifi.getString("passphrase")
            require(ssid.matches(Regex("DIRECT-ZShare-[A-F0-9]{6}"))) { "Invalid ZShare hotspot name." }
            require(passphrase.matches(Regex("[A-F0-9]{24}"))) { "Invalid ZShare hotspot password." }
            PcWifiLink.join(context, ssid, passphrase)
        } else null to null
        try {
            val addresses = if (route == null) advertised else
                (route.gateways + "192.168.137.1" + advertised).distinct()
            return exchange(addresses, bundle, pin, port, token, tls, route).copy(wifi = link)
        } catch (error: Throwable) {
            link?.close()
            throw error
        }
    }

    private fun exchange(addresses: List<String>, bundle: String, pin: ByteArray, port: Int, token: String,
                         tls: javax.net.ssl.SSLContext, route: PcWifiLink.Route?): DirectPeer {
        for (host in addresses) {
            require(host.matches(Regex("[0-9]{1,3}(\\.[0-9]{1,3}){3}")))
            val address = InetAddress.getByName(host)
            if (address !is Inet4Address || !address.isSiteLocalAddress) continue
            try {
                (route?.network?.socketFactory?.createSocket() ?: Socket()).use { raw ->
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
                        return DirectPeer(host, bundle, pin, route = route)
                    }
                }
            } catch (_: IOException) {
                // Try the other local interfaces advertised in the QR.
            }
        }
        throw IOException(if (route != null)
            "Joined the PC hotspot, but Windows did not answer. Keep its QR open and check the Windows network access prompt."
        else "Could not reach the PC on this network. Use Show connection QR on Windows for a direct hotspot.")
    }
}
