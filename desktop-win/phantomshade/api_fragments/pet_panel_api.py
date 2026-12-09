"""Shell 2 Floating Pet Interactions, Radial Menu, Widget Card, Mini Dock & Tray i18n API (#17-#20, #25, #26, #91, #92, #98)."""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from typing import Any, Callable

from .. import appearance as appearance_mod
from .. import config_schema, dnd, i18n, win32_utils
from ..config import data_dir, save_config
from ..ext import registry as ext_registry

log = logging.getLogger(__name__)

RADIAL_ACTION_CATALOG: tuple[str, ...] = (
    "open_main",
    "command",
    "dnd",
    "clickthrough",
    "history",
    "hide",
    "voice",
    "palette",
    "find_phone",
    "settings",
    "tools",
    "about",
    "widget_card",
    "mini_dock",
    "quit",
)

DEFAULT_RADIAL_ACTIONS: list[str] = [
    "open_main",
    "command",
    "dnd",
    "clickthrough",
    "history",
    "hide",
]

ALL_CLICK_ACTIONS: tuple[str, ...] = (
    "quick_menu",
    "open_main",
    "command_input",
    "toggle_voice",
    "toggle_click_through",
    "petting",
    "toggle_dnd",
    "open_palette",
    "open_chat",
    "none",
)

WIDGET_W = 240
WIDGET_H = 168
DOCK_COLLAPSED_W = 12
DOCK_COLLAPSED_H = 128
DOCK_EXPANDED_W = 360
DOCK_EXPANDED_H = 60


def normalize_radial_actions(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return list(DEFAULT_RADIAL_ACTIONS)
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        act = str(item or "").strip()
        if act in RADIAL_ACTION_CATALOG and act not in seen:
            seen.add(act)
            out.append(act)
    return out


def _format_clock(dt: datetime, hour12: bool) -> dict[str, str]:
    if hour12:
        h = dt.hour % 12 or 12
        ampm = "AM" if dt.hour < 12 else "PM"
        t_str = f"{h}:{dt.minute:02d} {ampm}"
    else:
        t_str = f"{dt.hour:02d}:{dt.minute:02d}"
    return {
        "time": t_str,
        "date": dt.strftime("%Y-%m-%d"),
        "weekday": dt.strftime("%a"),
    }


def _eval_pet_windows(api: Any, script: str) -> None:
    targets: list[Any] = []
    seen: set[int] = set()
    w = getattr(api, "window", None)
    if w is not None:
        seen.add(id(w))
        targets.append(w)
    pm = getattr(api, "pet_manager", None)
    if pm is not None and hasattr(pm, "active_windows"):
        try:
            for pw in pm.active_windows():
                if pw is not None and id(pw) not in seen:
                    seen.add(id(pw))
                    targets.append(pw)
        except Exception:
            pass
    for win in targets:
        fn = getattr(win, "evaluate_js", None)
        if callable(fn):
            try:
                fn(script)
            except Exception:
                log.debug("pet evaluate_js skipped", exc_info=True)


def _read_todos_summary() -> dict[str, int]:
    """Read optional local todos.json without creating files on read."""
    try:
        p = data_dir() / "todos.json"
        if not p.is_file():
            return {"pending": 0, "overdue": 0, "total": 0}
        raw = json.loads(p.read_text(encoding="utf-8"))
        items = raw.get("items", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        now_ms = int(time.time() * 1000)
        pending = [it for it in items if isinstance(it, dict) and not it.get("done") and not it.get("isDone")]
        overdue = [
            it for it in pending
            if int(it.get("dueAt") or 0) > 0 and int(it.get("dueAt") or 0) <= now_ms
        ]
        return {"pending": len(pending), "overdue": len(overdue), "total": len(items)}
    except Exception:
        return {"pending": 0, "overdue": 0, "total": 0}


def _read_phone_summary(api: Any) -> dict[str, Any]:
    ws = getattr(api, "ws", None) or (
        getattr(api.command_handler, "ws", None) if getattr(api, "command_handler", None) else None
    )
    client_count = int(getattr(ws, "client_count", 0) or 0) if ws else 0
    statuses = ws.get_device_statuses() if ws and hasattr(ws, "get_device_statuses") else {}
    rtt_summary = ws.get_rtt_summary() if ws and hasattr(ws, "get_rtt_summary") else {}
    device_name = ""
    battery = None
    charging = False
    rtt_ms = None
    if isinstance(statuses, dict) and statuses:
        first = next(iter(statuses.values()))
        if isinstance(first, dict):
            device_name = str(first.get("name") or first.get("deviceName") or "")
            if first.get("battery") is not None:
                battery = first.get("battery")
            elif first.get("batteryLevel") is not None:
                battery = first.get("batteryLevel")
            charging = bool(first.get("charging") or first.get("isCharging"))
    if isinstance(rtt_summary, dict) and rtt_summary:
        rtt_ms = rtt_summary.get("avgMs") or rtt_summary.get("lastMs")
    sys_bat = win32_utils.system_battery()
    return {
        "connected": client_count > 0,
        "clientCount": client_count,
        "deviceName": device_name,
        "battery": battery,
        "charging": charging,
        "rttMs": rtt_ms,
        "pcBattery": sys_bat,
    }


def build_phone_reaction_payload(
    event_kind: str,
    *,
    caller: str = "",
    device_name: str = "",
    duration_sec: int = 15,
) -> dict[str, Any]:
    """Build normalized desktop pet interaction hook payload for phone events (Issue #23)."""
    kind = str(event_kind or "").strip().lower()
    clean_caller = str(caller or "").strip()[:64]
    clean_device = str(device_name or "").strip()[:64]
    dur = max(3, min(30, int(duration_sec or 15)))
    if kind == "find_phone":
        dev_label = clean_device or i18n.tr("pet.hover.phone", default="Phone")
        msg = i18n.tr(
            "pet.phone.finding_bubble",
            default="📡 Ringing {device}… listen for the chime!",
            device=dev_label,
        )
        return {
            "type": "phone_reaction",
            "event": "find_phone",
            "badge": "📡",
            "deviceName": dev_label,
            "durationSec": dur,
            "durationMs": min(dur * 1000, 8000),
            "message": msg,
            "ts": int(time.time() * 1000),
        }
    if kind == "incoming_call":
        if clean_caller:
            msg = i18n.tr(
                "pet.phone.incoming_call_bubble",
                default="📞 Incoming call: {caller}",
                caller=clean_caller,
            )
        else:
            msg = i18n.tr(
                "pet.phone.incoming_call_unknown",
                default="📞 Phone is ringing (incoming call)!",
            )
        return {
            "type": "phone_reaction",
            "event": "incoming_call",
            "badge": "📞",
            "caller": clean_caller,
            "deviceName": clean_device,
            "durationSec": dur,
            "durationMs": min(dur * 1000, 12000),
            "message": msg,
            "ts": int(time.time() * 1000),
        }
    return {
        "type": "phone_reaction",
        "event": "call_ended",
        "badge": "",
        "caller": clean_caller,
        "deviceName": clean_device,
        "durationSec": 0,
        "durationMs": 0,
        "message": "",
        "ts": int(time.time() * 1000),
    }


def dispatch_phone_reaction(
    api: Any,
    event_kind: str,
    *,
    caller: str = "",
    device_name: str = "",
    duration_sec: int = 15,
) -> dict[str, Any]:
    """Store active phone reaction state for hover card and push hook to live pet windows."""
    payload = build_phone_reaction_payload(
        event_kind,
        caller=caller,
        device_name=device_name,
        duration_sec=duration_sec,
    )
    if api is not None:
        if payload["event"] == "call_ended":
            api._active_phone_event = None
        else:
            ttl = max(3, int(payload.get("durationSec") or 10))
            api._active_phone_event = {
                **payload,
                "expiresAt": time.time() + ttl,
            }
        raw = json.dumps(payload, ensure_ascii=False)
        _eval_pet_windows(
            api,
            f"window.Phantom && window.Phantom.onInteractionHook && window.Phantom.onInteractionHook({raw})",
        )
    return payload


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Attach Shell 2 pet interaction, radial menu, widget card, mini dock & tray i18n methods."""
    api._dispatch_phone_reaction = lambda kind, **kw: dispatch_phone_reaction(api, kind, **kw)

    def _build_pet_config(self) -> dict[str, Any]:
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        prefs = dnd.load_shell2_prefs()
        pet_cfg = cfg.get("pet", {}) if isinstance(cfg.get("pet"), dict) else {}
        loc = i18n.get_locale()

        radial = normalize_radial_actions(pet_cfg.get("radialActions"))
        if len(radial) < 4:
            radial = list(DEFAULT_RADIAL_ACTIONS)
        elif len(radial) > 6:
            radial = radial[:6]

        scale = float(config_schema.get_by_path(cfg, "appearance.scale", cfg.get("petScale", 1.0)) or 1.0)
        return {
            "residentEnabled": bool(pet_cfg.get("residentEnabled", True)),
            "hoverAction": str(pet_cfg.get("hoverAction", "connection_battery") or "connection_battery"),
            "hoverCustomText": str(prefs.get("hoverCustomText") or ""),
            "clickAction": str(prefs.get("clickActionExt") or pet_cfg.get("clickAction", "quick_menu") or "quick_menu"),
            "doubleClickAction": str(prefs.get("doubleClickActionExt") or pet_cfg.get("doubleClickAction", "command_input") or "command_input"),
            "middleClickAction": str(prefs.get("middleClickActionExt") or pet_cfg.get("middleClickAction", "toggle_dnd") or "toggle_dnd"),
            "radialActions": radial,
            "radialCatalog": list(RADIAL_ACTION_CATALOG),
            "scale": appearance_mod.clamp_scale(scale),
            "scaleMode": str(pet_cfg.get("scaleMode", "continuous") or "continuous"),
            "wheelRequiresCtrl": bool(prefs.get("wheelRequiresCtrl", True)),
            "hour12": bool(config_schema.get_by_path(cfg, "time.hour12", False)),
            "bubbleFontScale": float(config_schema.get_by_path(cfg, "ui.bubbleFontScale", 1.0) or 1.0),
            "bubbleTtlSec": int(config_schema.get_by_path(cfg, "bubble.ttlSec", 8) or 8),
            "dnd": bool(cfg.get("dnd", False)),
            "locale": loc,
            "i18nBundle": i18n.load_all_bundles(loc),
        }

    def get_pet_interaction_config(self) -> str:
        return json.dumps(_build_pet_config(self), ensure_ascii=False)

    def set_pet_interaction_prefs(self, patch_json: str) -> str:
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "payload must be an object"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        applied: dict[str, Any] = {}
        rejected: dict[str, str] = {}
        prefs_patch: dict[str, Any] = {}

        click_mapping = {
            "pet.clickAction": ("clickActionExt", "quick_menu"),
            "pet.doubleClickAction": ("doubleClickActionExt", "command_input"),
            "pet.middleClickAction": ("middleClickActionExt", "toggle_dnd"),
        }

        for raw_k, raw_v in patch.items():
            k = str(raw_k or "").strip()
            if k in ("pet.hoverCustomText", "hoverCustomText"):
                txt = str(raw_v or "").strip()[:120]
                prefs_patch["hoverCustomText"] = txt
                applied["pet.hoverCustomText"] = txt
            elif k in ("pet.wheelRequiresCtrl", "wheelRequiresCtrl"):
                prefs_patch["wheelRequiresCtrl"] = bool(raw_v)
                applied["pet.wheelRequiresCtrl"] = bool(raw_v)
            elif k in click_mapping:
                ext_key, safe_fallback = click_mapping[k]
                act = str(raw_v or "").strip()
                if act not in ALL_CLICK_ACTIONS:
                    rejected[k] = f"invalid action: {act}"
                    continue
                ok, _err, _coerced = config_schema.validate_value(k, act)
                if ok:
                    self.set_setting(k, act)
                    prefs_patch[ext_key] = ""
                else:
                    self.set_setting(k, safe_fallback)
                    prefs_patch[ext_key] = act
                applied[k] = act
            elif k == "pet.radialActions":
                norm = normalize_radial_actions(raw_v)
                if len(norm) < 4 or len(norm) > 6:
                    rejected[k] = "radialActions must contain 4 to 6 unique valid actions"
                    continue
                if self.set_setting("pet.radialActions", norm):
                    applied["pet.radialActions"] = norm
                else:
                    rejected[k] = "apply failed"
            elif k == "appearance.scale":
                clamped = appearance_mod.clamp_scale(raw_v)
                if self.set_setting("appearance.scale", clamped):
                    applied["appearance.scale"] = clamped
                else:
                    rejected[k] = "apply failed"
            else:
                canonical = config_schema.resolve_key(k)
                ok, err, coerced = config_schema.validate_value(canonical, raw_v)
                if not ok:
                    rejected[k] = err
                    continue
                if self.set_setting(canonical, coerced):
                    applied[canonical] = config_schema.get_by_path(self.cfg, canonical)
                else:
                    rejected[k] = "apply failed"

        if prefs_patch:
            dnd.update_shell2_prefs(prefs_patch)

        snap = _build_pet_config(self)
        _eval_pet_windows(
            self,
            f"window.Phantom && window.Phantom.onConfigChanged && window.Phantom.onConfigChanged({json.dumps(snap, ensure_ascii=False)})",
        )
        return json.dumps(
            {"ok": len(rejected) == 0, "applied": applied, "rejected": rejected, "config": snap},
            ensure_ascii=False,
        )

    def set_pet_scale_quick(self, scale: Any) -> str:
        val = appearance_mod.clamp_scale(scale)
        ok = self.set_setting("appearance.scale", val)
        pet_engine = getattr(self, "_pet_engine", None)
        if pet_engine is not None and isinstance(getattr(pet_engine, "appearance", None), dict):
            pet_engine.appearance["scale"] = val
            try:
                appearance_mod.save_appearance(pet_engine.appearance)
            except Exception:
                pass
        return json.dumps({"ok": bool(ok), "scale": val}, ensure_ascii=False)

    def get_pet_hover_info(self, action_override: str = "") -> str:
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        prefs = dnd.load_shell2_prefs()
        action = str(action_override or config_schema.get_by_path(cfg, "pet.hoverAction", "connection_battery") or "connection_battery").strip()
        hour12 = bool(config_schema.get_by_path(cfg, "time.hour12", False))
        srv = getattr(self, "server", None)

        if action == "none":
            return json.dumps({"action": "none", "visible": False}, ensure_ascii=False)

        if action == "connection_battery":
            phone = _read_phone_summary(self)
            bat = phone["battery"]
            pc_bat = phone["pcBattery"]
            if phone["connected"]:
                bat_str = f"{bat}%{' ⚡' if phone['charging'] else ''}" if bat is not None else i18n.tr("pet.hover.online", default="Online")
                line = f"{phone['deviceName'] or i18n.tr('pet.hover.phone', default='Phone')} · {bat_str}"
                if phone["rttMs"] is not None:
                    line += f" · {int(phone['rttMs'])}ms"
            else:
                if pc_bat.get("present") and int(pc_bat.get("percent", -1)) >= 0:
                    line = i18n.tr("pet.hover.waiting_pc_bat", default="Waiting for phone · PC {pct}%", pct=pc_bat["percent"])
                else:
                    line = i18n.tr("pet.hover.waiting_phone", default="Waiting for phone link")
            active_ev = getattr(self, "_active_phone_event", None)
            if isinstance(active_ev, dict) and float(active_ev.get("expiresAt", 0) or 0) > time.time():
                phone["phoneEvent"] = active_ev
                ev_kind = str(active_ev.get("event") or "")
                if ev_kind == "find_phone":
                    line += " · " + i18n.tr("pet.phone.hover_finding", default="📡 Ringing phone")
                elif ev_kind == "incoming_call":
                    caller = str(active_ev.get("caller") or "").strip()
                    if caller:
                        line += " · " + i18n.tr("pet.phone.hover_call_caller", default="📞 Call: {caller}", caller=caller)
                    else:
                        line += " · " + i18n.tr("pet.phone.hover_call", default="📞 Incoming call")
            else:
                if active_ev is not None:
                    self._active_phone_event = None
                phone["phoneEvent"] = None
            return json.dumps(
                {
                    "action": action,
                    "visible": True,
                    "title": i18n.tr("pet.hover.title_conn", default="Connection & Battery"),
                    "text": line,
                    "data": phone,
                },
                ensure_ascii=False,
            )

        if action == "latest_notif":
            last = srv.get_last_bubble() if srv and hasattr(srv, "get_last_bubble") else None
            if not last and srv:
                rows = srv.get_history(limit=1)
                last = rows[-1] if rows else None
            if last:
                dt = datetime.fromtimestamp(int(last.get("ts") or time.time() * 1000) / 1000.0)
                clk = _format_clock(dt, hour12)["time"]
                line = f"[{clk}] {last.get('text', '')}"
            else:
                line = i18n.tr("pet.hover.no_notif", default="No notifications yet")
            return json.dumps(
                {
                    "action": action,
                    "visible": True,
                    "title": i18n.tr("pet.hover.title_notif", default="Latest Notification"),
                    "text": line,
                    "data": last or {},
                },
                ensure_ascii=False,
            )

        if action == "today_stats":
            now_dt = datetime.now()
            day_start_ms = int(datetime(now_dt.year, now_dt.month, now_dt.day).timestamp() * 1000)
            today_notifs = 0
            if srv and hasattr(srv, "_store"):
                try:
                    today_notifs = int(srv._store.count_since(day_start_ms))
                except Exception:
                    today_notifs = 0
            cmd_count = len(cfg.get("commandHistory", []) or [])
            agent_tasks = srv.get_today_agent_tasks() if srv and hasattr(srv, "get_today_agent_tasks") else 0
            dnd_on = bool(srv.get_dnd_status().get("active")) if srv and hasattr(srv, "get_dnd_status") else bool(cfg.get("dnd"))
            line = i18n.tr(
                "pet.hover.stats_line",
                default="Notifs: {notifs} · Cmds: {cmds} · Tasks: {tasks}",
                notifs=today_notifs,
                cmds=cmd_count,
                tasks=agent_tasks,
            )
            return json.dumps(
                {
                    "action": action,
                    "visible": True,
                    "title": i18n.tr("pet.hover.title_stats", default="Today's Stats"),
                    "text": line,
                    "data": {
                        "todayNotifications": today_notifs,
                        "commandCount": cmd_count,
                        "todayAgentTasks": agent_tasks,
                        "dnd": dnd_on,
                    },
                },
                ensure_ascii=False,
            )

        if action == "agent_status":
            st = srv.get_last_state() if srv and hasattr(srv, "get_last_state") else {"state": "idle", "message": "", "title": ""}
            st_name = str(st.get("state") or "idle")
            st_label = i18n.tr(f"pet.state.{st_name}", default=st_name)
            msg = str(st.get("message") or st.get("title") or "").strip()
            line = f"{st_label}" + (f" · {msg}" if msg else "")
            return json.dumps(
                {
                    "action": action,
                    "visible": True,
                    "title": i18n.tr("pet.hover.title_agent", default="AI Agent Status"),
                    "text": line,
                    "data": st,
                },
                ensure_ascii=False,
            )

        if action == "clock_date":
            clk = _format_clock(datetime.now(), hour12)
            return json.dumps(
                {
                    "action": action,
                    "visible": True,
                    "title": i18n.tr("pet.hover.title_clock", default="Clock & Date"),
                    "text": f"{clk['time']} · {clk['date']} ({clk['weekday']})",
                    "data": clk,
                },
                ensure_ascii=False,
            )

        motto = str(prefs.get("hoverCustomText") or "").strip() or i18n.tr(
            "pet.hover.default_motto", default="Always here beside your workspace 👻"
        )
        return json.dumps(
            {
                "action": "custom_text",
                "visible": True,
                "title": i18n.tr("pet.hover.title_motto", default="Note"),
                "text": motto,
                "data": {"text": motto},
            },
            ensure_ascii=False,
        )

    def move_pet_to_target_screen(self) -> str:
        """Reposition pet window onto the configured notification/target monitor (#21)."""
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        prefs = dnd.load_shell2_prefs()
        monitors = win32_utils.enumerate_monitors()
        screen_mode = str(config_schema.get_by_path(cfg, "notify.screenMode", "primary") or "primary")
        raw_idx = int(prefs.get("notifyMonitorIndex", -1))
        mon = win32_utils.resolve_target_monitor(
            screen_mode,
            screen_index=(raw_idx if raw_idx >= 0 else None),
            monitors=monitors,
        )
        l, t, r, b = [int(v) for v in mon["work"]]
        w, h = 260, 340
        hwnd = win32_utils.hwnd_of(getattr(self, "window", None))
        if hwnd:
            try:
                _x, _y, rw, rh = win32_utils.get_window_rect(hwnd)
                if rw > 0 and rh > 0:
                    w, h = rw, rh
            except Exception:
                pass
        nx = max(l, min(l + (r - l) * 2 // 3 - w // 2, max(l, r - w)))
        ny = max(t, min(t + (b - t) * 2 // 3 - h // 2, max(t, b - h)))
        if hwnd:
            win32_utils.move_window_to(hwnd, nx, ny)
        cfg["x"], cfg["y"] = nx, ny
        save_config(cfg)
        return json.dumps({"ok": True, "x": nx, "y": ny, "monitor": mon}, ensure_ascii=False)

    # ── #25 Today Widget Card ─────────────────────────────────
    def _build_widget_state(self) -> dict[str, Any]:
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        prefs = dnd.load_shell2_prefs()
        srv = getattr(self, "server", None)
        phone = _read_phone_summary(self)
        todos = _read_todos_summary()
        now_dt = datetime.now()
        day_start_ms = int(datetime(now_dt.year, now_dt.month, now_dt.day).timestamp() * 1000)
        today_notifs = 0
        if srv and hasattr(srv, "_store"):
            try:
                today_notifs = int(srv._store.count_since(day_start_ms))
            except Exception:
                today_notifs = 0
        last_bubble = srv.get_last_bubble() if srv and hasattr(srv, "get_last_bubble") else None
        agent_tasks = srv.get_today_agent_tasks() if srv and hasattr(srv, "get_today_agent_tasks") else 0
        agent_state = srv.get_last_state() if srv and hasattr(srv, "get_last_state") else {"state": "idle"}
        loc = i18n.get_locale()

        return {
            "enabled": bool(prefs.get("widgetCardEnabled", False)),
            "locked": bool(prefs.get("widgetCardLocked", False)),
            "pinned": bool(prefs.get("widgetCardPinned", True)),
            "x": prefs.get("widgetCardX"),
            "y": prefs.get("widgetCardY"),
            "hour12": bool(config_schema.get_by_path(cfg, "time.hour12", False)),
            "locale": loc,
            "i18nBundle": i18n.load_all_bundles(loc),
            "phone": phone,
            "todos": todos,
            "todayNotifications": today_notifs,
            "unreadCount": today_notifs,
            "latestNotif": last_bubble or {},
            "todayAgentTasks": agent_tasks,
            "agentState": agent_state,
        }

    def open_widget_card(self) -> str:
        dnd.update_shell2_prefs({"widgetCardEnabled": True})
        prefs = dnd.load_shell2_prefs()
        win = None
        aux_open = getattr(self, "on_open_aux_window", None)
        if callable(aux_open):
            try:
                win = aux_open("widget_card")
            except Exception:
                log.debug("on_open_aux_window('widget_card') failed", exc_info=True)
        if win is None and hasattr(self, "aux_windows"):
            win = self.aux_windows.get("widget_card")

        monitors = win32_utils.enumerate_monitors()
        primary = next((m for m in monitors if m.get("primary")), monitors[0])
        pl, pt, pr, pb = primary["work"]
        sx = prefs.get("widgetCardX")
        sy = prefs.get("widgetCardY")
        if sx is None or sy is None:
            sx = max(pl, pr - WIDGET_W - 24)
            sy = max(pt, pb - WIDGET_H - 96)
        nx, ny = win32_utils.clamp_to_monitors(int(sx), int(sy), WIDGET_W, WIDGET_H, monitors=monitors)

        if win is not None:
            hwnd = win32_utils.hwnd_of(win)
            if hwnd:
                win32_utils.resize_window_to(hwnd, nx, ny, WIDGET_W, WIDGET_H)
                win32_utils.set_window_topmost(hwnd, bool(prefs.get("widgetCardPinned", True)))
        return json.dumps({"ok": True, "x": nx, "y": ny, "state": _build_widget_state(self)}, ensure_ascii=False)

    def close_widget_card(self) -> bool:
        dnd.update_shell2_prefs({"widgetCardEnabled": False})
        win = getattr(self, "aux_windows", {}).get("widget_card") if hasattr(self, "aux_windows") else None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                try:
                    win.hide()
                except Exception:
                    pass
            if hasattr(self, "aux_windows"):
                self.aux_windows.pop("widget_card", None)
        return True

    def get_widget_card_state(self) -> str:
        return json.dumps(_build_widget_state(self), ensure_ascii=False)

    def set_widget_card_prefs(self, patch_json: str) -> str:
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "payload must be object"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})

        prefs_patch: dict[str, Any] = {}
        for k in ("widgetCardEnabled", "widgetCardLocked", "widgetCardPinned", "widgetCardX", "widgetCardY"):
            if k in patch:
                prefs_patch[k] = patch[k]
        if "enabled" in patch:
            prefs_patch["widgetCardEnabled"] = bool(patch["enabled"])
        if "locked" in patch:
            prefs_patch["widgetCardLocked"] = bool(patch["locked"])
        if "pinned" in patch:
            prefs_patch["widgetCardPinned"] = bool(patch["pinned"])

        updated = dnd.update_shell2_prefs(prefs_patch)
        if "widgetCardEnabled" in prefs_patch:
            if updated["widgetCardEnabled"]:
                self.open_widget_card()
            else:
                self.close_widget_card()
        elif "widgetCardPinned" in prefs_patch:
            win = getattr(self, "aux_windows", {}).get("widget_card") if hasattr(self, "aux_windows") else None
            if win is not None:
                hwnd = win32_utils.hwnd_of(win)
                if hwnd:
                    win32_utils.set_window_topmost(hwnd, bool(updated["widgetCardPinned"]))
        return json.dumps({"ok": True, "state": _build_widget_state(self)}, ensure_ascii=False)

    def drag_aux_window(self, win_id: str, dx: float, dy: float) -> str:
        wid = str(win_id or "").strip()
        win = getattr(self, "aux_windows", {}).get(wid) if hasattr(self, "aux_windows") else None
        if win is None and wid == "mini_dock":
            win = getattr(self, "mini_dock_window", None)
        if win is None:
            return json.dumps({"ok": False, "x": 0, "y": 0})
        hwnd = win32_utils.hwnd_of(win)
        if not hwnd:
            return json.dumps({"ok": False, "x": 0, "y": 0})
        try:
            nx, ny = win32_utils.move_window_by(hwnd, int(dx), int(dy))
            return json.dumps({"ok": True, "x": nx, "y": ny})
        except Exception:
            return json.dumps({"ok": False, "x": 0, "y": 0})

    def drag_aux_window_end(self, win_id: str) -> str:
        wid = str(win_id or "").strip()
        win = getattr(self, "aux_windows", {}).get(wid) if hasattr(self, "aux_windows") else None
        if win is None and wid == "mini_dock":
            win = getattr(self, "mini_dock_window", None)
        if win is None:
            return json.dumps({"ok": False})
        hwnd = win32_utils.hwnd_of(win)
        if not hwnd:
            return json.dumps({"ok": False})
        try:
            x, y, _w, _h = win32_utils.get_window_rect(hwnd)
            if wid == "widget_card":
                dnd.update_shell2_prefs({"widgetCardX": x, "widgetCardY": y})
            elif wid == "mini_dock":
                dnd.update_shell2_prefs({"miniDockY": y})
            return json.dumps({"ok": True, "x": x, "y": y})
        except Exception:
            return json.dumps({"ok": False})

    # ── #26 & #98 Mini Dock Edge-Snap & Macros ───────────────
    def get_dock_state_v2(self) -> str:
        base: dict[str, Any] = {}
        try:
            base = json.loads(self.get_dock_state())
        except Exception:
            base = {}
        prefs = dnd.load_shell2_prefs()
        cfg = self.cfg if isinstance(self.cfg, dict) else {}
        loc = i18n.get_locale()
        macros: list[dict[str, Any]] = []
        try:
            from ..macro_engine import MacroStore

            macros = [
                {"id": m.get("id", ""), "name": m.get("name", ""), "trigger": m.get("trigger", "")}
                for m in MacroStore().get_macros()
                if m.get("enabled", True)
            ][:4]
        except Exception:
            macros = []
        pet_win = getattr(self, "window", None)
        base.update(
            {
                "petResident": bool(config_schema.get_by_path(cfg, "pet.residentEnabled", True)),
                "petVisible": bool(pet_win is not None and getattr(pet_win, "shown", True)),
                "edge": str(prefs.get("miniDockEdge", "right") or "right"),
                "y": prefs.get("miniDockY"),
                "autoCollapse": bool(prefs.get("miniDockAutoCollapse", True)),
                "pinned": bool(prefs.get("miniDockPinned", False)),
                "macros": macros,
                "locale": loc,
                "i18nBundle": i18n.load_all_bundles(loc),
            }
        )
        return json.dumps(base, ensure_ascii=False)

    def mini_dock_set_layout(self, collapsed: bool, edge: str = "") -> str:
        prefs = dnd.load_shell2_prefs()
        monitors = win32_utils.enumerate_monitors()
        use_edge = str(edge or prefs.get("miniDockEdge") or "right").strip().lower()
        if use_edge not in dnd.VALID_DOCK_EDGES:
            use_edge = "right"

        is_col = bool(collapsed)
        w = DOCK_COLLAPSED_W if is_col else DOCK_EXPANDED_W
        h = DOCK_COLLAPSED_H if is_col else DOCK_EXPANDED_H

        win = getattr(self, "mini_dock_window", None) or (
            getattr(self, "aux_windows", {}).get("mini_dock") if hasattr(self, "aux_windows") else None
        )
        cur_x, cur_y = 0, prefs.get("miniDockY")
        if win is not None:
            hwnd = win32_utils.hwnd_of(win)
            if hwnd:
                try:
                    rx, ry, _rw, _rh = win32_utils.get_window_rect(hwnd)
                    cur_x = rx
                    if cur_y is None:
                        cur_y = ry
                except Exception:
                    pass
        if cur_y is None:
            primary = next((m for m in monitors if m.get("primary")), monitors[0])
            pt, pb = primary["work"][1], primary["work"][3]
            cur_y = pt + max(24, (pb - pt - h) // 2)

        nx, ny, snapped_edge = win32_utils.snap_dock_to_edge(
            int(cur_x), int(cur_y), w, h, edge=use_edge, monitors=monitors
        )
        if win is not None:
            hwnd = win32_utils.hwnd_of(win)
            if hwnd:
                win32_utils.resize_window_to(hwnd, nx, ny, w, h)
        dnd.update_shell2_prefs({"miniDockEdge": snapped_edge, "miniDockY": ny})
        return json.dumps(
            {"ok": True, "collapsed": is_col, "edge": snapped_edge, "x": nx, "y": ny, "width": w, "height": h},
            ensure_ascii=False,
        )

    def mini_dock_set_prefs(self, patch_json: str) -> str:
        try:
            patch = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(patch, dict):
                return json.dumps({"ok": False, "error": "payload must be object"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)})
        prefs_patch: dict[str, Any] = {}
        for src_k, dst_k in (
            ("edge", "miniDockEdge"),
            ("miniDockEdge", "miniDockEdge"),
            ("autoCollapse", "miniDockAutoCollapse"),
            ("miniDockAutoCollapse", "miniDockAutoCollapse"),
            ("pinned", "miniDockPinned"),
            ("miniDockPinned", "miniDockPinned"),
        ):
            if src_k in patch:
                prefs_patch[dst_k] = patch[src_k]
        updated = dnd.update_shell2_prefs(prefs_patch)
        return json.dumps({"ok": True, "prefs": updated}, ensure_ascii=False)

    # ── #91 Tray Menu Rebuild & Preview ──────────────────────
    def rebuild_tray_menu(self) -> bool:
        fn = getattr(self, "on_tray_rebuild", None)
        if callable(fn):
            try:
                fn()
                return True
            except Exception:
                log.debug("rebuild_tray_menu failed", exc_info=True)
        return False

    def get_tray_menu_preview(self, locale: str = "") -> str:
        loc = i18n.normalize_locale(locale) if locale else i18n.get_locale()
        tools = [
            {
                "id": d.ext_id,
                "title": d.resolved_title(locale=loc),
                "url": d.window_url or "",
            }
            for d in ext_registry.list_all()
            if d.window_url or d.page_id
        ]
        items = [
            {"id": "open_main", "label": i18n.tr("tray.open_main", default="Open PhantomShade", locale=loc)},
            {"id": "resident", "label": i18n.tr("tray.resident", default="Floating Pet Resident", locale=loc)},
            {"id": "show_pet", "label": i18n.tr("tray.show_pet", default="Show Floating Pet", locale=loc)},
            {"id": "hide_pet", "label": i18n.tr("tray.hide_pet", default="Hide Floating Pet", locale=loc)},
            {"id": "mute_mic", "label": i18n.tr("tray.mute_mic", default="Mute Microphone", locale=loc)},
            {"id": "click_through", "label": i18n.tr("tray.click_through", default="Click-Through", locale=loc)},
            {"id": "dnd", "label": i18n.tr("tray.dnd", default="Do Not Disturb", locale=loc)},
            {"id": "disconnect_phone", "label": i18n.tr("tray.disconnect_phone", default="Disconnect Phone", locale=loc)},
            {"id": "palette", "label": i18n.tr("tray.palette", default="Command Palette", locale=loc)},
            {"id": "mini_dock", "label": i18n.tr("tray.mini_dock", default="Mini Control Dock", locale=loc)},
            {"id": "tools", "label": i18n.tr("tray.tools", default="Tools", locale=loc), "children": tools},
            {"id": "autostart", "label": i18n.tr("tray.autostart", default="Start with Windows", locale=loc)},
            {"id": "check_update", "label": i18n.tr("tray.check_update", default="Check for Updates", locale=loc)},
            {"id": "about", "label": i18n.tr("tray.about", default="About", locale=loc)},
            {"id": "quit", "label": i18n.tr("tray.quit", default="Quit PhantomShade", locale=loc)},
        ]
        return json.dumps({"locale": loc, "items": items}, ensure_ascii=False)

    for fn_name, fn in (
        ("get_pet_interaction_config", get_pet_interaction_config),
        ("set_pet_interaction_prefs", set_pet_interaction_prefs),
        ("set_pet_scale_quick", set_pet_scale_quick),
        ("get_pet_hover_info", get_pet_hover_info),
        ("move_pet_to_target_screen", move_pet_to_target_screen),
        ("open_widget_card", open_widget_card),
        ("close_widget_card", close_widget_card),
        ("get_widget_card_state", get_widget_card_state),
        ("set_widget_card_prefs", set_widget_card_prefs),
        ("drag_aux_window", drag_aux_window),
        ("drag_aux_window_end", drag_aux_window_end),
        ("get_dock_state_v2", get_dock_state_v2),
        ("mini_dock_set_layout", mini_dock_set_layout),
        ("mini_dock_set_prefs", mini_dock_set_prefs),
        ("rebuild_tray_menu", rebuild_tray_menu),
        ("get_tray_menu_preview", get_tray_menu_preview),
    ):
        register(fn_name, fn)
