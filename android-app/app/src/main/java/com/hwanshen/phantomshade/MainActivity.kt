// 幻影 PhantomShade — 主控制台（Kotlin + Jetpack Compose）
package com.hwanshen.phantomshade

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.link.LinkClient
import com.hwanshen.phantomshade.overlay.CommandBus
import com.hwanshen.phantomshade.overlay.FloatingPetService
import com.hwanshen.phantomshade.voice.VoiceWakeManager

class MainActivity : ComponentActivity() {

    private val requestAudioPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme {
                Surface(modifier = Modifier.fillMaxSize()) {
                    AppScreen()
                }
            }
        }
    }

    @Composable
    private fun AppScreen() {
        val context = LocalContext.current
        var overlayGranted by remember { mutableStateOf(Settings.canDrawOverlays(context)) }
        var serviceRunning by remember { mutableStateOf(false) }
        var voiceRunning by remember { mutableStateOf(false) }
        var host by remember { mutableStateOf("192.168.1.10") }
        var port by remember { mutableStateOf("47826") }
        val linkEvents = remember { mutableStateListOf<String>() }
        val linkClient = remember { LinkClient { e -> linkEvents.add(0, e) } }

        // 懸浮精靈指令 → WebSocket 轉發至 Windows 桌面端（voice.command）
        LaunchedEffect(linkClient) {
            CommandBus.handler = { cmd ->
                if (linkClient.connected) {
                    linkClient.sendVoiceCommand(cmd)
                }
                linkEvents.add(0, "指令：$cmd")
            }
        }

        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text("幻影 PhantomShade", style = MaterialTheme.typography.headlineMedium)
            Text("AI Agent 狀態感知桌寵 × 離線語音喚醒中樞", style = MaterialTheme.typography.bodySmall)

            // ── 懸浮精靈 ────────────────────────────────
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Text("懸浮精靈", style = MaterialTheme.typography.titleMedium)
                    Text(
                        if (overlayGranted) "懸浮窗權限：已授予 ✅" else "懸浮窗權限：未授予 ❌"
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
            }

            // ── 語音喚醒 ────────────────────────────────
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Text("離線語音喚醒（sherpa-onnx KWS）", style = MaterialTheme.typography.titleMedium)
                    Text(
                        if (VoiceWakeManager.nativeAvailable)
                            "原生庫已載入 ✅（模型置於 assets/，keywords.txt 免重訓自訂喚醒詞）"
                        else
                            "骨架階段：尚未內建 libsherpa-onnx-jni.so，喚醒功能待導入 AAR 後啟用"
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
            }

            // ── 跨端連結 ────────────────────────────────
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(
                    modifier = Modifier.padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Text("連結 Windows 桌面端（WebSocket）", style = MaterialTheme.typography.titleMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedTextField(
                            value = host,
                            onValueChange = { host = it },
                            label = { Text("IP") },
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
                            linkClient.connect("ws://$host:$port")
                        }) { Text("連線") }
                        OutlinedButton(onClick = { linkClient.close() }) { Text("斷線") }
                    }
                    Text("最近事件：", style = MaterialTheme.typography.labelLarge)
                    linkEvents.take(5).forEach { e -> Text("· $e", style = MaterialTheme.typography.bodySmall) }
                }
            }

            Spacer(modifier = Modifier.height(24.dp))
        }
    }
}
