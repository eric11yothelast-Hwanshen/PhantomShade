// 幻影 PhantomShade — 離線語音喚醒管理器
// 呼叫流程依 k2-fsa/sherpa-onnx 官方 android/SherpaOnnxKws 範例：
// AudioRecord(16bit PCM) → /32768 轉 float → KeywordSpotter stream → 命中即 reset。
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
import com.hwanshen.phantomshade.onnx.OnlineModelConfig
import com.hwanshen.phantomshade.onnx.OnlineTransducerModelConfig

object VoiceWakeManager {

    @Volatile
    var nativeAvailable: Boolean = false
        private set

    @Volatile
    private var running: Boolean = false

    private var thread: Thread? = null

    init {
        // 骨架階段尚未內建 libsherpa-onnx-jni.so；
        // 導入官方 AAR / jniLibs 後此檢查即自動通過。
        try {
            System.loadLibrary("sherpa-onnx-jni")
            nativeAvailable = true
        } catch (t: Throwable) {
            nativeAvailable = false
        }
    }

    @SuppressLint("MissingPermission")
    fun start(context: Context, onKeyword: (String) -> Unit, onError: (String) -> Unit): Boolean {
        val appContext = context.applicationContext
        if (!nativeAvailable) {
            onError("未找到 sherpa-onnx 原生庫（libsherpa-onnx-jni.so）")
            return false
        }
        if (ContextCompat.checkSelfPermission(appContext, Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED
        ) {
            onError("需要麥克風權限")
            return false
        }
        if (running) return true
        running = true

        thread = Thread {
            var record: AudioRecord? = null
            var stream: com.hwanshen.phantomshade.onnx.OnlineStream? = null
            var kws: KeywordSpotter? = null
            try {
                // 模型與 keywords.txt 置於 assets/；路徑未來由設定頁提供
                val config = KeywordSpotterConfig(
                    featConfig = FeatureConfig(sampleRate = 16000, featureDim = 80),
                    modelConfig = OnlineModelConfig(
                        transducer = OnlineTransducerModelConfig(
                            tokens = "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01-mobile/tokens.txt",
                            encoder = "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01-mobile/encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
                            decoder = "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01-mobile/decoder-epoch-12-avg-2-chunk-16-left-64.onnx",
                            joiner = "sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01-mobile/joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
                        ),
                        numThreads = 2,
                        provider = "cpu",
                    ),
                    keywordsFile = "keywords.txt",
                    keywordsScore = 1.0f,
                    keywordsThreshold = 0.25f,
                    numTrailingBlanks = 1,
                )
                kws = KeywordSpotter(assetManager = appContext.assets, config = config)
                stream = kws.createStream()

                val sampleRate = 16000
                val minBuf = AudioRecord.getMinBufferSize(
                    sampleRate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT
                )
                record = AudioRecord(
                    MediaRecorder.AudioSource.MIC,
                    sampleRate,
                    AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT,
                    minBuf * 2,
                )
                record.startRecording()
                val buffer = ShortArray((0.1 * sampleRate).toInt())

                while (running) {
                    val ret = record.read(buffer, 0, buffer.size)
                    if (ret > 0) {
                        val samples = FloatArray(ret) { buffer[it] / 32768.0f }
                        stream.acceptWaveform(samples, sampleRate)
                        while (kws.isReady(stream)) {
                            kws.decode(stream)
                            val keyword = kws.getResult(stream).keyword
                            if (keyword.isNotBlank()) {
                                kws.reset(stream) // 命中後必須立即 reset
                                onKeyword(keyword)
                            }
                        }
                    }
                }
            } catch (t: Throwable) {
                onError("語音喚醒初始化失敗：${t.message}")
            } finally {
                running = false
                try { record?.stop() } catch (_: Exception) {}
                try { record?.release() } catch (_: Exception) {}
                try { stream?.release() } catch (_: Exception) {}
                try { kws?.release() } catch (_: Exception) {}
            }
        }.apply { start() }
        return true
    }

    fun stop() {
        running = false
    }
}
