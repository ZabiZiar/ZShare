package org.zshare.app

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo

// Discovery results are untrusted until certificate verification.
class Discovery(context: Context, private val found: (NsdServiceInfo) -> Unit,
                private val failed: (Int) -> Unit, private val lost: (String) -> Unit = {}) {
    private val manager = context.getSystemService(Context.NSD_SERVICE) as NsdManager
    @Volatile private var active = false
    private val listener = object : NsdManager.DiscoveryListener {
        override fun onDiscoveryStarted(type: String) {}
        override fun onDiscoveryStopped(type: String) {}
        override fun onStartDiscoveryFailed(type: String, error: Int) {
            active = false
            failed(error)
        }
        override fun onStopDiscoveryFailed(type: String, error: Int) { failed(error) }
        override fun onServiceLost(service: NsdServiceInfo) { lost(service.serviceName) }
        override fun onServiceFound(service: NsdServiceInfo) {
            if (service.serviceType.trimEnd('.') != "_zshare._tcp") return
            found(service)
        }
    }
    fun start() {
        if (active) return
        active = true
        try {
            manager.discoverServices("_zshare._tcp.", NsdManager.PROTOCOL_DNS_SD, listener)
        } catch (e: RuntimeException) {
            active = false
            throw e
        }
    }
    fun stop() {
        if (active) {
            manager.stopServiceDiscovery(listener)
            active = false
        }
    }
}
