"""Tests for Issue #23 PR 4: Quick Panel, Radial Menu & Mini Dock Rich Tooltips + Shortcut Hints."""
from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import sys
import unittest
from pathlib import Path
from unittest import mock

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_ROOT.parent
sys.path.insert(0, str(DESKTOP_ROOT))

_TEMP_HOME = tempfile.TemporaryDirectory(prefix="ps_quick_tips_")
os.environ["LOCALAPPDATA"] = _TEMP_HOME.name

from phantomshade import i18n  # noqa: E402
from phantomshade.api import PetApi  # noqa: E402
from phantomshade.config import DEFAULTS  # noqa: E402


class QuickPanelTooltipsTests(unittest.TestCase):
    def test_get_shortcuts_catalog_includes_pet_and_action_fields_bilingual(self) -> None:
        srv = mock.MagicMock(name="StateServer")
        cfg = copy.deepcopy(DEFAULTS)
        api = PetApi(srv, cfg)

        for loc in ("zh-TW", "en"):
            i18n.set_locale(loc)
            items = json.loads(api.get_shortcuts_catalog())
            self.assertGreaterEqual(len(items), 10)
            scopes = {it.get("scope") for it in items}
            self.assertIn("global", scopes)
            self.assertIn("window", scopes)
            self.assertIn("pet", scopes)
            for item in items:
                self.assertTrue(item.get("combo"), f"missing combo in {loc}: {item}")
                self.assertTrue(item.get("desc"), f"missing desc in {loc}: {item}")
                self.assertTrue(item.get("action"), f"missing action in {loc}: {item}")
                self.assertNotIn("shortcuts.", str(item.get("desc")), f"untranslated key in {loc}: {item}")

    def test_pet_tooltip_kbd_chips_and_shortcuts_legend_wiring(self) -> None:
        pet_html = (DESKTOP_ROOT / "ui" / "pet.html").read_text(encoding="utf-8")
        pet_css = (DESKTOP_ROOT / "ui" / "pet.css").read_text(encoding="utf-8")
        pet_js = (DESKTOP_ROOT / "ui" / "pet.js").read_text(encoding="utf-8")

        self.assertIn('id="quick-tooltip"', pet_html)
        self.assertIn('data-kbd="Esc"', pet_html)
        self.assertIn("#quick-tooltip", pet_css)
        self.assertIn(".kbd-chip", pet_css)
        self.assertIn(".shortcuts-legend", pet_css)

        self.assertIn("RADIAL_TIPS", pet_js)
        self.assertIn("showQuickTooltipFor", pet_js)
        self.assertIn("get_shortcuts_catalog", pet_js)
        self.assertIn("panel-shortcuts-legend", pet_js)
        self.assertIn("btn.dataset.tip", pet_js)
        self.assertIn("btn.dataset.kbd", pet_js)
        self.assertLessEqual(pet_js.count("setInterval("), 1, "No new setInterval in pet.js")

    def test_mini_dock_rich_tooltips_and_kbd_badges(self) -> None:
        dock_html = (DESKTOP_ROOT / "ui" / "mini_dock.html").read_text(encoding="utf-8")
        self.assertIn('id="dock-tooltip"', dock_html)
        self.assertIn(".kbd-chip", dock_html)
        self.assertIn("setDockButtonTip", dock_html)
        for btn_var in ("dragEl", "petBtn", "micBtn", "ctBtn", "dndBtn", "consoleBtn", "pinBtn", "edgeBtn", "closeBtn"):
            self.assertTrue(
                re.search(rf"setDockButtonTip\({btn_var}\b", dock_html),
                f"{btn_var} missing setDockButtonTip wiring",
            )
        self.assertLessEqual(dock_html.count("setInterval("), 1, "No new setInterval in mini_dock.html")


if __name__ == "__main__":
    unittest.main()
