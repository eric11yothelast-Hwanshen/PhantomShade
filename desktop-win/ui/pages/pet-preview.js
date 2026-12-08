/* PhantomShade v0.8.0 — Shared Live Pet Preview Stage (Shell 3: #33, #35, #38, #40, #43)
 *
 * UMD module usable both in SPA pages (`window.PhantomPetPreview`) and Node unit tests (`module.exports`).
 * - Supports all 10 preview states (idle/thinking/coding/building/listening/error/done/sleeping/dragging/petting)
 * - Renders inline SVG (live ±12 deg pupil gaze), raster/GIF/APNG/WebP images (404 ghost fallback),
 *   and Sprite Sheet <canvas> playback
 * - Ctrl+Wheel & slider zoom (50%–250%) without clipping/distortion
 * - Low-power particle engine (<= 20 particles, 30fps cap, cleared immediately on mouseleave)
 * - Inline corrupt-file error card without blanking the stage
 */
(function (root, factory) {
  var exported = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }
  if (root) {
    root.PhantomPetPreview = exported;
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  var PREVIEW_STATES = [
    "idle",
    "thinking",
    "coding",
    "building",
    "listening",
    "error",
    "done",
    "sleeping",
    "dragging",
    "petting",
  ];

  var SUPPORTED_PREVIEW_EXTS = [".png", ".gif", ".apng", ".webp", ".svg", ".jpg", ".jpeg"];
  var MAX_PREVIEW_FILE_BYTES = 2 * 1024 * 1024;
  var MAX_PARTICLES = 20;
  var PARTICLE_TARGET_FPS = 30;

  var DEFAULT_GLOWS = {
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

  function clampPreviewScale(val) {
    var n = Number(val);
    if (!Number.isFinite(n)) return 1.0;
    return Math.round(Math.max(0.5, Math.min(2.5, n)) * 1000) / 1000;
  }

  function computeGazeOffset(cursorX, cursorY, rect, maxAngleDeg) {
    var cap = maxAngleDeg != null ? Math.max(1, Math.min(12, Number(maxAngleDeg))) : 12;
    if (!rect || !Number.isFinite(Number(cursorX)) || !Number.isFinite(Number(cursorY))) {
      return { angleDeg: 0, eyeDx: 0, eyeDy: 0, distance: 0 };
    }
    var rx = Number(rect.left != null ? rect.left : (rect.x || 0));
    var ry = Number(rect.top != null ? rect.top : (rect.y || 0));
    var rw = Math.max(1, Number(rect.width != null ? rect.width : (rect.w || 192)));
    var rh = Math.max(1, Number(rect.height != null ? rect.height : (rect.h || 192)));
    var cx = rx + rw * 0.5;
    var cy = ry + rh * 0.5;
    var vx = Number(cursorX) - cx;
    var vy = Number(cursorY) - cy;
    var dist = Math.hypot(vx, vy);
    var radius = Math.max(96, Math.max(rw, rh) * 0.9);
    var nx = Math.max(-1, Math.min(1, vx / radius));
    var ny = Math.max(-1, Math.min(1, vy / radius));
    var angle = Math.max(-cap, Math.min(cap, nx * cap));
    return {
      angleDeg: Math.round(angle * 1000) / 1000,
      eyeDx: Math.round(nx * 4.2 * 100) / 100,
      eyeDy: Math.round(ny * 3.2 * 100) / 100,
      distance: Math.round(dist * 100) / 100,
    };
  }

  function computeProximityReaction(distance, mode, thresholdPx) {
    var m = String(mode || "off").toLowerCase();
    var thr = thresholdPx != null ? Number(thresholdPx) : 110;
    if (m === "off" || !Number.isFinite(Number(distance)) || Number(distance) > thr) {
      return { action: "none", offsetX: 0, offsetY: 0, waving: false };
    }
    if (m === "wave") {
      return { action: "wave", offsetX: 0, offsetY: -4, waving: true };
    }
    if (m === "avoid") {
      return { action: "avoid", offsetX: 16, offsetY: -6, waving: false };
    }
    return { action: "none", offsetX: 0, offsetY: 0, waving: false };
  }

  function detectShakeGesture(samples, nowMs) {
    if (!Array.isArray(samples) || samples.length < 4) return false;
    var recent = samples.filter(function (s) {
      return (nowMs - Number(s.t || 0)) <= 700;
    });
    if (recent.length < 4) return false;
    var totalDist = 0;
    var lastDir = 0;
    var reversals = 0;
    for (var i = 1; i < recent.length; i++) {
      var dx = Number(recent[i].x || 0) - Number(recent[i - 1].x || 0);
      var dy = Number(recent[i].y || 0) - Number(recent[i - 1].y || 0);
      totalDist += Math.hypot(dx, dy);
      if (Math.abs(dx) >= 8) {
        var dir = dx > 0 ? 1 : -1;
        if (lastDir !== 0 && dir !== lastDir) reversals += 1;
        lastDir = dir;
      }
    }
    return totalDist >= 160 && reversals >= 3;
  }

  function computeSpriteFrameIndex(elapsedMs, frameCount, fps, loopCount) {
    var count = Math.floor(Number(frameCount) || 0);
    var rate = Number(fps) || 0;
    var loops = Math.floor(Number(loopCount) || 0);
    if (count <= 1 || rate <= 0 || elapsedMs <= 0) return 0;
    var total = Math.floor((elapsedMs / 1000) * rate);
    if (loops > 0 && total >= loops * count) {
      return count - 1;
    }
    return total % count;
  }

  function validateClientFile(fileMeta) {
    if (!fileMeta || typeof fileMeta !== "object") {
      return { ok: false, error: "No file provided" };
    }
    var name = String(fileMeta.name || "");
    var dot = name.lastIndexOf(".");
    var ext = dot >= 0 ? name.slice(dot).toLowerCase() : "";
    if (SUPPORTED_PREVIEW_EXTS.indexOf(ext) < 0) {
      return {
        ok: false,
        error: "Unsupported file type '" + (ext || "unknown") + "'. Use PNG, GIF, APNG, WebP, SVG, or JPG.",
      };
    }
    var size = Number(fileMeta.size || 0);
    if (size <= 0) {
      return { ok: false, error: "Selected file is empty." };
    }
    if (size > MAX_PREVIEW_FILE_BYTES) {
      return { ok: false, error: "File exceeds 2 MB size budget." };
    }
    return { ok: true, ext: ext, name: name, size: size };
  }

  function sanitizeSvgMarkup(svgStr) {
    var s = String(svgStr || "").trim();
    if (!s || s.indexOf("<svg") < 0) return "";
    if (/<\s*script\b|javascript:|on[a-z]+\s*=/i.test(s)) return "";
    return s;
  }

  function createParticleSystem(maxParticles, targetFps) {
    var cap = Math.min(MAX_PARTICLES, Math.max(1, Number(maxParticles || MAX_PARTICLES)));
    var fps = Math.min(PARTICLE_TARGET_FPS, Math.max(5, Number(targetFps || PARTICLE_TARGET_FPS)));
    var minStepMs = 1000 / fps;
    var particles = [];
    var lastStepMs = -Infinity;
    var glyphs = ["💗", "✨", "💙", "⭐", "💫"];

    return {
      maxParticles: cap,
      targetFps: fps,
      minStepMs: minStepMs,
      spawn: function (count, x, y, kind) {
        var n = Math.max(0, Math.floor(Number(count) || 0));
        var ox = x != null ? Number(x) : 96;
        var oy = y != null ? Number(y) : 90;
        for (var i = 0; i < n; i++) {
          if (particles.length >= cap) {
            particles.shift();
          }
          var angle = ((i - n / 2) * 0.45) + (Math.random() - 0.5) * 0.4;
          particles.push({
            x: ox + (Math.random() - 0.5) * 28,
            y: oy + (Math.random() - 0.5) * 14,
            vx: Math.sin(angle) * 28,
            vy: -36 - Math.random() * 24,
            life: 1.0,
            glyph: kind === "shake" ? "💫" : glyphs[i % glyphs.length],
          });
        }
        return particles.length;
      },
      step: function (nowMs) {
        var now = Number(nowMs || 0);
        if (lastStepMs !== -Infinity && (now - lastStepMs) < (minStepMs - 0.5)) {
          return { updated: false, particles: particles.slice() };
        }
        var dt = lastStepMs === -Infinity ? (minStepMs / 1000) : Math.min(0.1, (now - lastStepMs) / 1000);
        lastStepMs = now;
        var next = [];
        for (var i = 0; i < particles.length; i++) {
          var p = particles[i];
          var life = p.life - dt * 1.1;
          if (life > 0) {
            next.push({
              x: p.x + p.vx * dt,
              y: p.y + p.vy * dt,
              vx: p.vx * 0.96,
              vy: p.vy + 18 * dt,
              life: life,
              glyph: p.glyph,
            });
          }
        }
        particles = next;
        return { updated: true, particles: particles.slice() };
      },
      clear: function () {
        particles = [];
        lastStepMs = -Infinity;
        return 0;
      },
      count: function () {
        return particles.length;
      },
      getParticles: function () {
        return particles.slice();
      },
    };
  }

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function mountPreviewStage(containerEl, initialOpts) {
    if (!containerEl) {
      return {
        update: function () {},
        setState: function () {},
        setScale: function () {},
        showError: function () {},
        clearError: function () {},
        triggerInteraction: function () {},
        getScale: function () { return 1.0; },
        getState: function () { return "idle"; },
        destroy: function () {},
      };
    }

    var opts = Object.assign({
      skin: null,
      svgMap: {},
      state: "idle",
      scale: 1.0,
      effects: { particles: true, glowIntensity: "medium", dropShadow: true },
      interactions: { gazeEnabled: true, maxAngleDeg: 12, proximityMode: "wave" },
      probe: { enabled: false, state: "normal" },
      rhythm: { enabled: false, active: false, swayDeg: 0, headphones: false },
      t: function (_k, fb) { return fb || ""; },
      onStateChange: null,
      onScaleChange: null,
      onInteraction: null,
    }, initialOpts || {});

    var t = typeof opts.t === "function" ? opts.t : function (_k, fb) { return fb || ""; };
    var currentState = PREVIEW_STATES.indexOf(opts.state) >= 0 ? opts.state : "idle";
    var currentScale = clampPreviewScale(opts.scale);
    var particleSys = createParticleSystem(MAX_PARTICLES, PARTICLE_TARGET_FPS);

    var spriteRaf = 0;
    var particleRaf = 0;
    var quoteTimer = null;
    var spriteSpec = null;
    var moveSamples = [];
    var petSamples = [];
    var lastPetAt = 0;
    var lastShakeAt = 0;
    var destroyed = false;

    containerEl.innerHTML =
      '<div class="ps-preview-card card">' +
      '  <div class="card-head">' +
      '    <div>' +
      '      <h3 class="ps-preview-title">' + esc(t("studio.preview.title", "Live Motion Preview Stage")) + "</h3>" +
      '      <div class="muted ps-preview-sub">' + esc(t("studio.preview.zoom_hint", "Ctrl+Wheel zoom (50%–250%)")) + "</div>" +
      "    </div>" +
      '    <span class="badge ps-scale-badge">100%</span>' +
      "  </div>" +
      '  <div class="ps-error-banner hidden"></div>' +
      '  <div class="ps-stage-viewport" tabindex="0">' +
      '    <div class="ps-probe-badge hidden"></div>' +
      '    <div class="ps-quote-bubble hidden"></div>' +
      '    <div class="ps-particles-layer"></div>' +
      '    <div class="ps-pet-wrap">' +
      '      <div class="ps-headphones-badge hidden">🎧</div>' +
      '      <div class="ps-pet-shadow"></div>' +
      '      <div class="ps-pet-avatar">' +
      '        <span class="ps-layer-emoji hidden">👻</span>' +
      '        <div class="ps-layer-svg hidden"></div>' +
      '        <img class="ps-layer-img hidden" alt="Pet preview" draggable="false" />' +
      '        <canvas class="ps-layer-canvas hidden" width="128" height="128"></canvas>' +
      "      </div>" +
      '      <div class="ps-fallback-pill hidden">' + esc(t("studio.preview.fallback_hint", "Missing asset — showing fallback ghost")) + "</div>" +
      "    </div>" +
      "  </div>" +
      '  <div class="ps-stage-controls">' +
      '    <div class="ps-state-pills"></div>' +
      '    <div class="row ps-zoom-row">' +
      '      <span class="muted">' + esc(t("studio.preview.scale_label", "Scale")) + ' (<span class="ps-scale-pct">100%</span>)</span>' +
      '      <input class="ps-scale-slider" type="range" min="0.5" max="2.5" step="0.05" value="' + esc(currentScale) + '" />' +
      "    </div>" +
      '    <div class="ctrl ps-interact-btns">' +
      '      <button type="button" class="btn sm ps-act-click">' + esc(t("studio.preview.test_click", "Click")) + "</button>" +
      '      <button type="button" class="btn sm ps-act-pet">' + esc(t("studio.preview.test_pet", "Pat Head")) + "</button>" +
      '      <button type="button" class="btn sm ps-act-shake">' + esc(t("studio.preview.test_shake", "Shake")) + "</button>" +
      "    </div>" +
      "  </div>" +
      "</div>";

    function qs(sel) {
      return typeof containerEl.querySelector === "function" ? containerEl.querySelector(sel) : null;
    }

    var viewportEl = qs(".ps-stage-viewport");
    var petWrapEl = qs(".ps-pet-wrap");
    var shadowEl = qs(".ps-pet-shadow");
    var avatarEl = qs(".ps-pet-avatar");
    var emojiEl = qs(".ps-layer-emoji");
    var svgEl = qs(".ps-layer-svg");
    var imgEl = qs(".ps-layer-img");
    var canvasEl = qs(".ps-layer-canvas");
    var fallbackPill = qs(".ps-fallback-pill");
    var errBanner = qs(".ps-error-banner");
    var quoteEl = qs(".ps-quote-bubble");
    var particlesEl = qs(".ps-particles-layer");
    var probeBadge = qs(".ps-probe-badge");
    var headphonesBadge = qs(".ps-headphones-badge");
    var scaleBadge = qs(".ps-scale-badge");
    var scalePctEl = qs(".ps-scale-pct");
    var scaleSlider = qs(".ps-scale-slider");
    var pillsBox = qs(".ps-state-pills");

    function setHidden(el, hidden) {
      if (!el || !el.classList || typeof el.classList.toggle !== "function") return;
      el.classList.toggle("hidden", Boolean(hidden));
    }

    function stopSpriteLoop() {
      if (spriteRaf && typeof cancelAnimationFrame === "function") {
        cancelAnimationFrame(spriteRaf);
      }
      spriteRaf = 0;
      spriteSpec = null;
    }

    function stopParticleLoop() {
      if (particleRaf && typeof cancelAnimationFrame === "function") {
        cancelAnimationFrame(particleRaf);
      }
      particleRaf = 0;
    }

    function renderParticlesDom() {
      if (!particlesEl || typeof document === "undefined") return;
      var list = particleSys.getParticles();
      particlesEl.innerHTML = "";
      for (var i = 0; i < list.length; i++) {
        var p = list[i];
        var span = document.createElement("span");
        span.className = "ps-particle";
        span.textContent = p.glyph;
        if (span.style) {
          span.style.left = Math.round(p.x) + "px";
          span.style.top = Math.round(p.y) + "px";
          span.style.opacity = String(Math.max(0, Math.min(1, p.life)).toFixed(2));
        }
        particlesEl.appendChild(span);
      }
    }

    function stepParticlesLoop(now) {
      if (destroyed) return;
      if (particleSys.count() <= 0) {
        stopParticleLoop();
        renderParticlesDom();
        return;
      }
      var res = particleSys.step(now || Date.now());
      if (res.updated) {
        renderParticlesDom();
      }
      if (particleSys.count() > 0 && typeof requestAnimationFrame === "function") {
        particleRaf = requestAnimationFrame(stepParticlesLoop);
      } else {
        particleRaf = 0;
      }
    }

    function spawnBurst(count, kind) {
      var eff = opts.effects || {};
      if (eff.particles === false) return 0;
      var n = particleSys.spawn(count || 6, 110, 100, kind);
      renderParticlesDom();
      if (!particleRaf && typeof requestAnimationFrame === "function") {
        particleRaf = requestAnimationFrame(stepParticlesLoop);
      }
      return n;
    }

    function showQuote(text) {
      if (!quoteEl) return;
      var msg = String(text || "").trim();
      if (!msg) {
        setHidden(quoteEl, true);
        return;
      }
      quoteEl.textContent = msg;
      setHidden(quoteEl, false);
      if (quoteTimer) clearTimeout(quoteTimer);
      quoteTimer = setTimeout(function () {
        setHidden(quoteEl, true);
      }, 3200);
    }

    function showError(msg) {
      if (!errBanner) return;
      errBanner.innerHTML = "";
      var row = typeof document !== "undefined" ? document.createElement("div") : null;
      if (row) {
        row.className = "row";
        var left = document.createElement("div");
        var ttl = document.createElement("strong");
        ttl.textContent = t("studio.preview.error_title", "Invalid or Corrupt Asset");
        var txt = document.createElement("div");
        txt.className = "muted";
        txt.textContent = String(msg || "Invalid asset");
        left.append(ttl, txt);
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn sm";
        btn.textContent = t("studio.preview.error_dismiss", "Dismiss");
        btn.addEventListener("click", clearError);
        row.append(left, btn);
        errBanner.appendChild(row);
      } else {
        errBanner.textContent = String(msg || "");
      }
      setHidden(errBanner, false);
    }

    function clearError() {
      if (!errBanner) return;
      errBanner.innerHTML = "";
      setHidden(errBanner, true);
    }

    function resolveAsset(stateName) {
      var skin = opts.skin;
      if (opts.overrideAsset && opts.overrideAsset.state === stateName) {
        return opts.overrideAsset.asset;
      }
      if (!skin || !skin.states) {
        return { type: "emoji", emoji: "👻", glow: DEFAULT_GLOWS[stateName] || "#60a5fa" };
      }
      return skin.states[stateName] || skin.states.idle || { type: "emoji", emoji: "👻" };
    }

    function applyEffectsStyles(asset) {
      var eff = opts.effects || {};
      var glowLevel = String(eff.glowIntensity || "medium").toLowerCase();
      var glowHex = (asset && asset.glow) || (opts.skin && opts.skin.defaults && opts.skin.defaults.glowColor) || DEFAULT_GLOWS[currentState] || "#60a5fa";
      var radius = glowLevel === "off" ? 0 : (glowLevel === "low" ? 6 : (glowLevel === "high" ? 20 : 12));
      if (avatarEl && avatarEl.style) {
        avatarEl.style.filter = radius > 0 ? ("drop-shadow(0 0 " + radius + "px " + glowHex + ")") : "none";
      }
      if (shadowEl && shadowEl.style) {
        setHidden(shadowEl, eff.dropShadow === false);
      }

      var rhythm = opts.rhythm || {};
      var headphonesOn = Boolean(rhythm.enabled && (rhythm.headphones || rhythm.active));
      setHidden(headphonesBadge, !headphonesOn);

      var probe = opts.probe || {};
      var tucked = Boolean(probe.enabled && String(probe.state || "").indexOf("tucked_") === 0);
      if (probeBadge) {
        setHidden(probeBadge, !probe.enabled);
        probeBadge.textContent = tucked ? "👀 " + String(probe.state) : "📌 " + String(probe.state || "normal");
      }

      if (petWrapEl && petWrapEl.style) {
        var sway = rhythm.enabled && rhythm.active ? Number(rhythm.swayDeg || 0) : 0;
        var tuckShift = tucked ? (String(probe.state).indexOf("left") >= 0 ? -44 : 44) : 0;
        // Visually clamp inside viewport while rendering scaled pet cleanly
        var visualScale = clampPreviewScale(currentScale);
        petWrapEl.style.transform =
          "translateX(" + tuckShift + "px) rotate(" + sway + "deg) scale(" + visualScale + ")";
      }
      if (scaleBadge) scaleBadge.textContent = Math.round(currentScale * 100) + "%";
      if (scalePctEl) scalePctEl.textContent = Math.round(currentScale * 100) + "%";
      if (scaleSlider) scaleSlider.value = String(currentScale);
    }

    function startCanvasSprite(spec) {
      if (!canvasEl || typeof canvasEl.getContext !== "function") return;
      var ctx = canvasEl.getContext("2d");
      if (!ctx || typeof Image === "undefined") {
        setHidden(canvasEl, true);
        if (emojiEl) {
          emojiEl.textContent = "👻";
          setHidden(emojiEl, false);
        }
        return;
      }
      var img = new Image();
      spriteSpec = spec;
      var startMs = typeof performance !== "undefined" ? performance.now() : Date.now();
      img.onload = function () {
        if (destroyed || spriteSpec !== spec) return;
        var fw = Math.max(1, Number(spec.frameW || 48));
        var fh = Math.max(1, Number(spec.frameH || 48));
        var cols = Math.max(1, Math.floor((img.naturalWidth || fw) / fw));
        var frameCount = spec.frames && spec.frames > 0 ? Math.min(spec.frames, cols) : cols;
        var row = Math.max(0, Number(spec.row || 0));
        var fps = Number(spec.fps || 12);
        var loopCount = Number(spec.loopCount || 0);
        canvasEl.width = fw;
        canvasEl.height = fh;
        function draw(now) {
          if (destroyed || spriteSpec !== spec) return;
          var idx = computeSpriteFrameIndex((now || Date.now()) - startMs, frameCount, fps, loopCount);
          ctx.clearRect(0, 0, fw, fh);
          ctx.drawImage(img, idx * fw, row * fh, fw, fh, 0, 0, fw, fh);
          if (typeof requestAnimationFrame === "function") {
            spriteRaf = requestAnimationFrame(draw);
          }
        }
        if (typeof requestAnimationFrame === "function") {
          spriteRaf = requestAnimationFrame(draw);
        }
      };
      img.onerror = function () {
        if (destroyed || spriteSpec !== spec) return;
        setHidden(canvasEl, true);
        setHidden(fallbackPill, false);
        if (emojiEl) {
          emojiEl.textContent = "👻";
          setHidden(emojiEl, false);
        }
      };
      img.src = spec.dataUrl || spec.url || "";
    }

    function renderAvatar() {
      stopSpriteLoop();
      var asset = resolveAsset(currentState);
      applyEffectsStyles(asset);

      setHidden(emojiEl, true);
      setHidden(svgEl, true);
      setHidden(imgEl, true);
      setHidden(canvasEl, true);
      setHidden(fallbackPill, true);

      // 1. Live inline SVG for cursor gaze (±12 deg) when SVG markup is cached
      var svgText = (opts.svgMap && (opts.svgMap[currentState] || opts.svgMap.idle)) || "";
      var safeSvg = sanitizeSvgMarkup(svgText);
      if (safeSvg && svgEl && (!opts.overrideAsset || opts.overrideAsset.state !== currentState)) {
        svgEl.innerHTML = safeSvg;
        setHidden(svgEl, false);
        return;
      }

      // 2. Raster / GIF / APNG / WebP / DataURL / URI
      if (asset && asset.type === "image") {
        var srcUrl = asset.dataUrl || asset.url;
        if (!srcUrl) {
          setHidden(fallbackPill, false);
          if (emojiEl) {
            emojiEl.textContent = "👻";
            setHidden(emojiEl, false);
          }
          return;
        }
        if (imgEl) {
          imgEl.onerror = function () {
            if (destroyed) return;
            setHidden(imgEl, true);
            setHidden(fallbackPill, false);
            if (emojiEl) {
              emojiEl.textContent = "👻";
              setHidden(emojiEl, false);
            }
          };
          imgEl.src = srcUrl;
          setHidden(imgEl, false);
        }
        return;
      }

      // 3. Sprite sheet
      if (asset && asset.type === "spritesheet") {
        if (!asset.dataUrl && !asset.url) {
          setHidden(fallbackPill, false);
          if (emojiEl) {
            emojiEl.textContent = "👻";
            setHidden(emojiEl, false);
          }
          return;
        }
        setHidden(canvasEl, false);
        startCanvasSprite(asset);
        return;
      }

      // 4. Emoji / Fallback ghost
      if (emojiEl) {
        emojiEl.textContent = (asset && asset.emoji) || "👻";
        setHidden(emojiEl, false);
      }
    }

    function applyGazeToSvg(gaze) {
      if (!svgEl || typeof svgEl.querySelectorAll !== "function") return;
      var pupils = svgEl.querySelectorAll('[data-gaze="pupil"], .pet-pupil');
      for (var i = 0; i < pupils.length; i++) {
        if (pupils[i].style) {
          pupils[i].style.transform = "translate(" + gaze.eyeDx + "px, " + gaze.eyeDy + "px)";
        }
      }
      var eyes = svgEl.querySelectorAll('[data-gaze="eye"], .pet-eye');
      for (var j = 0; j < eyes.length; j++) {
        if (eyes[j].style) {
          eyes[j].style.transform = "rotate(" + (gaze.angleDeg * 0.25) + "deg)";
        }
      }
    }

    function renderStatePills() {
      if (!pillsBox || typeof document === "undefined") return;
      pillsBox.innerHTML = "";
      PREVIEW_STATES.forEach(function (st) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "btn sm opt" + (st === currentState ? " active" : "");
        btn.setAttribute("data-preview-state", st);
        btn.textContent = t("studio.preview.state_" + st, st);
        btn.addEventListener("click", function () {
          setState(st);
          if (typeof opts.onStateChange === "function") opts.onStateChange(st);
        });
        pillsBox.appendChild(btn);
      });
    }

    function setState(st) {
      currentState = PREVIEW_STATES.indexOf(st) >= 0 ? st : "idle";
      renderStatePills();
      renderAvatar();
    }

    function setScale(val) {
      currentScale = clampPreviewScale(val);
      applyEffectsStyles(resolveAsset(currentState));
      if (typeof opts.onScaleChange === "function") opts.onScaleChange(currentScale);
    }

    function triggerInteraction(kind, customQuote) {
      var k = String(kind || "click");
      if (k === "petting") {
        setState("petting");
        spawnBurst(7, "petting");
        showQuote(customQuote || "Hehe, headpat energy overcharged! ✨");
      } else if (k === "shake") {
        setState("error");
        spawnBurst(5, "shake");
        showQuote(customQuote || "Whoa! Getting dizzy~ 💫");
      } else {
        spawnBurst(4, "click");
        showQuote(customQuote || "Hi! Ready to code~ 👻");
      }
      if (typeof opts.onInteraction === "function") opts.onInteraction(k);
    }

    // Bind stage interactions
    if (scaleSlider) {
      scaleSlider.addEventListener("input", function () {
        setScale(scaleSlider.value);
      });
    }

    function onViewportWheel(ev) {
      if (!ev || !ev.ctrlKey) return;
      if (typeof ev.preventDefault === "function") ev.preventDefault();
      var delta = (Number(ev.deltaY || 0) < 0) ? 0.1 : -0.1;
      setScale(currentScale + delta);
    }

    function onViewportMove(ev) {
      var inter = opts.interactions || {};
      var rect = (viewportEl && typeof viewportEl.getBoundingClientRect === "function")
        ? viewportEl.getBoundingClientRect()
        : { left: 0, top: 0, width: 260, height: 240 };

      if (inter.gazeEnabled !== false) {
        var gaze = computeGazeOffset(ev.clientX, ev.clientY, rect, inter.maxAngleDeg || 12);
        applyGazeToSvg(gaze);
        var prox = computeProximityReaction(gaze.distance, inter.proximityMode || "off", 110);
        if (prox.action === "avoid" && avatarEl && avatarEl.style) {
          avatarEl.style.transform = "translate(" + prox.offsetX + "px, " + prox.offsetY + "px)";
        } else if (avatarEl && avatarEl.style) {
          avatarEl.style.transform = "";
        }
      }

      var now = Date.now();
      moveSamples.push({ x: ev.clientX, y: ev.clientY, t: now });
      petSamples.push({ x: ev.clientX, y: ev.clientY, t: now });
      if (moveSamples.length > 24) moveSamples = moveSamples.slice(-24);
      if (petSamples.length > 24) petSamples = petSamples.slice(-24);

      if ((now - lastShakeAt) > 2500 && detectShakeGesture(moveSamples, now)) {
        lastShakeAt = now;
        moveSamples = [];
        triggerInteraction("shake");
      } else if ((now - lastPetAt) > 2500 && petSamples.length >= 6) {
        // Horizontal rub petting
        var rev = 0;
        var ld = 0;
        for (var i = 1; i < petSamples.length; i++) {
          var dx = petSamples[i].x - petSamples[i - 1].x;
          if (Math.abs(dx) < 6) continue;
          var d = dx > 0 ? 1 : -1;
          if (ld !== 0 && d !== ld) rev += 1;
          ld = d;
        }
        if (rev > 3) {
          lastPetAt = now;
          petSamples = [];
          triggerInteraction("petting");
        }
      }
    }

    function onViewportLeave() {
      // Clear particles immediately on mouseleave (#35) & reset gaze
      particleSys.clear();
      stopParticleLoop();
      renderParticlesDom();
      applyGazeToSvg({ angleDeg: 0, eyeDx: 0, eyeDy: 0 });
      if (avatarEl && avatarEl.style) avatarEl.style.transform = "";
    }

    if (viewportEl && typeof viewportEl.addEventListener === "function") {
      viewportEl.addEventListener("wheel", onViewportWheel, { passive: false });
      viewportEl.addEventListener("mousemove", onViewportMove);
      viewportEl.addEventListener("mouseleave", onViewportLeave);
    }

    var clickBtn = qs(".ps-act-click");
    var petBtn = qs(".ps-act-pet");
    var shakeBtn = qs(".ps-act-shake");
    if (clickBtn) clickBtn.addEventListener("click", function () { triggerInteraction("click"); });
    if (petBtn) petBtn.addEventListener("click", function () { triggerInteraction("petting"); });
    if (shakeBtn) shakeBtn.addEventListener("click", function () { triggerInteraction("shake"); });

    renderStatePills();
    renderAvatar();

    return {
      update: function (nextOpts) {
        if (destroyed || !nextOpts) return;
        Object.assign(opts, nextOpts);
        if (nextOpts.state && PREVIEW_STATES.indexOf(nextOpts.state) >= 0) {
          currentState = nextOpts.state;
        }
        if (nextOpts.scale != null) {
          currentScale = clampPreviewScale(nextOpts.scale);
        }
        renderStatePills();
        renderAvatar();
      },
      setState: setState,
      setScale: setScale,
      showError: showError,
      clearError: clearError,
      showQuote: showQuote,
      triggerInteraction: triggerInteraction,
      getState: function () { return currentState; },
      getScale: function () { return currentScale; },
      getParticleCount: function () { return particleSys.count(); },
      destroy: function () {
        destroyed = true;
        stopSpriteLoop();
        stopParticleLoop();
        particleSys.clear();
        if (quoteTimer) {
          clearTimeout(quoteTimer);
          quoteTimer = null;
        }
        if (viewportEl && typeof viewportEl.removeEventListener === "function") {
          viewportEl.removeEventListener("wheel", onViewportWheel);
          viewportEl.removeEventListener("mousemove", onViewportMove);
          viewportEl.removeEventListener("mouseleave", onViewportLeave);
        }
      },
    };
  }

  return {
    PREVIEW_STATES: PREVIEW_STATES,
    SUPPORTED_PREVIEW_EXTS: SUPPORTED_PREVIEW_EXTS,
    MAX_PREVIEW_FILE_BYTES: MAX_PREVIEW_FILE_BYTES,
    MAX_PARTICLES: MAX_PARTICLES,
    PARTICLE_TARGET_FPS: PARTICLE_TARGET_FPS,
    clampPreviewScale: clampPreviewScale,
    computeGazeOffset: computeGazeOffset,
    computeProximityReaction: computeProximityReaction,
    detectShakeGesture: detectShakeGesture,
    computeSpriteFrameIndex: computeSpriteFrameIndex,
    validateClientFile: validateClientFile,
    sanitizeSvgMarkup: sanitizeSvgMarkup,
    createParticleSystem: createParticleSystem,
    mountPreviewStage: mountPreviewStage,
  };
});
