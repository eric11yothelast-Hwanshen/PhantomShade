"""UI SPA page-registry regression tests (issue #17, v0.9.0).

Boots the real `desktop-win/ui/app.html` script chain inside a minimal fake DOM
(Node) and asserts:

- every shipped page module registers (home / link / pet-skins / voice-macros /
  settings / assistant / notes / stats / tools-hooks / notifications)
- `PhantomApp.app.registerPage` (legacy namespaced path) is the same function as
  `PhantomApp.registerPage` (flat path), so neither style fails silently
- navigating to an unknown page returns False and logs a diagnostic instead of
  silently rendering some other page
- pages injected at load time (assistant/notes/stats/tools via voice-macros,
  onboarding via settings) actually get loaded

The harness is skipped when Node is unavailable.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = Path(__file__).resolve().parent / "ui_page_registry_harness.js"
NODE = shutil.which("node")

EXPECTED_PAGES = {
    "home",
    "link",
    "pet-skins",
    "voice-macros",
    "settings",
    "assistant",
    "notes",
    "stats",
    "tools-hooks",
    "notifications",
}


@unittest.skipIf(NODE is None, "node is not installed")
class UiPageRegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        proc = subprocess.run(
            [NODE, str(HARNESS)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        if proc.returncode != 0:
            raise AssertionError(f"harness failed: {proc.stderr or proc.stdout}")
        cls.result = json.loads(proc.stdout.strip().splitlines()[-1])

    def test_no_script_load_errors(self) -> None:
        self.assertEqual([], self.result["errors"])

    def test_all_pages_registered(self) -> None:
        pages = set(self.result["pages"])
        missing = EXPECTED_PAGES - pages
        self.assertEqual(set(), missing, f"unregistered pages: {sorted(missing)}")

    def test_flat_and_namespaced_api_match(self) -> None:
        self.assertTrue(self.result["alias"], "PhantomApp.app must expose the app API")
        self.assertTrue(
            self.result["legacySettingsPath"],
            "PhantomApp.app.registerPage must stay callable for legacy page modules",
        )

    def test_unknown_page_is_diagnosed_not_hidden(self) -> None:
        self.assertFalse(self.result["navigateUnknownReturns"])
        self.assertTrue(
            any("page not registered" in line for line in self.result["consoleErrors"]),
            f"missing console diagnostic: {self.result['consoleErrors']}",
        )

    def test_injected_page_scripts_loaded(self) -> None:
        scripts = set(self.result["scripts"])
        for name in ("pages/assistant.js", "pages/notes.js", "pages/stats.js", "pages/tools.js",
                     "pages/pet-preview.js", "pages/onboarding.js"):
            self.assertIn(name, scripts)


if __name__ == "__main__":
    unittest.main()
