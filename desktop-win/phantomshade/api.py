"""pywebview JS 橋接 API：前端以 window.pywebview.api.<method>() 呼叫。"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

from .config import save_config
from .state_server import StateServer
from .win32_utils import get_window_rect, hwnd_of, move_window_by

log = logging.getLogger(__name__)


class PetApi:
    """所有公開方法都會暴露給前端 JS（僅公開方法會被 pywebview 綁定）。"""

    def __init__(self, server: StateServer, cfg: dict, command_handler=None, voice=None) -> None:
        self.server = server
        self.cfg = cfg
        self.command_handler = command_handler  # commands.CommandHandler
        self.voice = voice  # voice_wake.VoiceController
        self.window = None  # main.py 於建窗後 attach
        self._download_thread: threading.Thread | None = None
        self._last_progress = 0.0

    def attach(self, window) -> None:
        self.window = window

    # ── 拖拽（前端 pointer 事件 → Win32 SetWindowPos）────────
    def drag_move(self, dx: float, dy: float) -> list[int]:
        hwnd = hwnd_of(self.window)
        if not hwnd:
            return [0, 0]
        x, y = move_window_by(hwnd, int(dx), int(dy))
        return [x, y]

    def drag_end(self) -> None:
        """拖拽結束：記憶座標。"""
        hwnd = hwnd_of(self.window)
        if not hwnd:
            return
        try:
            x, y, _w, _h = get_window_rect(hwnd)
            self.cfg["x"], self.cfg["y"] = x, y
            save_config(self.cfg)
        except Exception:
            log.exception("drag_end failed")

    # ── 氣泡審批回報 ─────────────────────────────────────────
    def decide(self, request_id: str, decision: str) -> None:
        if decision in ("allow", "deny", "ask"):
            self.server.approvals.resolve(request_id, decision)

    def dismiss_bubble(self) -> None:
        self.server.push_bubble("", "info", 0)

    # ── 指令管線 ─────────────────────────────────────────────
    def send_command(self, text: str) -> None:
        if self.command_handler:
            self.command_handler.handle(text or "", "manual")

    # ── 語音喚醒控制 ─────────────────────────────────────────
    def get_voice_status(self) -> str:
        if not self.voice:
            return json.dumps({"running": False, "enabled": False})
        return json.dumps(self.voice.status(), ensure_ascii=False)

    def start_voice(self) -> str:
        if not self.voice:
            return "unavailable"
        ok, _reason, msg = self.voice.start()
        return "ok" if ok else msg

    def stop_voice(self) -> str:
        if self.voice:
            self.voice.stop()
        return "ok"

    # ── 模型下載（一鍵；背景執行，完成後自動啟動喚醒）─────────
    def download_models(self, model: str = "zh-en") -> str:
        if self._download_thread and self._download_thread.is_alive():
            return "busy"
        self._last_progress = 0.0

        def worker() -> None:
            try:
                from .model_downloader import download_model

                result = download_model(model, on_progress=self._progress_bubble)
                if result:
                    self.server.push_bubble(
                        f"✅ 喚醒模型（{model}）下載完成，啟動語音喚醒…", "success", 6000
                    )
                    if self.voice:
                        ok, reason, msg = self.voice.start()
                        if not ok and reason != "running":
                            self.server.push_bubble(msg, "warn", 8000)
                else:
                    self.server.push_bubble("⚠ 模型下載後仍找不到模型檔", "error", 10000)
            except Exception as e:  # noqa: BLE001
                log.exception("model download failed")
                self.server.push_bubble(f"⚠ 模型下載失敗：{e}", "error", 12000)

        self._download_thread = threading.Thread(
            target=worker, daemon=True, name="phantom-model-dl"
        )
        self._download_thread.start()
        log.info("model download started: %s", model)
        return "started"

    def _progress_bubble(self, done: int, total: int) -> None:
        """節流更新下載進度氣泡（每 3 秒或完成時）。"""
        now = time.time()
        if now - self._last_progress < 3.0 and done < total:
            return
        self._last_progress = now
        pct = int(done * 100 / total) if total else 0
        self.server.push_bubble(
            f"⏳ 喚醒模型下載中 {pct}%（{done // 1048576} / {total // 1048576} MB）",
            "info",
            0,
        )

    # ── 組態 ─────────────────────────────────────────────────
    def get_config(self) -> str:
        return json.dumps(self.cfg, ensure_ascii=False)

    def set_config(self, cfg_json: str) -> bool:
        try:
            patch: dict[str, Any] = json.loads(cfg_json)
        except Exception:
            return False
        self.cfg.update(patch)
        save_config(self.cfg)
        return True

    def ping(self) -> str:
        return "pong"
