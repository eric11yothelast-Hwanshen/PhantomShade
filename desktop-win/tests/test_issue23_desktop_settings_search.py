"""Tests for Issue #23 PR 3: Desktop Settings Search, Keyboard Navigation & Deep-Link Anchors."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_ROOT.parent
sys.path.insert(0, str(DESKTOP_ROOT))

_TEMP_HOME = tempfile.TemporaryDirectory(prefix="ps_settings_search_")
os.environ["LOCALAPPDATA"] = _TEMP_HOME.name


class DesktopSettingsSearchTests(unittest.TestCase):
    def test_settings_catalog_search_and_anchor_resolution_via_node(self) -> None:
        node = shutil.which("node")
        if not node:
            self.skipTest("node runtime unavailable")

        js_script = r"""
const path = require("path");
const settings = require(process.argv[1]);

if (!Array.isArray(settings.CATALOG) || settings.CATALOG.length < 40) {
  throw new Error("Expected expanded CATALOG with >= 40 entries, got " + (settings.CATALOG && settings.CATALOG.length));
}
if (!settings.CATALOG.every((e) => e.id && e.titleZh && e.titleEn && e.keywords && e.cat)) {
  throw new Error("Incomplete CATALOG item fields");
}

// Ranked bilingual + multi-token queries
const zhDark = settings.searchSettings("深色");
if (!zhDark.length || zhDark[0].cat !== "APPEARANCE") {
  throw new Error("Expected APPEARANCE hit for '深色'");
}
const enPort = settings.searchSettings("ws.port");
if (!enPort.length || enPort[0].id !== "ws_port") {
  throw new Error("Expected ws_port top hit for 'ws.port', got " + JSON.stringify(enPort.slice(0, 2)));
}
const multiTok = settings.searchSettings("勿擾 排程");
if (!multiTok.length || !multiTok.some((e) => e.cat === "NOTIFICATIONS")) {
  throw new Error("Expected NOTIFICATIONS hit for '勿擾 排程'");
}
const hoverHits = settings.searchSettings("hover");
if (!hoverHits.length || !hoverHits.some((e) => e.cat === "PET_FLOATING")) {
  throw new Error("Expected PET_FLOATING hit for 'hover'");
}

// Existing test_shell2_v080 compatibility guarantees
if (!settings.searchSettings("backoff").some((e) => e.id === "network_ports")) {
  throw new Error("backoff query lost network_ports");
}
if (!settings.searchSettings("wallpaper").some((e) => e.id === "custom_bg")) {
  throw new Error("wallpaper query lost custom_bg");
}
if (!settings.searchSettings("dnd").some((e) => e.id === "dnd_schedule")) {
  throw new Error("dnd query lost dnd_schedule");
}
if (settings.searchSettings("zzzzzz").length !== 0) {
  throw new Error("non-matching query should return empty");
}

// Deep-link anchor resolution across C1 schema keys, section IDs, and Android IDs
const rTheme = settings.resolveAnchor("ui.theme");
if (!rTheme || rTheme.cat !== "APPEARANCE" || rTheme.controlId !== "set-theme") {
  throw new Error("resolveAnchor('ui.theme') failed: " + JSON.stringify(rTheme));
}
const rAndroid = settings.resolveAnchor("theme_mode");
if (!rAndroid || rAndroid.cat !== "APPEARANCE" || rAndroid.controlId !== "set-theme") {
  throw new Error("resolveAnchor('theme_mode') failed: " + JSON.stringify(rAndroid));
}
const rPort = settings.resolveAnchor("ws.port");
if (!rPort || rPort.cat !== "CONNECTION" || rPort.controlId !== "set-ws-port") {
  throw new Error("resolveAnchor('ws.port') failed: " + JSON.stringify(rPort));
}
const rScale = settings.resolveAnchor("appearance.scale");
if (!rScale || rScale.cat !== "PET_FLOATING" || rScale.controlId !== "set-pet-scale") {
  throw new Error("resolveAnchor('appearance.scale') failed: " + JSON.stringify(rScale));
}
console.log("OK");
"""
        res = subprocess.run(
            [node, "-e", js_script, str(DESKTOP_ROOT / "ui" / "pages" / "settings.js")],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(res.returncode, 0, msg=f"stderr: {res.stderr}\nstdout: {res.stdout}")

    def test_dual_register_page_compatibility_and_deep_link_wiring(self) -> None:
        settings_src = (DESKTOP_ROOT / "ui" / "pages" / "settings.js").read_text(encoding="utf-8")
        app_src = (DESKTOP_ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        palette_src = (DESKTOP_ROOT / "ui" / "palette_providers.js").read_text(encoding="utf-8")

        self.assertIn("root.PhantomApp.registerPage", settings_src)
        self.assertIn("root.PhantomApp.app.registerPage", settings_src)
        self.assertIn("consumePageParams", settings_src)
        self.assertIn("_pendingHighlight", settings_src)

        self.assertIn("function parseHashRoute", app_src)
        self.assertIn("function consumePageParams", app_src)
        self.assertIn('"page.params"', app_src)
        self.assertIn("settings?anchor=", palette_src)


if __name__ == "__main__":
    unittest.main()
