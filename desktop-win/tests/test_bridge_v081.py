"""v0.8.1 bridge hotfix tests (packaged PyInstaller + pywebview 5.4 js_api).

Covers the two-layer root cause:
  1. build.spec must collect dynamically loaded `phantomshade.ext` /
     `phantomshade.api_fragments` submodules (pkgutil/importlib discovery is
     invisible to PyInstaller's static analysis).
  2. pywebview 5.4 recursively scans `js_api` with dir()+getattr and silently
     aborts API injection on any exception, so main.py must hand it a flat
     method-only facade.

Zero side effects: isolated LOCALAPPDATA temp dir, mocked StateServer, extension
behavior threads disabled. Independent: `python tests/test_bridge_v081.py`.
"""
from __future__ import annotations

import inspect
import json
import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_ROOT.parent
sys.path.insert(0, str(DESKTOP_ROOT))

# Isolate every PhantomShade write before importing application modules.
_TEMP_HOME = tempfile.TemporaryDirectory(prefix="ps_bridge_v081_")
_OLD_LOCALAPPDATA = os.environ.get("LOCALAPPDATA")
os.environ["LOCALAPPDATA"] = _TEMP_HOME.name

from phantomshade import config_schema  # noqa: E402
from phantomshade.api import PetApi  # noqa: E402
from phantomshade.bridge_facade import (  # noqa: E402
    REQUIRED_BRIDGE_METHODS,
    bridge_health,
    build_bridge_facade,
)

LINK_EXT_METHODS = (
    "get_pairing_info",
    "reset_pairing_key",
    "set_auth_mode",
    "list_paired_devices",
    "revoke_device",
    "set_device_permissions",
    "get_firewall_status",
    "allow_firewall",
    "get_audit_log",
    "clear_audit_log",
)

# v0.8.1: the legacy `get_settings` drift (ui/palette.js / ui/floating_chat.html)
# is now covered by a token-redacted compat alias in bridge_facade.py, so no
# known UI drift remains. New drift must be fixed, never silently whitelisted.
KNOWN_UI_DRIFT = frozenset()

# Every helper the UI uses to reach the bridge.
_BRIDGE_CALL_PATTERNS = (
    re.compile(
        r"(?:safeBridgeCall|safeBridgeJson|safeBridgeCallWithOptions|safeCall|safeJson"
        r"|callSilent|jsonSilent|callBridge|callBridgeJson)\s*\(\s*[\"']([A-Za-z_]\w*)[\"']"
    ),
    re.compile(r"pywebview\.api\.([A-Za-z_]\w*)"),
    re.compile(r"\.api\[\s*[\"']([A-Za-z_]\w*)[\"']\s*\]"),
    # Contract C2 bridge.js captures window errors through this exact call.
    re.compile(r"\bapi\.(log_front_error)\s*\("),
)


def _public_names(obj: object) -> list[str]:
    return sorted(name for name in dir(obj) if not name.startswith("_"))


def _make_api() -> PetApi:
    """PetApi over a mocked StateServer, with ext bridge methods installed."""
    cfg = config_schema.build_defaults()
    server = mock.MagicMock(name="StateServer")
    server.get_history.return_value = []
    server.history_count.return_value = 0
    api = PetApi(server, cfg)

    # load_extensions() would normally start Shell 2 behavior threads; keep the
    # test inert while still installing every ext-registered bridge method.
    import phantomshade.ext.pet_engine_ext as pet_engine_ext
    from phantomshade.ext import load_extensions

    with mock.patch.object(pet_engine_ext.PetEngineController, "start_behaviors", lambda self: None):
        load_extensions(api)
    return api


def _scan_ui_bridge_calls() -> dict[str, set[str]]:
    """Map every bridge method name called by the desktop UI to its call sites."""
    calls: dict[str, set[str]] = {}
    for path in sorted((DESKTOP_ROOT / "ui").rglob("*")):
        if path.suffix not in (".js", ".html"):
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        for pattern in _BRIDGE_CALL_PATTERNS:
            for match in pattern.finditer(text):
                calls.setdefault(match.group(1), set()).add(str(path.relative_to(DESKTOP_ROOT)))
    return calls


def _pywebview_get_functions(obj: object, base_name: str = "", functions=None, exposed=None):
    """Verbatim port of pywebview 5.4 webview/util.py::get_functions."""
    if exposed is None:
        exposed = []
    if obj in exposed:
        return functions
    exposed.append(obj)
    if functions is None:
        functions = {}

    def get_args(func):
        return list(inspect.getfullargspec(func).args)

    for name in dir(obj):
        full_name = f"{base_name}.{name}" if base_name else name
        if name.startswith("_"):
            continue
        attr = getattr(obj, name)
        if inspect.ismethod(attr):
            functions[full_name] = get_args(attr)[1:]
        elif inspect.isclass(attr) or (
            isinstance(attr, object) and not callable(attr) and hasattr(attr, "__module__")
        ):
            _pywebview_get_functions(attr, full_name, functions, exposed)
    return functions


class BridgeFacadeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.api = _make_api()
        cls.facade = build_bridge_facade(cls.api)
        cls.public = _public_names(cls.facade)

    def test_facade_is_flat_and_covers_required_methods(self) -> None:
        self.assertTrue(self.public, "facade exposed no bridge methods")

        # pywebview only ever sees dir(); every public name must be callable.
        for name in self.public:
            self.assertTrue(callable(getattr(self.facade, name)), f"{name} is not callable")

        # Structurally internal attributes must never leak onto the JS surface.
        for hidden in ("attach", "register_method", "list_registered_methods", "server", "cfg", "window"):
            self.assertNotIn(hidden, self.public)

        missing = sorted(set(REQUIRED_BRIDGE_METHODS) - set(self.public))
        self.assertEqual(missing, [], f"REQUIRED_BRIDGE_METHODS missing: {missing}")
        for name in LINK_EXT_METHODS:
            self.assertIn(name, self.public, f"link_ext bridge method {name} missing")

        report = json.loads(bridge_health(self.facade))
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["total"], len(self.public))

    def test_facade_survives_unreadable_attributes(self) -> None:
        """The pywebview-killing attribute (property raising) must not abort the facade."""

        class HostileApi:
            @property
            def boom(self):
                raise RuntimeError("unreadable attribute")

            def ping(self) -> str:
                return "pong"

        hostile = HostileApi()
        with self.assertLogs("phantomshade.bridge_facade", level="WARNING") as captured:
            facade = build_bridge_facade(hostile)
        self.assertTrue(any("boom" in line for line in captured.output))
        # The v0.8.1 `get_settings` compat alias ships on every facade, hostile or not.
        self.assertEqual(_public_names(facade), ["get_settings", "ping"])
        self.assertEqual(facade.ping(), "pong")
        self.assertEqual(json.loads(facade.get_settings()), {})
        # The raw object would raise; the facade scan must not.
        with self.assertRaises(RuntimeError):
            getattr(hostile, "boom")
        self.assertNotIn("boom", _pywebview_get_functions(facade))

    def test_every_ui_bridge_call_exists_on_facade(self) -> None:
        calls = _scan_ui_bridge_calls()
        self.assertGreater(len(calls), 100, "UI bridge scan found suspiciously few calls")
        drift = sorted(set(calls) - set(self.public))
        self.assertEqual(
            drift,
            sorted(KNOWN_UI_DRIFT),
            f"UI calls a bridge method the facade does not expose: {drift}",
        )
        # REQUIRED_BRIDGE_METHODS must stay exactly in sync with the UI scan.
        self.assertEqual(set(REQUIRED_BRIDGE_METHODS), set(calls) - KNOWN_UI_DRIFT)

    def test_pywebview_scan_completes_and_lists_only_bridge_methods(self) -> None:
        functions = _pywebview_get_functions(self.facade)
        self.assertTrue(functions, "pywebview scan produced no functions")
        # No dotted names -> pywebview never recursed into a collaborator.
        self.assertEqual([name for name in functions if "." in name], [])
        self.assertEqual(sorted(functions), self.public)
        self.assertNotIn("attach", functions)
        self.assertIn("get_pairing_info", functions)
        self.assertIn("window_toggle_maximize", functions)
        # getfullargspec must work for every exposed method.
        for name, params in functions.items():
            self.assertIsInstance(params, list, f"{name} argspec failed")

    def test_main_py_hands_bridge_to_every_window(self) -> None:
        main_py = (DESKTOP_ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("bridge = build_bridge_facade(api)", main_py)
        self.assertIn("BRIDGE_SELFCHECK missing", main_py)
        self.assertIn('"js_api": bridge', main_py)  # primary SPA window
        self.assertIn("js_api=bridge", main_py)  # auxiliary windows
        self.assertIn("api=bridge", main_py)  # PetWindowManager (frozen C5)
        self.assertNotIn("js_api=api", main_py)
        self.assertNotIn('"js_api": api', main_py)

    def test_build_spec_collects_dynamic_submodules(self) -> None:
        spec = (DESKTOP_ROOT / "build.spec").read_text(encoding="utf-8")
        self.assertIn('collect_submodules("phantomshade.ext")', spec)
        self.assertIn('collect_submodules("phantomshade.api_fragments")', spec)
        self.assertIn("+ _extra_hidden", spec)


if __name__ == "__main__":
    result = unittest.main(exit=False, verbosity=2).result
    if result.wasSuccessful():
        print("PASS")
    else:
        sys.exit(1)
