"""Shell 3 comprehensive pure-logic tests for PhantomShade v0.8.0 (#31–#44, #105).

Zero side effects:
- Stubs webbrowser.open and os.startfile
- Uses tempfile.TemporaryDirectory with isolated LOCALAPPDATA
- Uses stubbed registry/App Paths, Start Menu .lnk trees, WASAPI loopback RMS, and TTS speakers
"""
from __future__ import annotations

import base64
import io
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import time
import types
import unittest
import unittest.mock
import webbrowser
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

DESKTOP_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = DESKTOP_ROOT.parent
sys.path.insert(0, str(DESKTOP_ROOT))

# Stub real OS side effects before importing application modules
_OPENED_URLS: list[str] = []
webbrowser.open = lambda url, *a, **kw: (_OPENED_URLS.append(str(url)), True)[1]  # type: ignore[assignment]
if hasattr(os, "startfile"):
    os.startfile = lambda *a, **kw: None  # type: ignore[assignment]

from phantomshade import (  # noqa: E402
    api as api_mod,
    commands as commands_mod,
    config_schema,
    pet_behavior,
    pet_win32_ext,
    pet_windows,
    skin_engine,
    tts_engine,
)
from phantomshade.state_server import StateServer  # noqa: E402


def _make_png_bytes(width: int = 32, height: int = 32, *, apng: bool = False) -> bytes:
    """Create tiny valid PNG (or APNG with acTL chunk) via stdlib zlib/struct."""
    rows = []
    for _y in range(height):
        rows.append(b"\x00" + (b"\x80\x5a\xf0\xff" * width))
    raw = zlib.compress(b"".join(rows), level=6)

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
    actl = _chunk(b"acTL", struct.pack(">II", 2, 0)) if apng else b""
    idat = _chunk(b"IDAT", raw)
    iend = _chunk(b"IEND", b"")
    return b"\x89PNG\r\n\x1a\n" + ihdr + actl + idat + iend


def _make_gif_bytes(frames: int = 2) -> bytes:
    from PIL import Image

    imgs = [
        Image.new("RGBA", (24, 24), (100 + i * 40, 140, 240, 255))
        for i in range(max(1, frames))
    ]
    buf = io.BytesIO()
    if len(imgs) > 1:
        imgs[0].save(buf, format="GIF", save_all=True, append_images=imgs[1:], duration=100, loop=0)
    else:
        imgs[0].save(buf, format="GIF")
    return buf.getvalue()


def _make_webp_bytes() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (24, 24), (56, 189, 248, 255)).save(buf, format="WEBP")
    return buf.getvalue()


class _FakeWindow:
    def __init__(self, width: int = 260, height: int = 340, x: int = 120, y: int = 120) -> None:
        self.width = width
        self.height = height
        self.x = x
        self.y = y
        self.shown = True
        self.js_calls: list[str] = []
        self.events = types.SimpleNamespace(closed=None, shown=None)

    def show(self) -> None:
        self.shown = True

    def hide(self) -> None:
        self.shown = False

    def destroy(self) -> None:
        self.shown = False

    def evaluate_js(self, script: str) -> None:
        self.js_calls.append(script)


class TestBuiltinSkinsAndLibrary(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_s3_skins_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_31_four_builtin_animated_svg_packs_and_size_budget(self) -> None:
        skins_root = DESKTOP_ROOT / "assets" / "skins"
        self.assertTrue((skins_root / "manifest.json").is_file())
        manifest_idx = json.loads((skins_root / "manifest.json").read_text(encoding="utf-8"))
        expected_ids = ("phantom-ghost", "pixel-cat", "cyber-orb", "light-spirit")
        self.assertEqual([p["id"] for p in manifest_idx["packs"]], list(expected_ids))

        total_bytes = 0
        for pid in expected_ids:
            pdir = skins_root / pid
            self.assertTrue((pdir / "skin.json").is_file())
            pack_bytes = sum(f.stat().st_size for f in pdir.rglob("*") if f.is_file())
            self.assertLessEqual(pack_bytes, 2 * 1024 * 1024, f"{pid} exceeds 2 MB")
            total_bytes += pack_bytes

            raw = json.loads((pdir / "skin.json").read_text(encoding="utf-8"))
            norm = skin_engine.validate_skin_manifest(raw, pack_dir=pdir)
            for req_st in ("idle", "thinking", "coding", "building", "error", "sleeping"):
                self.assertIn(req_st, norm["states"])
                self.assertEqual(norm["states"][req_st]["declaredType"], "svg")
                svg_path = pdir / norm["states"][req_st]["src"]
                svg_txt = svg_path.read_text(encoding="utf-8")
                ET.fromstring(svg_txt)
                self.assertTrue("@keyframes" in svg_txt or "<animate" in svg_txt)
            idle_svg = (pdir / "idle.svg").read_text(encoding="utf-8")
            self.assertIn('data-gaze="pupil"', idle_svg)

        self.assertLessEqual(total_bytes, 6 * 1024 * 1024)

        eng = skin_engine.SkinEngine()
        ids = {s["id"] for s in eng.list_skins()}
        self.assertTrue({"default", *expected_ids}.issubset(ids))

    def test_32_gallery_filter_search_favorites_disable_and_delete(self) -> None:
        eng = skin_engine.SkinEngine(skins_dir=Path(self._tmp.name) / "skins", include_bundled=True)
        built_list = eng.list_skins(category="builtin")
        self.assertGreaterEqual(len(built_list), 5)
        self.assertEqual(eng.list_skins(category="custom"), [])

        # Bilingual search
        self.assertTrue(any(s["id"] == "pixel-cat" for s in eng.list_skins(query="像素小貓")))
        self.assertTrue(any(s["id"] == "cyber-orb" for s in eng.list_skins(tag="sci-fi")))

        # Favorites & default & rename/tags
        self.assertTrue(eng.toggle_favorite("pixel-cat"))
        favs = eng.list_skins(category="favorites")
        self.assertEqual([s["id"] for s in favs], ["pixel-cat"])
        self.assertFalse(eng.toggle_favorite("pixel-cat"))
        self.assertEqual(eng.list_skins(category="favorites"), [])

        eng.set_default_skin("cyber-orb")
        self.assertEqual(eng.get_active_skin_id(), "cyber-orb")
        eng.update_skin_meta("cyber-orb", name="Mega Orb", tags=["mecha", "fav"])
        self.assertEqual(eng.get_skin("cyber-orb")["name"], "Mega Orb")

        # Built-in pack cannot be deleted, only disabled
        with self.assertRaises(skin_engine.SkinValidationError):
            eng.delete_skin("phantom-ghost")
        eng.set_disabled("cyber-orb", True)
        self.assertEqual(eng.get_active_skin_id(), "default")
        self.assertFalse(any(s["id"] == "cyber-orb" for s in eng.list_skins(include_disabled=False)))
        eng.set_disabled("cyber-orb", False)

        # Custom skin can be created and deleted
        custom_zip = Path(self._tmp.name) / "custom.zip"
        import zipfile

        with zipfile.ZipFile(custom_zip, "w") as zf:
            zf.writestr("skin.json", json.dumps({
                "name": "My Custom Blob",
                "author": "Tester",
                "version": "1.0.0",
                "states": {"idle": {"type": "image", "src": "idle.png"}},
            }))
            zf.writestr("idle.png", _make_png_bytes(32, 32))
        imp = eng.import_zip(custom_zip)
        self.assertEqual(len(eng.list_skins(category="custom")), 1)
        self.assertTrue(eng.delete_skin(imp["id"]))
        self.assertEqual(len(eng.list_skins(category="custom")), 0)

    def test_33_inspect_image_formats_and_corrupt_rejection(self) -> None:
        png_res = skin_engine.inspect_image_asset(_make_png_bytes(32, 32), "idle.png")
        self.assertTrue(png_res["ok"])
        self.assertEqual(png_res["format"], "png")

        apng_res = skin_engine.inspect_image_asset(_make_png_bytes(32, 32, apng=True), "anim.apng")
        self.assertTrue(apng_res["ok"])
        self.assertTrue(apng_res["animated"])

        gif_res = skin_engine.inspect_image_asset(_make_gif_bytes(3), "think.gif")
        self.assertTrue(gif_res["ok"])
        self.assertTrue(gif_res["animated"])
        self.assertGreaterEqual(gif_res["frames"], 2)

        webp_res = skin_engine.inspect_image_asset(_make_webp_bytes(), "idle.webp")
        self.assertTrue(webp_res["ok"])
        self.assertEqual(webp_res["format"], "webp")

        sheet_res = skin_engine.inspect_image_asset(_make_png_bytes(192, 48), "strip.png")
        self.assertTrue(sheet_res["ok"])
        self.assertTrue(sheet_res["suggestSpritesheet"])
        self.assertEqual(sheet_res["suggestedFrames"], 4)

        # Reject corrupt GIF, non-image text, and XSS SVG
        bad_gif = skin_engine.inspect_image_asset(b"GIF89aCORRUPT_TRUNCATED", "broken.gif")
        self.assertFalse(bad_gif["ok"])
        bad_txt = skin_engine.inspect_image_asset(b"hello world not an image", "fake.png")
        self.assertFalse(bad_txt["ok"])
        bad_svg = skin_engine.inspect_image_asset(b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "evil.svg")
        self.assertFalse(bad_svg["ok"])

        # Round-trip custom skin builder
        eng = skin_engine.SkinEngine(skins_dir=Path(self._tmp.name) / "skins", include_bundled=True)
        built = eng.create_skin_from_assets(
            name="Neon Fox",
            state_assets={
                "idle": {
                    "type": "image",
                    "filename": "idle.webp",
                    "dataBase64": base64.b64encode(_make_webp_bytes()).decode("ascii"),
                },
                "coding": {
                    "type": "spritesheet",
                    "filename": "strip.png",
                    "dataBase64": base64.b64encode(_make_png_bytes(192, 48)).decode("ascii"),
                    "frameW": 48,
                    "frameH": 48,
                    "frames": 4,
                    "fps": 12,
                },
            },
            tags=["fox", "neon"],
        )
        self.assertEqual(built["name"], "Neon Fox")
        self.assertEqual(built["states"]["coding"]["type"], "spritesheet")

    def test_34_reaction_mapping_sound_silence_and_reset(self) -> None:
        eng = skin_engine.SkinEngine(skins_dir=Path(self._tmp.name) / "skins", include_bundled=True)
        defaults = eng.get_reaction_map("phantom-ghost")
        self.assertEqual(defaults["PreToolUse"]["state"], "coding")
        self.assertEqual(defaults["Building"]["state"], "building")
        self.assertEqual(defaults["Error"]["state"], "error")
        self.assertEqual(defaults["Success"]["state"], "done")

        eng.set_reaction_map(
            "phantom-ghost",
            {
                "PreToolUse": {"state": "thinking", "sound": "sounds/missing.wav"},
                "Building": {"state": "building", "sound": ""},
                "Error": {"state": "sleeping", "sound": ""},
                "Success": {"state": "petting", "sound": ""},
            },
        )
        resolved = eng.resolve_agent_reaction("PreToolUse", "phantom-ghost")
        self.assertEqual(resolved["state"], "thinking")
        self.assertIsNone(resolved["soundUrl"])  # missing sound silently skipped

        restored = eng.reset_reaction_map("phantom-ghost")
        self.assertEqual(restored["PreToolUse"]["state"], "coding")
        self.assertEqual(restored["Error"]["state"], "error")

    def test_39_persona_quotes_and_42_tts_profile_sync(self) -> None:
        spoken: list[tuple[str, float, str, dict]] = []
        tts = tts_engine.TtsEngine(
            cfg={"dnd": False},
            voice_cfg={"ttsEnabled": True, "ttsVolume": 0.8, "ttsOnCommandDone": True},
            has_winrt=lambda: False,
            has_pyttsx3=lambda: True,
            profile_speaker_fn=lambda txt, vol, bk, prof: spoken.append((txt, vol, bk, prof)),
        )
        eng = skin_engine.SkinEngine(
            skins_dir=Path(self._tmp.name) / "skins",
            include_bundled=True,
            tts_engine=tts,
        )

        # Verify all 4 built-in packs have 4+ categories and >= 3 bilingual quotes each
        for pid in ("phantom-ghost", "pixel-cat", "cyber-orb", "light-spirit"):
            pq = eng.get_persona_quotes(pid)
            for cat in ("morning", "coding", "error", "idle"):
                self.assertGreaterEqual(len(pq[cat]["zh-TW"]), 3)
                self.assertGreaterEqual(len(pq[cat]["en"]), 3)

        eng.add_persona_quote("pixel-cat", "morning", "早安特製小魚乾！", locale="zh-TW")
        quotes_before = eng.get_persona_quotes("pixel-cat")["morning"]["zh-TW"]
        self.assertIn("早安特製小魚乾！", quotes_before)
        eng.remove_persona_quote("pixel-cat", "morning", len(quotes_before) - 1, locale="zh-TW")
        self.assertNotIn("早安特製小魚乾！", eng.get_persona_quotes("pixel-cat")["morning"]["zh-TW"])

        disp = pet_behavior.PersonaQuoteDispatcher(eng, rng=random.Random(42))
        q1 = disp.pick("coding", pack_id="cyber-orb", locale="en")
        q2 = disp.pick("coding", pack_id="cyber-orb", locale="en")
        self.assertNotEqual(q1, q2)

        # #42 TTS voice profile switching & fallback
        eng.set_active_skin("cyber-orb")
        self.assertLess(tts.get_profile()["pitch"], 1.0)
        tts.speak("Telemetry ready")
        self.assertEqual(spoken[-1][3]["pitch"], tts.get_profile()["pitch"])

        eng.set_active_skin("default")
        self.assertEqual(tts.get_profile(), tts_engine.DEFAULT_TTS_PROFILE)

    def test_44_export_blank_template_reimports_cleanly(self) -> None:
        out_root = Path(self._tmp.name) / "exported"
        res = skin_engine.export_skin_template(out_root, pack_name="Template Demo")
        self.assertTrue(res["ok"])
        tpl_dir = Path(res["path"])
        self.assertTrue((tpl_dir / "skin.json").is_file())
        self.assertTrue((tpl_dir / "sample_sprite.png").is_file())
        self.assertTrue((tpl_dir / "idle.svg").is_file())
        self.assertTrue((tpl_dir / "README_TEMPLATE.txt").is_file())

        eng = skin_engine.SkinEngine(skins_dir=Path(self._tmp.name) / "skins", include_bundled=True)
        imported = eng.import_folder(tpl_dir)
        self.assertEqual(imported["name"], "Template Demo")
        self.assertEqual(imported["states"]["listening"]["type"], "spritesheet")


class TestInteractionsMultiPetHealthAndProbe(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_s3_beh_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_35_gaze_proximity_shake_particles_and_43_effects(self) -> None:
        rect = (500, 300, 260, 340)
        far_left = pet_behavior.compute_cursor_gaze((-2000, 400), rect, max_angle_deg=12.0)
        far_right = pet_behavior.compute_cursor_gaze((4000, 400), rect, max_angle_deg=12.0)
        self.assertEqual(far_left["angleDeg"], -12.0)
        self.assertEqual(far_right["angleDeg"], 12.0)

        avoid = pet_behavior.compute_proximity_behavior(
            (610, 520), rect, mode="avoid", threshold_px=120, work_area=(0, 0, 1920, 1040)
        )
        self.assertEqual(avoid["action"], "avoid")
        wave = pet_behavior.compute_proximity_behavior((610, 520), rect, mode="wave", threshold_px=120)
        self.assertEqual(wave["action"], "wave")

        shaken = pet_behavior.detect_shake_gesture(
            [
                {"x": 100, "y": 100, "t": 100},
                {"x": 180, "y": 100, "t": 200},
                {"x": 100, "y": 105, "t": 300},
                {"x": 190, "y": 100, "t": 400},
                {"x": 110, "y": 100, "t": 500},
            ],
            now_ms=550,
        )
        self.assertTrue(shaken)

        hook_eng = pet_behavior.InteractionHookEngine()
        for _ in range(10):
            hook_eng.spawn_particles(5)
        self.assertLessEqual(hook_eng.snapshot()["activeParticles"], 20)
        self.assertEqual(hook_eng.clear_particles(), 0)

        # #43 effects defaults & sanitize
        eff_default = pet_behavior.sanitize_effects_config(None)
        self.assertEqual(eff_default, {"particles": True, "glowIntensity": "medium", "dropShadow": True})
        eff_upd = pet_behavior.sanitize_effects_config({"particles": False, "glowIntensity": "high", "dropShadow": False})
        self.assertEqual(eff_upd, {"particles": False, "glowIntensity": "high", "dropShadow": False})

    def test_36_multipet_slots_dpi_and_companion_roam(self) -> None:
        created: list[tuple[str, str]] = []

        def fake_factory(title, url="", **kw):
            created.append((title, url))
            return _FakeWindow(x=kw.get("x", 120), y=kw.get("y", 120))

        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)
        mgr = pet_windows.PetWindowManager(
            cfg=cfg, api=pa, ui_url="file:///pet.html", server=srv, window_factory=fake_factory
        )
        try:
            slots = mgr.set_slots_count(3)
            self.assertEqual(len(slots), 3)
            self.assertTrue(slots[0]["handlesAiState"] and slots[0]["handlesVoice"])
            self.assertFalse(slots[1]["handlesAiState"] or slots[1]["handlesVoice"])
            self.assertFalse(slots[2]["handlesAiState"] or slots[2]["handlesVoice"])
            self.assertEqual(len(mgr.active_windows()), 3)

            # Independent skin, scale, coordinates & drag
            mgr.configure_slot(2, {"skinId": "cyber-orb", "scale": 0.9, "x": 300, "y": 400})
            self.assertEqual(mgr.get_slot_config(2)["skinId"], "cyber-orb")
            mgr.move_slot_by(2, 20, 10)
            nx, ny = mgr.end_slot_drag(2)
            self.assertEqual(nx, 320)
            self.assertEqual(ny, 410)

            # Companion roam steps slots 2..3 while excluding slot 1
            roam = pet_behavior.CompanionRoamScheduler()
            s1_step = roam.step_slot(1, 100, 500, 260, 340, (0, 0, 1920, 1040))
            self.assertFalse(s1_step["moved"])
            steps = mgr.step_companion_roam(work_area=(0, 0, 1920, 1040))
            self.assertEqual(len(steps), 2)

            # DPI resize calculation (260 * 340/226 = 391.15 -> 391, 340 * 340/226 = 511.50 -> 512)
            self.assertEqual(pet_win32_ext.compute_dpi_adjusted_size(260, 340, 173, 226), (391, 512))
            self.assertIsNone(pet_win32_ext.compute_dpi_adjusted_size(260, 340, 260, 340))
        finally:
            mgr._stop_companion_roam_thread()

    def test_37_health_reminders_5min_snooze_and_pomodoro(self) -> None:
        sched = pet_behavior.HealthReminderScheduler(
            water_enabled=True, water_interval_min=1, stretch_enabled=True, stretch_interval_min=2
        )
        self.assertEqual(sched.tick(59.0), [])
        fired = sched.tick(2.0)
        self.assertEqual(len(fired), 1)
        self.assertEqual(fired[0]["kind"], "water")
        self.assertIs(fired[0]["bypassDnd"], False)
        self.assertEqual(fired[0]["snoozeMin"], 5)

        # Snooze 5 minutes -> water must NOT fire at 299s (stretch still fires at 2min), water MUST fire at +2s
        sched.snooze("water", minutes=5)
        mid_events = sched.tick(299.0)
        self.assertFalse(any(ev["kind"] == "water" for ev in mid_events))
        self.assertTrue(any(ev["kind"] == "stretch" for ev in mid_events))
        re_fired = sched.tick(2.0)
        self.assertTrue(any(ev["kind"] == "water" for ev in re_fired))

        # CompanionMonitor carries HealthReminderScheduler + PomodoroTimer
        events: list[dict] = []
        mon = pet_behavior.CompanionMonitor(
            get_settings=lambda: {"pomodoroEnabled": True, "focusMin": 25, "breakMin": 5},
            on_sleep_change=lambda _s: None,
            on_pomodoro_event=lambda ev: events.append(ev),
        )
        mon.pomodoro.start()
        self.assertEqual(mon.pomodoro.focus_min, 25)
        self.assertEqual(mon.pomodoro.break_min, 5)
        mon.snooze_current("pomodoro", minutes=5)
        self.assertEqual(mon.health.snapshot()["snoozed"]["pomodoro"], 300)

    def test_38_edge_probe_tuck_and_reveal(self) -> None:
        wa = (0, 0, 1920, 1040)
        ctrl = pet_behavior.EdgeProbeController(enabled=True, peek_ratio=0.45, rehide_delay_sec=4.0)
        res = ctrl.on_drag_end(1680, 300, 260, 340, wa)
        self.assertTrue(res["tucked"])
        self.assertEqual(res["side"], "right")
        self.assertGreater(res["targetX"], 1660)  # half-body tucked past right edge

        # Notification reveals pet out to full visible edge
        rev = ctrl.evaluate_reveal(has_new_notification=True, now=10.0)
        self.assertEqual(rev["action"], "reveal")
        self.assertEqual(rev["targetX"], 1920 - 260)

        # After cooldown with cursor away, tucks back
        tuck_again = ctrl.evaluate_reveal(cursor_pos=(500, 500), win_rect=(1660, 300, 260, 340), now=15.0)
        self.assertEqual(tuck_again["action"], "tuck")

    def test_40_wasapi_loopback_stub_and_silent_degradation(self) -> None:
        # Stubbed RMS sampler
        sampler = pet_win32_ext.WasapiLoopbackSampler(interval_sec=0.5, rms_provider=lambda: 0.42)
        ctrl = pet_behavior.AudioRhythmController(sampler=sampler, enabled=False)
        self.assertFalse(ctrl.enabled)
        self.assertFalse(ctrl.poll_once()["active"])  # disabled by default

        ctrl.configure(enabled=True, sensitivity=1.5)
        frame = ctrl.poll_once()
        self.assertTrue(frame["active"])
        self.assertTrue(frame["headphones"])
        self.assertGreater(abs(frame["swayDeg"]), 0)

        # Failing sampler degrades silently without raising
        def _boom():
            raise OSError("WASAPI device lost")

        bad_sampler = pet_win32_ext.WasapiLoopbackSampler(rms_provider=_boom)
        ctrl_bad = pet_behavior.AudioRhythmController(sampler=bad_sampler, enabled=True)
        degraded = ctrl_bad.poll_once()
        self.assertFalse(degraded["active"])
        self.assertEqual(degraded["rms"], 0.0)


class TestCommandsAppsSearchHour12AndBridge(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ps_v080_s3_cmd_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        _OPENED_URLS.clear()

    def tearDown(self) -> None:
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def test_41_start_menu_app_paths_fuzzy_open_web_search_and_bilingual_preservation(self) -> None:
        sm_dir = Path(self._tmp.name) / "StartMenu"
        (sm_dir / "Browsers").mkdir(parents=True)
        (sm_dir / "Browsers" / "Google Chrome.lnk").write_bytes(b"lnk")
        (sm_dir / "Visual Studio Code.lnk").write_bytes(b"lnk")
        (sm_dir / "Uninstall Demo.lnk").write_bytes(b"lnk")

        apps = pet_win32_ext.collect_installed_apps(
            start_menu_dirs=[sm_dir],
            registry_reader=lambda: [
                {"name": "Spotify", "path": r"C:\Apps\Spotify\Spotify.exe", "source": "app_paths"},
            ],
        )
        names = {a["name"] for a in apps}
        self.assertEqual(names, {"Google Chrome", "Visual Studio Code", "Spotify"})

        launched: list[str] = []
        srv = types.SimpleNamespace(
            push_state=lambda *_a: None,
            push_bubble=lambda *_a, **_kw: None,
            cfg={"dnd": False},
        )
        h = commands_mod.CommandHandler(
            srv,
            cfg={"search": {"engine": "google"}},
            app_catalog_fn=lambda: apps,
            app_launcher_fn=lambda entry: (launched.append(entry["name"]), True, "")[1:],
        )

        self.assertIn("Google Chrome", h._dispatch("開啟 chrome"))
        self.assertIn("Visual Studio Code", h._dispatch("打開 vscode"))
        self.assertIn("Google Chrome", h._dispatch("open chrome"))
        self.assertEqual(launched, ["Google Chrome", "Visual Studio Code", "Google Chrome"])

        # Missing app returns helpful suggestion list
        miss = h._dispatch("開啟 chromx")
        self.assertIn("Did you mean", miss)
        self.assertIn("Google Chrome", miss)

        # Web search (bilingual + Google & DuckDuckGo)
        r_zh = h._dispatch("搜尋 天氣")
        self.assertIn("Google", r_zh)
        self.assertIn("google.com/search", _OPENED_URLS[-1])

        r_ddg = h._dispatch("search duckduckgo python async")
        self.assertIn("DuckDuckGo", r_ddg)
        self.assertIn("duckduckgo.com", _OPENED_URLS[-1])

        # Exhaustive regression verification of ALL historical EN & ZH command intents (policy: never delete)
        historical_samples = [
            ("about", "PhantomShade"),
            ("關於", "PhantomShade"),
            ("my ip", "47826"),
            ("配對", "47826"),
            ("open console", "console"),
            ("開啟主控台", "console"),
            ("hide pet", "console"),
            ("隱藏", "console"),
            ("show pet", "available"),
            ("顯示", "available"),
            ("cancel update", "downloading"),
            ("取消更新", "downloading"),
            ("update now", "update"),
            ("更新並安裝", "update"),
            ("unmute", ""),
            ("取消靜音", ""),
            ("mute", ""),
            ("靜音", ""),
            ("volume up", ""),
            ("音量大", ""),
            ("volume down", ""),
            ("音量小", ""),
            ("next track", ""),
            ("下一首", ""),
            ("previous track", ""),
            ("上一首", ""),
            ("play pause", ""),
            ("播放暫停", ""),
            ("lock screen", ""),
            ("鎖屏", ""),
            ("battery", ""),
            ("電量", ""),
            ("what time is it", "It's"),
            ("幾點", "It's"),
            ("what is the date", "Today is"),
            ("今天是幾號", "Today is"),
            ("check update", "Checking"),
            ("檢查更新", "Checking"),
            ("download page", "releases"),
            ("下載頁", "releases"),
            ("find my phone", "phone"),
            ("找手機", "phone"),
            ("note buy milk", "phone"),
            ("筆記 買牛奶", "phone"),
            ("open url example.com", "phone"),
            ("打開網址 example.com", "phone"),
            ("clipboard", "Clipboard"),
            ("剪貼簿", "Clipboard"),
            ("help", "guide"),
            ("指令說明", "guide"),
            ("good night", "Good night"),
            ("晚安", "Good night"),
            ("notepad", ""),
            ("記事本", ""),
            ("calculator", ""),
            ("計算機", ""),
            ("open browser", "browser"),
            ("瀏覽器", "browser"),
            ("test bubble", "Test notification"),
            ("測試氣泡", "Test notification"),
        ]
        h._self_update_async = lambda: None
        h._check_update_async = lambda: None
        with unittest.mock.patch.multiple(
            "phantomshade.win32_utils",
            volume_step=lambda *a, **kw: None,
            media_key=lambda *a, **kw: None,
            lock_workstation=lambda: True,
            system_battery=lambda: {"present": True, "percent": 88, "charging": True},
            get_clipboard_text=lambda: "",
        ):
            for phrase, expect_sub in historical_samples:
                reply = h._dispatch(phrase)
                self.assertTrue(bool(reply) and "Unknown command" not in reply, f"Missed legacy phrase: {phrase} -> {reply}")
                if expect_sub:
                    self.assertIn(expect_sub, reply, f"Unexpected reply for {phrase}: {reply}")

    def test_105_what_time_and_date_consume_time_hour12(self) -> None:
        tm_pm = time.struct_time((2026, 12, 7, 15, 7, 0, 0, 341, 0))
        self.assertEqual(commands_mod.format_time_string(tm_pm, hour12=False), "15:07")
        self.assertEqual(commands_mod.format_time_string(tm_pm, hour12=True), "3:07 PM")

        tm_midnight = time.struct_time((2026, 12, 7, 0, 5, 0, 0, 341, 0))
        self.assertEqual(commands_mod.format_time_string(tm_midnight, hour12=True), "12:05 AM")

        srv = StateServer({"dnd": False})
        h_24 = commands_mod.CommandHandler(srv, cfg={"time": {"hour12": False}})
        h_12 = commands_mod.CommandHandler(srv, cfg={"time": {"hour12": True}})
        r24 = h_24._dispatch("what time is it")
        r12 = h_12._dispatch("幾點")
        self.assertTrue("It's " in r24 and ("AM" not in r24 and "PM" not in r24))
        self.assertTrue("It's " in r12 and ("AM" in r12 or "PM" in r12))

    def test_skins_api_fragment_bridge_methods(self) -> None:
        cfg = config_schema.build_defaults()
        srv = StateServer(cfg)
        pa = api_mod.PetApi(srv, cfg)
        mgr = pet_windows.PetWindowManager(
            cfg=cfg,
            api=pa,
            ui_url="file:///pet.html",
            server=srv,
            window_factory=lambda title, url="", **kw: _FakeWindow(),
        )
        pa.pet_manager = mgr

        boot = json.loads(pa.studio_get_bootstrap())
        self.assertTrue(boot["ok"])
        self.assertGreaterEqual(len(boot["skins"]), 5)
        self.assertEqual(boot["effects"], {"particles": True, "glowIntensity": "medium", "dropShadow": True})

        fx = json.loads(pa.studio_set_effects(json.dumps({"particles": False, "glowIntensity": "high"})))
        self.assertTrue(fx["ok"])
        self.assertEqual(cfg["effects"]["glowIntensity"], "high")

        snooze_res = json.loads(pa.studio_snooze_reminder("water", 5))
        self.assertTrue(snooze_res["ok"])
        self.assertEqual(snooze_res["health"]["snoozed"]["water"], 300)

        tpl_res = json.loads(pa.studio_export_template(str(Path(self._tmp.name) / "tpl"), "Bridge Pack"))
        self.assertTrue(tpl_res["ok"])
        self.assertTrue(Path(tpl_res["path"]).is_dir())


class TestFrontendAndLocaleParity(unittest.TestCase):
    def test_locale_key_parity_and_studio_namespace(self) -> None:
        en = json.loads((DESKTOP_ROOT / "ui" / "locales" / "studio.en.json").read_text(encoding="utf-8"))
        zh = json.loads((DESKTOP_ROOT / "ui" / "locales" / "studio.zh-TW.json").read_text(encoding="utf-8"))
        self.assertEqual(set(en.keys()), set(zh.keys()))
        self.assertTrue(all(k.startswith("studio.") for k in en.keys()))
        self.assertGreaterEqual(len(en), 200)

    def test_node_pet_preview_and_skin_studio_behavior(self) -> None:
        preview_js = DESKTOP_ROOT / "ui" / "pages" / "pet-preview.js"
        studio_js = DESKTOP_ROOT / "ui" / "pages" / "skin-studio.js"

        script = f"""
const assert = require("assert");
const previewMod = require({json.dumps(str(preview_js))});
const studioMod = require({json.dumps(str(studio_js))});

// 1. All 10 required preview states (#33)
assert.strictEqual(previewMod.PREVIEW_STATES.length, 10);
for (const s of ["idle", "thinking", "coding", "building", "listening", "error", "done", "sleeping", "dragging", "petting"]) {{
  assert(previewMod.PREVIEW_STATES.includes(s), "missing state " + s);
}}

// 2. Gaze clamped strictly to +/- 12 deg (#35)
const gMin = previewMod.computeGazeOffset(-5000, 100, {{ left: 100, top: 100, width: 200, height: 200 }}, 12);
const gMax = previewMod.computeGazeOffset(5000, 100, {{ left: 100, top: 100, width: 200, height: 200 }}, 12);
assert.strictEqual(gMin.angleDeg, -12);
assert.strictEqual(gMax.angleDeg, 12);

// 3. Scale clamp 50%-250% (#33)
assert.strictEqual(previewMod.clampPreviewScale(0.1), 0.5);
assert.strictEqual(previewMod.clampPreviewScale(5.0), 2.5);

// 4. Particle cap <= 20, 30fps minStepMs >= 33ms, clear on leave (#35, #43)
const ps = previewMod.createParticleSystem(20, 30);
ps.spawn(50, 100, 100, "petting");
assert.strictEqual(ps.count(), 20);
assert(ps.minStepMs >= 33, "expected 30fps cap >= 33ms");
const step1 = ps.step(1000);
const stepTooFast = ps.step(1010);
assert.strictEqual(step1.updated, true);
assert.strictEqual(stepTooFast.updated, false);
assert.strictEqual(ps.clear(), 0);
assert.strictEqual(ps.count(), 0);

// 5. Client file validation rejects invalid extension
assert.strictEqual(previewMod.validateClientFile({{ name: "bad.exe", size: 100 }}).ok, false);
assert.strictEqual(previewMod.validateClientFile({{ name: "ok.webp", size: 1024 }}).ok, true);

// 6. DOM mount test (corrupt error card + Ctrl+Wheel zoom + mouseleave clear + 404 fallback + 50x unmount)
function makeEl(tag) {{
  const listeners = {{}};
  const sub = {{}};
  return {{
    tagName: tag || "DIV",
    innerHTML: "",
    textContent: "",
    value: "",
    checked: false,
    disabled: false,
    className: "",
    style: {{}},
    children: [],
    classList: {{ toggle() {{}}, add() {{}}, remove() {{}} }},
    append(...items) {{ this.children.push(...items); }},
    appendChild(c) {{ this.children.push(c); }},
    addEventListener(ev, fn) {{ (listeners[ev] = listeners[ev] || []).push(fn); }},
    removeEventListener(ev, fn) {{}},
    setAttribute() {{}},
    getAttribute() {{ return "gallery"; }},
    querySelector(sel) {{ return sub[sel] || (sub[sel] = makeEl()); }},
    querySelectorAll() {{ return []; }},
    _listeners: listeners,
  }};
}}
global.document = {{
  createElement: (t) => makeEl(t),
  getElementById: () => makeEl(),
  querySelectorAll: () => [],
  addEventListener() {{}},
}};

const stageHost = makeEl();
const handle = previewMod.mountPreviewStage(stageHost, {{
  state: "idle",
  scale: 1.0,
  skin: {{ states: {{ idle: {{ type: "image", url: "file:///missing.png" }} }} }},
}});
handle.showError("Corrupt GIF header");
assert(stageHost.innerHTML.includes("ps-error-banner"));

// Ctrl+Wheel zooms smoothly between 0.5 and 2.5
const vp = stageHost.querySelector(".ps-stage-viewport");
vp._listeners.wheel[0]({{ ctrlKey: true, deltaY: -100, preventDefault() {{}} }});
assert.strictEqual(handle.getScale(), 1.1);
for (let k = 0; k < 30; k++) vp._listeners.wheel[0]({{ ctrlKey: true, deltaY: -100, preventDefault() {{}} }});
assert.strictEqual(handle.getScale(), 2.5);

// Interaction spawns particles and mouseleave clears them
handle.triggerInteraction("petting");
assert(handle.getParticleCount() > 0 && handle.getParticleCount() <= 20);
vp._listeners.mouseleave[0]();
assert.strictEqual(handle.getParticleCount(), 0);

// 404 image onerror falls back to ghost emoji placeholder instead of blank
const imgEl = stageHost.querySelector(".ps-layer-img");
const emojiEl = stageHost.querySelector(".ps-layer-emoji");
imgEl.onerror();
assert.strictEqual(emojiEl.textContent, "👻");
handle.destroy();

const origSet = global.setInterval;
const origClear = global.clearInterval;
const activeTimers = new Set();
let tid = 1;
global.setInterval = () => {{ const id = tid++; activeTimers.add(id); return id; }};
global.clearInterval = (id) => {{ activeTimers.delete(id); }};

const ctx = {{
  t: (_k, fb) => fb || _k,
  safeJson: async () => [],
  safeCall: async () => true,
  toast: () => {{}},
  renderSkeleton: () => {{}},
  renderError: () => {{}},
  refreshState: async () => ({{}}),
}};
for (let i = 0; i < 50; i++) {{
  const html = studioMod.render(ctx);
  assert(typeof html === "string" && html.includes("skin-preview-stage"));
  const unmount = studioMod.mount(makeEl(), ctx);
  if (typeof unmount === "function") unmount();
}}
assert.strictEqual(activeTimers.size, 0, "leaked intervals: " + activeTimers.size);
global.setInterval = origSet;
global.clearInterval = origClear;
console.log("SHELL3_NODE_OK");
"""
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
            timeout=30,
        )
        self.assertEqual(proc.stdout.strip(), "SHELL3_NODE_OK")


if __name__ == "__main__":
    unittest.main(verbosity=2)
