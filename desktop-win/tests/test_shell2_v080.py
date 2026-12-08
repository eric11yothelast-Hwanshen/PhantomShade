"""Shell 2 v0.8.0 acceptance tests (#16-#30, #91, #92, #98, #99).

Pure-logic / zero-side-effect coverage:
- C1 schema keys for link heartbeat, time format and target-screen modes
- #21 multi-monitor target selection, unplug fallback and toast geometry
- #22/#23 toast content levels, mirror modes, corner / above-pet placement
- #24 manual / scheduled / fullscreen-auto DND with injectable clock & probes
- #27 port conflict detection, restart-sensitive network settings, schema clamps
- #28 12/24-hour formatting and notification preview length
- #29 backup export redaction, schema-rejecting import and section reset
- #30 onboarding status round-trip
- #16 settings catalog search + #17-#20 pet pure functions via Node
- i18n key parity for settings.* / pet.* / notify.* namespaces
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TEST_HOME = Path(tempfile.mkdtemp(prefix="phantomshade-shell2-test-"))
os.environ["LOCALAPPDATA"] = str(TEST_HOME)

from phantomshade import config_schema, display_guard, dnd, i18n, win32_utils  # noqa: E402
from phantomshade.api import PetApi  # noqa: E402
from phantomshade.api_fragments import notify_api, settings_center_api  # noqa: E402
from phantomshade.state_server import StateServer  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok  {name}")
    else:
        FAIL += 1
        print(f"  FAIL {name}" + (f" ({detail})" if detail else ""))


def section(title: str) -> None:
    print(f"== {title} ==")


MONITORS = [
    {
        "index": 0,
        "device": "\\\\.\\DISPLAY1",
        "primary": True,
        "monitor": (0, 0, 1920, 1080),
        "work": (0, 0, 1920, 1040),
    },
    {
        "index": 1,
        "device": "\\\\.\\DISPLAY2",
        "primary": False,
        "monitor": (-1280, 0, 0, 1024),
        "work": (-1280, 0, 0, 984),
    },
]


def _flat(obj: object, prefix: str = "") -> dict[str, object]:
    out: dict[str, object] = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            out.update(_flat(value, path))
    else:
        out[prefix] = obj
    return out


def test_schema_keys() -> None:
    section("C1 schema keys for #21, #24, #27, #28, #99")
    for key in (
        "link.pingIntervalSec",
        "link.pingTimeoutSec",
        "link.maxBackoffSec",
        "link.mdnsName",
        "link.port",
        "time.hour12",
        "time.previewLength",
        "notify.screenMode",
        "dndSchedule.enabled",
        "dndSchedule.scheduleStart",
        "dndSchedule.scheduleEnd",
        "dndSchedule.autoFullscreenHide",
    ):
        check(f"schema declares {key}", key in config_schema.SCHEMA_BY_PATH)

    check(
        "screen mode choices cover primary / mouse / pet / all",
        tuple(config_schema.SCHEMA_BY_PATH["notify.screenMode"].choices or ())
        == ("primary", "follow_pet", "follow_mouse", "all"),
    )
    ok, _err, value = config_schema.validate_value("link.pingIntervalSec", 20)
    check("ping interval accepts 20s", ok and value == 20)
    ok, _err, value = config_schema.validate_value("link.pingIntervalSec", 999)
    check("ping interval clamps to 120", ok and value == 120)
    ok, _err, value = config_schema.validate_value("link.maxBackoffSec", 1)
    check("backoff clamps to 5s", ok and value == 5)
    ok, _err, value = config_schema.validate_value("link.port", 80)
    check("link port clamps to 1024", ok and value == 1024)
    ok, _err, value = config_schema.validate_value("time.previewLength", 9999)
    check("preview length clamps to 1000", ok and value == 1000)
    ok, _err, value = config_schema.validate_value("dndSchedule.scheduleStart", "25:00")
    check("invalid HH:MM rejected", not ok and value is None)


def test_dnd_schedule() -> None:
    section("#24 DND schedule, cross-midnight and whitelist")
    check("23:00 parses", dnd.parse_hhmm("23:00") == (23, 0))
    check("bad time rejected", dnd.parse_hhmm("7:5") is None)
    check(
        "same-day window includes 12:00",
        dnd.is_within_schedule("09:00", "18:00", now=datetime(2026, 1, 1, 12, 0)),
    )
    check(
        "same-day window excludes 08:59",
        not dnd.is_within_schedule("09:00", "18:00", now=datetime(2026, 1, 1, 8, 59)),
    )
    check(
        "cross-midnight window includes 23:30",
        dnd.is_within_schedule("23:00", "08:00", now=datetime(2026, 1, 1, 23, 30)),
    )
    check(
        "cross-midnight window includes 07:59",
        dnd.is_within_schedule("23:00", "08:00", now=datetime(2026, 1, 1, 7, 59)),
    )
    check(
        "cross-midnight window excludes 08:00",
        not dnd.is_within_schedule("23:00", "08:00", now=datetime(2026, 1, 1, 8, 0)),
    )
    check(
        "equal start/end is never active",
        not dnd.is_within_schedule("09:00", "09:00", now=datetime(2026, 1, 1, 9, 0)),
    )

    wl = dnd.normalize_whitelist("VLC.exe, chrome; vlc.exe\nobs64.exe")
    check("whitelist normalises and dedupes", wl == ["vlc.exe", "chrome", "obs64.exe"])
    check("whitelist matches with .exe", dnd.is_process_whitelisted("chrome.exe", wl))
    check("whitelist matches stem", dnd.is_process_whitelisted("obs64", wl))
    check("unknown process not whitelisted", not dnd.is_process_whitelisted("spotify.exe", wl))

    base = {
        "dnd": False,
        "dndSchedule": {
            "enabled": True,
            "scheduleStart": "23:00",
            "scheduleEnd": "08:00",
            "autoFullscreenHide": "auto_hide",
        },
    }
    off_hours = dnd.evaluate_dnd(base, prefs={}, now=datetime(2026, 1, 1, 12, 0))
    check("scheduled DND off at noon", off_hours["active"] is False and off_hours["reason"] == "off")
    quiet = dnd.evaluate_dnd(base, prefs={}, now=datetime(2026, 1, 1, 23, 30))
    check("scheduled DND active at 23:30", quiet["active"] is True and quiet["reason"] == "schedule")

    manual = dnd.evaluate_dnd(
        {**base, "dnd": True},
        prefs={},
        now=datetime(2026, 1, 1, 12, 0),
    )
    check("manual DND wins reason", manual["reason"] == "manual" and manual["active"] is True)

    fullscreen = dnd.evaluate_dnd(
        {"dnd": False, "dndSchedule": {"enabled": False}},
        prefs={"fullscreenAutoDnd": True, "dndWhitelist": []},
        now=datetime(2026, 1, 1, 12, 0),
        is_fullscreen_fn=lambda: True,
        fg_process_fn=lambda: "game.exe",
    )
    check(
        "fullscreen auto-DND active",
        fullscreen["active"] is True and fullscreen["reason"] == "fullscreen",
    )
    whitelisted = dnd.evaluate_dnd(
        {"dnd": False, "dndSchedule": {"enabled": False}},
        prefs={"fullscreenAutoDnd": True, "dndWhitelist": ["game.exe"]},
        now=datetime(2026, 1, 1, 12, 0),
        is_fullscreen_fn=lambda: True,
        fg_process_fn=lambda: "game.exe",
    )
    check(
        "whitelisted fullscreen app bypasses auto-DND",
        whitelisted["active"] is False and whitelisted["fullscreenWhitelisted"] is True,
    )


def test_monitor_targeting() -> None:
    section("#21 multi-monitor targeting & unplug fallback")
    idx, fell_back = display_guard.validate_target_screen_index(None, MONITORS)
    check("no explicit index selects primary", idx == 0 and fell_back is False)
    idx, fell_back = display_guard.validate_target_screen_index(1, MONITORS)
    check("valid second monitor accepted", idx == 1 and fell_back is False)
    idx, fell_back = display_guard.validate_target_screen_index(9, MONITORS)
    check("unplugged monitor falls back to primary", idx == 0 and fell_back is True)

    prim = win32_utils.resolve_target_monitor("primary", monitors=MONITORS)
    check("primary mode returns DISPLAY1", prim["index"] == 0)
    mouse = win32_utils.resolve_target_monitor(
        "follow_mouse", cursor_pos=(-500, 100), monitors=MONITORS
    )
    check("follow_mouse uses cursor monitor", mouse["index"] == 1)
    pet = win32_utils.resolve_target_monitor(
        "follow_pet", pet_rect=(-900, 120, 260, 340), monitors=MONITORS
    )
    check("follow_pet uses pet monitor", pet["index"] == 1)
    explicit = win32_utils.resolve_target_monitor("explicit", screen_index=1, monitors=MONITORS)
    check("explicit index selects DISPLAY2", explicit["index"] == 1)

    sx, sy, moved = display_guard.compute_safe_position_monitors(5000, 5000, 260, 340, MONITORS)
    check(
        "off-screen pet pulled into primary work area",
        moved is True and sx == 1644 and sy == 684,
    )
    sx, sy, moved = display_guard.compute_safe_position_monitors(-900, 120, 260, 340, MONITORS)
    check("pet on second monitor stays put", moved is False and (sx, sy) == (-900, 120))

    x, y = win32_utils.compute_toast_position((0, 0, 1920, 1040), 360, 112, "bottom_right")
    check("bottom-right toast anchored with 16px margin", (x, y) == (1544, 912))
    x, y = win32_utils.compute_toast_position((0, 0, 1920, 1040), 360, 112, "top_left")
    check("top-left toast anchored with 16px margin", (x, y) == (16, 16))
    x, y = win32_utils.compute_toast_position(
        (0, 0, 1920, 1040), 360, 112, "above_pet", pet_rect=(500, 500, 260, 340)
    )
    check("above_pet toast centred above the pet", (x, y) == (450, 378))
    x, y = win32_utils.compute_toast_position(
        (0, 0, 1920, 1040), 360, 112, "above_pet", pet_rect=(500, 10, 260, 340)
    )
    check("above_pet flips below when there is no room", y == 360)

    x, y = win32_utils.clamp_to_monitors(-2000, 100, 260, 340, monitors=MONITORS)
    check("off-screen drag clamps inside second monitor", x == -1280 and y == 100)
    x, y = win32_utils.clamp_to_monitors(5000, 5000, 260, 340, monitors=MONITORS)
    check("far drag clamps inside nearest monitor", (x, y) == (1660, 700))

    x, y, edge = win32_utils.snap_dock_to_edge(500, 400, 56, 320, "right", monitors=MONITORS)
    check("dock snaps to right edge", edge == "right" and x == 1864)
    x, y, edge = win32_utils.snap_dock_to_edge(500, 400, 56, 320, "left", monitors=MONITORS)
    check("dock snaps to left edge", edge == "left" and x == 0)
    x, y, edge = win32_utils.snap_dock_to_edge(500, 400, 360, 56, "top", monitors=MONITORS)
    check("dock snaps to top edge", edge == "top" and y == 0)


def test_toast_and_mirror() -> None:
    section("#22/#23/#28 toast content, mirror modes and preview length")
    check(
        "mirror modes are exactly 4",
        dnd.VALID_MIRROR_MODES == ("bubble", "native", "toast", "both"),
    )
    check("toast sizes grow small < medium < large", len(set(notify_api.TOAST_DIMENSIONS)) == 3)
    check(
        "toast dimensions ordered",
        notify_api.TOAST_DIMENSIONS["small"][0] < notify_api.TOAST_DIMENSIONS["medium"][0]
        < notify_api.TOAST_DIMENSIONS["large"][0],
    )

    app_only = notify_api.format_toast_preview(
        "A long body that should be hidden", source="agent-hook", content_level="app_only"
    )
    check(
        "app_only hides the body and keeps the source label",
        app_only["body"] == "" and app_only["title"] == "AI Agent",
    )
    sender = notify_api.format_toast_preview(
        "x" * 500,
        title="Build finished",
        source="agent-hook",
        content_level="sender_preview",
        preview_length=200,
    )
    check(
        "sender_preview caps at 120 chars",
        len(sender["body"]) <= 120 and sender["title"] == "Build finished",
    )
    full = notify_api.format_toast_preview(
        "y" * 500,
        source="system",
        content_level="full_preview",
        preview_length=40,
    )
    check(
        "full_preview honours time.previewLength",
        len(full["body"]) <= 40 and full["body"].endswith("\u2026"),
    )
    native_cfg = {"toast": {"enabled": False}, "notify": {"nativeEnabled": True}}
    check(
        "mirror falls back to native when toast is off",
        dnd.resolve_mirror_mode(native_cfg, prefs={}) == "native",
    )
    both_cfg = {"toast": {"enabled": True}, "notify": {"nativeEnabled": True}}
    check(
        "mirror falls back to both when both are on",
        dnd.resolve_mirror_mode(both_cfg, prefs={}) == "both",
    )
    check(
        "prefs mirror override wins",
        dnd.resolve_mirror_mode(both_cfg, prefs={"mirrorMode": "toast"}) == "toast",
    )


def test_state_server_pipeline() -> None:
    section("#22/#23/#24/#28 StateServer toast + DND + history pipeline")
    dnd.save_shell2_prefs(dnd.SHELL2_PREFS_DEFAULTS)
    srv = StateServer(
        cfg={"dnd": False, "time": {"previewLength": 40}},
        db_path=":memory:",
    )
    dispatches: list[dict] = []

    def _dispatch(payload: dict) -> dict:
        dispatches.append(payload)
        return {"ok": True}

    srv.on_toast_dispatch = _dispatch
    srv.push_bubble("hello world" * 20, "info", 5000, source="agent-hook", title="Build")
    check("normal bubble dispatches toast", len(dispatches) == 1)
    check("normal bubble is recorded to history", srv.history_count() == 1)
    check(
        "bubble preview follows time.previewLength",
        len(srv.get_last_bubble()["text"]) <= 40 and len(srv.get_last_bubble()["fullText"]) > 40,
    )

    srv.cfg["dnd"] = True
    srv.push_bubble("quiet please", "info", 5000, source="system")
    check("manual DND suppresses toast dispatch", len(dispatches) == 1)
    check("manual DND still records history", srv.history_count() == 2)

    srv.cfg = {
        "dnd": False,
        "time": {"previewLength": 200, "hour12": True},
        "dndSchedule": {
            "enabled": True,
            "scheduleStart": "23:00",
            "scheduleEnd": "08:00",
        },
    }
    srv.dnd_clock = lambda: datetime(2026, 1, 1, 23, 30)
    status = srv.get_dnd_status()
    check("StateServer scheduled DND active at night", status["active"] and status["reason"] == "schedule")
    srv.push_bubble("night notice", "info", 5000, source="system")
    check("scheduled DND suppresses toast", len(dispatches) == 1)
    check("scheduled DND still records history", srv.history_count() == 3)

    srv.dnd_clock = lambda: datetime(2026, 1, 1, 12, 0)
    srv.push_bubble("noon notice", "info", 5000, source="system")
    check("outside quiet hours toast dispatches again", len(dispatches) == 2)
    check("night notice was recorded", srv.history_count() == 4)

    srv.push_state({"state": "thinking", "message": "planning"})
    srv.push_state({"state": "coding", "message": "editing"})
    check("agent state snapshot stored", srv.get_last_state()["state"] == "coding")
    check("today agent task counter increments", srv.get_today_agent_tasks() == 2)

    now = time.time()
    for i, (text, level, source) in enumerate(
        (
            ("alpha build", "info", "system"),
            ("beta error", "error", "agent-hook"),
            ("gamma note", "info", "phone"),
        )
    ):
        srv._store.add_or_touch(text, level, source, now=now - 60 + i)

    result = json.loads(
        json.dumps(
            srv.query_history_advanced(query="error", limit=10),
            ensure_ascii=False,
        )
    )
    check("advanced history text filter", result["total"] == 1 and result["items"][0]["text"] == "beta error")
    result = srv.query_history_advanced(source="phone", limit=10)
    check("advanced history source filter", result["total"] == 1 and result["items"][0]["source"] == "phone")
    result = srv.query_history_advanced(level="error", limit=10)
    check("advanced history level filter", result["total"] == 1 and result["items"][0]["level"] == "error")
    result = srv.query_history_advanced(limit=2, offset=0)
    check("advanced history pagination total", result["total"] >= 3 and len(result["items"]) == 2)
    srv._store.close()


def test_settings_network_and_backup() -> None:
    section("#27/#29/#30 network settings, backup and onboarding")
    dnd.save_shell2_prefs(dnd.SHELL2_PREFS_DEFAULTS)
    cfg = config_schema.build_defaults()
    server = StateServer(cfg=cfg, db_path=":memory:")
    api = PetApi(server=server, cfg=cfg)

    snapshot = json.loads(api.get_network_settings())
    check("network snapshot exposes heartbeat keys", "pingIntervalSec" in snapshot and "maxBackoffSec" in snapshot)
    check("network snapshot exposes port checks", "wsPortCheck" in snapshot and "httpPortCheck" in snapshot)

    conflict = json.loads(
        api.save_network_settings(json.dumps({"ws.port": 47825, "httpPort": 47825}))
    )
    check("identical WS/HTTP port rejected", conflict["ok"] is False and conflict["conflict"] is True)

    out_of_range = json.loads(api.check_port_conflict(80))
    check("port below 1024 rejected", out_of_range["valid"] is False)

    saved = json.loads(
        api.save_network_settings(
            json.dumps(
                {
                    "force": True,
                    "ws.port": 49002,
                    "link.pingIntervalSec": 999,
                    "link.pingTimeoutSec": 90,
                    "link.maxBackoffSec": 45,
                    "link.mdnsName": "TestShade",
                }
            )
        )
    )
    check("network settings save succeeds", saved["ok"] is True, str(saved.get("rejected")))
    check("ping interval clamped to 60", saved["applied"].get("link.pingIntervalSec") == 60)
    check("ws.port and link.port stay in sync", cfg["link"]["port"] == 49002 and cfg["ws"]["port"] == 49002)
    check("mDNS name applied", cfg["link"]["mdnsName"] == "TestShade")
    check(
        "port change marks restart required",
        "ws.port" in (saved.get("restartRequired") or []),
    )

    dnd.update_shell2_prefs({"notifyMonitorIndex": 99})
    cfg["notify"]["screenMode"] = "all"
    fallback = json.loads(api.get_notify_settings())
    check(
        "unplugged explicit monitor falls back to primary in UI",
        fallback["notify"]["screenMode"] == "primary" and fallback["notify"]["monitorIndex"] == -1,
    )

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.bind(("127.0.0.1", 0))
        free_port = int(probe.getsockname()[1])
    finally:
        probe.close()
    dnd.update_shell2_prefs({"httpPortRequested": free_port})
    http_srv = StateServer(cfg=config_schema.build_defaults(), db_path=":memory:")
    bound_port = http_srv.start()
    check("requested HTTP state port applied on start", bound_port == free_port)
    http_srv.stop()
    dnd.save_shell2_prefs(dnd.SHELL2_PREFS_DEFAULTS)

    cfg["token"] = "super-secret-token"
    cfg["ui"]["theme"] = "dark"
    backup_path = TEST_HOME / "settings-backup.json"
    exported = json.loads(api.export_settings_backup(str(backup_path), False))
    check("backup export succeeds", exported["ok"] is True and backup_path.is_file())
    written = json.loads(backup_path.read_text(encoding="utf-8"))
    check("backup token is redacted", written["config"]["token"] == "***REDACTED***")
    check("backup carries macros and appearance", "macros" in written and "appearance" in written)

    before_theme = cfg["ui"]["theme"]
    rejected = json.loads(
        api.import_settings_backup(
            json.dumps(
                {
                    "format": "phantomshade-backup-v1",
                    "config": {"ui": {"theme": "neon"}},
                }
            )
        )
    )
    check("invalid schema import rejected", rejected["ok"] is False)
    check("rejected import leaves config untouched", cfg["ui"]["theme"] == before_theme)

    restored = json.loads(
        api.import_settings_backup(
            json.dumps(
                {
                    "format": "phantomshade-backup-v1",
                    "config": {"ui": {"theme": "light"}},
                }
            )
        )
    )
    check("valid import accepted", restored["ok"] is True and cfg["ui"]["theme"] == "light")
    check("valid import reports restored key count", restored.get("restoredKeys", 0) >= 1)

    reset = json.loads(api.reset_settings_section("appearance"))
    check("appearance reset succeeds", reset["ok"] is True)
    check("appearance reset restores default theme", cfg["ui"]["theme"] == "dark")

    status = json.loads(api.get_onboarding_status())
    check("onboarding initially incomplete", status["completed"] is False)
    done = json.loads(api.complete_onboarding(False))
    check("onboarding completion persists", done["completed"] is True)
    check(
        "onboarding status reads back completed",
        json.loads(api.get_onboarding_status())["completed"] is True,
    )
    reset_ob = json.loads(api.reset_onboarding())
    check("onboarding reset allows replay", reset_ob["completed"] is False)

    check(
        "network restart-sensitive list cites ports and mDNS",
        {"ws.port", "ws.tls", "mdns.enabled", "link.mdnsName"}.issubset(
            set(settings_center_api.RESTART_SENSITIVE_NETWORK_KEYS)
        ),
    )
    flat = dict(settings_center_api._flatten_config_for_validation({"ui": {"theme": "dark"}, "token": "x"}))
    check("backup flatten keeps canonical schema paths", flat.get("ui.theme") == "dark")
    server._store.close()


def test_i18n_parity() -> None:
    section("C7 settings.* / pet.* / notify.* i18n parity")
    locales = ROOT / "ui" / "locales"
    for stem in ("settings", "pet", "notif"):
        en = _flat(json.loads((locales / f"{stem}.en.json").read_text(encoding="utf-8")))
        zh = _flat(json.loads((locales / f"{stem}.zh-TW.json").read_text(encoding="utf-8")))
        check(f"{stem} en/zh-TW key parity", set(en) == set(zh), f"en-only={sorted(set(en) - set(zh))[:4]} zh-only={sorted(set(zh) - set(en))[:4]}")
        check(f"{stem} bundle is non-empty", bool(en))
        check(f"{stem} bundle has no blank key names", all(k and not k.endswith(".") for k in en))

    settings_en = _flat(json.loads((locales / "settings.en.json").read_text(encoding="utf-8")))
    for key in (
        "settings.cat.CONNECTION",
        "settings.sec.network",
        "settings.sec.dnd_schedule",
        "settings.sec.backup_reset",
        "settings.search_empty_title",
        "settings.onboard_s1_title",
        "settings.hour12",
        "settings.preview_length",
    ):
        check(f"settings key present: {key}", key in settings_en)

    notif_en = _flat(json.loads((locales / "notif.en.json").read_text(encoding="utf-8")))
    for key in ("notify.screen_mode", "notify.screen_follow_mouse", "notify.mirror_mode", "notify.send_test"):
        check(f"notify key present: {key}", key in notif_en)

    pet_en = _flat(json.loads((locales / "pet.en.json").read_text(encoding="utf-8")))
    for key in ("pet.menu.open_main", "pet.menu.dnd_toggle", "pet.hover.title_clock"):
        check(f"pet key present: {key}", key in pet_en)

    app_en = _flat(json.loads((locales / "app.en.json").read_text(encoding="utf-8")))
    app_zh = _flat(json.loads((locales / "app.zh-TW.json").read_text(encoding="utf-8")))
    check("app en/zh-TW key parity (#91)", set(app_en) == set(app_zh))
    for key in ("tray.open_main", "tray.resident", "tray.dnd", "tray.tools", "tray.quit"):
        check(f"tray key present: {key}", key in app_en)

    check("locale bundle loader returns all namespaces", bool(i18n.load_all_bundles("en")))


def test_frontend_pure_functions() -> None:
    section("#16/#17-#20 front-end catalog & pet pure functions via Node")
    for name in ("toast.html", "widget_card.html", "mini_dock.html", "pet.html", "pet.js", "pet.css"):
        path = ROOT / "ui" / name
        check(f"Shell 2 UI asset exists: {name}", path.is_file() and path.stat().st_size > 1000)
    toast_src = (ROOT / "ui" / "toast.html").read_text(encoding="utf-8")
    check("toast exposes PhantomToast bridge", "PhantomToast" in toast_src and "sanitizeBgColor" in toast_src)
    widget_src = (ROOT / "ui" / "widget_card.html").read_text(encoding="utf-8")
    check("widget card has clock + drag hooks", "formatClock" in widget_src and "flushDrag" in widget_src)
    dock_src = (ROOT / "ui" / "mini_dock.html").read_text(encoding="utf-8")
    check("mini dock has edge + collapse hooks", "expandDock" in dock_src and "collapseDock" in dock_src)

    settings_js = (ROOT / "ui" / "pages" / "settings.js").as_posix()
    onboarding_js = (ROOT / "ui" / "pages" / "onboarding.js").as_posix()
    pet_js = (ROOT / "ui" / "pet.js").as_posix()
    script = f"""
const settings = require({json.dumps(settings_js)});
const onboarding = require({json.dumps(onboarding_js)});
const pet = require({json.dumps(pet_js)});
const ts = new Date(2026, 11, 7, 14, 30).getTime();
const out = {{
  categories: settings.CATEGORIES.length,
  catIds: settings.CATEGORIES.map(c => c.id),
  catalogComplete: settings.CATALOG.every(e => e.titleZh && e.titleEn && e.keywords && e.cat),
  searchBackoff: settings.searchSettings('backoff').map(e => e.id),
  searchWallpaper: settings.searchSettings('wallpaper').map(e => e.id),
  searchDnd: settings.searchSettings('dnd').map(e => e.id),
  searchNone: settings.searchSettings('zzzzzz').length,
  time24: settings.formatTimeSample(new Date(ts), false),
  time12: settings.formatTimeSample(new Date(ts), true),
  steps: onboarding.STEPS.length,
  showNew: onboarding.shouldAutoShow({{completed: false}}),
  showDone: onboarding.shouldAutoShow({{completed: true}}),
  scaleMax: pet.clampPetScale(9),
  scaleMin: pet.clampPetScale(0.1),
  wheelUp: pet.computeNextWheelScale(2.45, -1, 'continuous'),
  wheelDown: pet.computeNextWheelScale(0.55, 1, 'continuous'),
  radial6: pet.computeRadialPositions(6, 92).length,
  radial1: pet.computeRadialPositions(1, 92).length,
  clickDouble: pet.resolveClickAction('double', {{doubleClickAction: 'open_main'}}),
  clickMiddle: pet.resolveClickAction('middle', {{middleClickAction: 'toggle_dnd'}}),
  petTime12: pet.formatPetTime(ts, true),
  petTime24: pet.formatPetTime(ts, false)
}};
console.log(JSON.stringify(out));
"""
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    res = json.loads(proc.stdout)
    check("settings page exposes 6 categories", res["categories"] == 6)
    check(
        "6 categories are the promised ones",
        res["catIds"]
        == ["CONNECTION", "PET_FLOATING", "VOICE_MACRO", "NOTIFICATIONS", "APPEARANCE", "SYSTEM_ABOUT"],
    )
    check("every catalog entry has zh/en/keywords/category", res["catalogComplete"] is True)
    check("search 'backoff' finds network entry", "network_ports" in res["searchBackoff"])
    check("search 'wallpaper' finds background entry", "custom_bg" in res["searchWallpaper"])
    check("search 'dnd' finds quiet-hours entry", "dnd_schedule" in res["searchDnd"])
    check("unmatched search returns empty set", res["searchNone"] == 0)
    check("24-hour sample", res["time24"] == "14:30")
    check("12-hour sample", res["time12"] == "2:30 PM")
    check("onboarding has 4 steps", res["steps"] == 4)
    check("onboarding auto-shows when incomplete", res["showNew"] is True)
    check("onboarding stays hidden when completed", res["showDone"] is False)
    check("scale clamps at 250%", res["scaleMax"] == 2.5)
    check("scale clamps at 50%", res["scaleMin"] == 0.5)
    check("wheel zoom up clamps at 250%", res["wheelUp"] == 2.5)
    check("wheel zoom down clamps at 50%", res["wheelDown"] == 0.5)
    check("radial menu lays out 6 actions", res["radial6"] == 6)
    check("radial menu handles a single action", res["radial1"] == 1)
    check("double-click action resolves", res["clickDouble"] == "open_main")
    check("middle-click action resolves", res["clickMiddle"] == "toggle_dnd")
    check("pet history time honours 12-hour", res["petTime12"] == "2:30 PM")
    check("pet history time honours 24-hour", res["petTime24"] == "14:30")


def main() -> int:
    print("PhantomShade v0.8.0 Shell 2 acceptance suite")
    test_schema_keys()
    test_dnd_schedule()
    test_monitor_targeting()
    test_toast_and_mirror()
    test_state_server_pipeline()
    test_settings_network_and_backup()
    test_i18n_parity()
    test_frontend_pure_functions()
    print(f"\nResult: {PASS} passed / {FAIL} failed")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
