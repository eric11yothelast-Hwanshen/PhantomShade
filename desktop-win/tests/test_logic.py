"""PhantomShade desktop logic tests (pure logic; no Windows / pywebview / network needed).

CI: python desktop-win/tests/test_logic.py (run by build-windows in build.yml)
Local: python desktop-win/tests/test_logic.py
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

# Test-environment stubs: the CI runner (Windows) has no browser / desktop session,
# webbrowser.open and os.startfile would really run and may raise;
# check_update would hit the real network. Replace all with no-ops to keep tests pure logic.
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
            # simulate history recording
        self.last = (text, level)

    def push_approval(self, payload: dict) -> None:
        pass


def main() -> int:
    print("== semver parsing ==")
    check("v0.1.2", _semver("v0.1.2") == (0, 1, 2))
    check("v0.1.11-beta", _semver("v0.1.11-beta") == (0, 1, 11))
    check("0.2.0", _semver("0.2.0") == (0, 2, 0))
    check("v1.0.0 > v0.2.0", _semver("v1.0.0") > _semver("v0.2.0"))
    check("v0.2.1 > v0.2.0", _semver("v0.2.1") > _semver("v0.2.0"))

    print("== version info ==")
    check("version format x.y.z", len(APP_VERSION.split(".")) == 3)
    check("repo URL points to this project", "PhantomShade" in REPO_URL)
    check("releases URL", RELEASES_URL.endswith("/releases"))

    print("== config defaults ==")
    check("update channel defaults to stable", DEFAULTS["update"]["channel"] == "stable")
    check("auto-check defaults on", DEFAULTS["update"]["autoCheck"] is True)
    check("DND defaults off", DEFAULTS["dnd"] is False)
    check("bubble TTL defaults to 8s", DEFAULTS["bubble"]["ttlSec"] == 8)
    check("pet scale defaults to 1.0", DEFAULTS["petScale"] == 1.0)
    check("clipboard sync defaults off", DEFAULTS["clipboardSync"] is False)
    check("tray defaults on", DEFAULTS["tray"] is True)
    check("console shows on start by default", DEFAULTS["console"]["showOnStart"] is True)
    merged = {"update": {"channel": "stable", "autoCheck": True}}
    _deep_merge(merged, {"update": {"channel": "beta"}})
    check("deep merge keeps untouched keys", merged["update"] == {"channel": "beta", "autoCheck": True})

    print("== command intents ==")
    server = StubServer()
    h = CommandHandler(
        server,
        cfg={"update": {"channel": "stable"}, "ws": {"port": 47826}, "dnd": False},
    )

    r = h._dispatch("about")
    check("about contains version", APP_VERSION in r)
    check("about contains channel", "stable" in r)
    check("about contains port", "47826" in r)

    r = h._dispatch("check update")
    check("check update acknowledges", "Checking" in r)

    r = h._dispatch("download page")
    check("download page mentions releases", "releases" in r)

    r = h._dispatch("help")
    check("help contains guide", "guide" in r)

    r = h._dispatch("good night")
    check("good night reply", "Good night" in r)

    r = h._dispatch("find my phone")
    check("find phone no-connection hint", "No phone connected" in r)

    r = h._dispatch("note buy milk")
    check("note no-connection hint", "No phone connected" in r)

    r = h._dispatch("clipboard")
    check("clipboard off hint", "off" in r)

    r = h._dispatch("notepad")
    check("notepad reply (or Windows-only)", ("Notepad" in r) or ("Windows" in r))

    r = h._dispatch("some random sentence")
    check("unknown command suggests help", "help" in r and "Unknown command" in r)

    print("== v0.4.0 command intents ==")
    r = h._dispatch("update now")
    check("self-update acknowledges", "update" in r.lower())
    r = h._dispatch("test bubble")
    check("test bubble reply", "Test notification" in r)
    r = h._dispatch("what time is it")
    check("time reply has digits", any(c.isdigit() for c in r))
    r = h._dispatch("what is the date")
    check("date reply has digits", any(c.isdigit() for c in r))
    r = h._dispatch("volume up")
    check("volume up reply (or Windows-only)", ("Volume" in r) or ("Windows" in r))
    r = h._dispatch("mute")
    check("mute reply (or Windows-only)", ("Muted" in r) or ("Windows" in r))
    r = h._dispatch("next track")
    check("next track reply (or Windows-only)", ("Next" in r) or ("Windows" in r))
    r = h._dispatch("play pause")
    check("playpause reply (or Windows-only)", ("Play" in r) or ("Windows" in r))
    r = h._dispatch("lock screen")
    check("lock reply (or Windows-only)", ("Locking" in r) or ("Windows" in r))
    r = h._dispatch("battery")
    check("battery reply (or Windows-only)", ("Battery" in r or "battery" in r) or ("Windows" in r))

    print("== v0.4.0 updater asset parsing ==")
    from phantomshade.updater import _pick_assets

    rel = {
        "assets": [
            {"name": "PhantomShade-v0.4.0-win64.exe", "browser_download_url": "https://x/app.exe", "size": 123},
            {"name": "PhantomShade-v0.4.0-win64.exe.sha256", "browser_download_url": "https://x/app.exe.sha256", "size": 96},
            {"name": "app-release.apk", "browser_download_url": "https://x/app.apk", "size": 456},
        ]
    }
    assets = _pick_assets(rel)
    check("exe asset picked", assets["exeUrl"] == "https://x/app.exe")
    check("sha256 sidecar picked", assets["sha256Url"] == "https://x/app.exe.sha256")
    check("asset size picked", assets["assetSize"] == 123)
    assets = _pick_assets({"assets": []})
    check("no assets -> None urls", assets["exeUrl"] is None and assets["sha256Url"] is None)

    print("== v0.4.0 self-update state ==")
    from phantomshade import self_update as su

    st = su.get_state()
    check("initial phase idle", st["phase"] == "idle")
    check("cancel when idle returns False", su.cancel_update() is False)
    check("apply when idle returns False", su.apply_update() is False)
    check("download without exeUrl fails", su.download_update({"exeUrl": None}) is False)
    st = su.get_state()
    check("no-asset error message", "no Windows installer" in st["error"])

    print("== v0.4.0 command history ==")
    from phantomshade.api import COMMAND_HISTORY_MAX

    check("history cap is 20", COMMAND_HISTORY_MAX == 20)
    check("commandHistory default empty", DEFAULTS.get("commandHistory") == [])

    print("== v0.4.0 config defaults ==")
    check("auto-download defaults on", DEFAULTS["update"]["autoDownload"] is True)

    print("== v0.4.0 position guard ==")
    from phantomshade.win32_utils import is_position_visible

    check("visible position accepted", is_position_visible(100, 100) is True)

    print("== DND toggle ==")
    r1 = h._toggle_dnd()
    check("first toggle turns DND on", "DND on" in r1)
    r2 = h._toggle_dnd()
    check("second toggle turns DND off", "DND off" in r2)

    print("== notification history ==")
    ss = StateServer(cfg={"dnd": False})
    ss.push_bubble("test one", "info")
    ss.push_bubble("test two", "success")
    hist = ss.get_history()
    check("history holds 2 entries", len(hist) == 2)
    check("history keeps text", hist[0]["text"] == "test one")
    ss.cfg["dnd"] = True
    ss.push_bubble("during dnd", "warn")
    check("DND still records history", len(ss.get_history()) == 3)
    check("history entry ts is int", isinstance(ss.get_history()[2]["ts"], int))
    ss.clear_history()
    check("clear_history empties history", len(ss.get_history()) == 0)

    print(f"\nResult: {PASS} passed / {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
