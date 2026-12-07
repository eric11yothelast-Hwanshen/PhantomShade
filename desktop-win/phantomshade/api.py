"""pywebview JS 橋接 API：前端以 window.pywebview.api.<method>() 呼叫。

v0.2.0 大幅擴充（幻訊桌面端同款能力）：
- get_about / check_update / get_history：關於面板、程式內檢查更新、通知歷史
- set_setting：設定面板所有開關（更新通道/自動檢查/勿擾/寵物大小/氣泡時長/
  開機自啟/剪貼簿同步）統一入口，改完即存檔+生效
- reset_position / quit_app：位置重設、離開程式
"""
from __future__ import annotations

import json
import logging
import sys
import threading
import time
from typing import Any

from .config import save_config
from .state_server import StateServer
from .updater import check_update
from .version import APP_VERSION, RELEASES_URL, REPO_URL
from .win32_utils import (
    center_position,
    get_window_rect,
    hwnd_of,
    is_autostart_enabled,
    move_window_by,
    move_window_to,
    set_autostart,
)

log = logging.getLogger(__name__)


class PetApi:
    """所有公開方法都會暴露給前端 JS（僅公開方法會被 pywebview 綁定）。"""

    def __init__(self, server: StateServer, cfg: dict, command_handler=None, voice=None) -> None:
        self.server = server
        self.cfg = cfg
        self.command_handler = command_handler  # commands.CommandHandler
        self.voice = voice  # voice_wake.VoiceController
        self.window = None  # main.py 於建窗後 attach
        self.has_tray = False  # main.py 於托盤啟動成功後設 True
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

    def run_command(self, text: str) -> None:
        """快捷選單一鍵按鈕用（同 send_command，語意分開）。"""
        self.send_command(text)

    # ── 關於 / 更新 / 歷史 ───────────────────────────────────
    def get_about(self) -> str:
        """關於面板資料（JSON 字串）。"""
        voice_running = False
        if self.voice:
            try:
                voice_running = bool(self.voice.status().get("running"))
            except Exception:
                pass
        info = {
            "version": APP_VERSION,
            "repoUrl": REPO_URL,
            "releasesUrl": RELEASES_URL,
            "channel": self.cfg.get("update", {}).get("channel", "stable"),
            "autoCheck": bool(self.cfg.get("update", {}).get("autoCheck", True)),
            "dnd": bool(self.cfg.get("dnd")),
            "petScale": float(self.cfg.get("petScale", 1.0)),
            "bubbleTtl": int(self.cfg.get("bubble", {}).get("ttlSec", 8)),
            "clipboardSync": bool(self.cfg.get("clipboardSync")),
            "autostart": is_autostart_enabled(),
            "hasTray": self.has_tray,
            "voiceRunning": voice_running,
            "wsEnabled": bool(self.cfg.get("ws", {}).get("enabled", True)),
            "wsPort": int(self.cfg.get("ws", {}).get("port", 47826)),
        }
        return json.dumps(info, ensure_ascii=False)

    def check_update(self) -> str:
        """程式內檢查更新（背景執行；結果以 window.Phantom.onUpdateResult 推回）。"""
        channel = self.cfg.get("update", {}).get("channel", "stable")

        def worker() -> None:
            result = check_update(channel)
            payload = json.dumps(result or {"failed": True}, ensure_ascii=False)
            try:
                self.window.evaluate_js(f"window.Phantom && window.Phantom.onUpdateResult({payload})")
            except Exception:
                log.exception("update result push failed")
                if result is None:
                    self.server.push_bubble("⚠ 檢查更新失敗（離線或 GitHub 限流）", "warn", 8000)
                elif result["isNewer"]:
                    self.server.push_bubble(f"🎉 有新版本 {result['latest']}！", "success", 15000)
                else:
                    self.server.push_bubble(f"✅ 已是最新版本（v{APP_VERSION}）", "success", 6000)

        threading.Thread(target=worker, daemon=True, name="phantom-update-check").start()
        return "checking"

    def get_history(self) -> str:
        """通知歷史（最近 20 則，JSON 字串）。"""
        return json.dumps(self.server.get_history(), ensure_ascii=False)

    # ── 設定面板統一入口 ─────────────────────────────────────
    def set_setting(self, key: str, value) -> bool:
        """設定變更：改 cfg → 存檔 → 立即生效（回 True 表示有推送前端刷新）。"""
        try:
            if key == "channel":
                ch = "beta" if str(value) == "beta" else "stable"
                self.cfg.setdefault("update", {})["channel"] = ch
            elif key == "autoCheck":
                self.cfg.setdefault("update", {})["autoCheck"] = bool(value)
            elif key == "dnd":
                self.cfg["dnd"] = bool(value)
            elif key == "petScale":
                try:
                    self.cfg["petScale"] = float(value)
                except (TypeError, ValueError):
                    return False
            elif key == "bubbleTtl":
                try:
                    self.cfg.setdefault("bubble", {})["ttlSec"] = max(3, min(20, int(value)))
                except (TypeError, ValueError):
                    return False
            elif key == "clipboardSync":
                self.cfg["clipboardSync"] = bool(value)
            elif key == "autostart":
                ok = set_autostart(
                    bool(value),
                    frozen=bool(getattr(sys, "frozen", False)),
                    exe_path=sys.executable,
                    script_path=str(_main_py_path()),
                )
                if not ok:
                    return False
                self.cfg["autostart"] = bool(value)
            else:
                return False
            save_config(self.cfg)
            log.info("setting changed: %s = %s", key, value)
            return True
        except Exception:
            log.exception("set_setting failed: %s", key)
            return False

    # ── 視窗控制 ─────────────────────────────────────────────
    def reset_position(self) -> list[int]:
        """一鍵回到畫面內（防拖出螢幕找不到）。"""
        hwnd = hwnd_of(self.window)
        if not hwnd:
            return [0, 0]
        x, y, w, h = get_window_rect(hwnd)
        nx, ny = center_position(w, h)
        move_window_to(hwnd, nx, ny)
        self.cfg["x"], self.cfg["y"] = nx, ny
        save_config(self.cfg)
        return [nx, ny]

    def hide_pet(self) -> None:
        """隱藏視窗（僅托盤可用時允許；由托盤「顯示」還原）。"""
        if not self.has_tray:
            return
        try:
            self.window.hide()
        except Exception:
            log.exception("hide failed")

    def quit_app(self) -> None:
        """離開程式（快捷選單/托盤）。"""
        try:
            self.window.destroy()
        except Exception:
            log.exception("quit failed")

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


def _main_py_path():
    from pathlib import Path

    return Path(__file__).resolve().parent.parent / "main.py"
