// 幻影 PhantomShade — sherpa-onnx Keyword Spotting JNI 介面
// 依 k2-fsa/sherpa-onnx 官方 kotlin-api 之 API 形狀重建。
// 骨架階段未內建 libsherpa-onnx-jni.so；導入官方 AAR 或 jniLibs 後即可運作。
package com.hwanshen.phantomshade.onnx

import android.content.res.AssetManager

data class FeatureConfig(
    var sampleRate: Int = 16000,
    var featureDim: Int = 80,
)

data class OnlineTransducerModelConfig(
    var tokens: String = "",
    var encoder: String = "",
    var decoder: String = "",
    var joiner: String = "",
)

data class OnlineModelConfig(
    var transducer: OnlineTransducerModelConfig = OnlineTransducerModelConfig(),
    var numThreads: Int = 1,
    var provider: String = "cpu",
    var debug: Boolean = false,
)

data class KeywordSpotterConfig(
    var featConfig: FeatureConfig = FeatureConfig(),
    var modelConfig: OnlineModelConfig = OnlineModelConfig(),
    var keywordsFile: String = "",
    var keywordsScore: Float = 1.0f,
    var keywordsThreshold: Float = 0.25f,
    var numTrailingBlanks: Int = 1,
)

data class KeywordResult(
    val keyword: String,
    val tokens: Array<String>,
    val timestamps: FloatArray,
)

class OnlineStream {
    var ptr: Long = 0

    fun acceptWaveform(samples: FloatArray, sampleRate: Int) =
        acceptWaveform(ptr, samples, sampleRate)

    fun release() {
        if (ptr != 0L) {
            delete(ptr)
            ptr = 0
        }
    }

    private external fun acceptWaveform(ptr: Long, samples: FloatArray, sampleRate: Int)
    private external fun delete(ptr: Long)
}

class KeywordSpotter(
    assetManager: AssetManager? = null,
    var config: KeywordSpotterConfig,
) {
    private var ptr: Long

    init {
        ptr = if (assetManager != null) {
            newFromAsset(assetManager, config)
        } else {
            newFromFile(config)
        }
        require(ptr != 0L) { "Invalid KeywordSpotterConfig: failed to create native spotter" }
    }

    protected fun finalize() {
        if (ptr != 0L) {
            delete(ptr)
            ptr = 0
        }
    }

    fun release() = finalize()

    /** 建立串流；keywords 可傳入運行時自訂詞（免重訓），如 "x iǎo yǐng @小影"。 */
    fun createStream(keywords: String = ""): OnlineStream {
        val p = createStream(ptr, keywords)
        require(p != 0L) { "Failed to create keyword spotter stream" }
        return OnlineStream().apply { ptr = p }
    }

    fun isReady(stream: OnlineStream): Boolean = isReady(ptr, stream.ptr)

    fun decode(stream: OnlineStream) = decode(ptr, stream.ptr)

    fun getResult(stream: OnlineStream): KeywordResult = getResult(ptr, stream.ptr)

    /** 命中關鍵詞後必須立即 reset。 */
    fun reset(stream: OnlineStream) = reset(ptr, stream.ptr)

    private external fun newFromAsset(assetManager: AssetManager, config: KeywordSpotterConfig): Long
    private external fun newFromFile(config: KeywordSpotterConfig): Long
    private external fun createStream(ptr: Long, keywords: String): Long
    private external fun isReady(ptr: Long, streamPtr: Long): Boolean
    private external fun decode(ptr: Long, streamPtr: Long)
    private external fun getResult(ptr: Long, streamPtr: Long): KeywordResult
    private external fun reset(ptr: Long, streamPtr: Long)
    private external fun delete(ptr: Long)
}
