package org.zshare.app

import android.util.Base64
import org.json.JSONObject
import java.security.KeyStore

object PairingBundle {
    fun export(): String = JSONObject()
        .put("version", 1)
        .put("certificate", Base64.encodeToString(DeviceIdentity.certificate(), Base64.NO_WRAP))
        .toString()

    fun fingerprint(payload: String): ByteArray {
        val der = decode(payload)
        val certificate = java.security.cert.CertificateFactory.getInstance("X.509")
            .generateCertificate(der.inputStream())
        val pin = java.security.MessageDigest.getInstance("SHA-256").digest(certificate.encoded)
        PeerCertificate.trust(der, pin)
        return pin
    }

    fun importVerified(payload: String, fingerprint: ByteArray): KeyStore =
        PeerCertificate.trust(decode(payload), fingerprint)

    private fun decode(payload: String): ByteArray {
        require(payload.length <= 24000)
        val data = JSONObject(payload)
        require(data.length() == 2 && data.get("version") == 1)
        val encoded = data.get("certificate") as String
        require(encoded.matches(Regex("[A-Za-z0-9+/]+={0,2}")))
        return Base64.decode(encoded, Base64.DEFAULT)
    }
}
