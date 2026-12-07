"""背景語音喚醒執行緒：sherpa-onnx 開放詞彙 Keyword Spotting。

標準呼叫流程參考 k2-fsa/sherpa-onnx 官方範例
（python-api-examples/keyword-spotter-from-microphone.py）：

    kws = sherpa_onnx.KeywordSpotter(tokens=..., encoder=..., decoder=...,
                                     joiner=..., keywords_file=...,
                                     keywords_threshold=0.25, keywords_score=1.0)
    stream = kws.create_stream()
    with sd.InputStream(channels=1, dtype="float32", samplerate=16000) as mic:
        while running:
            samples, _ = mic.read(int(0.1 * 16000))   # 0.1s blocking read
            stream.accept_waveform(16000, samples.reshape(-1))
            while kws.is_ready(stream):
                kws.decode_stream(stream)
                result = kws.get_result(stream)
                if result:
                    kws.reset_stream(stream)          # 命中後必須 reset
                    on_keyword(result)

自訂喚醒詞不需重訓模型：keywords.txt 每行一個詞組，
token（拼音聲母韻母）以空格分隔，例如：
    x iǎo yǐng @小影
    āi jìng lín @幻影精靈
模型下載：https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models/index.html

骨架階段：偵測到喚醒詞後僅回呼 on_keyword（顯示氣泡）。
TODO: 喚醒後進入 VAD (Silero VAD) 錄音 → 離線 ASR → 正則/意圖匹配 → 執行本地指令。
"""
from __future__ import annotations

import logging
import threading
from typing import Callable

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
CHUNK_S = 0.1


class VoiceWakeThread(threading.Thread):
    """需 pip install sherpa-onnx sounddevice；未安裝時自動停用。"""

    def __init__(
        self,
        cfg: dict,
        on_keyword: Callable[[str], None],
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(daemon=True, name="phantom-voice")
        self.cfg = cfg.get("voice", {})
        self.on_keyword = on_keyword
        self.on_error = on_error
        self._running = threading.Event()

    def start_wake(self) -> bool:
        if not self.cfg.get("enabled"):
            return False
        if not self._check_deps():
            msg = "voice wake disabled: pip install sherpa-onnx sounddevice"
            log.warning(msg)
            if self.on_error:
                self.on_error(msg)
            return False
        self._running.set()
        self.start()
        return True

    def stop(self) -> None:
        self._running.clear()

    @staticmethod
    def _check_deps() -> bool:
        try:
            import sherpa_onnx  # noqa: F401
            import sounddevice  # noqa: F401
            return True
        except Exception:
            return False

    def run(self) -> None:
        try:
            import sherpa_onnx
            import sounddevice as sd
        except Exception:
            return

        v = self.cfg
        try:
            kws = sherpa_onnx.KeywordSpotter(
                tokens=v.get("tokens", ""),
                encoder=v.get("encoder", ""),
                decoder=v.get("decoder", ""),
                joiner=v.get("joiner", ""),
                keywords_file=v.get("keywordsFile", ""),
                num_threads=2,
                keywords_score=float(v.get("keywordsScore", 1.0)),
                keywords_threshold=float(v.get("keywordsThreshold", 0.25)),
                num_trailing_blanks=int(v.get("numTrailingBlanks", 1)),
                provider="cpu",
            )
        except Exception:
            log.exception("KeywordSpotter init failed")
            if self.on_error:
                self.on_error("喚醒模型載入失敗，請檢查 config.json 的 voice 路徑")
            return

        log.info("voice wake started")
        stream = kws.create_stream()
        chunk = int(CHUNK_S * SAMPLE_RATE)
        try:
            with sd.InputStream(channels=1, dtype="float32", samplerate=SAMPLE_RATE) as mic:
                while self._running.is_set():
                    samples, _ = mic.read(chunk)
                    stream.accept_waveform(SAMPLE_RATE, samples.reshape(-1))
                    while kws.is_ready(stream):
                        kws.decode_stream(stream)
                        result = kws.get_result(stream)
                        if result:
                            kws.reset_stream(stream)  # 命中後必須立即 reset
                            log.info("keyword detected: %s", result)
                            try:
                                self.on_keyword(str(result))
                            except Exception:
                                log.exception("on_keyword callback failed")
        except Exception:
            log.exception("voice loop crashed")
        finally:
            log.info("voice wake stopped")
