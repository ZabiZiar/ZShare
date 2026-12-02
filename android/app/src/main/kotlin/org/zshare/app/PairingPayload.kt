package org.zshare.app

object PairingPayload {
    private const val PREFIX = "zshare:pair:v1:"
    fun parse(value: String): ByteArray {
        require(value.startsWith(PREFIX))
        val hex = value.removePrefix(PREFIX).lowercase(java.util.Locale.ROOT)
        require(hex.matches(Regex("[0-9a-f]{64}")))
        return ByteArray(32) { index -> hex.substring(index * 2, index * 2 + 2).toInt(16).toByte() }
    }
    fun encode(fingerprint: ByteArray): String {
        require(fingerprint.size == 32)
        return PREFIX + fingerprint.joinToString("") { "%02x".format(it.toInt() and 255) }
    }
}
