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
        return sendPrepared(input, output, prepare(name, length, open), progress)
    }

    internal data class Prepared(val name: String, val length: Long, val open: () -> InputStream, val hash: String)

    internal fun prepare(name: String, length: Long, open: () -> InputStream): Prepared {
        require(length >= 0)
        safeName(name)
        val digest = MessageDigest.getInstance("SHA-256")
        open().use { source ->
            val buffer = ByteArray(Framing.BUFFER)
            var total = 0L
            while (true) {
                val n = source.read(buffer)
                if (n < 0) break
                if (n == 0) throw IOException("No stream progress")
                require(n.toLong() <= length - total) { "Source length changed" }
                total += n
                digest.update(buffer, 0, n)
            }
            require(total == length) { "Source length changed" }
        }
        val hash = digest.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
        return Prepared(name, length, open, hash)
    }

    internal fun sendPrepared(input: DataInputStream, output: DataOutputStream, prepared: Prepared,
                              progress: (Long) -> Unit, more: Int = 0): Boolean {
        require(more in 0..99)
        val (name, length, open, hash) = prepared
        val id = UUID.randomUUID().toString()
        Framing.writeFrame(output, JSONObject().put("type","offer").put("id",id)
            .put("name",safeName(name)).put("length",length.toString()).put("sha256",hash).put("more",more).toString())
        val answer = read(input)
        if (answer.optString("type") != "accept" || answer.optString("id") != id) return false
        val actual = open().use { Framing.stream(it, output, length, progress) }
        val result = read(input)
        return actual == hash && result.optString("type") == "complete" && result.optString("id") == id
    }

    fun receive(input: DataInputStream, output: DataOutputStream, directory: File,
                approve: (String, Long) -> Boolean, progress: (Long) -> Unit = {}): File? {
        require(directory.isDirectory)
        return receivePublished(input, output, { name, length ->
            !File(directory, name).exists() && directory.usableSpace >= length && approve(name, length)
        }, progress) { name, write ->
            val target = File(directory, name)
            val temp = File.createTempFile(".zshare-", ".part", directory)
            try {
                FileOutputStream(temp).use {
                    write(it)
                    it.fd.sync()
                }
                Files.createLink(target.toPath(), temp.toPath())
                target
            } finally {
                temp.delete()
            }
        }
    }

    /** Publish must call write once and expose the result only after it returns. */
    fun <T : Any> receivePublished(input: DataInputStream, output: DataOutputStream,
                approve: (String, Long) -> Boolean, progress: (Long) -> Unit,
                onOffer: (Int) -> Unit = {}, publish: (String, (OutputStream) -> Unit) -> T): T? {
        val offer = read(input)
        require(offer.getString("type") == "offer")
        val id = UUID.fromString(offer.getString("id")).toString()
        val name = safeName(offer.getString("name"))
        val raw = offer.getString("length")
        require(raw.matches(Regex("[0-9]{1,19}")))
        val length = raw.toLong()
        val hash = offer.getString("sha256")
        require(hash.matches(Regex("[0-9a-f]{64}")))
        val more = if (offer.has("more")) (offer.get("more") as? Int)
            ?: error("Invalid batch count") else 0
        require(more in 0..99)
        onOffer(more)
        if (!approve(name, length)) {
            reply(output, "reject", id)
            return null
        }
        val result = publish(name) { sink ->
            reply(output, "accept", id)
            val actual = Framing.stream(input, sink, length, progress)
            if (actual != hash) {
                reply(output, "error", id)
                throw IOException("Integrity mismatch")
            }
        }
        reply(output, "complete", id)
        return result
    }
}
