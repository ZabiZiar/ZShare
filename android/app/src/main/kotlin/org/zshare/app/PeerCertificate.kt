package org.zshare.app

import java.io.ByteArrayInputStream
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate

object PeerCertificate {
    fun trust(der: ByteArray, expected: ByteArray): KeyStore {
        require(der.size in 1..16384 && expected.size == 32)
        val cert = CertificateFactory.getInstance("X.509")
            .generateCertificate(ByteArrayInputStream(der)) as X509Certificate
        require(MessageDigest.isEqual(MessageDigest.getInstance("SHA-256").digest(cert.encoded), expected))
        cert.checkValidity()
        return KeyStore.getInstance(KeyStore.getDefaultType()).apply {
            load(null, null)
            setCertificateEntry("verified-peer", cert)
        }
    }
}
