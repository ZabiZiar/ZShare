package org.zshare.core

import java.io.*
import java.nio.file.Files
import java.util.UUID
import java.security.MessageDigest
import org.json.JSONObject

object Transfer {
    private fun safeName(name: String): String {
        require(name.isNotEmpty() && name.toByteArray(Charsets.UTF_8).size <= 240)
        require(name != "." && name != ".." && !name.endsWith(".") && !name.endsWith(" "))
        require(name.none { it.code < 32 || it in "/\\:*?\"<>|" })
        require(!Regex("(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])").matches(name.substringBefore('.')))
        return name
    }
    private fun read(input: DataInputStream) = JSONObject(Framing.readFrame(input))
    private fun reply(output: DataOutputStream, type: String, id: String) =
        Framing.writeFrame(output, JSONObject().put("type", type).put("id", id).toString())

    // Caller must establish authenticated TLS before invoking either method.
    fun send(input: DataInputStream, output: DataOutputStream, file: File,
             progress: (Long) -> Unit = {}): Boolean {
        return sendSource(input, output, file.name, file.length(), { file.inputStream() }, progress)
    }

    fun sendSource(input: DataInputStream, output: DataOutputStream, name: String,
                   length: Long, open: () -> InputStream, progress: (Long) -> Unit = {}): Boolean {
        require(length >= 0)
        safeName(name)
        val digest = MessageDigest.getInstance("SHA-256")
        open().use { source ->
            val buffer = ByteArray(Framing.BUFFER)
            var total = 0L
            while (true) {
                val n = source.read(buffer)
                if (n < 0) break
                require(n.toLong() <= length - total) { "Source length changed" }
                total += n
                digest.update(buffer, 0, n)
            }
            require(total == length) { "Source length changed" }
        }
        val hash = digest.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
        val id = UUID.randomUUID().toString()
        Framing.writeFrame(output, JSONObject().put("type","offer").put("id",id)
            .put("name",safeName(name)).put("length",length.toString()).put("sha256",hash).toString())
        val answer = read(input)
        if (answer.optString("type") != "accept" || answer.optString("id") != id) return false
        val actual = open().use { Framing.stream(it, output, length, progress) }
        val result = read(input)
        return actual == hash && result.optString("type") == "complete" && result.optString("id") == id
    }

    fun receive(input: DataInputStream, output: DataOutputStream, directory: File,
                approve: (String, Long) -> Boolean, progress: (Long) -> Unit = {}): File? {
        val offer = read(input)
        require(offer.getString("type") == "offer")
        val id = UUID.fromString(offer.getString("id")).toString()
        val name = safeName(offer.getString("name"))
        val raw = offer.getString("length")
        require(raw.matches(Regex("[0-9]{1,19}")))
        val length = raw.toLong()
        val hash = offer.getString("sha256")
        require(hash.matches(Regex("[0-9a-f]{64}")))
        require(directory.isDirectory)
        val target = File(directory, name)
        if (target.exists() || directory.usableSpace < length || !approve(name, length)) {
            reply(output, "reject", id)
            return null
        }
        val temp = File.createTempFile(".zshare-", ".part", directory)
        try {
            reply(output, "accept", id)
            val actual = FileOutputStream(temp).use {
                val result = Framing.stream(input, it, length, progress)
                it.fd.sync()
                result
            }
            if (actual != hash) {
                reply(output, "error", id)
                throw IOException("Integrity mismatch")
            }
            Files.createLink(target.toPath(), temp.toPath())
            reply(output, "complete", id)
            return target
        } finally {
            temp.delete()
        }
    }
}
