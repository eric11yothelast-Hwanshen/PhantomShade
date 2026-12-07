"""pywebview JS 橋接 API：前端以 window.pywebview.api.<method>() 呼叫。"""
from __future__ import annotations

import json
import logging
from typing import Any

from .config import save_config
from .state_server import StateServer
from .win32_utils import hwnd_of, move_window_by

log = logging.getLogger(__name__)


class PetApi:
    """所有方法都會暴露給前端 JS（僅公開方法會被 pywebview 綁定）。"""

    def __init__(self, server: StateServer, cfg: dict) -> None:
        self.server = server
        self.cfg = cfg
        self.window = None  # main.py 於建窗後 attach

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
        from .win32_utils import get_window_rect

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

    # ── 指令輸入框（雙擊喚出）─────────────────────────────────
    def send_command(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        # TODO: 正則/意圖匹配 → 本地系統操作（開關程式、Shell、音量/電源、呼叫 AI）
        # 骨架階段：先回聲確認
        log.info("command received: %s", text)
        self.server.push_bubble(f"已收到指令：{text}", "info", 5000)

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
