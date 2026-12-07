// PhantomShade - Android offline system TextToSpeech feedback (#34)
// Respects master enabled flag and Do Not Disturb (DND).
package com.hwanshen.phantomshade.tts

import android.content.Context
import android.speech.tts.TextToSpeech
import java.util.Locale

class TtsSpeaker(context: Context) : TextToSpeech.OnInitListener {

    private val appContext = context.applicationContext
    private var tts: TextToSpeech? = null

    @Volatile
    private var ready: Boolean = false

    @Volatile
    var enabled: Boolean = false

    @Volatile
    var dnd: Boolean = false

    fun ensureInitialized() {
        if (tts != null) return
        try {
            tts = TextToSpeech(appContext, this)
        } catch (_: Throwable) {
            ready = false
        }
    }

    override fun onInit(status: Int) {
        ready = (status == TextToSpeech.SUCCESS)
        if (ready) {
            try {
                tts?.language = Locale.getDefault()
            } catch (_: Throwable) {
            }
        }
    }

    fun speak(text: String): Boolean {
        val clean = text.trim()
        if (clean.isEmpty() || !enabled || dnd) return false
        ensureInitialized()
        if (!ready) return false
        return try {
            tts?.speak(clean, TextToSpeech.QUEUE_FLUSH, null, "phantom-${System.currentTimeMillis()}") == TextToSpeech.SUCCESS
        } catch (_: Throwable) {
            false
        }
    }

    fun shutdown() {
        try {
            tts?.stop()
            tts?.shutdown()
        } catch (_: Throwable) {
        }
        tts = null
        ready = false
    }
}
