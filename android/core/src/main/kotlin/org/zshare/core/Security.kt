package org.zshare.core

import java.security.KeyStore
import java.security.MessageDigest
import javax.net.ssl.*

object Security {
    fun context(identity: KeyStore, password: CharArray, trusted: KeyStore): SSLContext {
        val keys = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm())
        keys.init(identity, password)
        val trust = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
        trust.init(trusted)
        return SSLContext.getInstance("TLS").apply { init(keys.keyManagers, trust.trustManagers, null) }
    }

    fun authenticate(socket: SSLSocket, expected: ByteArray, server: Boolean): SSLSocket {
        require(expected.size == 32)
        try {
            socket.useClientMode = !server
            socket.enabledProtocols = arrayOf("TLSv1.3")
            if (server) socket.needClientAuth = true
            socket.sslParameters = socket.sslParameters.apply {
                applicationProtocols = arrayOf("ztp/1")
            }
            socket.soTimeout = 30000
            socket.startHandshake()
            require(socket.applicationProtocol == "ztp/1")
            val actual = MessageDigest.getInstance("SHA-256").digest(socket.session.peerCertificates.first().encoded)
            require(MessageDigest.isEqual(actual, expected)) { "Peer identity mismatch" }
            return socket
        } catch (e: Exception) {
            socket.close()
            throw e
        }
    }
}
