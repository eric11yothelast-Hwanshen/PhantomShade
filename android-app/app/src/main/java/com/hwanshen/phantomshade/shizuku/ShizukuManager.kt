package com.hwanshen.phantomshade.shizuku

import android.content.ComponentName
import android.content.Context
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.os.IBinder
import android.os.Looper
import com.hwanshen.phantomshade.BuildConfig
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.util.ShadePrefs
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import rikka.shizuku.Shizuku
import java.util.concurrent.atomic.AtomicBoolean

data class ShizukuState(
    val isInstalled: Boolean = false,
    val isBinderAlive: Boolean = false,
    val isPermissionGranted: Boolean = false,
    val uid: Int = -1,
    val isWatchdogActive: Boolean = false,
) {
    val isReady: Boolean
        get() = isInstalled && isBinderAlive && isPermissionGranted
}

data class ShellResult(
    val exitCode: Int,
    val output: String,
) {
    val isSuccess: Boolean get() = exitCode == 0
}

/**
 * #67 Optional Shizuku binder, permission, and UserService manager (ported from PhantomCheck).
 * When Shizuku is absent or stopped, normal keep-alive paths remain completely unaffected.
 */
object ShizukuManager {

    const val SHIZUKU_PKG = "moe.shizuku.privileged.api"
    private const val REQ_CODE_SHIZUKU = 5701

    private val _state = MutableStateFlow(ShizukuState())
    val state: StateFlow<ShizukuState> = _state.asStateFlow()

    private val initialized = AtomicBoolean(false)
    private val ioScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val connectMutex = Mutex()

    @Volatile
    private var appContext: Context? = null

    @Volatile
    private var shellService: IShizukuShellService? = null

    @Volatile
    private var pendingConnect: CompletableDeferred<IShizukuShellService?>? = null

    private val binderReceivedListener = Shizuku.OnBinderReceivedListener {
        appContext?.let { refreshState(it) }
    }

    private val binderDeadListener = Shizuku.OnBinderDeadListener {
        shellService = null
        pendingConnect?.complete(null)
        pendingConnect = null
        appContext?.let { refreshState(it) }
    }

    private val permissionListener = Shizuku.OnRequestPermissionResultListener { requestCode, _ ->
        if (requestCode == REQ_CODE_SHIZUKU) {
            appContext?.let { refreshState(it) }
        }
    }

    private val serviceConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
            val svc = IShizukuShellService.Stub.asInterface(binder)
            shellService = svc
            pendingConnect?.complete(svc)
            pendingConnect = null
            appContext?.let { ctx ->
                ioScope.launch {
                    if (ShadePrefs.isShizukuWatchdogEnabled(ctx)) {
                        runCatching {
                            svc?.startWatchdog(ctx.packageName, FloatingPetService::class.java.name)
                        }
                    }
                    refreshStateSync(ctx)
                }
            }
        }

        override fun onServiceDisconnected(name: ComponentName?) {
            shellService = null
            pendingConnect?.complete(null)
            pendingConnect = null
            appContext?.let { refreshState(it) }
        }
    }

    fun init(ctx: Context) {
        val appCtx = ctx.applicationContext
        appContext = appCtx
        if (initialized.compareAndSet(false, true)) {
            try {
                Shizuku.addBinderReceivedListenerSticky(binderReceivedListener)
                Shizuku.addBinderDeadListener(binderDeadListener)
                Shizuku.addRequestPermissionResultListener(permissionListener)
            } catch (_: Throwable) {
                initialized.set(false)
            }
        }
        refreshState(appCtx)
    }

    fun refreshState(ctx: Context) {
        val appCtx = ctx.applicationContext
        appContext = appCtx
        if (Looper.myLooper() == Looper.getMainLooper()) {
            ioScope.launch { refreshStateSync(appCtx) }
        } else {
            refreshStateSync(appCtx)
        }
    }

    private fun refreshStateSync(appCtx: Context) {
        val installed = isShizukuInstalled(appCtx)
        val binderAlive = try {
            installed && Shizuku.pingBinder()
        } catch (_: Throwable) {
            false
        }
        val granted = if (binderAlive) {
            try {
                Shizuku.checkSelfPermission() == PackageManager.PERMISSION_GRANTED
            } catch (_: Throwable) {
                false
            }
        } else {
            false
        }
        val uid = if (binderAlive) {
            try {
                Shizuku.getUid()
            } catch (_: Throwable) {
                -1
            }
        } else {
            -1
        }
        val watchdogActive = if (granted) {
            try {
                shellService?.isWatchdogRunning == true
            } catch (_: Throwable) {
                false
            }
        } else {
            false
        }
        _state.value = ShizukuState(
            isInstalled = installed,
            isBinderAlive = binderAlive,
            isPermissionGranted = granted,
            uid = uid,
            isWatchdogActive = watchdogActive,
        )
    }

    fun requestPermission(ctx: Context): Boolean {
        init(ctx)
        val cur = _state.value
        if (!cur.isBinderAlive) return false
        if (cur.isPermissionGranted) return true
        return try {
            Shizuku.requestPermission(REQ_CODE_SHIZUKU)
            true
        } catch (_: Throwable) {
            false
        }
    }

    private fun userServiceArgs(ctx: Context): Shizuku.UserServiceArgs {
        return Shizuku.UserServiceArgs(
            ComponentName(ctx.packageName, ShizukuWatchdogService::class.java.name),
        )
            .daemon(true)
            .processNameSuffix("shizuku_watchdog")
            .debuggable(BuildConfig.DEBUG)
            .version(BuildConfig.VERSION_CODE)
    }

    suspend fun ensureConnected(ctx: Context): IShizukuShellService? = connectMutex.withLock {
        val appCtx = ctx.applicationContext
        appContext = appCtx
        if (initialized.compareAndSet(false, true)) {
            try {
                Shizuku.addBinderReceivedListenerSticky(binderReceivedListener)
                Shizuku.addBinderDeadListener(binderDeadListener)
                Shizuku.addRequestPermissionResultListener(permissionListener)
            } catch (_: Throwable) {
                initialized.set(false)
            }
        }
        withContext(Dispatchers.IO) { refreshStateSync(appCtx) }
        if (!_state.value.isReady) return@withLock null
        shellService?.let { existing ->
            try {
                if (existing.asBinder().pingBinder()) return@withLock existing
            } catch (_: Throwable) {
                shellService = null
            }
        }
        val deferred = CompletableDeferred<IShizukuShellService?>()
        pendingConnect = deferred
        try {
            withContext(Dispatchers.Main) {
                try {
                    Shizuku.bindUserService(userServiceArgs(appCtx), serviceConnection)
                } catch (_: Throwable) {
                    deferred.complete(null)
                }
            }
            withTimeoutOrNull(4000L) { deferred.await() }
        } finally {
            if (pendingConnect === deferred) {
                pendingConnect = null
            }
        }
    }

    suspend fun startWatchdog(ctx: Context): Boolean = withContext(Dispatchers.IO) {
        val appCtx = ctx.applicationContext
        val svc = ensureConnected(appCtx) ?: return@withContext false
        return@withContext try {
            svc.startWatchdog(appCtx.packageName, FloatingPetService::class.java.name)
            refreshStateSync(appCtx)
            true
        } catch (_: Throwable) {
            false
        }
    }

    suspend fun stopWatchdog(ctx: Context): Boolean = withContext(Dispatchers.IO) {
        val appCtx = ctx.applicationContext
        val svc = shellService ?: ensureConnected(appCtx)
        val stopped = try {
            svc?.stopWatchdog()
            true
        } catch (_: Throwable) {
            false
        }
        withContext(Dispatchers.Main) {
            runCatching {
                Shizuku.unbindUserService(userServiceArgs(appCtx), serviceConnection, true)
            }
        }
        shellService = null
        refreshStateSync(appCtx)
        stopped
    }

    suspend fun execCommand(ctx: Context, command: String): ShellResult = withContext(Dispatchers.IO) {
        val svc = ensureConnected(ctx)
            ?: return@withContext ShellResult(1, "Shizuku not connected")
        return@withContext try {
            val raw = svc.exec(command) ?: "EXIT:1\nNo output"
            val firstNewline = raw.indexOf('\n')
            val header = if (firstNewline >= 0) raw.substring(0, firstNewline) else raw
            val body = if (firstNewline >= 0) raw.substring(firstNewline + 1).trim() else ""
            val code = header.removePrefix("EXIT:").toIntOrNull() ?: 1
            ShellResult(code, body)
        } catch (e: Throwable) {
            ShellResult(1, e.message ?: "exec error")
        }
    }

    fun isShizukuInstalled(ctx: Context): Boolean {
        return try {
            ctx.packageManager.getPackageInfo(SHIZUKU_PKG, 0)
            true
        } catch (_: Throwable) {
            false
        }
    }
}
