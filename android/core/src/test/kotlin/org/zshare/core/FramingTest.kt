package org.zshare.core
import java.io.*
import kotlin.test.*

class FramingTest {
    @Test fun roundTrip() {
        val bytes = ByteArrayOutputStream()
        Framing.writeFrame(DataOutputStream(bytes), """{"name":"ازموینه"}""")
        assertEquals("""{"name":"ازموینه"}""", Framing.readFrame(DataInputStream(ByteArrayInputStream(bytes.toByteArray()))))
    }
    @Test fun truncated() {
        assertFailsWith<EOFException> { Framing.stream(ByteArrayInputStream(byteArrayOf(1)), ByteArrayOutputStream(), 2) }
    }
    @Test fun empty() {
        assertEquals("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", Framing.stream(ByteArrayInputStream(byteArrayOf()), ByteArrayOutputStream(), 0))
    }
}
