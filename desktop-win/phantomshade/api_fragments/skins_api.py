"""Skin Studio, Character Ecosystem, Multi-Pet Slots & Interaction Hooks JS-bridge fragment (Contract C3 / #31-#44).

Exposes `studio_*` methods onto `PetApi` via `register(name, fn)` without touching `api.py`
or `main.py`, and lazily coordinates with `SkinEngine`, `PetWindowManager`, `CompanionMonitor`,
and `TtsEngine`.
"""
from __future__ import annotations

import base64
import copy
import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

from .. import i18n
from ..config import data_dir, exports_dir, save_config
from ..pet_behavior import (
    EFFECTS_DEFAULTS,
    AudioRhythmController,
    EdgeProbeController,
    HealthReminderScheduler,
    InteractionHookEngine,
    PersonaQuoteDispatcher,
    sanitize_effects_config,
)
from ..pet_win32_ext import smooth_move_window
from ..skin_engine import (
    SkinEngine,
    SkinValidationError,
    export_skin_template,
    inspect_image_asset,
)
from ..tts_engine import list_system_voices, normalize_tts_profile
from ..win32_utils import get_work_area, hwnd_of, is_fullscreen_active

log = logging.getLogger(__name__)


def _studio_state_path() -> Path:
    return data_dir() / "skin_studio_state.json"


def _default_studio_state() -> dict[str, Any]:
    return {
        "effects": dict(EFFECTS_DEFAULTS),
        "interactions": {
            "gazeEnabled": True,
            "maxAngleDeg": 12.0,
            "proximityMode": "wave",
        },
        "probe": {
            "enabled": False,
            "peekRatio": 0.45,
            "rehideDelaySec": 4.0,
        },
        "rhythm": {
            "enabled": False,
            "sensitivity": 1.0,
        },
        "health": {
            "waterEnabled": False,
            "waterIntervalMin": 45,
            "stretchEnabled": False,
            "stretchIntervalMin": 30,
        },
        "search": {
            "engine": "google",
        },
    }


class _StudioRuntime:
    """Lazy stateful coordinator bound per `PetApi` instance."""

    def __init__(self, api: Any) -> None:
        self.api = api
        self._lock = threading.RLock()
        self._fallback_skin_engine: SkinEngine | None = None
        self._fallback_health = HealthReminderScheduler()
        self._quote_dispatcher = PersonaQuoteDispatcher()
        self.state = self._load_state()
        # Sync config effects/search defaults into api.cfg
        cfg = getattr(api, "cfg", None)
        if isinstance(cfg, dict):
            eff = sanitize_effects_config(cfg.get("effects"), base=self.state.get("effects"))
            self.state["effects"] = eff
            cfg["effects"] = dict(eff)
            search_cfg = cfg.get("search")
            if isinstance(search_cfg, dict) and search_cfg.get("engine") in ("google", "duckduckgo"):
                self.state["search"]["engine"] = search_cfg["engine"]
            else:
                cfg["search"] = dict(self.state["search"])

        inter_cfg = self.state.get("interactions") or {}
        self.interactions = InteractionHookEngine(
            gaze_enabled=bool(inter_cfg.get("gazeEnabled", True)),
            max_angle_deg=float(inter_cfg.get("maxAngleDeg", 12.0)),
            proximity_mode=str(inter_cfg.get("proximityMode", "wave")),
        )
        probe_cfg = self.state.get("probe") or {}
        self.probe = EdgeProbeController(
            enabled=bool(probe_cfg.get("enabled", False)),
            peek_ratio=float(probe_cfg.get("peekRatio", 0.45)),
            rehide_delay_sec=float(probe_cfg.get("rehideDelaySec", 4.0)),
        )
        rhythm_cfg = self.state.get("rhythm") or {}
        self.rhythm = AudioRhythmController(
            enabled=bool(rhythm_cfg.get("enabled", False)),
            sensitivity=float(rhythm_cfg.get("sensitivity", 1.0)),
            on_frame=self._on_rhythm_frame,
        )

    def _load_state(self) -> dict[str, Any]:
        base = _default_studio_state()
        p = _studio_state_path()
        try:
            if p.is_file():
                raw = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for sect in base:
                        if isinstance(raw.get(sect), dict):
                            base[sect].update(raw[sect])
        except Exception:
            log.debug("failed reading skin_studio_state.json", exc_info=True)
        return base

    def _save_state(self) -> None:
        p = _studio_state_path()
        tmp: Path | None = None
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix="studiostate.", suffix=".tmp", dir=str(p.parent))
            tmp = Path(tmp_name)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(self.state, ensure_ascii=False, indent=2))
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp, p)
            tmp = None
        except Exception:
            log.debug("failed saving skin_studio_state.json", exc_info=True)
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass

    def tts_engine(self) -> Any:
        ch = getattr(self.api, "command_handler", None)
        return getattr(ch, "tts_engine", None) if ch is not None else None

    def skin_engine(self) -> SkinEngine:
        pet_eng = getattr(self.api, "_pet_engine", None)
        if pet_eng is not None and getattr(pet_eng, "skin_engine", None) is not None:
            se = pet_eng.skin_engine
            tts = self.tts_engine()
            if tts is not None and getattr(se, "_tts_engine", None) is None and hasattr(se, "bind_tts_engine"):
                se.bind_tts_engine(tts)
            return se
        if self._fallback_skin_engine is None:
            self._fallback_skin_engine = SkinEngine(tts_engine=self.tts_engine())
        return self._fallback_skin_engine

    def health_scheduler(self) -> HealthReminderScheduler:
        pet_eng = getattr(self.api, "_pet_engine", None)
        comp = getattr(pet_eng, "companion", None) if pet_eng is not None else None
        if comp is not None and getattr(comp, "health", None) is not None:
            return comp.health
        return self._fallback_health

    def push_hook(self, payload: dict[str, Any], slot: int | None = None) -> None:
        mgr = getattr(self.api, "pet_manager", None)
        if mgr is not None and hasattr(mgr, "push_interaction_hook"):
            mgr.push_interaction_hook(payload, slot=slot)
            return
        win = getattr(self.api, "window", None)
        if win is not None and hasattr(win, "evaluate_js"):
            try:
                raw = json.dumps(payload, ensure_ascii=False)
                win.evaluate_js(
                    f"window.Phantom && window.Phantom.onInteractionHook && window.Phantom.onInteractionHook({raw})"
                )
            except Exception:
                pass

    def _on_rhythm_frame(self, frame: dict[str, Any]) -> None:
        self.push_hook({"type": "rhythm", "frame": frame}, slot=1)

    def push_reminder_bubble(self, ev: dict[str, Any]) -> None:
        msg = str(ev.get("message") or "").strip()
        if not msg:
            return
        srv = getattr(self.api, "server", None)
        if srv is not None and hasattr(srv, "push_bubble"):
            srv.push_bubble(msg, "info", 12000, bypass_dnd=False)
        self.push_hook({"type": "health_reminder", "reminder": ev}, slot=1)


def _parse_json_obj(raw: Any) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("Expected JSON object")


def install(api: Any, register: Callable[[str, Callable[..., Any]], None]) -> None:
    """Attach Shell 3 `studio_*` bridge methods onto `PetApi`."""
    rt = _StudioRuntime(api)
    api._skins_studio_runtime = rt

    # Sync persisted health settings into health scheduler
    h_cfg = rt.state.get("health") or {}
    rt.health_scheduler().configure(
        water_enabled=bool(h_cfg.get("waterEnabled", False)),
        water_interval_min=int(h_cfg.get("waterIntervalMin", 45)),
        stretch_enabled=bool(h_cfg.get("stretchEnabled", False)),
        stretch_interval_min=int(h_cfg.get("stretchIntervalMin", 30)),
    )

    def studio_get_bootstrap(self) -> str:
        se = rt.skin_engine()
        pet_eng = getattr(self, "_pet_engine", None)
        app_data = (
            dict(pet_eng.appearance)
            if pet_eng is not None and isinstance(getattr(pet_eng, "appearance", None), dict)
            else {"activeSkin": se.get_active_skin_id(), "scale": 1.0}
        )
        pomo = (
            pet_eng.companion.pomodoro.snapshot()
            if pet_eng is not None and getattr(pet_eng, "companion", None) is not None
            else {"phase": "idle", "paused": False, "remainingSec": 1500, "focusMin": 25, "breakMin": 5, "completedFocus": 0}
        )
        mgr = getattr(self, "pet_manager", None)
        slots = mgr.get_all_slot_configs() if mgr is not None and hasattr(mgr, "get_all_slot_configs") else []
        payload = {
            "ok": True,
            "locale": i18n.get_locale(),
            "activeSkinId": se.get_active_skin_id(),
            "activeSkin": se.get_skin(),
            "skins": se.list_skins(),
            "appearance": app_data,
            "slots": slots,
            "effects": dict(rt.state["effects"]),
            "interactions": rt.interactions.snapshot(),
            "probe": rt.probe.snapshot(),
            "rhythm": rt.rhythm.snapshot(),
            "health": rt.health_scheduler().snapshot(),
            "pomodoro": pomo,
            "search": dict(rt.state["search"]),
            "voices": list_system_voices(),
        }
        return json.dumps(payload, ensure_ascii=False)

    # ── #31 / #32 Gallery & Library Management ────────────────

    def studio_list_skins(self, filter_json: str = "") -> str:
        se = rt.skin_engine()
        try:
            flt = _parse_json_obj(filter_json)
        except Exception:
            flt = {}
        items = se.list_skins(
            category=str(flt.get("category") or "all"),
            query=str(flt.get("query") or ""),
            tag=str(flt.get("tag") or ""),
            include_disabled=bool(flt.get("includeDisabled", True)),
        )
        return json.dumps(items, ensure_ascii=False)

    def studio_get_skin_detail(self, pack_id: str = "") -> str:
        se = rt.skin_engine()
        pid = str(pack_id or "").strip() or None
        skin = se.get_skin(pid)
        return json.dumps(skin, ensure_ascii=False)

    def studio_get_skin_svg(self, pack_id: str = "", state_name: str = "idle") -> str:
        se = rt.skin_engine()
        pid = str(pack_id or "").strip() or None
        st = str(state_name or "idle").strip() or "idle"
        svg = se.get_svg_text(pid, st)
        return json.dumps({"ok": svg is not None, "svg": svg or ""}, ensure_ascii=False)

    def studio_apply_skin(self, pack_id: str, slot: int = 1) -> str:
        se = rt.skin_engine()
        s_idx = max(1, min(3, int(slot or 1)))
        pid = str(pack_id or "default").strip() or "default"
        if s_idx == 1:
            pet_eng = getattr(self, "_pet_engine", None)
            if pet_eng is not None and hasattr(pet_eng, "set_active_skin"):
                res = json.loads(pet_eng.set_active_skin(pid))
                skin = res.get("skin") or se.get_skin(pid)
            else:
                skin = se.set_active_skin(pid)
            mgr = getattr(self, "pet_manager", None)
            if mgr is not None and hasattr(mgr, "configure_slot"):
                mgr.configure_slot(1, {"skinId": skin["id"]}, skin_engine=se, materialize=False)
            return json.dumps({"ok": True, "slot": 1, "skin": skin}, ensure_ascii=False)

        mgr = getattr(self, "pet_manager", None)
        if mgr is not None and hasattr(mgr, "configure_slot"):
            scfg = mgr.configure_slot(s_idx, {"skinId": pid}, skin_engine=se)
            return json.dumps({"ok": True, "slot": s_idx, "slotConfig": scfg}, ensure_ascii=False)
        return json.dumps({"ok": False, "error": "PetWindowManager unavailable"})

    def studio_toggle_favorite(self, pack_id: str) -> str:
        se = rt.skin_engine()
        try:
            fav = se.toggle_favorite(str(pack_id or ""))
            return json.dumps({"ok": True, "packId": pack_id, "favorite": fav}, ensure_ascii=False)
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_set_disabled(self, pack_id: str, disabled: bool) -> str:
        se = rt.skin_engine()
        try:
            skin = se.set_disabled(str(pack_id or ""), bool(disabled))
            return json.dumps(
                {"ok": True, "skin": skin, "activeSkinId": se.get_active_skin_id()},
                ensure_ascii=False,
            )
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_set_default_skin(self, pack_id: str) -> str:
        se = rt.skin_engine()
        try:
            skin = se.set_default_skin(str(pack_id or ""))
            pet_eng = getattr(self, "_pet_engine", None)
            if pet_eng is not None and hasattr(pet_eng, "set_active_skin"):
                pet_eng.set_active_skin(skin["id"])
            return json.dumps({"ok": True, "skin": skin}, ensure_ascii=False)
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_update_skin_meta(self, pack_id: str, meta_json: str) -> str:
        se = rt.skin_engine()
        try:
            meta = _parse_json_obj(meta_json)
            skin = se.update_skin_meta(
                str(pack_id or ""),
                name=meta.get("name"),
                tags=meta.get("tags"),
            )
            return json.dumps({"ok": True, "skin": skin}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_delete_skin(self, pack_id: str) -> str:
        se = rt.skin_engine()
        try:
            deleted = se.delete_skin(str(pack_id or ""))
            pet_eng = getattr(self, "_pet_engine", None)
            if pet_eng is not None:
                pet_eng.appearance["activeSkin"] = se.get_active_skin_id()
            return json.dumps(
                {"ok": deleted, "activeSkinId": se.get_active_skin_id()},
                ensure_ascii=False,
            )
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    # ── #33 / #44 Asset Inspection, Builder & Template Export ─

    def studio_import_dialog(self, kind: str = "zip") -> str:
        se = rt.skin_engine()
        win = getattr(self, "main_window", None) or getattr(self, "window", None)
        if win is None or not hasattr(win, "create_file_dialog"):
            return json.dumps({"ok": False, "error": "File dialog unavailable in this runtime"})
        try:
            import webview

            if kind == "folder":
                selected = win.create_file_dialog(webview.FOLDER_DIALOG)
            else:
                selected = win.create_file_dialog(
                    webview.OPEN_DIALOG,
                    allow_multiple=False,
                    file_types=("Skin Pack (*.zip)", "All files (*.*)"),
                )
            if not selected:
                return json.dumps({"ok": False, "cancelled": True})
            chosen = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
            skin = se.import_folder(chosen) if kind == "folder" else se.import_zip(chosen)
            return json.dumps({"ok": True, "skin": skin}, ensure_ascii=False)
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
        except Exception as exc:
            log.exception("studio_import_dialog failed")
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_inspect_asset(self, payload_json: str) -> str:
        try:
            req = _parse_json_obj(payload_json)
            filename = str(req.get("filename") or "")
            if req.get("path"):
                res = inspect_image_asset(str(req["path"]), filename=filename)
            elif req.get("dataBase64"):
                b64 = str(req["dataBase64"])
                if "," in b64 and b64.startswith("data:"):
                    b64 = b64.split(",", 1)[1]
                raw = base64.b64decode(b64, validate=True)
                res = inspect_image_asset(raw, filename=filename or "upload.png")
            else:
                res = {"ok": False, "error": "Provide path or dataBase64"}
            return json.dumps(res, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": f"Asset inspection failed: {exc}"}, ensure_ascii=False)

    def studio_create_skin_from_assets(self, payload_json: str) -> str:
        se = rt.skin_engine()
        try:
            req = _parse_json_obj(payload_json)
            skin = se.create_skin_from_assets(
                name=str(req.get("name") or ""),
                state_assets=req.get("states") or {},
                author=str(req.get("author") or "User"),
                tags=req.get("tags"),
            )
            return json.dumps({"ok": True, "skin": skin}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_export_template(self, target_dir: str = "", pack_name: str = "My Custom Pet") -> str:
        dest = str(target_dir or "").strip()
        if not dest:
            win = getattr(self, "main_window", None) or getattr(self, "window", None)
            if win is not None and hasattr(win, "create_file_dialog"):
                try:
                    import webview

                    selected = win.create_file_dialog(webview.FOLDER_DIALOG)
                    if not selected:
                        return json.dumps({"ok": False, "cancelled": True})
                    dest = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
                except Exception:
                    dest = ""
        if not dest:
            dest = str(exports_dir() / "skin-templates")
        try:
            res = export_skin_template(dest, pack_name=str(pack_name or "My Custom Pet"))
            return json.dumps(res, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    # ── #34 Reaction Mapping ──────────────────────────────────

    def studio_get_reactions(self, pack_id: str = "") -> str:
        se = rt.skin_engine()
        pid = str(pack_id or "").strip() or None
        return json.dumps(
            {"ok": True, "packId": pid or se.get_active_skin_id(), "reactions": se.get_reaction_map(pid)},
            ensure_ascii=False,
        )

    def studio_set_reactions(self, pack_id: str, mapping_json: str) -> str:
        se = rt.skin_engine()
        try:
            mapping = _parse_json_obj(mapping_json)
            pid = str(pack_id or se.get_active_skin_id()).strip()
            updated = se.set_reaction_map(pid, mapping)
            return json.dumps({"ok": True, "packId": pid, "reactions": updated}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_reset_reactions(self, pack_id: str = "") -> str:
        se = rt.skin_engine()
        try:
            pid = str(pack_id or se.get_active_skin_id()).strip()
            updated = se.reset_reaction_map(pid)
            return json.dumps({"ok": True, "packId": pid, "reactions": updated}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_test_reaction(self, pack_id: str, event_name: str) -> str:
        se = rt.skin_engine()
        pid = str(pack_id or "").strip() or None
        resolved = se.resolve_agent_reaction(str(event_name or "PreToolUse"), pack_id=pid)
        rt.push_hook({"type": "reaction", "reaction": resolved}, slot=1)
        return json.dumps({"ok": True, "reaction": resolved}, ensure_ascii=False)

    # ── #39 Persona Quotes ────────────────────────────────────

    def studio_get_persona(self, pack_id: str = "") -> str:
        se = rt.skin_engine()
        pid = str(pack_id or "").strip() or None
        return json.dumps(
            {"ok": True, "packId": pid or se.get_active_skin_id(), "quotes": se.get_persona_quotes(pid)},
            ensure_ascii=False,
        )

    def studio_add_persona_quote(
        self,
        pack_id: str,
        category: str,
        text: str,
        locale: str = "zh-TW",
    ) -> str:
        se = rt.skin_engine()
        try:
            quotes = se.add_persona_quote(pack_id, category, text, locale=locale)
            return json.dumps({"ok": True, "quotes": quotes}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_remove_persona_quote(
        self,
        pack_id: str,
        category: str,
        index: int,
        locale: str = "zh-TW",
    ) -> str:
        se = rt.skin_engine()
        try:
            quotes = se.remove_persona_quote(pack_id, category, int(index), locale=locale)
            return json.dumps({"ok": True, "quotes": quotes}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_pick_persona_quote(
        self,
        pack_id: str = "",
        category: str = "idle",
        locale: str = "",
    ) -> str:
        se = rt.skin_engine()
        loc = locale or i18n.get_locale()
        pid = str(pack_id or "").strip() or None
        quote = rt._quote_dispatcher.pick(category, skin_engine=se, pack_id=pid, locale=loc)
        return json.dumps({"ok": True, "quote": quote, "category": category, "locale": loc}, ensure_ascii=False)

    # ── #42 Character TTS Voice Profile ───────────────────────

    def studio_list_voices(self) -> str:
        return json.dumps(list_system_voices(), ensure_ascii=False)

    def studio_set_skin_voice(self, pack_id: str, profile_json: str) -> str:
        se = rt.skin_engine()
        try:
            prof = _parse_json_obj(profile_json)
            pid = str(pack_id or se.get_active_skin_id()).strip()
            norm = se.set_voice_profile(pid, prof)
            return json.dumps({"ok": True, "packId": pid, "voiceProfile": norm}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_test_skin_voice(self, pack_id: str = "", text: str = "") -> str:
        se = rt.skin_engine()
        pid = str(pack_id or se.get_active_skin_id()).strip()
        prof = se.get_voice_profile(pid)
        sample = str(text or "").strip() or se.pick_persona_quote("morning", pack_id=pid, locale=i18n.get_locale())
        tts = rt.tts_engine()
        spoken = False
        if tts is not None and hasattr(tts, "speak"):
            try:
                spoken = bool(tts.speak(sample, async_mode=True, profile=prof))
            except Exception:
                spoken = False
        return json.dumps({"ok": True, "spoken": spoken, "sample": sample, "voiceProfile": prof}, ensure_ascii=False)

    # ── #36 Multi-Pet Slots ───────────────────────────────────

    def studio_get_slots(self) -> str:
        mgr = getattr(self, "pet_manager", None)
        if mgr is None or not hasattr(mgr, "get_all_slot_configs"):
            return json.dumps([], ensure_ascii=False)
        return json.dumps(mgr.get_all_slot_configs(), ensure_ascii=False)

    def studio_set_slots_count(self, count: int) -> str:
        mgr = getattr(self, "pet_manager", None)
        if mgr is None or not hasattr(mgr, "set_slots_count"):
            return json.dumps({"ok": False, "error": "PetWindowManager unavailable"})
        se = rt.skin_engine()
        slots = mgr.set_slots_count(int(count), skin_engine=se)
        return json.dumps({"ok": True, "slots": slots}, ensure_ascii=False)

    def studio_configure_slot(self, slot: int, patch_json: str) -> str:
        mgr = getattr(self, "pet_manager", None)
        if mgr is None or not hasattr(mgr, "configure_slot"):
            return json.dumps({"ok": False, "error": "PetWindowManager unavailable"})
        try:
            patch = _parse_json_obj(patch_json)
            scfg = mgr.configure_slot(int(slot), patch, skin_engine=rt.skin_engine())
            return json.dumps({"ok": True, "slotConfig": scfg}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_slot_drag_move(self, slot: int, dx: float, dy: float) -> str:
        mgr = getattr(self, "pet_manager", None)
        if mgr is None or not hasattr(mgr, "move_slot_by"):
            return json.dumps([0, 0])
        return json.dumps(mgr.move_slot_by(int(slot), dx, dy))

    def studio_slot_drag_end(self, slot: int) -> str:
        mgr = getattr(self, "pet_manager", None)
        if mgr is None or not hasattr(mgr, "end_slot_drag"):
            return json.dumps({"ok": False})
        x, y = mgr.end_slot_drag(int(slot))
        if int(slot) == 1 and rt.probe.enabled:
            res = rt.probe.on_drag_end(x, y, 260, 340, get_work_area())
            win = mgr.get_slot(1)
            if res.get("tucked") and win is not None:
                hwnd = hwnd_of(win)
                if hwnd:
                    smooth_move_window(hwnd, res["targetX"], res["targetY"])
            rt.push_hook({"type": "probe", "probe": rt.probe.snapshot()}, slot=1)
        return json.dumps({"ok": True, "x": x, "y": y})

    # ── #35 Interactions / #38 Edge Probe / #40 Rhythm / #43 Effects ──

    def studio_get_interactions(self) -> str:
        return json.dumps(rt.interactions.snapshot(), ensure_ascii=False)

    def studio_set_interactions(self, patch_json: str) -> str:
        try:
            patch = _parse_json_obj(patch_json)
            snap = rt.interactions.configure(patch)
            rt.state["interactions"].update({
                "gazeEnabled": snap["gazeEnabled"],
                "maxAngleDeg": snap["maxAngleDeg"],
                "proximityMode": snap["proximityMode"],
            })
            rt._save_state()
            rt.push_hook({"type": "interactions", "config": snap})
            return json.dumps({"ok": True, "interactions": snap}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_trigger_interaction(self, kind: str, slot: int = 1) -> str:
        se = rt.skin_engine()
        particles_on = bool(rt.state["effects"].get("particles", True))
        res = rt.interactions.trigger_event(
            kind,
            skin_engine=se,
            pack_id=se.get_active_skin_id(),
            locale=i18n.get_locale(),
            particles_enabled=particles_on,
        )
        rt.push_hook({"type": "interaction_event", "data": res}, slot=int(slot or 1))
        return json.dumps({"ok": True, **res}, ensure_ascii=False)

    def studio_get_probe_state(self) -> str:
        return json.dumps(rt.probe.snapshot(), ensure_ascii=False)

    def studio_set_probe_config(self, patch_json: str) -> str:
        try:
            patch = _parse_json_obj(patch_json)
            snap = rt.probe.configure(patch)
            rt.state["probe"].update({
                "enabled": snap["enabled"],
                "peekRatio": snap["peekRatio"],
                "rehideDelaySec": snap["rehideDelaySec"],
            })
            rt._save_state()
            pet_eng = getattr(self, "_pet_engine", None)
            if snap["enabled"] and pet_eng is not None and hasattr(pet_eng, "set_appearance"):
                pet_eng.set_appearance({"dropMode": "edge"})
            rt.push_hook({"type": "probe", "probe": snap}, slot=1)
            return json.dumps({"ok": True, "probe": snap}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_trigger_probe_notify(self) -> str:
        res = rt.probe.evaluate_reveal(has_new_notification=True)
        if res.get("action") == "reveal":
            mgr = getattr(self, "pet_manager", None)
            win = mgr.get_slot(1) if mgr is not None else getattr(self, "window", None)
            if win is not None:
                hwnd = hwnd_of(win)
                if hwnd:
                    smooth_move_window(hwnd, res["targetX"], res["targetY"])
        rt.push_hook({"type": "probe", "probe": rt.probe.snapshot()}, slot=1)
        return json.dumps({"ok": True, "result": res, "probe": rt.probe.snapshot()}, ensure_ascii=False)

    def studio_get_effects(self) -> str:
        return json.dumps(dict(rt.state["effects"]), ensure_ascii=False)

    def studio_set_effects(self, patch_json: str) -> str:
        try:
            patch = _parse_json_obj(patch_json)
            clean = sanitize_effects_config(patch, base=rt.state["effects"])
            rt.state["effects"] = clean
            rt._save_state()
            if isinstance(getattr(self, "cfg", None), dict):
                self.cfg["effects"] = dict(clean)
                save_config(self.cfg)
            rt.push_hook({"type": "effects", "effects": clean})
            return json.dumps({"ok": True, "effects": clean}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_get_rhythm_state(self) -> str:
        return json.dumps(rt.rhythm.snapshot(), ensure_ascii=False)

    def studio_set_rhythm_config(self, patch_json: str) -> str:
        try:
            patch = _parse_json_obj(patch_json)
            snap = rt.rhythm.configure(
                enabled=patch.get("enabled"),
                sensitivity=patch.get("sensitivity"),
            )
            rt.state["rhythm"] = {"enabled": snap["enabled"], "sensitivity": snap["sensitivity"]}
            rt._save_state()
            if snap["enabled"]:
                rt.rhythm.start()
            else:
                rt.rhythm.stop()
            rt.push_hook({"type": "rhythm_config", "rhythm": snap})
            return json.dumps({"ok": True, "rhythm": snap}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    # ── #37 Health Reminders & Pomodoro Snooze ────────────────

    def studio_get_health_state(self) -> str:
        return json.dumps(rt.health_scheduler().snapshot(), ensure_ascii=False)

    def studio_set_health_config(self, patch_json: str) -> str:
        try:
            patch = _parse_json_obj(patch_json)
            sched = rt.health_scheduler()
            snap = sched.configure(
                water_enabled=patch.get("waterEnabled"),
                water_interval_min=patch.get("waterIntervalMin"),
                stretch_enabled=patch.get("stretchEnabled"),
                stretch_interval_min=patch.get("stretchIntervalMin"),
            )
            rt.state["health"] = {
                "waterEnabled": snap["waterEnabled"],
                "waterIntervalMin": snap["waterIntervalMin"],
                "stretchEnabled": snap["stretchEnabled"],
                "stretchIntervalMin": snap["stretchIntervalMin"],
            }
            rt._save_state()
            pet_eng = getattr(self, "_pet_engine", None)
            if pet_eng is not None and isinstance(getattr(pet_eng, "appearance", None), dict):
                pet_eng.appearance.update(rt.state["health"])
            return json.dumps({"ok": True, "health": snap}, ensure_ascii=False)
        except Exception as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def studio_snooze_reminder(self, kind: str = "water", minutes: int = 5) -> str:
        snap = rt.health_scheduler().snooze(str(kind or "water"), minutes=int(minutes or 5))
        return json.dumps({"ok": True, "health": snap}, ensure_ascii=False)

    def studio_dismiss_reminder(self) -> str:
        rt.health_scheduler().dismiss_prompt()
        return json.dumps({"ok": True, "health": rt.health_scheduler().snapshot()}, ensure_ascii=False)

    def studio_trigger_health_test(self, kind: str = "water") -> str:
        ev = rt.health_scheduler().trigger_now(str(kind or "water"))
        rt.push_reminder_bubble(ev)
        return json.dumps({"ok": True, "event": ev, "health": rt.health_scheduler().snapshot()}, ensure_ascii=False)

    # ── #41 Search Engine Preference ──────────────────────────

    def studio_get_search_config(self) -> str:
        return json.dumps(dict(rt.state["search"]), ensure_ascii=False)

    def studio_set_search_config(self, engine: str) -> str:
        eng = str(engine or "google").strip().lower()
        if eng not in ("google", "duckduckgo"):
            return json.dumps({"ok": False, "error": f"Unsupported search engine: {engine}"})
        rt.state["search"]["engine"] = eng
        rt._save_state()
        if isinstance(getattr(self, "cfg", None), dict):
            self.cfg["search"] = {"engine": eng}
            save_config(self.cfg)
        return json.dumps({"ok": True, "search": dict(rt.state["search"])}, ensure_ascii=False)

    for name, fn in (
        ("studio_get_bootstrap", studio_get_bootstrap),
        ("studio_list_skins", studio_list_skins),
        ("studio_get_skin_detail", studio_get_skin_detail),
        ("studio_get_skin_svg", studio_get_skin_svg),
        ("studio_apply_skin", studio_apply_skin),
        ("studio_toggle_favorite", studio_toggle_favorite),
        ("studio_set_disabled", studio_set_disabled),
        ("studio_set_default_skin", studio_set_default_skin),
        ("studio_update_skin_meta", studio_update_skin_meta),
        ("studio_delete_skin", studio_delete_skin),
        ("studio_import_dialog", studio_import_dialog),
        ("studio_inspect_asset", studio_inspect_asset),
        ("studio_create_skin_from_assets", studio_create_skin_from_assets),
        ("studio_export_template", studio_export_template),
        ("studio_get_reactions", studio_get_reactions),
        ("studio_set_reactions", studio_set_reactions),
        ("studio_reset_reactions", studio_reset_reactions),
        ("studio_test_reaction", studio_test_reaction),
        ("studio_get_persona", studio_get_persona),
        ("studio_add_persona_quote", studio_add_persona_quote),
        ("studio_remove_persona_quote", studio_remove_persona_quote),
        ("studio_pick_persona_quote", studio_pick_persona_quote),
        ("studio_list_voices", studio_list_voices),
        ("studio_set_skin_voice", studio_set_skin_voice),
        ("studio_test_skin_voice", studio_test_skin_voice),
        ("studio_get_slots", studio_get_slots),
        ("studio_set_slots_count", studio_set_slots_count),
        ("studio_configure_slot", studio_configure_slot),
        ("studio_slot_drag_move", studio_slot_drag_move),
        ("studio_slot_drag_end", studio_slot_drag_end),
        ("studio_get_interactions", studio_get_interactions),
        ("studio_set_interactions", studio_set_interactions),
        ("studio_trigger_interaction", studio_trigger_interaction),
        ("studio_get_probe_state", studio_get_probe_state),
        ("studio_set_probe_config", studio_set_probe_config),
        ("studio_trigger_probe_notify", studio_trigger_probe_notify),
        ("studio_get_effects", studio_get_effects),
        ("studio_set_effects", studio_set_effects),
        ("studio_get_rhythm_state", studio_get_rhythm_state),
        ("studio_set_rhythm_config", studio_set_rhythm_config),
        ("studio_get_health_state", studio_get_health_state),
        ("studio_set_health_config", studio_set_health_config),
        ("studio_snooze_reminder", studio_snooze_reminder),
        ("studio_dismiss_reminder", studio_dismiss_reminder),
        ("studio_trigger_health_test", studio_trigger_health_test),
        ("studio_get_search_config", studio_get_search_config),
        ("studio_set_search_config", studio_set_search_config),
    ):
        register(name, fn)
