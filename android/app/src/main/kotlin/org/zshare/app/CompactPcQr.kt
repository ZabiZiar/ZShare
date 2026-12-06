package org.zshare.app

import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.Locale

object CompactPcQr {
    const val PREFIX = "ZSHARE3:"
    private const val ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"

    fun isDirect(payload: String): Boolean {
        if (!payload.startsWith(PREFIX) || payload.length < PREFIX.length + 3) return false
        val start = PREFIX.length
        val low = ALPHABET.indexOf(payload[start])
        val mid = ALPHABET.indexOf(payload[start + 1])
        val high = ALPHABET.indexOf(payload[start + 2])
        if (minOf(low, mid, high) < 0) return false
        val word = low + 45 * mid + 2025 * high
        return word <= 65535 && (word and 0x8000) != 0
    }

    private fun decode(encoded: String): ByteArray {
        require(encoded.length <= 1800 && encoded.length % 3 != 1) { "Invalid compact PC QR" }
        val bytes = ByteArrayOutputStream(encoded.length * 2 / 3)
        for (index in encoded.indices step 3) {
            val low = ALPHABET.indexOf(encoded[index])
            val mid = ALPHABET.indexOf(encoded[index + 1])
            val pair = index + 2 < encoded.length
            val high = if (pair) ALPHABET.indexOf(encoded[index + 2]) else 0
            require(minOf(low, mid, high) >= 0) { "Invalid QR character" }
            val value = low + 45 * mid + 2025 * high
            require(value <= if (pair) 65535 else 255) { "Invalid QR value" }
            if (pair) bytes.write(value shr 8)
            bytes.write(value)
        }
        return bytes.toByteArray()
    }

    fun parse(payload: String): JSONObject {
        require(payload.startsWith(PREFIX) && payload.endsWith(":") && payload.length > PREFIX.length + 1)
        val bytes = decode(payload.substring(PREFIX.length, payload.length - 1))
        require(bytes.size >= 28) { "Incomplete PC connection QR" }
        fun number(index: Int) = bytes[index].toInt() and 255
        fun hex(from: Int, length: Int) = bytes.copyOfRange(from, from + length)
            .joinToString("") { "%02x".format(it.toInt() and 255) }
        val flags = number(0)
        val direct = (flags and 128) != 0
        val count = flags and 127
        require(count in (if (direct) 0 else 1)..12)
        val certStart = 27 + count * 4 + if (direct) 15 else 0
        require(bytes.size - certStart in 1..1024) { "Invalid PC certificate size" }
        val hosts = JSONArray()
        for (offset in 27 until 27 + count * 4 step 4) {
            hosts.put((offset until offset + 4).joinToString(".") { number(it).toString() })
        }
        val cert = Base64.encodeToString(bytes.copyOfRange(certStart, bytes.size), Base64.NO_WRAP)
        val bundle = JSONObject().put("version", 1).put("certificate", cert)
        val result = JSONObject().put("port", number(1) * 256 + number(2))
            .put("token", hex(3, 24)).put("bundle", bundle.toString()).put("hosts", hosts)
        if (direct) {
            val offset = 27 + count * 4
            result.put("wifi", JSONObject()
                .put("ssid", "DIRECT-ZShare-" + hex(offset, 3).uppercase(Locale.ROOT))
                .put("passphrase", hex(offset + 3, 12).uppercase(Locale.ROOT)))
        }
        return result
    }
}
