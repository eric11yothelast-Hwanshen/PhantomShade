// PhantomShade - LAN mDNS auto-discovery (NsdManager, zero extra dependencies)
// #07: Serial resolution queue on API < 34 prevents FAILURE_ALREADY_ACTIVE(3);
//      Android 14+ (API 34+) uses registerServiceInfoCallback.
// #77: Translates resolve errorCode into user-readable diagnostics via onError;
//      onServiceLost removes stale entries from the pending queue.
package com.hwanshen.phantomshade.link

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import androidx.annotation.RequiresApi
import java.net.Inet4Address
import java.util.concurrent.Executors

class MdnsDiscovery(
    context: Context,
    private val onResolved: (host: String, port: Int, name: String) -> Unit,
    private val onError: (String) -> Unit,
) {
    private val nsdManager = context.getSystemService(Context.NSD_SERVICE) as NsdManager
    private var discoveryListener: NsdManager.DiscoveryListener? = null
    private val callbackExecutor = Executors.newSingleThreadExecutor()
    private val activeCallbacks = mutableListOf<NsdManager.ServiceInfoCallback>()

    private val resolveQueue = MdnsResolveQueue<NsdServiceInfo>(
        keyOf = { it.serviceName ?: "" },
        dispatchResolve = { info -> dispatchLegacyResolve(info) },
    )

    fun start(serviceType: String = "_phantomshade._tcp.") {
        stop()
        val listener = object : NsdManager.DiscoveryListener {
            override fun onDiscoveryStarted(serviceType: String) {}

            override fun onStartDiscoveryFailed(serviceType: String, errorCode: Int) {
                onError(MdnsResolveQueue.describeErrorCode(errorCode))
            }

            override fun onDiscoveryStopped(serviceType: String) {}

            override fun onStopDiscoveryFailed(serviceType: String, errorCode: Int) {}

            override fun onServiceFound(serviceInfo: NsdServiceInfo) {
                if (Build.VERSION.SDK_INT >= 34) {
                    registerCallbackApi34(serviceInfo)
                } else {
                    resolveQueue.enqueue(serviceInfo)
                }
            }

            override fun onServiceLost(serviceInfo: NsdServiceInfo) {
                resolveQueue.removeByKey(serviceInfo.serviceName ?: "")
            }
        }
        discoveryListener = listener
        runCatching {
            nsdManager.discoverServices(serviceType, NsdManager.PROTOCOL_DNS_SD, listener)
        }.onFailure { err ->
            onError(err.message ?: "mDNS start failed")
        }
    }

    private fun dispatchLegacyResolve(serviceInfo: NsdServiceInfo) {
        try {
            @Suppress("DEPRECATION")
            nsdManager.resolveService(serviceInfo, object : NsdManager.ResolveListener {
                override fun onResolveFailed(info: NsdServiceInfo, errorCode: Int) {
                    onError(MdnsResolveQueue.describeErrorCode(errorCode))
                    resolveQueue.onResolveFinished()
                }

                override fun onServiceResolved(info: NsdServiceInfo) {
                    @Suppress("DEPRECATION")
                    val host = info.host?.hostAddress
                    if (!host.isNullOrBlank()) {
                        onResolved(host, info.port, info.serviceName ?: "")
                    }
                    resolveQueue.onResolveFinished()
                }
            })
        } catch (t: Throwable) {
            onError(t.message ?: "mDNS resolve error")
            resolveQueue.onResolveFinished()
        }
    }

    @RequiresApi(34)
    private fun registerCallbackApi34(serviceInfo: NsdServiceInfo) {
        val cb = object : NsdManager.ServiceInfoCallback {
            override fun onServiceInfoCallbackRegistrationFailed(errorCode: Int) {
                onError(MdnsResolveQueue.describeErrorCode(errorCode))
            }

            override fun onServiceUpdated(info: NsdServiceInfo) {
                val addr = info.hostAddresses.firstOrNull { it is Inet4Address }
                    ?: info.hostAddresses.firstOrNull()
                val host = addr?.hostAddress ?: return
                onResolved(host, info.port, info.serviceName ?: "")
            }

            override fun onServiceLost() {}

            override fun onServiceInfoCallbackUnregistered() {}
        }
        synchronized(activeCallbacks) { activeCallbacks.add(cb) }
        runCatching {
            nsdManager.registerServiceInfoCallback(serviceInfo, callbackExecutor, cb)
        }.onFailure { err ->
            onError(err.message ?: "mDNS callback registration failed")
        }
    }

    fun stop() {
        resolveQueue.clear()
        if (Build.VERSION.SDK_INT >= 34) {
            synchronized(activeCallbacks) {
                for (cb in activeCallbacks) {
                    runCatching { nsdManager.unregisterServiceInfoCallback(cb) }
                }
                activeCallbacks.clear()
            }
        }
        discoveryListener?.let {
            runCatching { nsdManager.stopServiceDiscovery(it) }
        }
        discoveryListener = null
    }
}
