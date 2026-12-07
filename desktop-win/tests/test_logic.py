"""幻影桌面端邏輯測試（純邏輯，不依賴 Windows / pywebview / 網路）。

CI：python desktop-win/tests/test_logic.py（build.yml build-windows 執行）
本機：python desktop-win/tests/test_logic.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phantomshade.config import DEFAULTS, _deep_merge  # noqa: E402
from phantomshade.updater import _semver  # noqa: E402
from phantomshade.version import APP_VERSION, RELEASES_URL, REPO_URL  # noqa: E402
from phantomshade.commands import CommandHandler  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402

import os  # noqa: E402
import webbrowser  # noqa: E402
import phantomshade.commands as commands_mod  # noqa: E402

# 測試環境 stub：CI（Windows runner）沒有瀏覽器 / 桌面階層，
# webbrowser.open 與 os.startfile 會真的執行並可能拋例外；
# check_update 會打真實網路。全部換成 no-op，保持測試純邏輯。
webbrowser.open = lambda *a, **k: True  # type: ignore[assignment]
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **k: None  # type: ignore[assignment]
commands_mod.check_update = lambda channel: None  # type: ignore[assignment]

PASS = 0
FAIL = 0


def check(name: str, cond: bool) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok  {name}")
    else:
        FAIL += 1
        print(f" FAIL {name}")


class StubServer:
    def __init__(self):
        self.bubbles: list[tuple[str, str]] = []
        self.states: list[dict] = []
        self.cfg = {"dnd": False}

    def push_state(self, payload: dict) -> None:
        self.states.append(payload)

    def push_bubble(self, text: str, level: str = "info", ttl: int = 8000) -> None:
        if text:
            self.bubbles.append((text, level))
            # 模擬歷史記錄
        self.last = (text, level)

    def push_approval(self, payload: dict) -> None:
        pass


def main() -> int:
    print("== semver 解析 ==")
    check("v0.1.2", _semver("v0.1.2") == (0, 1, 2))
    check("v0.1.11-beta", _semver("v0.1.11-beta") == (0, 1, 11))
    check("0.2.0", _semver("0.2.0") == (0, 2, 0))
    check("v1.0.0 > v0.2.0", _semver("v1.0.0") > _semver("v0.2.0"))
    check("v0.2.1 > v0.2.0", _semver("v0.2.1") > _semver("v0.2.0"))

    print("== 版本資訊 ==")
    check("版本格式 x.y.z", len(APP_VERSION.split(".")) == 3)
    check("倉庫 URL 指向本專案", "PhantomShade" in REPO_URL)
    check("下載頁 URL", RELEASES_URL.endswith("/releases"))

    print("== 設定預設值 ==")
    check("更新通道預設 stable", DEFAULTS["update"]["channel"] == "stable")
    check("自動檢查預設開", DEFAULTS["update"]["autoCheck"] is True)
    check("勿擾預設關", DEFAULTS["dnd"] is False)
    check("氣泡時長預設 8 秒", DEFAULTS["bubble"]["ttlSec"] == 8)
    check("寵物大小預設 1.0", DEFAULTS["petScale"] == 1.0)
    check("剪貼簿同步預設關", DEFAULTS["clipboardSync"] is False)
    check("托盤預設開", DEFAULTS["tray"] is True)
    merged = {"update": {"channel": "stable", "autoCheck": True}}
    _deep_merge(merged, {"update": {"channel": "beta"}})
    check("深合併保留未覆寫鍵", merged["update"] == {"channel": "beta", "autoCheck": True})

    print("== 指令意圖 ==")
    server = StubServer()
    h = CommandHandler(
        server,
        cfg={"update": {"channel": "stable"}, "ws": {"port": 47826}, "dnd": False},
    )

    r = h._dispatch("關於")
    check("關於含版本", APP_VERSION in r)
    check("關於含通道", "stable" in r)
    check("關於含埠", "47826" in r)

    r = h._dispatch("檢查更新")
    check("檢查更新回應中", "檢查" in r)

    r = h._dispatch("下載頁")
    check("下載頁回應含 releases", "releases" in r)

    r = h._dispatch("說明")
    check("說明含單擊提示", "單擊" in r)

    r = h._dispatch("晚安")
    check("晚安回應", "晚安" in r)

    r = h._dispatch("找手機")
    check("找手機未連線提示", "尚未連線" in r)

    r = h._dispatch("筆記 買牛奶")
    check("筆記未連線提示", "尚未連線" in r)

    r = h._dispatch("剪貼簿")
    check("剪貼簿未開啟提示", "未開啟" in r)

    r = h._dispatch("開記事本")
    check("非 Windows 回應", ("記事本" in r) or ("Windows" in r))

    r = h._dispatch("隨便一句話")
    check("未知指令回聲", "已收到指令" in r)

    print("== 勿擾切換 ==")
    r1 = h._toggle_dnd()
    check("第一次切換為開", "開啟" in r1)
    r2 = h._toggle_dnd()
    check("第二次切換為關", "關閉" in r2)

    print("== 通知歷史 ==")
    ss = StateServer(cfg={"dnd": False})
    ss.push_bubble("測試一", "info")
    ss.push_bubble("測試二", "success")
    hist = ss.get_history()
    check("歷史記錄 2 則", len(hist) == 2)
    check("歷史含文字", hist[0]["text"] == "測試一")
    ss.cfg["dnd"] = True
    ss.push_bubble("勿擾中", "warn")
    check("勿擾仍記錄歷史", len(ss.get_history()) == 3)
    check("勿擾版本格式", isinstance(ss.get_history()[2]["ts"], int))

    print(f"\n結果：{PASS} 通過 / {FAIL} 失敗")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
