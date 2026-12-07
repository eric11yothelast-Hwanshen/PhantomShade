// 幻影 PhantomShade — 主控制台（Kotlin + Jetpack Compose）
//
// v0.2.0（幻訊搬運輪）：
// - 新手教學 3 步引導卡（首次啟動顯示，SharedPreferences onboarded）
// - 深淺主題切換（pref darkTheme，預設深色）
// - 設定卡：開機自啟精靈 Switch（pref autostartEnabled → BootReceiver）、
//   剪貼簿同步 Switch（linkClient.clipboardSyncEnabled，預設關閉）
// - 事件歷史可清除；「回報電量」一鍵送 device.status
// - 更新通道偏好持久化（pref updateChannel）
//
// v0.1.1 修復（保留）：
// - enableEdgeToEdge + safeDrawing insets（不被瀏海遮擋）
// - 分區卡片、mDNS 一鍵掃描自動連線、連線狀態指示燈、指數退避重連
package com.hwanshen.phantomshade

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.link.LinkClient
import com.hwanshen.phantomshade.link.MdnsDiscovery
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.voice.VoiceWakeManager

class MainActivity : ComponentActivity() {

    private val requestAudioPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge() // targetSdk 35：內容畫到系統列下，需自行處理 insets
        setContent {
            val context = LocalContext.current
            val prefs = remember { context.getSharedPreferences("phantomshade", Context.MODE_PRIVATE) }
            var darkTheme by remember { mutableStateOf(prefs.getBoolean("darkTheme", true)) }
            MaterialTheme(
                colorScheme = if (darkTheme) darkColorScheme() else lightColorScheme()
            ) {
                Surface(modifier = Modifier.fillMaxSize()) {
                    AppScreen(
                        darkTheme = darkTheme,
                        onToggleTheme = {
                            darkTheme = !darkTheme
                            prefs.edit().putBoolean("darkTheme", darkTheme).apply()
                        },
                    )
                }
            }
        }
    }

    @Composable
    private fun AppScreen(darkTheme: Boolean, onToggleTheme: () -> Unit) {
        val context = LocalContext.current
        val mainHandler = remember { Handler(Looper.getMainLooper()) }
        val prefs = remember { context.getSharedPreferences("phantomshade", Context.MODE_PRIVATE) }

        // ── 新手教學（首次啟動）────────────────────────────
        var showOnboarding by remember { mutableStateOf(!prefs.getBoolean("onboarded", false)) }
        var onboardingStep by remember { mutableStateOf(0) }
        if (showOnboarding) {
            OnboardingCard(
                step = onboardingStep,
                onNext = {
                    if (onboardingStep < 2) {
                        onboardingStep++
                    } else {
                        prefs.edit().putBoolean("onboarded", true).apply()
                        showOnboarding = false
                    }
                },
                onSkip = {
                    prefs.edit().putBoolean("onboarded", true).apply()
                    showOnboarding = false
                },
            )
            return
        }

        var overlayGranted by remember { mutableStateOf(Settings.canDrawOverlays(context)) }
        var serviceRunning by remember { mutableStateOf(false) }
        var voiceRunning by remember { mutableStateOf(false) }
        var host by remember { mutableStateOf("") }
        var port by remember { mutableStateOf("47826") }
        var connected by remember { mutableStateOf(false) }
        var connecting by remember { mutableStateOf(false) }
        var scanning by remember { mutableStateOf(false) }
        var updateChannel by remember { mutableStateOf(prefs.getString("updateChannel", "stable") ?: "stable") }
        var updateResult by remember { mutableStateOf<String?>(null) }
        var checkingUpdate by remember { mutableStateOf(false) }
        var autostartEnabled by remember { mutableStateOf(prefs.getBoolean("autostartEnabled", false)) }
        var clipboardSync by remember { mutableStateOf(prefs.getBoolean("clipboardSync", false)) }
        val linkEvents = remember { mutableStateListOf<String>() }

        val linkClient = remember {
            LinkClient(
                context,
                onEvent = { e -> linkEvents.add(0, e) },
                onStateChange = { ok ->
                    connected = ok
                    if (ok) connecting = false
                },
            ).apply { clipboardSyncEnabled = clipboardSync }
        }

        // mDNS 掃描逾時（8 秒沒發現就停止並提示）
        val mdnsScanTimeout = remember {
            Runnable {
                if (scanning) {
                    scanning = false
                    linkEvents.add(0, "mDNS 未發現電腦端：請確認 Windows 端已啟動、手機與電腦同一 Wi-Fi")
                }
            }
        }

        val mdns = remember {
            MdnsDiscovery(
                context,
                onResolved = { h, p, name ->
                    host = h
                    port = p.toString()
                    scanning = false
                    linkEvents.add(0, "mDNS 發現「$name」→ $h:$p，自動連線中…")
                    linkClient.connect("ws://$h:$p")
                    connecting = true
                },
                onError = { e ->
                    scanning = false
                    linkEvents.add(0, "mDNS 錯誤：$e")
                },
            )
        }

        // 懸浮精靈指令 → WebSocket 轉發至 Windows 桌面端（voice.command）
        LaunchedEffect(linkClient) {
            CommandBus.handler = { cmd ->
                if (linkClient.connected) {
                    linkClient.sendVoiceCommand(cmd)
                    linkEvents.add(0, "指令已送出：$cmd")
                } else {
                    linkEvents.add(0, "未連線，指令無法轉發：$cmd（請先在主控台連結 Windows 端）")
                }
            }
        }

        DisposableEffect(Unit) {
            onDispose {
                mainHandler.removeCallbacks(mdnsScanTimeout)
                mdns.stop()
                linkClient.close()
                CommandBus.handler = null
            }
        }

        // ── 根布局：safeDrawing insets 避開瀏海與系統列 ──────────
        Column(
            modifier = Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column {
                    Text("幻影 PhantomShade", style = MaterialTheme.typography.headlineMedium)
                    Text(
                        "AI Agent 狀態感知桌寵 × 離線語音喚醒中樞 · v${Version.APP_VERSION}",
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                OutlinedButton(onClick = onToggleTheme) {
                    Text(if (darkTheme) "☀ 淺色" else "🌙 深色")
                }
            }

            // ── 懸浮精靈 ────────────────────────────────
            SectionCard("懸浮精靈") {
                Text(
                    if (overlayGranted) "懸浮窗權限：已授予 ✅" else "懸浮窗權限：未授予 ❌（精靈無法顯示）"
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = {
                        context.startActivity(
                            Intent(
                                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                Uri.parse("package:${context.packageName}")
                            )
                        )
                    }) { Text("申請權限") }
                    OutlinedButton(onClick = { overlayGranted = Settings.canDrawOverlays(context) }) {
                        Text("重新檢查")
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = {
                        if (ContextCompat.checkSelfPermission(
                                context, Manifest.permission.RECORD_AUDIO
                            ) != PackageManager.PERMISSION_GRANTED
                        ) {
                            requestAudioPermission.launch(Manifest.permission.RECORD_AUDIO)
                        }
                        context.startService(Intent(context, FloatingPetService::class.java))
                        serviceRunning = true
                    }) { Text("啟動懸浮精靈") }
                    OutlinedButton(onClick = {
                        context.stopService(Intent(context, FloatingPetService::class.java))
                        serviceRunning = false
                    }) { Text("停止") }
                }
                Text(if (serviceRunning) "精靈運行中 👻（拖拽移動 · 貼邊半透明 · 雙擊下指令）" else "精靈未啟動")
            }

            // ── 語音喚醒 ────────────────────────────────
            SectionCard("離線語音喚醒（sherpa-onnx KWS）") {
                Text(
                    if (VoiceWakeManager.nativeAvailable)
                        "原生庫已載入 ✅（模型置於 assets/，keywords.txt 免重訓自訂喚醒詞）"
                    else
                        "尚未內建 libsherpa-onnx-jni.so，喚醒功能待導入 AAR 後啟用"
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(enabled = VoiceWakeManager.nativeAvailable, onClick = {
                        voiceRunning = VoiceWakeManager.start(
                            context,
                            onKeyword = { kw -> linkEvents.add(0, "🎙 喚醒詞命中：$kw") },
                            onError = { e -> linkEvents.add(0, "⚠ $e") },
                        )
                    }) { Text("啟動喚醒") }
                    OutlinedButton(onClick = {
                        VoiceWakeManager.stop()
                        voiceRunning = false
                    }) { Text("停止") }
                }
                Text(if (voiceRunning) "喚醒監聽中…" else "未啟動")
            }

            // ── 跨端連結 ────────────────────────────────
            SectionCard("連結 Windows 桌面端（WebSocket）") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Box(
                        modifier = Modifier
                            .size(10.dp)
                            .clip(CircleShape)
                            .background(
                                when {
                                    connected -> Color(0xFF34D399)
                                    connecting -> Color(0xFFFBBF24)
                                    else -> Color(0xFF94A3B8)
                                }
                            )
                    )
                    Text(
                        when {
                            connected -> "已連線 ✅"
                            connecting -> "連線中…"
                            else -> "未連線"
                        },
                        style = MaterialTheme.typography.labelLarge
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = host,
                        onValueChange = { host = it },
                        label = { Text("Windows IP") },
                        modifier = Modifier.weight(2f),
                        singleLine = true,
                    )
                    OutlinedTextField(
                        value = port,
                        onValueChange = { port = it },
                        label = { Text("Port") },
                        modifier = Modifier.weight(1f),
                        singleLine = true,
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = {
                        if (host.isBlank()) {
                            linkEvents.add(0, "請先輸入 IP 或點「掃描」自動發現")
                        } else {
                            linkClient.connect("ws://$host:$port")
                            connecting = true
                        }
                    }) { Text("連線") }
                    OutlinedButton(onClick = {
                        scanning = true
                        linkEvents.add(0, "mDNS 掃描中…（需與電腦同一 Wi-Fi）")
                        mdns.start()
                        mainHandler.postDelayed(mdnsScanTimeout, 8000)
                    }) { Text(if (scanning) "掃描中…" else "掃描") }
                    OutlinedButton(onClick = {
                        linkClient.close()
                        connecting = false
                    }) { Text("斷線") }
                }
                Text(
                    "提示：連不上時請確認 ① 電腦端已啟動且防火牆已允許 ② 同一 Wi-Fi ③ IP/Port 正確",
                    style = MaterialTheme.typography.bodySmall
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text("最近事件：", style = MaterialTheme.typography.labelLarge)
                    OutlinedButton(onClick = { linkEvents.clear() }) { Text("清除") }
                }
                linkEvents.take(8).forEach { e -> Text("· $e", style = MaterialTheme.typography.bodySmall) }
            }

            // ── 設定 ────────────────────────────────────
            SectionCard("設定") {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("開機自動啟動懸浮精靈", style = MaterialTheme.typography.bodyMedium)
                        Text(
                            "重開機後自動召喚精靈（需懸浮窗權限）",
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                    Switch(checked = autostartEnabled, onCheckedChange = {
                        autostartEnabled = it
                        prefs.edit().putBoolean("autostartEnabled", it).apply()
                    })
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("接收電腦剪貼簿", style = MaterialTheme.typography.bodyMedium)
                        Text(
                            "電腦端「複製到手機」時寫入手機剪貼簿（預設關閉）",
                            style = MaterialTheme.typography.bodySmall
                        )
                    }
                    Switch(checked = clipboardSync, onCheckedChange = {
                        clipboardSync = it
                        linkClient.clipboardSyncEnabled = it
                        prefs.edit().putBoolean("clipboardSync", it).apply()
                    })
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = {
                        if (linkClient.connected) {
                            linkClient.sendDeviceStatus()
                            linkEvents.add(0, "已回報電量與充電狀態給電腦端")
                        } else {
                            linkEvents.add(0, "未連線：請先連結 Windows 端再回報電量")
                        }
                    }) { Text("回報電量") }
                }
            }

            // ── 關於與更新 ──────────────────────────────
            SectionCard("關於與更新") {
                Text("幻影 PhantomShade v${Version.APP_VERSION}", style = MaterialTheme.typography.bodyLarge)
                Text(Version.REPO_URL, style = MaterialTheme.typography.bodySmall)
                OutlinedButton(onClick = {
                    updateChannel = if (updateChannel == "stable") "beta" else "stable"
                    prefs.edit().putString("updateChannel", updateChannel).apply()
                }) {
                    Text(
                        if (updateChannel == "stable") "更新通道：穩定版（點擊切換）"
                        else "更新通道：測試版（點擊切換）"
                    )
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(enabled = !checkingUpdate, onClick = {
                        checkingUpdate = true
                        updateResult = null
                        val channel = updateChannel
                        Thread {
                            val info = UpdateChecker.check(channel)
                            updateResult = when {
                                info == null -> "⚠ 檢查更新失敗（離線或 GitHub 限流）"
                                info.isNewer -> "🎉 有新版本 ${info.latest} 可下載"
                                else -> "✅ 已是最新版本（v${Version.APP_VERSION}）"
                            }
                            checkingUpdate = false
                        }.start()
                    }) { Text(if (checkingUpdate) "檢查中…" else "檢查更新") }
                    OutlinedButton(onClick = {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(Version.RELEASES_URL)))
                    }) { Text("打開下載頁") }
                }
                updateResult?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
            }

            Spacer(modifier = Modifier.height(24.dp))
        }
    }

    // ── 新手教學 3 步引導卡（幻訊 FirstRunGuide 同款精神）──────────
    @Composable
    private fun OnboardingCard(step: Int, onNext: () -> Unit, onSkip: () -> Unit) {
        val titles = listOf("歡迎使用幻影 👻", "在電腦上安裝桌寵", "把手機變成遙控器")
        val bodies = listOf(
            "幻影 = 電腦上的 AI 桌寵 + 手機上的遙控器。\n" +
                "電腦端會即時反映你的 AI Agent 狀態（思考中/寫程式/等待確認），手機端可以遠端下指令、找手機、傳剪貼簿。",
            "到 GitHub Releases 下載 Windows 版（PhantomShade.exe），安裝後雙擊開啟即可。\n" +
                "手機與電腦連同一個 Wi-Fi，電腦防火牆第一次要按「允許」。",
            "回到主畫面點「掃描」，手機會自動找到你的電腦並連線。\n" +
                "之後可以開啟「懸浮精靈」在手機桌面養寵物、開啟「語音喚醒」用喊的。",
        )
        Column(
            modifier = Modifier
                .fillMaxSize()
                .windowInsetsPadding(WindowInsets.safeDrawing)
                .verticalScroll(rememberScrollState())
                .padding(24.dp),
            verticalArrangement = Arrangement.Center
        ) {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Text(
                        "第 ${step + 1} / 3 步",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary
                    )
                    Text(titles[step], style = MaterialTheme.typography.headlineSmall)
                    Text(bodies[step], style = MaterialTheme.typography.bodyMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = onNext) {
                            Text(if (step < 2) "下一步" else "開始使用 🎉")
                        }
                        OutlinedButton(onClick = onSkip) { Text("略過") }
                    }
                }
            }
        }
    }

    @Composable
    private fun SectionCard(title: String, content: @Composable ColumnScope.() -> Unit) {
        Card(modifier = Modifier.fillMaxWidth()) {
            Column(
                modifier = Modifier.padding(16.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Text(title, style = MaterialTheme.typography.titleMedium)
                content()
            }
        }
    }
}
