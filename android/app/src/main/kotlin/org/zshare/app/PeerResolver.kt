package org.zshare.app

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo

data class Endpoint(val name: String, val host: String, val port: Int)

@Suppress("DEPRECATION")
class PeerResolver(context: Context) {
    private val manager = context.getSystemService(Context.NSD_SERVICE) as NsdManager
    private var busy = false
    @Synchronized
    fun resolve(service: NsdServiceInfo, result: (Result<Endpoint>) -> Unit): Boolean {
        if (busy) return false
        busy = true
        try {
            manager.resolveService(service, object : NsdManager.ResolveListener {
                override fun onResolveFailed(info: NsdServiceInfo, code: Int) {
                    synchronized(this@PeerResolver) { busy = false }
                    result(Result.failure(IllegalStateException("NSD error: $code")))
                }
                override fun onServiceResolved(info: NsdServiceInfo) {
                    synchronized(this@PeerResolver) { busy = false }
                    result(runCatching {
                        val host = requireNotNull(info.host?.hostAddress)
                        require(info.port in 1..65535)
                        Endpoint(info.serviceName, host, info.port)
                    })
                }
            })
        } catch (e: RuntimeException) {
            busy = false
            result(Result.failure(e))
        }
        return true
    }
}
