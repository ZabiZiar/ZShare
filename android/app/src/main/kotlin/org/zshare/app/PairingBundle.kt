package org.zshare.app

import android.util.Base64
import org.json.JSONObject
import java.security.KeyStore

object PairingBundle {
    fun export(): String = JSONObject()
        .put("version", 1)
        .put("certificate", Base64.encodeToString(DeviceIdentity.certificate(), Base64.NO_WRAP))
        .toString()

    fun importVerified(payload: String, fingerprint: ByteArray): KeyStore {
        require(payload.length <= 24000)
        val data = JSONObject(payload)
        require(data.length() == 2 && data.get("version") == 1)
        val encoded = data.get("certificate") as String
        require(encoded.matches(Regex("[A-Za-z0-9+/]+={0,2}")))
        val der = Base64.decode(encoded, Base64.DEFAULT)
        return PeerCertificate.trust(der, fingerprint)
    }
}
