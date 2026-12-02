package org.zshare.app

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import java.io.Closeable
import java.util.UUID

/** Scoped to a bound listener. NSD failures still allow manual IP entry. */
class ReceiverAdvertisement(context: Context, port: Int) : Closeable {
    private val manager = context.getSystemService(Context.NSD_SERVICE) as NsdManager
    private var closed = false
    private var registered = false
    private val listener = object : NsdManager.RegistrationListener {
        override fun onServiceRegistered(info: NsdServiceInfo) {
            synchronized(this@ReceiverAdvertisement) {
                registered = true
                if (closed) unregister()
            }
        }
        override fun onRegistrationFailed(info: NsdServiceInfo, error: Int) {}
        override fun onServiceUnregistered(info: NsdServiceInfo) {}
        override fun onUnregistrationFailed(info: NsdServiceInfo, error: Int) {}
    }

    init {
        val info = NsdServiceInfo().apply {
            serviceName = "ZShare-" + UUID.randomUUID().toString().take(8)
            serviceType = "_zshare._tcp."
            this.port = port
            setAttribute("version", "1")
            setAttribute("device", Build.MODEL.take(60))
        }
        runCatching { manager.registerService(info, NsdManager.PROTOCOL_DNS_SD, listener) }
    }

    private fun unregister() {
        registered = false
        runCatching { manager.unregisterService(listener) }
    }

    @Synchronized override fun close() {
        closed = true
        if (registered) unregister()
    }
}
