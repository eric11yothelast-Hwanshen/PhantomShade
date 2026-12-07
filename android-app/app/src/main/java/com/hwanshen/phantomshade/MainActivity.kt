// PhantomShade - main control console (Kotlin + Jetpack Compose)
//
// v0.2.0 (PhantomCheck feature port):
// - 3-step onboarding guide card (shown on first launch, SharedPreferences "onboarded")
// - Dark/light theme toggle (pref "darkTheme", default dark)
// - Settings card: autostart-on-boot switch (pref "autostartEnabled" -> BootReceiver),
//   clipboard sync switch (linkClient.clipboardSyncEnabled, default off)
// - Clearable event history; "Report battery" one-tap device.status send
// - Persisted update channel preference (pref "updateChannel")
//
// v0.1.1 fixes (kept):
// - enableEdgeToEdge + safeDrawing insets (not covered by the notch)
// - Section cards, one-tap mDNS scan with auto-connect, connection status light,
//   exponential-backoff reconnect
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
        enableEdgeToEdge() // targetSdk 35: content draws under system bars, handle insets ourselves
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

        // ── onboarding (first launch) ────────────────────────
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

        // mDNS scan timeout (stop and hint after 8 seconds with no discovery)
        val mdnsScanTimeout = remember {
            Runnable {
                if (scanning) {
                    scanning = false
                    linkEvents.add(0, "mDNS found no desktop: make sure the Windows app is running and the phone is on the same Wi-Fi")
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
                    linkEvents.add(0, "mDNS found \"$name\" -> $h:$p, connecting...")
                    linkClient.connect("ws://$h:$p")
                    connecting = true
                },
                onError = { e ->
                    scanning = false
                    linkEvents.add(0, "mDNS error: $e")
                },
            )
        }

        // Floating pet commands -> forwarded to the Windows desktop over WebSocket (voice.command)
        LaunchedEffect(linkClient) {
            CommandBus.handler = { cmd ->
                if (linkClient.connected) {
                    linkClient.sendVoiceCommand(cmd)
                    linkEvents.add(0, "Command sent: $cmd")
                } else {
                    linkEvents.add(0, "Not connected, command not forwarded: $cmd (link the Windows desktop from the console first)")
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

        // ── root layout: safeDrawing insets avoid the notch and system bars ──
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
                    Text("PhantomShade", style = MaterialTheme.typography.headlineMedium)
                    Text(
                        "AI agent-aware desktop pet × offline voice wake hub · v${Version.APP_VERSION}",
                        style = MaterialTheme.typography.bodySmall
                    )
                }
                OutlinedButton(onClick = onToggleTheme) {
                    Text(if (darkTheme) "☀ Light" else "🌙 Dark")
                }
            }

            // ── floating pet ──────────────────────────
            SectionCard("Floating Pet") {
                Text(
                    if (overlayGranted) "Overlay permission: granted ✅" else "Overlay permission: not granted ❌ (the pet cannot show)"
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = {
                        context.startActivity(
                            Intent(
                                Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
                                Uri.parse("package:${context.packageName}")
                            )
                        )
                    }) { Text("Request permission") }
                    OutlinedButton(onClick = { overlayGranted = Settings.canDrawOverlays(context) }) {
                        Text("Recheck")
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
                    }) { Text("Start floating pet") }
                    OutlinedButton(onClick = {
                        context.stopService(Intent(context, FloatingPetService::class.java))
                        serviceRunning = false
                    }) { Text("Stop") }
                }
                Text(if (serviceRunning) "Pet running 👻 (drag to move · edge-snap dimming · double-click to command)" else "Pet not started")
            }

            // ── voice wake ────────────────────────────
            SectionCard("Offline Voice Wake (sherpa-onnx KWS)") {
                Text(
                    if (VoiceWakeManager.nativeAvailable)
                        "Native library loaded ✅ (models in assets/; keywords.txt allows custom wake words without retraining)"
                    else
                        "libsherpa-onnx-jni.so not bundled yet; wake activates once the AAR is integrated"
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(enabled = VoiceWakeManager.nativeAvailable, onClick = {
                        voiceRunning = VoiceWakeManager.start(
                            context,
                            onKeyword = { kw -> linkEvents.add(0, "🎙 Wake word detected: $kw") },
                            onError = { e -> linkEvents.add(0, "⚠ $e") },
                        )
                    }) { Text("Start wake") }
                    OutlinedButton(onClick = {
                        VoiceWakeManager.stop()
                        voiceRunning = false
                    }) { Text("Stop") }
                }
                Text(if (voiceRunning) "Listening for the wake word..." else "Not started")
            }

            // ── cross-device link ──────────────────────
            SectionCard("Link Windows Desktop (WebSocket)") {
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
                            connected -> "Connected ✅"
                            connecting -> "Connecting..."
                            else -> "Not connected"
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
                            linkEvents.add(0, "Enter the IP first, or tap Scan to discover automatically")
                        } else {
                            linkClient.connect("ws://$host:$port")
                            connecting = true
                        }
                    }) { Text("Connect") }
                    OutlinedButton(onClick = {
                        scanning = true
                        linkEvents.add(0, "mDNS scanning... (must be on the same Wi-Fi as the desktop)")
                        mdns.start()
                        mainHandler.postDelayed(mdnsScanTimeout, 8000)
                    }) { Text(if (scanning) "Scanning..." else "Scan") }
                    OutlinedButton(onClick = {
                        linkClient.close()
                        connecting = false
                    }) { Text("Disconnect") }
                }
                Text(
                    "Hint: if the connection fails, check ① the desktop app is running and the firewall allows it ② same Wi-Fi ③ correct IP/port",
                    style = MaterialTheme.typography.bodySmall
                )
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text("Recent events:", style = MaterialTheme.typography.labelLarge)
                    OutlinedButton(onClick = { linkEvents.clear() }) { Text("Clear") }
                }
                linkEvents.take(8).forEach { e -> Text("· $e", style = MaterialTheme.typography.bodySmall) }
            }

            // ── settings ──────────────────────────────
            SectionCard("Settings") {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("Autostart floating pet on boot", style = MaterialTheme.typography.bodyMedium)
                        Text(
                            "Summon the pet automatically after a reboot (needs overlay permission)",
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
                        Text("Receive desktop clipboard", style = MaterialTheme.typography.bodyMedium)
                        Text(
                            "Write to the phone clipboard when the desktop runs 'copy to phone' (default off)",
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
                            linkEvents.add(0, "Battery and charging status reported to the desktop")
                        } else {
                            linkEvents.add(0, "Not connected: link the Windows desktop before reporting battery")
                        }
                    }) { Text("Report battery") }
                }
            }

            // ── about & updates ───────────────────────
            SectionCard("About & Updates") {
                Text("PhantomShade v${Version.APP_VERSION}", style = MaterialTheme.typography.bodyLarge)
                Text(Version.REPO_URL, style = MaterialTheme.typography.bodySmall)
                OutlinedButton(onClick = {
                    updateChannel = if (updateChannel == "stable") "beta" else "stable"
                    prefs.edit().putString("updateChannel", updateChannel).apply()
                }) {
                    Text(
                        if (updateChannel == "stable") "Update channel: Stable (tap to switch)"
                        else "Update channel: Beta (tap to switch)"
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
                                info == null -> "⚠ Update check failed (offline or GitHub rate limit)"
                                info.isNewer -> "🎉 New version ${info.latest} available"
                                else -> "✅ Up to date (v${Version.APP_VERSION})"
                            }
                            checkingUpdate = false
                        }.start()
                    }) { Text(if (checkingUpdate) "Checking..." else "Check for Updates") }
                    OutlinedButton(onClick = {
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(Version.RELEASES_URL)))
                    }) { Text("Open downloads page") }
                }
                updateResult?.let { Text(it, style = MaterialTheme.typography.bodyMedium) }
            }

            Spacer(modifier = Modifier.height(24.dp))
        }
    }

    // ── 3-step onboarding guide card (same spirit as PhantomCheck FirstRunGuide) ──
    @Composable
    private fun OnboardingCard(step: Int, onNext: () -> Unit, onSkip: () -> Unit) {
        val titles = listOf("Welcome to PhantomShade 👻", "Install the desktop pet on your PC", "Turn your phone into a remote")
        val bodies = listOf(
            "PhantomShade = an AI desktop pet on your PC + a remote on your phone.\n" +
                "The desktop pet reflects your AI agent's state in real time (thinking / coding / waiting for confirmation); the phone can send commands remotely, find itself, and pass the clipboard.",
            "Download the Windows build (PhantomShade.exe) from GitHub Releases and double-click to run it.\n" +
                "Keep the phone and the PC on the same Wi-Fi; click 'Allow' on the Windows firewall prompt the first time.",
            "Back on the main screen, tap 'Scan' and the phone will find your PC and connect automatically.\n" +
                "Then enable 'Floating Pet' to keep a pet on your phone's home screen, or 'Voice Wake' to summon it by voice.",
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
                        "Step ${step + 1} / 3",
                        style = MaterialTheme.typography.labelLarge,
                        color = MaterialTheme.colorScheme.primary
                    )
                    Text(titles[step], style = MaterialTheme.typography.headlineSmall)
                    Text(bodies[step], style = MaterialTheme.typography.bodyMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = onNext) {
                            Text(if (step < 2) "Next" else "Get started 🎉")
                        }
                        OutlinedButton(onClick = onSkip) { Text("Skip") }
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
