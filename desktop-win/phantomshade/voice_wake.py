"""背景語音喚醒：sherpa-onnx 開放詞彙 Keyword Spotting + 麥克風串流。

API 依 k2-fsa/sherpa-onnx 官方範例驗證
（python-api-examples/keyword-spotter-from-microphone.py）：

    kws = sherpa_onnx.KeywordSpotter(tokens=..., encoder=..., decoder=...,
                                     joiner=..., keywords_file=...,
                                     num_threads=2, provider="cpu",
                                     keywords_score=1.0, keywords_threshold=0.25,
                                     num_trailing_blanks=1, max_active_paths=4)
    stream = kws.create_stream()
    with sd.InputStream(channels=1, dtype="float32", samplerate=16000) as mic:
        samples, _ = mic.read(1600)              # 0.1s blocking read
        stream.accept_waveform(16000, samples.reshape(-1))
        while kws.is_ready(stream):
            kws.decode_stream(stream)
            result = kws.get_result(stream)
            if result:
                kws.reset_stream(stream)          # 命中後必須立即 reset

模型路徑自動解析（model_downloader.resolve_model_paths）：
    models/keywords.txt（使用者自訂喚醒詞，免重訓）
模型未下載時不會閃退：start() 回傳 (False, "model")，
由 main.py 以氣泡審批提示一鍵下載（api.download_models）。
"""
from __future__ import annotations

import logging
import threading
from typing import Callable

from .model_downloader import default_models_dir, resolve_model_paths

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
CHUNK_S = 0.1

# start() 回傳的失敗原因代碼
REASON_OK = "ok"
REASON_RUNNING = "running"
REASON_DISABLED = "disabled"
REASON_DEPS = "deps"
REASON_MODEL = "model"


class VoiceWakeThread(threading.Thread):
    """單次喚醒執行緒（由 VoiceController 管理生命週期，可重啟）。"""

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
        self.last_message = ""

    @property
    def alive(self) -> bool:
        return self._running.is_set() and self.is_alive()

    def start_wake(self) -> tuple[bool, str]:
        """回傳 (成功?, 原因代碼)；失敗細節寫入 self.last_message。"""
        if not self.cfg.get("enabled", True):
            self.last_message = "voice.enabled = false（config.json）"
            return False, REASON_DISABLED
        if not self._check_deps():
            self.last_message = "缺少依賴：pip install sherpa-onnx sounddevice"
            return False, REASON_DEPS
        paths = self._resolve_paths()
        if paths is None:
            self.last_message = "喚醒模型尚未下載（models/ 內找不到 sherpa-onnx-kws-*）"
            return False, REASON_MODEL
        self._paths = paths
        self._running.set()
        self.start()
        return True, REASON_OK

    def stop(self) -> None:
        self._running.clear()

    def _resolve_paths(self) -> dict | None:
        v = self.cfg
        # 1) config.json 明確指定完整路徑時最優先
        if all(v.get(k) for k in ("tokens", "encoder", "decoder", "joiner")):
            return {
                "tokens": v["tokens"],
                "encoder": v["encoder"],
                "decoder": v["decoder"],
                "joiner": v["joiner"],
                "keywordsFile": v.get("keywordsFile", ""),
            }
        # 2) 自動探測 models/（可由 voice.modelsDir 覆寫）
        root = v.get("modelsDir") or default_models_dir()
        return resolve_model_paths(root)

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

        p = self._paths
        try:
            kws = sherpa_onnx.KeywordSpotter(
                tokens=p["tokens"],
                encoder=p["encoder"],
                decoder=p["decoder"],
                joiner=p["joiner"],
                num_threads=2,
                max_active_paths=4,
                keywords_file=p["keywordsFile"],
                keywords_score=float(self.cfg.get("keywordsScore", 1.0)),
                keywords_threshold=float(self.cfg.get("keywordsThreshold", 0.25)),
                num_trailing_blanks=int(self.cfg.get("numTrailingBlanks", 1)),
                provider="cpu",
            )
        except Exception:
            log.exception("KeywordSpotter init failed")
            if self.on_error:
                self.on_error("喚醒模型載入失敗，請檢查 config.json 的 voice 路徑")
            return

        log.info("voice wake started (keywords=%s)", p["keywordsFile"])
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


class VoiceController:
    """管理 VoiceWakeThread 生命週期（可重啟；下載完成後由 API 呼叫 start）。"""

    def __init__(
        self,
        cfg: dict,
        on_keyword: Callable[[str], None],
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.on_keyword = on_keyword
        self.on_error = on_error
        self._thread: VoiceWakeThread | None = None
        self._lock = threading.Lock()

    def start(self) -> tuple[bool, str, str]:
        """回傳 (成功?, 原因代碼, 訊息)。"""
        with self._lock:
            if self._thread and self._thread.alive:
                return True, REASON_RUNNING, "already running"
            t = VoiceWakeThread(self.cfg, self.on_keyword, self.on_error)
            ok, reason = t.start_wake()
            if ok:
                self._thread = t
                return True, REASON_OK, "voice wake started"
            return False, reason, t.last_message

    def stop(self) -> None:
        with self._lock:
            if self._thread:
                self._thread.stop()
                self._thread = None

    def status(self) -> dict:
        t = self._thread
        from .model_downloader import model_status

        ms = model_status()
        return {
            "running": bool(t and t.alive),
            "enabled": bool(self.cfg.get("voice", {}).get("enabled", True)),
            "installed": ms["installed"],
            "verified": ms["verified"],
            "modelsDir": ms["modelsDir"],
            "paths": ms["paths"],
        }
