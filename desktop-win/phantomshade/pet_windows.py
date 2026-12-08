"""Desktop floating pet window factory & multi-pet slot orchestrator (Contract C5 / #01, #36, #38).

Manages slot-based floating pet windows (slots 1..3):
- Slot 1 is the primary pet (bound to AI agent HTTP state server & voice controller).
- Slots 2 & 3 are lightweight companion pets with independent skin, scale, coordinates,
  and low-CPU autonomous roam (no duplicate AI state or voice feedback).
"""
from __future__ import annotations

import copy
import json
import logging
import threading
from typing import Any, Callable

from .appearance import clamp_scale
from .config import save_config
from .pet_behavior import CompanionRoamScheduler
from .pet_win32_ext import apply_slot_window_setup, get_slot_window_rect, move_slot_window_by
from .win32_utils import get_work_area, move_window_to, hwnd_of, IS_WINDOWS

log = logging.getLogger(__name__)

MAX_SLOTS = 3
PET_WINDOW_W = 260
PET_WINDOW_H = 340


def _ensure_skins_api_module() -> Any:
    """Static import reference so PyInstaller bundles `api_fragments/skins_api.py` without editing build.spec."""
    try:
        from .api_fragments import skins_api

        return skins_api
    except Exception:
        return None


class PetWindowManager:
    """Slot-addressed manager for floating transparent pet pywebview windows (1..3 slots)."""

    def __init__(
        self,
        *,
        cfg: dict[str, Any],
        api: Any,
        ui_url: str,
        server: Any = None,
        window_factory: Callable[..., Any] | None = None,
        on_primary_created: Callable[[Any], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.api = api
        self.ui_url = str(ui_url)
        self.server = server
        self._window_factory = window_factory
        self._on_primary_created = on_primary_created
        self.slots: dict[int, Any] = {}
        self.roam_scheduler = CompanionRoamScheduler(step_px=3, tick_interval_sec=0.25)
        self._roam_stop = threading.Event()
        self._roam_thread: threading.Thread | None = None
        self._slot_dragging: set[int] = set()
        self.slot_configs: dict[int, dict[str, Any]] = self._init_slot_configs()

    def _validate_slot(self, slot: int) -> int:
        s = int(slot)
        if s < 1 or s > MAX_SLOTS:
            raise ValueError(f"pet slot must be between 1 and {MAX_SLOTS}, got {slot}")
        return s

    def _init_slot_configs(self) -> dict[int, dict[str, Any]]:
        base_x = int(self.cfg.get("x", 120))
        base_y = int(self.cfg.get("y", 120))
        pet_cfg = self.cfg.get("pet") if isinstance(self.cfg.get("pet"), dict) else {}
        slots_count = max(1, min(MAX_SLOTS, int(pet_cfg.get("slotsCount", 1) or 1)))
        stored = self.cfg.get("petSlots") if isinstance(self.cfg.get("petSlots"), dict) else {}
        default_skins = {1: "default", 2: "pixel-cat", 3: "light-spirit"}

        configs: dict[int, dict[str, Any]] = {}
        for s in range(1, MAX_SLOTS + 1):
            raw_s = stored.get(str(s)) if isinstance(stored.get(str(s)), dict) else {}
            is_primary = s == 1
            configs[s] = {
                "slot": s,
                "role": "primary" if is_primary else "companion",
                "handlesAiState": is_primary,
                "handlesVoice": is_primary,
                "enabled": bool(raw_s.get("enabled", s <= slots_count)),
                "skinId": str(raw_s.get("skinId") or default_skins[s]),
                "scale": clamp_scale(raw_s.get("scale", 1.0 if is_primary else 0.85)),
                "x": int(raw_s.get("x", base_x + ((s - 1) * 48))),
                "y": int(raw_s.get("y", base_y + ((s - 1) * 24))),
                "roamEnabled": False if is_primary else bool(raw_s.get("roamEnabled", True)),
            }
        return configs

    def _persist_slot_configs(self) -> None:
        enabled_count = sum(1 for s in range(1, MAX_SLOTS + 1) if self.slot_configs[s]["enabled"])
        self.cfg.setdefault("pet", {})
        if isinstance(self.cfg["pet"], dict):
            self.cfg["pet"]["slotsCount"] = max(1, min(MAX_SLOTS, enabled_count))
        self.cfg["petSlots"] = {str(s): copy.deepcopy(self.slot_configs[s]) for s in range(1, MAX_SLOTS + 1)}
        try:
            save_config(self.cfg)
        except Exception:
            log.debug("persist slot configs skipped", exc_info=True)

    def get_slot_config(self, slot: int = 1) -> dict[str, Any]:
        s = self._validate_slot(slot)
        return copy.deepcopy(self.slot_configs[s])

    def get_all_slot_configs(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for s in range(1, MAX_SLOTS + 1):
            item = copy.deepcopy(self.slot_configs[s])
            item["windowOpen"] = s in self.slots and self.slots[s] is not None
            out.append(item)
        return out

    def is_resident_enabled(self) -> bool:
        pet_cfg = self.cfg.get("pet")
        if isinstance(pet_cfg, dict) and "residentEnabled" in pet_cfg:
            return bool(pet_cfg["residentEnabled"])
        return True

    def _resolve_factory(self) -> Callable[..., Any]:
        if self._window_factory is not None:
            return self._window_factory
        import webview

        return webview.create_window

    def get_slot(self, slot: int = 1) -> Any:
        return self.slots.get(self._validate_slot(slot))

    def ensure_slot(self, slot: int = 1, skin_engine: Any = None) -> Any:
        """Return existing pywebview window for `slot`, or create it lazily."""
        s = self._validate_slot(slot)
        existing = self.slots.get(s)
        if existing is not None:
            return existing

        factory = self._resolve_factory()
        scfg = self.slot_configs[s]
        base_x = int(scfg.get("x", int(self.cfg.get("x", 120)) + ((s - 1) * 48)))
        base_y = int(scfg.get("y", int(self.cfg.get("y", 120)) + ((s - 1) * 24)))
        title = "PhantomShade" if s == 1 else f"PhantomShade #{s}"
        url = self.ui_url if s == 1 else f"{self.ui_url}?slot={s}"

        win = factory(
            title,
            url=url,
            js_api=self.api,
            width=PET_WINDOW_W,
            height=PET_WINDOW_H,
            x=base_x,
            y=base_y,
            transparent=True,
            frameless=True,
            on_top=True,
            resizable=False,
            focus=True,
        )
        self.slots[s] = win

        def _on_closed() -> None:
            self.slots.pop(s, None)
            if s == 1 and getattr(self.api, "window", None) is win:
                self.api.window = None

        events = getattr(win, "events", None)
        closed_ev = getattr(events, "closed", None) if events is not None else None
        if closed_ev is not None:
            try:
                closed_ev += _on_closed
            except Exception:
                pass

        if s == 1:
            if hasattr(self.api, "attach"):
                self.api.attach(win)
            if self.server is not None and hasattr(self.server, "attach"):
                self.server.attach(win)
            if callable(self._on_primary_created):
                try:
                    self._on_primary_created(win)
                except Exception:
                    log.exception("on_primary_created hook failed for pet slot 1")
        else:
            # Companion slot: independent DPI/transparency setup without attaching to AI/voice server
            shown_ev = getattr(events, "shown", None) if events is not None else None
            if shown_ev is not None:
                def _on_companion_shown() -> None:
                    apply_slot_window_setup(
                        win,
                        s,
                        PET_WINDOW_W,
                        PET_WINDOW_H,
                        on_ready=lambda _slot, _w: self._sync_companion_visual(s, skin_engine),
                    )
                try:
                    shown_ev += _on_companion_shown
                except Exception:
                    pass

        return win

    def _sync_companion_visual(self, slot: int, skin_engine: Any = None) -> None:
        win = self.slots.get(slot)
        if win is None:
            return
        scfg = self.slot_configs[slot]
        eng = skin_engine or getattr(getattr(self.api, "_pet_engine", None), "skin_engine", None)
        if eng is not None:
            try:
                payload = eng.get_skin(scfg.get("skinId") or "default")
                self.push_skin_to_slot(slot, payload)
            except Exception:
                pass
        try:
            scale_patch = json.dumps({"scale": scfg.get("scale", 0.85)})
            win.evaluate_js(
                f"window.Phantom && window.Phantom.onAppearanceChange && window.Phantom.onAppearanceChange({scale_patch})"
            )
        except Exception:
            pass

    def show_slot(self, slot: int = 1, skin_engine: Any = None) -> Any:
        win = self.ensure_slot(slot, skin_engine=skin_engine)
        try:
            win.show()
        except Exception:
            log.debug("pet slot %s show failed", slot, exc_info=True)
        return win

    def hide_slot(self, slot: int = 1) -> bool:
        s = self._validate_slot(slot)
        win = self.slots.get(s)
        if win is None:
            return False
        try:
            win.hide()
            return True
        except Exception:
            log.debug("pet slot %s hide failed", s, exc_info=True)
            return False

    def set_resident(self, enabled: bool) -> bool:
        """Toggle floating pet resident state, persisting `pet.residentEnabled`."""
        want = bool(enabled)
        pet_cfg = self.cfg.setdefault("pet", {})
        if isinstance(pet_cfg, dict):
            pet_cfg["residentEnabled"] = want
        save_config(self.cfg)

        if want:
            self.show_slot(1)
            for s in range(2, MAX_SLOTS + 1):
                if self.slot_configs[s].get("enabled"):
                    try:
                        self.show_slot(s)
                    except Exception:
                        pass
            self._ensure_companion_roam_thread()
        else:
            self._stop_companion_roam_thread()
            for s in list(self.slots.keys()):
                self.hide_slot(s)
        return want

    def configure_slot(
        self,
        slot: int,
        patch: dict[str, Any],
        *,
        skin_engine: Any = None,
        materialize: bool = True,
    ) -> dict[str, Any]:
        """Update independent slot configuration (enabled/skinId/scale/x/y/roamEnabled, #36)."""
        s = self._validate_slot(slot)
        if not isinstance(patch, dict):
            return self.get_slot_config(s)
        scfg = self.slot_configs[s]

        if "enabled" in patch:
            # Slot 1 remains primary when resident is active
            scfg["enabled"] = True if s == 1 else bool(patch["enabled"])
        if "skinId" in patch and str(patch["skinId"] or "").strip():
            scfg["skinId"] = str(patch["skinId"]).strip()
        if "scale" in patch:
            scfg["scale"] = clamp_scale(patch["scale"])
        if "x" in patch:
            try:
                scfg["x"] = int(patch["x"])
            except (TypeError, ValueError):
                pass
        if "y" in patch:
            try:
                scfg["y"] = int(patch["y"])
            except (TypeError, ValueError):
                pass
        if "roamEnabled" in patch and s > 1:
            scfg["roamEnabled"] = bool(patch["roamEnabled"])

        if s == 1 and ("x" in patch or "y" in patch):
            self.cfg["x"] = scfg["x"]
            self.cfg["y"] = scfg["y"]

        self._persist_slot_configs()

        if materialize and self.is_resident_enabled():
            if scfg["enabled"] and (self._window_factory is not None or s in self.slots):
                self.show_slot(s, skin_engine=skin_engine)
            elif not scfg["enabled"] and s in self.slots:
                self.hide_slot(s)

        win = self.slots.get(s)
        if win is not None and scfg["enabled"]:
            if skin_engine is not None and "skinId" in patch:
                try:
                    self.push_skin_to_slot(s, skin_engine.get_skin(scfg["skinId"]))
                except Exception:
                    pass
            if "scale" in patch:
                try:
                    sp = json.dumps({"scale": scfg["scale"]})
                    win.evaluate_js(
                        f"window.Phantom && window.Phantom.onAppearanceChange && window.Phantom.onAppearanceChange({sp})"
                    )
                except Exception:
                    pass
            if "x" in patch or "y" in patch:
                if IS_WINDOWS:
                    hwnd = hwnd_of(win)
                    if hwnd:
                        move_window_to(hwnd, scfg["x"], scfg["y"])
                if hasattr(win, "x") and hasattr(win, "y"):
                    try:
                        win.x = scfg["x"]
                        win.y = scfg["y"]
                    except Exception:
                        pass

        if any(self.slot_configs[idx]["enabled"] for idx in range(2, MAX_SLOTS + 1)):
            self._ensure_companion_roam_thread()
        else:
            self._stop_companion_roam_thread()
        return self.get_slot_config(s)

    def set_slots_count(
        self,
        count: int,
        *,
        skin_engine: Any = None,
        materialize: bool = True,
    ) -> list[dict[str, Any]]:
        """Set active desktop pet count (1..3) and update slot visibility (#36)."""
        n = max(1, min(MAX_SLOTS, int(count)))
        for s in range(1, MAX_SLOTS + 1):
            self.slot_configs[s]["enabled"] = s <= n
        self._persist_slot_configs()
        if materialize and self.is_resident_enabled():
            for s in range(1, MAX_SLOTS + 1):
                if s <= n:
                    if self._window_factory is not None or s == 1 or s in self.slots:
                        try:
                            self.show_slot(s, skin_engine=skin_engine)
                        except Exception:
                            pass
                else:
                    self.hide_slot(s)
        if n > 1 and self.is_resident_enabled():
            self._ensure_companion_roam_thread()
        else:
            self._stop_companion_roam_thread()
        return self.get_all_slot_configs()

    def move_slot_by(self, slot: int, dx: float, dy: float) -> list[int]:
        s = self._validate_slot(slot)
        self._slot_dragging.add(s)
        win = self.slots.get(s)
        if win is None:
            return [int(self.slot_configs[s]["x"]), int(self.slot_configs[s]["y"])]
        pos = move_slot_window_by(win, dx, dy)
        self.slot_configs[s]["x"], self.slot_configs[s]["y"] = int(pos[0]), int(pos[1])
        return pos

    def end_slot_drag(self, slot: int) -> tuple[int, int]:
        s = self._validate_slot(slot)
        self._slot_dragging.discard(s)
        win = self.slots.get(s)
        rect = get_slot_window_rect(win)
        if rect is not None:
            self.slot_configs[s]["x"], self.slot_configs[s]["y"] = int(rect[0]), int(rect[1])
        if s == 1:
            self.cfg["x"] = self.slot_configs[1]["x"]
            self.cfg["y"] = self.slot_configs[1]["y"]
        self._persist_slot_configs()
        return int(self.slot_configs[s]["x"]), int(self.slot_configs[s]["y"])

    def step_companion_roam(self, work_area: tuple[int, int, int, int] | None = None) -> list[dict[str, Any]]:
        """Execute one lightweight roam tick across enabled companion slots 2..3 (#36)."""
        wa = work_area or get_work_area()
        steps: list[dict[str, Any]] = []
        for s in range(2, MAX_SLOTS + 1):
            scfg = self.slot_configs[s]
            if not scfg.get("enabled"):
                continue
            step = self.roam_scheduler.step_slot(
                s,
                int(scfg["x"]),
                int(scfg["y"]),
                PET_WINDOW_W,
                PET_WINDOW_H,
                wa,
                enabled=bool(scfg.get("roamEnabled", True)),
                dragging=(s in self._slot_dragging),
            )
            if step.get("moved"):
                scfg["x"] = int(step["x"])
                scfg["y"] = int(step["y"])
                win = self.slots.get(s)
                if win is not None and IS_WINDOWS:
                    hwnd = hwnd_of(win)
                    if hwnd:
                        move_window_to(hwnd, scfg["x"], scfg["y"])
            steps.append(step)
        return steps

    def _ensure_companion_roam_thread(self) -> None:
        if self._window_factory is not None:
            # Skip spawning background threads when driven by fake test window factories
            return
        if not IS_WINDOWS:
            return
        if self._roam_thread and self._roam_thread.is_alive():
            return
        self._roam_stop.clear()
        self._roam_thread = threading.Thread(
            target=self._roam_loop,
            daemon=True,
            name="phantom-companion-roam",
        )
        self._roam_thread.start()

    def _stop_companion_roam_thread(self) -> None:
        self._roam_stop.set()

    def _roam_loop(self) -> None:
        while not self._roam_stop.wait(self.roam_scheduler.tick_interval_sec):
            try:
                if not self.is_resident_enabled():
                    continue
                self.step_companion_roam()
            except Exception:
                log.debug("companion roam loop error", exc_info=True)

    def push_skin_to_slot(self, slot: int, skin_payload: dict[str, Any]) -> bool:
        s = self._validate_slot(slot)
        win = self.slots.get(s)
        if win is None:
            return False
        try:
            raw = json.dumps(skin_payload, ensure_ascii=False)
            win.evaluate_js(f"window.Phantom && window.Phantom.onSkinChange && window.Phantom.onSkinChange({raw})")
            return True
        except Exception:
            return False

    def push_interaction_hook(self, payload: dict[str, Any], slot: int | None = None) -> int:
        """Dispatch Shell 3 hook payload cleanly without modifying ui/pet.js."""
        targets = [self.slots.get(self._validate_slot(slot))] if slot is not None else self.active_windows()
        sent = 0
        raw = json.dumps(payload, ensure_ascii=False)
        for win in targets:
            if win is None:
                continue
            try:
                win.evaluate_js(
                    f"window.Phantom && window.Phantom.onInteractionHook && window.Phantom.onInteractionHook({raw})"
                )
                sent += 1
            except Exception:
                pass
        return sent

    def active_windows(self) -> list[Any]:
        return [w for w in self.slots.values() if w is not None]

    def destroy_all(self) -> None:
        self._stop_companion_roam_thread()
        for s, win in list(self.slots.items()):
            try:
                if win is not None:
                    win.destroy()
            except Exception:
                log.debug("pet slot %s destroy failed", s, exc_info=True)
            self.slots.pop(s, None)
