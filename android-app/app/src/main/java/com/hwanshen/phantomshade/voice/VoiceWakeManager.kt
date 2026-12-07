// PhantomShade - Android offline voice wake + VAD + ASR manager (#32, #33)
// Call flow follows k2-fsa/sherpa-onnx android KWS + VAD + OfflineRecognizer examples:
// AudioRecord(16kHz PCM16) -> float32 -> KeywordSpotter (filesDir/models/) ->
// on hit: Silero VAD (same AudioRecord) -> OfflineRecognizer (SenseVoice) ->
// AliasNormalizer -> onCommand(text, asrMode).
package com.hwanshen.phantomshade.voice

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import androidx.core.content.ContextCompat
import com.hwanshen.phantomshade.onnx.FeatureConfig
import com.hwanshen.phantomshade.onnx.KeywordSpotter
import com.hwanshen.phantomshade.onnx.KeywordSpotterConfig
import com.hwanshen.phantomshade.onnx.OfflineModelConfig
import com.hwanshen.phantomshade.onnx.OfflineRecognizer
import com.hwanshen.phantomshade.onnx.OfflineRecognizerConfig
import com.hwanshen.phantomshade.onnx.OfflineSenseVoiceModelConfig
import com.hwanshen.phantomshade.onnx.OnlineModelConfig
import com.hwanshen.phantomshade.onnx.OnlineTransducerModelConfig
import com.hwanshen.phantomshade.onnx.SileroVadModelConfig
import com.hwanshen.phantomshade.onnx.Vad
import com.hwanshen.phantomshade.onnx.VadModelConfig
import java.io.File
import kotlin.math.sqrt

enum class AsrMode {
    FORWARD_DESKTOP,
    LOCAL,
}

data class ResolvedKwsFiles(
    val tokens: String,
    val encoder: String,
    val decoder: String,
    val joiner: String,
    val keywordsFile: String,
)

data class ResolvedAsrFiles(
    val tokens: String,
    val model: String,
    val vadModel: String?,
)

object VoiceWakeManager {

    private const val SAMPLE_RATE = 16000
    private const val MAX_SPEECH_MS = 12_000L

    @Volatile
    var nativeAvailable: Boolean = false
        private set

    @Volatile
    private var running: Boolean = false

    private var thread: Thread? = null

    init {
        try {
            System.loadLibrary("sherpa-onnx-jni")
            nativeAvailable = true
        } catch (_: Throwable) {
            nativeAvailable = false
        }
    }

    fun modelsDir(context: Context): File = File(context.applicationContext.filesDir, "models")

    /** Locate extracted KWS files under filesDir/models/. Returns null if not yet installed. */
    fun resolveKwsFiles(modelsRoot: File): ResolvedKwsFiles? {
        if (!modelsRoot.isDirectory) return null
        val candidates = buildList {
            add(modelsRoot)
            modelsRoot.listFiles()?.filter { it.isDirectory }?.sortedBy { it.name }?.let { addAll(it) }
        }
        for (dir in candidates) {
            val tokens = File(dir, "tokens.txt")
            if (!tokens.isFile) continue
            val files = dir.listFiles()?.filter { it.isFile } ?: continue
            val enc = files.firstOrNull { it.name.startsWith("encoder") && it.name.endsWith(".onnx") } ?: continue
            val dec = files.firstOrNull { it.name.startsWith("decoder") && it.name.endsWith(".onnx") } ?: continue
            val joi = files.firstOrNull { it.name.startsWith("joiner") && it.name.endsWith(".onnx") } ?: continue
            val kw = File(modelsRoot, "keywords.txt").takeIf { it.isFile }
                ?: File(dir, "keywords.txt").takeIf { it.isFile }
                ?: File(dir, "test_wavs/keywords.txt").takeIf { it.isFile }
                ?: continue
            return ResolvedKwsFiles(
                tokens = tokens.absolutePath,
                encoder = enc.absolutePath,
                decoder = dec.absolutePath,
                joiner = joi.absolutePath,
                keywordsFile = kw.absolutePath,
            )
        }
        return null
    }

    /** Locate extracted SenseVoice ASR + optional Silero VAD files under filesDir/models/. */
    fun resolveAsrFiles(modelsRoot: File): ResolvedAsrFiles? {
        if (!modelsRoot.isDirectory) return null
        val vad = File(modelsRoot, "silero_vad.onnx").takeIf { it.isFile }?.absolutePath
        val candidates = buildList {
            add(modelsRoot)
            modelsRoot.listFiles()?.filter { it.isDirectory }?.sortedBy { it.name }?.let { addAll(it) }
        }
        for (dir in candidates) {
            val tokens = File(dir, "tokens.txt")
            val model = File(dir, "model.int8.onnx").takeIf { it.isFile }
                ?: File(dir, "model.onnx").takeIf { it.isFile }
            if (tokens.isFile && model != null) {
                return ResolvedAsrFiles(
                    tokens = tokens.absolutePath,
                    model = model.absolutePath,
                    vadModel = vad,
                )
            }
        }
        return null
    }

    @SuppressLint("MissingPermission")
    fun start(
        context: Context,
        onKeyword: (String) -> Unit,
        onError: (String) -> Unit,
        onAsrResult: ((text: String, mode: AsrMode) -> Unit)? = null,
        asrModeProvider: () -> AsrMode = { AsrMode.FORWARD_DESKTOP },
        aliasesProvider: () -> Map<String, String> = { emptyMap() },
    ): Boolean {
        val appContext = context.applicationContext
        if (!nativeAvailable) {
            onError("sherpa-onnx native library not found (libsherpa-onnx-jni.so)")
            return false
        }
        if (ContextCompat.checkSelfPermission(appContext, Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED
        ) {
            onError("Microphone permission is required")
            return false
        }
        val root = modelsDir(appContext)
        val kwsFiles = resolveKwsFiles(root)
        if (kwsFiles == null) {
            onError("KWS model not installed yet — download it from Settings > Voice Models")
            return false
        }
        if (running) return true
        running = true

        thread = Thread({
            var record: AudioRecord? = null
            var stream: com.hwanshen.phantomshade.onnx.OnlineStream? = null
            var kws: KeywordSpotter? = null
            var vad: Vad? = null
            var asr: OfflineRecognizer? = null
            try {
                val config = KeywordSpotterConfig(
                    featConfig = FeatureConfig(sampleRate = SAMPLE_RATE, featureDim = 80),
                    modelConfig = OnlineModelConfig(
                        transducer = OnlineTransducerModelConfig(
                            tokens = kwsFiles.tokens,
                            encoder = kwsFiles.encoder,
                            decoder = kwsFiles.decoder,
                            joiner = kwsFiles.joiner,
                        ),
                        numThreads = 2,
                        provider = "cpu",
                    ),
                    keywordsFile = kwsFiles.keywordsFile,
                    keywordsScore = 1.0f,
                    keywordsThreshold = 0.25f,
                    numTrailingBlanks = 1,
                )
                // Load directly from filesDir (assetManager = null)
                kws = KeywordSpotter(assetManager = null, config = config)
                stream = kws.createStream()

                // Optional offline ASR + Silero VAD from filesDir/models/
                val asrFiles = resolveAsrFiles(root)
                if (asrFiles != null) {
                    try {
                        asr = OfflineRecognizer(
                            assetManager = null,
                            config = OfflineRecognizerConfig(
                                featConfig = FeatureConfig(sampleRate = SAMPLE_RATE, featureDim = 80),
                                modelConfig = OfflineModelConfig(
                                    senseVoice = OfflineSenseVoiceModelConfig(
                                        model = asrFiles.model,
                                        useInverseTextNormalization = true,
                                    ),
                                    tokens = asrFiles.tokens,
                                    numThreads = 2,
                                    provider = "cpu",
                                ),
                            ),
                        )
                        if (asrFiles.vadModel != null) {
                            vad = Vad(
                                assetManager = null,
                                config = VadModelConfig(
                                    sileroVadModelConfig = SileroVadModelConfig(
                                        model = asrFiles.vadModel,
                                        threshold = 0.5f,
                                        minSilenceDuration = 0.5f,
                                        minSpeechDuration = 0.25f,
                                        maxSpeechDuration = 12.0f,
                                    ),
                                    sampleRate = SAMPLE_RATE,
                                    numThreads = 1,
                                    provider = "cpu",
                                ),
                            )
                        }
                    } catch (_: Throwable) {
                        // Graceful degradation: KWS continues even if ASR/VAD init fails
                        asr?.release()
                        vad?.release()
                        asr = null
                        vad = null
                    }
                }

                val minBuf = AudioRecord.getMinBufferSize(
                    SAMPLE_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                )
                record = AudioRecord(
                    MediaRecorder.AudioSource.MIC,
                    SAMPLE_RATE,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    maxOf(minBuf * 2, SAMPLE_RATE / 2),
                )
                record.startRecording()
                val buffer = ShortArray((0.1 * SAMPLE_RATE).toInt())

                var capturingAsr = false
                var captureStartMs = 0L
                val fallbackBuffer = ArrayList<Float>(SAMPLE_RATE * 4)
                var silentChunks = 0

                while (running) {
                    val ret = record.read(buffer, 0, buffer.size)
                    if (ret <= 0) continue
                    val samples = FloatArray(ret) { buffer[it] / 32768.0f }

                    if (capturingAsr && asr != null) {
                        var speechSegment: FloatArray? = null
                        val activeVad = vad
                        if (activeVad != null) {
                            activeVad.acceptWaveform(samples)
                            if (!activeVad.empty()) {
                                speechSegment = activeVad.front().samples
                                activeVad.pop()
                            } else if (System.currentTimeMillis() - captureStartMs >= MAX_SPEECH_MS) {
                                activeVad.flush()
                                if (!activeVad.empty()) {
                                    speechSegment = activeVad.front().samples
                                    activeVad.pop()
                                }
                                capturingAsr = false
                            }
                        } else {
                            // Lightweight energy fallback when silero_vad.onnx is not installed
                            for (s in samples) fallbackBuffer.add(s)
                            val rms = computeRms(samples)
                            if (rms < 0.03f) silentChunks++ else silentChunks = 0
                            val elapsed = System.currentTimeMillis() - captureStartMs
                            if ((silentChunks >= 5 && fallbackBuffer.size >= SAMPLE_RATE / 4) || elapsed >= MAX_SPEECH_MS) {
                                speechSegment = fallbackBuffer.toFloatArray()
                                fallbackBuffer.clear()
                                silentChunks = 0
                            }
                        }

                        if (speechSegment != null && speechSegment.isNotEmpty()) {
                            capturingAsr = false
                            val offStream = asr.createStream()
                            try {
                                offStream.acceptWaveform(speechSegment, SAMPLE_RATE)
                                asr.decode(offStream)
                                val rawText = asr.getResult(offStream).text.trim()
                                if (rawText.isNotEmpty()) {
                                    val normalized = AliasNormalizer.normalize(rawText, aliasesProvider())
                                    onAsrResult?.invoke(normalized, asrModeProvider())
                                }
                            } finally {
                                offStream.release()
                            }
                        }
                        continue
                    }

                    stream.acceptWaveform(samples, SAMPLE_RATE)
                    while (kws.isReady(stream)) {
                        kws.decode(stream)
                        val keyword = kws.getResult(stream).keyword
                        if (keyword.isNotBlank()) {
                            kws.reset(stream) // must reset immediately after a hit
                            onKeyword(keyword)
                            if (asr != null) {
                                capturingAsr = true
                                captureStartMs = System.currentTimeMillis()
                                fallbackBuffer.clear()
                                silentChunks = 0
                                vad?.reset()
                            }
                        }
                    }
                }
            } catch (t: Throwable) {
                onError("Voice wake initialization failed: ${t.message}")
            } finally {
                running = false
                try { record?.stop() } catch (_: Exception) {}
                try { record?.release() } catch (_: Exception) {}
                try { stream?.release() } catch (_: Exception) {}
                try { kws?.release() } catch (_: Exception) {}
                try { vad?.release() } catch (_: Exception) {}
                try { asr?.release() } catch (_: Exception) {}
            }
        }, "phantom-voice-android").apply { start() }
        return true
    }

    fun stop() {
        running = false
        val t = thread
        thread = null
        if (t != null && t.isAlive && Thread.currentThread() !== t) {
            try {
                t.join(2000L)
            } catch (_: InterruptedException) {
            }
        }
    }

    private fun computeRms(samples: FloatArray): Float {
        if (samples.isEmpty()) return 0f
        var sum = 0.0
        for (s in samples) sum += (s * s).toDouble()
        return sqrt(sum / samples.size).toFloat()
    }
}
