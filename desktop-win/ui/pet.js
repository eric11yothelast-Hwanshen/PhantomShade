/* PhantomShade - desktop pet frontend logic (v0.8.0 Shell 2)
 *
 * Includes:
 * - Skin Pack multi-mode renderer (emoji / image / spritesheet / Live2D hook)
 * - #17 1.5s dwell hover info card (6 FloatingHoverAction modes)
 * - #18 Configurable single-click / double-click / middle-click actions
 * - #19 Frosted-glass semi-circular radial menu (4-6 configurable actions)
 * - #20 Ctrl+Wheel (or direct wheel) 50%-250% scaling + scale HUD
 * - #92 Full pet.* / notify.* i18n & live i18n.changed redraw via PhantomBridge
 */
"use strict";

/* ── Pure testable helpers (usable in both browser and Node tests) ── */

function clampPetScale(val) {
  const n = Number(val);
  if (!Number.isFinite(n)) return 1.0;
  return Math.round(Math.max(0.5, Math.min(2.5, n)) * 1000) / 1000;
}

function computePopupDirection(winX, winY, screenW, screenH, winW, winH) {
  const w = typeof winW === "number" && winW > 0 ? winW : 260;
  const h = typeof winH === "number" && winH > 0 ? winH : 340;
  const sw = typeof screenW === "number" && screenW > 0 ? screenW : 1920;
  const sh = typeof screenH === "number" && screenH > 0 ? screenH : 1080;

  let horizontal = "center";
  if (winX < 40) {
    horizontal = "right";
  } else if (winX + w > sw - 40) {
    horizontal = "left";
  }

  let vertical = "up";
  if (winY < 80) {
    vertical = "down";
  } else if (winY + h > sh - 20) {
    vertical = "up";
  }

  return { horizontal: horizontal, vertical: vertical };
}

function computeSpriteFrameIndex(elapsedMs, frameCount, fps, loopCount) {
  const count = Math.floor(Number(frameCount) || 0);
  const rate = Number(fps) || 0;
  const loops = Math.floor(Number(loopCount) || 0);
  if (count <= 1 || rate <= 0 || elapsedMs <= 0) return 0;
  const total = Math.floor((elapsedMs / 1000) * rate);
  if (loops > 0 && total >= loops * count) {
    return count - 1;
  }
  return total % count;
}

function detectPettingGesture(samples, nowMs) {
  if (!Array.isArray(samples) || samples.length < 5) return false;
  const recent = samples.filter(function (s) { return nowMs - s.t <= 2000; });
  if (recent.length < 5) return false;
  let lastDir = 0;
  let reversals = 0;
  for (let i = 1; i < recent.length; i++) {
    const dx = recent[i].x - recent[i - 1].x;
    if (Math.abs(dx) < 6) continue;
    const dir = dx > 0 ? 1 : -1;
    if (lastDir !== 0 && dir !== lastDir) {
      reversals += 1;
    }
    lastDir = dir;
  }
  return reversals > 3;
}

/**
 * Compute polar coordinates `(dx, dy)` along a semi-circular arc (#19).
 * Adapts orientation to screen edges so radial buttons stay inside the pet viewport.
 */
function computeRadialPositions(count, radius, dir) {
  const n = Math.max(1, Math.floor(Number(count) || 1));
  const r = Number(radius) > 0 ? Number(radius) : 92;
  const d = dir || { horizontal: "center", vertical: "up" };

  let startDeg = -160;
  let endDeg = -20;
  if (d.horizontal === "right") {
    startDeg = -95;
    endDeg = 10;
  } else if (d.horizontal === "left") {
    startDeg = -85;
    endDeg = -190;
  } else if (d.vertical === "down") {
    startDeg = -150;
    endDeg = -30;
  }

  if (n === 1) {
    const mid = ((startDeg + endDeg) / 2) * (Math.PI / 180);
    return [{ dx: Math.round(Math.cos(mid) * r * 100) / 100, dy: Math.round(Math.sin(mid) * r * 100) / 100 }];
  }

  const pts = [];
  const step = (endDeg - startDeg) / (n - 1);
  for (let i = 0; i < n; i++) {
    const rad = (startDeg + step * i) * (Math.PI / 180);
    pts.push({
      dx: Math.round(Math.cos(rad) * r * 100) / 100,
      dy: Math.round(Math.sin(rad) * r * 100) / 100,
    });
  }
  return pts;
}

function resolveClickAction(button, cfg) {
  const c = cfg || {};
  if (button === "double") return String(c.doubleClickAction || "command_input");
  if (button === "middle") return String(c.middleClickAction || "toggle_dnd");
  return String(c.clickAction || "quick_menu");
}

function computeNextWheelScale(current, deltaY, scaleMode) {
  const cur = clampPetScale(current);
  const dir = Number(deltaY) < 0 ? 1 : (Number(deltaY) > 0 ? -1 : 0);
  if (dir === 0) return cur;

  if (scaleMode === "preset") {
    const presets = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5];
    let bestIdx = 0;
    let bestDiff = Infinity;
    for (let i = 0; i < presets.length; i++) {
      const df = Math.abs(presets[i] - cur);
      if (df < bestDiff) { bestDiff = df; bestIdx = i; }
    }
    const nextIdx = Math.max(0, Math.min(presets.length - 1, bestIdx + dir));
    return presets[nextIdx];
  }

  return clampPetScale(Math.round((cur + dir * 0.08) * 100) / 100);
}

function formatPetTime(ts, hour12) {
  const d = new Date(Number(ts) || Date.now());
  const min = String(d.getMinutes()).padStart(2, "0");
  if (hour12) {
    const h = d.getHours() % 12 || 12;
    const ap = d.getHours() < 12 ? "AM" : "PM";
    return h + ":" + min + " " + ap;
  }
  return String(d.getHours()).padStart(2, "0") + ":" + min;
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    clampPetScale: clampPetScale,
    computePopupDirection: computePopupDirection,
    computeSpriteFrameIndex: computeSpriteFrameIndex,
    detectPettingGesture: detectPettingGesture,
    computeRadialPositions: computeRadialPositions,
    resolveClickAction: resolveClickAction,
    computeNextWheelScale: computeNextWheelScale,
    formatPetTime: formatPetTime,
  };
}

/* ── Browser runtime ─────────────────────────────────────────── */
if (typeof document !== "undefined") {
  (function initBrowserRuntime() {
    let updateAvailable = false;
    let currentState = "idle";
    let activeSkin = null;
    let activePanelName = "";
    let i18nBundle = {};
    let currentLocale = "zh-TW";

    let interactionCfg = {
      hoverAction: "connection_battery",
      hoverCustomText: "",
      clickAction: "quick_menu",
      doubleClickAction: "command_input",
      middleClickAction: "toggle_dnd",
      radialActions: ["open_main", "command", "dnd", "clickthrough", "history", "hide"],
      scale: 1.0,
      scaleMode: "continuous",
      wheelRequiresCtrl: true,
      hour12: false,
      bubbleFontScale: 1.0,
    };

    let appearance = {
      activeSkin: "default",
      scale: 1.0,
      flipH: false,
      idleOpacity: 1.0,
      hoverOpacity: 1.0,
      glowColor: "",
      clickThrough: false,
      clickThroughModifier: "Alt",
      walkEnabled: false,
      sitEnabled: false,
      dropMode: "stay",
      idleSleepMin: 10,
      pomodoroEnabled: false,
      focusMin: 25,
      breakMin: 5,
      soundVolume: 0.7,
      soundMuted: false,
      syncToPhone: true,
    };
    let cachedRect = { x: 120, y: 120, w: 260, h: 340, screenW: 1920, screenH: 1080 };
    let live2dRenderers = [];

    let spriteRafId = 0;
    let spriteImage = null;
    let spriteStartMs = 0;
    let spriteSpec = null;

    const RADIAL_META = {
      open_main: { icon: "🖥", key: "pet.menu.open_main", fb: "Main" },
      command: { icon: "⌨️", key: "pet.menu.command", fb: "Cmd" },
      dnd: { icon: "🔕", key: "pet.menu.dnd_toggle", fb: "DND" },
      clickthrough: { icon: "🖱️", key: "pet.menu.click_through", fb: "Pass-thru" },
      history: { icon: "📜", key: "pet.menu.history", fb: "History" },
      hide: { icon: "🙈", key: "pet.menu.hide", fb: "Hide" },
      voice: { icon: "🎙️", key: "pet.menu.voice_toggle", fb: "Voice" },
      palette: { icon: "⚡", key: "pet.quick.palette", fb: "Palette" },
      find_phone: { icon: "📱", key: "pet.quick.find_phone", fb: "Find Phone" },
      settings: { icon: "⚙️", key: "pet.menu.settings", fb: "Settings" },
      tools: { icon: "🧰", key: "pet.menu.tools", fb: "Tools" },
      about: { icon: "ℹ️", key: "pet.menu.about", fb: "About" },
      widget_card: { icon: "📋", key: "pet.menu.widget_card", fb: "Overview" },
      mini_dock: { icon: "📌", key: "pet.menu.mini_dock", fb: "Mini Dock" },
      quit: { icon: "✖", key: "pet.menu.quit", fb: "Quit", danger: true },
    };

    function bridge() {
      return window.pywebview ? window.pywebview.api : null;
    }

    async function callBridge(method) {
      const args = Array.prototype.slice.call(arguments, 1);
      if (window.PhantomBridge && typeof window.PhantomBridge.safeBridgeCallWithOptions === "function") {
        return window.PhantomBridge.safeBridgeCallWithOptions(method, args, { silent: true, retries: 2 });
      }
      const api = bridge();
      if (!api || typeof api[method] !== "function") return null;
      return api[method].apply(api, args);
    }

    async function callBridgeJson(method) {
      const args = Array.prototype.slice.call(arguments, 1);
      const raw = await callBridge.apply(null, [method].concat(args));
      if (raw == null || raw === "") return null;
      if (typeof raw === "string") {
        try { return JSON.parse(raw); } catch (e) { return null; }
      }
      return raw;
    }

    function t(key, fallback, vars) {
      let str = (i18nBundle && Object.prototype.hasOwnProperty.call(i18nBundle, key))
        ? i18nBundle[key]
        : (fallback != null ? fallback : key);
      if (vars && typeof vars === "object") {
        Object.keys(vars).forEach(function (k) {
          str = String(str).split("{" + k + "}").join(String(vars[k]));
        });
      }
      return String(str);
    }

    function applyStaticI18n() {
      document.documentElement.lang = currentLocale;
      document.querySelectorAll("[data-i18n]").forEach(function (el) {
        const k = el.getAttribute("data-i18n");
        if (k) el.textContent = t(k, el.textContent);
      });
      document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
        const k = el.getAttribute("data-i18n-placeholder");
        if (k) el.setAttribute("placeholder", t(k, el.getAttribute("placeholder")));
      });
      document.querySelectorAll("[data-i18n-title]").forEach(function (el) {
        const k = el.getAttribute("data-i18n-title");
        if (k) el.setAttribute("title", t(k, el.getAttribute("title")));
      });
      updateClickThroughBadge(!!appearance.clickThrough, false);
    }

    /* ── Sound pack player (#25) ───────────────── */
    function playSkinSound(eventName) {
      if (appearance.soundMuted || (appearance.soundVolume || 0) <= 0) return;
      if (!activeSkin || !activeSkin.sounds || !activeSkin.sounds[eventName]) return;
      callBridgeJson("get_skin_sound", eventName).then(function (data) {
        if (!data || !data.url) return;
        const audio = new Audio(data.url);
        audio.volume = Math.max(0, Math.min(1, Number(appearance.soundVolume) || 0.7));
        audio.play().catch(function () {});
      }).catch(function () {});
    }

    /* ── Appearance CSS application (#18, #19) ─── */
    function applyAppearance(patch) {
      if (patch && typeof patch === "object") {
        Object.assign(appearance, patch);
      }
      const root = document.documentElement.style;
      root.setProperty("--pet-scale", String(clampPetScale(appearance.scale)));
      root.setProperty("--pet-flip-x", appearance.flipH ? "-1" : "1");
      root.setProperty("--pet-idle-opacity", String(appearance.idleOpacity != null ? appearance.idleOpacity : 1));
      root.setProperty("--pet-hover-opacity", String(appearance.hoverOpacity != null ? appearance.hoverOpacity : 1));
      applyStateGlow(currentState);
      updateClickThroughBadge(!!appearance.clickThrough, false);
    }

    function applyStateGlow(stateName) {
      const root = document.documentElement.style;
      if (appearance.glowColor) {
        root.setProperty("--pet-glow-color", appearance.glowColor);
        return;
      }
      const asset = resolveSkinState(stateName);
      if (asset && asset.glow) {
        root.setProperty("--pet-glow-color", asset.glow);
      } else {
        const fallbackGlows = {
          idle: "#60a5fa", thinking: "#fbbf24", coding: "#34d399", building: "#fb923c",
          listening: "#22d3ee", processing: "#f472b6", error: "#f87171", done: "#a78bfa",
          sleeping: "#818cf8", dragging: "#38bdf8", petting: "#f472b6",
        };
        root.setProperty("--pet-glow-color", fallbackGlows[stateName] || "#60a5fa");
      }
    }

    function updateClickThroughBadge(enabled, tempUnlocked) {
      document.body.dataset.clickthrough = enabled ? "true" : "false";
      const badge = document.getElementById("ct-badge");
      if (!badge) return;
      if (!enabled) {
        badge.classList.add("hidden");
        badge.classList.remove("unlocked");
      } else {
        badge.classList.remove("hidden");
        badge.classList.toggle("unlocked", !!tempUnlocked);
        badge.textContent = tempUnlocked
          ? t("pet.click_through.short_open", "OPEN")
          : t("pet.click_through.short_locked", "CT");
        badge.title = tempUnlocked
          ? t("pet.click_through.unlocked", "Click-through temporarily unlocked")
          : t("pet.click_through.badge", "Click-through active (hold {mod} to interact)", {
              mod: appearance.clickThroughModifier || "Alt",
            });
      }
    }

    /* ── Skin renderer (#14, #16, #17) ─────────── */
    function stopSpriteLoop() {
      if (spriteRafId) {
        window.cancelAnimationFrame(spriteRafId);
        spriteRafId = 0;
      }
      spriteSpec = null;
    }

    function resolveSkinState(stateName) {
      if (!activeSkin || !activeSkin.states) {
        return { type: "emoji", emoji: "👻", glow: "#60a5fa" };
      }
      return activeSkin.states[stateName] || activeSkin.states.idle || { type: "emoji", emoji: "👻" };
    }

    function renderPetForState(stateName) {
      const renderer = document.getElementById("pet-renderer");
      const emojiEl = document.getElementById("pet-emoji");
      const imgEl = document.getElementById("pet-img");
      const canvasEl = document.getElementById("pet-canvas");
      if (!renderer || !emojiEl || !imgEl || !canvasEl) return;

      stopSpriteLoop();
      const asset = resolveSkinState(stateName);
      applyStateGlow(stateName);

      emojiEl.classList.add("hidden");
      imgEl.classList.add("hidden");
      canvasEl.classList.add("hidden");

      if (asset.type === "live2d" && live2dRenderers.length > 0) {
        renderer.dataset.mode = "live2d";
        try { live2dRenderers[0](asset, renderer); return; } catch (e) {}
      }
      if (asset.type === "image" && asset.url) {
        renderer.dataset.mode = "image";
        imgEl.src = asset.url;
        imgEl.classList.remove("hidden");
        return;
      }
      if (asset.type === "spritesheet" && asset.url) {
        renderer.dataset.mode = "spritesheet";
        canvasEl.classList.remove("hidden");
        startSpriteSheet(canvasEl, asset);
        return;
      }
      renderer.dataset.mode = "emoji";
      emojiEl.textContent = asset.emoji || "👻";
      emojiEl.classList.remove("hidden");
    }

    function startSpriteSheet(canvasEl, spec) {
      const ctx = canvasEl.getContext("2d");
      if (!ctx) return;
      const img = new Image();
      spriteImage = img;
      spriteSpec = spec;
      spriteStartMs = performance.now();

      img.onload = function () {
        if (spriteSpec !== spec) return;
        const fw = Math.max(1, spec.frameW || 96);
        const fh = Math.max(1, spec.frameH || 96);
        const cols = Math.max(1, Math.floor(img.naturalWidth / fw));
        const frameCount = spec.frames && spec.frames > 0 ? Math.min(spec.frames, cols) : cols;
        const row = Math.max(0, spec.row || 0);
        const fps = spec.fps || 12;
        const loopCount = spec.loopCount || 0;
        canvasEl.width = fw;
        canvasEl.height = fh;

        function drawFrame(now) {
          if (spriteSpec !== spec) return;
          const idx = computeSpriteFrameIndex(now - spriteStartMs, frameCount, fps, loopCount);
          ctx.clearRect(0, 0, fw, fh);
          ctx.drawImage(img, idx * fw, row * fh, fw, fh, 0, 0, fw, fh);
          spriteRafId = window.requestAnimationFrame(drawFrame);
        }
        spriteRafId = window.requestAnimationFrame(drawFrame);
      };
      img.onerror = function () {
        const emojiEl = document.getElementById("pet-emoji");
        canvasEl.classList.add("hidden");
        if (emojiEl) { emojiEl.textContent = "👻"; emojiEl.classList.remove("hidden"); }
      };
      img.src = spec.url;
    }

    /* ── Popup direction / edge avoidance (#20) ── */
    function applyPopupDirection(el) {
      if (!el) return;
      const dir = computePopupDirection(
        cachedRect.x, cachedRect.y, cachedRect.screenW, cachedRect.screenH, cachedRect.w, cachedRect.h
      );
      el.classList.toggle("dir-down", dir.vertical === "down");
      el.classList.toggle("dir-right", dir.horizontal === "right");
      el.classList.toggle("dir-left", dir.horizontal === "left");
    }

    async function refreshPetRect() {
      const r = await callBridgeJson("get_pet_rect").catch(function () { return null; });
      if (r && typeof r.x === "number") cachedRect = r;
    }

    /* ── Python push entry points ───────────────── */
    window.Phantom = {
      onState: function (payload) {
        if (!payload) return;
        const prev = currentState;
        if (payload.state) {
          currentState = payload.state;
          document.body.dataset.state = payload.state;
          renderPetForState(payload.state);
          if (prev !== payload.state) playSkinSound(payload.state);
        }
        if (payload.message) {
          showBubble(payload.message, payload.state === "error" ? "error" : "info", 6000);
        }
      },

      onSay: function (payload) {
        if (!payload) return;
        if (!payload.text) { hideBubble(); return; }
        showBubble(payload.text, payload.level || "info", payload.ttlMs != null ? payload.ttlMs : 8000);
      },

      onApproval: function (payload) {
        if (!payload || !payload.requestId) return;
        playSkinSound("approval");
        pinApproval(payload);
      },

      setHidden: function (hidden) {
        document.body.dataset.hidden = hidden ? "true" : "false";
        callBridge("set_pet_hidden_flag", !!hidden).catch(function () {});
      },

      onUpdateResult: function (payload) {
        const box = document.getElementById("update-result");
        if (!box || !payload) return;
        if (payload.failed) {
          box.textContent = t("pet.panel.update_failed", "⚠ Update check failed");
          return;
        }
        updateAvailable = !!payload.isNewer;
        if (payload.isNewer) {
          box.textContent = t("pet.panel.update_avail", "🎉 New version {ver} available!", { ver: payload.latest }) + "\n\n" + (payload.notes || "");
          renderUpdateActions(payload);
        } else {
          box.textContent = t("pet.panel.up_to_date", "✅ Up to date ({ver})", { ver: payload.latest || "" });
        }
      },

      onSkinChange: function (skinPayload) {
        if (!skinPayload) return;
        activeSkin = skinPayload;
        renderPetForState(currentState);
      },

      onAppearanceChange: function (patch) {
        applyAppearance(patch);
      },

      onClickThroughState: function (st) {
        if (!st) return;
        appearance.clickThrough = !!st.enabled;
        updateClickThroughBadge(!!st.enabled, !!st.tempUnlocked);
      },

      onConfigChanged: function (cfg) {
        if (!cfg || typeof cfg !== "object") return;
        Object.assign(interactionCfg, cfg);
        if (cfg.scale != null) {
          applyAppearance({ scale: clampPetScale(cfg.scale) });
        }
        if (cfg.hoverAction === "none") hideHoverCard();
        if (cfg.i18nBundle) i18nBundle = cfg.i18nBundle;
        if (cfg.locale) currentLocale = cfg.locale;
        applyStaticI18n();
        if (!radialMenuEl.classList.contains("hidden")) renderRadialMenuItems();
      },

      onI18nChanged: function (detail) {
        if (!detail) return;
        if (detail.locale) currentLocale = detail.locale;
        if (detail.bundle && typeof detail.bundle === "object") i18nBundle = detail.bundle;
        applyStaticI18n();
        if (!radialMenuEl.classList.contains("hidden")) renderRadialMenuItems();
        if (!panelEl.classList.contains("hidden") && activePanelName) openPanel(activePanelName);
      },

      registerLive2dRenderer: function (fn) {
        if (typeof fn === "function") live2dRenderers.push(fn);
      },
    };

    window.addEventListener("i18n.changed", function (ev) {
      if (ev && ev.detail && window.Phantom && window.Phantom.onI18nChanged) {
        window.Phantom.onI18nChanged(ev.detail);
      }
    });

    /* ── bubble ────────────────────────────────── */
    let bubbleTimer = null;
    let pendingApproval = null;
    let deferredBubble = null;

    function showBubble(text, level, ttlMs, opts) {
      const isApproval = !!(opts && opts.approval);
      if (pendingApproval && !isApproval) {
        deferredBubble = { text: text, level: level, ttlMs: ttlMs };
        return;
      }
      hideHoverCard();
      const bubble = document.getElementById("bubble");
      const actions = document.getElementById("bubble-actions");
      const bTxt = document.getElementById("bubble-text");
      bTxt.textContent = text;
      bTxt.style.fontSize = Math.round(13 * (interactionCfg.bubbleFontScale || 1)) + "px";
      bubble.dataset.level = level || "info";
      applyPopupDirection(bubble);
      bubble.classList.remove("hidden");
      if (!isApproval) actions.classList.add("hidden");
      if (bubbleTimer) { clearTimeout(bubbleTimer); bubbleTimer = null; }
      if (ttlMs > 0) {
        bubbleTimer = setTimeout(hideBubble, ttlMs);
      }
    }

    function hideBubble() {
      document.getElementById("bubble").classList.add("hidden");
      document.getElementById("bubble-actions").classList.add("hidden");
    }

    function flushDeferred() {
      if (!deferredBubble) return;
      const item = deferredBubble;
      deferredBubble = null;
      showBubble(item.text, item.level, item.ttlMs);
    }

    function pinApproval(payload) {
      pendingApproval = { requestId: payload.requestId };
      showBubble(
        t("pet.approval.title", "⚠ Command approval: {tool}", { tool: payload.toolName || "tool" }) + "\n" + (payload.summary || ""),
        "warn",
        0,
        { approval: true }
      );
      const actions = document.getElementById("bubble-actions");
      actions.classList.remove("hidden");
      actions.dataset.requestId = payload.requestId;
      pendingApproval.timeoutTimer = setTimeout(function () {
        if (!pendingApproval) return;
        pendingApproval = null;
        hideBubble();
        flushDeferred();
      }, 45000);
    }

    document.getElementById("btn-allow").addEventListener("click", function () { resolveApproval("allow"); });
    document.getElementById("btn-deny").addEventListener("click", function () { resolveApproval("deny"); });

    async function resolveApproval(decision) {
      const actions = document.getElementById("bubble-actions");
      const requestId = actions.dataset.requestId;
      if (pendingApproval && pendingApproval.timeoutTimer) clearTimeout(pendingApproval.timeoutTimer);
      pendingApproval = null;
      hideBubble();
      if (requestId) await callBridge("decide", requestId, decision).catch(function () {});
      setTimeout(flushDeferred, 400);
    }

    /* ── 1.5s dwell hover info card (#17) ──────── */
    const hoverCardEl = document.getElementById("hover-card");
    const hoverCardTitle = document.getElementById("hover-card-title");
    const hoverCardBody = document.getElementById("hover-card-body");
    let hoverTimer = null;

    function hideHoverCard() {
      if (hoverTimer) { clearTimeout(hoverTimer); hoverTimer = null; }
      if (hoverCardEl) hoverCardEl.classList.add("hidden");
    }

    async function showHoverInfoNow() {
      if (interactionCfg.hoverAction === "none") return;
      if (!radialMenuEl.classList.contains("hidden") || !panelEl.classList.contains("hidden")) return;
      const info = await callBridgeJson("get_pet_hover_info", "").catch(function () { return null; });
      if (!info || info.visible === false || !hoverCardEl) return;
      hoverCardTitle.textContent = info.title || "";
      hoverCardBody.textContent = info.text || "";
      applyPopupDirection(hoverCardEl);
      hoverCardEl.classList.remove("hidden");
    }

    /* ── Semi-circular radial menu & panels (#19) ─ */
    const radialBackdrop = document.getElementById("radial-backdrop");
    const radialMenuEl = document.getElementById("radial-menu");
    const toolsMenuEl = document.getElementById("tools-menu");
    const toolsListEl = document.getElementById("tools-list");
    const panelEl = document.getElementById("panel");
    const panelTitle = document.getElementById("panel-title");
    const panelBody = document.getElementById("panel-body");
    const quickTooltipEl = document.getElementById("quick-tooltip");
    const stageEl = document.getElementById("stage");
    let aboutInfo = null;

    const RADIAL_TIPS = {
      open_main: { tipKey: "pet.tip.open_main", tipFb: "Open PhantomShade desktop main window", kbd: "" },
      command: { tipKey: "pet.tip.command", tipFb: "Run natural-language command or quick query", kbd: "Double-Click" },
      dnd: { tipKey: "pet.tip.dnd", tipFb: "Silence desktop popups & alerts temporarily", kbd: "Middle-Click" },
      clickthrough: { tipKey: "pet.tip.clickthrough", tipFb: "Let mouse clicks pass through the pet", kbd: "Alt" },
      history: { tipKey: "pet.tip.history", tipFb: "Inspect recent desktop & phone notices", kbd: "" },
      hide: { tipKey: "pet.tip.hide", tipFb: "Hide floating pet (restore from tray)", kbd: "" },
      voice: { tipKey: "pet.tip.voice", tipFb: "Toggle offline voice wake listening", kbd: "" },
      palette: { tipKey: "pet.tip.palette", tipFb: "Open global Command Palette", kbd: "Ctrl+K" },
      find_phone: { tipKey: "pet.tip.find_phone", tipFb: "Ring linked phone loudly to locate it", kbd: "" },
      settings: { tipKey: "pet.tip.settings", tipFb: "Open quick floating pet controls", kbd: "Ctrl+," },
      tools: { tipKey: "pet.tip.tools", tipFb: "Open Skin Studio & extension windows", kbd: "" },
      about: { tipKey: "pet.tip.about", tipFb: "View version details & check updates", kbd: "" },
      widget_card: { tipKey: "pet.tip.widget_card", tipFb: "Show or hide Today Overview card", kbd: "" },
      mini_dock: { tipKey: "pet.tip.mini_dock", tipFb: "Show or hide screen-edge Mini Dock", kbd: "" },
      quit: { tipKey: "pet.tip.quit", tipFb: "Exit PhantomShade completely", kbd: "" },
    };

    function hideQuickTooltip() {
      if (quickTooltipEl) quickTooltipEl.classList.add("hidden");
    }

    function showQuickTooltipFor(target) {
      if (!quickTooltipEl || !target) return;
      const tipKey = target.getAttribute("data-i18n-tip");
      const tipText = tipKey ? t(tipKey, target.dataset.tip || "") : (target.dataset.tip || target.getAttribute("title") || "");
      const kbdText = target.dataset.kbd || target.getAttribute("data-kbd") || "";
      if (!tipText && !kbdText) { hideQuickTooltip(); return; }
      quickTooltipEl.innerHTML = "";
      if (tipText) {
        const sp = document.createElement("span");
        sp.className = "qt-txt";
        sp.textContent = tipText;
        quickTooltipEl.appendChild(sp);
      }
      if (kbdText) {
        const kb = document.createElement("kbd");
        kb.className = "kbd-chip";
        kb.textContent = kbdText;
        quickTooltipEl.appendChild(kb);
      }
      quickTooltipEl.classList.remove("hidden");
      if (typeof target.getBoundingClientRect === "function") {
        const tr = target.getBoundingClientRect();
        const tw = quickTooltipEl.offsetWidth || 180;
        const th = quickTooltipEl.offsetHeight || 28;
        const vw = window.innerWidth || 320;
        const vh = window.innerHeight || 340;
        let left = tr.left + tr.width / 2 - tw / 2;
        left = Math.max(6, Math.min(vw - tw - 6, left));
        let top = tr.top - th - 6;
        if (top < 6) top = Math.min(vh - th - 6, tr.bottom + 6);
        quickTooltipEl.style.left = Math.round(left) + "px";
        quickTooltipEl.style.top = Math.round(top) + "px";
      }
    }

    if (stageEl) {
      stageEl.addEventListener("mouseover", function (e) {
        const el = e.target && e.target.closest ? e.target.closest("[data-tip],[data-i18n-tip]") : null;
        if (el) showQuickTooltipFor(el);
      });
      stageEl.addEventListener("focusin", function (e) {
        const el = e.target && e.target.closest ? e.target.closest("[data-tip],[data-i18n-tip]") : null;
        if (el) showQuickTooltipFor(el);
      });
      stageEl.addEventListener("mouseout", function (e) {
        const rel = e.relatedTarget && e.relatedTarget.closest ? e.relatedTarget.closest("[data-tip],[data-i18n-tip]") : null;
        if (!rel) hideQuickTooltip();
      });
      stageEl.addEventListener("focusout", function (e) {
        const rel = e.relatedTarget && e.relatedTarget.closest ? e.relatedTarget.closest("[data-tip],[data-i18n-tip]") : null;
        if (!rel) hideQuickTooltip();
      });
    }

    function closeAllPopups() {
      radialMenuEl.classList.remove("open");
      radialMenuEl.classList.add("hidden");
      if (radialBackdrop) radialBackdrop.classList.add("hidden");
      if (toolsMenuEl) toolsMenuEl.classList.add("hidden");
      panelEl.classList.add("hidden");
      activePanelName = "";
      hideHoverCard();
      hideQuickTooltip();
    }

    function renderRadialMenuItems() {
      if (!radialMenuEl) return;
      const acts = Array.isArray(interactionCfg.radialActions) && interactionCfg.radialActions.length >= 4
        ? interactionCfg.radialActions.slice(0, 6)
        : ["open_main", "command", "dnd", "clickthrough", "history", "hide"];

      const dir = computePopupDirection(
        cachedRect.x, cachedRect.y, cachedRect.screenW, cachedRect.screenH, cachedRect.w, cachedRect.h
      );
      const pts = computeRadialPositions(acts.length, 90, dir);

      radialMenuEl.innerHTML = "";
      acts.forEach(function (actId, idx) {
        if (actId === "hide" && aboutInfo && aboutInfo.hasTray === false) return;
        const meta = RADIAL_META[actId] || { icon: "•", key: "pet.menu." + actId, fb: actId };
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "radial-btn" + (meta.danger ? " danger" : "");
        btn.dataset.act = actId;
        btn.style.setProperty("--rx", pts[idx].dx + "px");
        btn.style.setProperty("--ry", pts[idx].dy + "px");

        let label = t(meta.key, meta.fb);
        if (actId === "dnd" && aboutInfo) {
          btn.classList.toggle("active", !!aboutInfo.dnd);
          label = aboutInfo.dnd ? t("pet.menu.dnd_on", "DND On") : t("pet.menu.dnd_off", "DND");
        } else if (actId === "clickthrough") {
          btn.classList.toggle("active", !!appearance.clickThrough);
          label = appearance.clickThrough ? t("pet.menu.click_through_on", "CT On") : label;
        } else if (actId === "about" && updateAvailable) {
          btn.classList.add("has-update");
        }

        const ic = document.createElement("span");
        ic.className = "r-ic";
        ic.textContent = meta.icon;
        const tx = document.createElement("span");
        tx.className = "r-tx";
        tx.textContent = label;
        btn.append(ic, tx);
        const tipSpec = RADIAL_TIPS[actId] || { tipKey: "pet.tip." + actId, tipFb: label, kbd: "" };
        const tipStr = t(tipSpec.tipKey, tipSpec.tipFb || label);
        btn.dataset.tip = tipStr;
        if (tipSpec.kbd) btn.dataset.kbd = tipSpec.kbd;
        btn.title = tipStr + (tipSpec.kbd ? " [" + tipSpec.kbd + "]" : "");
        btn.setAttribute("aria-label", label);
        radialMenuEl.appendChild(btn);
      });
    }

    async function toggleRadialMenu() {
      const wasHidden = radialMenuEl.classList.contains("hidden");
      closeAllPopups();
      if (wasHidden) {
        await refreshPetRect();
        await fetchAbout();
        renderRadialMenuItems();
        if (radialBackdrop) radialBackdrop.classList.remove("hidden");
        radialMenuEl.classList.remove("hidden");
        void radialMenuEl.offsetWidth;
        radialMenuEl.classList.add("open");
      }
    }

    if (radialBackdrop) {
      radialBackdrop.addEventListener("click", function () {
        closeAllPopups();
      });
    }

    radialMenuEl.addEventListener("click", function (e) {
      const btn = e.target.closest(".radial-btn");
      if (!btn) return;
      const act = btn.dataset.act;
      closeAllPopups();
      executePetAction(act);
    });

    async function executePetAction(act) {
      const action = String(act || "none");
      if (action === "none") return;
      if (action === "quick_menu") {
        await toggleRadialMenu();
      } else if (action === "open_main" || action === "console") {
        await callBridge("open_console").catch(function () {});
      } else if (action === "command" || action === "command_input") {
        toggleCommander();
      } else if (action === "open_palette" || action === "palette") {
        await callBridge("open_palette").catch(function () {});
      } else if (action === "open_chat") {
        await callBridge("open_aux_window", "floating_chat").catch(function () {});
      } else if (action === "toggle_voice" || action === "voice") {
        const vs = await callBridgeJson("get_voice_status").catch(function () { return null; });
        if (vs && vs.running) await callBridge("stop_voice").catch(function () {});
        else await callBridge("start_voice").catch(function () {});
      } else if (action === "toggle_click_through" || action === "clickthrough") {
        const next = !appearance.clickThrough;
        appearance.clickThrough = next;
        updateClickThroughBadge(next, false);
        await callBridge("set_click_through", next).catch(function () {});
        showBubble(
          next
            ? t("pet.click_through.on_bubble", "🔒 Click-through ON", { mod: appearance.clickThroughModifier || "Alt" })
            : t("pet.click_through.off_bubble", "🖱️ Click-through OFF"),
          "info",
          4500
        );
      } else if (action === "petting") {
        await triggerPettingReactionGlobal();
      } else if (action === "toggle_dnd" || action === "dnd") {
        const info = aboutInfo || (await fetchAbout()) || { dnd: false };
        const next = !info.dnd;
        info.dnd = next;
        aboutInfo = info;
        await callBridge("set_setting", "dnd", next).catch(function () {});
        showBubble(
          next ? t("pet.dnd.on_bubble", "🔕 DND on") : t("pet.dnd.off_bubble", "🔔 DND off"),
          "info",
          5000
        );
      } else if (action === "find_phone") {
        await callBridge("run_command", "find phone").catch(function () {});
      } else if (action === "settings") {
        await openPanel("settings");
      } else if (action === "tools") {
        await openToolsSubmenu();
      } else if (action === "about") {
        await openPanel("about");
      } else if (action === "history") {
        await openPanel("history");
      } else if (action === "widget_card") {
        await callBridgeJson("open_widget_card").catch(function () {});
      } else if (action === "mini_dock") {
        await callBridge("open_mini_dock").catch(function () {});
      } else if (action === "hide") {
        await callBridge("hide_pet").catch(function () {});
      } else if (action === "help") {
        showBubble(t("pet.guide.help", "👻 Guide"), "info", 12000);
      } else if (action === "quit") {
        await callBridge("quit_app").catch(function () {});
      }
    }

    async function openToolsSubmenu() {
      closeAllPopups();
      if (!toolsMenuEl || !toolsListEl) return;
      applyPopupDirection(toolsMenuEl);
      toolsMenuEl.classList.remove("hidden");
      toolsListEl.innerHTML = "<div class='muted'>" + escapeHtml(t("pet.menu.loading_tools", "Loading tools…")) + "</div>";

      let entries = await callBridgeJson("list_ext_windows").catch(function () { return null; });
      if (!Array.isArray(entries) || !entries.length) {
        entries = [{ id: "pet-studio", title: t("pet.menu.skin_studio", "Pet & Skins"), url: "ui/skin_studio.html" }];
      }
      toolsListEl.innerHTML = "";
      entries.forEach(function (ext) {
        const btn = document.createElement("button");
        btn.className = "menu-btn";
        btn.style.minHeight = "34px";
        btn.textContent = ext.title || ext.id || "Tool";
        btn.addEventListener("click", function () {
          closeAllPopups();
          openExtWindow(ext);
        });
        toolsListEl.appendChild(btn);
      });
    }

    function openExtWindow(ext) {
      if (ext && ext.id) {
        callBridge("open_ext_window", ext.id).catch(function () {});
      }
    }

    const toolsBackBtn = document.getElementById("tools-back");
    if (toolsBackBtn) {
      toolsBackBtn.addEventListener("click", function () {
        if (toolsMenuEl) toolsMenuEl.classList.add("hidden");
        toggleRadialMenu();
      });
    }

    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      const commander = document.getElementById("commander");
      const anyOpen = !radialMenuEl.classList.contains("hidden") ||
        (toolsMenuEl && !toolsMenuEl.classList.contains("hidden")) ||
        !panelEl.classList.contains("hidden") ||
        !commander.classList.contains("hidden");
      if (anyOpen) {
        closeAllPopups();
        commander.classList.add("hidden");
        e.stopPropagation();
      }
    });

    document.getElementById("panel-close").addEventListener("click", function () {
      panelEl.classList.add("hidden");
      activePanelName = "";
    });

    /* ── panel content rendering (100% i18n, #92) ─ */
    async function openPanel(name) {
      closeAllPopups();
      activePanelName = name;
      panelEl.classList.remove("hidden");
      panelBody.innerHTML = "<div class='muted'>" + escapeHtml(t("pet.panel.loading", "Loading…")) + "</div>";
      if (name === "settings") {
        panelTitle.textContent = t("pet.panel.settings_title", "⚙️ Quick Settings");
        await renderSettings();
      } else if (name === "about") {
        panelTitle.textContent = t("pet.panel.about_title", "ℹ️ About & Updates");
        await renderAbout();
      } else if (name === "history") {
        panelTitle.textContent = t("pet.panel.history_title", "📜 Notification History");
        await renderHistory();
      }
    }

    async function fetchAbout() {
      const data = await callBridgeJson("get_about").catch(function () { return null; });
      if (data && typeof data === "object") aboutInfo = data;
      return aboutInfo;
    }

    async function fetchAppearance() {
      const data = await callBridgeJson("get_appearance").catch(function () { return null; });
      if (data && typeof data === "object") Object.assign(appearance, data);
      return appearance;
    }

    async function saveAppearancePatch(patch) {
      applyAppearance(patch);
      await callBridge("set_appearance", JSON.stringify(patch)).catch(function () {
        if (patch.scale != null) {
          callBridge("set_setting", "appearance.scale", clampPetScale(patch.scale)).catch(function () {});
        }
      });
    }

    function setRow(label, ctrlHtml, tipText, kbdText) {
      const tipAttr = tipText ? (" data-tip='" + escapeHtml(tipText) + "'") : "";
      const kbdAttr = kbdText ? (" data-kbd='" + escapeHtml(kbdText) + "'") : "";
      return "<div class='set-row'" + tipAttr + kbdAttr + "><span class='set-label'>" + escapeHtml(label) + "</span><span class='set-ctrl'>" + ctrlHtml + "</span></div>";
    }

    function toggle(id, on, tipText, kbdText) {
      const tipAttr = tipText ? (" data-tip='" + escapeHtml(tipText) + "'") : "";
      const kbdAttr = kbdText ? (" data-kbd='" + escapeHtml(kbdText) + "'") : "";
      return "<button class='toggle" + (on ? " on" : "") + "' id='" + id + "' role='switch' aria-checked='" + !!on + "'" + tipAttr + kbdAttr + ">" +
        "<span class='knob'></span></button>";
    }

    function bindToggle(id, fn) {
      const el = document.getElementById(id);
      if (el) el.addEventListener("click", fn);
    }

    async function renderSettings() {
      const info = await fetchAbout();
      const app = await fetchAppearance();
      if (!info) {
        panelBody.innerHTML = "<div class='muted'>" + escapeHtml(t("pet.panel.settings_failed", "Could not load settings")) + "</div>";
        return;
      }
      const scroll = panelBody.scrollTop;
      const scaleVal = clampPetScale(app.scale != null ? app.scale : info.petScale);
      const tipOpenFull = t("pet.tip.panel_open_full", "Open full 6-category Settings Center");
      const tipScale = t("pet.tip.panel_scale", "Resize floating pet live (50%–250%)");
      const tipTtl = t("pet.tip.panel_ttl", "How long speech bubbles remain on screen");
      const tipDnd = t("pet.tip.panel_dnd", "Pause toast popups & desktop bubbles");
      const tipCt = t("pet.tip.panel_ct", "Pass mouse clicks straight through the pet");
      const tipAuto = t("pet.tip.panel_autostart", "Launch PhantomShade automatically at login");
      const tipReset = t("pet.tip.panel_resetpos", "Move floating pet back to bottom-right");
      const ctMod = String(appearance.clickThroughModifier || "Alt");

      panelBody.innerHTML =
        "<button class='panel-btn' id='set-open-full' data-tip='" + escapeHtml(tipOpenFull) + "' data-kbd='Ctrl+,'>" + escapeHtml(t("pet.panel.open_full_settings", "Open Full Settings")) + "</button>" +
        setRow(t("pet.panel.scale", "Scale"), "<input type='range' id='set-scale' min='0.5' max='2.5' step='0.05' value='" + scaleVal + "'><span id='set-scale-val' class='muted'>" + Math.round(scaleVal * 100) + "%</span>", tipScale, "Ctrl+Wheel") +
        setRow(t("pet.panel.bubble_ttl", "Bubble Duration"), "<input type='range' id='set-ttl' min='3' max='20' step='1' value='" + info.bubbleTtl + "'><span id='set-ttl-val' class='muted'>" + info.bubbleTtl + "s</span>", tipTtl, "") +
        setRow(t("pet.panel.dnd", "Do Not Disturb"), toggle("set-dnd", info.dnd, tipDnd, "Middle-Click"), tipDnd, "Middle-Click") +
        setRow(t("pet.panel.click_through", "Click-Through"), toggle("set-ct", app.clickThrough, tipCt, ctMod), tipCt, ctMod) +
        setRow(t("pet.panel.autostart", "Start with Windows"), toggle("set-autostart", info.autostart, tipAuto, ""), tipAuto, "") +
        "<button class='panel-btn outline' id='set-resetpos' data-tip='" + escapeHtml(tipReset) + "'>📍 " + escapeHtml(t("pet.menu.reset_pos", "Reset Position")) + "</button>" +
        "<div id='panel-shortcuts-legend' class='shortcuts-legend'></div>";

      const bind = function (id, fn) { const el = document.getElementById(id); if (el) el.addEventListener("click", fn); };
      bind("set-open-full", function () { callBridge("navigate_to_page", "settings").catch(function () {}); callBridge("open_console").catch(function () {}); });
      const scaleSlider = document.getElementById("set-scale");
      if (scaleSlider) {
        scaleSlider.addEventListener("input", function () {
          const v = clampPetScale(scaleSlider.value);
          document.getElementById("set-scale-val").textContent = Math.round(v * 100) + "%";
          applyAppearance({ scale: v });
        });
        scaleSlider.addEventListener("change", function () { saveAppearancePatch({ scale: clampPetScale(scaleSlider.value) }); });
      }
      const ttl = document.getElementById("set-ttl");
      if (ttl) {
        ttl.addEventListener("input", function () { document.getElementById("set-ttl-val").textContent = ttl.value + "s"; });
        ttl.addEventListener("change", function () { callBridge("set_setting", "bubbleTtl", parseInt(ttl.value, 10)).catch(function () {}); });
      }
      bindToggle("set-dnd", async function () { await callBridge("set_setting", "dnd", !info.dnd); await renderSettings(); });
      bindToggle("set-ct", async function () { await saveAppearancePatch({ clickThrough: !app.clickThrough }); await renderSettings(); });
      bindToggle("set-autostart", async function () { await callBridge("set_setting", "autostart", !info.autostart); await renderSettings(); });
      bind("set-resetpos", function () { callBridge("reset_position").catch(function () {}); });

      const legendEl = document.getElementById("panel-shortcuts-legend");
      if (legendEl) {
        const titleRow = document.createElement("div");
        titleRow.className = "shortcuts-legend-title";
        titleRow.textContent = "⌨ " + t("pet.panel.shortcuts_title", "Keyboard & Pet Shortcuts");
        legendEl.appendChild(titleRow);
        const catalog = await callBridgeJson("get_shortcuts_catalog").catch(function () { return null; });
        const list = Array.isArray(catalog) && catalog.length ? catalog : [
          { combo: "Ctrl+K", desc: t("shortcuts.palette", "Open Command Palette"), scope: "global" },
          { combo: "Ctrl+Wheel", desc: t("shortcuts.pet_scale", "Zoom floating pet"), scope: "pet" },
          { combo: "Middle-Click", desc: t("shortcuts.pet_midclick", "Toggle Do Not Disturb"), scope: "pet" },
          { combo: "Esc", desc: t("shortcuts.pet_escape", "Close popup"), scope: "pet" },
        ];
        list.filter(function (s) { return s && s.combo; }).slice(0, 6).forEach(function (item) {
          const row = document.createElement("div");
          row.className = "shortcut-row";
          const desc = document.createElement("span");
          desc.className = "shortcut-desc";
          desc.textContent = item.desc || item.action || "";
          const kb = document.createElement("kbd");
          kb.className = "kbd-chip";
          kb.textContent = item.combo;
          row.append(desc, kb);
          legendEl.appendChild(row);
        });
      }
      panelBody.scrollTop = scroll;
    }

    async function renderAbout() {
      const info = await fetchAbout();
      if (!info) {
        panelBody.innerHTML = "<div class='muted'>" + escapeHtml(t("pet.panel.settings_failed", "Could not load")) + "</div>";
        return;
      }
      panelBody.innerHTML =
        "<div style='text-align:center;font-size:26px;margin:4px 0'>👻</div>" +
        "<div style='text-align:center;font-weight:bold;color:#f1f5f9'>" + escapeHtml(t("pet.panel.version", "PhantomShade v{ver}", { ver: info.version })) + "</div>" +
        "<div class='muted' style='text-align:center;margin-bottom:6px'>" + escapeHtml(t("pet.panel.pairing_addr", "Pairing: {addr}", { addr: (info.lanIp || "-") + ":" + info.wsPort })) + "</div>" +
        "<button class='panel-btn' id='about-check'>🔄 " + escapeHtml(t("pet.panel.check_update", "Check for Updates")) + "</button>" +
        "<div id='update-actions'></div>" +
        "<button class='panel-btn outline' id='about-open'>📦 " + escapeHtml(t("pet.panel.open_releases", "GitHub Releases")) + "</button>" +
        "<div id='update-result' class='muted'>—</div>";

      const checkBtn = document.getElementById("about-check");
      if (checkBtn) checkBtn.addEventListener("click", function () {
        document.getElementById("update-result").textContent = t("pet.panel.checking_update", "Checking…");
        callBridge("check_update").catch(function () {});
      });
      const openBtn = document.getElementById("about-open");
      if (openBtn) openBtn.addEventListener("click", function () { callBridge("run_command", "download page").catch(function () {}); });

      const st = await callBridgeJson("get_update_state").catch(function () { return null; });
      if (st && st.phase === "downloading") {
        renderUpdateActions({ latest: st.version, isNewer: true });
        pollUpdateProgress();
      } else if (st && st.phase === "ready") {
        renderApplyRow(st);
      }
    }

    let updatePollTimer = null;

    function renderApplyRow(st) {
      const box = document.getElementById("update-actions");
      if (!box) return;
      box.innerHTML = "<button class='panel-btn success' id='about-apply'>🔁 " + escapeHtml(t("pet.panel.restart_apply", "Restart & Apply")) + "</button>";
      const applyBtn = document.getElementById("about-apply");
      if (applyBtn) applyBtn.addEventListener("click", function () { callBridge("apply_update").catch(function () {}); });
    }

    function renderUpdateActions(payload) {
      const box = document.getElementById("update-actions");
      if (!box) return;
      box.innerHTML =
        "<button class='panel-btn success' id='about-dl'>⬇ " + escapeHtml(t("pet.panel.download_update", "Download")) +
        (payload && payload.latest ? " " + escapeHtml(payload.latest) : "") + "</button>" +
        "<div id='update-progress' class='hidden'>" +
        "<div class='progress'><div class='progress-fill' id='update-progress-fill'></div></div>" +
        "<div class='muted' id='update-progress-label'></div></div>";
      const dlBtn = document.getElementById("about-dl");
      if (dlBtn) dlBtn.addEventListener("click", async function () {
        dlBtn.disabled = true;
        const r = await callBridge("download_update").catch(function () { return "error"; });
        if (r === "started" || r === "downloading" || r === "checking") {
          document.getElementById("update-progress").classList.remove("hidden");
          pollUpdateProgress();
        } else {
          dlBtn.disabled = false;
        }
      });
    }

    function pollUpdateProgress() {
      if (updatePollTimer) clearInterval(updatePollTimer);
      updatePollTimer = setInterval(async function () {
        const st = await callBridgeJson("get_update_state").catch(function () { return null; });
        const fill = document.getElementById("update-progress-fill");
        const label = document.getElementById("update-progress-label");
        const prog = document.getElementById("update-progress");
        if (!st || !fill || !label) { clearInterval(updatePollTimer); updatePollTimer = null; return; }
        if (st.phase === "downloading" || st.phase === "applying") {
          prog.classList.remove("hidden");
          fill.style.width = (st.progress || 0) + "%";
          label.textContent = t("pet.panel.downloading", "⬇ Downloading {ver}… {pct}%", { ver: st.version || "", pct: st.progress || 0 });
        } else if (st.phase === "ready") {
          clearInterval(updatePollTimer); updatePollTimer = null;
          prog.classList.add("hidden");
          renderApplyRow(st);
        } else {
          clearInterval(updatePollTimer); updatePollTimer = null;
          prog.classList.add("hidden");
        }
      }, 1000);
    }

    async function renderHistory() {
      const items = (await callBridgeJson("get_history").catch(function () { return []; })) || [];
      if (!items.length) {
        panelBody.innerHTML = "<div class='muted'>" + escapeHtml(t("pet.panel.history_empty", "No history yet")) + "</div>";
        return;
      }
      let html = "";
      items.slice().reverse().forEach(function (it) {
        html += "<div class='hist-item' data-level='" + escapeHtml(it.level || "info") + "'>" +
          "<span class='hist-time'>" + escapeHtml(formatPetTime(it.ts, interactionCfg.hour12)) + "</span>" +
          "<span class='hist-text'>" + escapeHtml(it.text) + "</span></div>";
      });
      panelBody.innerHTML = html;
    }

    function escapeHtml(s) {
      return String(s == null ? "" : s)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
    }

    let pettingTimerGlobal = null;
    async function triggerPettingReactionGlobal() {
      const prevState = currentState;
      document.body.dataset.state = "petting";
      renderPetForState("petting");
      playSkinSound("petting");
      let quote = t("pet.petting.default_quote", "Hehe, that tickles! ✨");
      const res = await callBridgeJson("trigger_petting").catch(function () { return null; });
      if (res && res.quote) quote = res.quote;
      showBubble(quote, "success", 3200);
      if (pettingTimerGlobal) clearTimeout(pettingTimerGlobal);
      pettingTimerGlobal = setTimeout(function () {
        document.body.dataset.state = prevState;
        renderPetForState(prevState);
      }, 2400);
    }

    /* ── dragging + petting + hover dwell + wheel zoom + click actions ─ */
    (function () {
      const pet = document.getElementById("pet");
      const scaleHud = document.getElementById("scale-hud");
      let dragging = false;
      let lastX = 0, lastY = 0;
      let movedDist = 0;
      let singleTapTimer = null;
      let pendingDx = 0, pendingDy = 0, dragFrame = 0;
      let scaleSaveTimer = null, scaleHudTimer = null;
      let petSamples = [], lastPettingAt = 0;

      function flushDrag() {
        dragFrame = 0;
        if (!pendingDx && !pendingDy) return;
        const dx = pendingDx, dy = pendingDy;
        pendingDx = 0; pendingDy = 0;
        callBridge("drag_move", dx, dy).then(function (pos) {
          if (Array.isArray(pos) && pos.length >= 2) {
            cachedRect.x = pos[0];
            cachedRect.y = pos[1];
          }
        }).catch(function () {});
      }

      function scheduleDrag() {
        if (!dragFrame) dragFrame = window.requestAnimationFrame(flushDrag);
      }

      pet.addEventListener("pointerenter", function () {
        if (dragging || interactionCfg.hoverAction === "none") return;
        if (hoverTimer) clearTimeout(hoverTimer);
        hoverTimer = setTimeout(showHoverInfoNow, 1500);
      });

      pet.addEventListener("pointerleave", function () {
        hideHoverCard();
      });

      pet.addEventListener("wheel", function (e) {
        if (interactionCfg.wheelRequiresCtrl && !(e.ctrlKey || e.metaKey)) return;
        e.preventDefault();
        const nextScale = computeNextWheelScale(appearance.scale, e.deltaY, interactionCfg.scaleMode);
        if (nextScale === appearance.scale) return;
        applyAppearance({ scale: nextScale });
        if (scaleHud) {
          scaleHud.textContent = t("pet.scale.hud", "Scale {pct}%", { pct: Math.round(nextScale * 100) });
          scaleHud.classList.remove("hidden");
          if (scaleHudTimer) clearTimeout(scaleHudTimer);
          scaleHudTimer = setTimeout(function () { scaleHud.classList.add("hidden"); }, 1100);
        }
        if (scaleSaveTimer) clearTimeout(scaleSaveTimer);
        scaleSaveTimer = setTimeout(function () {
          callBridgeJson("set_pet_scale_quick", nextScale).catch(function () {});
        }, 180);
      }, { passive: false });

      pet.addEventListener("pointerdown", function (e) {
        hideHoverCard();
        if (e.button === 1) {
          e.preventDefault();
          return;
        }
        if (e.button !== 0) return;
        dragging = true;
        movedDist = 0;
        pendingDx = 0; pendingDy = 0;
        lastX = e.clientX; lastY = e.clientY;
        try { pet.setPointerCapture(e.pointerId); } catch (err) {}
      });

      pet.addEventListener("pointermove", function (e) {
        if (!dragging) {
          const now = Date.now();
          petSamples.push({ x: e.clientX, t: now });
          petSamples = petSamples.filter(function (s) { return now - s.t <= 2000; });
          if (now - lastPettingAt > 4000 && detectPettingGesture(petSamples, now)) {
            lastPettingAt = now;
            petSamples = [];
            triggerPettingReactionGlobal();
          }
          return;
        }
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        lastX = e.clientX; lastY = e.clientY;
        movedDist += Math.abs(dx) + Math.abs(dy);
        if (movedDist > 4) {
          closeAllPopups();
          if (currentState !== "dragging") {
            document.body.dataset.state = "dragging";
            renderPetForState("dragging");
            callBridge("set_pet_dragging_flag", true).catch(function () {});
          }
          pendingDx += dx;
          pendingDy += dy;
          scheduleDrag();
        }
      });

      function endDrag(e) {
        if (e && e.button === 1) {
          e.preventDefault();
          executePetAction(resolveClickAction("middle", interactionCfg));
          return;
        }
        if (!dragging) return;
        dragging = false;
        if (dragFrame) { window.cancelAnimationFrame(dragFrame); dragFrame = 0; }
        if (movedDist > 4) {
          if (pendingDx || pendingDy) {
            callBridge("drag_move", pendingDx, pendingDy).catch(function () {});
            pendingDx = 0; pendingDy = 0;
          }
          callBridge("drag_end").catch(function () {});
          document.body.dataset.state = currentState;
          renderPetForState(currentState);
          refreshPetRect();
        } else {
          handleLeftTap();
        }
      }
      pet.addEventListener("pointerup", endDrag);
      pet.addEventListener("pointercancel", endDrag);
      pet.addEventListener("auxclick", function (e) {
        if (e.button === 1) {
          e.preventDefault();
          executePetAction(resolveClickAction("middle", interactionCfg));
        }
      });

      function handleLeftTap() {
        const dblAct = resolveClickAction("double", interactionCfg);
        const sglAct = resolveClickAction("single", interactionCfg);
        if (dblAct === "none") {
          executePetAction(sglAct);
          return;
        }
        if (singleTapTimer) {
          clearTimeout(singleTapTimer);
          singleTapTimer = null;
          closeAllPopups();
          executePetAction(dblAct);
        } else {
          singleTapTimer = setTimeout(function () {
            singleTapTimer = null;
            executePetAction(sglAct);
          }, 260);
        }
      }
    })();

    /* ── command input ─────────────────────────── */
    let cmdHistory = [];
    let cmdHistoryIndex = -1;

    async function loadCommandHistory() {
      const list = await callBridgeJson("get_command_history").catch(function () { return []; });
      cmdHistory = Array.isArray(list) ? list : [];
    }

    function toggleCommander() {
      const commander = document.getElementById("commander");
      const input = document.getElementById("command-input");
      if (commander.classList.contains("hidden")) {
        commander.classList.remove("hidden");
        input.value = "";
        cmdHistoryIndex = -1;
        loadCommandHistory();
        input.focus();
      } else {
        commander.classList.add("hidden");
      }
    }

    async function submitCommand() {
      const input = document.getElementById("command-input");
      const text = input.value.trim();
      if (!text) return;
      document.getElementById("commander").classList.add("hidden");
      showBubble("⌨️ " + text, "info", 4000);
      await callBridge("send_command", text).catch(function () {});
    }

    document.getElementById("command-send").addEventListener("click", submitCommand);
    document.getElementById("command-input").addEventListener("keydown", function (e) {
      if (e.key === "Enter") submitCommand();
      if (e.key === "Escape") document.getElementById("commander").classList.add("hidden");
      if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        if (!cmdHistory.length) return;
        e.preventDefault();
        if (e.key === "ArrowUp") {
          cmdHistoryIndex = cmdHistoryIndex < 0 ? cmdHistory.length - 1 : Math.max(0, cmdHistoryIndex - 1);
        } else {
          if (cmdHistoryIndex < 0) return;
          cmdHistoryIndex += 1;
          if (cmdHistoryIndex >= cmdHistory.length) { cmdHistoryIndex = -1; e.target.value = ""; return; }
        }
        e.target.value = cmdHistory[cmdHistoryIndex] || "";
      }
    });

    /* ── startup: load config, i18n, skin, appearance, rect ─── */
    (async function init() {
      const cfgData = await callBridgeJson("get_pet_interaction_config").catch(function () { return null; });
      if (cfgData && typeof cfgData === "object") {
        Object.assign(interactionCfg, cfgData);
        if (cfgData.i18nBundle) i18nBundle = cfgData.i18nBundle;
        if (cfgData.locale) currentLocale = cfgData.locale;
      }
      applyStaticI18n();

      const info = await fetchAbout();
      await fetchAppearance();
      if (info && info.petScale && appearance.scale == null) {
        appearance.scale = clampPetScale(info.petScale);
      }
      if (cfgData && cfgData.scale != null) appearance.scale = clampPetScale(cfgData.scale);
      applyAppearance(appearance);

      const skin = await callBridgeJson("get_active_skin").catch(function () { return null; });
      if (skin) activeSkin = skin;
      renderPetForState(currentState);
      await refreshPetRect();

      if (info && info.welcome) {
        showBubble(t("pet.guide.ready", "👻 PhantomShade ready"), "info", 7000);
        callBridge("mark_hint_shown", "welcome").catch(function () {});
      }
    })();
  })();
}
