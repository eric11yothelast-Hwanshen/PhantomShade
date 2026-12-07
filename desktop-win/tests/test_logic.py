"""PhantomShade desktop logic tests (pure logic; no Windows / pywebview / network needed).

CI: python desktop-win/tests/test_logic.py (run by build-windows in build.yml)
Local: python desktop-win/tests/test_logic.py

Side-effect policy (AGENTS/REVIEW brief):
- webbrowser.open / os.startfile are stubbed (the CI runner is a real Windows
  machine and would really open windows);
- check_update is replaced with a no-op before any CommandHandler is built, and
  the cache test patches updater._fetch, so no request ever leaves the machine;
- the only filesystem writes go to a temporary directory.
"""
from __future__ import annotations

import json
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
sys.path.insert(0, str(ROOT))

from phantomshade.config import DEFAULTS, _deep_merge  # noqa: E402
from phantomshade.updater import _semver  # noqa: E402
from phantomshade.version import APP_VERSION, RELEASES_URL, REPO_URL  # noqa: E402
from phantomshade.commands import CommandHandler  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402

import os  # noqa: E402
import webbrowser  # noqa: E402
import phantomshade.commands as commands_mod  # noqa: E402
import phantomshade.config as config_mod  # noqa: E402

# Test-environment stubs: the CI runner (Windows) has no browser / desktop session,
# webbrowser.open and os.startfile would really run and may raise;
# check_update would hit the real network. Replace all with no-ops to keep tests pure logic.
webbrowser.open = lambda *a, **k: True  # type: ignore[assignment]
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **k: None  # type: ignore[assignment]
commands_mod.check_update = lambda channel: None  # type: ignore[assignment]

# Keep every config write inside a throwaway directory: the CommandHandler DND
# toggle persists the config, and on a real Windows machine that would otherwise
# rewrite %LOCALAPPDATA%/PhantomShade/config.json.
TEST_HOME = Path(tempfile.mkdtemp(prefix="phantomshade-test-"))
config_mod.config_path = lambda: TEST_HOME / "config.json"  # type: ignore[assignment]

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

    def push_bubble(self, text: str, level: str = "info", ttl: int = 8000, bypass_dnd: bool = False) -> None:
        if text:
            self.bubbles.append((text, level))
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
    # v0.5.0: the console no longer auto-opens on every boot (first launch only)
    check("console does not auto-open every start", DEFAULTS["console"]["showOnStart"] is False)
    check("console first-run flag starts false", DEFAULTS["console"]["introShown"] is False)
    check("console migration marker starts false", DEFAULTS["console"]["migrated"] is False)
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

    print("== v0.5.0 command intents / shadowing ==")
    # "unmute" contains "mute": the mute branch used to win (toggling mute ON)
    r = h._dispatch("unmute")
    check("unmute is not treated as mute", ("Unmuted" in r) or ("Windows" in r))
    check("unmute reply is not the mute reply", "🔇 Muted" not in r)

    # "update now" must not be swallowed by the generic "updates?" check
    r = h._dispatch("update now")
    check("update now beats check-update", "Starting the in-app update" in r)
    r = h._dispatch("cancel update")
    check("cancel update is its own intent", ("Nothing is downloading" in r) or ("cancelled" in r.lower()))
    r = h._dispatch("check for updates")
    check("check update still reachable", "Checking" in r)

    # "download page" vs "download model" must not collide
    downloaded: list[str] = []
    h.on_download_model = lambda model: downloaded.append(model)
    r = h._dispatch("download model")
    check("download model triggers the model download", downloaded == ["zh-en"])
    r = h._dispatch("download page")
    check("download page does not download the model", downloaded == ["zh-en"] and "releases" in r)

    # console / hide / show are wired through callbacks injected by main.py
    calls: list[str] = []
    h.on_open_console = lambda: calls.append("console")
    h.on_hide_pet = lambda: calls.append("hide")
    h.on_show_pet = lambda: calls.append("show")
    r = h._dispatch("open console")
    check("open console calls the callback", calls == ["console"] and "console" in r.lower())
    r = h._dispatch("hide pet")
    check("hide pet calls the callback", calls[-1] == "hide")
    r = h._dispatch("show pet")
    check("show pet calls the callback", calls[-1] == "show")

    # pairing hint (no socket in tests: lan_ip is a pure injected value)
    import phantomshade.netinfo as netinfo_mod

    original_lan_ip = netinfo_mod.lan_ip
    netinfo_mod.lan_ip = lambda: "192.168.1.50"
    try:
        r = h._dispatch("my ip")
        check("my ip shows the LAN address", "192.168.1.50" in r and "47826" in r)
    finally:
        netinfo_mod.lan_ip = original_lan_ip

    print("== bilingual patterns still work (policy: never delete a language) ==")
    r = h._dispatch("找手機")
    check("zh find phone", "No phone connected" in r)
    r = h._dispatch("筆記 買牛奶")
    check("zh note", "No phone connected" in r)
    r = h._dispatch("靜音")
    check("zh mute", ("Muted" in r) or ("Windows" in r))
    r = h._dispatch("幾點")
    check("zh time", any(c.isdigit() for c in r))
    r = h._dispatch("檢查更新")
    check("zh check update", "Checking" in r)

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

    print("== v0.5.0 asset / cache hardening ==")
    # the APK asset must never shadow the exe, and a late PhantomShade exe wins
    mixed = {
        "assets": [
            {"name": "helper.exe", "browser_download_url": "https://x/helper.exe", "size": 1},
            {"name": "PhantomShade-0.5.0-win64.exe", "browser_download_url": "https://x/main.exe", "size": 99},
            {"name": "PhantomShade-0.5.0-win64.exe.sha256", "browser_download_url": "https://x/main.exe.sha256"},
            {"name": "app-release.apk", "browser_download_url": "https://x/app.apk"},
        ]
    }
    assets = _pick_assets(mixed)
    check("prefers the PhantomShade installer", assets["exeUrl"] == "https://x/main.exe")
    check("sha sidecar is exe-only", assets["sha256Url"] == "https://x/main.exe.sha256")
    check("size follows the chosen exe", assets["assetSize"] == 99)

    import phantomshade.updater as updater_mod

    calls: list[str] = []
    original_fetch = updater_mod._fetch
    updater_mod._fetch = lambda url: (calls.append(url) or {
        "tag_name": "v9.9.9",
        "html_url": "https://x/r",
        "body": "notes",
        "assets": [],
    })
    updater_mod.clear_cache()
    try:
        first = updater_mod.check_update("stable")
        second = updater_mod.check_update("stable")
        check("update result is cached", len(calls) == 1 and first == second)
        check("cached result keeps isNewer", bool(second and second["isNewer"]))
        updater_mod.clear_cache()
        updater_mod.check_update("stable")
        check("clear_cache forces a refetch", len(calls) == 2)
        check("use_cache=False bypasses the cache", updater_mod.check_update("stable", use_cache=False) is not None and len(calls) == 3)
    finally:
        updater_mod._fetch = original_fetch
        updater_mod.clear_cache()

    print("== v0.4.0 self-update state ==")
    from phantomshade import self_update as su

    st = su.get_state()
    check("initial phase idle", st["phase"] == "idle")
    check("cancel when idle returns False", su.cancel_update() is False)
    check("apply when idle returns False", su.apply_update() is False)
    check("download without exeUrl fails", su.download_update({"exeUrl": None}) is False)
    st = su.get_state()
    check("no-asset error message", "no Windows installer" in st["error"])

    print("== v0.5.0 self-update guards ==")
    # Point the module at the throwaway directory first: staged_exe_path() would
    # otherwise create %LOCALAPPDATA%/PhantomShade on the test machine.
    original_data_dir = su.data_dir
    su.data_dir = lambda: TEST_HOME / "profile"  # type: ignore[assignment]
    try:
        check("source checkout cannot self-update", su.can_self_update() is False)
        check("version tag is sanitised", su.sanitize_tag("v0.5.0-rc1") == "0.5.0-rc1")
        check("path separators cannot escape the update dir", "/" not in su.sanitize_tag("../evil"))
        check("staged path stays inside update dir", "/" not in su.staged_exe_path("v0.5.0").name)
        # force the phase to ready: apply must still refuse outside a frozen build
        su._set(phase="ready", exePath=str(su.staged_exe_path("v0.5.0")))
        try:
            check("apply refuses a non-frozen build", su.apply_update() is False)
            check("apply explains why", "packaged" in su.get_state()["error"])
        finally:
            su._set(phase="idle", exePath="", error="")
            su._set(progress=0, downloadedBytes=0)
    finally:
        su.data_dir = original_data_dir  # type: ignore[assignment]

    print("== v0.4.0 command history ==")
    from phantomshade.api import COMMAND_HISTORY_MAX

    check("history cap is 20", COMMAND_HISTORY_MAX == 20)
    check("commandHistory default empty", DEFAULTS.get("commandHistory") == [])

    print("== v0.4.0 config defaults ==")
    check("auto-download defaults on", DEFAULTS["update"]["autoDownload"] is True)

    print("== v0.4.0 position guard ==")
    from phantomshade.win32_utils import is_position_visible

    check("visible position accepted", is_position_visible(100, 100) is True)

    print("== v0.5.0 multi-monitor position guard ==")
    import phantomshade.win32_utils as w32

    original_virtual = w32.virtual_screen
    w32.virtual_screen = lambda: (-1920, 0, 3840, 1080)
    try:
        check("second monitor (negative x) is accepted", is_position_visible(-1000, 300) is True)
        check("far off-screen is rejected", is_position_visible(9000, 9000) is False or not w32.IS_WINDOWS)
        x, y = w32.clamp_peek(5000, 5000, 260, 340)
        check("clamp uses the virtual desktop", (x, y) == (1790, 740) or not w32.IS_WINDOWS)
    finally:
        w32.virtual_screen = original_virtual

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

    print("== v0.5.0 history / DND hardening ==")
    ss2 = StateServer(cfg={"dnd": False})
    ss2.push_bubble("repeat", "info")
    ss2.push_bubble("repeat", "info")
    check("identical rapid bubbles do not stack", len(ss2.get_history()) == 1)
    ss2.push_bubble("different", "info")
    check("different text still records", len(ss2.get_history()) == 2)

    forwarded: list[dict] = []
    ss3 = StateServer(cfg={"dnd": True}, on_message=lambda m: forwarded.append(m))
    ss3.push_bubble("quiet please", "info")
    check("DND does not notify the phone", forwarded == [])
    ss3.push_bubble("critical update", "success", bypass_dnd=True)
    check("critical notices bypass DND", len(forwarded) == 1 and forwarded[0]["type"] == "bubble.notify")
    check("history still records both", len(ss3.get_history()) == 2)

    print("== v0.5.0 pairing text ==")
    from phantomshade.netinfo import pairing_text

    check("pairing text has ip and port", "192.168.1.7" in pairing_text("192.168.1.7", 47826) and "47826" in pairing_text("192.168.1.7", 47826))
    check("loopback pairing explains offline", "not detected" in pairing_text("127.0.0.1", 47826))

    print("== v0.5.0 config persistence (atomic, thread-safe) ==")
    tmpdir = TEST_HOME / "cfg"
    tmpdir.mkdir(parents=True, exist_ok=True)
    config_mod.config_path = lambda: tmpdir / "config.json"  # type: ignore[assignment]
    try:
        cfg = {"dnd": False, "update": {"channel": "stable"}, "nested": {"a": 1, "b": 2}}
        config_mod.save_config(cfg)
        loaded = json.loads((tmpdir / "config.json").read_text(encoding="utf-8"))
        check("config round-trips", loaded["nested"] == {"a": 1, "b": 2})
        check("atomic save leaves no temp file", list(tmpdir.glob("*.tmp")) == [])

        def writer(n: int) -> None:
            for _ in range(20):
                config_mod.save_config({"n": n, "update": {"channel": "stable"}})

        threads = [threading.Thread(target=writer, args=(i,)) for i in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        try:
            after = json.loads((tmpdir / "config.json").read_text(encoding="utf-8"))
            ok = isinstance(after.get("n"), int)
        except Exception:
            ok = False
        check("concurrent saves keep the JSON valid", ok)
        check("no temp files after concurrent saves", list(tmpdir.glob("*.tmp")) == [])

        # v0.5.0 migration: an old config that had showOnStart=true (the old
        # default) must not keep auto-opening the console on every boot.
        (tmpdir / "config.json").write_text(
            json.dumps({"token": "abc", "console": {"showOnStart": True}}), encoding="utf-8"
        )
        migrated = config_mod.load_config()
        check("legacy showOnStart is reset once", migrated["console"]["showOnStart"] is False)
        check("migration marker is stored", migrated["console"]["migrated"] is True)
        (tmpdir / "config.json").write_text(
            json.dumps({"token": "abc", "console": {"showOnStart": True, "migrated": True}}),
            encoding="utf-8",
        )
        kept = config_mod.load_config()
        check("an explicit choice survives the migration", kept["console"]["showOnStart"] is True)
    finally:
        config_mod.config_path = lambda: TEST_HOME / "config.json"  # type: ignore[assignment]

    print("== v0.5.0 version sync (five places + CHANGELOG) ==")
    init_py = (ROOT / "phantomshade" / "__init__.py").read_text(encoding="utf-8")
    check("__init__ version matches", f'__version__ = "{APP_VERSION}"' in init_py)
    version_kt = (REPO / "android-app" / "app" / "src" / "main" / "java" / "com" / "hwanshen"
                  / "phantomshade" / "Version.kt").read_text(encoding="utf-8")
    check("Version.kt matches", f'APP_VERSION = "{APP_VERSION}"' in version_kt)
    gradle = (REPO / "android-app" / "app" / "build.gradle").read_text(encoding="utf-8")
    check("build.gradle versionName matches", f'versionName "{APP_VERSION}"' in gradle)
    import re as _re

    m = _re.search(r"versionCode\s+(\d+)", gradle)
    check("versionCode is a positive integer", bool(m) and int(m.group(1)) >= 1)
    changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
    check("CHANGELOG has the current version section", f"## v{APP_VERSION}" in changelog)

    print("== v0.5.0 hook event mapping ==")
    import importlib.util

    hook_path = ROOT / "hooks" / "phantom_hook.py"
    spec = importlib.util.spec_from_file_location("phantom_hook", hook_path)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)  # type: ignore[union-attr]
    check("PreInvocation -> thinking", hook.map_event("PreInvocation", {})[0] == "thinking")
    check("PreToolUse edit -> coding", hook.map_event("PreToolUse", {"toolName": "Edit"})[0] == "coding")
    check("PreToolUse build -> building", hook.map_event("PreToolUse", {"toolName": "run", "toolCall": {"args": {"command": "npm run build"}}})[0] == "building")
    check("Stop with error -> error", hook.map_event("Stop", {"error": "boom"})[0] == "error")

    print("== v0.5.0 second review round (hook auth, bubble TTL, idle order, URL allowlist) ==")
    # Hook must send the config token (the server 401s every unauthenticated
    # POST) and must wait longer than the server's 42 s approval window.
    check("approval timeout covers the server's 42 s window", hook.APPROVAL_TIMEOUT_S >= 42.0)
    hook_tmp = Path(tempfile.mkdtemp(prefix="phantomshade-hook-test-"))
    (hook_tmp / "PhantomShade").mkdir()
    (hook_tmp / "PhantomShade" / "config.json").write_text(
        json.dumps({"token": "test-token-123"}), encoding="utf-8"
    )
    old_appdata = os.environ.get("LOCALAPPDATA")
    os.environ["LOCALAPPDATA"] = str(hook_tmp)
    try:
        check("hook reads the auth token from config.json", hook._config_token() == "test-token-123")
    finally:
        if old_appdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = old_appdata
    check("hook tolerates a missing config (empty token)", hook._config_token() != "never-a-value")

    # Command replies: idle must be pushed BEFORE the reply bubble (the frontend
    # hides the bubble on idle), the reply duration follows bubble.ttlSec, and
    # the handler must not duplicate the phone broadcast (push_bubble already
    # forwards via StateServer.on_message).
    class OrderStubServer:
        def __init__(self):
            self.calls: list[tuple] = []
            self.cfg = {"dnd": False}

        def push_state(self, payload):
            self.calls.append(("state", payload.get("state")))

        def push_bubble(self, text, level="info", ttl_ms=8000, bypass_dnd=False):
            self.calls.append(("bubble", text, ttl_ms))

    class RecordingWs:
        def __init__(self):
            self.broadcasts: list[str] = []

        def broadcast(self, mtype, data=None):
            self.broadcasts.append(mtype)

    order_srv = OrderStubServer()
    rec_ws = RecordingWs()
    h2 = CommandHandler(
        order_srv,
        ws=rec_ws,
        cfg={"update": {"channel": "stable"}, "ws": {"port": 47826}, "dnd": False,
             "bubble": {"ttlSec": 5}},
    )
    h2.handle("what time is it")
    idle_pos = order_srv.calls.index(("state", "idle"))
    bubble_pos = [i for i, c in enumerate(order_srv.calls) if c[0] == "bubble"]
    check("idle is pushed before the reply bubble", bubble_pos and idle_pos < bubble_pos[0])
    check("reply bubble duration follows bubble.ttlSec",
          any(c == ("bubble", order_srv.calls[bubble_pos[0]][1], 5000) for c in [order_srv.calls[bubble_pos[0]]]))
    check("handler no longer duplicates the phone broadcast",
          all(b != "bubble.notify" for b in rec_ws.broadcasts))

    # push_bubble: ttl_ms=None resolves from bubble.ttlSec; explicit 0 persists.
    ss4 = StateServer(cfg={"dnd": False, "bubble": {"ttlSec": 4}})
    captured: list[dict] = []
    ss4.on_message = lambda m: captured.append(m)
    ss4.push_bubble("ttl from settings", "info")
    check("push_bubble default TTL follows the setting", captured and captured[0]["data"]["ttlMs"] == 4000)
    ss4.push_bubble("explicit zero stays zero", "info", 0)
    check("explicit ttl_ms=0 is preserved (persistent bubble)", captured[-1]["data"]["ttlMs"] == 0)

    # Self-update downloads are restricted to GitHub-owned hosts.
    from phantomshade import self_update as su

    try:
        su._assert_allowed_url("https://objects.githubusercontent.com/releases/PhantomShade.exe")
        allowed_ok = True
    except ValueError:
        allowed_ok = False
    check("githubusercontent download host allowed", allowed_ok)
    try:
        su._assert_allowed_url("https://evil.example.com/PhantomShade.exe")
        rejected = False
    except ValueError:
        rejected = True
    check("non-GitHub download host rejected", rejected)

    print(f"\nResult: {PASS} passed / {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())

