package org.zshare.app

import android.content.Context
import android.net.ConnectivityManager
import android.net.LinkProperties
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiNetworkSpecifier
import java.io.Closeable
import java.io.IOException
import java.net.Inet4Address
import java.util.concurrent.CompletableFuture
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import java.util.concurrent.atomic.AtomicBoolean

class PcWifiLink private constructor(private val manager: ConnectivityManager) : Closeable {
    data class Route(val network: Network, val localAddress: String, val gateways: List<String>)

    private val ready = CompletableFuture<Route>()
    private val closed = AtomicBoolean()
    private val callback = object : ConnectivityManager.NetworkCallback() {
        override fun onLinkPropertiesChanged(network: Network, properties: LinkProperties) {
            val local = properties.linkAddresses.map { it.address }
                .filterIsInstance<Inet4Address>().firstOrNull { it.isSiteLocalAddress } ?: return
            val gateways = (listOfNotNull(properties.dhcpServerAddress) +
                properties.routes.filter { it.isDefaultRoute }.mapNotNull { it.gateway })
                .filterIsInstance<Inet4Address>().filter { it.isSiteLocalAddress }
                .mapNotNull { it.hostAddress }.distinct()
            ready.complete(Route(network, requireNotNull(local.hostAddress), gateways))
        }

        override fun onUnavailable() {
            ready.completeExceptionally(IOException("Android could not join the PC hotspot. Keep the PC QR open and approve Connect."))
        }

        override fun onLost(network: Network) {
            ready.completeExceptionally(IOException("The PC hotspot disconnected."))
        }
    }

    override fun close() {
        if (closed.compareAndSet(false, true)) {
            runCatching { manager.unregisterNetworkCallback(callback) }
        }
    }

    companion object {
        fun join(context: Context, ssid: String, passphrase: String): Pair<PcWifiLink, Route> {
            val specifier = WifiNetworkSpecifier.Builder().setSsid(ssid).setWpa2Passphrase(passphrase).build()
            val request = NetworkRequest.Builder()
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .setNetworkSpecifier(specifier).build()
            val manager = context.getSystemService(ConnectivityManager::class.java)
            val link = PcWifiLink(manager)
            try {
                manager.requestNetwork(request, link.callback, 35_000)
                return link to link.ready.get(37, TimeUnit.SECONDS)
            } catch (error: Exception) {
                link.close()
                if (error is TimeoutException) throw IOException("Could not get an address from the PC hotspot.", error)
                throw (error.cause ?: error)
            }
        }
    }
}
