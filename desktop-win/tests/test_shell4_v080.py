"""Shell 4 v0.8.0 comprehensive pure-logic & integration tests (#45-#57, #100).

Zero real OS/network/registry/audio side effects; runnable on Linux, macOS, and Windows CI.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from phantomshade import (  # noqa: E402
    ai_chat,
    api as api_mod,
    clipboard_history,
    config_schema,
    hooks_wizard,
    i18n,
    keywords_editor,
    macro_engine,
    notes_sync,
    notif_center,
    stats_store,
    updater as updater_mod,
    voice_config,
    voice_wake,
)
from phantomshade.api_fragments import assistant_api, tools_api  # noqa: E402
from phantomshade.audit_log import AuditLog  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402
from phantomshade.ws_server import WsServer  # noqa: E402


def _run_node(script: str) -> str:
    return subprocess.check_output(["node", "-e", script], text=True, timeout=20).strip()


class _FakeWs:
    def __init__(self, clients: int = 1, auth_clients: int = 1) -> None:
        self.client_count = clients
        self.authenticated_count = auth_clients
        self.broadcasts: list[tuple[str, dict]] = []
        self._handlers: dict[str, tuple[object, bool]] = {}
        self.audit_log = None
        self.cfg: dict = {}

    def register_handler(self, msg_type: str, fn, *, require_auth: bool = True) -> None:
        self._handlers[msg_type] = (fn, require_auth)

    def broadcast(self, msg_type: str, data: dict) -> None:
        self.broadcasts.append((msg_type, data))

    def get_device_statuses(self) -> dict:
        return {"dev-1": {"device": "Pixel 8", "battery": 88, "charging": True}}

    def get_rtt_summary(self) -> dict:
        return {"dev-1": {"rttMs": 14, "seq": 5}}


class _FakeHttpResp:
    def __init__(self, lines: list[bytes], *, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self._lines = lines
        self.status = status
        self.headers = headers or {"Content-Type": "text/event-stream"}

    def __iter__(self):
        return iter(self._lines)

    def read(self) -> bytes:
        return b"".join(self._lines)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


class TestShell4V080(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_s4_v080_")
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

    def test_45_byok_zero_default_dpapi_redaction_and_streaming(self) -> None:
        byok_path = Path(self._tmp.name) / "PhantomShade" / "ai_byok.json"
        hist_path = Path(self._tmp.name) / "PhantomShade" / "ai_chat_history.json"

        # 1. Zero default cloud: disabled & unconfigured initially
        store = ai_chat.ByokStore(
            path=byok_path,
            protect_fn=lambda b: b[::-1],
            unprotect_fn=lambda b: b[::-1],
        )
        self.assertFalse(store.is_configured())
        sess = ai_chat.AiChatSession(byok_store=store, history_path=hist_path)
        res_unconf = sess.send_message("hello")
        self.assertFalse(res_unconf["ok"])
        self.assertEqual(res_unconf["error"], "BYOK_NOT_CONFIGURED")

        # 2. Save BYOK secret -> encrypted on disk, masked in UI, redacted from diagnostics
        secret_key = "sk-phantom-super-secret-key-987654"
        pub = store.save_config(
            {
                "enabled": True,
                "provider": "openai_compat",
                "endpoint": "https://api.example.com/v1",
                "model": "gpt-4o-mini",
                "apiKey": secret_key,
            }
        )
        self.assertTrue(pub["configured"])
        self.assertTrue(pub["hasApiKey"])
        self.assertNotIn(secret_key, json.dumps(pub))
        self.assertNotIn(secret_key, byok_path.read_text(encoding="utf-8"))
        self.assertEqual(store.get_api_key(), secret_key)

        red_byok = ai_chat.redact_byok_dict({"apiKey": secret_key, "url": "https://x?api_key=" + secret_key})
        self.assertNotIn(secret_key, json.dumps(red_byok))

        cfg = config_schema.build_defaults()
        cfg["token"] = "http-tok-123"
        srv = StateServer(cfg=cfg)
        pa = api_mod.PetApi(srv, cfg)
        zip_out = pa.export_diagnostics_zip(export_dir=Path(self._tmp.name) / "exports")
        self.assertTrue(Path(zip_out).is_file())
        with zipfile.ZipFile(zip_out, "r") as zf:
            for name in zf.namelist():
                self.assertNotEqual(name, "ai_byok.json")
                self.assertNotIn(secret_key, zf.read(name).decode("utf-8", errors="replace"))
        srv.stop()

        # 3. SSE streaming + fallback + error/retry
        sse_lines = [
            b'data: {"choices":[{"delta":{"content":"Hello "}}]}\n',
            b'data: {"choices":[{"delta":{"content":"world!"}}]}\n',
            b"data: [DONE]\n",
        ]
        send_ok = sess.send_message(
            "hi",
            urlopen_fn=lambda req, timeout=45: _FakeHttpResp(sse_lines),
            wait_for_completion=True,
        )
        self.assertTrue(send_ok["ok"])
        st = sess.get_state()
        self.assertEqual(st["messages"][-1]["content"], "Hello world!")
        self.assertEqual(st["messages"][-1]["status"], "done")

        # Error -> inline error + retry
        def fail_open(_req, timeout=45):
            raise TimeoutError("timed out")

        sess.send_message("retry me", urlopen_fn=fail_open, wait_for_completion=True)
        self.assertEqual(sess.get_state()["messages"][-1]["status"], "error")
        sess.retry_last(
            urlopen_fn=lambda req, timeout=45: _FakeHttpResp(
                [b'{"choices":[{"message":{"content":"Recovered!"}}]}'],
                headers={"Content-Type": "application/json"},
            ),
            wait_for_completion=True,
        )
        self.assertEqual(sess.get_state()["messages"][-1]["content"], "Recovered!")

    def test_46_floating_chat_sizes_and_double_click(self) -> None:
        prefs_path = Path(self._tmp.name) / "PhantomShade" / "ai_chat_ui.json"
        for sz, dims in ai_chat.FLOATING_CHAT_SIZES.items():
            saved = ai_chat.save_floating_chat_prefs(sz, path=prefs_path)
            self.assertEqual((saved["width"], saved["height"]), dims)
            loaded = ai_chat.load_floating_chat_prefs(path=prefs_path)
            self.assertEqual(loaded["size"], sz)

        cfg = config_schema.build_defaults()
        cfg["pet"]["doubleClickAction"] = "open_chat"
        srv = StateServer(cfg=cfg)
        pa = api_mod.PetApi(srv, cfg)
        opened: list[str] = []
        pa.on_open_aux_window = lambda wid: (opened.append(wid), object())[1]
        res = json.loads(pa.handle_pet_double_click())
        self.assertEqual(res["action"], "open_chat")
        self.assertTrue(res["ok"])
        self.assertEqual(opened, ["floating_chat"])
        srv.stop()

    def test_47_notes_todos_sqlite_reorder_lww_and_offline_queue(self) -> None:
        db_p = Path(self._tmp.name) / "PhantomShade" / "notes.db"
        with notes_sync.NotesSyncStore(db_path=db_p) as store:
            n1 = store.upsert_note("First note")
            n2 = store.upsert_note("Second note")
            reordered = store.reorder_notes([n1["id"], n2["id"]])
            self.assertEqual([n["id"] for n in reordered], [n1["id"], n2["id"]])
            pinned = store.toggle_pin_note(n2["id"])
            self.assertTrue(pinned["pinned"])

            t1 = store.upsert_todo("Buy milk", priority=1)
            t2 = store.upsert_todo("Ship v0.8.0", priority=2)
            toggled = store.toggle_todo(t1["id"], True)
            self.assertTrue(toggled["done"])
            re_todos = store.reorder_todos([t2["id"], t1["id"]])
            self.assertEqual(re_todos[0]["id"], t2["id"])

            # Offline queue when ws disconnected -> flush on reconnect
            off_ws = _FakeWs(clients=0, auth_clients=0)
            q_res = store.push_or_queue(off_ws, "notes.sync", store.build_notes_sync_payload())
            self.assertTrue(q_res["queued"])
            self.assertEqual(store.pending_queue_count(), 1)

            on_ws = _FakeWs(clients=1, auth_clients=1)
            flushed = store.flush_offline_queue(on_ws)
            self.assertEqual(flushed, 1)
            self.assertEqual(store.pending_queue_count(), 0)
            self.assertEqual(on_ws.broadcasts[0][0], "notes.sync")

            # LWW conflict resolution: older remote update skipped, newer applied
            old_res = store.apply_remote_notes_sync(
                {"notes": [{"id": n1["id"], "content": "Stale", "updatedAt": 1}]}
            )
            self.assertEqual(old_res["skipped"], 1)
            new_res = store.apply_remote_notes_sync(
                {"notes": [{"id": n1["id"], "content": "Remote Updated", "updatedAt": int(time.time() * 1000) + 5000}]}
            )
            self.assertEqual(new_res["applied"], 1)
            self.assertTrue(any(n["content"] == "Remote Updated" for n in store.list_notes()))

            # C6 WsServer handler registration
            ws_srv = WsServer(config_schema.build_defaults())
            notes_sync.register_ws_handlers(ws_srv, store)
            for mtype in ("notes.sync", "todo.sync", "note.push"):
                self.assertIn(mtype, ws_srv.list_handlers())

    def test_48_clipboard_history_otp_guard_and_image_temp_cleanup(self) -> None:
        self.assertEqual(clipboard_history.ClipboardHistoryStore().get_max_items(), 30)
        self.assertEqual(
            clipboard_history.ClipboardHistoryStore(cfg={"clipboard": {"historyMax": 3}}).get_max_items(),
            10,
        )
        cfg = {"clipboard": {"historyMax": 10, "otpGuard": True, "maxChars": 5000}}
        clip = clipboard_history.ClipboardHistoryStore(cfg=cfg, max_items=10)
        try:
            for idx in range(12):
                clip.add_text(f"item-{idx}")
            items = clip.list_items()
            self.assertEqual(len(items), 10)
            self.assertEqual([x["text"] for x in items], [f"item-{i}" for i in range(11, 1, -1)])

            otp_entry = clip.add_text("Your OTP verification code is 492817")
            self.assertTrue(otp_entry["isOtp"])
            ws = _FakeWs()
            blocked = clip.push_item_to_phone(ws, otp_entry["id"], force_otp=False)
            self.assertTrue(blocked["blockedByOtpGuard"])
            self.assertEqual(len(ws.broadcasts), 0)

            forced = clip.push_item_to_phone(ws, otp_entry["id"], force_otp=True)
            self.assertTrue(forced["ok"])
            self.assertEqual(ws.broadcasts[0][0], "clipboard.sync")
            self.assertEqual(ws.broadcasts[1][0], "clipboard.history")

            # Image attachment creates temp file and cleans up on cleanup()
            png_1x1 = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00"
                b"\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            img_item = clip.add_image(raw_bytes=png_1x1, mime_type="image/png", label="snap.png")
            temp_file = clip.get_temp_file_path(img_item["id"])
            self.assertIsNotNone(temp_file)
            self.assertTrue(temp_file.is_file())
            tdir = temp_file.parent
            clip.cleanup()
            self.assertFalse(tdir.exists())
        finally:
            clip.cleanup()

    def test_49_stats_readonly_7day_and_empty_state(self) -> None:
        base = Path(self._tmp.name) / "stats_test"
        st_store = stats_store.StatsStore(
            history_db=base / "history.db",
            audit_path=base / "audit_log.jsonl",
            voice_history_path=base / "voice_history.jsonl",
            state_events_path=base / "state_events.jsonl",
            pomodoro_path=base / "pomodoro_sessions.jsonl",
        )
        empty = st_store.get_7day_stats()
        self.assertFalse(empty["hasData"])
        self.assertEqual(len(empty["days"]), 7)

        srv = StateServer(cfg={"dnd": False}, db_path=base / "history.db")
        srv.push_bubble("🎙 Heard wake word", "success", source="voice")
        srv.stop()

        now_ms = int(time.time() * 1000)
        st_store.record_state_transition("coding", ts_ms=now_ms - 120_000)
        st_store.record_state_transition("building", ts_ms=now_ms - 60_000)
        st_store.record_state_transition("done", ts_ms=now_ms - 10_000)
        st_store.record_pomodoro_session(25, "focus", ts_ms=now_ms - 5_000)

        mstore = macro_engine.MacroStore(history_path=base / "voice_history.jsonl")
        mstore.append_history("asr", "open browser", "builtin", "opened")
        AuditLog(path=base / "audit_log.jsonl").record("voice.command", "allowed", summary="open browser")

        agg = st_store.get_7day_stats(now_ms=now_ms)
        self.assertTrue(agg["hasData"])
        self.assertGreaterEqual(agg["kpi"]["totalWakes7d"], 1)
        self.assertGreaterEqual(agg["kpi"]["focusMinutes7d"], 25)
        self.assertGreater(agg["stateDurations"]["coding"], 0)
        self.assertEqual(agg["topCommands"][0]["command"], "open browser")

    def test_50_extensible_hooks_registry_diff_backup_health_and_phantom_hook(self) -> None:
        home = Path(self._tmp.name) / "hooks_home"
        (home / ".claude").mkdir(parents=True)
        (home / ".claude" / "settings.json").write_text('{"theme":"dark"}', encoding="utf-8")
        (home / ".cursor").mkdir(parents=True)
        (home / ".codeium" / "windsurf").mkdir(parents=True)
        (home / ".pi" / "agent").mkdir(parents=True)

        agents = {a["id"]: a for a in hooks_wizard.detect_agents(home=home, appdata="")}
        for aid in ("opencode", "claude", "cursor", "windsurf", "pi", "antigravity"):
            self.assertIn(aid, agents)
        self.assertTrue(agents["claude"]["detected"])
        self.assertTrue(agents["cursor"]["detected"])
        self.assertTrue(agents["windsurf"]["detected"])
        self.assertTrue(agents["pi"]["detected"])

        prev = hooks_wizard.preview_hook_config("cursor", hook_script="/x/phantom_hook.py", home=home, appdata="")
        self.assertTrue(prev["ok"])
        self.assertTrue(prev["hasChanges"])
        self.assertIn("beforeShellExecution", prev["diff"])

        inst = hooks_wizard.install_hook_config("claude", hook_script="/x/phantom_hook.py", home=home, appdata="")
        self.assertTrue(inst["ok"])
        self.assertTrue(Path(inst["backupFile"]).is_file())
        uninst = hooks_wizard.uninstall_hook_config("claude", home=home, appdata="")
        self.assertTrue(uninst["ok"])
        self.assertNotIn("phantom_hook.py", (home / ".claude" / "settings.json").read_text(encoding="utf-8"))

        # Custom agent entry extensibility
        custom_spec = hooks_wizard.AgentSpec(
            id="custom_ide",
            name="Custom IDE",
            format="settings_hooks",
            resolve_paths=lambda h, _ad: (h / ".custom_ide", h / ".custom_ide" / "hooks.json"),
        )
        hooks_wizard.register_agent(custom_spec)
        try:
            self.assertIn("custom_ide", {a["id"] for a in hooks_wizard.detect_agents(home=home, appdata="")})
        finally:
            hooks_wizard.AGENT_REGISTRY.pop("custom_ide", None)

        # Health check mock
        h_ok = hooks_wizard.check_local_health(
            urlopen_fn=lambda url, timeout=1.0: _FakeHttpResp([b'{"ok":true,"version":"0.7.0"}'])
        )
        self.assertTrue(h_ok["ok"])
        self.assertEqual(h_ok["version"], "0.7.0")

        # phantom_hook.py Cursor/Windsurf mapping + custom blacklist
        spec = importlib.util.spec_from_file_location("phantom_hook_s4", ROOT / "hooks" / "phantom_hook.py")
        hook_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hook_mod)  # type: ignore[union-attr]
        self.assertEqual(
            hook_mod.map_event("beforeShellExecution", {"tool_input": {"command": "pytest"}})[0],
            "building",
        )
        (Path(self._tmp.name) / "PhantomShade").mkdir(parents=True, exist_ok=True)
        (Path(self._tmp.name) / "PhantomShade" / "approval_rules.json").write_text(
            json.dumps({"enabled": True, "blacklist": ["drop database"], "whitelist": []}),
            encoding="utf-8",
        )
        self.assertIn("drop database", hook_mod._custom_high_risk_keywords())

    def test_51_remote_phone_toolbox_and_graceful_pet_state(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg)
        ws = _FakeWs(clients=1, auth_clients=1)
        pa = api_mod.PetApi(srv, cfg, ws=ws)

        r_ring = json.loads(pa.tools_find_my_phone(20))
        self.assertTrue(r_ring["ok"])
        self.assertEqual(ws.broadcasts[-1], ("findmyphone.ring", {"durationSec": 20}))

        r_bad_url = json.loads(pa.tools_push_url_to_phone("javascript:alert(1)"))
        self.assertFalse(r_bad_url["ok"])
        r_good_url = json.loads(pa.tools_push_url_to_phone("https://github.com"))
        self.assertTrue(r_good_url["ok"])
        self.assertEqual(ws.broadcasts[-1], ("url.open", {"url": "https://github.com"}))

        r_rem = json.loads(pa.tools_push_reminder_to_phone("Stretch break!", "info"))
        self.assertTrue(r_rem["ok"])
        self.assertEqual(ws.broadcasts[-1][0], "bubble.notify")

        r_pet = json.loads(pa.tools_toggle_phone_pet(False))
        self.assertTrue(r_pet["ok"])
        self.assertEqual(ws.broadcasts[-1][0], "pet.state")
        self.assertFalse(ws.broadcasts[-1][1]["visible"])

        # Offline graceful handling
        ws.client_count = 0
        ws.authenticated_count = 0
        r_off = json.loads(pa.tools_toggle_phone_pet(True))
        self.assertFalse(r_off["ok"])
        self.assertTrue(r_off["offline"])
        srv.stop()

    def test_52_voice_zero_mic_nonblocking_reload_and_macro_list_v2(self) -> None:
        zero_probe = voice_wake.probe_microphones(lambda: [])
        self.assertEqual(zero_probe["count"], 0)
        self.assertFalse(zero_probe["available"])

        # Fake sounddevice with 0 input devices -> VoiceWakeThread returns REASON_NO_MIC cleanly
        fake_sd = types.ModuleType("sounddevice")
        fake_sd.query_devices = lambda: [{"name": "Speakers", "max_input_channels": 0}]
        fake_sherpa = types.ModuleType("sherpa_onnx")
        old_sd = sys.modules.get("sounddevice")
        old_sh = sys.modules.get("sherpa_onnx")
        sys.modules["sounddevice"] = fake_sd
        sys.modules["sherpa_onnx"] = fake_sherpa
        try:
            vc = voice_wake.VoiceController({"voice": {"enabled": True}}, on_keyword=lambda k: None)
            ok, reason, _msg = vc.start()
            self.assertFalse(ok)
            self.assertEqual(reason, voice_wake.REASON_NO_MIC)
        finally:
            if old_sd is None:
                sys.modules.pop("sounddevice", None)
            else:
                sys.modules["sounddevice"] = old_sd
            if old_sh is None:
                sys.modules.pop("sherpa_onnx", None)
            else:
                sys.modules["sherpa_onnx"] = old_sh

        # Non-blocking restart_async + coalescing
        calls: list[float] = []
        done_ev = threading.Event()
        vc2 = voice_wake.VoiceController({}, on_keyword=lambda k: None)

        def slow_restart():
            time.sleep(0.05)
            calls.append(time.monotonic())
            return True, "ok", "reloaded"

        t0 = time.monotonic()
        started = vc2.restart_async(on_done=lambda *_a: done_ev.set(), restart_fn=slow_restart)
        elapsed = time.monotonic() - t0
        self.assertTrue(started)
        self.assertLess(elapsed, 0.04, "restart_async must return immediately without blocking UI")
        # Rapid second trigger coalesces
        vc2.restart_async(restart_fn=slow_restart)
        self.assertTrue(done_ev.wait(timeout=2.0))
        self.assertEqual(len(calls), 2)

        # C6 macro.list payload & WS handler
        macros = [{"id": "m1", "label": "Open Docs", "triggers": ["docs"], "action": {"type": "open_url", "url": "https://example.com"}}]
        v2 = macro_engine.build_macro_list_v2_payload(macros, updated_at=12345)
        self.assertEqual(v2["updatedAt"], 12345)
        self.assertEqual(v2["macros"][0]["id"], "m1")

        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg)
        ws = _FakeWs()
        pa = api_mod.PetApi(srv, cfg, ws=ws)
        self.assertIn("macro.list", ws._handlers)
        save_res = json.loads(pa.macro_save_and_sync(json.dumps(macros)))
        self.assertTrue(save_res["ok"])
        srv.stop()

    def test_53_palette_providers_grouping_and_fuzzy_search(self) -> None:
        palette_js = ROOT / "ui" / "palette.js"
        providers_js = ROOT / "ui" / "palette_providers.js"
        out = _run_node(
            f"""
const assert = require("assert");
const pal = require({json.dumps(str(palette_js))});
const prov = require({json.dumps(str(providers_js))});

const mockBridge = {{
  safeBridgeJson: async (m) => {{
    if (m === "get_config_schema") return {{ fields: {{ "ui.theme": {{ description: "Color theme mode" }} }} }};
    if (m === "list_skins") return [{{ id: "neko", name: "Neko Ghost", active: true }}];
    if (m === "notes_list_all") return {{ notes: [{{ id: "n1", content: "Buy coffee beans", pinned: true }}] }};
    if (m === "todos_list_all") return {{ todos: [{{ id: "t1", title: "Review PR #11", done: false }}] }};
    if (m === "notif_query") return {{ items: [{{ id: 1, source: "agent-hook", level: "info", text: "Tests passed" }}] }};
    return [];
  }},
  safeBridgeCall: async () => true,
}};

(async () => {{
  const reg = pal.createProviderRegistry();
  prov.installProviders(reg);
  const items = await reg.collectItems({{ bridge: mockBridge, tr: (k, fb) => fb || k }});
  assert(items.some(i => i.kind === "setting" && i.settingPath === "ui.theme"));
  assert(items.some(i => i.kind === "skin" && i.skinId === "neko"));
  assert(items.some(i => i.kind === "note" && i.label.includes("coffee")));
  assert(items.some(i => i.kind === "todo" && i.label.includes("Review PR")));
  assert(items.some(i => i.kind === "notification" && i.label.includes("Tests passed")));
  assert(items.some(i => i.kind === "page" && i.pageId === "assistant"));

  const hits = pal.filterPaletteItems(items, "neko");
  assert.strictEqual(hits[0].id, "skin:neko");
  const groups = prov.groupPaletteItems(items);
  assert(groups.length >= 4);
  console.log("PALETTE_OK");
}})().catch((e) => {{ console.error(e); process.exit(1); }});
"""
        )
        self.assertEqual(out, "PALETTE_OK")

        # Verify PetApi.open_palette wrapper injects palette_providers.js when palette_window exists
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg)
        pa = api_mod.PetApi(srv, cfg)
        self.assertFalse(pa.open_palette())  # no callback wired -> safe False, no side effects
        injected: list[str] = []

        class _DummyPaletteWin:
            def evaluate_js(self, js: str) -> None:
                injected.append(js)

        pa.palette_window = _DummyPaletteWin()
        pa.on_open_palette = lambda: True
        self.assertTrue(pa.open_palette())
        self.assertEqual(len(injected), 1)
        self.assertIn("palette_providers.js", injected[0])
        srv.stop()

    def test_54_100_notif_center_readonly_3d_filter_batch_delete_and_exports(self) -> None:
        db_path = Path(self._tmp.name) / "PhantomShade" / "history.db"
        srv = StateServer(cfg={"dnd": False}, db_path=db_path)
        srv._store.add_or_touch("Build succeeded", level="success", source="agent-hook", now=1_700_000_000.0)  # 2023-11-14
        srv._store.add_or_touch("Build failed error", level="error", source="agent-hook", now=1_735_689_600.0)  # 2025-01-01
        srv._store.add_or_touch("Phone battery low", level="warn", source="phone", now=1_735_776_000.0)  # 2025-01-02
        srv.stop()

        nc = notif_center.NotifCenter(db_path=db_path)
        # 3D filter: dateFrom/dateTo + source + level
        res = nc.query_notifications(
            date_from="2025-01-01",
            date_to="2025-01-02",
            source="agent-hook",
            level="error",
            query="failed",
        )
        self.assertEqual(res["filtered"], 1)
        self.assertEqual(res["items"][0]["text"], "Build failed error")

        # Export CSV with UTF-8 BOM + JSON
        exp_dir = Path(self._tmp.name) / "exports"
        csv_p = Path(nc.export_notifications(fmt="csv", export_dir=exp_dir))
        raw_bytes = csv_p.read_bytes()
        self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"), "CSV must start with UTF-8 BOM for Excel")
        json_p = Path(nc.export_notifications(fmt="json", export_dir=exp_dir))
        self.assertEqual(len(json.loads(json_p.read_text(encoding="utf-8"))), 3)

        # Batch delete & prune older
        all_rows = nc.query_notifications(limit=50)["items"]
        self.assertEqual(nc.delete_notifications_batch([all_rows[0]["id"]]), 1)
        pruned = nc.prune_older_than_days(30, now_ms=1_735_800_000_000)
        self.assertEqual(pruned, 1)  # removes 2023 entry
        self.assertEqual(nc.query_notifications()["total"], 1)

    def test_55_approval_rules_blacklist_whitelist_session_and_interception(self) -> None:
        base = Path(self._tmp.name) / "PhantomShade"
        audit = AuditLog(path=base / "audit_log.jsonl")
        eng = notif_center.ApprovalRuleEngine(
            rules_path=base / "approval_rules.json",
            history_path=base / "approval_history.jsonl",
            audit_log=audit,
        )
        eng.save_rules({"enabled": True, "blacklist": ["rm -rf", "re:format\\s+c:"], "whitelist": ["pytest", "git status"]})

        # Blacklist auto-deny (beats whitelist!)
        ev_bl = eng.evaluate("run_command", "pytest && rm -rf /tmp/x")
        self.assertTrue(ev_bl["auto"])
        self.assertEqual(ev_bl["decision"], "deny")
        self.assertEqual(ev_bl["ruleType"], "blacklist")

        # Whitelist auto-allow
        ev_wl = eng.evaluate("run_command", "pytest desktop-win/tests")
        self.assertTrue(ev_wl["auto"])
        self.assertEqual(ev_wl["decision"], "allow")
        self.assertEqual(ev_wl["ruleType"], "whitelist")

        # Session allowlist -> works in current session, gone on new instance
        eng.allow_for_session("write_file")
        ev_sess = eng.evaluate("write_file", "main.py")
        self.assertTrue(ev_sess["auto"])
        self.assertEqual(ev_sess["ruleType"], "session")

        eng_restarted = notif_center.ApprovalRuleEngine(
            rules_path=base / "approval_rules.json",
            history_path=base / "approval_history.jsonl",
            audit_log=audit,
        )
        self.assertEqual(eng_restarted.evaluate("write_file", "main.py")["decision"], "ask")

        # PetApi + StateServer.push_approval interception
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg)
        ws = _FakeWs()
        pa = api_mod.PetApi(srv, cfg, ws=ws)
        pa._approval_engine = eng

        srv.approvals.create("req-bl")
        srv.push_approval({"requestId": "req-bl", "toolName": "run_command", "summary": "rm -rf build"})
        self.assertEqual(srv.approvals.wait("req-bl", 0.5), "deny")
        self.assertTrue(any(a["result"] == "rejected" for a in audit.query()))

        # Interactive request pushes C6 approval.push + resolves via session button
        srv.approvals.create("req-ask")
        srv.push_approval({"requestId": "req-ask", "toolName": "custom_tool", "summary": "do something"})
        self.assertTrue(any(mt == "approval.push" for mt, _ in ws.broadcasts))
        pa.resolve_approval_with_session("req-ask", "allow", True)
        self.assertEqual(srv.approvals.wait("req-ask", 0.5), "allow")
        self.assertIn("custom_tool", eng.list_session_allowed())
        srv.stop()

    def test_56_autostart_silent_resident_mode(self) -> None:
        cmd_norm = tools_api.build_autostart_command(True, r"C:\App\PhantomShade.exe", silent=False)
        cmd_silent = tools_api.build_autostart_command(True, r"C:\App\PhantomShade.exe", silent=True)
        self.assertNotIn("--resident", cmd_norm)
        self.assertTrue(cmd_silent.endswith(" --resident"))

        written_reg: list[tuple[str, str]] = []

        class _FakeKey:
            def __enter__(self):
                return self

            def __exit__(self, *_exc):
                return False

        class _FakeWinReg:
            HKEY_CURRENT_USER = 1
            KEY_SET_VALUE = 2
            REG_SZ = 1

            def OpenKey(self, *_a):
                return _FakeKey()

            def SetValueEx(self, _k, name, _res, _tp, val):
                written_reg.append((name, val))

        prefs_p = Path(self._tmp.name) / "PhantomShade" / "autostart_prefs.json"
        res = tools_api.apply_autostart_mode(
            True,
            True,
            frozen=True,
            exe_path=r"C:\App\PhantomShade.exe",
            winreg_mod=_FakeWinReg(),
            set_autostart_fn=lambda *_a, **_kw: True,
            prefs_path=prefs_p,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "silent")
        self.assertEqual(written_reg[0][0], "PhantomShade")
        self.assertIn("--resident", written_reg[0][1])

    def test_57_update_center_offline_channel_and_markdown_xss(self) -> None:
        orig_fetch = updater_mod._fetch
        updater_mod.clear_cache()
        try:
            updater_mod._fetch = lambda url: (_ for _ in ()).throw(OSError("offline"))
            cfg = config_schema.build_defaults()
            srv = StateServer(cfg=cfg)
            pa = api_mod.PetApi(srv, cfg)
            chk = json.loads(pa.update_center_check("beta"))
            self.assertFalse(chk["ok"])
            self.assertTrue(chk["offline"])
            self.assertEqual(chk["channel"], "beta")
            srv.stop()
        finally:
            updater_mod._fetch = orig_fetch
            updater_mod.clear_cache()

    def test_frontend_xss_antiblank_svg_and_50x_unmount_stress(self) -> None:
        pages_dir = ROOT / "ui" / "pages"
        palette_path = ROOT / "ui" / "palette_providers.js"
        out = _run_node(
            f"""
const assert = require("assert");
const assistantDef = require({json.dumps(str(pages_dir / "assistant.js"))});
const notesDef = require({json.dumps(str(pages_dir / "notes.js"))});
const statsDef = require({json.dumps(str(pages_dir / "stats.js"))});
const toolsDef = require({json.dumps(str(pages_dir / "tools.js"))});
const voiceDef = require({json.dumps(str(pages_dir / "voice-macros.js"))});
const paletteProviders = require({json.dumps(str(palette_path))});

// 1. XSS safety & syntax highlighter integrity on assistant.js & tools.js markdown renderers
const xssPayload = "# Heading\\n<script>alert(1)</script>\\n<img src=x onerror=alert(2)>\\n[bad](javascript:alert(3))\\n[ok](https://github.com/a/b)\\n```js\\nconst x = '<svg onload=alert(4)>';\\n```";
const chatHtml = assistantDef.renderChatMarkdown(xssPayload, "Copy");
const rawEventAttrRe = /<[a-z0-9-]+(?:\\s+(?!on[a-z]+\\b)[a-z0-9-]+(?:=(?:"[^"]*"|'[^']*'|[^\\s>]*))?)*\\s+on[a-z]+\\s*=/i;
assert(!chatHtml.includes("<script"), "raw script tag leaked in assistant.js");
assert(!chatHtml.includes("<img"), "raw img tag leaked in assistant.js");
assert(!chatHtml.includes("<svg"), "raw svg tag leaked in assistant.js");
assert(!/href\\s*=\\s*["']\\s*javascript:/i.test(chatHtml), "javascript: href leaked in assistant.js");
assert(!rawEventAttrRe.test(chatHtml), "inline event handler leaked in assistant.js");
assert(rawEventAttrRe.test('<img src=x onerror=alert(1)>'), "self-check failed");
assert(!chatHtml.includes("<span <span"), "nested span corruption in highlightCodeBlock");
assert(!chatHtml.includes("&#<span"), "entity corruption in highlightCodeBlock");
assert(chatHtml.includes("&lt;script&gt;"), "escaped script missing");
assert(chatHtml.includes("&lt;img "), "escaped img missing");
assert(chatHtml.includes('href="https://github.com/a/b"'), "https link missing");

const updHtml = toolsDef.renderReleaseMarkdown(xssPayload);
assert(!updHtml.includes("<script"), "raw script tag leaked in tools.js");
assert(!updHtml.includes("<img"), "raw img tag leaked in tools.js");
assert(!updHtml.includes("<svg"), "raw svg tag leaked in tools.js");
assert(!/href\\s*=\\s*["']\\s*javascript:/i.test(updHtml), "javascript: href leaked in tools.js");
assert(!rawEventAttrRe.test(updHtml), "inline event handler leaked in tools.js");

// 1b. Palette providers idempotent registration & grouping (#53)
const registeredProviders = [];
const fakePalette = {{ registerProvider: (fn) => {{ registeredProviders.push(fn); return fn; }} }};
paletteProviders.installProviders(fakePalette);
paletteProviders.installProviders(fakePalette);
assert.strictEqual(registeredProviders.length, 5, "expected 5 idempotent palette providers");
const grouped = paletteProviders.groupPaletteItems([
  {{ id: "a", group: "Settings", label: "x" }},
  {{ id: "b", group: "Notes", label: "y" }},
  {{ id: "c", group: "Settings", label: "z" }},
]);
assert.strictEqual(grouped.length, 2);
assert.strictEqual(grouped[0].items.length, 2);

// 2. Stats pure SVG rendering + empty state illustration
assert(statsDef.renderEmptyStateSvg().includes("<svg"));
assert(statsDef.renderDailyBarSvg([{{ label: "12/01", voiceWakes: 3, notifications: 5 }}], (k, fb) => fb).includes("<rect"));
assert(statsDef.renderStateDonutSvg({{ coding: 120, building: 40 }}, (k, fb) => fb).includes("<circle"));
assert(statsDef.renderPomodoroSvg([{{ label: "12/01", pomodoroMinutes: 25 }}, {{ label: "12/02", pomodoroMinutes: 50 }}]).includes("<polyline"));

// 3. Reorder pure helper
assert.deepStrictEqual(notesDef.reorderIdList(["a", "b", "c"], "c", "a"), ["c", "a", "b"]);

// 4. Minimal DOM stub + 50x mount/unmount zero-leak stress test across ALL 6 pages
function makeStubEl() {{
  return {{
    innerHTML: "", textContent: "", value: "", checked: false, disabled: false,
    className: "", style: {{}},
    classList: {{ toggle() {{}}, add() {{}}, remove() {{}} }},
    append() {{}}, appendChild() {{}}, addEventListener() {{}}, removeEventListener() {{}},
    setAttribute() {{}}, getAttribute() {{ return ""; }},
    querySelector() {{ return makeStubEl(); }},
    querySelectorAll() {{ return []; }},
  }};
}}
global.document = {{
  hidden: false,
  createElement: () => makeStubEl(),
  getElementById: () => makeStubEl(),
  querySelectorAll: () => [],
  addEventListener() {{}},
  removeEventListener() {{}},
}};

const activeTimers = new Set();
let tid = 1;
const origSI = global.setInterval;
const origCI = global.clearInterval;
global.setInterval = () => {{ const id = tid++; activeTimers.add(id); return id; }};
global.clearInterval = (id) => {{ activeTimers.delete(id); }};

const ctx = {{
  getState: () => ({{ stats: {{ dnd: false }}, extWindows: [] }}),
  refreshState: async () => ({{}}),
  t: (_k, fb) => fb || "",
  safeCall: async () => true,
  safeJson: async (m) => {{
    if (m === "chat_get_state") return {{ configured: false, streaming: false, config: {{}}, messages: [] }};
    if (m === "stats_get_7day") return {{ hasData: false, days: [], kpi: {{}} }};
    if (m === "voice_probe_hardware") return {{ micCount: 0, noMic: true, devices: [] }};
    if (m === "voice_get_settings") return {{ voiceRunning: false, asr: {{ installed: false }} }};
    if (m === "voice_get_keywords") return {{ entries: [] }};
    if (m === "notif_query") return {{ items: [], total: 0, filtered: 0 }};
    if (m === "hooks_health_check") return {{ ok: true, latencyMs: 1, version: "0.7.0" }};
    return [];
  }},
  toast: () => {{}},
  renderSkeleton: () => {{}},
  renderError: () => {{}},
}};

const allPages = [assistantDef, notesDef, statsDef, toolsDef, toolsDef.notificationsPage, voiceDef];
for (let i = 0; i < 50; i++) {{
  for (const pg of allPages) {{
    const html = pg.render(ctx);
    assert(typeof html === "string" && html.length > 50, pg.id + " empty render");
    const unmount = pg.mount(makeStubEl(), ctx);
    if (typeof unmount === "function") unmount();
  }}
}}
assert.strictEqual(activeTimers.size, 0, "leaked intervals: " + activeTimers.size);
global.setInterval = origSI;
global.clearInterval = origCI;
console.log("UI_STRESS_OK");
"""
        )
        self.assertEqual(out, "UI_STRESS_OK")

    def test_shell4_6_locales_100_percent_parity(self) -> None:
        loc_dir = ROOT / "ui" / "locales"
        for ns in assistant_api.SHELL4_NAMESPACES:
            en_p = loc_dir / f"{ns}.en.json"
            zh_p = loc_dir / f"{ns}.zh-TW.json"
            self.assertTrue(en_p.is_file(), f"missing {en_p}")
            self.assertTrue(zh_p.is_file(), f"missing {zh_p}")
            en_d = json.loads(en_p.read_text(encoding="utf-8"))
            zh_d = json.loads(zh_p.read_text(encoding="utf-8"))
            self.assertEqual(set(en_d.keys()), set(zh_d.keys()), f"key mismatch in {ns}")
            self.assertGreater(len(en_d), 0)
            for k, v in en_d.items():
                self.assertTrue(str(v).strip(), f"empty en value for {k}")
                self.assertTrue(str(zh_d[k]).strip(), f"empty zh-TW value for {k}")

        cfg = config_schema.build_defaults()
        srv = StateServer(cfg=cfg)
        pa = api_mod.PetApi(srv, cfg)
        bundle = json.loads(pa.get_i18n_bundle("zh-TW"))
        self.assertIn("chat.page_title", bundle)
        self.assertIn("notes.page_title", bundle)
        self.assertIn("stats.page_title", bundle)
        self.assertIn("tools.phone_box_title", bundle)
        self.assertIn("voice.no_mic_title", bundle)
        self.assertIn("macro.saved_synced", bundle)
        srv.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
