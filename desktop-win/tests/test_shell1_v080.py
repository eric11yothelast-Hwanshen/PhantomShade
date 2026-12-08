"""Shell 1 comprehensive tests for PhantomShade v0.8.0 (C1-C8, #01-#15, #89-#97, #99).

Pure-logic, zero-side-effect suite (stubs webbrowser/os.startfile/network,
isolates LOCALAPPDATA to a temporary directory).
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
import webbrowser
from pathlib import Path
from unittest import mock

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_ROOT.parent
sys.path.insert(0, str(DESKTOP_ROOT))
sys.path.insert(0, str(REPO_ROOT / "shared-protocol" / "types"))

# Stub side effects before importing application modules
_OPENED_URLS: list[str] = []
webbrowser.open = lambda url, *a, **kw: (_OPENED_URLS.append(str(url)), True)[1]  # type: ignore[assignment]
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **kw: None  # type: ignore[assignment]

from phantomshade import (  # noqa: E402
    api as api_mod,
    api_fragments,
    config as cfg_mod,
    config_schema,
    hotkey_manager,
    i18n,
    mdns,
    pet_windows,
    window_state,
    ws_server,
)
from phantomshade.ext import ExtDescriptor, registry as ext_registry  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402


class _FakeWindow:
    def __init__(self, width: int = 1200, height: int = 760, x: int = 50, y: int = 40) -> None:
        self.width = width
        self.height = height
        self.x = x
        self.y = y
        self.shown = True
        self.js_calls: list[str] = []
        self.events = type("Events", (), {"closed": None})()

    def show(self) -> None:
        self.shown = True

    def hide(self) -> None:
        self.shown = False

    def destroy(self) -> None:
        self.shown = False

    def evaluate_js(self, script: str) -> None:
        self.js_calls.append(script)


class _DummyWsConn:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.closed: list[tuple[int, str]] = []

    async def send(self, payload: str) -> None:
        self.sent.append(payload)

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed.append((code, reason))


def _run_node(script: str) -> str:
    proc = subprocess.run(
        ["node", "-e", script],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return proc.stdout.strip()


class TestC1ConfigSchema(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_c1_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        i18n.set_locale("zh-TW")

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        i18n.set_locale("zh-TW")
        self._tmp.cleanup()

    def test_defaults_and_legacy_v070_migration(self) -> None:
        legacy = {
            "x": 300,
            "petScale": 1.65,
            "dnd": True,
            "dnd.scheduleStart": "22:30",
            "dnd.scheduleEnd": "07:15",
            "dnd.autoFullscreenHide": "never_hide",
            "ui": {"locale": "en", "theme": "light"},
            "ws": {"port": 49100},
        }
        changed = config_schema.migrate_and_fill(legacy, raw_stored=json.loads(json.dumps(legacy)))
        self.assertTrue(changed)

        # Backfills new namespaces & preserves v0.7.0 bool dnd + migrates aliases
        self.assertIs(legacy["dnd"], True)
        self.assertEqual(legacy["appearance"]["scale"], 1.65)
        self.assertEqual(legacy["petScale"], 1.65)
        self.assertEqual(legacy["dndSchedule"]["scheduleStart"], "22:30")
        self.assertEqual(legacy["dndSchedule"]["scheduleEnd"], "07:15")
        self.assertEqual(legacy["dndSchedule"]["autoFullscreenHide"], "never_hide")
        self.assertEqual(legacy["link"]["port"], 49100)
        self.assertEqual(legacy["ui"]["bgTheme"], "midnight")
        self.assertTrue(legacy["pet"]["residentEnabled"])
        for ns in ("notify", "toast", "dndSchedule", "pet", "link", "time", "diag", "voice", "macro", "ai", "notes", "todo", "clipboard"):
            self.assertIn(ns, legacy, f"missing namespace {ns}")

    def test_api_set_setting_validation_clamping_and_batch(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)

        self.assertTrue(pa.set_setting("ui.surfaceOpacity", 9.9))
        self.assertEqual(cfg["ui"]["surfaceOpacity"], 0.96)
        self.assertTrue(pa.set_setting("ui.surfaceOpacity", 0.1))
        self.assertEqual(cfg["ui"]["surfaceOpacity"], 0.55)
        self.assertTrue(pa.set_setting("ui.fontScale", 2.0))
        self.assertEqual(cfg["ui"]["fontScale"], 1.30)

        # Sync appearance.scale <-> petScale
        self.assertTrue(pa.set_setting("appearance.scale", 1.8))
        self.assertEqual(cfg["appearance"]["scale"], 1.8)
        self.assertEqual(cfg["petScale"], 1.8)

        # Invalid type/enum/unknown rejected
        self.assertFalse(pa.set_setting("ui.bgTheme", "neon_invalid"))
        self.assertFalse(pa.set_setting("unknown.key.xyz", 123))

        batch_res = json.loads(
            pa.set_settings_batch(json.dumps({"ui.density": "compact", "bad.key": 1}))
        )
        self.assertFalse(batch_res["ok"])
        self.assertIn("ui.density", batch_res["applied"])
        self.assertIn("bad.key", batch_res["rejected"])
        self.assertEqual(cfg["ui"]["density"], "compact")

    def test_load_config_auto_migrates_disk_file(self) -> None:
        p = cfg_mod.config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"petScale": 1.4, "ui": {"locale": "en"}}), encoding="utf-8")
        loaded = cfg_mod.load_config()
        self.assertEqual(loaded["appearance"]["scale"], 1.4)
        self.assertEqual(loaded["ui"]["locale"], "en")
        self.assertIn("link", loaded)


class TestC2BridgeAndFrontErrorLog(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_c2_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_bridge_delayed_api_retries_and_toast(self) -> None:
        bridge_path = REPO_ROOT / "desktop-win" / "ui" / "shared" / "bridge.js"
        out = _run_node(
            f"""
const assert = require("assert");
const B = require({json.dumps(str(bridge_path))});

(async () => {{
  // 1) Simulate bridge missing for first 5 polls then appearing on poll 6
  let pollCount = 0;
  let flakeyCalls = 0;
  let loggedErrors = [];
  let toasts = [];
  B.setToastHandler((msg, level) => toasts.push({{ msg, level }}));

  const mockApi = {{
    log_front_error: (src, msg, stk) => {{ loggedErrors.push({{ src, msg }}); return true; }},
    ping_test: async (x) => "pong:" + x,
    flakey: async () => {{
      flakeyCalls++;
      if (flakeyCalls < 3) throw new Error("transient-" + flakeyCalls);
      return "recovered";
    }},
    always_fail: async () => {{ throw new Error("fatal-boom"); }},
  }};

  const getter = () => {{
    pollCount++;
    return pollCount >= 6 ? mockApi : null;
  }};

  const r1 = await B.safeBridgeCallWithOptions("ping_test", ["ok"], {{
    getApi: getter, pollMs: 5, readyTimeoutMs: 1000, callTimeoutMs: 500, retries: 2
  }});
  assert.strictEqual(r1, "pong:ok");
  assert(pollCount >= 6, "should wait across polls");

  // 2) Flakey API fails twice -> retries and recovers on 3rd attempt
  const r2 = await B.safeBridgeCallWithOptions("flakey", [], {{
    getApi: () => mockApi, pollMs: 5, readyTimeoutMs: 500, callTimeoutMs: 500, retries: 3
  }});
  assert.strictEqual(r2, "recovered");
  assert.strictEqual(flakeyCalls, 3);

  // 3) Exhausted retries -> logs front error & shows error toast
  let threw = false;
  try {{
    await B.safeBridgeCallWithOptions("always_fail", [], {{
      getApi: () => mockApi, pollMs: 5, readyTimeoutMs: 500, callTimeoutMs: 500, retries: 2
    }});
  }} catch (e) {{
    threw = true;
  }}
  assert(threw, "should reject after exhausting retries");
  assert(loggedErrors.some((e) => e.src.includes("always_fail")), "should invoke log_front_error");
  assert(toasts.some((t) => t.level === "error"), "should display error toast");
  console.log("C2_OK");
}})().catch((e) => {{ console.error(e); process.exit(1); }});
"""
        )
        self.assertEqual(out, "C2_OK")

    def test_python_log_front_error_writes_log_file(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)
        ok = pa.log_front_error("ui:settings", "Test UI Error 42", "at settings.js:99")
        self.assertTrue(ok)
        lp = cfg_mod.log_path()
        self.assertTrue(lp.is_file())
        content = lp.read_text(encoding="utf-8")
        self.assertIn("Test UI Error 42", content)


class TestC3ApiFacadeAndC4SpaPalette(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_c3_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_pet_api_facade_and_fragment_isolation(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)
        methods = pa.list_registered_methods()
        for expected in ("get_shell_state", "log_front_error", "set_settings_batch", "update_hotkey", "open_aux_window"):
            self.assertIn(expected, methods)

        # Registering custom fragment without touching api.py
        pkg_dir = Path(self._tmp.name) / "mock_frags"
        pkg_dir.mkdir(parents=True)
        (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
        (pkg_dir / "good_frag.py").write_text(
            "def install(api, register):\n    register('hello_frag', lambda self, name: f'hi {name}')\n",
            encoding="utf-8",
        )
        (pkg_dir / "broken_frag.py").write_text("raise RuntimeError('broken fragment')\n", encoding="utf-8")

        sys.path.insert(0, self._tmp.name)
        try:
            loaded = api_fragments.load_api_fragments(
                pa,
                pa.register_method,
                package_path=[str(pkg_dir)],
                package_name="mock_frags",
            )
            self.assertEqual(loaded, ["good_frag"])
            self.assertEqual(pa.hello_frag("Shell2"), "hi Shell2")
        finally:
            sys.path.remove(self._tmp.name)
            for mod_name in list(sys.modules):
                if mod_name == "mock_frags" or mod_name.startswith("mock_frags."):
                    sys.modules.pop(mod_name, None)

    def test_spa_8_tabs_and_100x_mount_stress_and_palette_providers(self) -> None:
        app_js = REPO_ROOT / "desktop-win" / "ui" / "app.js"
        palette_js = REPO_ROOT / "desktop-win" / "ui" / "palette.js"
        pages_dir = REPO_ROOT / "desktop-win" / "ui" / "pages"

        out = _run_node(
            f"""
const assert = require("assert");
const appMod = require({json.dumps(str(app_js))});
const palMod = require({json.dumps(str(palette_js))});
const homeDef = require({json.dumps(str(pages_dir / "home.js"))});
const skinDef = require({json.dumps(str(pages_dir / "skin-studio.js"))});
const voiceDef = require({json.dumps(str(pages_dir / "voice-macros.js"))});
const pairDef = require({json.dumps(str(pages_dir / "pairing.js"))});
const setDef = require({json.dumps(str(pages_dir / "settings.js"))});

// Minimal Node stub for createElement / querySelectorAll inside mount()
function makeStubEl() {{
  return {{
    innerHTML: "",
    textContent: "",
    value: "",
    checked: false,
    className: "",
    style: {{}},
    classList: {{ toggle() {{}}, add() {{}}, remove() {{}} }},
    children: [],
    append() {{}},
    appendChild() {{}},
    addEventListener() {{}},
    setAttribute() {{}},
    getAttribute() {{ return "idle"; }},
    querySelector() {{ return makeStubEl(); }},
    querySelectorAll() {{ return []; }},
  }};
}}
global.document = {{
  createElement: () => makeStubEl(),
  getElementById: () => makeStubEl(),
  querySelectorAll: () => [],
  addEventListener() {{}},
}};

// Track intervals during 100x mount stress test so zero timers leak
const origSetInterval = global.setInterval;
const origClearInterval = global.clearInterval;
const activeIntervals = new Set();
let nextTimerId = 1;
global.setInterval = (fn, ms) => {{ const id = nextTimerId++; activeIntervals.add(id); return id; }};
global.clearInterval = (id) => {{ activeIntervals.delete(id); }};

const reg = appMod.createPageRegistry();
[homeDef, skinDef, voiceDef, pairDef, setDef].forEach((d) => reg.registerPage(d.id, d));
reg.registerPage("notifications", {{ order: 50, title: "Notifs", render: () => "<div>n</div>" }});
reg.registerPage("tools-hooks", {{ order: 60, title: "Tools", render: () => "<div>t</div>" }});
reg.registerPage("diagnostics", {{ order: 70, title: "Diag", render: () => "<div>d</div>" }});
const list = reg.listPages();
assert.strictEqual(list.length, 8);
assert.deepStrictEqual(
  list.map((p) => p.id),
  ["home", "pet-skins", "voice-macros", "link", "notifications", "tools-hooks", "diagnostics", "settings"]
);

const mockState = {{
  version: "0.7.0",
  locale: "zh-TW",
  config: {{
    ui: {{ bgTheme: "midnight", theme: "dark", accentPreset: "purple", surfaceOpacity: 0.78 }},
    pet: {{ residentEnabled: true }},
    hotkey: {{ enabled: true, modifiers: ["ctrl"], vk: 75, label: "Ctrl+K" }},
    voice: {{ keywordsThreshold: 0.25 }},
    dnd: false,
  }},
  connection: {{ wsEnabled: true, wsPort: 47826, lanIp: "192.168.1.5", authenticatedCount: 0, pairedDevices: [] }},
  pet: {{ residentEnabled: true, appearance: {{ activeSkin: "default", scale: 1.0 }} }},
  voice: {{ status: {{ running: false }}, vu: {{ rms: 0, db: -60 }} }},
  stats: {{ commandCount: 2, totalNotifications: 5, todayNotifications: 1, dnd: false }},
  macros: [],
  agents: [],
  hotkeyPresets: [{{ id: "ctrl_k", modifiers: ["ctrl"], vk: 75, label: "Ctrl+K" }}],
}};

const ctx = {{
  getState: () => mockState,
  refreshState: async () => mockState,
  t: (k, fb) => fb || k,
  safeCall: async () => true,
  safeJson: async (m) => {{
    if (m === "list_skins") return [{{ id: "default", name: "Default", active: true, builtin: true }}];
    if (m === "get_appearance") return {{ scale: 1.0 }};
    if (m === "get_pomodoro_state") return {{ phase: "idle", remainingSec: 0 }};
    if (m === "get_pairing_info") return {{ hostname: "PC", lanIp: "127.0.0.1", port: 47826, authMode: "strict" }};
    if (m === "get_firewall_status") return {{ isWindows: false }};
    if (m === "voice_get_settings") return {{ voiceRunning: false, asr: {{ installed: false }} }};
    if (m === "voice_get_keywords") return {{ entries: [] }};
    if (m === "alias_list") return {{}};
    return [];
  }},
  toast: () => {{}},
  renderSkeleton: () => {{}},
  renderError: () => {{}},
  navigate: () => {{}},
  applyTheme: () => {{}},
}};

for (let i = 0; i < 100; i++) {{
  for (const def of [homeDef, skinDef, voiceDef, pairDef, setDef]) {{
    const html = def.render(ctx);
    assert(typeof html === "string" && html.length > 50, def.id + " empty render at iter " + i);
    const unmount = def.mount(makeStubEl(), ctx);
    if (typeof unmount === "function") unmount();
  }}
}}
assert.strictEqual(activeIntervals.size, 0, "leaked intervals after 100x unmount: " + activeIntervals.size);

// Restore interval functions & test Palette Provider Registry
global.setInterval = origSetInterval;
global.clearInterval = origClearInterval;

(async () => {{
  const preg = palMod.createProviderRegistry();
  preg.registerProvider(() => [
    {{ id: "p1", kind: "command", label: "Custom Plugin Action", keywords: "plugin" }},
    {{ id: "dup", kind: "command", label: "First" }},
  ]);
  preg.registerProvider(async () => [
    {{ id: "dup", kind: "command", label: "Duplicate Ignored" }},
    {{ id: "p2", kind: "macro", label: "Open Build Dashboard", keywords: "build" }},
  ]);
  preg.registerProvider(() => {{ throw new Error("faulty provider isolated"); }});
  const collected = await preg.collectItems({{}});
  assert.strictEqual(collected.length, 3);
  const hits = palMod.filterPaletteItems(collected, "build");
  assert.strictEqual(hits[0].id, "p2");
  console.log("C4_OK");
}})().catch((e) => {{ console.error(e); process.exit(1); }});
"""
        )
        self.assertEqual(out, "C4_OK")


class TestC5WindowStatePetWindowsAndMain(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_c5_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_window_state_first_launch_and_clamp(self) -> None:
        first = window_state.load_window_state()
        self.assertTrue(first["maximized"])
        self.assertGreaterEqual(first["width"], window_state.MIN_WIDTH)
        self.assertGreaterEqual(first["height"], window_state.MIN_HEIGHT)

        saved = window_state.save_window_state({"width": 300, "height": 200, "x": 15, "y": 25, "maximized": False})
        self.assertEqual(saved["width"], 880)
        self.assertEqual(saved["height"], 560)
        self.assertFalse(saved["maximized"])

        reloaded = window_state.load_window_state()
        self.assertEqual(reloaded["width"], 880)
        self.assertEqual(reloaded["height"], 560)
        self.assertFalse(reloaded["maximized"])

    def test_pet_window_manager_slots_and_resident_toggle(self) -> None:
        created: list[tuple[str, str]] = []

        def fake_factory(title, url="", **kwargs):
            created.append((title, url))
            return _FakeWindow()

        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)
        mgr = pet_windows.PetWindowManager(
            cfg=cfg,
            api=pa,
            ui_url="file:///pet.html",
            server=srv,
            window_factory=fake_factory,
        )

        w1 = mgr.ensure_slot(1)
        w2 = mgr.ensure_slot(2)
        w3 = mgr.ensure_slot(3)
        self.assertIsNotNone(w1)
        self.assertIn("slot=2", created[1][1])
        self.assertIn("slot=3", created[2][1])
        with self.assertRaises(ValueError):
            mgr.ensure_slot(4)

        mgr.set_resident(False)
        self.assertFalse(cfg["pet"]["residentEnabled"])
        self.assertFalse(w1.shown)
        self.assertFalse(w2.shown)
        self.assertFalse(w3.shown)

        mgr.set_resident(True)
        self.assertTrue(cfg["pet"]["residentEnabled"])
        self.assertTrue(w1.shown)

    def test_main_startup_architecture_and_aux_registry(self) -> None:
        main_src = (REPO_ROOT / "desktop-win" / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("def create_ext_window", main_src)
        self.assertIn("ui/app.html", main_src)
        self.assertIn("create_aux_window", main_src)
        for aux_id in ("palette", "mini_dock", "widget_card", "toast", "floating_chat"):
            self.assertIn(f'"{aux_id}"', main_src)
        self.assertIn('tr("tray.open_main"', main_src)
        self.assertIn('tr("tray.resident"', main_src)


class TestC6WsMdnsAndV2Contract(unittest.TestCase):
    def test_ws_custom_handler_auth_and_config_params(self) -> None:
        cfg = config_schema.build_defaults()
        cfg["link"]["pingIntervalSec"] = 15
        cfg["link"]["pingTimeoutSec"] = 45
        cfg["link"]["maxBackoffSec"] = 25
        cfg["link"]["mdnsName"] = "Office-PC"

        srv = ws_server.WsServer(cfg, use_tls=False)
        for v1_type in (
            "ping",
            "link.rtt",
            "hello",
            "voice.command",
            "approval.response",
            "pet.state",
            "url.open",
            "clipboard.sync",
            "findmyphone.ring",
            "device.status",
            "note.push",
        ):
            self.assertIn(v1_type, srv.list_handlers())

        self.assertEqual(srv.ping_interval, 15)
        self.assertEqual(srv.ping_timeout, 45)
        self.assertEqual(srv.max_backoff_sec, 25)
        self.assertEqual(mdns.resolve_mdns_name(cfg), "Office-PC")

        received: list[dict] = []
        srv.register_handler("notes.sync", lambda ws, mid, src, data, meta: received.append(data), require_auth=True)
        conn = _DummyWsConn()

        async def exercise() -> None:
            # Unauthenticated call must be blocked
            await srv._handle(
                conn,
                json.dumps({"v": 1, "id": "m1", "type": "notes.sync", "ts": 1, "src": "android", "data": {"n": 1}}),
            )
            self.assertEqual(len(received), 0)
            # Mark authenticated and retry
            srv._clients.add(conn)
            srv._authenticated_clients[conn] = {"deviceId": "dev-1", "name": "Phone"}
            await srv._handle(
                conn,
                json.dumps({"v": 1, "id": "m2", "type": "notes.sync", "ts": 2, "src": "android", "data": {"n": 2}}),
            )
            self.assertEqual(received, [{"n": 2}])

        asyncio.run(exercise())

    def test_shared_protocol_v2_frozen_types(self) -> None:
        import protocol as proto_py  # type: ignore[import-not-found]

        expected_v2 = ("notes.sync", "todo.sync", "macro.list", "skin.thumb.sync", "approval.push", "clipboard.history")
        for vt in expected_v2:
            self.assertIn(vt, proto_py.V2_EXTENSION_TYPES)

        kt_text = (REPO_ROOT / "shared-protocol" / "types" / "Protocol.kt").read_text(encoding="utf-8")
        md_text = (REPO_ROOT / "shared-protocol" / "PROTOCOL.md").read_text(encoding="utf-8")
        for vt in expected_v2:
            self.assertIn(vt, kt_text)
            self.assertIn(vt, md_text)


class TestC7I18nHotkeyAndC15Contrast(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_c7_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        i18n.set_locale("zh-TW")

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        i18n.set_locale("zh-TW")
        self._tmp.cleanup()

    def test_locale_parity_and_reserved_pet_namespace(self) -> None:
        self.assertEqual(i18n.DEFAULT_LOCALE, "zh-TW")
        for ns in i18n.NAMESPACES:
            en_map = i18n.load_namespace_bundle(ns, "en")
            zh_map = i18n.load_namespace_bundle(ns, "zh-TW")
            self.assertEqual(set(en_map.keys()), set(zh_map.keys()), f"key mismatch in {ns}")
            self.assertGreater(len(en_map), 0, f"empty bundle {ns}")

        pet_en = i18n.load_namespace_bundle("pet", "en")
        for reserved_key in ("pet.state.idle", "pet.approval.allow", "pet.resident.enabled"):
            self.assertIn(reserved_key, pet_en)

    def test_detect_system_locale_and_ext_i18n_and_broadcast(self) -> None:
        self.assertEqual(i18n.detect_system_locale(win_lang_id=0x0404), "zh-TW")
        self.assertEqual(i18n.detect_system_locale(win_lang_id=0x0804), "zh-TW")
        self.assertEqual(i18n.detect_system_locale(win_lang_id=0x0409), "en")

        ext_registry.clear()
        ext_registry.register(
            ExtDescriptor(
                ext_id="pairing",
                title="PhantomShade Pairing",
                window_url="ui/pairing.html",
                module_name="phantomshade.ext.link_ext",
                module=None,
                title_i18n_key="ext.pairing",
                page_id="link",
            )
        )
        i18n.set_locale("en")
        self.assertEqual(ext_registry.list_windows()[0]["title"], "PhantomShade Pairing")
        i18n.set_locale("zh-TW")
        self.assertEqual(ext_registry.list_windows()[0]["title"], "PhantomShade 跨端配對")

        # Locale change broadcasts i18n.changed to all windows & rebuilds tray (#91, #95)
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)
        main_w = _FakeWindow()
        pet_w = _FakeWindow()
        pal_w = _FakeWindow()
        tray_rebuilds: list[bool] = []
        pa.main_window = main_w
        pa.attach(pet_w)
        pa.palette_window = pal_w
        pa.on_tray_rebuild = lambda: tray_rebuilds.append(True)

        self.assertTrue(pa.set_setting("locale", "en"))
        self.assertEqual(len(tray_rebuilds), 1)
        for win in (main_w, pet_w, pal_w):
            self.assertTrue(any("i18n.changed" in js for js in win.js_calls))

    def test_default_ctrl_k_and_update_hotkey(self) -> None:
        self.assertEqual(hotkey_manager.DEFAULT_MODIFIERS, ["ctrl"])
        self.assertEqual(hotkey_manager.DEFAULT_VK, 0x4B)

        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)
        pa.hotkey_manager = mock.MagicMock()
        pa.hotkey_manager.reconfigure.return_value = True

        res = json.loads(pa.update_hotkey(json.dumps(["alt"]), 0x20, True))
        self.assertTrue(res["ok"])
        self.assertEqual(res["label"], "Alt+Space")
        self.assertFalse(res["conflict"])
        self.assertEqual(cfg["hotkey"]["vk"], 0x20)

    def test_wcag_21_contrast_all_288_theme_combinations(self) -> None:
        app_js = REPO_ROOT / "desktop-win" / "ui" / "app.js"
        out = _run_node(
            f"""
const m = require({json.dumps(str(app_js))});
const T = m.theme;
let total = 0;
for (const bg of Object.keys(T.BG_THEMES)) {{
  for (const mode of ["dark", "light"]) {{
    for (const hc of [false, true]) {{
      for (const acc of Object.keys(T.ACCENT_PRESETS)) {{
        for (const op of [0.55, 0.78, 0.96]) {{
          total++;
          const tok = T.computeThemeTokens({{
            bgTheme: bg, theme: mode, highContrast: hc, accentPreset: acc, surfaceOpacity: op
          }});
          const minR = hc ? 7.0 : 4.5;
          for (const k of ["textPrimary", "textSecondary", "textMuted", "accentText", "success", "warning", "error"]) {{
            const ratio = T.contrastRatio(tok[k], tok.effSurfaceHex);
            if (ratio < minR) {{
              console.error("Contrast failure:", bg, mode, hc, acc, op, k, ratio);
              process.exit(1);
            }}
          }}
          if (T.contrastRatio(tok.onAccent, tok.accent) < 4.5) {{
            console.error("onAccent failure:", bg, mode, hc, acc, op);
            process.exit(1);
          }}
        }}
      }}
    }}
  }}
}}
console.log(String(total));
"""
        )
        self.assertEqual(int(out), 288)


if __name__ == "__main__":
    unittest.main(verbosity=2)
