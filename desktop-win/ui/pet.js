/* PhantomShade - desktop pet frontend logic (plain JS, no framework)
 *
 * Shell 2 (v0.7.0):
 * - Skin Pack multi-mode renderer (emoji / image [PNG, WebP, SVG, GIF, APNG] /
 *   sprite sheet <canvas> animation / Live2D placeholder hook)
 * - Full 11-state asset mapping with fallback to idle
 * - Continuous 50%-250% scale slider, flipH, idle/hover opacity, glowColor
 * - Click-through mode toggle & status badge (modifier key temporary unlock)
 * - Smart popup direction & screen edge avoidance (computePopupDirection)
 * - Petting gesture detector (>3 horizontal reversals in 2s without dragging)
 * - Sound pack playback (HTMLAudioElement, independent volume/mute, silent skip)
 * - Dynamic Tools submenu via api.list_ext_windows() (try/catch safe)
 *
 * Python -> JS push: window.Phantom.onState/onSay/onApproval/setHidden/
 *                    onUpdateResult/onSkinChange/onAppearanceChange/onClickThroughState
 * JS -> Python: window.pywebview.api.*
 */
"use strict";

/* ── Pure testable helpers (usable in both browser and Node tests) ── */

function clampPetScale(val) {
  const n = Number(val);
  if (!Number.isFinite(n)) return 1.0;
  return Math.round(Math.max(0.5, Math.min(2.5, n)) * 1000) / 1000;
}

/**
 * Compute bubble & menu expansion direction based on pet window screen position (#20).
 * @param {number} winX - window left edge in screen coords
 * @param {number} winY - window top edge in screen coords
 * @param {number} screenW - screen width
 * @param {number} screenH - screen height
 * @param {number} [winW=260] - pet window width
 * @param {number} [winH=340] - pet window height
 * @returns {{ horizontal: "center"|"right"|"left", vertical: "up"|"down" }}
 */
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

/**
 * Pure sprite sheet frame index calculator (#16).
 */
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

/**
 * Detect rapid horizontal petting strokes (> 3 direction reversals within 2s) (#23).
 * @param {Array<{x: number, t: number}>} samples
 * @param {number} nowMs
 * @returns {boolean}
 */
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

if (typeof module !== "undefined" && module.exports) {
  module.exports = {
    clampPetScale: clampPetScale,
    computePopupDirection: computePopupDirection,
    computeSpriteFrameIndex: computeSpriteFrameIndex,
    detectPettingGesture: detectPettingGesture,
  };
}

/* ── Browser runtime ─────────────────────────────────────────── */
if (typeof document !== "undefined") {
  (function initBrowserRuntime() {
    let updateAvailable = false;
    let currentState = "idle";
    let activeSkin = null;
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

    // Sprite sheet animation state
    let spriteRafId = 0;
    let spriteImage = null;
    let spriteStartMs = 0;
    let spriteSpec = null;

    const bridge = function () {
      return window.pywebview ? window.pywebview.api : null;
    };

    /* ── Sound pack player (#25) ───────────────── */
    function playSkinSound(eventName) {
      if (appearance.soundMuted || (appearance.soundVolume || 0) <= 0) return;
      if (!activeSkin || !activeSkin.sounds || !activeSkin.sounds[eventName]) return;
      const api = bridge();
      if (!api || typeof api.get_skin_sound !== "function") return;
      Promise.resolve(api.get_skin_sound(eventName)).then(function (resStr) {
        try {
          const data = typeof resStr === "string" ? JSON.parse(resStr) : resStr;
          if (!data || !data.url) return;
          const audio = new Audio(data.url);
          audio.volume = Math.max(0, Math.min(1, Number(appearance.soundVolume) || 0.7));
          audio.play().catch(function () { /* autoplay or missing file: silent skip */ });
        } catch (e) { /* silent skip */ }
      }).catch(function () { /* silent skip */ });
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
          idle: "#60a5fa",
          thinking: "#fbbf24",
          coding: "#34d399",
          building: "#fb923c",
          listening: "#22d3ee",
          processing: "#f472b6",
          error: "#f87171",
          done: "#a78bfa",
          sleeping: "#818cf8",
          dragging: "#38bdf8",
          petting: "#f472b6",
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
        badge.textContent = tempUnlocked ? "OPEN" : "CT";
        badge.title = tempUnlocked
          ? "Click-through temporarily unlocked"
          : "Click-through active (hold " + (appearance.clickThroughModifier || "Alt") + " to interact)";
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
        try {
          live2dRenderers[0](asset, renderer);
          return;
        } catch (e) { /* fallback to emoji below */ }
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

      // Default / fallback: emoji mode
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
        // Fallback to emoji if sprite sheet fails to load
        const emojiEl = document.getElementById("pet-emoji");
        canvasEl.classList.add("hidden");
        if (emojiEl) {
          emojiEl.textContent = "👻";
          emojiEl.classList.remove("hidden");
        }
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
      const api = bridge();
      if (!api || typeof api.get_pet_rect !== "function") return;
      try {
        const r = JSON.parse(await api.get_pet_rect());
        if (r && typeof r.x === "number") cachedRect = r;
      } catch (e) { /* ignore */ }
    }

    /* ── Python push entry points ───────────────── */
    window.Phantom = {
      onState: function (payload) {
        if (!payload) return;
        const prev = currentState;
        if (payload.state) {
          currentState = payload.state;
          document.body.dataset.state = currentState;
          renderPetForState(currentState);
          if (currentState !== prev) {
            if (currentState === "listening") playSkinSound("wake");
            else if (currentState === "done") playSkinSound("done");
            else if (currentState === "error") playSkinSound("error");
            else if (currentState === "petting") playSkinSound("petting");
          }
        }
        const text = payload.message || payload.messageEn || "";
        if (text) showBubble(text, "info", 6000);
        else if (payload.state === "idle" && !pendingApproval) hideBubble();
      },

      onSay: function (payload) {
        if (!payload || !payload.text) { if (!pendingApproval) hideBubble(); return; }
        showBubble(payload.text, payload.level || "info", payload.ttlMs || 8000);
      },

      onApproval: function (payload) {
        if (!payload) return;
        closeAllPopups();
        playSkinSound("approval");
        pinApproval(payload);
      },

      setHidden: function (hidden) {
        document.body.dataset.hidden = hidden ? "true" : "false";
        const api = bridge();
        if (api && typeof api.set_pet_hidden_flag === "function") {
          try { api.set_pet_hidden_flag(!!hidden); } catch (e) { /* ignore */ }
        }
      },

      onUpdateResult: function (payload) {
        const box = document.getElementById("update-result");
        if (!box || !payload) return;
        if (payload.failed) {
          box.textContent = "⚠ Update check failed (offline or GitHub rate limit), try again later";
          return;
        }
        updateAvailable = !!payload.isNewer;
        if (payload.isNewer) {
          box.textContent = "🎉 New version " + payload.latest + " available!\n\n" + (payload.notes || "");
          renderUpdateActions(payload);
        } else {
          box.textContent = "✅ Up to date (" + payload.latest + ")";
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

      registerLive2dRenderer: function (fn) {
        if (typeof fn === "function") live2dRenderers.push(fn);
      },
    };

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
      const bubble = document.getElementById("bubble");
      const actions = document.getElementById("bubble-actions");
      document.getElementById("bubble-text").textContent = text;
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
        "⚠ Command approval: " + (payload.toolName || "tool") + "\n" + (payload.summary || ""),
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

    document.getElementById("btn-allow").addEventListener("click", function () {
      resolveApproval("allow");
    });
    document.getElementById("btn-deny").addEventListener("click", function () {
      resolveApproval("deny");
    });

    async function resolveApproval(decision) {
      const actions = document.getElementById("bubble-actions");
      const requestId = actions.dataset.requestId;
      if (pendingApproval && pendingApproval.timeoutTimer) {
        clearTimeout(pendingApproval.timeoutTimer);
      }
      pendingApproval = null;
      hideBubble();
      const api = bridge();
      if (api && requestId) {
        try { await api.decide(requestId, decision); } catch (e) { /* window closing */ }
      }
      setTimeout(flushDeferred, 400);
    }

    /* ── quick menu / tools submenu / panel ────── */
    const menuEl = document.getElementById("menu");
    const toolsMenuEl = document.getElementById("tools-menu");
    const toolsListEl = document.getElementById("tools-list");
    const panelEl = document.getElementById("panel");
    const panelTitle = document.getElementById("panel-title");
    const panelBody = document.getElementById("panel-body");
    let aboutInfo = null;

    function closeAllPopups() {
      menuEl.classList.add("hidden");
      if (toolsMenuEl) toolsMenuEl.classList.add("hidden");
      panelEl.classList.add("hidden");
    }

    async function toggleMenu() {
      const wasHidden = menuEl.classList.contains("hidden");
      closeAllPopups();
      if (wasHidden) {
        await refreshPetRect();
        applyPopupDirection(menuEl);
        menuEl.classList.remove("hidden");
        refreshMenuState();
      }
    }

    async function openToolsSubmenu() {
      closeAllPopups();
      if (!toolsMenuEl || !toolsListEl) return;
      applyPopupDirection(toolsMenuEl);
      toolsMenuEl.classList.remove("hidden");
      toolsListEl.innerHTML = "<div class='muted'>Loading tools...</div>";

      const api = bridge();
      let entries = [];
      // Shell 2 requirement #5: call api.list_ext_windows() inside try/catch
      try {
        if (api && typeof api.list_ext_windows === "function") {
          const raw = await api.list_ext_windows();
          const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
          if (Array.isArray(parsed)) entries = parsed;
        }
      } catch (e) {
        entries = [];
      }

      if (!entries.length) {
        entries = [{ id: "pet-studio", title: "🎨 Pet Skin Studio", url: "ui/skin_studio.html" }];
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
      const api = bridge();
      try {
        if (api && typeof api.open_ext_window === "function" && ext && ext.id) {
          api.open_ext_window(ext.id);
          return;
        }
      } catch (e) { /* fallback below */ }
      if (ext && ext.url) {
        window.open(ext.url, "_blank", "width=760,height=600");
      }
    }

    const toolsBackBtn = document.getElementById("tools-back");
    if (toolsBackBtn) {
      toolsBackBtn.addEventListener("click", function () {
        if (toolsMenuEl) toolsMenuEl.classList.add("hidden");
        menuEl.classList.remove("hidden");
      });
    }

    async function refreshMenuState() {
      const api = bridge();
      if (!api) return;
      try {
        aboutInfo = JSON.parse(await api.get_about());
        const dndBtn = menuEl.querySelector('[data-act="dnd"]');
        dndBtn.classList.toggle("active", !!aboutInfo.dnd);
        dndBtn.textContent = aboutInfo.dnd ? "🔔 DND Off" : "🔕 Do Not Disturb";
        const hideBtn = menuEl.querySelector('[data-act="hide"]');
        hideBtn.style.display = aboutInfo.hasTray ? "" : "none";
        const aboutBtn = menuEl.querySelector('[data-act="about"]');
        aboutBtn.classList.toggle("has-update", updateAvailable);
        const ctBtn = menuEl.querySelector('[data-act="clickthrough"]');
        if (ctBtn) {
          ctBtn.classList.toggle("active", !!appearance.clickThrough);
          ctBtn.textContent = appearance.clickThrough ? "🔒 Pass-thru On" : "🖱️ Pass-thru";
        }
      } catch (e) { /* pywebview not ready yet */ }
    }

    document.addEventListener("keydown", function (e) {
      if (e.key !== "Escape") return;
      const commander = document.getElementById("commander");
      const anyOpen = !menuEl.classList.contains("hidden") ||
        (toolsMenuEl && !toolsMenuEl.classList.contains("hidden")) ||
        !panelEl.classList.contains("hidden") ||
        !commander.classList.contains("hidden");
      if (anyOpen) {
        closeAllPopups();
        commander.classList.add("hidden");
        e.stopPropagation();
      }
    });

    menuEl.addEventListener("click", function (e) {
      const btn = e.target.closest(".menu-btn");
      if (!btn) return;
      const act = btn.dataset.act;
      menuEl.classList.add("hidden");
      if (act === "command") {
        toggleCommander();
      } else if (act === "settings") {
        openPanel("settings");
      } else if (act === "tools") {
        openToolsSubmenu();
      } else if (act === "clickthrough") {
        const next = !appearance.clickThrough;
        const api = bridge();
        appearance.clickThrough = next;
        updateClickThroughBadge(next, false);
        if (api && typeof api.set_click_through === "function") {
          api.set_click_through(next);
        }
        showBubble(
          next
            ? "🔒 Click-through ON (hold " + (appearance.clickThroughModifier || "Alt") + " to interact)"
            : "🖱️ Click-through OFF",
          "info",
          4500
        );
      } else if (act === "about") {
        openPanel("about");
      } else if (act === "history") {
        openPanel("history");
      } else if (act === "dnd") {
        if (aboutInfo) {
          const api = bridge();
          const next = !aboutInfo.dnd;
          aboutInfo.dnd = next;
          if (api) api.set_setting("dnd", next);
          showBubble(next ? "🔕 DND on: bubbles go to history only" : "🔔 DND off: bubbles restored", "info", 5000);
        }
      } else if (act === "console") {
        const api = bridge();
        if (api) api.open_console();
      } else if (act === "hide") {
        const api = bridge();
        if (api) api.hide_pet();
      } else if (act === "help") {
        showBubble(
          "👻 Guide: single-click = menu · double-click = command · drag = move · rub = pet\n" +
            "Tools -> Pet Skin Studio for custom skins, animations, behaviors & sounds.",
          "info", 12000
        );
      } else if (act === "quit") {
        const api = bridge();
        if (api) api.quit_app();
      }
    });

    document.getElementById("panel-close").addEventListener("click", function () {
      panelEl.classList.add("hidden");
    });

    /* ── panel content rendering ───────────────── */
    async function openPanel(name) {
      closeAllPopups();
      panelEl.classList.remove("hidden");
      if (name === "settings") {
        panelTitle.textContent = "⚙️ Settings";
        panelBody.innerHTML = "<div class='muted'>Loading...</div>";
        await renderSettings();
      } else if (name === "about") {
        panelTitle.textContent = "ℹ️ About & Updates";
        panelBody.innerHTML = "<div class='muted'>Loading...</div>";
        await renderAbout();
      } else if (name === "history") {
        panelTitle.textContent = "📜 History (last 20)";
        panelBody.innerHTML = "<div class='muted'>Loading...</div>";
        await renderHistory();
      }
    }

    async function fetchAbout() {
      const api = bridge();
      if (api) {
        try { aboutInfo = JSON.parse(await api.get_about()); } catch (e) { /* ignore */ }
      }
      return aboutInfo;
    }

    async function fetchAppearance() {
      const api = bridge();
      if (api && typeof api.get_appearance === "function") {
        try {
          const data = JSON.parse(await api.get_appearance());
          if (data && typeof data === "object") Object.assign(appearance, data);
        } catch (e) { /* ignore */ }
      }
      return appearance;
    }

    async function saveAppearancePatch(patch) {
      applyAppearance(patch);
      const api = bridge();
      if (api && typeof api.set_appearance === "function") {
        try { await api.set_appearance(JSON.stringify(patch)); } catch (e) { /* ignore */ }
      } else if (api && patch.scale != null) {
        try { await api.set_setting("petScale", clampPetScale(patch.scale)); } catch (e) { /* ignore */ }
      }
    }

    function setRow(label, ctrlHtml) {
      return "<div class='set-row'><span class='set-label'>" + label + "</span><span class='set-ctrl'>" + ctrlHtml + "</span></div>";
    }

    function chip(id, text, active) {
      return "<button class='chip" + (active ? " active" : "") + "' id='" + id + "'>" + text + "</button>";
    }

    function toggle(id, on) {
      return "<button class='toggle" + (on ? " on" : "") + "' id='" + id + "' role='switch' aria-checked='" + !!on + "'>" +
        "<span class='knob'></span></button>";
    }

    function bindToggle(id, fn) {
      const el = document.getElementById(id);
      if (el) el.addEventListener("click", fn);
    }

    async function renderSettings() {
      const info = await fetchAbout();
      const app = await fetchAppearance();
      if (!info) { panelBody.innerHTML = "<div class='muted'>Could not load settings</div>"; return; }
      const scroll = panelBody.scrollTop;
      const scaleVal = clampPetScale(app.scale != null ? app.scale : info.petScale);
      const idlePct = Math.round((app.idleOpacity != null ? app.idleOpacity : 1) * 100);
      const hoverPct = Math.round((app.hoverOpacity != null ? app.hoverOpacity : 1) * 100);
      const volPct = Math.round((app.soundVolume != null ? app.soundVolume : 0.7) * 100);

      panelBody.innerHTML =
        "<div class='section-title'>Pet Appearance</div>" +
        "<button class='panel-btn' id='set-open-studio' style='margin-top:2px;margin-bottom:6px'>🎨 Open Pet Skin Studio</button>" +
        setRow("Size", "<input type='range' id='set-scale' min='0.5' max='2.5' step='0.05' value='" + scaleVal + "'><span id='set-scale-val' class='muted'>" + Math.round(scaleVal * 100) + "%</span>") +
        setRow("Flip horizontal", toggle("set-fliph", app.flipH)) +
        setRow("Idle opacity", "<input type='range' id='set-idle-op' min='20' max='100' step='5' value='" + idlePct + "'><span id='set-idle-op-val' class='muted'>" + idlePct + "%</span>") +
        setRow("Hover opacity", "<input type='range' id='set-hover-op' min='20' max='100' step='5' value='" + hoverPct + "'><span id='set-hover-op-val' class='muted'>" + hoverPct + "%</span>") +
        setRow("Glow color", "<input type='color' id='set-glow' value='" + (app.glowColor || "#60a5fa") + "'><button class='chip' id='set-glow-reset'>Auto</button>") +
        setRow("Click-through", toggle("set-ct", app.clickThrough)) +
        "<div class='section-title'>Behavior &amp; Sound</div>" +
        setRow("Desktop patrol", toggle("set-walk", app.walkEnabled)) +
        setRow("Window sitting", toggle("set-sit", app.sitEnabled)) +
        setRow("Drop physics",
          chip("set-drop-stay", "Stay", app.dropMode === "stay") +
          chip("set-drop-edge", "Edge", app.dropMode === "edge") +
          chip("set-drop-grav", "Gravity", app.dropMode === "gravity")) +
        setRow("Mute sounds", toggle("set-mute", app.soundMuted)) +
        setRow("Volume", "<input type='range' id='set-vol' min='0' max='100' step='5' value='" + volPct + "'><span id='set-vol-val' class='muted'>" + volPct + "%</span>") +
        "<div class='section-title'>Updates</div>" +
        setRow("Update channel", chip("set-channel-stable", "Stable", info.channel !== "beta") + chip("set-channel-beta", "Beta", info.channel === "beta")) +
        setRow("Auto-check on start", toggle("set-autocheck", info.autoCheck)) +
        setRow("Auto-download new versions", toggle("set-autodownload", info.autoDownload)) +
        "<div class='section-title'>Notifications</div>" +
        setRow("Do Not Disturb", toggle("set-dnd", info.dnd)) +
        setRow("Bubble duration", "<input type='range' id='set-ttl' min='3' max='20' step='1' value='" + info.bubbleTtl + "'><span id='set-ttl-val' class='muted'>" + info.bubbleTtl + "s</span>") +
        "<div class='section-title'>Cross-device</div>" +
        setRow("Clipboard sync", toggle("set-clip", info.clipboardSync)) +
        setRow("Link port", "<span class='muted'>" + (info.wsEnabled ? info.wsPort : "disabled") + "</span>") +
        setRow("Pairing", "<span class='muted'>" + escapeHtml(info.lanIp || "-") + "</span><button class='chip' id='set-copyip'>Copy</button>") +
        "<div class='section-title'>System</div>" +
        setRow("Start with Windows", toggle("set-autostart", info.autostart)) +
        setRow("Console on start", toggle("set-console", info.consoleOnStart)) +
        "<button class='panel-btn outline' id='set-resetpos'>📍 Reset position (back on screen)</button>" +
        "<div class='muted' style='margin-top:8px'>Voice wake: " + (info.voiceRunning ? "running ✅" : "not started") + "</div>";

      const api = bridge();
      const apply = async function (key, value) {
        if (!api) return;
        await api.set_setting(key, value);
        await renderSettings();
      };
      const bind = function (id, fn) {
        const el = document.getElementById(id);
        if (el) el.addEventListener("click", fn);
      };

      bind("set-open-studio", function () {
        openExtWindow({ id: "pet-studio", title: "Pet Skin Studio", url: "ui/skin_studio.html" });
      });

      const scaleSlider = document.getElementById("set-scale");
      if (scaleSlider) {
        scaleSlider.addEventListener("input", function () {
          const v = clampPetScale(scaleSlider.value);
          document.getElementById("set-scale-val").textContent = Math.round(v * 100) + "%";
          applyAppearance({ scale: v });
        });
        scaleSlider.addEventListener("change", function () {
          saveAppearancePatch({ scale: clampPetScale(scaleSlider.value) });
        });
      }

      const idleOp = document.getElementById("set-idle-op");
      if (idleOp) {
        idleOp.addEventListener("input", function () {
          const v = Number(idleOp.value) / 100;
          document.getElementById("set-idle-op-val").textContent = idleOp.value + "%";
          applyAppearance({ idleOpacity: v });
        });
        idleOp.addEventListener("change", function () {
          saveAppearancePatch({ idleOpacity: Number(idleOp.value) / 100 });
        });
      }

      const hoverOp = document.getElementById("set-hover-op");
      if (hoverOp) {
        hoverOp.addEventListener("input", function () {
          const v = Number(hoverOp.value) / 100;
          document.getElementById("set-hover-op-val").textContent = hoverOp.value + "%";
          applyAppearance({ hoverOpacity: v });
        });
        hoverOp.addEventListener("change", function () {
          saveAppearancePatch({ hoverOpacity: Number(hoverOp.value) / 100 });
        });
      }

      const glowInput = document.getElementById("set-glow");
      if (glowInput) {
        glowInput.addEventListener("input", function () {
          applyAppearance({ glowColor: glowInput.value });
        });
        glowInput.addEventListener("change", function () {
          saveAppearancePatch({ glowColor: glowInput.value });
        });
      }
      bind("set-glow-reset", async function () {
        await saveAppearancePatch({ glowColor: "" });
        await renderSettings();
      });

      bindToggle("set-fliph", async function () { await saveAppearancePatch({ flipH: !app.flipH }); await renderSettings(); });
      bindToggle("set-ct", async function () { await saveAppearancePatch({ clickThrough: !app.clickThrough }); await renderSettings(); });
      bindToggle("set-walk", async function () { await saveAppearancePatch({ walkEnabled: !app.walkEnabled }); await renderSettings(); });
      bindToggle("set-sit", async function () { await saveAppearancePatch({ sitEnabled: !app.sitEnabled }); await renderSettings(); });
      bind("set-drop-stay", async function () { await saveAppearancePatch({ dropMode: "stay" }); await renderSettings(); });
      bind("set-drop-edge", async function () { await saveAppearancePatch({ dropMode: "edge" }); await renderSettings(); });
      bind("set-drop-grav", async function () { await saveAppearancePatch({ dropMode: "gravity" }); await renderSettings(); });
      bindToggle("set-mute", async function () { await saveAppearancePatch({ soundMuted: !app.soundMuted }); await renderSettings(); });

      const volSlider = document.getElementById("set-vol");
      if (volSlider) {
        volSlider.addEventListener("input", function () {
          document.getElementById("set-vol-val").textContent = volSlider.value + "%";
          appearance.soundVolume = Number(volSlider.value) / 100;
        });
        volSlider.addEventListener("change", function () {
          saveAppearancePatch({ soundVolume: Number(volSlider.value) / 100 });
        });
      }

      bind("set-channel-stable", function () { apply("channel", "stable"); });
      bind("set-channel-beta", function () { apply("channel", "beta"); });
      bindToggle("set-autocheck", function () { apply("autoCheck", !info.autoCheck); });
      bindToggle("set-autodownload", function () { apply("autoDownload", !info.autoDownload); });
      bindToggle("set-dnd", function () { apply("dnd", !info.dnd); });
      bindToggle("set-clip", function () { apply("clipboardSync", !info.clipboardSync); });
      bindToggle("set-autostart", function () { apply("autostart", !info.autostart); });
      bindToggle("set-console", function () { apply("consoleOnStart", !info.consoleOnStart); });
      bind("set-resetpos", function () { api && api.reset_position(); showBubble("📍 Moved back on screen", "success", 4000); });
      bind("set-copyip", async function () {
        if (!api || !info) return;
        await api.copy_text((info.lanIp || "") + ":" + info.wsPort);
        showBubble("📋 Copied " + info.lanIp + ":" + info.wsPort, "success", 5000);
      });
      const ttl = document.getElementById("set-ttl");
      if (ttl) {
        ttl.addEventListener("input", function () {
          document.getElementById("set-ttl-val").textContent = ttl.value + "s";
        });
        ttl.addEventListener("change", function () {
          api && api.set_setting("bubbleTtl", parseInt(ttl.value, 10));
        });
      }
      panelBody.scrollTop = scroll;
    }

    async function renderAbout() {
      const info = await fetchAbout();
      if (!info) { panelBody.innerHTML = "<div class='muted'>Could not load</div>"; return; }
      panelBody.innerHTML =
        "<div style='text-align:center;font-size:28px;margin:4px 0'>👻</div>" +
        "<div style='text-align:center;font-weight:bold;color:#f1f5f9'>PhantomShade v" + escapeHtml(info.version) + "</div>" +
        "<div class='muted' style='text-align:center;margin-bottom:6px'>AI agent-aware desktop pet × offline voice wake hub</div>" +
        setRow("Update channel", info.channel === "beta" ? "Beta" : "Stable") +
        setRow("Voice wake", info.voiceRunning ? "running ✅" : "not started") +
        setRow("Cross-device link", info.wsEnabled ? "port " + info.wsPort : "disabled") +
        setRow("LAN IP", "<span class='muted'>" + escapeHtml(info.lanIp || "-") + "</span>") +
        setRow("System tray", info.hasTray ? "available ✅" : "unavailable") +
        "<button class='panel-btn' id='about-check'>🔄 Check for Updates</button>" +
        "<div id='update-actions'></div>" +
        "<button class='panel-btn outline' id='about-open'>📦 Open Downloads Page</button>" +
        "<div id='update-result' class='muted'>Click 'Check for Updates' to see the result</div>" +
        "<button class='panel-btn outline' id='about-diag'>📋 Copy diagnostics</button>" +
        "<div class='muted' style='margin-top:6px'>Repo: " + escapeHtml(info.repoUrl || "") + "</div>";
      const api = bridge();
      const checkBtn = document.getElementById("about-check");
      if (checkBtn) checkBtn.addEventListener("click", function () {
        document.getElementById("update-result").textContent = "Checking... ⏳";
        api && api.check_update();
      });
      const openBtn = document.getElementById("about-open");
      if (openBtn) openBtn.addEventListener("click", function () { api && api.run_command("download page"); });
      const diagBtn = document.getElementById("about-diag");
      if (diagBtn) diagBtn.addEventListener("click", async function () {
        if (!api) return;
        const ok = await api.copy_diagnostics();
        showBubble(ok ? "📋 Diagnostics copied to the clipboard" : "⚠ Could not copy diagnostics", ok ? "success" : "warn", 5000);
      });
      if (api) {
        try {
          const st = JSON.parse(await api.get_update_state());
          if (st.phase === "downloading") {
            renderUpdateActions({ latest: st.version, isNewer: true });
            pollUpdateProgress();
          } else if (st.phase === "ready") {
            renderApplyRow(st);
          }
        } catch (e) { /* not ready yet */ }
      }
    }

    let updatePollTimer = null;

    function renderApplyRow(st) {
      const box = document.getElementById("update-actions");
      if (!box) return;
      box.innerHTML = "<button class='panel-btn success' id='about-apply'>🔁 Restart to Update (" + escapeHtml(st.version || "") + ")</button>";
      const applyBtn = document.getElementById("about-apply");
      if (applyBtn) applyBtn.addEventListener("click", function () {
        const api = bridge();
        if (api) api.apply_update();
      });
      document.getElementById("update-result").textContent =
        "✅ " + (st.version || "The new version") + " downloaded and verified. Restart to apply.";
    }

    function renderUpdateActions(payload) {
      const box = document.getElementById("update-actions");
      if (!box) return;
      const api = bridge();
      box.innerHTML =
        "<button class='panel-btn success' id='about-dl'>⬇ Download &amp; Install" +
        (payload && payload.latest ? " " + escapeHtml(payload.latest) : "") + "</button>" +
        "<div id='update-progress' class='hidden'>" +
        "<div class='progress'><div class='progress-fill' id='update-progress-fill'></div></div>" +
        "<div class='muted' id='update-progress-label'></div></div>";
      const dlBtn = document.getElementById("about-dl");
      if (dlBtn) dlBtn.addEventListener("click", async function () {
        if (!api) return;
        dlBtn.disabled = true;
        const r = await api.download_update();
        if (r === "started" || r === "downloading" || r === "checking") {
          document.getElementById("update-progress").classList.remove("hidden");
          pollUpdateProgress();
        } else if (r === "up-to-date") {
          dlBtn.disabled = false;
          document.getElementById("update-result").textContent = "✅ Already up to date";
        } else if (r === "no-asset") {
          dlBtn.disabled = false;
          document.getElementById("update-result").textContent = "⚠ This release has no in-app installer; use the downloads page";
        } else {
          dlBtn.disabled = false;
          document.getElementById("update-result").textContent = "⚠ Update check failed, try again later";
        }
      });
    }

    function pollUpdateProgress() {
      if (updatePollTimer) clearInterval(updatePollTimer);
      const api = bridge();
      updatePollTimer = setInterval(async function () {
        if (!api) { clearInterval(updatePollTimer); updatePollTimer = null; return; }
        let st;
        try { st = JSON.parse(await api.get_update_state()); } catch (e) { return; }
        const fill = document.getElementById("update-progress-fill");
        const label = document.getElementById("update-progress-label");
        const prog = document.getElementById("update-progress");
        if (!fill || !label) { clearInterval(updatePollTimer); updatePollTimer = null; return; }
        if (st.phase === "downloading" || st.phase === "applying") {
          prog.classList.remove("hidden");
          fill.style.width = (st.progress || 0) + "%";
          const mb = st.downloadedBytes ? (st.downloadedBytes / 1048576).toFixed(1) : "0";
          const total = st.totalBytes ? (st.totalBytes / 1048576).toFixed(1) : "?";
          label.textContent = "⬇ Downloading " + st.version + " ... " + (st.progress || 0) + "% (" + mb + " / " + total + " MB)";
        } else if (st.phase === "ready") {
          clearInterval(updatePollTimer); updatePollTimer = null;
          prog.classList.add("hidden");
          renderApplyRow(st);
        } else if (st.phase === "error") {
          clearInterval(updatePollTimer); updatePollTimer = null;
          prog.classList.add("hidden");
          const dl = document.getElementById("about-dl");
          if (dl) dl.disabled = false;
          document.getElementById("update-result").textContent = "⚠ " + (st.error || "Update failed");
        } else if (st.phase === "idle") {
          clearInterval(updatePollTimer); updatePollTimer = null;
          prog.classList.add("hidden");
          const dl = document.getElementById("about-dl");
          if (dl) dl.disabled = false;
        }
      }, 1000);
    }

    async function renderHistory() {
      let items = [];
      const api = bridge();
      if (api) {
        try { items = JSON.parse(await api.get_history()) || []; } catch (e) { /* ignore */ }
      }
      if (!items.length) {
        panelBody.innerHTML = "<div class='muted'>No history yet</div>";
        return;
      }
      let html = "";
      items.slice().reverse().forEach(function (it) {
        const t = new Date(it.ts);
        const hh = String(t.getHours()).padStart(2, "0");
        const mm = String(t.getMinutes()).padStart(2, "0");
        html += "<div class='hist-item' data-level='" + (it.level || "info") + "'>" +
          "<span class='hist-time'>" + hh + ":" + mm + "</span>" +
          "<span class='hist-text'>" + escapeHtml(it.text) + "</span></div>";
      });
      panelBody.innerHTML = html;
    }

    function escapeHtml(s) {
      return String(s == null ? "" : s)
        .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
    }

    /* ── dragging + petting + single/double-click ─ */
    (function () {
      const pet = document.getElementById("pet");
      let dragging = false;
      let lastX = 0, lastY = 0;
      let movedDist = 0;
      let lastTapAt = 0;
      let pendingDx = 0, pendingDy = 0, dragFrame = 0;

      // Petting detection (#23)
      let petSamples = [];
      let lastPettingAt = 0;
      let pettingTimer = null;

      function flushDrag() {
        dragFrame = 0;
        const api = bridge();
        if (!api) { pendingDx = 0; pendingDy = 0; return; }
        if (!pendingDx && !pendingDy) return;
        const dx = pendingDx;
        const dy = pendingDy;
        pendingDx = 0;
        pendingDy = 0;
        Promise.resolve(api.drag_move(dx, dy)).then(function (pos) {
          if (Array.isArray(pos) && pos.length >= 2) {
            cachedRect.x = pos[0];
            cachedRect.y = pos[1];
          }
        }).catch(function () { /* ignore */ });
      }

      function scheduleDrag() {
        if (dragFrame) return;
        dragFrame = window.requestAnimationFrame(flushDrag);
      }

      pet.addEventListener("pointerdown", function (e) {
        dragging = true;
        movedDist = 0;
        pendingDx = 0;
        pendingDy = 0;
        lastX = e.clientX;
        lastY = e.clientY;
        try { pet.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      });

      pet.addEventListener("pointermove", function (e) {
        if (!dragging) {
          // Hover petting gesture (#23)
          const now = Date.now();
          petSamples.push({ x: e.clientX, t: now });
          petSamples = petSamples.filter(function (s) { return now - s.t <= 2000; });
          if (now - lastPettingAt > 4000 && detectPettingGesture(petSamples, now)) {
            lastPettingAt = now;
            petSamples = [];
            triggerPettingReaction();
          }
          return;
        }
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        lastX = e.clientX;
        lastY = e.clientY;
        movedDist += Math.abs(dx) + Math.abs(dy);
        if (movedDist > 4) {
          closeAllPopups();
          if (currentState !== "dragging") {
            document.body.dataset.state = "dragging";
            renderPetForState("dragging");
            const api = bridge();
            if (api && typeof api.set_pet_dragging_flag === "function") {
              api.set_pet_dragging_flag(true);
            }
          }
          pendingDx += dx;
          pendingDy += dy;
          scheduleDrag();
        }
      });

      async function triggerPettingReaction() {
        const prevState = currentState;
        document.body.dataset.state = "petting";
        renderPetForState("petting");
        playSkinSound("petting");
        let quote = "Hehe, that tickles! ✨";
        const api = bridge();
        if (api && typeof api.trigger_petting === "function") {
          try {
            const res = JSON.parse(await api.trigger_petting());
            if (res && res.quote) quote = res.quote;
          } catch (e) { /* use default quote */ }
        }
        showBubble(quote, "success", 3200);
        if (pettingTimer) clearTimeout(pettingTimer);
        pettingTimer = setTimeout(function () {
          document.body.dataset.state = prevState;
          renderPetForState(prevState);
        }, 2400);
      }

      function endDrag() {
        if (!dragging) return;
        dragging = false;
        if (dragFrame) { window.cancelAnimationFrame(dragFrame); dragFrame = 0; }
        const api = bridge();
        if (movedDist > 4) {
          if (pendingDx || pendingDy) {
            if (api) api.drag_move(pendingDx, pendingDy);
            pendingDx = 0;
            pendingDy = 0;
          }
          if (api) api.drag_end();
          document.body.dataset.state = currentState;
          renderPetForState(currentState);
          refreshPetRect();
        } else {
          handleTap();
        }
      }
      pet.addEventListener("pointerup", endDrag);
      pet.addEventListener("pointercancel", endDrag);

      function handleTap() {
        const now = Date.now();
        if (now - lastTapAt < 350) {
          closeAllPopups();
          toggleCommander();
        } else {
          toggleMenu();
        }
        lastTapAt = now;
      }
    })();

    /* ── command input ─────────────────────────── */
    let cmdHistory = [];
    let cmdHistoryIndex = -1;

    async function loadCommandHistory() {
      const api = bridge();
      if (!api) return;
      try { cmdHistory = JSON.parse(await api.get_command_history()) || []; }
      catch (e) { cmdHistory = []; }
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
      const api = bridge();
      if (api) await api.send_command(text);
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

    /* ── startup: load skin, appearance, rect, welcome hint ─── */
    (async function init() {
      const info = await fetchAbout();
      await fetchAppearance();
      if (info && info.petScale && appearance.scale == null) {
        appearance.scale = clampPetScale(info.petScale);
      }
      applyAppearance(appearance);

      const api = bridge();
      if (api && typeof api.get_active_skin === "function") {
        try {
          activeSkin = JSON.parse(await api.get_active_skin());
        } catch (e) { activeSkin = null; }
      }
      renderPetForState(currentState);
      await refreshPetRect();

      if (info && info.welcome) {
        showBubble("👻 PhantomShade ready: click = menu · double-click = command · drag = move", "info", 7000);
        if (api) api.mark_hint_shown("welcome");
      }
    })();
  })();
}
