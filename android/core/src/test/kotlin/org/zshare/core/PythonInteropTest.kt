package org.zshare.core

import java.io.File
import java.net.InetAddress
import java.net.InetSocketAddress
import java.nio.file.Files
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateFactory
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLServerSocket
import javax.net.ssl.SSLSocket
import kotlin.test.*
import org.junit.Test
import org.junit.Assume.assumeTrue

class PythonInteropTest {
    @Test(timeout = 90000)
    fun mutualTlsRoundTripWithDesktop() {
        // Preview CI uses Ubuntu with python3 and OpenSSL.
        assumeTrue(System.getProperty("os.name") == "Linux")
        val root = generateSequence(File("").absoluteFile) { it.parentFile }
            .first { File(it, "tests/interop/jvm_peer.py").isFile }
        val temp = Files.createTempDirectory("ztp-interop").toFile()
        try {
            // Initialize the Python fixtures before constructing the TLS server.
            val process = ProcessBuilder("python3", "-u", "tests/interop/jvm_peer.py",
                temp.path).directory(root).redirectError(ProcessBuilder.Redirect.INHERIT)
            process.environment()["PYTHONPATH"] = root.path
            val peer = process.start()
            try {
                val port = peer.inputStream.bufferedReader().readLine().toInt()
                val password = "ephemeral".toCharArray()
                val identity = KeyStore.getInstance("PKCS12").apply {
                    File(temp, "jvm.p12").inputStream().use { load(it, password) }
                }
                val cert = File(temp, "python.pem").inputStream().use {
                    CertificateFactory.getInstance("X.509").generateCertificate(it)
                }
                val trusted = KeyStore.getInstance("PKCS12").apply {
                    load(null, null)
                    setCertificateEntry("peer", cert)
                }
                val tls = Security.context(identity, password, trusted)
                val pin = MessageDigest.getInstance("SHA-256").digest(cert.encoded)
                (tls.serverSocketFactory.createServerSocket() as SSLServerSocket).use { listener ->
                    listener.bind(InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0))
                    listener.soTimeout = 20000
                    peer.outputStream.bufferedWriter().use { it.appendLine(listener.localPort.toString()) }
                    val source = File(temp, "source").apply { mkdir() }.resolve("ازموینه.bin")
                    source.writeBytes(ByteArray(Framing.BUFFER * 3 + 17) { it.toByte() })
                    assertTrue(Session.send("127.0.0.1", port, tls, pin, source, networkSockets = javax.net.SocketFactory.getDefault()))
                    val destination = File(temp, "received").apply { mkdir() }
                    val received = Session.receive(listener.accept() as SSLSocket, pin, destination,
                        { name, size -> name == source.name && size == source.length() })
                    assertContentEquals(source.readBytes(), assertNotNull(received).readBytes())
                }
                assertTrue(peer.waitFor(10, TimeUnit.SECONDS))
                assertEquals(0, peer.exitValue())
            } finally {
                peer.destroyForcibly()
                peer.waitFor(5, TimeUnit.SECONDS)
            }
        } finally {
            temp.deleteRecursively()
        }
    }
}
