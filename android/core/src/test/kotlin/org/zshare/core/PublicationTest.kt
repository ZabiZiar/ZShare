package org.zshare.core

import java.io.*
import java.util.UUID
import kotlin.test.*
import org.json.JSONObject

class PublicationTest {
    @Test fun failedPublicationNeverAcknowledgesCompletion() {
        val id = UUID.randomUUID().toString()
        val offer = JSONObject().put("type", "offer").put("name", "empty.bin")
            .put("id", id).put("length", "0")
            .put("sha256", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
        val encoded = ByteArrayOutputStream()
        Framing.writeFrame(DataOutputStream(encoded), offer.toString())
        val replies = ByteArrayOutputStream()
        assertFailsWith<IOException> {
            Transfer.receivePublished<Unit>(DataInputStream(encoded.toByteArray().inputStream()),
                DataOutputStream(replies), { _, _ -> true }, {}) { _, write ->
                write(ByteArrayOutputStream())
                throw IOException("Publication failed")
            }
        }
        val input = DataInputStream(replies.toByteArray().inputStream())
        assertEquals("accept", JSONObject(Framing.readFrame(input)).getString("type"))
        assertEquals(-1, input.read())
    }
}
