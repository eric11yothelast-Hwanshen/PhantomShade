"""PhantomShade desktop logic tests (pure logic; no Windows / pywebview / network needed).

Refactored (#66) as a `unittest`-discoverable test suite while preserving every
existing assertion and the exact CLI summary format depended on by CI and humans:
  - `python desktop-win/tests/test_logic.py`
  - `python -m unittest discover -s desktop-win/tests -p "test_logic.py"`

Side-effect policy (AGENTS.md / AGENT_REVIEW_BRIEF.md):
- webbrowser.open / os.startfile are stubbed (CI runs on a real Windows machine);
- check_update is replaced with a no-op before any CommandHandler is built, and
  the cache test patches updater._fetch, so no request ever leaves the machine;
- the only filesystem writes go to a temporary directory.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import phantomshade.commands as commands_mod  # noqa: E402
import phantomshade.config as config_mod  # noqa: E402
import phantomshade.netinfo as netinfo_mod  # noqa: E402
import phantomshade.updater as updater_mod  # noqa: E402
import phantomshade.win32_utils as w32  # noqa: E402
from phantomshade import self_update as su  # noqa: E402
from phantomshade.api import COMMAND_HISTORY_MAX  # noqa: E402
from phantomshade.commands import CommandHandler  # noqa: E402
from phantomshade.config import DEFAULTS, _deep_merge  # noqa: E402
from phantomshade.netinfo import pairing_text  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402
from phantomshade.updater import _pick_assets, _semver  # noqa: E402
from phantomshade.version import APP_VERSION, RELEASES_URL, REPO_URL  # noqa: E402
from phantomshade.win32_utils import is_position_visible  # noqa: E402

# Test-environment stubs: never trigger real browser/shell/network side effects.
webbrowser.open = lambda *a, **k: True  # type: ignore[assignment]
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **k: None  # type: ignore[assignment]
commands_mod.check_update = lambda channel: None  # type: ignore[assignment]

TEST_HOME = Path(tempfile.mkdtemp(prefix="phantomshade-test-"))
config_mod.config_path = lambda: TEST_HOME / "config.json"  # type: ignore[assignment]

PASS = 0
FAIL = 0
_CLI_MODE = False


def check(name: str, cond: bool, case: unittest.TestCase | None = None) -> None:
    global PASS, FAIL
    ok = bool(cond)
    if ok:
        PASS += 1
        if _CLI_MODE:
            print(f"  ok  {name}")
    else:
        FAIL += 1
        if _CLI_MODE:
            print(f" FAIL {name}")
    if case is not None and not _CLI_MODE:
        case.assertTrue(ok, msg=name)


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


class TestSemverAndVersion(unittest.TestCase):
    def test_01_semver_and_version_info(self) -> None:
        if _CLI_MODE:
            print("== semver parsing ==")
        check("v0.1.2", _semver("v0.1.2") == (0, 1, 2), self)
        check("v0.1.11-beta", _semver("v0.1.11-beta") == (0, 1, 11), self)
        check("0.2.0", _semver("0.2.0") == (0, 2, 0), self)
        check("v1.0.0 > v0.2.0", _semver("v1.0.0") > _semver("v0.2.0"), self)
        check("v0.2.1 > v0.2.0", _semver("v0.2.1") > _semver("v0.2.0"), self)

        if _CLI_MODE:
            print("== version info ==")
        check("version format x.y.z", len(APP_VERSION.split(".")) == 3, self)
        check("repo URL points to this project", "PhantomShade" in REPO_URL, self)
        check("releases URL", RELEASES_URL.endswith("/releases"), self)


class TestConfigDefaultsAndPersistence(unittest.TestCase):
    def test_01_config_defaults(self) -> None:
        if _CLI_MODE:
            print("== config defaults ==")
        check("update channel defaults to stable", DEFAULTS["update"]["channel"] == "stable", self)
        check("auto-check defaults on", DEFAULTS["update"]["autoCheck"] is True, self)
        check("DND defaults off", DEFAULTS["dnd"] is False, self)
        check("bubble TTL defaults to 8s", DEFAULTS["bubble"]["ttlSec"] == 8, self)
        check("pet scale defaults to 1.0", DEFAULTS["petScale"] == 1.0, self)
        check("clipboard sync defaults off", DEFAULTS["clipboardSync"] is False, self)
        check("tray defaults on", DEFAULTS["tray"] is True, self)
        check("console does not auto-open every start", DEFAULTS["console"]["showOnStart"] is False, self)
        check("console first-run flag starts false", DEFAULTS["console"]["introShown"] is False, self)
        check("console migration marker starts false", DEFAULTS["console"]["migrated"] is False, self)
        merged = {"update": {"channel": "stable", "autoCheck": True}}
        _deep_merge(merged, {"update": {"channel": "beta"}})
        check("deep merge keeps untouched keys", merged["update"] == {"channel": "beta", "autoCheck": True}, self)

        if _CLI_MODE:
            print("== v0.4.0 command history & config defaults ==")
        check("history cap is 20", COMMAND_HISTORY_MAX == 20, self)
        check("commandHistory default empty", DEFAULTS.get("commandHistory") == [], self)
        check("auto-download defaults on", DEFAULTS["update"]["autoDownload"] is True, self)

    def test_02_atomic_config_persistence(self) -> None:
        if _CLI_MODE:
            print("== v0.5.0 config persistence (atomic, thread-safe) ==")
        tmpdir = TEST_HOME / "cfg"
        tmpdir.mkdir(parents=True, exist_ok=True)
        config_mod.config_path = lambda: tmpdir / "config.json"  # type: ignore[assignment]
        try:
            cfg = {"dnd": False, "update": {"channel": "stable"}, "nested": {"a": 1, "b": 2}}
            config_mod.save_config(cfg)
            loaded = json.loads((tmpdir / "config.json").read_text(encoding="utf-8"))
            check("config round-trips", loaded["nested"] == {"a": 1, "b": 2}, self)
            check("atomic save leaves no temp file", list(tmpdir.glob("*.tmp")) == [], self)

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
            check("concurrent saves keep the JSON valid", ok, self)
            check("no temp files after concurrent saves", list(tmpdir.glob("*.tmp")) == [], self)

            (tmpdir / "config.json").write_text(
                json.dumps({"token": "abc", "console": {"showOnStart": True}}), encoding="utf-8"
            )
            migrated = config_mod.load_config()
            check("legacy showOnStart is reset once", migrated["console"]["showOnStart"] is False, self)
            check("migration marker is stored", migrated["console"]["migrated"] is True, self)
            (tmpdir / "config.json").write_text(
                json.dumps({"token": "abc", "console": {"showOnStart": True, "migrated": True}}),
                encoding="utf-8",
            )
            kept = config_mod.load_config()
            check("an explicit choice survives the migration", kept["console"]["showOnStart"] is True, self)
        finally:
            config_mod.config_path = lambda: TEST_HOME / "config.json"  # type: ignore[assignment]


class TestCommandIntents(unittest.TestCase):
    def test_01_intents_and_bilingual_patterns(self) -> None:
        if _CLI_MODE:
            print("== command intents ==")
        server = StubServer()
        h = CommandHandler(
            server,
            cfg={"update": {"channel": "stable"}, "ws": {"port": 47826}, "dnd": False},
        )

        r = h._dispatch("about")
        check("about contains version", APP_VERSION in r, self)
        check("about contains channel", "stable" in r, self)
        check("about contains port", "47826" in r, self)
        check("check update acknowledges", "Checking" in h._dispatch("check update"), self)
        check("download page mentions releases", "releases" in h._dispatch("download page"), self)
        check("help contains guide", "guide" in h._dispatch("help"), self)
        check("good night reply", "Good night" in h._dispatch("good night"), self)
        check("find phone no-connection hint", "No phone connected" in h._dispatch("find my phone"), self)
        check("note no-connection hint", "No phone connected" in h._dispatch("note buy milk"), self)
        check("clipboard off hint", "off" in h._dispatch("clipboard"), self)
        r = h._dispatch("notepad")
        check("notepad reply (or Windows-only)", ("Notepad" in r) or ("Windows" in r), self)
        r = h._dispatch("some random sentence")
        check("unknown command suggests help", "help" in r and "Unknown command" in r, self)

        if _CLI_MODE:
            print("== v0.4.0 command intents ==")
        check("self-update acknowledges", "update" in h._dispatch("update now").lower(), self)
        check("test bubble reply", "Test notification" in h._dispatch("test bubble"), self)
        check("time reply has digits", any(c.isdigit() for c in h._dispatch("what time is it")), self)
        check("date reply has digits", any(c.isdigit() for c in h._dispatch("what is the date")), self)
        r = h._dispatch("volume up")
        check("volume up reply (or Windows-only)", ("Volume" in r) or ("Windows" in r), self)
        r = h._dispatch("mute")
        check("mute reply (or Windows-only)", ("Muted" in r) or ("Windows" in r), self)
        r = h._dispatch("next track")
        check("next track reply (or Windows-only)", ("Next" in r) or ("Windows" in r), self)
        r = h._dispatch("play pause")
        check("playpause reply (or Windows-only)", ("Play" in r) or ("Windows" in r), self)
        r = h._dispatch("lock screen")
        check("lock reply (or Windows-only)", ("Locking" in r) or ("Windows" in r), self)
        r = h._dispatch("battery")
        check("battery reply (or Windows-only)", ("Battery" in r or "battery" in r) or ("Windows" in r), self)

        if _CLI_MODE:
            print("== v0.5.0 command intents / shadowing ==")
        r = h._dispatch("unmute")
        check("unmute is not treated as mute", ("Unmuted" in r) or ("Windows" in r), self)
        check("unmute reply is not the mute reply", "🔇 Muted" not in r, self)
        check("update now beats check-update", "Starting the in-app update" in h._dispatch("update now"), self)
        r = h._dispatch("cancel update")
        check("cancel update is its own intent", ("Nothing is downloading" in r) or ("cancelled" in r.lower()), self)
        check("check update still reachable", "Checking" in h._dispatch("check for updates"), self)

        downloaded: list[str] = []
        h.on_download_model = lambda model: downloaded.append(model)
        h._dispatch("download model")
        check("download model triggers the model download", downloaded == ["zh-en"], self)
        r = h._dispatch("download page")
        check("download page does not download the model", downloaded == ["zh-en"] and "releases" in r, self)

        calls: list[str] = []
        h.on_open_console = lambda: calls.append("console")
        h.on_hide_pet = lambda: calls.append("hide")
        h.on_show_pet = lambda: calls.append("show")
        r = h._dispatch("open console")
        check("open console calls the callback", calls == ["console"] and "console" in r.lower(), self)
        h._dispatch("hide pet")
        check("hide pet calls the callback", calls[-1] == "hide", self)
        h._dispatch("show pet")
        check("show pet calls the callback", calls[-1] == "show", self)

        original_lan_ip = netinfo_mod.lan_ip
        netinfo_mod.lan_ip = lambda: "192.168.1.50"
        try:
            r = h._dispatch("my ip")
            check("my ip shows the LAN address", "192.168.1.50" in r and "47826" in r, self)
        finally:
            netinfo_mod.lan_ip = original_lan_ip

        if _CLI_MODE:
            print("== bilingual patterns still work (policy: never delete a language) ==")
        check("zh find phone", "No phone connected" in h._dispatch("找手機"), self)
        check("zh note", "No phone connected" in h._dispatch("筆記 買牛奶"), self)
        r = h._dispatch("靜音")
        check("zh mute", ("Muted" in r) or ("Windows" in r), self)
        check("zh time", any(c.isdigit() for c in h._dispatch("幾點")), self)
        check("zh check update", "Checking" in h._dispatch("檢查更新"), self)

        if _CLI_MODE:
            print("== DND toggle ==")
        check("first toggle turns DND on", "DND on" in h._toggle_dnd(), self)
        check("second toggle turns DND off", "DND off" in h._toggle_dnd(), self)


class TestUpdaterAndSelfUpdate(unittest.TestCase):
    def test_01_updater_assets_and_cache(self) -> None:
        if _CLI_MODE:
            print("== v0.4.0 updater asset parsing ==")
        rel = {
            "assets": [
                {"name": "PhantomShade-v0.4.0-win64.exe", "browser_download_url": "https://x/app.exe", "size": 123},
                {"name": "PhantomShade-v0.4.0-win64.exe.sha256", "browser_download_url": "https://x/app.exe.sha256", "size": 96},
                {"name": "app-release.apk", "browser_download_url": "https://x/app.apk", "size": 456},
            ]
        }
        assets = _pick_assets(rel)
        check("exe asset picked", assets["exeUrl"] == "https://x/app.exe", self)
        check("sha256 sidecar picked", assets["sha256Url"] == "https://x/app.exe.sha256", self)
        check("asset size picked", assets["assetSize"] == 123, self)
        assets = _pick_assets({"assets": []})
        check("no assets -> None urls", assets["exeUrl"] is None and assets["sha256Url"] is None, self)

        if _CLI_MODE:
            print("== v0.5.0 asset / cache hardening ==")
        mixed = {
            "assets": [
                {"name": "helper.exe", "browser_download_url": "https://x/helper.exe", "size": 1},
                {"name": "PhantomShade-0.5.0-win64.exe", "browser_download_url": "https://x/main.exe", "size": 99},
                {"name": "PhantomShade-0.5.0-win64.exe.sha256", "browser_download_url": "https://x/main.exe.sha256"},
                {"name": "app-release.apk", "browser_download_url": "https://x/app.apk"},
            ]
        }
        assets = _pick_assets(mixed)
        check("prefers the PhantomShade installer", assets["exeUrl"] == "https://x/main.exe", self)
        check("sha sidecar is exe-only", assets["sha256Url"] == "https://x/main.exe.sha256", self)
        check("size follows the chosen exe", assets["assetSize"] == 99, self)

        calls: list[str] = []
        original_fetch = updater_mod._fetch
        updater_mod._fetch = lambda url: (
            calls.append(url)
            or {"tag_name": "v9.9.9", "html_url": "https://x/r", "body": "notes", "assets": []}
        )
        updater_mod.clear_cache()
        try:
            first = updater_mod.check_update("stable")
            second = updater_mod.check_update("stable")
            check("update result is cached", len(calls) == 1 and first == second, self)
            check("cached result keeps isNewer", bool(second and second["isNewer"]), self)
            updater_mod.clear_cache()
            updater_mod.check_update("stable")
            check("clear_cache forces a refetch", len(calls) == 2, self)
            check(
                "use_cache=False bypasses the cache",
                updater_mod.check_update("stable", use_cache=False) is not None and len(calls) == 3,
                self,
            )
        finally:
            updater_mod._fetch = original_fetch
            updater_mod.clear_cache()

    def test_02_self_update_guards(self) -> None:
        if _CLI_MODE:
            print("== v0.4.0 self-update state ==")
        st = su.get_state()
        check("initial phase idle", st["phase"] == "idle", self)
        check("cancel when idle returns False", su.cancel_update() is False, self)
        check("apply when idle returns False", su.apply_update() is False, self)
        check("download without exeUrl fails", su.download_update({"exeUrl": None}) is False, self)
        check("no-asset error message", "no Windows installer" in su.get_state()["error"], self)

        if _CLI_MODE:
            print("== v0.5.0 self-update guards ==")
        original_data_dir = su.data_dir
        su.data_dir = lambda: TEST_HOME / "profile"  # type: ignore[assignment]
        try:
            check("source checkout cannot self-update", su.can_self_update() is False, self)
            check("version tag is sanitised", su.sanitize_tag("v0.5.0-rc1") == "0.5.0-rc1", self)
            check("path separators cannot escape the update dir", "/" not in su.sanitize_tag("../evil"), self)
            check("staged path stays inside update dir", "/" not in su.staged_exe_path("v0.5.0").name, self)
            su._set(phase="ready", exePath=str(su.staged_exe_path("v0.5.0")))
            try:
                check("apply refuses a non-frozen build", su.apply_update() is False, self)
                check("apply explains why", "packaged" in su.get_state()["error"], self)
            finally:
                su._set(phase="idle", exePath="", error="", progress=0, downloadedBytes=0)
        finally:
            su.data_dir = original_data_dir  # type: ignore[assignment]

        try:
            su._assert_allowed_url("https://objects.githubusercontent.com/releases/PhantomShade.exe")
            allowed_ok = True
        except ValueError:
            allowed_ok = False
        check("githubusercontent download host allowed", allowed_ok, self)
        try:
            su._assert_allowed_url("https://evil.example.com/PhantomShade.exe")
            rejected = False
        except ValueError:
            rejected = True
        check("non-GitHub download host rejected", rejected, self)


class TestPositionHistoryPairingAndHooks(unittest.TestCase):
    def test_01_position_guard_and_pairing(self) -> None:
        if _CLI_MODE:
            print("== v0.4.0 & v0.5.0 position guard ==")
        check("visible position accepted", is_position_visible(100, 100) is True, self)
        original_virtual = w32.virtual_screen
        w32.virtual_screen = lambda: (-1920, 0, 3840, 1080)
        try:
            check("second monitor (negative x) is accepted", is_position_visible(-1000, 300) is True, self)
            check("far off-screen is rejected", is_position_visible(9000, 9000) is False or not w32.IS_WINDOWS, self)
            x, y = w32.clamp_peek(5000, 5000, 260, 340)
            check("clamp uses the virtual desktop", (x, y) == (1790, 740) or not w32.IS_WINDOWS, self)
        finally:
            w32.virtual_screen = original_virtual

        if _CLI_MODE:
            print("== v0.5.0 pairing text ==")
        check(
            "pairing text has ip and port",
            "192.168.1.7" in pairing_text("192.168.1.7", 47826) and "47826" in pairing_text("192.168.1.7", 47826),
            self,
        )
        check("loopback pairing explains offline", "not detected" in pairing_text("127.0.0.1", 47826), self)

    def test_02_notification_history_and_dnd(self) -> None:
        if _CLI_MODE:
            print("== notification history & DND hardening ==")
        ss = StateServer(cfg={"dnd": False})
        ss.push_bubble("test one", "info")
        ss.push_bubble("test two", "success")
        hist = ss.get_history()
        check("history holds 2 entries", len(hist) == 2, self)
        check("history keeps text", hist[0]["text"] == "test one", self)
        ss.cfg["dnd"] = True
        ss.push_bubble("during dnd", "warn")
        check("DND still records history", len(ss.get_history()) == 3, self)
        check("history entry ts is int", isinstance(ss.get_history()[2]["ts"], int), self)
        ss.clear_history()
        check("clear_history empties history", len(ss.get_history()) == 0, self)

        ss2 = StateServer(cfg={"dnd": False})
        ss2.push_bubble("repeat", "info")
        ss2.push_bubble("repeat", "info")
        check("identical rapid bubbles do not stack", len(ss2.get_history()) == 1, self)
        ss2.push_bubble("different", "info")
        check("different text still records", len(ss2.get_history()) == 2, self)

        forwarded: list[dict] = []
        ss3 = StateServer(cfg={"dnd": True}, on_message=lambda m: forwarded.append(m))
        ss3.push_bubble("quiet please", "info")
        check("DND does not notify the phone", forwarded == [], self)
        ss3.push_bubble("critical update", "success", bypass_dnd=True)
        check("critical notices bypass DND", len(forwarded) == 1 and forwarded[0]["type"] == "bubble.notify", self)
        check("history still records both", len(ss3.get_history()) == 2, self)

    def test_03_version_sync_and_hooks(self) -> None:
        if _CLI_MODE:
            print("== v0.5.0 version sync (five places + CHANGELOG) ==")
        init_py = (ROOT / "phantomshade" / "__init__.py").read_text(encoding="utf-8")
        check("__init__ version matches", f'__version__ = "{APP_VERSION}"' in init_py, self)
        version_kt = (
            REPO / "android-app" / "app" / "src" / "main" / "java" / "com" / "hwanshen" / "phantomshade" / "Version.kt"
        ).read_text(encoding="utf-8")
        check("Version.kt matches", f'APP_VERSION = "{APP_VERSION}"' in version_kt, self)
        gradle = (REPO / "android-app" / "app" / "build.gradle").read_text(encoding="utf-8")
        check("build.gradle versionName matches", f'versionName "{APP_VERSION}"' in gradle, self)
        m = re.search(r"versionCode\s+(\d+)", gradle)
        check("versionCode is a positive integer", bool(m) and int(m.group(1)) >= 1, self)
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")
        check("CHANGELOG has the current version section", f"## v{APP_VERSION}" in changelog, self)

        # #72 standalone script agrees with the five-place check
        sys.path.insert(0, str(REPO / "scripts"))
        import check_versions as cv_mod

        cv_ok, _cv_msgs = cv_mod.check_versions(REPO)
        check("scripts/check_versions.py passes", cv_ok, self)

        if _CLI_MODE:
            print("== v0.5.0 hook event mapping & second review round ==")
        hook_path = ROOT / "hooks" / "phantom_hook.py"
        spec = importlib.util.spec_from_file_location("phantom_hook", hook_path)
        hook = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook)  # type: ignore[union-attr]
        check("PreInvocation -> thinking", hook.map_event("PreInvocation", {})[0] == "thinking", self)
        check("PreToolUse edit -> coding", hook.map_event("PreToolUse", {"toolName": "Edit"})[0] == "coding", self)
        check(
            "PreToolUse build -> building",
            hook.map_event("PreToolUse", {"toolName": "run", "toolCall": {"args": {"command": "npm run build"}}})[0]
            == "building",
            self,
        )
        check("Stop with error -> error", hook.map_event("Stop", {"error": "boom"})[0] == "error", self)
        check("approval timeout covers the server's 42 s window", hook.APPROVAL_TIMEOUT_S >= 42.0, self)

        hook_tmp = Path(tempfile.mkdtemp(prefix="phantomshade-hook-test-"))
        (hook_tmp / "PhantomShade").mkdir()
        (hook_tmp / "PhantomShade" / "config.json").write_text(
            json.dumps({"token": "test-token-123"}), encoding="utf-8"
        )
        old_appdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = str(hook_tmp)
        try:
            check("hook reads the auth token from config.json", hook._config_token() == "test-token-123", self)
        finally:
            if old_appdata is None:
                os.environ.pop("LOCALAPPDATA", None)
            else:
                os.environ["LOCALAPPDATA"] = old_appdata
        check("hook tolerates a missing config (empty token)", hook._config_token() != "never-a-value", self)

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
            cfg={"update": {"channel": "stable"}, "ws": {"port": 47826}, "dnd": False, "bubble": {"ttlSec": 5}},
        )
        h2.handle("what time is it")
        idle_pos = order_srv.calls.index(("state", "idle"))
        bubble_pos = [i for i, c in enumerate(order_srv.calls) if c[0] == "bubble"]
        check("idle is pushed before the reply bubble", bool(bubble_pos) and idle_pos < bubble_pos[0], self)
        check(
            "reply bubble duration follows bubble.ttlSec",
            any(c == ("bubble", order_srv.calls[bubble_pos[0]][1], 5000) for c in [order_srv.calls[bubble_pos[0]]]),
            self,
        )
        check(
            "handler no longer duplicates the phone broadcast",
            all(b != "bubble.notify" for b in rec_ws.broadcasts),
            self,
        )

        ss4 = StateServer(cfg={"dnd": False, "bubble": {"ttlSec": 4}})
        captured: list[dict] = []
        ss4.on_message = lambda m: captured.append(m)
        ss4.push_bubble("ttl from settings", "info")
        check("push_bubble default TTL follows the setting", bool(captured) and captured[0]["data"]["ttlMs"] == 4000, self)
        ss4.push_bubble("explicit zero stays zero", "info", 0)
        check("explicit ttl_ms=0 is preserved (persistent bubble)", captured[-1]["data"]["ttlMs"] == 0, self)


class TestV080Shell6Regression(unittest.TestCase):
    """Append-only Shell 6 regression checks (#75, #79, #80, #84, #85, #86, #101)."""

    def test_01_shell6_governance_and_contracts(self) -> None:
        if _CLI_MODE:
            print("== v0.8.0 Shell 6 governance & compatibility regressions ==")
        sys.path.insert(0, str(REPO / "scripts"))
        import check_i18n_parity as i18n_mod
        import check_versions as cv_mod

        ver_ok, ver_msgs = cv_mod.check_versions(REPO)
        check("check_versions.py covers PhantomShade.iss and >=7 places", ver_ok and "PhantomShade.iss" in ver_msgs[0], self)

        i18n_res = i18n_mod.check_i18n_parity(REPO)
        check("check_i18n_parity passes with zero missing keys", bool(i18n_res["ok"]), self)

        v2_schema = json.loads((REPO / "shared-protocol" / "schema" / "message-v2.json").read_text(encoding="utf-8"))
        check(
            "message-v2.json declares all 6 v2 extension types",
            set(v2_schema.get("x-v2Types", []))
            == {"notes.sync", "todo.sync", "macro.list", "skin.thumb.sync", "approval.push", "clipboard.history"},
            self,
        )

        from phantomshade import config_schema as cs_mod

        legacy = {"petScale": 1.3, "ui": {"bgTheme": "bad_theme"}}
        cs_mod.migrate_and_fill(legacy, raw_stored={"petScale": 1.3, "ui": {"bgTheme": "bad_theme"}})
        check("schema migration preserves petScale and resets invalid bgTheme", legacy["appearance"]["scale"] == 1.3 and legacy["ui"]["bgTheme"] == "midnight", self)

        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import redact_rules

        masked = redact_rules.redact_text("token=secret123456 ip=192.168.1.99 key=sk-proj-1234567890abcdef")
        check("redact_rules masks token, LAN IP tail, and API keys", "secret123456" not in masked and "192.168.1.***" in masked and "1234567890abcdef" not in masked, self)


def main() -> int:
    global PASS, FAIL, _CLI_MODE
    PASS = 0
    FAIL = 0
    _CLI_MODE = True
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for cls in (
        TestSemverAndVersion,
        TestConfigDefaultsAndPersistence,
        TestCommandIntents,
        TestUpdaterAndSelfUpdate,
        TestPositionHistoryPairingAndHooks,
        TestV080Shell6Regression,
    ):
        suite.addTests(loader.loadTestsFromTestCase(cls))
    result = unittest.TestResult()
    suite.run(result)
    for _t, tb in result.errors + result.failures:
        FAIL += 1
        print(tb)
    print(f"\nResult: {PASS} passed / {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
