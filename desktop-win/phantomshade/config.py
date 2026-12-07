"""組態讀寫：位置記憶、語音喚醒設定、WebSocket / mDNS、HTTP token。"""
from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path

log = logging.getLogger(__name__)

APP_DIR_NAME = "PhantomShade"


def data_dir() -> Path:
    """%LOCALAPPDATA%/PhantomShade（fallback: ~/.phantomshade）"""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    d = Path(base) / APP_DIR_NAME
    if not base or str(Path.home()) == base:
        d = Path.home() / f".{APP_DIR_NAME.lower()}"
    d.mkdir(parents=True, exist_ok=True)
    return d


CONFIG_PATH = data_dir() / "config.json"

DEFAULTS: dict = {
    "x": 120,
    "y": 120,
    "petScale": 1.0,
    # 語音喚醒：模型用 scripts/download_models.py 下載（或啟動時氣泡一鍵下載）。
    # 路徑欄位留空 = 自動探測 models/ 下的 sherpa-onnx-kws-* 模型。
    "voice": {
        "enabled": True,
        "modelsDir": "",
        "tokens": "",
        "encoder": "",
        "decoder": "",
        "joiner": "",
        "keywordsFile": "",
        "keywordsThreshold": 0.25,
        "keywordsScore": 1.0,
        "numTrailingBlanks": 1,
    },
    # 跨端 WebSocket 服務端（Android 端以 mDNS _phantomshade._tcp. 自動發現）
    "ws": {
        "enabled": True,
        "host": "0.0.0.0",
        "port": 47826,
    },
    # mDNS 區域網路廣播
    "mdns": {
        "enabled": True,
    },
    # 更新通道（沿用幻訊 PhantomCheck 制度）：
    #   stable → 只看正式 Release（releases/latest，非 prerelease）
    #   beta   → 含 prerelease，取 semver 最高者
    "update": {
        "channel": "stable",
        "autoCheck": True,
    },
    # 勿擾模式（幻訊「一鍵勿擾」）：開啟時氣泡只進歷史記錄、不彈出
    "dnd": False,
    # 氣泡顯示時長（秒，3–20，幻訊桌面彈窗時長自訂同款）
    "bubble": {
        "ttlSec": 8,
    },
    # 寵物大小倍率（0.8 / 1.0 / 1.2，個人化）
    "petScale": 1.0,
    # 開機自啟（HKCU Run；實際機碼由 win32_utils 管理，此值為使用者意願）
    "autostart": False,
    # 系統托盤圖示（pystray；不可用時自動降級、隱藏功能停用）
    "tray": True,
    # 跨端剪貼簿同步（幻訊 v5.0.0 同款：預設關閉，明確開啟才同步）
    "clipboardSync": False,
    # 若設定，/state、/say、/approval 需帶 X-Phantom-Token
    "token": "",
}


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))  # deep copy
    try:
        if CONFIG_PATH.is_file():
            stored = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            _deep_merge(cfg, stored)
    except Exception:
        log.exception("config load failed, using defaults")
    if not cfg.get("token"):
        cfg["token"] = uuid.uuid4().hex
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    try:
        CONFIG_PATH.write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        log.exception("config save failed")


def _deep_merge(base: dict, patch: dict) -> None:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _deep_merge(base[k], v)
        else:
            base[k] = v
