"""Cross-page bilingual i18n parity & tray namespace verification (#79, #82).

Pure logic, zero side effects. Verifies:
- 100% key parity across every JSON namespace (`app`, `common`, `console`,
  `link`, `notif`, `pet`, `settings`, `studio` + Shell 3/5 `chat`, `macro`,
  `notes`, `stats`, `tools`, `voice`) and runtime `i18n._MESSAGES`
- Non-empty translations and identical `{placeholder}` variable sets
- Zero raw-key risk: every i18n key referenced in UI HTML/JS & Python exists
- Tray namespace (`tray.*`) 100% parity + EN/zh-TW localization + tooltip strings
- Advisory unused-key report (non-failing)
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
DESKTOP_ROOT = TESTS_DIR.parent
REPO_ROOT = DESKTOP_ROOT.parent
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_i18n_parity as parity_mod  # noqa: E402
from phantomshade import i18n  # noqa: E402


class TestI18nParity(unittest.TestCase):
    def test_full_repo_parity_placeholders_and_no_raw_keys(self) -> None:
        res = parity_mod.check_i18n_parity(REPO_ROOT)
        self.assertTrue(res["ok"], msg="i18n parity failures:\n" + "\n".join(res["errors"]))
        # Every declared namespace must ship en + zh-TW bundles.
        self.assertLessEqual(set(i18n.NAMESPACES), set(res["namespaces"].keys()))
        # Shell 1 owns `i18n.NAMESPACES`; Shell 3/5 added these locale bundles ahead
        # of the S1 registry catch-up (tracked as an S1 integration follow-up).
        # Any *other* undeclared namespace still fails so new drift stays visible.
        pending_s1_namespace_registration = {"chat", "macro", "notes", "stats", "tools", "voice"}
        self.assertEqual(
            set(res["namespaces"].keys()) - set(i18n.NAMESPACES),
            pending_s1_namespace_registration,
        )
        self.assertGreaterEqual(res["total_json_keys"], 500)
        self.assertGreaterEqual(res["runtime_count"], 25)
        self.assertGreater(res["referenced_count"], 400)

    def test_tray_namespace_parity_and_tooltips(self) -> None:
        app_en = i18n.load_namespace_bundle("app", "en")
        app_zh = i18n.load_namespace_bundle("app", "zh-TW")

        tray_en = {k: v for k, v in app_en.items() if k.startswith("tray.")}
        tray_zh = {k: v for k, v in app_zh.items() if k.startswith("tray.")}
        self.assertEqual(set(tray_en.keys()), set(tray_zh.keys()))
        self.assertGreaterEqual(len(tray_en), 15)

        for key in (
            "tray.open_main",
            "tray.resident",
            "tray.show_pet",
            "tray.hide_pet",
            "tray.mute_mic",
            "tray.click_through",
            "tray.dnd",
            "tray.disconnect_phone",
            "tray.palette",
            "tray.mini_dock",
            "tray.tools",
            "tray.autostart",
            "tray.check_update",
            "tray.about",
            "tray.quit",
        ):
            self.assertIn(key, tray_en)
            self.assertIn(key, tray_zh)
            self.assertTrue(tray_en[key].strip())
            self.assertTrue(tray_zh[key].strip())
            self.assertNotEqual(tray_en[key], key)
            self.assertNotEqual(tray_zh[key], key)

        # Distinct translations for user-facing Chinese vs English items
        self.assertNotEqual(tray_en["tray.quit"], tray_zh["tray.quit"])
        self.assertNotEqual(tray_en["tray.dnd"], tray_zh["tray.dnd"])

        # Tray tooltip & status bar chrome strings
        for status_key in (
            "app.brand",
            "app.window_title",
            "titlebar.connected",
            "titlebar.waiting",
            "titlebar.offline",
            "titlebar.resident_on",
            "titlebar.resident_off",
        ):
            self.assertTrue(app_en.get(status_key, "").strip(), msg=f"missing {status_key} in en")
            self.assertTrue(app_zh.get(status_key, "").strip(), msg=f"missing {status_key} in zh-TW")

        prev = i18n.get_locale()
        try:
            i18n.set_locale("en")
            self.assertIn("PhantomShade v0.7.0", i18n.tr("bubble.about", version="0.7.0"))
            i18n.set_locale("zh-TW")
            about_zh = i18n.tr("bubble.about", version="0.7.0")
            self.assertIn("PhantomShade v0.7.0", about_zh)
            self.assertIn("系統匣", about_zh)
        finally:
            i18n.set_locale(prev)

    def test_main_tray_tooltip_reads_app_version_and_tr_items(self) -> None:
        main_src = (DESKTOP_ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('f"PhantomShade v{APP_VERSION}"', main_src)
        self.assertIn("tray.open_main", main_src)
        self.assertIn("tray.resident", main_src)
        self.assertIn("tray.quit", main_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
