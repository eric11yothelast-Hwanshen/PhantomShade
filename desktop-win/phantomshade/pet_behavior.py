"""Autonomous desktop pet behaviors, physics, click-through hotkey, idle sleep & Pomodoro (#19, #21-#24).

All core calculations are exposed as pure functions so they can be unit-tested
deterministically without Windows APIs, timers, or a running GUI.
"""
from __future__ import annotations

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
    """Runs IdleSleepMonitor + PomodoroTimer in a single 1s daemon thread (#24)."""

    def __init__(
        self,
        get_settings: Callable[[], dict[str, Any]],
        on_sleep_change: Callable[[bool], None],
        on_pomodoro_event: Callable[[dict[str, Any]], None],
    ) -> None:
        self._get_settings = get_settings
        self._on_sleep_change = on_sleep_change
        self._on_pomodoro_event = on_pomodoro_event
        self.pomodoro = PomodoroTimer()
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

                # Pomodoro tick
                if settings.get("pomodoroEnabled"):
                    self.pomodoro.configure(
                        int(settings.get("focusMin", 25)),
                        int(settings.get("breakMin", 5)),
                    )
                    if self.pomodoro.phase == "idle":
                        self.pomodoro.start()
                    ev = self.pomodoro.tick(dt)
                    if ev and ev.get("event") in ("break_start", "focus_start"):
                        self._on_pomodoro_event(ev)
                elif self.pomodoro.phase != "idle":
                    self.pomodoro.reset()
            except Exception:
                log.debug("companion monitor error", exc_info=True)
