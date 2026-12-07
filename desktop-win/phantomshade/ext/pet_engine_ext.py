"""Pet Engine & Skin Studio extension module (#14-#25, #28, #82).

Ext module contract:
- EXT_ID = "pet-studio"
- EXT_TITLE = "Pet Skin Studio"
- EXT_WINDOW_URL = "ui/skin_studio.html"
- install(api): attaches JS-bridge methods onto PetApi without modifying api.py/main.py.
"""
from __future__ import annotations

import json
import logging
import random
from pathlib import Path
from typing import Any

from ..appearance import (
    clamp_scale,
    load_appearance,
    sanitize_appearance_patch,
    save_appearance,
)
from ..config import save_config
from ..pet_behavior import (
    ClickThroughController,
    CompanionMonitor,
    SitBehavior,
    WalkBehavior,
    run_drop_animation,
)
from ..skin_engine import SkinEngine, SkinValidationError
from ..win32_utils import (
    get_window_rect,
    hwnd_of,
    screen_size,
)

log = logging.getLogger(__name__)

EXT_ID = "pet-studio"
EXT_TITLE = "Pet Skin Studio"
EXT_WINDOW_URL = "ui/skin_studio.html"

PETTING_QUOTES: tuple[str, ...] = (
    "Hehe, that tickles! ✨",
    "Purrr... wait, do ghosts purr? 👻",
    "Best headpats ever! 💙",
    "Energy recharged! Ready to code! ⚡",
    "More pets please~ 🥰",
    "Floating 2cm higher from happiness! 🌟",
)


class PetEngineController:
    """Stateful coordinator bound to a PetApi instance by install(api)."""

    def __init__(self, api: Any, skins_dir: Path | None = None) -> None:
        self.api = api
        self.appearance: dict[str, Any] = load_appearance(getattr(api, "cfg", None))
        self.skin_engine = SkinEngine(
            skins_dir=skins_dir,
            on_skin_changed=self._on_skin_changed,
        )
        # Apply persisted active skin (falls back to 'default' if removed)
        active = self.appearance.get("activeSkin", "default")
        self.skin_engine.set_active_skin(active)
        self.appearance["activeSkin"] = self.skin_engine.get_active_skin_id()

        self._hidden = False
        self._dragging = False
        self._behaviors_started = False

        self.click_through = ClickThroughController(
            get_hwnd=self._get_hwnd,
            get_settings=lambda: self.appearance,
            on_state_change=self._on_click_through_change,
        )
        self.walk = WalkBehavior(
            get_hwnd=self._get_hwnd,
            is_enabled=lambda: bool(self.appearance.get("walkEnabled")) and not bool(self.appearance.get("sitEnabled")),
            is_hidden=lambda: self._hidden,
            is_dragging=lambda: self._dragging,
            on_direction=self._on_walk_direction,
        )
        self.sit = SitBehavior(
            get_hwnd=self._get_hwnd,
            is_enabled=lambda: bool(self.appearance.get("sitEnabled")),
            is_hidden=lambda: self._hidden,
            is_dragging=lambda: self._dragging,
        )
        self.companion = CompanionMonitor(
            get_settings=lambda: self.appearance,
            on_sleep_change=self._on_sleep_change,
            on_pomodoro_event=self._on_pomodoro_event,
        )

    def start_behaviors(self) -> None:
        if self._behaviors_started:
            return
        self._behaviors_started = True
        self.click_through.start()
        self.walk.start()
        self.sit.start()
        self.companion.start()

    def stop_behaviors(self) -> None:
        self._behaviors_started = False
        self.click_through.stop()
        self.walk.stop()
        self.sit.stop()
        self.companion.stop()

    def _get_hwnd(self) -> int:
        win = getattr(self.api, "window", None)
        return hwnd_of(win) if win else 0

    def _eval_pet_js(self, script: str) -> None:
        win = getattr(self.api, "window", None)
        if not win:
            return
        try:
            win.evaluate_js(script)
        except Exception:
            log.debug("pet evaluate_js skipped", exc_info=True)

    def _on_skin_changed(self, skin_payload: dict[str, Any]) -> None:
        raw = json.dumps(skin_payload, ensure_ascii=False)
        self._eval_pet_js(f"window.Phantom && window.Phantom.onSkinChange && window.Phantom.onSkinChange({raw})")
        if self.appearance.get("syncToPhone", True):
            self.sync_skin_to_phone(skin_payload.get("name", "default"))

    def _on_click_through_change(self, enabled: bool, temp_unlocked: bool) -> None:
        payload = json.dumps({"enabled": enabled, "tempUnlocked": temp_unlocked})
        self._eval_pet_js(
            f"window.Phantom && window.Phantom.onClickThroughState && window.Phantom.onClickThroughState({payload})"
        )

    def _on_walk_direction(self, direction: int) -> None:
        flip = direction < 0
        payload = json.dumps({"flipH": flip})
        self._eval_pet_js(
            f"window.Phantom && window.Phantom.onAppearanceChange && window.Phantom.onAppearanceChange({payload})"
        )

    def _on_sleep_change(self, sleeping: bool) -> None:
        if sleeping:
            payload = json.dumps({"state": "sleeping", "message": "Zzz..."})
            self._eval_pet_js(f"window.Phantom && window.Phantom.onState && window.Phantom.onState({payload})")
        else:
            payload = json.dumps({"state": "idle", "message": ""})
            self._eval_pet_js(f"window.Phantom && window.Phantom.onState && window.Phantom.onState({payload})")

    def _on_pomodoro_event(self, ev: dict[str, Any]) -> None:
        msg = ev.get("message", "")
        if not msg:
            return
        server = getattr(self.api, "server", None)
        if server and hasattr(server, "push_bubble"):
            # Respect Do Not Disturb (bypass_dnd=False) (#24)
            server.push_bubble(msg, "info", 10000, bypass_dnd=False)
        else:
            payload = json.dumps({"text": msg, "level": "info", "ttlMs": 10000})
            self._eval_pet_js(f"window.Phantom && window.Phantom.onSay && window.Phantom.onSay({payload})")

    def sync_skin_to_phone(self, skin_name: str | None = None) -> bool:
        """Broadcast active skin name over existing state.sync channel (skin:<name>) (#28)."""
        name = skin_name or self.skin_engine.get_skin().get("name", "default")
        server = getattr(self.api, "server", None)
        if not server:
            return False
        try:
            # Prefer server.push_state if it broadcasts state.sync to connected phones
            on_state_hook = getattr(server, "on_state", None)
            if callable(on_state_hook):
                on_state_hook("idle", f"skin:{name}")
                return True
            if hasattr(server, "push_state"):
                server.push_state("idle", f"skin:{name}")
                return True
        except Exception:
            log.debug("sync_skin_to_phone skipped", exc_info=True)
        return False

    # ── JS bridge methods ────────────────────────────────────

    def get_appearance(self) -> str:
        return json.dumps(self.appearance, ensure_ascii=False)

    def set_appearance(self, patch_json: str) -> str:
        try:
            raw = json.loads(patch_json) if isinstance(patch_json, str) else patch_json
            if not isinstance(raw, dict):
                return json.dumps({"ok": False, "error": "Invalid appearance patch"})
        except Exception as exc:
            return json.dumps({"ok": False, "error": f"Invalid JSON: {exc}"})

        clean = sanitize_appearance_patch(raw)
        if not clean:
            return json.dumps({"ok": True, "appearance": self.appearance}, ensure_ascii=False)

        self.appearance.update(clean)
        save_appearance(self.appearance)

        # Keep config.json petScale in sync when scale changes (#18 / #82)
        if "scale" in clean and isinstance(getattr(self.api, "cfg", None), dict):
            self.api.cfg["petScale"] = clean["scale"]
            save_config(self.api.cfg)

        if "activeSkin" in clean:
            self.skin_engine.set_active_skin(clean["activeSkin"])
            self.appearance["activeSkin"] = self.skin_engine.get_active_skin_id()

        if "clickThrough" in clean or "clickThroughModifier" in clean:
            self.click_through.apply_now()

        if "focusMin" in clean or "breakMin" in clean:
            self.companion.pomodoro.configure(
                int(self.appearance.get("focusMin", 25)),
                int(self.appearance.get("breakMin", 5)),
            )

        app_json = json.dumps(self.appearance, ensure_ascii=False)
        self._eval_pet_js(
            f"window.Phantom && window.Phantom.onAppearanceChange && window.Phantom.onAppearanceChange({app_json})"
        )
        return json.dumps({"ok": True, "appearance": self.appearance}, ensure_ascii=False)

    def list_skins(self) -> str:
        return json.dumps(self.skin_engine.list_skins(), ensure_ascii=False)

    def get_active_skin(self) -> str:
        return json.dumps(self.skin_engine.get_skin(), ensure_ascii=False)

    def set_active_skin(self, pack_id: str) -> str:
        skin = self.skin_engine.set_active_skin(str(pack_id or "default"))
        self.appearance["activeSkin"] = skin["id"]
        save_appearance(self.appearance)
        return json.dumps({"ok": True, "skin": skin}, ensure_ascii=False)

    def import_skin_zip(self, zip_path: str) -> str:
        try:
            skin = self.skin_engine.import_zip(zip_path)
            return json.dumps({"ok": True, "skin": skin}, ensure_ascii=False)
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
        except Exception as exc:
            log.exception("import_skin_zip failed")
            return json.dumps({"ok": False, "error": f"Import failed: {exc}"}, ensure_ascii=False)

    def import_skin_folder(self, folder_path: str) -> str:
        try:
            skin = self.skin_engine.import_folder(folder_path)
            return json.dumps({"ok": True, "skin": skin}, ensure_ascii=False)
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
        except Exception as exc:
            log.exception("import_skin_folder failed")
            return json.dumps({"ok": False, "error": f"Import failed: {exc}"}, ensure_ascii=False)

    def import_skin_dialog(self, kind: str = "zip") -> str:
        """Open a native file/folder dialog via pywebview and import the selected skin pack (#15)."""
        win = getattr(self.api, "window", None)
        if not win or not hasattr(win, "create_file_dialog"):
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
            path = selected[0] if isinstance(selected, (list, tuple)) else str(selected)
            if kind == "folder":
                return self.import_skin_folder(path)
            return self.import_skin_zip(path)
        except Exception as exc:
            log.exception("import_skin_dialog failed")
            return json.dumps({"ok": False, "error": str(exc)})

    def delete_skin(self, pack_id: str) -> str:
        try:
            deleted = self.skin_engine.delete_skin(str(pack_id or ""))
            self.appearance["activeSkin"] = self.skin_engine.get_active_skin_id()
            save_appearance(self.appearance)
            return json.dumps({
                "ok": deleted,
                "activeSkin": self.appearance["activeSkin"],
            }, ensure_ascii=False)
        except SkinValidationError as exc:
            return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)

    def get_skin_state_asset(self, state_name: str) -> str:
        return json.dumps(self.skin_engine.resolve_state(str(state_name or "idle")), ensure_ascii=False)

    def get_skin_sound(self, event_name: str) -> str:
        url = self.skin_engine.resolve_sound(str(event_name or ""))
        return json.dumps({"url": url}, ensure_ascii=False)

    def set_click_through(self, enabled: bool) -> str:
        self.appearance["clickThrough"] = bool(enabled)
        save_appearance(self.appearance)
        eff = self.click_through.apply_now()
        return json.dumps({"ok": True, "enabled": self.appearance["clickThrough"], "effective": eff})

    def get_pet_rect(self) -> str:
        """Return pet window geometry and screen dimensions for popup edge avoidance (#20)."""
        hwnd = self._get_hwnd()
        if hwnd:
            try:
                x, y, w, h = get_window_rect(hwnd)
                sw, sh = screen_size()
                return json.dumps({"x": x, "y": y, "w": w, "h": h, "screenW": sw, "screenH": sh})
            except Exception:
                pass
        cfg = getattr(self.api, "cfg", {}) or {}
        return json.dumps({
            "x": int(cfg.get("x", 120)),
            "y": int(cfg.get("y", 120)),
            "w": 260,
            "h": 340,
            "screenW": 1920,
            "screenH": 1080,
        })

    def set_pet_hidden_flag(self, hidden: bool) -> bool:
        self._hidden = bool(hidden)
        return self._hidden

    def set_pet_dragging_flag(self, dragging: bool) -> bool:
        self._dragging = bool(dragging)
        return self._dragging

    def trigger_petting(self) -> str:
        quote = random.choice(PETTING_QUOTES)
        return json.dumps({"ok": True, "quote": quote}, ensure_ascii=False)

    def get_pomodoro_state(self) -> str:
        return json.dumps(self.companion.pomodoro.snapshot(), ensure_ascii=False)

    def pomodoro_action(self, action: str) -> str:
        act = str(action or "").strip().lower()
        p = self.companion.pomodoro
        p.configure(
            int(self.appearance.get("focusMin", 25)),
            int(self.appearance.get("breakMin", 5)),
        )
        ev = None
        if act == "start":
            self.appearance["pomodoroEnabled"] = True
            save_appearance(self.appearance)
            p.start()
        elif act == "pause":
            p.pause()
        elif act == "resume":
            p.resume()
        elif act == "reset":
            self.appearance["pomodoroEnabled"] = False
            save_appearance(self.appearance)
            p.reset()
        elif act == "skip":
            ev = p.skip()
            if ev and ev.get("event") in ("break_start", "focus_start"):
                self._on_pomodoro_event(ev)
        return json.dumps({"ok": True, "state": p.snapshot(), "event": ev}, ensure_ascii=False)


def install(api: Any, *, start_threads: bool = True, skins_dir: Path | None = None) -> PetEngineController:
    """Attach Shell 2 pet-engine methods and wrappers onto an existing PetApi instance."""
    ctrl = PetEngineController(api, skins_dir=skins_dir)
    api._pet_engine = ctrl

    # Wrap set_setting to enforce petScale clamping [0.5, 2.5] (#18 / #82)
    orig_set_setting = api.set_setting

    def _wrapped_set_setting(key: str, value: Any) -> bool:
        if key == "petScale":
            try:
                float(value)
            except (TypeError, ValueError):
                return False
            clamped = clamp_scale(value)
            ok = orig_set_setting("petScale", clamped)
            if ok:
                ctrl.appearance["scale"] = clamped
                save_appearance(ctrl.appearance)
            return ok
        return orig_set_setting(key, value)

    api.set_setting = _wrapped_set_setting

    # Wrap drag_end to apply configured drop physics (#23)
    orig_drag_end = api.drag_end

    def _wrapped_drag_end() -> None:
        ctrl._dragging = False
        orig_drag_end()
        mode = ctrl.appearance.get("dropMode", "stay")
        hwnd = ctrl._get_hwnd()
        if mode in ("edge", "gravity") and hwnd:
            def _save_final(fx: int, fy: int) -> None:
                if isinstance(getattr(api, "cfg", None), dict):
                    api.cfg["x"], api.cfg["y"] = fx, fy
                    save_config(api.cfg)

            run_drop_animation(hwnd, mode, on_done=_save_final)

    api.drag_end = _wrapped_drag_end

    # Attach public JS-bridge methods
    api.get_appearance = ctrl.get_appearance
    api.set_appearance = ctrl.set_appearance
    api.list_skins = ctrl.list_skins
    api.get_active_skin = ctrl.get_active_skin
    api.set_active_skin = ctrl.set_active_skin
    api.import_skin_zip = ctrl.import_skin_zip
    api.import_skin_folder = ctrl.import_skin_folder
    api.import_skin_dialog = ctrl.import_skin_dialog
    api.delete_skin = ctrl.delete_skin
    api.get_skin_state_asset = ctrl.get_skin_state_asset
    api.get_skin_sound = ctrl.get_skin_sound
    api.set_click_through = ctrl.set_click_through
    api.get_pet_rect = ctrl.get_pet_rect
    api.set_pet_hidden_flag = ctrl.set_pet_hidden_flag
    api.set_pet_dragging_flag = ctrl.set_pet_dragging_flag
    api.trigger_petting = ctrl.trigger_petting
    api.get_pomodoro_state = ctrl.get_pomodoro_state
    api.pomodoro_action = ctrl.pomodoro_action
    api.sync_skin_to_phone = ctrl.sync_skin_to_phone

    if start_threads:
        ctrl.start_behaviors()

    return ctrl
