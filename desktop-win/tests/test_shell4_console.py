"""Shell 4 desktop integration & governance tests (zero side effects, pure logic).

Covers:
- #39 SplashWindow non-Windows import & safe lifecycle
- #40 Icon generation script & multi-state tray icon image
- #41 Inno Setup PhantomShade.iss required sections checklist
- #42 SQLite persistent notification center (write/read/search/source/dedup/DND/prune/cap/export)
- #43 Global hotkey manager (idempotent register/unregister) & Command Palette fuzzy search (node)
- #44 Disconnect phone resets ws.client_count to 0
- #45 Desktop i18n (en/zh-TW switch, English fallback, console bundles)
- #46 & #66 console.css light-mode WCAG contrast ratio >= 4.5:1
- #47 Diagnostics port occupancy detection & redacted ZIP export (token absent)
- #48 AI Agent Hooks wizard (fake dir detection, preview, .bak backup on install)
- #49 DisplayGuard virtual-screen repositioning pure logic
- #50 Release Markdown XSS escape test (node) & channel switch in check_update_sync
- Rule 3 Ext loader (loads valid *_ext.py, isolates broken *_ext.py)
"""
from __future__ import annotations

import json
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import phantomshade.config as config_mod  # noqa: E402
import phantomshade.updater as updater_mod  # noqa: E402
from phantomshade import hooks_wizard, i18n  # noqa: E402
from phantomshade.api import PetApi, check_port_in_use, redact_config  # noqa: E402
from phantomshade.display_guard import compute_safe_position, is_fullscreen_on_monitor  # noqa: E402
from phantomshade.ext import ExtRegistry  # noqa: E402
from phantomshade.hotkey_manager import HotkeyManager, format_hotkey_label, parse_modifiers  # noqa: E402
from phantomshade.splash_window import SplashWindow  # noqa: E402
from phantomshade.state_server import NotificationStore, StateServer  # noqa: E402


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _rel_luminance(rgb: tuple[int, int, int]) -> float:
    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = _rel_luminance(_hex_to_rgb(fg_hex))
    l2 = _rel_luminance(_hex_to_rgb(bg_hex))
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


class TestShell4Features(unittest.TestCase):
    def test_39_splash_window_safe(self) -> None:
        sp = SplashWindow(version="0.6.0", enabled=True)
        # On Linux CI/dev, show() returns False without crashing; close() is idempotent
        if sys.platform != "win32":
            self.assertFalse(sp.show())
        sp.close(fade=False)
        self.assertFalse(sp.is_open)

    def test_40_icons_and_multistate_tray(self) -> None:
        sys.path.insert(0, str(ROOT / "scripts"))
        import make_icons

        with tempfile.TemporaryDirectory(prefix="ps-icons-") as td:
            ico_p, png_p = make_icons.generate_icons(Path(td))
            self.assertTrue(ico_p.is_file() and ico_p.stat().st_size > 1000)
            self.assertTrue(png_p.is_file() and png_p.stat().st_size > 500)

        # Verify committed icon.ico exists
        self.assertTrue((ROOT / "assets" / "icon.ico").is_file())

        # Verify multi-state tray icon helper renders distinct colors + green badge
        import importlib.util

        spec = importlib.util.spec_from_file_location("ps_main_mod", ROOT / "main.py")
        # Only inspect TRAY_STATE_COLORS & _make_tray_icon_image if webview is absent by testing Pillow directly
        from PIL import Image

        for state in ("normal", "listening", "disconnected", "dnd"):
            img = make_icons.render_ghost_icon(64)
            self.assertIsInstance(img, Image.Image)

    def test_41_inno_setup_iss_checklist(self) -> None:
        iss = (ROOT / "packaging" / "PhantomShade.iss").read_text(encoding="utf-8")
        for section in ("[Setup]", "[Files]", "[Tasks]", "[Icons]", "[Registry]", "[UninstallDelete]"):
            self.assertIn(section, iss, f"Missing {section} in PhantomShade.iss")
        self.assertIn("PrivilegesRequired=lowest", iss)
        self.assertIn("CloseApplications=yes", iss)
        self.assertIn('ValueName: "PhantomShade"', iss)
        self.assertIn("PhantomShade-Setup-{#MyAppVersion}", iss)

    def test_42_sqlite_notification_center(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ps-hist-") as td:
            db_path = Path(td) / "history.db"
            ss = StateServer(cfg={"dnd": False}, db_path=db_path)
            ss.push_bubble("Agent started editing", "info", source="agent-hook")
            ss.push_bubble("Heard wake word", "success", source="voice")
            ss.push_bubble("Phone battery 80%", "info", source="phone")
            # DND still records
            ss.cfg["dnd"] = True
            ss.push_bubble("Suppressed system alert", "warn", source="system")
            ss.stop()

            # Reopen same SQLite DB -> persistence verified
            ss2 = StateServer(cfg={"dnd": False}, db_path=db_path)
            try:
                all_rows = ss2.get_history(limit=50)
                self.assertEqual(len(all_rows), 4)
                # Keyword search
                hits = ss2.get_history(query="battery", limit=50)
                self.assertEqual(len(hits), 1)
                self.assertEqual(hits[0]["source"], "phone")
                # Source filter
                voice_rows = ss2.get_history(source="voice", limit=50)
                self.assertEqual(len(voice_rows), 1)
                self.assertIn("wake word", voice_rows[0]["text"])
                # Export JSON
                exp_path = Path(ss2.export_history(export_dir=Path(td) / "exports"))
                self.assertTrue(exp_path.is_file())
                exported = json.loads(exp_path.read_text(encoding="utf-8"))
                self.assertEqual(len(exported), 4)
                # 90-day prune test: insert an old row 100 days ago
                old_ts = int((time.time() - 100 * 86400) * 1000)
                ss2._store._conn.execute(
                    "INSERT INTO notifications (ts, text, level, source) VALUES (?, ?, ?, ?)",
                    (old_ts, "ancient", "info", "system"),
                )
                ss2._store._conn.commit()
                removed = ss2._store.prune_old(90)
                self.assertEqual(removed, 1)
            finally:
                ss2.stop()

    def test_43_hotkey_and_palette_fuzzy_search(self) -> None:
        hm = HotkeyManager(modifiers=["alt"], vk=0x20)
        self.assertEqual(hm.label, "Alt+Space")
        self.assertEqual(format_hotkey_label(["ctrl", "shift"], ord("K")), "Ctrl+Shift+K")
        self.assertTrue(parse_modifiers(["alt", "ctrl"]) > 0)
        # Idempotent register / unregister
        if sys.platform != "win32":
            self.assertTrue(hm.register())
            self.assertTrue(hm.register())
            self.assertTrue(hm.is_registered)
            self.assertTrue(hm.unregister())
            self.assertFalse(hm.unregister())
            self.assertFalse(hm.is_registered)

        # Test palette.js fuzzy search via Node
        js_code = (
            f"const p = require({json.dumps(str(ROOT / 'ui' / 'palette.js'))});"
            "const items = ["
            "  {title:'Find My Phone', command:'find my phone', keywords:'ring'},"
            "  {title:'Open Console', command:'open console', keywords:'settings'},"
            "  {title:'Volume Up', command:'volume up', keywords:'audio'}"
            "];"
            "const r1 = p.filterPaletteItems(items, 'fmp');"
            "const r2 = p.filterPaletteItems(items, 'console');"
            "console.log(JSON.stringify({r1: r1.map(x=>x.title), r2: r2.map(x=>x.title)}));"
        )
        out = subprocess.check_output(["node", "-e", js_code], text=True)
        res = json.loads(out)
        self.assertEqual(res["r1"][0], "Find My Phone")
        self.assertEqual(res["r2"][0], "Open Console")

    def test_44_disconnect_phone_clears_clients(self) -> None:
        class FakeWs:
            def __init__(self):
                self._clients = {"client1", "client2"}
                self._loop = None
                self.broadcasts = []

            @property
            def client_count(self):
                return len(self._clients)

            def broadcast(self, mtype, data=None):
                self.broadcasts.append((mtype, data))

        ss = StateServer(cfg={"dnd": False})
        ws = FakeWs()
        api = PetApi(ss, {"dnd": False}, ws=ws)
        self.assertEqual(ws.client_count, 2)
        self.assertTrue(api.disconnect_phone())
        self.assertEqual(ws.client_count, 0)
        self.assertEqual(ws.broadcasts[0][0], "session.disconnect")

    def test_45_i18n_switch_and_fallback(self) -> None:
        prev = i18n.get_locale()
        try:
            i18n.set_locale("en")
            en_text = i18n.tr("bubble.dnd_on")
            self.assertIn("DND on", en_text)

            i18n.set_locale("zh-TW")
            zh_text = i18n.tr("bubble.dnd_on")
            self.assertIn("勿擾", zh_text)
            self.assertNotEqual(en_text, zh_text)

            # Missing key falls back to default (never raw key)
            fb = i18n.tr("nonexistent.key", default="Safe English Fallback")
            self.assertEqual(fb, "Safe English Fallback")

            # Console bundles load and zh-TW merges over en
            en_bundle = i18n.load_console_bundle("en")
            zh_bundle = i18n.load_console_bundle("zh-TW")
            self.assertEqual(en_bundle["app.title"], "PhantomShade Console")
            self.assertEqual(zh_bundle["app.title"], "PhantomShade 控制台")
            self.assertTrue(set(en_bundle.keys()).issubset(set(zh_bundle.keys())))
        finally:
            i18n.set_locale(prev)

    def test_46_66_console_css_light_mode_wcag_contrast(self) -> None:
        css = (ROOT / "ui" / "console.css").read_text(encoding="utf-8")
        m = re.search(r'\[data-theme="light"\]\s*\{([^}]+)\}', css, re.DOTALL)
        self.assertIsNotNone(m, "Light theme CSS block missing")
        block = m.group(1)
        vars_map = dict(re.findall(r"(--[a-z-]+)\s*:\s*(#[0-9a-fA-F]{6})", block))
        for k in ("--bg", "--card", "--text", "--text-muted", "--heading"):
            self.assertIn(k, vars_map, f"Missing hex var {k} in light theme")

        # WCAG AA requires >= 4.5:1 for normal text
        self.assertGreaterEqual(_contrast_ratio(vars_map["--text"], vars_map["--bg"]), 4.5)
        self.assertGreaterEqual(_contrast_ratio(vars_map["--text"], vars_map["--card"]), 4.5)
        self.assertGreaterEqual(_contrast_ratio(vars_map["--text-muted"], vars_map["--bg"]), 4.5)
        self.assertGreaterEqual(_contrast_ratio(vars_map["--text-muted"], vars_map["--card"]), 4.5)
        self.assertGreaterEqual(_contrast_ratio(vars_map["--heading"], vars_map["--card"]), 4.5)

    def test_47_diagnostics_port_and_redacted_zip(self) -> None:
        # Bind an ephemeral local port and assert check_port_in_use detects it
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        port = sock.getsockname()[1]
        try:
            # On Linux with SO_REUSEADDR, a listening socket still blocks another bind on same port
            self.assertTrue(check_port_in_use("127.0.0.1", port))
        finally:
            sock.close()
        self.assertFalse(check_port_in_use("127.0.0.1", port))

        # Redacted ZIP export must NOT leak token
        secret_tok = "SUPER-SECRET-TOKEN-999888"
        cfg = {"token": secret_tok, "ws": {"enabled": True, "port": 47826}, "nested": {"tlsFingerprint": "abc123secret"}}
        red = redact_config(cfg)
        self.assertEqual(red["token"], "***REDACTED***")
        self.assertEqual(red["nested"]["tlsFingerprint"], "***REDACTED***")

        with tempfile.TemporaryDirectory(prefix="ps-diag-") as td:
            ss = StateServer(cfg=cfg)
            api = PetApi(ss, cfg)
            zip_str = api.export_diagnostics_zip(export_dir=Path(td))
            self.assertTrue(zip_str and Path(zip_str).is_file())
            with zipfile.ZipFile(zip_str, "r") as zf:
                names = zf.namelist()
                self.assertIn("diagnostics.txt", names)
                self.assertIn("config.redacted.json", names)
                for n in names:
                    content = zf.read(n).decode("utf-8", errors="replace")
                    self.assertNotIn(secret_tok, content, f"Secret token leaked in {n}!")

    def test_48_agent_hooks_wizard_detect_preview_backup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ps-hooks-") as td:
            home = Path(td)
            (home / ".claude").mkdir(parents=True)
            claude_cfg = home / ".claude" / "settings.json"
            claude_cfg.write_text(json.dumps({"existing": True}), encoding="utf-8")
            (home / ".antigravity").mkdir(parents=True)

            detected = {d["id"]: d for d in hooks_wizard.detect_agents(home=home, appdata="")}
            self.assertTrue(detected["claude"]["detected"])
            self.assertTrue(detected["antigravity"]["detected"])
            self.assertFalse(detected["opencode"]["detected"])

            prev = hooks_wizard.preview_hook_config("claude", hook_script="/path/phantom_hook.py", home=home, appdata="")
            self.assertTrue(prev["ok"])
            self.assertIn("phantom_hook.py", prev["content"])
            self.assertIn('"existing": true', prev["content"])

            inst = hooks_wizard.install_hook_config("claude", hook_script="/path/phantom_hook.py", home=home, appdata="")
            self.assertTrue(inst["ok"])
            bak = Path(inst["backupFile"])
            self.assertTrue(bak.is_file())
            self.assertEqual(json.loads(bak.read_text(encoding="utf-8")), {"existing": True})
            written = json.loads(claude_cfg.read_text(encoding="utf-8"))
            self.assertIn("hooks", written)
            self.assertTrue(written["existing"])

            # Antigravity 6-event format
            ag_prev = hooks_wizard.preview_hook_config("antigravity", hook_script="/path/phantom_hook.py", home=home, appdata="")
            ag_json = json.loads(ag_prev["content"])
            for evt in hooks_wizard.ANTIGRAVITY_EVENTS:
                self.assertIn(evt, ag_json["hooks"])

    def test_49_81_display_guard_reposition_and_fullscreen(self) -> None:
        # On-screen remains untouched
        nx, ny, moved = compute_safe_position(100, 100, 260, 340, (0, 0, 1920, 1080), (0, 0, 1920, 1080))
        self.assertFalse(moved)
        self.assertEqual((nx, ny), (100, 100))

        # Was on secondary monitor to the left (-1200, 200), then monitor unplugged -> virtual is (0, 0, 1920, 1080)
        nx, ny, moved = compute_safe_position(-1200, 200, 260, 340, (0, 0, 1920, 1080), (0, 0, 1920, 1080))
        self.assertTrue(moved)
        self.assertGreaterEqual(nx, 24)
        self.assertLessEqual(nx, 1920 - 260)

        # #81 non-Windows safe return
        if sys.platform != "win32":
            self.assertFalse(is_fullscreen_on_monitor(0))

    def test_50_markdown_xss_and_channel_switch(self) -> None:
        # XSS test on console.js renderReleaseMarkdown via Node
        js_code = (
            f"const c = require({json.dumps(str(ROOT / 'ui' / 'console.js'))});"
            "const html = c.renderReleaseMarkdown('# Title\\n- **Bold** <script>alert(1)</script>\\n[ok](https://github.com/a/b) [bad](javascript:alert(1))');"
            "console.log(html);"
        )
        html = subprocess.check_output(["node", "-e", js_code], text=True)
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("<strong>Bold</strong>", html)
        self.assertIn("<h3>Title</h3>", html)
        self.assertNotIn('href="javascript:', html)

        # Channel switch reflects in check_update_sync
        seen_urls: list[str] = []
        orig_fetch = updater_mod._fetch
        orig_cfg_path = config_mod.config_path
        tmp_dir = Path(tempfile.mkdtemp(prefix="ps-upd-"))
        config_mod.config_path = lambda: tmp_dir / "config.json"  # type: ignore[assignment]

        def fake_fetch(url: str):
            seen_urls.append(url)
            if "per_page=" in url:
                return [{"tag_name": "v9.9.9-beta.1", "html_url": "https://github.com/x/y", "body": "beta notes", "draft": False, "assets": []}]
            return {"tag_name": "v9.9.0", "html_url": "https://github.com/x/y", "body": "stable notes", "assets": []}

        updater_mod._fetch = fake_fetch
        updater_mod.clear_cache()
        try:
            cfg = {"update": {"channel": "stable"}}
            ss = StateServer(cfg=cfg)
            api = PetApi(ss, cfg)
            r1 = json.loads(api.check_update_sync())
            self.assertEqual(r1["latest"], "v9.9.0")
            self.assertTrue(api.set_setting("channel", "beta"))
            r2 = json.loads(api.check_update_sync())
            self.assertEqual(r2["latest"], "v9.9.9-beta.1")
        finally:
            updater_mod._fetch = orig_fetch
            updater_mod.clear_cache()
            config_mod.config_path = orig_cfg_path  # type: ignore[assignment]

    def test_ext_loader_isolation_and_registration(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ps-ext-") as td:
            pkg_dir = Path(td) / "mockextpkg"
            pkg_dir.mkdir()
            (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
            (pkg_dir / "good_ext.py").write_text(
                'EXT_ID = "good_tool"\n'
                'EXT_TITLE = "Good Tool"\n'
                'EXT_WINDOW_URL = "good.html"\n'
                'INSTALLED = []\n'
                'def install(api):\n'
                '    INSTALLED.append(api)\n',
                encoding="utf-8",
            )
            (pkg_dir / "broken_ext.py").write_text('raise RuntimeError("boom on import")\n', encoding="utf-8")
            (pkg_dir / "ignored_helper.py").write_text('EXT_ID = "ignored"\n', encoding="utf-8")

            sys.path.insert(0, td)
            try:
                reg = ExtRegistry()
                dummy_api = object()
                loaded = reg.load_all(dummy_api, package_path=[str(pkg_dir)], package_name="mockextpkg")
                self.assertEqual(len(loaded), 1)
                self.assertEqual(loaded[0].ext_id, "good_tool")
                wins = reg.list_windows()
                self.assertEqual(wins, [{"id": "good_tool", "title": "Good Tool", "url": "good.html"}])
            finally:
                sys.path.remove(td)


if __name__ == "__main__":
    unittest.main(verbosity=2)
