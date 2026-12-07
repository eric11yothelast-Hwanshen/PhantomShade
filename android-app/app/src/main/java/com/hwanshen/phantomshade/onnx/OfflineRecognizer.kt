// PhantomShade - sherpa-onnx OfflineRecognizer JNI interface (SenseVoice / Transducer)
// Matches the official k2-fsa/sherpa-onnx kotlin-api shape and supports loading from filesDir.
package com.hwanshen.phantomshade.onnx

import android.content.res.AssetManager

data class OfflineSenseVoiceModelConfig(
    var model: String = "",
    var language: String = "",
    var useInverseTextNormalization: Boolean = true,
)

data class OfflineTransducerModelConfig(
    var encoder: String = "",
    var decoder: String = "",
    var joiner: String = "",
)

data class OfflineModelConfig(
    var transducer: OfflineTransducerModelConfig = OfflineTransducerModelConfig(),
    var senseVoice: OfflineSenseVoiceModelConfig = OfflineSenseVoiceModelConfig(),
    var tokens: String = "",
    var numThreads: Int = 2,
    var debug: Boolean = false,
    var provider: String = "cpu",
    var modelType: String = "",
)

data class OfflineRecognizerConfig(
    var featConfig: FeatureConfig = FeatureConfig(),
    var modelConfig: OfflineModelConfig = OfflineModelConfig(),
    var decodingMethod: String = "greedy_search",
    var maxActivePaths: Int = 4,
)

data class OfflineRecognizerResult(
    val text: String,
    val tokens: Array<String> = emptyArray(),
    val timestamps: FloatArray = floatArrayOf(),
    val lang: String = "",
)

class OfflineStream(var ptr: Long) {
    fun acceptWaveform(samples: FloatArray, sampleRate: Int) =
        acceptWaveform(ptr, samples, sampleRate)

    fun release() {
        if (ptr != 0L) {
            delete(ptr)
            ptr = 0L
        }
    }

    private external fun acceptWaveform(ptr: Long, samples: FloatArray, sampleRate: Int)
    private external fun delete(ptr: Long)
}

class OfflineRecognizer(
    assetManager: AssetManager? = null,
    val config: OfflineRecognizerConfig,
) {
    private var ptr: Long = if (assetManager != null) {
        newFromAsset(assetManager, config)
    } else {
        newFromFile(config)
    }

    init {
        require(ptr != 0L) { "Invalid OfflineRecognizerConfig: failed to create native recognizer" }
    }

    fun createStream(): OfflineStream {
        val p = createStream(ptr)
        require(p != 0L) { "Failed to create OfflineStream" }
        return OfflineStream(p)
    }

    fun decode(stream: OfflineStream) = decode(ptr, stream.ptr)

    fun getResult(stream: OfflineStream): OfflineRecognizerResult = getResult(stream.ptr)

    fun release() {
        if (ptr != 0L) {
            delete(ptr)
            ptr = 0L
        }
    }

    protected fun finalize() {
        release()
    }

    private external fun newFromAsset(assetManager: AssetManager, config: OfflineRecognizerConfig): Long
    private external fun newFromFile(config: OfflineRecognizerConfig): Long
    private external fun createStream(ptr: Long): Long
    private external fun decode(ptr: Long, streamPtr: Long)
    private external fun getResult(streamPtr: Long): OfflineRecognizerResult
    private external fun delete(ptr: Long)
}
