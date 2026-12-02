package org.zshare.core
import java.io.*
import kotlin.test.*

class TransferSourceTest {
    @Test fun rejectsIncorrectLengthBeforeOffer() {
        val output = ByteArrayOutputStream()
        assertFailsWith<IllegalArgumentException> {
            Transfer.sendSource(DataInputStream(ByteArrayInputStream(byteArrayOf())),
                DataOutputStream(output), "sample.bin", 4L,
                { ByteArrayInputStream(byteArrayOf(1,2,3)) })
        }
        assertEquals(0, output.size())
    }
    @Test fun rejectsUnsafeName() {
        assertFailsWith<IllegalArgumentException> {
            Transfer.sendSource(DataInputStream(ByteArrayInputStream(byteArrayOf())),
                DataOutputStream(ByteArrayOutputStream()), "../sample", 0L,
                { ByteArrayInputStream(byteArrayOf()) })
        }
    }
}
