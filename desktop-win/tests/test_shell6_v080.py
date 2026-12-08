"""Shell 6 comprehensive verification suite for PhantomShade v0.8.0 (#75-#88, #101-#103).

Pure-logic, zero-side-effect tests (isolates LOCALAPPDATA to temp dirs,
stubs webbrowser/os.startfile, closes SQLite handles cleanly, uses Node.js
for JS contract checks and Python stdlib + Pillow only).
"""
from __future__ import annotations

import ast
import copy
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import webbrowser
from pathlib import Path
from typing import Any

TESTS_DIR = Path(__file__).resolve().parent
DESKTOP_ROOT = TESTS_DIR.parent
REPO_ROOT = DESKTOP_ROOT.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"

for p in (str(DESKTOP_ROOT), str(TESTS_DIR), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

# Stub external side effects
webbrowser.open = lambda *a, **kw: True  # type: ignore[assignment]
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **kw: None  # type: ignore[assignment]

import check_i18n_parity as i18n_parity_mod  # noqa: E402
import check_versions as ver_mod  # noqa: E402
import measure_idle_cpu as idle_cpu_mod  # noqa: E402
import py_compile_all as pycompile_mod  # noqa: E402
import redact_rules  # noqa: E402
from phantomshade import api as api_mod, config as cfg_mod, config_schema, i18n, skin_engine  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402
from phantomshade.version import APP_VERSION  # noqa: E402


_JS_NON_CODE_RE = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`"""
)


def _blank_js_string_literals(text: str) -> str:
    """Blank out JS strings/comments while preserving line breaks.

    i18n keys such as ``"pet.menu.quit"`` live inside string literals and must not
    be mistaken for config property reads by the static key scanner. Comments are
    consumed first so an apostrophe inside ``// don't`` cannot desynchronise the
    quote pairing for the rest of the file.
    """

    def _blank(match: re.Match[str]) -> str:
        return re.sub(r"[^\n]", " ", match.group(0))

    return _JS_NON_CODE_RE.sub(_blank, text)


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


class Test75ConfigMigrationAndConvergence(unittest.TestCase):
    """#75: v0.5.0/v0.6.0/v0.7.0 migration matrix + JS config key convergence."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_s6_75_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        self._orig_cfg_path = cfg_mod.config_path

    def tearDown(self) -> None:
        cfg_mod.config_path = self._orig_cfg_path  # type: ignore[assignment]
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def _load_sample(self, name: str, payload: Any) -> dict[str, Any]:
        p = Path(self._tmp.name) / f"{name}.json"
        if isinstance(payload, str):
            p.write_text(payload, encoding="utf-8")
        else:
            p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        cfg_mod.config_path = lambda: p  # type: ignore[assignment]
        return cfg_mod.load_config()

    def _migrate_raw(self, raw: dict[str, Any]) -> dict[str, Any]:
        work = copy.deepcopy(raw)
        config_schema.migrate_and_fill(work, raw_stored=copy.deepcopy(raw))
        return work

    def test_three_generation_migration_matrix(self) -> None:
        # 1) v0.5.0 sample: legacy top-level keys, unmigrated console, bad bubble ttl, missing v0.8 namespaces
        v050 = {
            "x": 420,
            "y": 180,
            "petScale": 1.45,
            "token": "v050-tok-abc",
            "dnd": True,
            "autostart": False,
            "tray": True,
            "clipboardSync": True,
            "bubble": {"ttlSec": "invalid-ttl"},
            "console": {"showOnStart": True, "introShown": True, "migrated": False},
            "update": {"channel": "beta", "autoCheck": "yes"},
            "ws": {"port": 48100},
        }
        for c5 in (self._migrate_raw(v050), self._load_sample("v050", v050)):
            self.assertEqual(c5["x"], 420)
            self.assertEqual(c5["y"], 180)
            self.assertEqual(c5["appearance"]["scale"], 1.45)
            self.assertEqual(c5["petScale"], 1.45)
            self.assertIs(c5["dnd"], True)
            self.assertTrue(c5["clipboardSync"])
            self.assertEqual(c5["bubble"]["ttlSec"], 8)  # bad type -> schema default
            self.assertFalse(c5["console"]["showOnStart"])  # one-time v0.5 reset
            self.assertTrue(c5["console"]["migrated"])
            self.assertEqual(c5["update"]["channel"], "beta")
            self.assertTrue(c5["update"]["autoCheck"])
            self.assertEqual(c5["link"]["port"], 48100)  # ws.port -> link.port
            for spec in config_schema.SCHEMA_FIELDS:
                self.assertTrue(config_schema.has_path(c5, spec.path), msg=f"v0.5.0 missing {spec.path}")

        # 2) v0.6.0 sample: nested dnd dict + flat dnd.* aliases + out-of-range numeric values
        v060 = {
            "token": "v060-tok-xyz",
            "petScale": 99.0,  # clamps to 2.5
            "dnd": {"enabled": True, "scheduleStart": "22:30", "scheduleEnd": "07:00"},
            "dnd.autoFullscreenHide": "hide_with_hint",
            "ui": {"locale": "en", "theme": "invalid_theme", "accent": "not-hex"},
            "link": {"port": 49200},
        }
        c6_schema = self._migrate_raw(v060)
        self.assertIs(c6_schema["dnd"], True)
        self.assertEqual(c6_schema["dndSchedule"]["scheduleStart"], "22:30")
        self.assertEqual(c6_schema["dndSchedule"]["scheduleEnd"], "07:00")
        self.assertEqual(c6_schema["dndSchedule"]["autoFullscreenHide"], "hide_with_hint")
        self.assertEqual(c6_schema["appearance"]["scale"], 2.5)
        self.assertEqual(c6_schema["ws"]["port"], 49200)  # link.port -> ws.port

        c6_disk = self._load_sample("v060", v060)
        self.assertIs(c6_disk["dnd"], True)
        self.assertEqual(c6_disk["appearance"]["scale"], 2.5)
        self.assertEqual(c6_disk["petScale"], 2.5)
        self.assertEqual(c6_disk["ui"]["locale"], "en")
        self.assertEqual(c6_disk["ui"]["theme"], "dark")  # invalid enum -> default
        self.assertEqual(c6_disk["ui"]["accent"], "#a78bfa")  # invalid hex -> default
        self.assertEqual(c6_disk["ws"]["port"], 49200)  # link.port -> ws.port
        for spec in config_schema.SCHEMA_FIELDS:
            self.assertTrue(config_schema.has_path(c6_disk, spec.path), msg=f"v0.6.0 missing {spec.path}")

        # 3) v0.7.0 sample: both petScale (stale) and appearance.scale (authoritative), bad sub-types
        v070 = {
            "token": "v070-tok-123",
            "petScale": 0.6,
            "appearance": {"scale": 1.75},
            "ui": {"locale": "zh-TW", "bgTheme": "aurora", "surfaceOpacity": 0.1, "fontScale": "nan-bad"},
            "voice": {"keywordsThreshold": 0.99, "deviceIndex": "bad_idx"},
            "commandHistory": "not-a-list",
            "notes": {"maxItems": 1000},
            "ai": {"provider": "openai_compat", "model": "gpt-4o-mini"},
        }
        for c7 in (self._migrate_raw(v070), self._load_sample("v070", v070)):
            self.assertEqual(c7["appearance"]["scale"], 1.75)  # appearance.scale wins
            self.assertEqual(c7["petScale"], 1.75)
            self.assertEqual(c7["ui"]["bgTheme"], "aurora")
            self.assertEqual(c7["ui"]["surfaceOpacity"], 0.55)  # clamped min
            self.assertEqual(c7["ui"]["fontScale"], 1.0)  # bad type -> default
            self.assertEqual(c7["voice"]["keywordsThreshold"], 0.6)  # clamped max
            self.assertIsNone(c7["voice"]["deviceIndex"])  # bad nullable_int -> default None
            self.assertEqual(c7["commandHistory"], [])  # bad list -> default []
            self.assertEqual(c7["notes"]["maxItems"], 1000)
            self.assertEqual(c7["ai"]["provider"], "openai_compat")
            for spec in config_schema.SCHEMA_FIELDS:
                self.assertTrue(config_schema.has_path(c7, spec.path), msg=f"v0.7.0 missing {spec.path}")

        # 4) Corrupt JSON and wrong-typed namespace container must never raise
        c_bad_json = self._load_sample("corrupt", "{not valid json!!!")
        self.assertTrue(bool(c_bad_json.get("token")))
        self.assertEqual(c_bad_json["ui"]["bgTheme"], "midnight")

        c_bad_ns = self._load_sample("bad_ns", {"ui": "corrupted-string", "pet": 12345})
        self.assertIsInstance(c_bad_ns["ui"], dict)
        self.assertIsInstance(c_bad_ns["pet"], dict)
        self.assertEqual(c_bad_ns["ui"]["theme"], "dark")

    def test_frontend_config_key_convergence_against_schema(self) -> None:
        ui_dir = DESKTOP_ROOT / "ui"
        schema_paths = set(config_schema.SCHEMA_BY_PATH.keys())
        top_namespaces = {p.split(".")[0] for p in schema_paths}
        legacy_read_fallbacks = {"activeSkin"}  # ui/pages/home.js:106 optional legacy fallback

        undeclared_writes: list[str] = []
        undeclared_reads: list[str] = []

        for js_path in sorted(ui_dir.rglob("*.js")):
            rel = js_path.relative_to(ui_dir).as_posix()
            text = js_path.read_text(encoding="utf-8")

            # Write sites: set_setting / saveSetting / set_settings_batch / console.js set(...)
            write_keys: set[str] = set()
            write_keys.update(re.findall(r"""set_setting["']\s*,\s*\[?\s*["']([^"']+)["']""", text))
            write_keys.update(re.findall(r"""\.set_setting\(\s*["']([^"']+)["']""", text))
            write_keys.update(re.findall(r"""saveSetting\(\s*["']([^"']+)["']""", text))
            if rel == "console.js":
                write_keys.update(re.findall(r"""\bset\(\s*["']([^"']+)["']""", text))
            for block in re.findall(r"""set_settings_batch["'].*?\{([^}]+)\}""", text, re.S):
                write_keys.update(re.findall(r"""["']([a-zA-Z0-9_.]+)["']\s*:""", block))

            for wk in sorted(write_keys):
                canonical = config_schema.resolve_key(wk)
                if canonical not in schema_paths:
                    undeclared_writes.append(f"{rel}: write '{wk}' (resolved '{canonical}')")

            # Read sites: st.config.* (every page) / cfg.* (only in app.js and the
            # settings page, where `cfg` really is the config document). Other
            # pages reuse `cfg` for unrelated payload objects (pet.js appearance
            # snapshot, assistant.js BYOK preset), so scanning them would report
            # false undeclared keys.
            read_re = r"""st\.config\.([a-zA-Z0-9_.]+)"""
            if rel in ("app.js", "pages/settings.js"):
                read_re = r"""(?:st\.config|cfg)\.([a-zA-Z0-9_.]+)"""
            for m in re.finditer(read_re, text):
                expr = m.group(1)
                first = expr.split(".")[0]
                if rel == "app.js" and f"ui.{expr}" in schema_paths:
                    # app.js computeThemeTokens(uiCfg) aliases parameter `cfg = uiCfg || {}`
                    continue
                if expr in schema_paths or first in top_namespaces or expr in legacy_read_fallbacks:
                    continue
                undeclared_reads.append(f"{rel}: read '{expr}'")

            # Nested ui.*/pet.*/hk.* property reads inside SPA shell & settings page.
            # Scan the code with string literals blanked so i18n keys cannot match.
            if rel in ("app.js", "pages/settings.js"):
                code_text = _blank_js_string_literals(text)
                for ns, prefix in (("ui", "ui"), ("pet", "pet"), ("hk", "hotkey")):
                    for prop in re.findall(rf"""\b{ns}\.([a-zA-Z_][a-zA-Z0-9_]*)""", code_text):
                        candidate = f"{prefix}.{prop}"
                        if candidate not in schema_paths:
                            undeclared_reads.append(f"{rel}: {ns}.{prop} -> '{candidate}'")

        self.assertEqual(undeclared_writes, [], msg=f"Undeclared JS write keys: {undeclared_writes}")
        self.assertEqual(undeclared_reads, [], msg=f"Undeclared JS read keys: {undeclared_reads}")


class Test76SafeBridgeContractAndFrontLog(unittest.TestCase):
    """#76: safeBridgeCall delayed/disconnected/timeout contract + PhantomShade.log format."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_s6_76_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_bridge_js_delayed_disconnected_and_timeout_scenarios(self) -> None:
        bridge_js = REPO_ROOT / "desktop-win" / "ui" / "shared" / "bridge.js"
        out = _run_node(
            f"""
const assert = require("assert");
const B = require({json.dumps(str(bridge_js))});

(async () => {{
  const frontLogs = [];
  const toasts = [];
  B.setToastHandler((msg, level) => toasts.push({{ msg, level }}));

  // Scenario 1a: Delayed window.pywebview (appears after 4 polls)
  let polls = 0;
  let transientCount = 0;
  const api = {{
    log_front_error: (src, msg, stk) => {{ frontLogs.push({{ src, msg, stk }}); return true; }},
    echo: async (v) => "ok:" + v,
    flakey: async () => {{
      transientCount++;
      if (transientCount < 3) throw new Error("disconnect-" + transientCount);
      return "recovered";
    }},
    always_hang: () => new Promise(() => {{}}),
    hang_once: (() => {{
      let c = 0;
      return () => {{
        c++;
        if (c === 1) return new Promise(() => {{}});
        return Promise.resolve("after-timeout");
      }};
    }})(),
  }};

  const delayedRes = await B.safeBridgeCallWithOptions("echo", ["hi"], {{
    getApi: () => (++polls >= 4 ? api : null),
    pollIntervalMs: 5,
    readyTimeoutMs: 500,
    callTimeoutMs: 500,
  }});
  assert.strictEqual(delayedRes, "ok:hi");
  assert(polls >= 4, "expected polling wait");

  // Scenario 1b: pywebviewready event resolves immediately without waiting full timeout
  const listeners = {{}};
  let readyFlag = false;
  const fakeWin = {{
    addEventListener: (ev, fn) => {{ listeners[ev] = fn; }},
    removeEventListener: (ev) => {{ delete listeners[ev]; }},
  }};
  const waitP = B.waitForBridge({{
    getApi: () => (readyFlag ? api : null),
    eventTarget: fakeWin,
    pollIntervalMs: 5000,
    readyTimeoutMs: 1000,
  }});
  setTimeout(() => {{
    readyFlag = true;
    if (listeners.pywebviewready) listeners.pywebviewready();
  }}, 10);
  const readyApi = await waitP;
  assert.strictEqual(readyApi, api);

  // Scenario 1c: Bridge never appears -> readyTimeoutMs rejects + toast + log_front_error attempt
  let timedOutReady = false;
  try {{
    await B.safeBridgeCallWithOptions("echo", ["x"], {{
      getApi: () => null,
      pollIntervalMs: 5,
      readyTimeoutMs: 25,
      retries: 1,
    }});
  }} catch (err) {{
    timedOutReady = /timed out/i.test(err.message);
  }}
  assert(timedOutReady, "missing bridge should time out");

  // Scenario 2: Disconnected/transient errors -> retry recovery emits zero error toasts/logs
  const logsBeforeFlakey = frontLogs.length;
  const toastsBeforeFlakey = toasts.length;
  const flakeyRes = await B.safeBridgeCallWithOptions("flakey", [], {{
    getApi: () => api,
    callTimeoutMs: 300,
    retries: 3,
  }});
  assert.strictEqual(flakeyRes, "recovered");
  assert.strictEqual(frontLogs.length, logsBeforeFlakey);
  assert.strictEqual(toasts.length, toastsBeforeFlakey);

  // Scenario 2b: Missing API method -> rejects, logs front error, emits error toast
  let missingErr = false;
  try {{
    await B.safeBridgeCallWithOptions("nonexistent_api", [], {{
      getApi: () => api,
      callTimeoutMs: 300,
      retries: 2,
    }});
  }} catch (_) {{
    missingErr = true;
  }}
  assert(missingErr);
  assert(frontLogs.some((e) => e.src === "bridge:nonexistent_api"));

  // Scenario 3: Per-call timeout -> retries and succeeds on fast 2nd attempt; persistent hang fails + logs
  const hangOnceRes = await B.safeBridgeCallWithOptions("hang_once", [], {{
    getApi: () => api,
    callTimeoutMs: 25,
    retries: 2,
  }});
  assert.strictEqual(hangOnceRes, "after-timeout");

  let hangFailed = false;
  const logsBeforeHang = frontLogs.length;
  const toastsBeforeHang = toasts.length;
  try {{
    await B.safeBridgeCallWithOptions("always_hang", [], {{
      getApi: () => api,
      callTimeoutMs: 20,
      retries: 2,
    }});
  }} catch (err) {{
    hangFailed = /timed out/i.test(err.message);
  }}
  assert(hangFailed, "always_hang should reject with timeout");
  assert(frontLogs.length > logsBeforeHang, "timeout must call log_front_error");
  assert(frontLogs[frontLogs.length - 1].src === "bridge:always_hang");
  assert(toasts.length > toastsBeforeHang && toasts[toasts.length - 1].level === "error");

  // Global error hooks & error card retry contract
  let retried = false;
  const children = [];
  const fakeBox = {{
    innerHTML: "",
    appendChild: (c) => children.push(c),
  }};
  global.document = {{
    createElement: (tag) => ({{
      tagName: tag.toUpperCase(),
      className: "",
      textContent: "",
      type: "",
      _children: [],
      _listeners: {{}},
      appendChild(c) {{ this._children.push(c); }},
      addEventListener(ev, fn) {{ this._listeners[ev] = fn; }},
    }}),
  }};
  B.renderErrorCard(fakeBox, "Bridge disconnected", () => {{ retried = true; }});
  assert.strictEqual(children.length, 1);
  const btn = children[0]._children.find((c) => c.tagName === "BUTTON");
  assert(btn, "retry button should be rendered");
  btn._listeners.click();
  assert(retried, "retry callback must fire");

  console.log("S6_BRIDGE_OK");
}})().catch((e) => {{ console.error(e); process.exit(1); }});
"""
        )
        self.assertEqual(out, "S6_BRIDGE_OK")

    def test_phantomshade_log_frontend_error_format(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg, db_path=Path(self._tmp.name) / "hist.db")
        try:
            pa = api_mod.PetApi(srv, cfg)
            ok = pa.log_front_error("ui:settings\n", "Boom\nInjected", "at settings.js:42\nat app.js:10")
            self.assertTrue(ok)
            lp = cfg_mod.log_path()
            self.assertTrue(lp.is_file())
            content = lp.read_text(encoding="utf-8")
            lines = [ln for ln in content.splitlines() if "Boom Injected" in ln]
            self.assertEqual(len(lines), 1, msg="message newlines must be flattened into single log line")
            self.assertRegex(
                lines[0],
                r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \[phantomshade\.frontend\] ERROR \[ui:settings \] Boom Injected \| at settings\.js:42$",
            )
            self.assertIn("at app.js:10", content)
        finally:
            srv.stop()


class Test77PyInstallerResourceAndMeipassAudit(unittest.TestCase):
    """#77: Static SPECPATH manifest audit & frozen _MEIPASS runtime resolution."""

    def test_build_spec_datas_and_full_ui_assets_hooks_manifest(self) -> None:
        spec_path = DESKTOP_ROOT / "build.spec"
        spec_src = spec_path.read_text(encoding="utf-8")

        # Static verification of SPECPATH directory bundling rules
        self.assertIn('_ROOT = Path(SPECPATH)', spec_src)
        self.assertIn('_UI_DIR = _ROOT / "ui"', spec_src)
        self.assertIn('_ASSETS_DIR = _ROOT / "assets"', spec_src)
        self.assertIn('_HOOKS_DIR = _ROOT / "hooks"', spec_src)
        self.assertIn("(str(_UI_DIR), \"ui\")", spec_src)
        self.assertIn("(str(_ASSETS_DIR), \"assets\")", spec_src)
        self.assertIn("(str(_HOOKS_DIR), \"hooks\")", spec_src)
        for hidden in ("webview", "pystray", "PIL", "phantomshade.ext", "phantomshade.api_fragments"):
            self.assertIn(f'"{hidden}"', spec_src)

        # Emulate PyInstaller datas mapping onto a virtual MEIPASS lookup set
        bundled_roots = {
            "ui": DESKTOP_ROOT / "ui",
            "assets": DESKTOP_ROOT / "assets",
            "hooks": DESKTOP_ROOT / "hooks",
        }
        meipass_files: set[str] = set()
        for prefix, src_dir in bundled_roots.items():
            self.assertTrue(src_dir.is_dir(), msg=f"Missing build.spec data dir: {src_dir}")
            for p in src_dir.rglob("*"):
                if p.is_file() and "__pycache__" not in p.parts:
                    meipass_files.add(f"{prefix}/{p.relative_to(src_dir).as_posix()}")

        required_ui = [
            "ui/app.html",
            "ui/app.css",
            "ui/app.js",
            "ui/titlebar.css",
            "ui/shared/bridge.js",
            "ui/pages/home.js",
            "ui/pages/skin-studio.js",
            "ui/pages/voice-macros.js",
            "ui/pages/pairing.js",
            "ui/pages/settings.js",
            "ui/pet.html",
            "ui/pet.css",
            "ui/pet.js",
            "ui/console.html",
            "ui/console.css",
            "ui/console.js",
            "ui/mini_dock.html",
            "ui/palette.html",
            "ui/palette.js",
        ]
        for ns in i18n.NAMESPACES:
            for loc in i18n.SUPPORTED_LOCALES:
                required_ui.append(f"ui/locales/{ns}.{loc}.json")

        required_assets_hooks = [
            "assets/icon.ico",
            "assets/icon.png",
            "hooks/phantom_hook.py",
        ]
        for rel in required_ui + required_assets_hooks:
            self.assertIn(rel, meipass_files, msg=f"Missing from PyInstaller bundle: {rel}")

        # Verify every <script src> and <link href> in ui/*.html resolves inside meipass_files
        for html_path in sorted((DESKTOP_ROOT / "ui").glob("*.html")):
            html_txt = html_path.read_text(encoding="utf-8")
            for ref in re.findall(r"""(?:src|href)=["']([^"']+)["']""", html_txt):
                if ref.startswith(("http://", "https://", "#")):
                    continue
                self.assertIn(f"ui/{ref}", meipass_files, msg=f"{html_path.name} broken ref: {ref}")

        # Built-in skin packs under assets/skins/ (when committed) or builtin_default_manifest fallback
        skins_dir = DESKTOP_ROOT / "assets" / "skins"
        if skins_dir.is_dir():
            pack_dirs = [d for d in sorted(skins_dir.iterdir()) if d.is_dir()]
            self.assertGreaterEqual(len(pack_dirs), 4, "Expected at least 4 built-in skin packs")
            for pd in pack_dirs:
                manifest_file = pd / "skin.json"
                self.assertTrue(manifest_file.is_file(), msg=f"Missing skin.json in {pd.name}")
                manifest = skin_engine.validate_skin_manifest(
                    json.loads(manifest_file.read_text(encoding="utf-8")), pack_dir=pd
                )
                self.assertIn("idle", manifest["states"])
        else:
            default_manifest = skin_engine.builtin_default_manifest()
            self.assertIn("idle", default_manifest["states"])

    def test_frozen_meipass_resolution_helpers(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ps_s6_meipass_") as td:
            old_local = os.environ.get("LOCALAPPDATA")
            os.environ["LOCALAPPDATA"] = td
            old_frozen = getattr(sys, "frozen", False)
            old_meipass = getattr(sys, "_MEIPASS", None)
            try:
                sys.frozen = True  # type: ignore[attr-defined]
                sys._MEIPASS = td  # type: ignore[attr-defined]
                import main as main_mod  # noqa: WPS433

                self.assertEqual(main_mod.resource_dir(), Path(td))
                self.assertEqual(i18n._locales_dir(), Path(td) / "ui" / "locales")
                for spec in main_mod.AUX_WINDOW_SPECS.values():
                    self.assertTrue((DESKTOP_ROOT / spec["path"]).is_file(), msg=f"Missing aux UI: {spec['path']}")
            finally:
                if old_frozen:
                    sys.frozen = old_frozen  # type: ignore[attr-defined]
                elif hasattr(sys, "frozen"):
                    delattr(sys, "frozen")
                if old_meipass is not None:
                    sys._MEIPASS = old_meipass  # type: ignore[attr-defined]
                elif hasattr(sys, "_MEIPASS"):
                    delattr(sys, "_MEIPASS")
                if old_local is None:
                    os.environ.pop("LOCALAPPDATA", None)
                else:
                    os.environ["LOCALAPPDATA"] = old_local


class Test78WebViewThrottleGuardAndIdleSampler(unittest.TestCase):
    """#78: Visibility-aware setInterval guard + idle CPU (<1%) & RAM (<250MB) sampler."""

    def test_ui_set_interval_visibility_guard_and_cleanup(self) -> None:
        ui_dir = DESKTOP_ROOT / "ui"
        # Baseline Wave-1 timers documented in docs/WEBVIEW_THROTTLE_SPEC.md
        baseline_exempt = {
            "pages/voice-macros.js": 2,  # VU meter + transient hot-reload poll (self-clears)
            "pages/pairing.js": 1,
            "pages/skin-studio.js": 1,
            "pet.js": 1,
            "mini_dock.html": 1,
            "floating_chat.html": 1,  # Shell 5 transient AI stream poll (self-clears)
            "pages/assistant.js": 1,  # Shell 3/5 transient AI stream poll (stopPoll on end/unmount)
            "toast.html": 1,  # Shell 2 toast countdown (clearCountdown on expire/dismiss)
            "widget_card.html": 2,  # Shell 2 widget card state/clock refresh (dedicated popup window)
        }

        app_src = (ui_dir / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("setInterval(", app_src, "SPA shell app.js must have 0 setInterval timers")

        console_src = (ui_dir / "console.js").read_text(encoding="utf-8")
        self.assertIn("document.hidden", console_src)
        self.assertIn("visibilitychange", console_src)

        for path in sorted(list(ui_dir.rglob("*.js")) + list(ui_dir.glob("*.html"))):
            rel = path.relative_to(ui_dir).as_posix()
            text = path.read_text(encoding="utf-8")
            intervals = list(re.finditer(r"\bsetInterval\s*\(", text))
            if not intervals:
                continue

            if rel.startswith("pages/"):
                self.assertIn("clearInterval(", text, msg=f"{rel} must pair setInterval with clearInterval in unmount")

            has_vis_guard = ("document.hidden" in text) or ("visibilityState" in text)
            has_exempt_tag = ("@visibility-exempt:" in text) or ("visibility-reason:" in text)
            if not has_vis_guard and not has_exempt_tag:
                allowed = baseline_exempt.get(rel, 0)
                self.assertLessEqual(
                    len(intervals),
                    allowed,
                    msg=f"{rel} added unguarded setInterval without document.hidden/visibility-exempt wrapper",
                )

        spec_doc = REPO_ROOT / "docs" / "WEBVIEW_THROTTLE_SPEC.md"
        self.assertTrue(spec_doc.is_file())
        self.assertIn("1.0%", spec_doc.read_text(encoding="utf-8"))

    def test_measure_idle_cpu_parser_summary_and_cli(self) -> None:
        parsed = idle_cpu_mod.parse_ps_output("  0.3  102400\n  0.2   51200\n")
        self.assertEqual(parsed, (0.5, 150.0))
        self.assertIsNone(idle_cpu_mod.parse_ps_output(""))

        pass_sum = idle_cpu_mod.summarize_samples(
            [{"cpu": 0.4, "ram_mb": 140.0}, {"cpu": 0.6, "ram_mb": 180.0}],
            budget_cpu=1.0,
            budget_ram_mb=250.0,
        )
        self.assertTrue(pass_sum["passed"])
        self.assertTrue(pass_sum["cpu_ok"])
        self.assertTrue(pass_sum["ram_ok"])

        fail_cpu = idle_cpu_mod.summarize_samples([{"cpu": 2.4, "ram_mb": 120.0}])
        self.assertFalse(fail_cpu["passed"])
        self.assertFalse(fail_cpu["cpu_ok"])

        fail_ram = idle_cpu_mod.summarize_samples([{"cpu": 0.2, "ram_mb": 310.0}])
        self.assertFalse(fail_ram["passed"])
        self.assertFalse(fail_ram["ram_ok"])

        self.assertEqual(
            idle_cpu_mod.main(["--mock-samples", '[{"cpu":0.3,"ram_mb":140},{"cpu":0.5,"ram_mb":160}]']),
            0,
        )
        self.assertEqual(
            idle_cpu_mod.main(["--mock-samples", '[{"cpu":3.5,"ram_mb":140}]']),
            1,
        )


class Test79TrayIconsAndStateSync(unittest.TestCase):
    """#79: Four-state tray icons + green update badge + localized pystray menu."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_s6_79_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        sys.modules.pop("main", None)
        import main as main_mod  # noqa: WPS433

        self.main_mod = main_mod

    def tearDown(self) -> None:
        i18n.set_locale("zh-TW")
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_four_state_tray_icon_pixels_and_badge(self) -> None:
        seen_colors: dict[str, tuple[int, int, int, int]] = {}
        for state in ("normal", "listening", "dnd", "disconnected"):
            img_plain = self.main_mod._make_tray_icon_image(state, has_update=False)
            img_upd = self.main_mod._make_tray_icon_image(state, has_update=True)
            self.assertEqual(img_plain.size, (64, 64))
            self.assertEqual(img_plain.mode, "RGBA")

            body_px = img_plain.getpixel((32, 35))
            seen_colors[state] = body_px
            self.assertEqual(body_px, self.main_mod.TRAY_STATE_COLORS[state])
            self.assertEqual(img_plain.getpixel((25, 27)), (15, 23, 42, 255))  # left eye
            self.assertEqual(img_plain.getpixel((39, 27)), (15, 23, 42, 255))  # right eye
            self.assertEqual(img_plain.getpixel((52, 14)), (0, 0, 0, 0))  # no update badge
            self.assertEqual(img_upd.getpixel((52, 14)), (34, 197, 94, 255))  # green update dot

        self.assertEqual(len(set(seen_colors.values())), 4, "all 4 tray states must have distinct colors")
        fallback_img = self.main_mod._make_tray_icon_image("unknown-state", has_update=False)
        self.assertEqual(fallback_img.getpixel((32, 35)), self.main_mod.TRAY_STATE_COLORS["normal"])

    def test_compute_tray_state_and_localized_menu_rebuild(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg, db_path=Path(self._tmp.name) / "tray_hist.db")
        try:
            pa = api_mod.PetApi(srv, cfg)
            self.assertEqual(self.main_mod._compute_tray_state(pa, cfg, False), ("normal", False))

            cfg["dnd"] = True
            self.assertEqual(self.main_mod._compute_tray_state(pa, cfg, True), ("dnd", True))
            cfg["dnd"] = False

            pa.voice = type("V", (), {"status": staticmethod(lambda: {"running": True})})()
            self.assertEqual(self.main_mod._compute_tray_state(pa, cfg, False), ("listening", False))
            pa.voice = None

            cfg["ws"]["enabled"] = False
            self.assertEqual(self.main_mod._compute_tray_state(pa, cfg, False), ("disconnected", False))

            class FakeMenuItem:
                def __init__(self, text, action=None, **_kw):
                    self.text = text
                    self.action = action

            class FakeMenu:
                SEPARATOR = "---"

                def __init__(self, *items):
                    self.items = items

            fake_pystray = type("FakePystray", (), {"Menu": FakeMenu, "MenuItem": FakeMenuItem})
            actions = {
                k: (lambda *_a: None)
                for k in (
                    "open_main",
                    "toggle_resident",
                    "show",
                    "hide",
                    "toggle_mic",
                    "toggle_click_through",
                    "toggle_dnd",
                    "disconnect_phone",
                    "open_palette",
                    "toggle_mini_dock",
                    "toggle_autostart",
                    "check_upd",
                    "about",
                    "quit",
                )
            }
            i18n.set_locale("en")
            en_menu = self.main_mod._build_tray_menu(fake_pystray, pa, cfg, actions)
            en_labels = [x.text for x in en_menu.items if isinstance(x, FakeMenuItem)]
            i18n.set_locale("zh-TW")
            zh_menu = self.main_mod._build_tray_menu(fake_pystray, pa, cfg, actions)
            zh_labels = [x.text for x in zh_menu.items if isinstance(x, FakeMenuItem)]

            self.assertGreaterEqual(len(en_labels), 12)
            self.assertEqual(len(en_labels), len(zh_labels))
            for lbl in en_labels + zh_labels:
                self.assertFalse(lbl.startswith("tray."), msg=f"Raw tray key leaked: {lbl}")
            self.assertIn(i18n.load_namespace_bundle("app", "en")["tray.quit"], en_labels)
            self.assertIn(i18n.load_namespace_bundle("app", "zh-TW")["tray.quit"], zh_labels)
        finally:
            srv.stop()


class Test80VersionCheckExtension(unittest.TestCase):
    """#80 / #101: check_versions.py checks >=7 places including PhantomShade.iss & frontend."""

    def test_live_repo_passes_7_plus_places_and_detects_iss_drift(self) -> None:
        ok, msgs = ver_mod.check_versions(REPO_ROOT)
        self.assertTrue(ok, msg=f"check_versions failed: {msgs}")
        self.assertIn("PhantomShade.iss", msgs[0])
        self.assertIn("frontend(get_about)", msgs[0])
        self.assertIn("frontend(get_shell_state)", msgs[0])
        m = re.search(r"all (\d+) places", msgs[0])
        self.assertIsNotNone(m)
        self.assertGreaterEqual(int(m.group(1)), 7)

        ok_tag, _ = ver_mod.check_versions(REPO_ROOT, expected_tag=f"v{APP_VERSION}")
        self.assertTrue(ok_tag)
        bad_tag, bad_msgs = ver_mod.check_versions(REPO_ROOT, expected_tag="v9.9.9")
        self.assertFalse(bad_tag)
        self.assertTrue(any("Tag mismatch" in msg for msg in bad_msgs))

        # Copy checked files into a temp repo root and inject stale .iss version (#101 regression guard)
        with tempfile.TemporaryDirectory(prefix="ps_s6_ver_") as td:
            tr = Path(td)
            rel_files = [
                "desktop-win/phantomshade/version.py",
                "desktop-win/phantomshade/__init__.py",
                "android-app/app/src/main/java/com/hwanshen/phantomshade/Version.kt",
                "android-app/app/build.gradle",
                "CHANGELOG.md",
                "desktop-win/packaging/PhantomShade.iss",
                "desktop-win/ui/app.html",
                "desktop-win/ui/app.js",
                "desktop-win/phantomshade/api.py",
                "desktop-win/phantomshade/api_fragments/app_shell_api.py",
            ]
            for rel in rel_files:
                dst = tr / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(REPO_ROOT / rel, dst)

            self.assertTrue(ver_mod.check_versions(tr)[0])
            iss_p = tr / "desktop-win" / "packaging" / "PhantomShade.iss"
            iss_p.write_text(
                iss_p.read_text(encoding="utf-8").replace(f'"{APP_VERSION}"', '"0.6.0"', 1),
                encoding="utf-8",
            )
            ok_drift, drift_msgs = ver_mod.check_versions(tr)
            self.assertFalse(ok_drift)
            self.assertTrue(any("PhantomShade.iss=0.6.0" in msg for msg in drift_msgs))


class Test81InnoSetupStaticValidation(unittest.TestCase):
    """#81: PhantomShade.iss bilingual [Languages], graceful shutdown, and uninstall retention."""

    def test_iss_and_chinese_isl_checklist(self) -> None:
        pkg_dir = DESKTOP_ROOT / "packaging"
        iss_path = pkg_dir / "PhantomShade.iss"
        isl_path = pkg_dir / "Languages" / "ChineseTraditional.isl"

        iss = iss_path.read_text(encoding="utf-8")
        for section in (
            "[Setup]",
            "[Languages]",
            "[Messages]",
            "[CustomMessages]",
            "[Tasks]",
            "[Files]",
            "[Icons]",
            "[Registry]",
            "[Run]",
            "[UninstallDelete]",
            "[Code]",
        ):
            self.assertIn(section, iss, msg=f"Missing {section} in PhantomShade.iss")

        self.assertIn(f'#define MyAppVersion "{APP_VERSION}"', iss)
        self.assertIn('Name: "english"; MessagesFile: "compiler:Default.isl"', iss)
        self.assertIn('Name: "chinesetraditional"; MessagesFile: "compiler:Default.isl,Languages\\ChineseTraditional.isl"', iss)
        self.assertIn("CloseApplications=yes", iss)
        self.assertIn("FindWindowByWindowName", iss)
        self.assertIn("PostMessage", iss)
        self.assertIn("WM_CLOSE", iss)
        self.assertIn("PrepareToInstall", iss)
        self.assertIn("CurUninstallStepChanged", iss)
        self.assertIn("MB_YESNO or MB_DEFBUTTON2", iss)
        self.assertIn('Name: "desktopicon"', iss)
        self.assertIn('Name: "autostart"', iss)

        # Verify balanced begin/end keywords inside [Code]
        code_sec = iss.split("[Code]", 1)[1]
        begins = len(re.findall(r"\bbegin\b", code_sec, re.IGNORECASE))
        ends = len(re.findall(r"\bend\b", code_sec, re.IGNORECASE))
        self.assertEqual(begins, ends, msg=f"Unbalanced begin ({begins}) vs end ({ends}) in [Code]")

        # Verify Traditional Chinese .isl has UTF-8 BOM and valid [LangOptions]
        raw_isl = isl_path.read_bytes()
        self.assertTrue(raw_isl.startswith(b"\xef\xbb\xbf"), "ChineseTraditional.isl must have UTF-8 BOM")
        isl_text = raw_isl.decode("utf-8-sig")
        self.assertIn("[LangOptions]", isl_text)
        self.assertIn("LanguageID=$0404", isl_text)
        self.assertIn("LanguageCodePage=950", isl_text)
        self.assertIn("[Messages]", isl_text)


class Test82SpaRoutingStaticAndNodeCheck(unittest.TestCase):
    """#82: 8 SPA tabs, Ctrl+1..8 shortcuts, pages/*.js file existence, i18n titles."""

    def test_spa_8_tabs_shortcuts_and_page_files(self) -> None:
        ui_dir = DESKTOP_ROOT / "ui"
        app_html = (ui_dir / "app.html").read_text(encoding="utf-8")
        app_js = (ui_dir / "app.js").read_text(encoding="utf-8")

        for mod_file in ("home.js", "skin-studio.js", "voice-macros.js", "pairing.js", "settings.js"):
            self.assertTrue((ui_dir / "pages" / mod_file).is_file())
            self.assertIn(f"pages/{mod_file}", app_html)

        for shortcut in ('k === "k"', 'k === "b"', 'k === ","', 'k === "r"', '/^[1-8]$/.test(k)'):
            self.assertIn(shortcut, app_js)

        out = _run_node(
            f"""
const assert = require("assert");
const appMod = require({json.dumps(str(ui_dir / "app.js"))});
const pagesDir = {json.dumps(str(ui_dir / "pages"))};
const reg = appMod.createPageRegistry();
for (const f of ["home.js", "skin-studio.js", "voice-macros.js", "pairing.js", "settings.js"]) {{
  const def = require(pagesDir + "/" + f);
  reg.registerPage(def.id, def);
}}
reg.registerPage("notifications", {{ order: 50, titleKey: "nav.notifications", title: "Notifs" }});
reg.registerPage("tools-hooks", {{ order: 60, titleKey: "nav.tools_hooks", title: "Tools" }});
reg.registerPage("diagnostics", {{ order: 70, titleKey: "nav.diagnostics", title: "Diag" }});
const list = reg.listPages();
console.log(JSON.stringify(list.map(p => ({{ id: p.id, titleKey: p.titleKey }}))));
"""
        )
        registered = json.loads(out)
        self.assertEqual([x["id"] for x in registered], list(config_schema.STARTUP_TABS))

        en_app = i18n.load_namespace_bundle("app", "en")
        zh_app = i18n.load_namespace_bundle("app", "zh-TW")
        for pg in registered:
            tk = pg["titleKey"]
            self.assertIn(tk, en_app)
            self.assertIn(tk, zh_app)


class Test83And84CiWorkflowsAndScripts(unittest.TestCase):
    """#83 / #84: py_compile_all, block-scalar YAML CI gates, pip/Gradle caches, E2E plan."""

    def test_py_compile_all_passes(self) -> None:
        ok, count, errs = pycompile_mod.compile_all(REPO_ROOT)
        self.assertTrue(ok, msg=f"py_compile_all errors: {errs}")
        self.assertGreaterEqual(count, 40)

    def test_workflows_block_scalars_caches_and_gates(self) -> None:
        wf_dir = REPO_ROOT / ".github" / "workflows"
        for wf_name in ("build.yml", "release.yml", "security.yml"):
            text = (wf_dir / wf_name).read_text(encoding="utf-8")
            # Policy #8: every `run:` must use a block scalar (`run: |` or `run: >`), never inline text
            for line_no, line in enumerate(text.splitlines(), 1):
                stripped = line.lstrip()
                if stripped.startswith("run:") and stripped not in ("run: |", "run: |-", "run: >", "run: >-"):
                    self.fail(f"{wf_name}:{line_no} violates YAML block scalar policy: {line!r}")

        build_yml = (wf_dir / "build.yml").read_text(encoding="utf-8")
        self.assertIn("quality-gates:", build_yml)
        self.assertIn("python scripts/check_i18n_parity.py", build_yml)
        self.assertIn("python scripts/py_compile_all.py", build_yml)
        self.assertIn('cache: "pip"', build_yml)
        self.assertIn("desktop-win/requirements.txt", build_yml)
        self.assertIn("gradle/actions/setup-gradle@v4", build_yml)

        release_yml = (wf_dir / "release.yml").read_text(encoding="utf-8")
        self.assertIn("vars.RELEASE_DEFAULT_PRERELEASE", release_yml)
        self.assertIn('cache: "pip"', release_yml)
        self.assertIn("gradle/actions/setup-gradle@v4", release_yml)
        self.assertIn("python scripts/check_i18n_parity.py", release_yml)
        self.assertIn("python scripts/py_compile_all.py", release_yml)

        security_yml = (wf_dir / "security.yml").read_text(encoding="utf-8")
        self.assertIn('cache: "pip"', security_yml)

    def test_android_e2e_plan_and_smoke_script(self) -> None:
        plan = (REPO_ROOT / "docs" / "E2E_TEST_PLAN.md").read_text(encoding="utf-8")
        for suite in ("BentoHome", "SearchOverlay", "NotesTodo", "ThemeAndLocale", "HighContrast"):
            self.assertIn(suite, plan)

        smoke_sh = SCRIPTS_DIR / "smoke_android.sh"
        self.assertTrue(smoke_sh.is_file())
        sh_src = smoke_sh.read_text(encoding="utf-8")
        self.assertIn("adb", sh_src)
        self.assertIn("am start", sh_src)
        self.assertIn("FATAL EXCEPTION", sh_src)
        bash_exe = shutil.which("bash")
        if os.name == "nt":
            # Windows resolves `bash` to the WSL shim, which exits 1 when no distro
            # is installed (e.g. GitHub windows-latest). Prefer Git for Windows.
            git_bash = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Git" / "bin" / "bash.exe"
            if git_bash.is_file():
                bash_exe = str(git_bash)
        if bash_exe and subprocess.run([bash_exe, "--version"], capture_output=True, timeout=10).returncode == 0:
            # Windows checkouts can materialise the script with CRLF (core.autocrlf)
            # and bash then rejects every line's trailing \r (`$'\r': command not
            # found`). Syntax-check an LF-normalised temp copy so the gate tests the
            # script itself rather than the checkout's line endings.
            with tempfile.TemporaryDirectory(prefix="ps_s6_sh_") as td:
                normalized = Path(td) / "smoke_android.sh"
                normalized.write_bytes(sh_src.replace("\r\n", "\n").encode("utf-8"))
                subprocess.run([bash_exe, "-n", str(normalized)], check=True, timeout=10)


class Test86RedactionAndDiagnosticsSpec(unittest.TestCase):
    """#86: Shared redaction rules and standardized compact diagnostics summary."""

    def test_redact_token_ip_api_keys_and_compact_summary(self) -> None:
        self.assertEqual(redact_rules.redact_token("abcdef1234567890"), "abcd****")
        self.assertEqual(redact_rules.redact_token("short"), "***REDACTED***")

        self.assertEqual(redact_rules.redact_ip("192.168.1.55"), "192.168.1.***")
        self.assertEqual(redact_rules.redact_ip("127.0.0.1"), "127.0.0.1")
        self.assertEqual(redact_rules.redact_ip("0.0.0.0"), "0.0.0.0")

        sample_secret = "tok-super-secret-value-999"
        raw = (
            f"POST token={sample_secret} Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig "
            "sk-proj-AbCdEfGhIjKlMnOpQrStUvWxYz AIzaSyDummyTestKey123456789012345 "
            "ghp_DummyGitHubToken123456789012345678 host=192.168.50.12:47826"
        )
        scrubbed = redact_rules.redact_text(raw, extra_secrets=[sample_secret])
        for leak in (sample_secret, "eyJhbGciOiJIUzI1NiJ9", "AbCdEfGhIjKlMnOp", "DummyTestKey1234", "DummyGitHubToken", "192.168.50.12"):
            self.assertNotIn(leak, scrubbed, msg=f"Secret leaked in redacted text: {leak}")
        self.assertIn("192.168.50.***:47826", scrubbed)
        self.assertIn("Bearer ***REDACTED***", scrubbed)

        fake_log = "\n".join(
            [f"2026-12-08 10:00:0{i} [phantomshade.ws] INFO normal tick {i}" for i in range(4)]
            + [
                f"2026-12-08 10:01:0{i} [phantomshade.frontend] ERROR [bridge:call_{i}] fail token={sample_secret} ip=10.0.0.{i+10}"
                for i in range(7)
            ]
        )
        recent = redact_rules.extract_recent_error_logs(fake_log, limit=5, extra_secrets=[sample_secret])
        self.assertEqual(len(recent), 5)
        self.assertIn("call_6", recent[-1])
        self.assertNotIn(sample_secret, recent[-1])
        self.assertNotIn("10.0.0.16", recent[-1])
        self.assertIn("10.0.0.***", recent[-1])

        with tempfile.TemporaryDirectory(prefix="ps_s6_86_") as td:
            old_local = os.environ.get("LOCALAPPDATA")
            os.environ["LOCALAPPDATA"] = td
            try:
                cfg = config_schema.build_defaults()
                cfg["token"] = sample_secret
                srv = StateServer(cfg=cfg, db_path=Path(td) / "diag_hist.db")
                try:
                    pa = api_mod.PetApi(srv, cfg)
                    diag = pa._collect_diagnostics_dict()
                    diag["lanIp"] = "192.168.8.42"
                    diag["tlsFingerprint"] = "abcdef1234567890"
                    summary = redact_rules.format_compact_diagnostics(
                        diag,
                        log_text=fake_log,
                        extra_secrets=[sample_secret],
                    )
                finally:
                    srv.stop()
            finally:
                if old_local is None:
                    os.environ.pop("LOCALAPPDATA", None)
                else:
                    os.environ["LOCALAPPDATA"] = old_local

        self.assertIn(f"Version: {APP_VERSION}", summary)
        self.assertIn("WebView2:", summary)
        self.assertIn("Model Status:", summary)
        self.assertIn("LAN IP: 192.168.8.***", summary)
        self.assertIn("Recent Error Logs (5):", summary)
        self.assertNotIn(sample_secret, summary)
        self.assertNotIn("192.168.8.42", summary)


if __name__ == "__main__":
    unittest.main(verbosity=2)
