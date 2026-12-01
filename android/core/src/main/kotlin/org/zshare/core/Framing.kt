package org.zshare.core

import java.io.*
import java.security.MessageDigest

object Framing {
    const val MAX_FRAME = 65536
    const val BUFFER = 256 * 1024

    fun readFrame(input: DataInputStream): String {
        val length = input.readInt()
        require(length in 1..MAX_FRAME)
        val bytes = ByteArray(length)
        input.readFully(bytes)
        return Charsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(bytes)).toString()
    }

    fun writeFrame(output: DataOutputStream, json: String) {
        val bytes = json.toByteArray(Charsets.UTF_8)
        require(bytes.size in 1..MAX_FRAME)
        output.writeInt(bytes.size)
        output.write(bytes)
        output.flush()
    }

    fun stream(input: InputStream, output: OutputStream, length: Long,
               progress: (Long) -> Unit = {}): String {
        require(length >= 0)
        val buffer = ByteArray(BUFFER)
        val digest = MessageDigest.getInstance("SHA-256")
        var remaining = length
        while (remaining > 0) {
            val n = input.read(buffer, 0, minOf(remaining, buffer.size.toLong()).toInt())
            if (n < 0) throw EOFException("Incomplete payload")
            if (n == 0) throw IOException("No stream progress")
            output.write(buffer, 0, n)
            digest.update(buffer, 0, n)
            remaining -= n
            progress(length - remaining)
        }
        output.flush()
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 255) }
    }
}
