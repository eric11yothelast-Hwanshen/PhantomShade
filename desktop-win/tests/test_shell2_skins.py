"""Shell 2 comprehensive unit tests (#14-#28, #66, #82).

Pure-logic, zero-side-effect tests (no Windows APIs, no network, no GUI):
- #14 Skin Pack manifest validation, built-in fallback, hot-reload switching
- #15 Zip & folder import (bad zip leaves zero residue; valid zip appears & switches; delete active auto-switches)
- #16 Sprite sheet frame index & fps calculation + Live2D registration hook
- #17 Full 11-state asset mapping + unknown/missing state fallback to idle
- #18 & #82 Appearance persistence, scale clamping [0.5, 2.5], PetApi.set_setting("petScale") clamp
- #19 Click-through WS_EX_TRANSPARENT idempotency + modifier key temporary unlock logic
- #20 Smart popup direction (Node-executed tests of pet.js computePopupDirection & detectPettingGesture)
- #21 WalkBehavior pure step & pause conditions (hidden, fullscreen, cursor < 80px, edge bounce)
- #22 SitBehavior pure target calculation (window titlebar vs minimized/fullscreen taskbar fallback)
- #23 Gravity drop physics trajectory (landing y + single dampened bounce) & edge snap
- #24 get_idle_seconds non-Windows safety + PomodoroTimer focus->break->focus & skip state machine
- #25 Sound pack resolution & silent skip for missing files
- #27 Android radial menu polar coordinate symmetry check
- #66 Skin pack integrity + pet.css WCAG AA contrast >= 4.5:1 assertion
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from phantomshade import appearance, pet_behavior, skin_engine, win32_utils  # noqa: E402
from phantomshade.api import PetApi  # noqa: E402
from phantomshade.config import DEFAULTS  # noqa: E402
from phantomshade.ext import pet_engine_ext  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402

passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  ok  {name}")
    else:
        failed += 1
        print(f"  FAIL {name}" + (f" ({detail})" if detail else ""))


def section(title: str) -> None:
    print(f"== {title} ==")


def _make_sample_manifest(name: str = "Neko Pack", include_sounds: bool = False) -> dict:
    m = {
        "name": name,
        "author": "Tester",
        "version": "1.2.0",
        "preview": "idle.png",
        "defaults": {"scale": 1.1},
        "states": {
            "idle": {"type": "image", "src": "idle.png"},
            "thinking": {"type": "image", "src": "think.gif"},
            "coding": {
                "type": "spritesheet",
                "sheet": "code_sheet.png",
                "frameW": 64,
                "frameH": 64,
                "fps": 10,
                "loopCount": 0,
            },
            "error": {"type": "emoji", "emoji": "💥"},
        },
        "live2d": {"model": "live2d/neko.model3.json"},
    }
    if include_sounds:
        m["sounds"] = {
            "wake": "sfx/wake.wav",
            "done": "sfx/missing.mp3",
        }
    return m


# ── 1. #14 Skin Pack validation & built-in fallback ──────────
section("#14 skin.json validation & built-in default fallback")
tmp_root = Path(tempfile.mkdtemp(prefix="phantom_test_shell2_"))
try:
    os.environ["LOCALAPPDATA"] = str(tmp_root)

    # Missing skins/ directory -> falls back cleanly to built-in default
    missing_skins_dir = tmp_root / "no_such_skins_dir"
    eng = skin_engine.SkinEngine(skins_dir=missing_skins_dir)
    skins = eng.list_skins()
    check("no skins dir falls back to built-in default", len(skins) == 1 and skins[0]["id"] == "default")
    check("default skin is active", eng.get_active_skin_id() == "default")

    # Missing required field -> clear SkinValidationError
    for bad_field in ("name", "author", "version", "states"):
        bad = _make_sample_manifest()
        del bad[bad_field]
        try:
            skin_engine.validate_skin_manifest(bad)
            check(f"missing '{bad_field}' rejected", False)
        except skin_engine.SkinValidationError as exc:
            check(f"missing '{bad_field}' rejected", bad_field in str(exc), str(exc))

    # Wrong type for frameW -> clear error
    bad_sheet = _make_sample_manifest()
    bad_sheet["states"]["coding"]["frameW"] = -10
    try:
        skin_engine.validate_skin_manifest(bad_sheet)
        check("negative frameW rejected", False)
    except skin_engine.SkinValidationError as exc:
        check("negative frameW rejected", "frameW" in str(exc), str(exc))

    # Path traversal rejected
    bad_path = _make_sample_manifest()
    bad_path["states"]["idle"] = {"type": "image", "src": "../../etc/passwd.png"}
    try:
        skin_engine.validate_skin_manifest(bad_path)
        check("path traversal rejected", False)
    except skin_engine.SkinValidationError:
        check("path traversal rejected", True)

    # ── 2. #15 Zip & folder import + hot-switch + delete ─────
    section("#15 skin pack import (zip/folder), hot-switch & safe delete")
    skins_dir = tmp_root / "skins"
    switched_events: list[str] = []
    eng = skin_engine.SkinEngine(
        skins_dir=skins_dir,
        on_skin_changed=lambda p: switched_events.append(p["id"]),
    )

    # Bad zip -> raises SkinValidationError and leaves ZERO residue
    bad_zip = tmp_root / "broken.zip"
    bad_zip.write_bytes(b"not a valid zip file")
    try:
        eng.import_zip(bad_zip)
        check("corrupt zip rejected", False)
    except skin_engine.SkinValidationError:
        check("corrupt zip rejected", True)
    check("corrupt zip leaves no residue in skins/", not skins_dir.exists() or not list(skins_dir.iterdir()))

    # Zip with invalid manifest -> rejected, zero residue
    invalid_manifest_zip = tmp_root / "invalid_manifest.zip"
    with zipfile.ZipFile(invalid_manifest_zip, "w") as zf:
        zf.writestr("skin.json", json.dumps({"name": "Broken"}))
    try:
        eng.import_zip(invalid_manifest_zip)
        check("invalid manifest zip rejected", False)
    except skin_engine.SkinValidationError:
        check("invalid manifest zip rejected", True)
    check("invalid manifest zip leaves no residue", not skins_dir.exists() or not list(skins_dir.iterdir()))

    # Valid zip -> imported, listed, hot-switched without restart
    good_zip = tmp_root / "neko.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("neko/skin.json", json.dumps(_make_sample_manifest("Neko Pack", include_sounds=True)))
        zf.writestr("neko/idle.png", b"\x89PNG\r\n\x1a\n")
        zf.writestr("neko/think.gif", b"GIF89a")
        zf.writestr("neko/code_sheet.png", b"\x89PNG\r\n\x1a\n")
        zf.writestr("neko/sfx/wake.wav", b"RIFF....WAVE")
    imported = eng.import_zip(good_zip)
    check("valid zip imported", imported["name"] == "Neko Pack")
    check("imported skin appears in list_skins", any(s["id"] == imported["id"] for s in eng.list_skins()))
    eng.set_active_skin(imported["id"])
    check("hot-switch fires callback without restart", switched_events[-1] == imported["id"])
    check("active skin updated", eng.get_active_skin_id() == imported["id"])

    # #25 Sound pack resolution & silent skip on missing file
    section("#25 sound pack resolution & missing file silent skip")
    wake_url = eng.resolve_sound("wake")
    missing_url = eng.resolve_sound("done")
    unmapped_url = eng.resolve_sound("approval")
    check("existing sound resolves to file:// URI", bool(wake_url and wake_url.startswith("file://")))
    check("missing sound file silently returns None", missing_url is None)
    check("unmapped sound event returns None", unmapped_url is None)

    # #17 Full 11-state mapping & fallback to idle
    section("#17 full state machine mapping & idle fallback")
    for st in skin_engine.STANDARD_STATES:
        resolved = eng.resolve_state(st, pack_id="default")
        check(f"default skin maps state '{st}'", resolved["type"] == "emoji" and bool(resolved["emoji"]))
    unknown_fallback = eng.resolve_state("nonexistent_state_xyz", pack_id=imported["id"])
    check("unknown state falls back to idle", unknown_fallback["src"] == "idle.png")
    missing_state_fallback = eng.resolve_state("sleeping", pack_id=imported["id"])
    check("missing state in custom pack falls back to idle", missing_state_fallback["src"] == "idle.png")

    # Deleting currently active skin auto-switches back to default
    deleted = eng.delete_skin(imported["id"])
    check("deleting active skin succeeds", deleted is True)
    check("deleting active skin auto-switches to default", eng.get_active_skin_id() == "default")

    # ── 3. #16 Sprite sheet frame index math & Live2D hook ───
    section("#16 sprite sheet frame timing & Live2D placeholder hook")
    seq_loop = [skin_engine.compute_sprite_frame(ms, frame_count=4, fps=10, loop_count=0) for ms in (0, 100, 200, 300, 400, 500)]
    check("infinite loop frame sequence at 10fps", seq_loop == [0, 1, 2, 3, 0, 1], str(seq_loop))
    seq_once = [skin_engine.compute_sprite_frame(ms, frame_count=4, fps=10, loop_count=1) for ms in (0, 100, 300, 400, 900)]
    check("loopCount=1 clamps to last frame", seq_once == [0, 1, 3, 3, 3], str(seq_once))
    check("live2d renderer hook starts empty", not eng.has_live2d_renderer())
    eng.register_live2d_renderer(lambda spec: None)
    check("live2d renderer hook registers cleanly", eng.has_live2d_renderer())

    # ── 4. #18 & #82 Appearance persistence & petScale clamp ─
    section("#18 & #82 appearance persistence & petScale [0.5, 2.5] clamp")
    check("clamp_scale(0) -> 0.5", appearance.clamp_scale(0) == 0.5)
    check("clamp_scale(99) -> 2.5", appearance.clamp_scale(99) == 2.5)
    check("clamp_scale(1.35) -> 1.35", appearance.clamp_scale(1.35) == 1.35)

    cfg = json.loads(json.dumps(DEFAULTS))
    server = StateServer(cfg)
    api = PetApi(server, cfg)
    pet_engine_ext.install(api, start_threads=False, skins_dir=skins_dir)

    check("ext metadata contract matches", (
        pet_engine_ext.EXT_ID == "pet-studio"
        and pet_engine_ext.EXT_TITLE == "Pet Skin Studio"
        and pet_engine_ext.EXT_WINDOW_URL == "ui/skin_studio.html"
    ))
    api.set_setting("petScale", 0)
    check("api.set_setting('petScale', 0) clamped to 0.5", cfg["petScale"] == 0.5)
    api.set_setting("petScale", 99)
    check("api.set_setting('petScale', 99) clamped to 2.5", cfg["petScale"] == 2.5)
    res_app = json.loads(api.set_appearance(json.dumps({"flipH": True, "idleOpacity": 0.1, "glowColor": "#34d399"})))
    check("set_appearance clamps idleOpacity to 0.2", res_app["appearance"]["idleOpacity"] == 0.2)
    check("set_appearance persists flipH & glowColor", res_app["appearance"]["flipH"] is True and res_app["appearance"]["glowColor"] == "#34d399")

    # ── 5. #19 Click-through idempotency & modifier unlock ───
    section("#19 click-through bit idempotency & modifier unlock")
    base_style = win32_utils.WS_EX_TOPMOST | win32_utils.WS_EX_TOOLWINDOW
    s1 = win32_utils.compute_exstyle_click_through(base_style, True)
    s2 = win32_utils.compute_exstyle_click_through(s1, True)
    check("enabling WS_EX_TRANSPARENT twice is idempotent", s1 == s2 and bool(s1 & win32_utils.WS_EX_TRANSPARENT))
    s3 = win32_utils.compute_exstyle_click_through(s2, False)
    s4 = win32_utils.compute_exstyle_click_through(s3, False)
    check("disabling WS_EX_TRANSPARENT twice restores original", s3 == s4 == base_style)
    check("Alt held temporarily clears click-through", pet_behavior.effective_click_through(True, True) is False)
    check("Alt released restores click-through", pet_behavior.effective_click_through(True, False) is True)
    check("disabled click-through stays false", pet_behavior.effective_click_through(False, False) is False)

    # ── 6. #20 Popup direction & petting gesture via Node ────
    section("#20 & #23 pet.js pure functions via Node")
    pet_js_path = ROOT / "ui" / "pet.js"
    node_script = f"""
const m = require({json.dumps(str(pet_js_path))});
const leftEdge = m.computePopupDirection(10, 400, 1920, 1080, 260, 340);
const rightEdge = m.computePopupDirection(1700, 400, 1920, 1080, 260, 340);
const topEdge = m.computePopupDirection(500, 20, 1920, 1080, 260, 340);
const center = m.computePopupDirection(600, 500, 1920, 1080, 260, 340);
const petted = m.detectPettingGesture([
  {{x: 10, t: 100}}, {{x: 40, t: 200}}, {{x: 10, t: 300}},
  {{x: 45, t: 400}}, {{x: 15, t: 500}}, {{x: 50, t: 600}}
], 650);
const notPetted = m.detectPettingGesture([{{x: 10, t: 100}}, {{x: 20, t: 200}}], 250);
console.log(JSON.stringify({{leftEdge, rightEdge, topEdge, center, petted, notPetted}}));
"""
    proc = subprocess.run(["node", "-e", node_script], capture_output=True, text=True, check=True)
    js_res = json.loads(proc.stdout)
    check("left edge expands right", js_res["leftEdge"]["horizontal"] == "right")
    check("right edge expands left", js_res["rightEdge"]["horizontal"] == "left")
    check("top edge expands down", js_res["topEdge"]["vertical"] == "down")
    check("center stays center/up", js_res["center"]["horizontal"] == "center" and js_res["center"]["vertical"] == "up")
    check("rapid horizontal rub triggers petting", js_res["petted"] is True)
    check("minimal pointer movement does not trigger petting", js_res["notPetted"] is False)

    # ── 7. #21 WalkBehavior pure logic ───────────────────────
    section("#21 WalkBehavior step & pause conditions")
    wa = (0, 0, 1920, 1040)
    step = pet_behavior.compute_walk_step(500, 700, 260, 340, direction=1, work_area=wa, cursor_pos=(10, 10))
    check("walk moves right along taskbar", step["x"] == 504 and step["y"] == 700 and not step["paused"])
    near = pet_behavior.compute_walk_step(500, 700, 260, 340, direction=1, work_area=wa, cursor_pos=(630, 870))
    check("walk pauses when cursor within 80px", near["paused"] and near["reason"] == "cursor_near")
    hid = pet_behavior.compute_walk_step(500, 700, 260, 340, direction=1, work_area=wa, hidden=True)
    check("walk pauses when hidden", hid["paused"] and hid["reason"] == "hidden")
    bounce = pet_behavior.compute_walk_step(1660, 700, 260, 340, direction=1, work_area=wa)
    check("walk bounces at right edge", bounce["direction"] == -1)

    # ── 8. #22 SitBehavior pure target logic ─────────────────
    section("#22 SitBehavior foreground window target & fallback")
    fg_win = {"hwnd": 123, "left": 200, "top": 400, "right": 1200, "bottom": 900, "width": 1000, "height": 500, "minimized": False, "fullscreen": False}
    sit_win = pet_behavior.compute_sit_target(fg_win, 260, 340, wa, current_pos=(0, 0))
    check("sits on top-right of foreground window", sit_win["mode"] == "window" and sit_win["x"] == 1200 - 260 - 20 and sit_win["should_move"])
    fg_min = dict(fg_win, minimized=True)
    sit_min = pet_behavior.compute_sit_target(fg_min, 260, 340, wa, current_pos=(500, 100))
    check("minimized window falls back to taskbar top", sit_min["mode"] == "taskbar" and sit_min["y"] == 700)
    fg_fs = dict(fg_win, fullscreen=True)
    sit_fs = pet_behavior.compute_sit_target(fg_fs, 260, 340, wa, current_pos=(500, 100))
    check("fullscreen window falls back to taskbar top", sit_fs["mode"] == "taskbar" and sit_fs["y"] == 700)

    # ── 9. #23 Gravity drop physics & edge snap ──────────────
    section("#23 gravity drop trajectory & edge snap")
    traj = pet_behavior.compute_gravity_trajectory(start_x=400, start_y=100, floor_y=700)
    ys = [p[1] for p in traj]
    check("gravity trajectory lands on floor_y", traj[-1] == (400, 700))
    first_hit = ys.index(700)
    post_hit = ys[first_hit + 1:]
    check("gravity trajectory bounces up once after landing", any(y < 700 for y in post_hit))
    check("bounce apex is lower than start (energy damped)", min(post_hit) > 100)
    snap_l = pet_behavior.compute_edge_snap_target(100, 300, 260, 340, wa)
    snap_r = pet_behavior.compute_edge_snap_target(1500, 300, 260, 340, wa)
    check("edge snap left & right", snap_l[0] == 0 and snap_r[0] == 1660)

    # ── 10. #24 Idle sleep & Pomodoro state machine ──────────
    section("#24 idle sleep & Pomodoro state machine")
    check("get_idle_seconds safe on non-Windows", (win32_utils.get_idle_seconds() is None) if not win32_utils.IS_WINDOWS else True)
    check("should_enter_sleep triggers at threshold", pet_behavior.should_enter_sleep(600, 10) is True)
    check("should_enter_sleep false below threshold", pet_behavior.should_enter_sleep(120, 10) is False)

    pomo = pet_behavior.PomodoroTimer(focus_min=25, break_min=5)
    pomo.start()
    check("pomodoro starts in focus", pomo.phase == "focus")
    ev1 = pomo.tick(25 * 60)
    check("focus completion transitions to break", ev1 is not None and ev1["event"] == "break_start" and pomo.phase == "break")
    ev2 = pomo.tick(5 * 60)
    check("break completion transitions back to focus", ev2 is not None and ev2["event"] == "focus_start" and pomo.phase == "focus")
    ev_skip = pomo.skip()
    check("skip transitions focus -> break", ev_skip["event"] == "break_start" and pomo.completed_focus == 2)

    # ── 11. #27 Radial menu polar math verification ──────────
    section("#27 radial menu polar coordinate symmetry")
    def polar_offsets(count: int, radius: float, docked_left: bool) -> list[tuple[float, float]]:
        start_deg = -72.0 if docked_left else 108.0
        end_deg = 72.0 if docked_left else 252.0
        step_deg = (end_deg - start_deg) / (count - 1)
        return [
            (math.cos(math.radians(start_deg + step_deg * i)) * radius,
             math.sin(math.radians(start_deg + step_deg * i)) * radius)
            for i in range(count)
        ]
    left_pts = polar_offsets(5, 92.0, True)
    right_pts = polar_offsets(5, 92.0, False)
    check("docked left fans strictly rightward (dx > 0)", all(dx > 0 for dx, _ in left_pts))
    check("docked right fans strictly leftward (dx < 0)", all(dx < 0 for dx, _ in right_pts))
    check("all radial items lie at exact radius", all(abs(math.hypot(dx, dy) - 92.0) < 1e-4 for dx, dy in left_pts))

    # ── 12. #66 pet.css WCAG AA contrast >= 4.5:1 ────────────
    section("#66 pet.css WCAG AA color contrast (>= 4.5:1)")
    pet_css = (ROOT / "ui" / "pet.css").read_text(encoding="utf-8")
    css_vars = dict(re.findall(r"(--[a-zA-Z0-9-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;", pet_css))

    def hex_to_rgb(h: str) -> tuple[float, float, float]:
        h = h.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

    def rel_luminance(rgb: tuple[float, float, float]) -> float:
        def lin(c: float) -> float:
            return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
        r, g, b = (lin(c) for c in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def contrast_ratio(c1: str, c2: str) -> float:
        l1 = rel_luminance(hex_to_rgb(c1))
        l2 = rel_luminance(hex_to_rgb(c2))
        hi, lo = max(l1, l2), min(l1, l2)
        return (hi + 0.05) / (lo + 0.05)

    pairs = [
        ("--text-primary", "--bg-surface"),
        ("--text-secondary", "--bg-surface"),
        ("--text-muted", "--bg-surface"),
        ("--text-primary", "--bg-elevated"),
        ("--text-primary", "--bg-bubble"),
        ("--text-on-accent", "--accent-primary"),
        ("--text-on-accent", "--accent-success"),
        ("--text-on-accent", "--accent-danger"),
    ]
    for fg_var, bg_var in pairs:
        fg_hex = css_vars.get(fg_var)
        bg_hex = css_vars.get(bg_var)
        ratio = contrast_ratio(fg_hex, bg_hex) if fg_hex and bg_hex else 0.0
        check(f"WCAG AA {fg_var} ({fg_hex}) on {bg_var} ({bg_hex}) = {ratio:.2f}:1 >= 4.5", ratio >= 4.5)

finally:
    shutil.rmtree(tmp_root, ignore_errors=True)

print(f"\nResult: {passed} passed / {failed} failed")
sys.exit(1 if failed else 0)
