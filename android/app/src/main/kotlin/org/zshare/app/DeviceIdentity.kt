package org.zshare.app

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.MessageDigest
import java.security.spec.ECGenParameterSpec
import java.math.BigInteger
import java.util.Date
import javax.security.auth.x500.X500Principal

object DeviceIdentity {
    private const val ALIAS = "zshare-device-v2"
    @Synchronized fun ensure(): KeyStore {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        if (!store.containsAlias(ALIAS)) {
            val now = System.currentTimeMillis()
            val generator = KeyPairGenerator.getInstance("EC", "AndroidKeyStore")
            generator.initialize(KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_SIGN or KeyProperties.PURPOSE_VERIFY)
                .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                // Conscrypt may pass a precomputed TLS digest to the hardware-backed signer.
                .setDigests(KeyProperties.DIGEST_NONE, KeyProperties.DIGEST_SHA256,
                    KeyProperties.DIGEST_SHA384, KeyProperties.DIGEST_SHA512)
                .setCertificateSubject(X500Principal("CN=ZShare Android"))
                .setCertificateSerialNumber(BigInteger(128, java.security.SecureRandom()).add(BigInteger.ONE))
                .setCertificateNotBefore(Date(now - 300000))
                .setCertificateNotAfter(Date(now + 365L * 86400000))
                .build())
            generator.generateKeyPair()
            store.load(null)
        }
        return store
    }
    fun certificate(): ByteArray = ensure().getCertificate(ALIAS).encoded
    fun fingerprint(): ByteArray = MessageDigest.getInstance("SHA-256").digest(certificate())
}
