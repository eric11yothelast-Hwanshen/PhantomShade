"""Autonomous desktop pet behaviors, physics, click-through hotkey, idle sleep & Pomodoro (#19, #21-#24).

All core calculations are exposed as pure functions so they can be unit-tested
deterministically without Windows APIs, timers, or a running GUI.
"""
from __future__ import annotations

import copy
import logging
import math
import random
import threading
import time
from typing import Any, Callable

from .win32_utils import (
    get_cursor_pos,
    get_foreground_window_rect,
    get_idle_seconds,
    get_window_rect,
    get_work_area,
    is_fullscreen_active,
    is_modifier_pressed,
    move_window_to,
    set_click_through,
)

log = logging.getLogger(__name__)


# ── #19 Click-through + modifier-key temporary unlock ────────

def effective_click_through(enabled: bool, modifier_held: bool) -> bool:
    """Return whether WS_EX_TRANSPARENT should currently be active (#19)."""
    return bool(enabled) and not bool(modifier_held)


class ClickThroughController:
    """Polls modifier key every 100ms when click-through is enabled (#19)."""

    def __init__(
        self,
        get_hwnd: Callable[[], int],
        get_settings: Callable[[], dict[str, Any]],
        on_state_change: Callable[[bool, bool], None] | None = None,
    ) -> None:
        self._get_hwnd = get_hwnd
        self._get_settings = get_settings
        self._on_state_change = on_state_change
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_effective: bool | None = None
        self._last_unlocked: bool = False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="phantom-click-through"
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def apply_now(self) -> bool:
        settings = self._get_settings() or {}
        enabled = bool(settings.get("clickThrough", False))
        modifier = str(settings.get("clickThroughModifier", "Alt"))
        held = is_modifier_pressed(modifier) if enabled else False
        eff = effective_click_through(enabled, held)
        hwnd = self._get_hwnd()
        if hwnd:
            set_click_through(hwnd, eff)
        self._last_effective = eff
        self._last_unlocked = enabled and held
        if self._on_state_change:
            try:
                self._on_state_change(enabled, self._last_unlocked)
            except Exception:
                pass
        return eff

    def _loop(self) -> None:
        while not self._stop.wait(0.1):
            try:
                settings = self._get_settings() or {}
                enabled = bool(settings.get("clickThrough", False))
                modifier = str(settings.get("clickThroughModifier", "Alt"))
                held = is_modifier_pressed(modifier) if enabled else False
                eff = effective_click_through(enabled, held)
                unlocked = enabled and held
                if eff != self._last_effective or unlocked != self._last_unlocked:
                    hwnd = self._get_hwnd()
                    if hwnd:
                        set_click_through(hwnd, eff)
                    self._last_effective = eff
                    self._last_unlocked = unlocked
                    if self._on_state_change:
                        self._on_state_change(enabled, unlocked)
            except Exception:
                log.debug("click-through poll error", exc_info=True)


# ── #21 Autonomous Desktop Walk / Taskbar Patrol ─────────────

def compute_walk_step(
    x: int,
    y: int,
    win_w: int,
    win_h: int,
    direction: int,
    work_area: tuple[int, int, int, int],
    cursor_pos: tuple[int, int] | None = None,
    hidden: bool = False,
    fullscreen: bool = False,
    dragging: bool = False,
    step_px: int = 4,
    proximity_px: int = 80,
) -> dict[str, Any]:
    """Compute one pure-logic patrol step along the top of the taskbar (#21)."""
    left, top, right, bottom = work_area
    dir_sign = -1 if direction < 0 else 1
    floor_y = max(top, bottom - win_h)

    if hidden:
        return {"x": x, "y": y, "direction": dir_sign, "paused": True, "reason": "hidden", "moved": False}
    if fullscreen:
        return {"x": x, "y": y, "direction": dir_sign, "paused": True, "reason": "fullscreen", "moved": False}
    if dragging:
        return {"x": x, "y": y, "direction": dir_sign, "paused": True, "reason": "dragging", "moved": False}

    if cursor_pos is not None:
        cx, cy = cursor_pos
        pet_cx = x + win_w / 2.0
        pet_cy = y + win_h / 2.0
        dist = math.hypot(cx - pet_cx, cy - pet_cy)
        if dist < proximity_px:
            return {"x": x, "y": y, "direction": dir_sign, "paused": True, "reason": "cursor_near", "moved": False}

    max_x = max(left, right - win_w)
    nx = x + dir_sign * max(1, int(step_px))
    if nx <= left:
        nx = left
        dir_sign = 1
    elif nx >= max_x:
        nx = max_x
        dir_sign = -1

    ny = floor_y
    return {
        "x": int(nx),
        "y": int(ny),
        "direction": dir_sign,
        "paused": False,
        "reason": "",
        "moved": (nx != x or ny != y),
    }


class WalkBehavior:
    """Background daemon thread that patrols along the taskbar top (#21)."""

    def __init__(
        self,
        get_hwnd: Callable[[], int],
        is_enabled: Callable[[], bool],
        is_hidden: Callable[[], bool],
        is_dragging: Callable[[], bool],
        on_direction: Callable[[int], None] | None = None,
        on_rest_state: Callable[[bool], None] | None = None,
    ) -> None:
        self._get_hwnd = get_hwnd
        self._is_enabled = is_enabled
        self._is_hidden = is_hidden
        self._is_dragging = is_dragging
        self._on_direction = on_direction
        self._on_rest_state = on_rest_state
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._direction = 1
        self._rest_until = 0.0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="phantom-walk")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        resting = False
        while not self._stop.wait(0.08):
            try:
                if not self._is_enabled():
                    if resting and self._on_rest_state:
                        resting = False
                        self._on_rest_state(False)
                    continue
                hwnd = self._get_hwnd()
                if not hwnd:
                    continue
                now = time.monotonic()
                if now < self._rest_until:
                    continue
                if resting:
                    resting = False
                    if self._on_rest_state:
                        self._on_rest_state(False)
                # Occasional random rest pause
                if random.random() < 0.008:
                    self._rest_until = now + random.uniform(2.0, 5.0)
                    resting = True
                    if self._on_rest_state:
                        self._on_rest_state(True)
                    continue

                x, y, w, h = get_window_rect(hwnd)
                wa = get_work_area()
                cursor = get_cursor_pos()
                fs = is_fullscreen_active(hwnd)
                res = compute_walk_step(
                    x, y, w, h,
                    direction=self._direction,
                    work_area=wa,
                    cursor_pos=cursor,
                    hidden=self._is_hidden(),
                    fullscreen=fs,
                    dragging=self._is_dragging(),
                )
                if res["direction"] != self._direction:
                    self._direction = res["direction"]
                    if self._on_direction:
                        self._on_direction(self._direction)
                if not res["paused"] and res["moved"]:
                    move_window_to(hwnd, res["x"], res["y"])
            except Exception:
                log.debug("walk loop error", exc_info=True)


# ── #22 Foreground Window Sitting ────────────────────────────

def compute_sit_target(
    fg_rect: dict[str, Any] | None,
    win_w: int,
    win_h: int,
    work_area: tuple[int, int, int, int],
    current_pos: tuple[int, int] | None = None,
    threshold_px: int = 6,
) -> dict[str, Any]:
    """Compute target (x, y) for sitting on the foreground window's titlebar (#22).

    Falls back to the taskbar top when the foreground window is missing, minimized, or fullscreen.
    """
    left, top, right, bottom = work_area
    max_x = max(left, right - win_w)
    floor_y = max(top, bottom - win_h)

    use_taskbar = (
        fg_rect is None
        or bool(fg_rect.get("minimized"))
        or bool(fg_rect.get("fullscreen"))
        or int(fg_rect.get("width", 0)) < win_w
    )
    if use_taskbar:
        tx = current_pos[0] if current_pos is not None else max_x - 32
        tx = max(left, min(max_x, int(tx)))
        ty = floor_y
        mode = "taskbar"
    else:
        fg_right = int(fg_rect["right"])
        fg_top = int(fg_rect["top"])
        # Sit inset from top-right of the foreground window's titlebar
        tx = max(left, min(max_x, fg_right - win_w - 20))
        ty = max(top, min(floor_y, fg_top - win_h + 28))
        mode = "window"

    should_move = True
    if current_pos is not None:
        dist = math.hypot(tx - current_pos[0], ty - current_pos[1])
        should_move = dist > threshold_px

    return {
        "x": int(tx),
        "y": int(ty),
        "mode": mode,
        "should_move": should_move,
    }


class SitBehavior:
    """Background daemon thread that keeps the pet perched on the foreground window (#22)."""

    def __init__(
        self,
        get_hwnd: Callable[[], int],
        is_enabled: Callable[[], bool],
        is_hidden: Callable[[], bool],
        is_dragging: Callable[[], bool],
    ) -> None:
        self._get_hwnd = get_hwnd
        self._is_enabled = is_enabled
        self._is_hidden = is_hidden
        self._is_dragging = is_dragging
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="phantom-sit")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(0.5):
            try:
                if not self._is_enabled() or self._is_hidden() or self._is_dragging():
                    continue
                hwnd = self._get_hwnd()
                if not hwnd:
                    continue
                x, y, w, h = get_window_rect(hwnd)
                wa = get_work_area()
                fg = get_foreground_window_rect(self_hwnd=hwnd)
                target = compute_sit_target(fg, w, h, wa, current_pos=(x, y))
                if target["should_move"]:
                    move_window_to(hwnd, target["x"], target["y"])
            except Exception:
                log.debug("sit loop error", exc_info=True)


# ── #23 Gravity Drop & Edge Snap Physics ─────────────────────

def compute_edge_snap_target(
    x: int,
    y: int,
    win_w: int,
    win_h: int,
    work_area: tuple[int, int, int, int],
) -> tuple[int, int]:
    """Snap to the nearer left or right edge of work_area (#23)."""
    left, top, right, bottom = work_area
    center_x = x + win_w / 2.0
    mid_x = (left + right) / 2.0
    tx = left if center_x < mid_x else max(left, right - win_w)
    ty = max(top, min(max(top, bottom - win_h), y))
    return int(tx), int(ty)


def compute_gravity_trajectory(
    start_x: int,
    start_y: int,
    floor_y: int,
    v0: float = 0.0,
    gravity: float = 1800.0,
    restitution: float = 0.38,
    dt: float = 0.016,
    max_steps: int = 240,
) -> list[tuple[int, int]]:
    """Simulate vertical gravity fall to floor_y with a single dampened bounce (#23).

    Returns a list of (x, y) integer coordinates ending at (start_x, floor_y).
    """
    if start_y >= floor_y:
        return [(int(start_x), int(floor_y))]

    y = float(start_y)
    vy = float(v0)
    bounces = 0
    frames: list[tuple[int, int]] = []

    for _ in range(max_steps):
        vy += gravity * dt
        y += vy * dt
        if y >= floor_y:
            y = float(floor_y)
            frames.append((int(start_x), int(round(y))))
            if bounces == 0 and abs(vy) * restitution >= 90.0:
                vy = -abs(vy) * restitution
                bounces += 1
            else:
                break
        else:
            frames.append((int(start_x), int(round(y))))

    if not frames or frames[-1][1] != int(floor_y):
        frames.append((int(start_x), int(floor_y)))
    return frames


def run_drop_animation(
    hwnd: int,
    mode: str,
    on_done: Callable[[int, int], None] | None = None,
) -> threading.Thread | None:
    """Run edge-snap or gravity animation on a short daemon thread after drag_end (#23)."""
    if mode not in ("edge", "gravity") or not hwnd:
        return None

    def worker() -> None:
        try:
            x, y, w, h = get_window_rect(hwnd)
            wa = get_work_area()
            if mode == "edge":
                tx, ty = compute_edge_snap_target(x, y, w, h, wa)
                steps = 12
                for i in range(1, steps + 1):
                    t = i / steps
                    ease = 1.0 - (1.0 - t) ** 3
                    nx = int(round(x + (tx - x) * ease))
                    ny = int(round(y + (ty - y) * ease))
                    move_window_to(hwnd, nx, ny)
                    time.sleep(0.014)
                if on_done:
                    on_done(tx, ty)
            elif mode == "gravity":
                floor_y = max(wa[1], wa[3] - h)
                frames = compute_gravity_trajectory(x, y, floor_y)
                for fx, fy in frames:
                    move_window_to(hwnd, fx, fy)
                    time.sleep(0.016)
                if on_done and frames:
                    on_done(frames[-1][0], frames[-1][1])
        except Exception:
            log.debug("drop animation failed", exc_info=True)

    t = threading.Thread(target=worker, daemon=True, name="phantom-drop-physics")
    t.start()
    return t


# ── #24 Idle Sleep & Pomodoro Focus Companion ────────────────

def should_enter_sleep(idle_seconds: float | None, threshold_min: int) -> bool:
    """Return True when system idle time exceeds threshold_min minutes (#24)."""
    if idle_seconds is None or threshold_min <= 0:
        return False
    return idle_seconds >= float(threshold_min) * 60.0


class PomodoroTimer:
    """Pure-logic focus -> break -> focus state machine (#24)."""

    def __init__(self, focus_min: int = 25, break_min: int = 5) -> None:
        self.focus_min = max(1, int(focus_min))
        self.break_min = max(1, int(break_min))
        self.phase: str = "idle"  # "idle" | "focus" | "break"
        self.paused: bool = False
        self.remaining_sec: float = float(self.focus_min * 60)
        self.completed_focus: int = 0

    def configure(self, focus_min: int, break_min: int) -> None:
        self.focus_min = max(1, int(focus_min))
        self.break_min = max(1, int(break_min))
        if self.phase == "idle":
            self.remaining_sec = float(self.focus_min * 60)

    def start(self) -> dict[str, Any]:
        self.phase = "focus"
        self.paused = False
        self.remaining_sec = float(self.focus_min * 60)
        return self.snapshot()

    def pause(self) -> dict[str, Any]:
        if self.phase != "idle":
            self.paused = True
        return self.snapshot()

    def resume(self) -> dict[str, Any]:
        if self.phase != "idle":
            self.paused = False
        return self.snapshot()

    def reset(self) -> dict[str, Any]:
        self.phase = "idle"
        self.paused = False
        self.remaining_sec = float(self.focus_min * 60)
        return self.snapshot()

    def skip(self) -> dict[str, Any]:
        """Skip the current phase immediately and return the transition event."""
        if self.phase == "focus":
            self.completed_focus += 1
            self.phase = "break"
            self.paused = False
            self.remaining_sec = float(self.break_min * 60)
            return {
                "event": "break_start",
                "phase": self.phase,
                "message": f"☕ Focus done! Time for a {self.break_min}-min break.",
            }
        elif self.phase == "break":
            self.phase = "focus"
            self.paused = False
            self.remaining_sec = float(self.focus_min * 60)
            return {
                "event": "focus_start",
                "phase": self.phase,
                "message": f"🍅 Break over! Starting a {self.focus_min}-min focus session.",
            }
        return {"event": "none", "phase": self.phase, "message": ""}

    def tick(self, elapsed_sec: float) -> dict[str, Any] | None:
        """Advance timer by elapsed_sec; returns transition event dict if phase flipped."""
        if self.phase == "idle" or self.paused or elapsed_sec <= 0:
            return None
        self.remaining_sec -= float(elapsed_sec)
        if self.remaining_sec <= 0:
            return self.skip()
        return None

    def snapshot(self) -> dict[str, Any]:
        return {
            "phase": self.phase,
            "paused": self.paused,
            "remainingSec": max(0, int(math.ceil(self.remaining_sec))),
            "focusMin": self.focus_min,
            "breakMin": self.break_min,
            "completedFocus": self.completed_focus,
        }


class CompanionMonitor:
    """Runs IdleSleepMonitor + PomodoroTimer + HealthReminderScheduler in a single 1s daemon thread (#24, #37)."""

    def __init__(
        self,
        get_settings: Callable[[], dict[str, Any]],
        on_sleep_change: Callable[[bool], None],
        on_pomodoro_event: Callable[[dict[str, Any]], None],
        on_health_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._get_settings = get_settings
        self._on_sleep_change = on_sleep_change
        self._on_pomodoro_event = on_pomodoro_event
        self._on_health_event = on_health_event
        self.pomodoro = PomodoroTimer()
        self.health = HealthReminderScheduler()
        self._sleeping = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="phantom-companion")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def snooze_current(self, kind: str = "", minutes: int = 5) -> dict[str, Any]:
        """Snooze a health or pomodoro reminder for `minutes` (default 5 min, #37)."""
        k = str(kind or "").strip().lower()
        if not k and self.health.active_prompt:
            k = str(self.health.active_prompt.get("kind") or "")
        if k == "pomodoro":
            return self.health.snooze("pomodoro", minutes=minutes)
        return self.health.snooze(k or "water", minutes=minutes)

    def _emit_reminder(self, ev: dict[str, Any]) -> None:
        if callable(self._on_health_event):
            try:
                self._on_health_event(ev)
            except Exception:
                log.debug("on_health_event failed", exc_info=True)
        else:
            try:
                self._on_pomodoro_event(ev)
            except Exception:
                log.debug("on_pomodoro_event fallback failed", exc_info=True)

    def _loop(self) -> None:
        last = time.monotonic()
        while not self._stop.wait(1.0):
            now = time.monotonic()
            dt = now - last
            last = now
            try:
                settings = self._get_settings() or {}
                # Idle sleep check
                threshold = int(settings.get("idleSleepMin", 10))
                idle_sec = get_idle_seconds()
                sleeping = should_enter_sleep(idle_sec, threshold)
                if sleeping != self._sleeping:
                    self._sleeping = sleeping
                    self._on_sleep_change(sleeping)

                # Pomodoro tick (respects C1 focusMin / breakMin)
                if settings.get("pomodoroEnabled"):
                    self.pomodoro.configure(
                        int(settings.get("focusMin", 25)),
                        int(settings.get("breakMin", 5)),
                    )
                    if self.pomodoro.phase == "idle":
                        self.pomodoro.start()
                    ev = self.pomodoro.tick(dt)
                    if ev and ev.get("event") in ("break_start", "focus_start"):
                        ev.setdefault("bypassDnd", False)
                        ev.setdefault("snoozeMin", 5)
                        self._on_pomodoro_event(ev)
                elif self.pomodoro.phase != "idle":
                    self.pomodoro.reset()

                # Health reminder scheduler (#37)
                if "waterEnabled" in settings or "stretchEnabled" in settings:
                    self.health.configure(
                        water_enabled=bool(settings.get("waterEnabled", self.health.water_enabled)),
                        water_interval_min=int(settings.get("waterIntervalMin", self.health.water_interval_min)),
                        stretch_enabled=bool(settings.get("stretchEnabled", self.health.stretch_enabled)),
                        stretch_interval_min=int(settings.get("stretchIntervalMin", self.health.stretch_interval_min)),
                    )
                for h_ev in self.health.tick(dt):
                    self._emit_reminder(h_ev)
            except Exception:
                log.debug("companion monitor error", exc_info=True)


# ── #35 Cursor Gaze, Proximity Reaction & Shake/Petting Hooks ─

MAX_INTERACTION_PARTICLES = 20
PARTICLE_TARGET_FPS = 30
VALID_PROXIMITY_MODES: tuple[str, ...] = ("off", "avoid", "wave")


def compute_cursor_gaze(
    cursor_pos: tuple[float, float] | None,
    win_rect: tuple[int, int, int, int] | None,
    max_angle_deg: float = 12.0,
) -> dict[str, Any]:
    """Compute bounded cursor gaze angles (<= ±12 deg) and normalized eye offsets (#35)."""
    cap = max(1.0, min(25.0, float(max_angle_deg)))
    if cursor_pos is None or win_rect is None:
        return {"angleDeg": 0.0, "dx": 0.0, "dy": 0.0, "distance": 0.0}
    cx, cy = float(cursor_pos[0]), float(cursor_pos[1])
    wx, wy, ww, wh = win_rect
    pet_cx = wx + max(1.0, float(ww)) * 0.5
    pet_cy = wy + max(1.0, float(wh)) * 0.65
    vx = cx - pet_cx
    vy = cy - pet_cy
    dist = math.hypot(vx, vy)
    ref_radius = max(120.0, max(float(ww), float(wh)) * 1.4)
    nx = max(-1.0, min(1.0, vx / ref_radius))
    ny = max(-1.0, min(1.0, vy / ref_radius))
    angle = max(-cap, min(cap, nx * cap))
    return {
        "angleDeg": round(angle, 3),
        "dx": round(nx, 4),
        "dy": round(ny, 4),
        "distance": round(dist, 2),
    }


def compute_proximity_behavior(
    cursor_pos: tuple[float, float] | None,
    win_rect: tuple[int, int, int, int] | None,
    mode: str = "off",
    threshold_px: float = 110.0,
    step_px: int = 14,
    work_area: tuple[int, int, int, int] | None = None,
) -> dict[str, Any]:
    """Compute hover avoid/wave reaction when cursor approaches the pet (#35)."""
    m = str(mode or "off").strip().lower()
    if m not in VALID_PROXIMITY_MODES or m == "off" or cursor_pos is None or win_rect is None:
        return {"action": "none", "targetX": None, "targetY": None, "distance": None}

    cx, cy = float(cursor_pos[0]), float(cursor_pos[1])
    wx, wy, ww, wh = int(win_rect[0]), int(win_rect[1]), int(win_rect[2]), int(win_rect[3])
    pet_cx = wx + ww * 0.5
    pet_cy = wy + wh * 0.65
    dx = pet_cx - cx
    dy = pet_cy - cy
    dist = math.hypot(dx, dy)
    if dist > float(threshold_px):
        return {"action": "none", "targetX": wx, "targetY": wy, "distance": round(dist, 2)}

    if m == "wave":
        return {"action": "wave", "targetX": wx, "targetY": wy, "distance": round(dist, 2)}

    # m == "avoid": push away horizontally/vertically clamped to work_area
    if dist < 1e-3:
        ux, uy = 1.0, 0.0
    else:
        ux, uy = dx / dist, dy / dist
    tx = int(round(wx + ux * max(4, int(step_px))))
    ty = int(round(wy + uy * max(2, int(step_px // 2))))
    if work_area is not None:
        left, top, right, bottom = work_area
        tx = max(left, min(max(left, right - ww), tx))
        ty = max(top, min(max(top, bottom - wh), ty))
    return {"action": "avoid", "targetX": tx, "targetY": ty, "distance": round(dist, 2)}


def detect_shake_gesture(
    samples: list[dict[str, Any]],
    now_ms: float,
    min_distance_px: float = 160.0,
    window_ms: float = 700.0,
    min_reversals: int = 3,
) -> bool:
    """Detect rapid drag/pointer shake gesture within window_ms (#35)."""
    if not isinstance(samples, list) or len(samples) < 4:
        return False
    recent = [s for s in samples if (now_ms - float(s.get("t", 0))) <= window_ms]
    if len(recent) < 4:
        return False
    total_dist = 0.0
    last_dir = 0
    reversals = 0
    for idx in range(1, len(recent)):
        dx = float(recent[idx].get("x", 0)) - float(recent[idx - 1].get("x", 0))
        dy = float(recent[idx].get("y", 0)) - float(recent[idx - 1].get("y", 0))
        total_dist += math.hypot(dx, dy)
        if abs(dx) >= 8.0:
            d = 1 if dx > 0 else -1
            if last_dir != 0 and d != last_dir:
                reversals += 1
            last_dir = d
    return total_dist >= min_distance_px and reversals >= min_reversals


class InteractionHookEngine:
    """Contract-driven interaction engine for gaze, proximity, click/pet/shake & particles (#35, #43)."""

    def __init__(
        self,
        gaze_enabled: bool = True,
        max_angle_deg: float = 12.0,
        proximity_mode: str = "wave",
        max_particles: int = MAX_INTERACTION_PARTICLES,
        particle_fps: int = PARTICLE_TARGET_FPS,
    ) -> None:
        self.gaze_enabled = bool(gaze_enabled)
        self.max_angle_deg = max(1.0, min(12.0, float(max_angle_deg)))
        self.proximity_mode = proximity_mode if proximity_mode in VALID_PROXIMITY_MODES else "off"
        self.max_particles = min(MAX_INTERACTION_PARTICLES, max(1, int(max_particles)))
        self.particle_fps = min(PARTICLE_TARGET_FPS, max(10, int(particle_fps)))
        self._lock = threading.Lock()
        self._active_particles = 0

    def configure(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            return self.snapshot()
        with self._lock:
            if "gazeEnabled" in patch:
                self.gaze_enabled = bool(patch["gazeEnabled"])
            if "maxAngleDeg" in patch:
                try:
                    self.max_angle_deg = max(1.0, min(12.0, float(patch["maxAngleDeg"])))
                except (TypeError, ValueError):
                    pass
            if "proximityMode" in patch:
                pm = str(patch["proximityMode"] or "off").strip().lower()
                if pm in VALID_PROXIMITY_MODES:
                    self.proximity_mode = pm
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "gazeEnabled": self.gaze_enabled,
                "maxAngleDeg": self.max_angle_deg,
                "proximityMode": self.proximity_mode,
                "maxParticles": self.max_particles,
                "particleFps": self.particle_fps,
                "activeParticles": self._active_particles,
            }

    def sample_gaze(
        self,
        cursor_pos: tuple[float, float] | None,
        win_rect: tuple[int, int, int, int] | None,
    ) -> dict[str, Any]:
        if not self.gaze_enabled:
            return {"angleDeg": 0.0, "dx": 0.0, "dy": 0.0, "distance": 0.0, "enabled": False}
        gaze = compute_cursor_gaze(cursor_pos, win_rect, max_angle_deg=self.max_angle_deg)
        gaze["enabled"] = True
        return gaze

    def clear_particles(self) -> int:
        with self._lock:
            self._active_particles = 0
            return 0

    def spawn_particles(self, count: int) -> int:
        with self._lock:
            self._active_particles = min(self.max_particles, self._active_particles + max(0, int(count)))
            return self._active_particles

    def trigger_event(
        self,
        kind: str,
        *,
        skin_engine: Any = None,
        pack_id: str | None = None,
        locale: str = "zh-TW",
        particles_enabled: bool = True,
    ) -> dict[str, Any]:
        ev = str(kind or "click").strip().lower()
        cat_map = {
            "click": "idle",
            "petting": "petting",
            "shake": "shake",
            "wave": "idle",
        }
        state_map = {
            "click": "idle",
            "petting": "petting",
            "shake": "error",
            "wave": "done",
        }
        quote_cat = cat_map.get(ev, "idle")
        quote = ""
        sound_url: str | None = None
        if skin_engine is not None:
            try:
                quote = skin_engine.pick_persona_quote(quote_cat, pack_id=pack_id, locale=locale)
            except Exception:
                quote = ""
            try:
                sound_ev = "petting" if ev == "petting" else ("error" if ev == "shake" else "")
                if sound_ev:
                    sound_url = skin_engine.resolve_sound(sound_ev, pack_id=pack_id)
            except Exception:
                sound_url = None
        if not quote:
            quote = "Hehe, that tickles! ✨" if ev == "petting" else ("Whoa! Dizzy~ 💫" if ev == "shake" else "Hi! 👋")

        spawned = 0
        if particles_enabled:
            want = 6 if ev == "petting" else (5 if ev == "shake" else 3)
            spawned = self.spawn_particles(want)

        return {
            "event": ev,
            "state": state_map.get(ev, "idle"),
            "quote": quote,
            "particles": spawned,
            "maxParticles": self.max_particles,
            "particleFps": self.particle_fps,
            "soundUrl": sound_url,
            "ts": int(time.time() * 1000),
        }


# ── #36 Companion Slot Roam Scheduler ─────────────────────────

class CompanionRoamScheduler:
    """Lightweight pure-logic roam calculator for companion slots 2..3 (slot 1 excluded, #36)."""

    def __init__(self, step_px: int = 3, tick_interval_sec: float = 0.25) -> None:
        self.step_px = max(1, int(step_px))
        self.tick_interval_sec = max(0.1, float(tick_interval_sec))
        self._directions: dict[int, int] = {2: 1, 3: -1}

    def step_slot(
        self,
        slot: int,
        x: int,
        y: int,
        win_w: int,
        win_h: int,
        work_area: tuple[int, int, int, int],
        *,
        enabled: bool = True,
        dragging: bool = False,
    ) -> dict[str, Any]:
        s = int(slot)
        if s == 1:
            return {"slot": s, "x": x, "y": y, "moved": False, "reason": "primary_slot_excluded"}
        if not enabled or dragging:
            return {"slot": s, "x": x, "y": y, "moved": False, "reason": "disabled_or_dragging"}
        d = self._directions.get(s, 1)
        res = compute_walk_step(
            x, y, win_w, win_h,
            direction=d,
            work_area=work_area,
            step_px=self.step_px,
        )
        self._directions[s] = int(res["direction"])
        res["slot"] = s
        return res


# ── #37 Health Reminders (Water / Stretch / Pomodoro Snooze) ──

class HealthReminderScheduler:
    """Configurable interval water & stretch/eye-rest reminders + 5-min snooze (#37)."""

    def __init__(
        self,
        *,
        water_enabled: bool = False,
        water_interval_min: int = 45,
        stretch_enabled: bool = False,
        stretch_interval_min: int = 30,
    ) -> None:
        self.water_enabled = bool(water_enabled)
        self.water_interval_min = max(1, min(240, int(water_interval_min)))
        self.stretch_enabled = bool(stretch_enabled)
        self.stretch_interval_min = max(1, min(240, int(stretch_interval_min)))
        self._water_elapsed = 0.0
        self._stretch_elapsed = 0.0
        self._snooze_timers: dict[str, float] = {}
        self.active_prompt: dict[str, Any] | None = None
        self._counter = 0

    def configure(
        self,
        *,
        water_enabled: bool | None = None,
        water_interval_min: int | None = None,
        stretch_enabled: bool | None = None,
        stretch_interval_min: int | None = None,
    ) -> dict[str, Any]:
        if water_enabled is not None:
            self.water_enabled = bool(water_enabled)
            if not self.water_enabled:
                self._water_elapsed = 0.0
                self._snooze_timers.pop("water", None)
        if water_interval_min is not None:
            self.water_interval_min = max(1, min(240, int(water_interval_min)))
        if stretch_enabled is not None:
            self.stretch_enabled = bool(stretch_enabled)
            if not self.stretch_enabled:
                self._stretch_elapsed = 0.0
                self._snooze_timers.pop("stretch", None)
        if stretch_interval_min is not None:
            self.stretch_interval_min = max(1, min(240, int(stretch_interval_min)))
        return self.snapshot()

    def _build_event(self, kind: str) -> dict[str, Any]:
        self._counter += 1
        if kind == "water":
            return {
                "id": f"rem-{self._counter}",
                "kind": "water",
                "title": "Hydration Check",
                "message": "💧 Time for a sip of water! Stay hydrated.",
                "animation": "petting",
                "snoozeMin": 5,
                "bypassDnd": False,
                "triggeredAt": int(time.time() * 1000),
            }
        if kind == "stretch":
            return {
                "id": f"rem-{self._counter}",
                "kind": "stretch",
                "title": "Stretch & Eye Rest",
                "message": "🧘 Look 20ft away for 20s and stretch your shoulders!",
                "animation": "done",
                "snoozeMin": 5,
                "bypassDnd": False,
                "triggeredAt": int(time.time() * 1000),
            }
        return {
            "id": f"rem-{self._counter}",
            "kind": "pomodoro",
            "title": "Focus Reminder",
            "message": "🍅 Pomodoro reminder! Ready for the next interval?",
            "animation": "done",
            "snoozeMin": 5,
            "bypassDnd": False,
            "triggeredAt": int(time.time() * 1000),
        }

    def trigger_now(self, kind: str) -> dict[str, Any]:
        ev = self._build_event(str(kind or "water").strip().lower())
        self.active_prompt = ev
        return dict(ev)

    def snooze(self, kind: str = "water", minutes: int = 5) -> dict[str, Any]:
        k = str(kind or "water").strip().lower()
        mins = max(1, min(60, int(minutes)))
        self._snooze_timers[k] = float(mins * 60)
        if self.active_prompt and self.active_prompt.get("kind") == k:
            self.active_prompt = None
        return self.snapshot()

    def dismiss_prompt(self) -> None:
        self.active_prompt = None

    def tick(self, dt_sec: float) -> list[dict[str, Any]]:
        """Advance elapsed & snooze timers by dt_sec; return newly fired reminders."""
        dt = float(dt_sec or 0.0)
        if dt <= 0:
            return []
        fired: list[dict[str, Any]] = []

        # Process active 5-min snooze countdowns first
        for k in list(self._snooze_timers.keys()):
            self._snooze_timers[k] -= dt
            if self._snooze_timers[k] <= 0:
                self._snooze_timers.pop(k, None)
                ev = self.trigger_now(k)
                fired.append(ev)

        if self.water_enabled and "water" not in self._snooze_timers:
            self._water_elapsed += dt
            if self._water_elapsed >= self.water_interval_min * 60.0:
                self._water_elapsed = 0.0
                ev = self.trigger_now("water")
                fired.append(ev)

        if self.stretch_enabled and "stretch" not in self._snooze_timers:
            self._stretch_elapsed += dt
            if self._stretch_elapsed >= self.stretch_interval_min * 60.0:
                self._stretch_elapsed = 0.0
                ev = self.trigger_now("stretch")
                fired.append(ev)

        return fired

    def snapshot(self) -> dict[str, Any]:
        return {
            "waterEnabled": self.water_enabled,
            "waterIntervalMin": self.water_interval_min,
            "waterRemainingSec": max(0, int(round(self.water_interval_min * 60.0 - self._water_elapsed)))
            if self.water_enabled else 0,
            "stretchEnabled": self.stretch_enabled,
            "stretchIntervalMin": self.stretch_interval_min,
            "stretchRemainingSec": max(0, int(round(self.stretch_interval_min * 60.0 - self._stretch_elapsed)))
            if self.stretch_enabled else 0,
            "snoozed": {k: max(0, int(math.ceil(v))) for k, v in self._snooze_timers.items()},
            "activePrompt": copy.deepcopy(self.active_prompt),
        }


# ── #38 Screen-Edge Probe Hide Mode ───────────────────────────

def compute_edge_probe_geometry(
    x: int,
    y: int,
    win_w: int,
    win_h: int,
    work_area: tuple[int, int, int, int],
    *,
    peek_ratio: float = 0.45,
    edge_threshold_px: int = 32,
) -> dict[str, Any]:
    """Compute left/right edge proximity and tucked vs revealed coordinates (#38)."""
    left, top, right, bottom = work_area
    w = max(40, int(win_w))
    h = max(40, int(win_h))
    ratio = max(0.2, min(0.8, float(peek_ratio)))
    thresh = max(4, int(edge_threshold_px))
    clamped_y = max(top, min(max(top, bottom - h), int(y)))

    dist_left = abs(int(x) - left)
    dist_right = abs((int(x) + w) - right)
    near_left = int(x) <= left + thresh
    near_right = (int(x) + w) >= (right - thresh)

    side = "none"
    if near_left and (not near_right or dist_left <= dist_right):
        side = "left"
    elif near_right:
        side = "right"

    if side == "left":
        tuck_x = int(round(left - w * (1.0 - ratio)))
        reveal_x = left
    elif side == "right":
        tuck_x = int(round(right - w * ratio))
        reveal_x = max(left, right - w)
    else:
        tuck_x = int(x)
        reveal_x = int(x)

    return {
        "side": side,
        "nearEdge": side != "none",
        "tuckX": tuck_x,
        "tuckY": clamped_y,
        "revealX": reveal_x,
        "revealY": clamped_y,
        "peekRatio": ratio,
    }


class EdgeProbeController:
    """State machine for half-body screen-edge probe hiding & auto-reveal (#38)."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        peek_ratio: float = 0.45,
        edge_threshold_px: int = 32,
        rehide_delay_sec: float = 4.0,
    ) -> None:
        self.enabled = bool(enabled)
        self.peek_ratio = max(0.2, min(0.8, float(peek_ratio)))
        self.edge_threshold_px = max(4, int(edge_threshold_px))
        self.rehide_delay_sec = max(1.0, float(rehide_delay_sec))
        self.state: str = "normal"  # normal | tucked_left | tucked_right | revealed_left | revealed_right
        self.side: str = "none"
        self._last_geometry: dict[str, Any] | None = None
        self._reveal_until: float = 0.0

    def configure(self, patch: dict[str, Any]) -> dict[str, Any]:
        if isinstance(patch, dict):
            if "enabled" in patch:
                self.enabled = bool(patch["enabled"])
                if not self.enabled:
                    self.state = "normal"
                    self.side = "none"
            if "peekRatio" in patch:
                try:
                    self.peek_ratio = max(0.2, min(0.8, float(patch["peekRatio"])))
                except (TypeError, ValueError):
                    pass
            if "rehideDelaySec" in patch:
                try:
                    self.rehide_delay_sec = max(1.0, float(patch["rehideDelaySec"]))
                except (TypeError, ValueError):
                    pass
        return self.snapshot()

    def on_drag_end(
        self,
        x: int,
        y: int,
        win_w: int,
        win_h: int,
        work_area: tuple[int, int, int, int],
    ) -> dict[str, Any]:
        geom = compute_edge_probe_geometry(
            x, y, win_w, win_h, work_area,
            peek_ratio=self.peek_ratio,
            edge_threshold_px=self.edge_threshold_px,
        )
        self._last_geometry = geom
        if not self.enabled or not geom["nearEdge"]:
            self.state = "normal"
            self.side = "none"
            return {"tucked": False, "state": self.state, "targetX": int(x), "targetY": int(y), "geometry": geom}

        self.side = geom["side"]
        self.state = f"tucked_{self.side}"
        return {
            "tucked": True,
            "state": self.state,
            "side": self.side,
            "targetX": geom["tuckX"],
            "targetY": geom["tuckY"],
            "geometry": geom,
        }

    def evaluate_reveal(
        self,
        cursor_pos: tuple[float, float] | None = None,
        win_rect: tuple[int, int, int, int] | None = None,
        *,
        has_new_notification: bool = False,
        now: float | None = None,
        hover_margin_px: int = 24,
    ) -> dict[str, Any]:
        ts = time.monotonic() if now is None else float(now)
        if not self.enabled or self.side not in ("left", "right") or self._last_geometry is None:
            return {"action": "none", "state": self.state}

        cursor_near = False
        if cursor_pos is not None and win_rect is not None:
            cx, cy = float(cursor_pos[0]), float(cursor_pos[1])
            wx, wy, ww, wh = win_rect
            m = int(hover_margin_px)
            cursor_near = (wx - m <= cx <= wx + ww + m) and (wy - m <= cy <= wy + wh + m)

        if cursor_near or has_new_notification:
            self._reveal_until = ts + self.rehide_delay_sec
            if self.state.startswith("tucked_"):
                self.state = f"revealed_{self.side}"
                return {
                    "action": "reveal",
                    "reason": "notification" if has_new_notification else "cursor",
                    "state": self.state,
                    "targetX": self._last_geometry["revealX"],
                    "targetY": self._last_geometry["revealY"],
                }
            return {"action": "none", "state": self.state}

        if self.state.startswith("revealed_") and ts >= self._reveal_until:
            self.state = f"tucked_{self.side}"
            return {
                "action": "tuck",
                "reason": "cooldown",
                "state": self.state,
                "targetX": self._last_geometry["tuckX"],
                "targetY": self._last_geometry["tuckY"],
            }
        return {"action": "none", "state": self.state}

    def snapshot(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "state": self.state,
            "side": self.side,
            "peekRatio": self.peek_ratio,
            "rehideDelaySec": self.rehide_delay_sec,
            "geometry": copy.deepcopy(self._last_geometry),
        }


# ── #39 Persona Quote Dispatcher ──────────────────────────────

class PersonaQuoteDispatcher:
    """Selects non-repeating character-specific quotes for events & idle chatter (#39)."""

    def __init__(self, skin_engine: Any = None, rng: random.Random | None = None) -> None:
        self._skin_engine = skin_engine
        self._rng = rng or random.Random()
        self._last_quote: dict[str, str] = {}

    def pick(
        self,
        category: str,
        *,
        skin_engine: Any = None,
        pack_id: str | None = None,
        locale: str = "zh-TW",
    ) -> str:
        eng = skin_engine or self._skin_engine
        if eng is None:
            return ""
        quotes = eng.get_persona_quotes(pack_id)
        cat = str(category or "idle").strip()
        loc = "zh-TW" if str(locale).lower().startswith("zh") else "en"
        bucket = quotes.get(cat) or quotes.get("idle") or {}
        pool = list(bucket.get(loc) or bucket.get("en") or bucket.get("zh-TW") or [])
        if not pool:
            return eng.pick_persona_quote(cat, pack_id=pack_id, locale=loc, rng=self._rng)
        prev = self._last_quote.get(f"{pack_id or ''}:{cat}:{loc}")
        filtered = [q for q in pool if q != prev] if len(pool) > 1 else pool
        chosen = str(self._rng.choice(filtered))
        self._last_quote[f"{pack_id or ''}:{cat}:{loc}"] = chosen
        return chosen


# ── #40 Audio Rhythm Controller (Opt-in WASAPI 500ms Beat) ────

def compute_rhythm_frame(
    rms: float,
    sensitivity: float = 1.0,
    active_threshold: float = 0.04,
) -> dict[str, Any]:
    """Map scalar RMS [0..1] into bounded pet sway/bounce/headphones frame (#40)."""
    r = max(0.0, min(1.0, float(rms or 0.0)))
    sens = max(0.2, min(3.0, float(sensitivity or 1.0)))
    scaled = min(1.0, r * sens)
    active = scaled >= float(active_threshold)
    sway_deg = round(min(10.0, scaled * 12.0), 2) if active else 0.0
    bounce_px = round(min(8.0, scaled * 9.0), 2) if active else 0.0
    return {
        "active": active,
        "rms": round(r, 4),
        "level": round(scaled, 4),
        "swayDeg": sway_deg,
        "bouncePx": bounce_px,
        "headphones": active,
    }


class AudioRhythmController:
    """Opt-in 500ms audio rhythm watcher (default OFF, silent fallback on error, #40)."""

    def __init__(
        self,
        sampler: Any = None,
        *,
        enabled: bool = False,
        sensitivity: float = 1.0,
        interval_sec: float = 0.5,
        on_frame: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._sampler = sampler
        self.enabled = bool(enabled)
        self.sensitivity = max(0.2, min(3.0, float(sensitivity)))
        self.interval_sec = max(0.25, float(interval_sec))
        self._on_frame = on_frame
        self._last_frame: dict[str, Any] = compute_rhythm_frame(0.0)
        self._last_sample_info: dict[str, Any] = {"available": False, "backend": "off"}
        self._phase = 1
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def configure(self, *, enabled: bool | None = None, sensitivity: float | None = None) -> dict[str, Any]:
        if enabled is not None:
            self.enabled = bool(enabled)
            if not self.enabled:
                self._last_frame = compute_rhythm_frame(0.0)
        if sensitivity is not None:
            try:
                self.sensitivity = max(0.2, min(3.0, float(sensitivity)))
            except (TypeError, ValueError):
                pass
        return self.snapshot()

    def poll_once(self) -> dict[str, Any]:
        if not self.enabled:
            self._last_frame = compute_rhythm_frame(0.0)
            return dict(self._last_frame)
        if self._sampler is None:
            try:
                from .pet_win32_ext import WasapiLoopbackSampler

                self._sampler = WasapiLoopbackSampler(interval_sec=self.interval_sec)
            except Exception:
                self._last_sample_info = {"available": False, "backend": "unavailable"}
                self._last_frame = compute_rhythm_frame(0.0)
                return dict(self._last_frame)
        try:
            sample = self._sampler.sample_once() or {}
        except Exception:
            sample = {"rms": 0.0, "available": False, "backend": "degraded"}
        self._last_sample_info = {
            "available": bool(sample.get("available", False)),
            "backend": str(sample.get("backend") or "unavailable"),
        }
        frame = compute_rhythm_frame(float(sample.get("rms", 0.0) or 0.0), sensitivity=self.sensitivity)
        if frame["active"]:
            self._phase *= -1
            frame["swayDeg"] = round(frame["swayDeg"] * self._phase, 2)
        self._last_frame = frame
        if callable(self._on_frame):
            try:
                self._on_frame(frame)
            except Exception:
                pass
        return dict(frame)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="phantom-rhythm")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_sec):
            if not self.enabled:
                continue
            try:
                self.poll_once()
            except Exception:
                log.debug("rhythm poll error", exc_info=True)

    def snapshot(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "sensitivity": self.sensitivity,
            "intervalMs": int(round(self.interval_sec * 1000)),
            "available": bool(self._last_sample_info.get("available", False)),
            "backend": str(self._last_sample_info.get("backend") or "off"),
            "frame": dict(self._last_frame),
        }


# ── #43 Interaction Effects Config (effects.*) ────────────────

VALID_GLOW_INTENSITIES: tuple[str, ...] = ("off", "low", "medium", "high")

EFFECTS_DEFAULTS: dict[str, Any] = {
    "particles": True,
    "glowIntensity": "medium",
    "dropShadow": True,
}


def sanitize_effects_config(patch: dict[str, Any] | None, base: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate and merge `effects.*` toggles (particles, glowIntensity, dropShadow, #43)."""
    out = dict(EFFECTS_DEFAULTS)
    if isinstance(base, dict):
        for k in EFFECTS_DEFAULTS:
            if k in base:
                out[k] = base[k]
    if not isinstance(patch, dict):
        return out
    if "particles" in patch:
        out["particles"] = bool(patch["particles"])
    if "dropShadow" in patch:
        out["dropShadow"] = bool(patch["dropShadow"])
    if "glowIntensity" in patch:
        gi = str(patch["glowIntensity"] or "medium").strip().lower()
        if gi in VALID_GLOW_INTENSITIES:
            out["glowIntensity"] = gi
    return out
