package org.zshare.app

import android.content.Context

class PeerTrust(context: Context) {
    private val prefs = context.getSharedPreferences("verified_peers", Context.MODE_PRIVATE)
    private fun normalize(value: String): String {
        val hex = value.replace(":", "").lowercase(java.util.Locale.ROOT)
        require(hex.matches(Regex("[0-9a-f]{64}")))
        return hex
    }
    @Synchronized fun lookup(id: String): String? = prefs.getString(id, null)
    @Synchronized fun rememberVerified(id: String, fingerprint: String) {
        require(id.length in 1..128)
        val value = normalize(fingerprint)
        val previous = lookup(id)
        require(previous == null || previous == value) { "Peer identity changed" }
        check(prefs.edit().putString(id, value).commit())
    }
    @Synchronized fun revoke(id: String) {
        check(prefs.edit().remove(id).commit())
    }
}
