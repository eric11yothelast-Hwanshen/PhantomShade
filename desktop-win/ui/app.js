/* PhantomShade v0.8.0 SPA Main Shell, Router, Theme Engine & I18n Runtime (C4, C7, #02-#15)
 *
 * Exports pure theme contrast calculation & page registry helpers when loaded under Node
 * for automated WCAG contrast (#15) and SPA lifecycle testing (C8).
 */
(function (root, factory) {
  var exported = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }
  if (root) {
    root.PhantomTheme = exported.theme;
    root.PhantomI18n = exported.i18n;
    root.PhantomApp = exported.app;
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  /* ═══════════════════════════════════════════════════════════
   * 1. Pure Theme & WCAG Contrast Engine (#06-#11, #15)
   *    Mirrors PhantomCheck DesktopTheme.kt tokens and math
   * ═══════════════════════════════════════════════════════════ */
  var BG_THEMES = {
    midnight: { dark: ["#0a0e17", "#101726"], light: ["#e8eef7", "#f1f5f9"] },
    aurora: { dark: ["#0b1120", "#1b1535"], light: ["#ece9fb", "#f3f1fc"] },
    obsidian: { dark: ["#08090c", "#13151b"], light: ["#eaecef", "#f4f6f8"] },
    deep_ocean: { dark: ["#071520", "#0e2538"], light: ["#e4eff5", "#eff6fa"] },
  };

  var ACCENT_PRESETS = {
    purple: "#a78bfa",
    blue: "#6ea8fe",
    green: "#34d399",
    orange: "#fb923c",
    pink: "#f472b6",
    cyan: "#22d3ee",
  };

  var DENSITY_PADDING = {
    compact: 10,
    standard: 14,
    comfortable: 18,
  };

  var DENSITY_GAP = {
    compact: 6,
    standard: 10,
    comfortable: 14,
  };

  var BLUR_PX = {
    low: 6,
    medium: 14,
    high: 24,
  };

  function clamp(val, lo, hi) {
    return Math.max(lo, Math.min(hi, val));
  }

  function hexToRgb(hex) {
    var s = String(hex || "").trim().replace(/^#/, "");
    if (s.length === 3) {
      s = s[0] + s[0] + s[1] + s[1] + s[2] + s[2];
    }
    if (!/^[0-9a-fA-F]{6}$/.test(s)) return null;
    return {
      r: parseInt(s.slice(0, 2), 16),
      g: parseInt(s.slice(2, 4), 16),
      b: parseInt(s.slice(4, 6), 16),
      a: 1,
    };
  }

  function rgbToHex(rgb) {
    function byteHex(v) {
      var n = Math.round(clamp(v, 0, 255));
      return n.toString(16).padStart(2, "0");
    }
    return "#" + byteHex(rgb.r) + byteHex(rgb.g) + byteHex(rgb.b);
  }

  function rgbaStr(rgb, alpha) {
    var a = alpha != null ? alpha : (rgb.a != null ? rgb.a : 1);
    return "rgba(" + Math.round(rgb.r) + ", " + Math.round(rgb.g) + ", " + Math.round(rgb.b) + ", " + clamp(a, 0, 1).toFixed(3) + ")";
  }

  function compositeOver(fg, bg) {
    var a = clamp(fg.a != null ? fg.a : 1, 0, 1);
    var inv = 1 - a;
    return {
      r: clamp(fg.r * a + bg.r * inv, 0, 255),
      g: clamp(fg.g * a + bg.g * inv, 0, 255),
      b: clamp(fg.b * a + bg.b * inv, 0, 255),
      a: 1,
    };
  }

  function relativeLuminance(rgb) {
    function chan(c) {
      var s = c / 255.0;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    }
    return 0.2126 * chan(rgb.r) + 0.7152 * chan(rgb.g) + 0.0722 * chan(rgb.b);
  }

  function contrastRatio(fg, bg) {
    var cFg = typeof fg === "string" ? hexToRgb(fg) : fg;
    var cBg = typeof bg === "string" ? hexToRgb(bg) : bg;
    if (!cFg || !cBg) return 1.0;
    var effBg = cBg.a != null && cBg.a < 1 ? compositeOver(cBg, { r: 0, g: 0, b: 0, a: 1 }) : cBg;
    var effFg = cFg.a != null && cFg.a < 1 ? compositeOver(cFg, effBg) : cFg;
    var l1 = relativeLuminance(effFg);
    var l2 = relativeLuminance(effBg);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  function blendColor(a, b, weightA) {
    var wa = clamp(weightA, 0, 1);
    var wb = 1 - wa;
    return {
      r: clamp(a.r * wa + b.r * wb, 0, 255),
      g: clamp(a.g * wa + b.g * wb, 0, 255),
      b: clamp(a.b * wa + b.b * wb, 0, 255),
      a: 1,
    };
  }

  function quantizeRgb(rgb) {
    return {
      r: Math.round(clamp(rgb.r, 0, 255)),
      g: Math.round(clamp(rgb.g, 0, 255)),
      b: Math.round(clamp(rgb.b, 0, 255)),
      a: 1,
    };
  }

  function ensureContrast(colorRgb, bgRgb, minRatio, darken) {
    var initQ = quantizeRgb(colorRgb);
    if (contrastRatio(initQ, bgRgb) >= minRatio) return initQ;
    var target = darken ? { r: 0, g: 0, b: 0, a: 1 } : { r: 255, g: 255, b: 255, a: 1 };
    var lo = 0;
    var hi = 1;
    var best = target;
    for (var i = 0; i < 16; i++) {
      var mid = (lo + hi) * 0.5;
      var cand = quantizeRgb(blendColor(colorRgb, target, 1 - mid));
      if (contrastRatio(cand, bgRgb) >= minRatio) {
        best = cand;
        hi = mid;
      } else {
        lo = mid;
      }
    }
    return best;
  }

  function resolveAccentHex(uiCfg) {
    var c = uiCfg || {};
    var custom = hexToRgb(c.accent);
    if (c.accentPreset && c.accentPreset !== "custom" && ACCENT_PRESETS[c.accentPreset]) {
      return ACCENT_PRESETS[c.accentPreset];
    }
    if (custom) return rgbToHex(custom);
    return ACCENT_PRESETS.purple;
  }

  function computeThemeTokens(uiCfg, systemPrefersDark) {
    var cfg = uiCfg || {};
    var bgPreset = BG_THEMES[cfg.bgTheme] ? cfg.bgTheme : "midnight";
    var modeRaw = String(cfg.theme || "dark").toLowerCase();
    var isLight = modeRaw === "light" || (modeRaw === "system" && systemPrefersDark === false);
    var hc = Boolean(cfg.highContrast);
    var opacity = clamp(Number(cfg.surfaceOpacity != null ? cfg.surfaceOpacity : 0.78), 0.55, 0.96);
    var scrimAlpha = clamp(Number(cfg.scrimAlpha != null ? cfg.scrimAlpha : 0.52), 0.15, 0.85);
    var minTextRatio = hc ? 7.0 : 4.5;

    var pair = BG_THEMES[bgPreset][isLight ? "light" : "dark"];
    var bgTopRgb = hexToRgb(pair[0]);
    var bgBottomRgb = hexToRgb(pair[1]);

    var accentHex = resolveAccentHex(cfg);
    var accentRgb = hexToRgb(accentHex);
    var darkInk = { r: 11, g: 16, b: 32, a: 1 };
    var lightInk = { r: 255, g: 255, b: 255, a: 1 };
    var onAccentRgb = contrastRatio(darkInk, accentRgb) >= contrastRatio(lightInk, accentRgb) ? darkInk : lightInk;

    var surfBase = isLight ? { r: 255, g: 255, b: 255 } : (hc ? { r: 15, g: 22, b: 38 } : { r: 24, g: 32, b: 50 });
    var surfAlpha = hc ? Math.max(opacity, 0.96) : opacity;
    var elevBase = isLight ? { r: 248, g: 250, b: 252 } : (hc ? { r: 24, g: 34, b: 58 } : { r: 32, g: 42, b: 64 });
    var elevAlpha = hc ? 0.98 : Math.min(0.98, opacity + 0.08);
    var sideBase = isLight ? { r: 241, g: 245, b: 249 } : (hc ? { r: 11, g: 15, b: 26 } : { r: 18, g: 24, b: 38 });
    var sideAlpha = hc ? 0.99 : Math.min(0.96, opacity + 0.10);

    var effSurface = quantizeRgb(
      compositeOver({ r: surfBase.r, g: surfBase.g, b: surfBase.b, a: surfAlpha }, bgBottomRgb)
    );

    var rawPrimary = isLight
      ? (hc ? { r: 0, g: 0, b: 0, a: 1 } : { r: 15, g: 23, b: 42, a: 1 })
      : (hc ? { r: 255, g: 255, b: 255, a: 1 } : { r: 235, g: 241, b: 248, a: 1 });
    var rawSecondary = isLight
      ? (hc ? { r: 15, g: 23, b: 42, a: 1 } : { r: 51, g: 65, b: 85, a: 1 })
      : (hc ? { r: 226, g: 232, b: 240, a: 1 } : { r: 196, g: 208, b: 226, a: 1 });
    var rawMuted = isLight
      ? (hc ? { r: 30, g: 41, b: 59, a: 1 } : { r: 71, g: 85, b: 105, a: 1 })
      : (hc ? { r: 203, g: 213, b: 225, a: 1 } : { r: 150, g: 164, b: 188, a: 1 });

    var textPrimary = ensureContrast(rawPrimary, effSurface, minTextRatio, isLight);
    var textSecondary = ensureContrast(rawSecondary, effSurface, minTextRatio, isLight);
    var textMuted = ensureContrast(rawMuted, effSurface, minTextRatio, isLight);

    var initAccentText = isLight
      ? blendColor(accentRgb, { r: 0, g: 0, b: 0, a: 1 }, hc ? 0.45 : 0.65)
      : (hc ? blendColor(accentRgb, { r: 255, g: 255, b: 255, a: 1 }, 0.85) : accentRgb);
    var accentText = ensureContrast(initAccentText, effSurface, minTextRatio, isLight);

    var successRgb = ensureContrast(
      isLight ? { r: 21, g: 128, b: 61, a: 1 } : { r: 74, g: 222, b: 128, a: 1 },
      effSurface,
      minTextRatio,
      isLight
    );
    var warningRgb = ensureContrast(
      isLight ? { r: 161, g: 72, b: 7, a: 1 } : { r: 251, g: 191, b: 36, a: 1 },
      effSurface,
      minTextRatio,
      isLight
    );
    var errorRgb = ensureContrast(
      isLight ? { r: 185, g: 28, b: 28, a: 1 } : { r: 255, g: 123, b: 114, a: 1 },
      effSurface,
      minTextRatio,
      isLight
    );

    var density = DENSITY_PADDING[cfg.density] ? cfg.density : "standard";
    var blur = BLUR_PX[cfg.blurLevel] != null ? cfg.blurLevel : "medium";
    var fontScale = clamp(Number(cfg.fontScale != null ? cfg.fontScale : 1.0), 0.85, 1.30);
    var cornerRadius = Math.round(clamp(Number(cfg.cornerRadius != null ? cfg.cornerRadius : 14), 4, 24));

    return {
      isLight: isLight,
      isHighContrast: hc,
      bgPreset: bgPreset,
      bgTop: pair[0],
      bgBottom: pair[1],
      sidebarBg: rgbaStr(sideBase, sideAlpha),
      surface: rgbaStr(surfBase, surfAlpha),
      effSurfaceHex: rgbToHex(effSurface),
      surfaceElevated: rgbaStr(elevBase, elevAlpha),
      popupBg: isLight ? "rgba(255,255,255,0.98)" : (hc ? "rgba(15,22,38,0.99)" : "rgba(24,32,50,0.96)"),
      border: isLight
        ? ("rgba(15, 23, 42, " + (hc ? "0.60" : "0.14") + ")")
        : ("rgba(255, 255, 255, " + (hc ? "0.55" : "0.11") + ")"),
      textPrimary: rgbToHex(textPrimary),
      textSecondary: rgbToHex(textSecondary),
      textMuted: rgbToHex(textMuted),
      accent: accentHex,
      accentText: rgbToHex(accentText),
      onAccent: rgbToHex(onAccentRgb),
      success: rgbToHex(successRgb),
      warning: rgbToHex(warningRgb),
      error: rgbToHex(errorRgb),
      scrimColor: isLight
        ? ("rgba(226, 232, 240, " + (hc ? Math.max(0.70, scrimAlpha) : scrimAlpha).toFixed(2) + ")")
        : ("rgba(10, 14, 23, " + (hc ? Math.max(0.70, scrimAlpha) : scrimAlpha).toFixed(2) + ")"),
      selectedBg: rgbaStr(accentRgb, hc ? 0.26 : 0.18),
      hoverOverlay: isLight ? "rgba(15, 23, 42, 0.06)" : "rgba(255, 255, 255, 0.07)",
      cardPaddingPx: DENSITY_PADDING[density],
      listGapPx: DENSITY_GAP[density],
      blurPx: BLUR_PX[blur],
      fontScale: fontScale,
      cornerRadiusPx: cornerRadius,
      cardStyle: cfg.cardStyle === "flat" ? "flat" : "glass",
      animMode: cfg.animMode === "power_saver" ? "power_saver" : "balanced",
      pageTransition: cfg.pageTransition || "fade",
    };
  }

  function applyTheme(uiCfg, customBgDataUrl) {
    if (typeof document === "undefined") return null;
    var sysDark = true;
    if (typeof window !== "undefined" && window.matchMedia) {
      sysDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    }
    var tok = computeThemeTokens(uiCfg, sysDark);
    var rootEl = document.documentElement;
    rootEl.setAttribute("data-theme", tok.isLight ? "light" : "dark");
    rootEl.setAttribute("data-bg-theme", tok.bgPreset);
    rootEl.setAttribute("data-high-contrast", tok.isHighContrast ? "true" : "false");
    rootEl.setAttribute("data-card-style", tok.cardStyle);
    rootEl.setAttribute("data-anim-mode", tok.animMode);
    rootEl.setAttribute("data-transition", tok.pageTransition);

    var vars = {
      "--bg-top": tok.bgTop,
      "--bg-bottom": tok.bgBottom,
      "--sidebar-bg": tok.sidebarBg,
      "--surface": tok.surface,
      "--surface-elevated": tok.surfaceElevated,
      "--popup-bg": tok.popupBg,
      "--border": tok.border,
      "--text-primary": tok.textPrimary,
      "--text-secondary": tok.textSecondary,
      "--text-muted": tok.textMuted,
      "--scrim-color": tok.scrimColor,
      "--accent": tok.accent,
      "--accent-text": tok.accentText,
      "--on-accent": tok.onAccent,
      "--success": tok.success,
      "--warning": tok.warning,
      "--error": tok.error,
      "--selected-bg": tok.selectedBg,
      "--hover-overlay": tok.hoverOverlay,
      "--card-padding": tok.cardPaddingPx + "px",
      "--list-gap": tok.listGapPx + "px",
      "--card-radius": tok.cornerRadiusPx + "px",
      "--font-scale": String(tok.fontScale),
      "--glass-blur": tok.blurPx + "px",
    };
    Object.keys(vars).forEach(function (k) {
      rootEl.style.setProperty(k, vars[k]);
    });

    var bgImg = document.getElementById("app-bg-image");
    if (bgImg && customBgDataUrl !== undefined) {
      if (customBgDataUrl) {
        bgImg.src = customBgDataUrl;
        bgImg.classList.add("visible");
      } else {
        bgImg.removeAttribute("src");
        bgImg.classList.remove("visible");
      }
    }
    return tok;
  }

  /* ═══════════════════════════════════════════════════════════
   * 2. Bilingual Runtime I18n (C7 / #13 / #95)
   * ═══════════════════════════════════════════════════════════ */
  var _locale = "zh-TW";
  var _bundle = {};

  function formatTemplate(str, vars) {
    var out = String(str);
    if (!vars) return out;
    Object.keys(vars).forEach(function (k) {
      out = out.replace(new RegExp("\\{" + k + "\\}", "g"), String(vars[k]));
    });
    return out;
  }

  function i18nT(key, fallback, vars) {
    var val = (_bundle && _bundle[key] != null) ? _bundle[key] : (fallback != null ? fallback : key);
    return formatTemplate(val, vars);
  }

  function applyDomTranslations() {
    if (typeof document === "undefined") return;
    document.documentElement.lang = _locale;
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      var key = el.getAttribute("data-i18n");
      if (key && _bundle[key]) {
        el.textContent = _bundle[key];
      }
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      var key = el.getAttribute("data-i18n-placeholder");
      if (key && _bundle[key]) {
        el.setAttribute("placeholder", _bundle[key]);
      }
    });
    document.querySelectorAll("[data-i18n-title]").forEach(function (el) {
      var key = el.getAttribute("data-i18n-title");
      if (key && _bundle[key]) {
        el.setAttribute("title", _bundle[key]);
      }
    });
  }

  var i18nApi = {
    getLocale: function () { return _locale; },
    getBundle: function () { return _bundle; },
    t: i18nT,
    setBundle: function (loc, dict) {
      if (loc) _locale = loc;
      if (dict && typeof dict === "object") _bundle = dict;
      applyDomTranslations();
    },
    apply: function (detail) {
      if (!detail) return;
      if (detail.locale) _locale = detail.locale;
      if (detail.bundle && typeof detail.bundle === "object") _bundle = detail.bundle;
      applyDomTranslations();
      if (appApi && typeof appApi.onLocaleUpdated === "function") {
        appApi.onLocaleUpdated(_locale);
      }
    },
  };

  /* ═══════════════════════════════════════════════════════════
   * 3. SPA Page Registry & Shell Orchestrator (C4, #01-#14)
   * ═══════════════════════════════════════════════════════════ */
  function createPageRegistry() {
    var pages = {};
    return {
      registerPage: function (id, def) {
        var pid = String(id || "").trim();
        if (!pid) throw new Error("page id is required");
        var entry = Object.assign({ id: pid, order: 100, icon: "•" }, def || {});
        pages[pid] = entry;
        return entry;
      },
      getPage: function (id) {
        return pages[String(id || "").trim()] || null;
      },
      listPages: function () {
        return Object.keys(pages)
          .map(function (k) { return pages[k]; })
          .sort(function (a, b) {
            return (a.order - b.order) || a.id.localeCompare(b.id);
          });
      },
    };
  }

  var registry = createPageRegistry();
  var _state = null;
  var _activePageId = null;
  var _activeCleanup = null;
  var _initialized = false;
  var _refreshInFlight = false;

  function bridge() {
    return (typeof window !== "undefined" && window.PhantomBridge) ? window.PhantomBridge : null;
  }

  function renderSidebar() {
    if (typeof document === "undefined") return;
    var nav = document.getElementById("sidebar-nav");
    if (!nav) return;
    var pages = registry.listPages();
    nav.innerHTML = "";
    pages.forEach(function (pg, idx) {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "nav-item" + (pg.id === _activePageId ? " active" : "");
      btn.setAttribute("data-page-id", pg.id);
      var label = pg.titleKey ? i18nT(pg.titleKey, pg.title || pg.id) : (pg.title || pg.id);
      btn.title = label + (idx < 8 ? (" · Ctrl+" + (idx + 1)) : "");

      var ic = document.createElement("span");
      ic.className = "nav-icon";
      ic.textContent = pg.icon || "•";

      var tx = document.createElement("span");
      tx.className = "nav-text";
      tx.textContent = label;

      var sc = document.createElement("span");
      sc.className = "nav-shortcut";
      sc.textContent = idx < 8 ? ("^" + (idx + 1)) : "";

      btn.append(ic, tx, sc);
      btn.addEventListener("click", function () {
        appApi.navigate(pg.id);
      });
      nav.appendChild(btn);
    });
  }

  function applySidebarLayout(uiCfg) {
    if (typeof document === "undefined") return;
    var sidebar = document.getElementById("app-sidebar");
    var collapseBtn = document.getElementById("sidebar-collapse-btn");
    if (!sidebar) return;
    var collapsed = Boolean(uiCfg && uiCfg.sidebarCollapsed);
    var width = clamp(Number((uiCfg && uiCfg.sidebarWidthDp) || 220), 120, 320);
    sidebar.classList.toggle("collapsed", collapsed);
    document.documentElement.style.setProperty("--sidebar-width", width + "px");
    if (collapseBtn) {
      collapseBtn.textContent = collapsed ? "»" : "«";
      collapseBtn.title = collapsed
        ? i18nT("nav.expand", "Expand sidebar (Ctrl+B)")
        : i18nT("nav.collapse", "Collapse sidebar (Ctrl+B)");
    }
  }

  function updateTitlebarChrome() {
    if (typeof document === "undefined" || !_state) return;
    var conn = _state.connection || {};
    var dot = document.getElementById("tb-conn-dot");
    var lbl = document.getElementById("tb-conn-label");
    var devices = Array.isArray(conn.pairedDevices) ? conn.pairedDevices : [];
    var onlineDev = devices.find(function (d) { return d.online; });

    if (dot && lbl) {
      if (!conn.wsEnabled) {
        dot.className = "status-dot offline";
        lbl.textContent = i18nT("titlebar.offline", "Link off");
      } else if ((conn.clientCount || 0) > 0 || onlineDev) {
        dot.className = "status-dot online";
        lbl.textContent = onlineDev ? onlineDev.name : i18nT("titlebar.connected", "Connected");
      } else {
        dot.className = "status-dot waiting";
        lbl.textContent = i18nT("titlebar.waiting", "Waiting for phone");
      }
    }

    var resBtn = document.getElementById("tb-resident-btn");
    var resLbl = document.getElementById("tb-resident-label");
    var resOn = !(_state.pet && _state.pet.residentEnabled === false);
    if (resBtn) resBtn.classList.toggle("active", resOn);
    if (resLbl) {
      resLbl.textContent = resOn
        ? i18nT("titlebar.resident_on", "Pet Resident: ON")
        : i18nT("titlebar.resident_off", "Pet Resident: OFF");
    }

    var verEl = document.getElementById("sidebar-ver");
    if (verEl && _state.version) verEl.textContent = "v" + _state.version;

    var rootEl = document.getElementById("app-root");
    if (rootEl) rootEl.classList.toggle("is-maximized", Boolean(_state.maximized));

    var maxBtn = document.getElementById("tb-max");
    if (maxBtn) {
      maxBtn.textContent = _state.maximized ? "❐" : "□";
      maxBtn.title = _state.maximized
        ? i18nT("titlebar.restore", "Restore")
        : i18nT("titlebar.maximize", "Maximize");
    }
  }

  var _pendingPageParams = {};

  function parseHashRoute(rawInput) {
    var src = rawInput != null
      ? String(rawInput)
      : (typeof location !== "undefined" ? String(location.hash || "") : "");
    var cleaned = src.replace(/^#?\/?/, "").trim();
    if (!cleaned) return { pageId: "", params: {}, hasParams: false };
    var qIdx = cleaned.indexOf("?");
    var pageId = (qIdx >= 0 ? cleaned.slice(0, qIdx) : cleaned).trim();
    var qsStr = qIdx >= 0 ? cleaned.slice(qIdx + 1) : "";
    var params = {};
    if (qsStr) {
      qsStr.split("&").forEach(function (pair) {
        if (!pair) return;
        var eq = pair.indexOf("=");
        var k = eq >= 0 ? pair.slice(0, eq) : pair;
        var v = eq >= 0 ? pair.slice(eq + 1) : "";
        try { k = decodeURIComponent(k.replace(/\+/g, " ")); } catch (_) {}
        try { v = decodeURIComponent(v.replace(/\+/g, " ")); } catch (_) {}
        if (k) params[k] = v;
      });
    }
    return { pageId: pageId, params: params, hasParams: Object.keys(params).length > 0 };
  }

  function encodeHashQuery(params) {
    if (!params || typeof params !== "object") return "";
    var parts = [];
    Object.keys(params).forEach(function (k) {
      var val = params[k];
      if (val != null && val !== "") {
        parts.push(encodeURIComponent(k) + "=" + encodeURIComponent(String(val)));
      }
    });
    return parts.join("&");
  }

  function consumePageParams(pageId) {
    var pid = String(pageId || _activePageId || "").trim();
    if (!pid || !Object.prototype.hasOwnProperty.call(_pendingPageParams, pid)) return null;
    var out = _pendingPageParams[pid];
    delete _pendingPageParams[pid];
    return out;
  }

  function parseHashPageId() {
    return parseHashRoute().pageId;
  }

  function makePageContext() {
    var b = bridge();
    return {
      getState: function () { return _state; },
      refreshState: function () { return appApi.refreshShellState(); },
      t: i18nT,
      safeCall: b ? b.safeBridgeCall : null,
      safeJson: b ? b.safeBridgeJson : null,
      toast: b ? b.showToast : function () {},
      renderSkeleton: b ? b.renderSkeleton : function () {},
      renderError: b ? b.renderErrorCard : function () {},
      navigate: function (id, opts) { return appApi.navigate(id, opts); },
      consumePageParams: function (id) { return consumePageParams(id || _activePageId); },
      applyTheme: applyTheme,
    };
  }

  function renderCurrentPage(skipScroll) {
    if (typeof document === "undefined") return;
    var stage = document.getElementById("page-stage");
    if (!stage) return;
    var pg = registry.getPage(_activePageId) || registry.listPages()[0];
    if (!pg) return;
    _activePageId = pg.id;

    if (typeof _activeCleanup === "function") {
      try { _activeCleanup(); } catch (_) {}
      _activeCleanup = null;
    }

    var ctx = makePageContext();
    stage.classList.remove("page-enter");
    void stage.offsetWidth;
    stage.classList.add("page-enter");

    try {
      var html = typeof pg.render === "function" ? pg.render(ctx) : "";
      if (typeof html === "string") {
        stage.innerHTML = html;
      } else {
        stage.innerHTML = "";
      }
      if (typeof pg.mount === "function") {
        var cleanup = pg.mount(stage, ctx);
        if (typeof cleanup === "function") _activeCleanup = cleanup;
      }
    } catch (err) {
      var b = bridge();
      if (b) {
        b.logFrontError("page:" + pg.id, err.message || String(err), err.stack || "");
        b.renderErrorCard(stage, err.message || String(err), function () {
          renderCurrentPage(true);
        });
      }
    }

    renderSidebar();
    if (!skipScroll) {
      var vp = document.getElementById("main-viewport");
      if (vp) vp.scrollTop = 0;
    }
  }

  function registerPlaceholderPages() {
    // Notifications & Audit (Wave 2 Shell 5)
    registry.registerPage("notifications", {
      order: 50,
      icon: "🔔",
      titleKey: "nav.notifications",
      title: "Notifications & Audit",
      render: function (ctx) {
        var st = ctx.getState();
        var dnd = st && st.stats && st.stats.dnd;
        return (
          '<div class="page-header">' +
          '  <div><h1 class="page-title">' + i18nT("notif.page_title", "Notifications & Audit") + '</h1>' +
          '  <p class="page-subtitle">' + i18nT("notif.page_subtitle", "") + '</p></div>' +
          '  <div class="ctrl">' +
          '    <button id="ph-notif-dnd" class="btn ' + (dnd ? "primary" : "") + '">' + i18nT("notif.dnd_toggle", "Do Not Disturb") + ': ' + (dnd ? "ON" : "OFF") + '</button>' +
          '    <button id="ph-notif-test" class="btn">' + i18nT("notif.send_test", "Send Test Bubble") + '</button>' +
          '    <button id="ph-notif-export" class="btn">' + i18nT("notif.export_json", "Export History JSON") + '</button>' +
          '  </div>' +
          '</div>' +
          '<div class="card"><div class="muted">' + i18nT("common.wave2_wip", "Under construction") + '</div></div>' +
          '<div class="card"><h3>' + i18nT("notif.recent_title", "Recent Notifications") + '</h3><div id="ph-notif-list"><div class="muted">' + i18nT("common.loading", "Loading…") + '</div></div></div>'
        );
      },
      mount: function (rootEl, ctx) {
        var listEl = rootEl.querySelector("#ph-notif-list");
        if (ctx.renderSkeleton) ctx.renderSkeleton(listEl, 2);
        ctx.safeJson("get_history", "", "", 30).then(function (rows) {
          if (!listEl) return;
          if (!rows || !rows.length) {
            listEl.innerHTML = '<div class="muted">' + i18nT("common.empty", "No items yet") + '</div>';
            return;
          }
          listEl.innerHTML = "";
          rows.slice().reverse().forEach(function (it) {
            var row = document.createElement("div");
            row.className = "row";
            var txt = document.createElement("span");
            txt.textContent = "[" + (it.source || "system") + "] " + (it.text || "");
            var tm = document.createElement("span");
            tm.className = "muted mono";
            tm.textContent = new Date(it.ts || 0).toLocaleTimeString();
            row.append(txt, tm);
            listEl.appendChild(row);
          });
        }).catch(function (err) {
          ctx.renderError(listEl, err.message, function () { renderCurrentPage(true); });
        });

        var btnDnd = rootEl.querySelector("#ph-notif-dnd");
        if (btnDnd) btnDnd.addEventListener("click", async function () {
          var cur = Boolean(ctx.getState() && ctx.getState().stats && ctx.getState().stats.dnd);
          await ctx.safeCall("set_setting", "dnd", !cur);
          await ctx.refreshState();
          renderCurrentPage(true);
        });
        var btnTest = rootEl.querySelector("#ph-notif-test");
        if (btnTest) btnTest.addEventListener("click", function () {
          ctx.safeCall("run_command", "test bubble");
        });
        var btnExp = rootEl.querySelector("#ph-notif-export");
        if (btnExp) btnExp.addEventListener("click", async function () {
          var p = await ctx.safeCall("export_history");
          if (p) ctx.toast(i18nT("common.copied", "Exported") + ": " + p, "success");
        });
      },
    });

    // Tools & Hooks (Wave 2 Shell 5)
    registry.registerPage("tools-hooks", {
      order: 60,
      icon: "🧩",
      titleKey: "nav.tools_hooks",
      title: "Tools & Hooks",
      render: function () {
        return (
          '<div class="page-header">' +
          '  <div><h1 class="page-title">' + i18nT("tools.page_title", "Tools & Hooks") + '</h1>' +
          '  <p class="page-subtitle">' + i18nT("tools.page_subtitle", "") + '</p></div>' +
          '  <button id="ph-hook-test" class="btn primary">' + i18nT("tools.test_hook", "Send Simulated Coding/Error") + '</button>' +
          '</div>' +
          '<div class="card"><div class="muted">' + i18nT("common.wave2_wip", "Under construction") + '</div></div>' +
          '<div class="grid-2">' +
          '  <div class="card"><h3>' + i18nT("tools.ext_title", "Registered Extensions") + '</h3><div id="ph-ext-list"></div></div>' +
          '  <div class="card"><h3>' + i18nT("tools.hooks_title", "AI Agent Hooks") + '</h3><div id="ph-hooks-list"></div></div>' +
          '</div>'
        );
      },
      mount: function (rootEl, ctx) {
        var extBox = rootEl.querySelector("#ph-ext-list");
        var st = ctx.getState();
        var exts = (st && st.extWindows) || [];
        if (extBox) {
          extBox.innerHTML = "";
          if (!exts.length) {
            extBox.innerHTML = '<div class="muted">' + i18nT("common.empty", "No items yet") + '</div>';
          } else {
            exts.forEach(function (ew) {
              var row = document.createElement("div");
              row.className = "row";
              var lbl = document.createElement("strong");
              lbl.textContent = ew.title || ew.id;
              var btn = document.createElement("button");
              btn.className = "btn sm";
              btn.textContent = i18nT("tools.open_page", "Open");
              btn.addEventListener("click", function () {
                ctx.safeCall("open_ext_window", ew.id);
              });
              row.append(lbl, btn);
              extBox.appendChild(row);
            });
          }
        }

        var hooksBox = rootEl.querySelector("#ph-hooks-list");
        if (hooksBox) {
          ctx.renderSkeleton(hooksBox, 2);
          ctx.safeJson("detect_agent_configs").then(function (agents) {
            hooksBox.innerHTML = "";
            if (!agents || !agents.length) {
              hooksBox.innerHTML = '<div class="muted">' + i18nT("common.empty", "No items yet") + '</div>';
              return;
            }
            agents.forEach(function (ag) {
              var row = document.createElement("div");
              row.className = "row";
              var lbl = document.createElement("span");
              lbl.textContent = ag.name + (ag.hookInstalled ? " ✅" : (ag.detected ? " 📁" : " ⚪"));
              var pathEl = document.createElement("span");
              pathEl.className = "muted mono";
              pathEl.textContent = ag.configFile || "";
              row.append(lbl, pathEl);
              hooksBox.appendChild(row);
            });
          }).catch(function (err) {
            ctx.renderError(hooksBox, err.message, function () { renderCurrentPage(true); });
          });
        }

        var testBtn = rootEl.querySelector("#ph-hook-test");
        if (testBtn) testBtn.addEventListener("click", async function () {
          await ctx.safeJson("test_agent_hook");
          ctx.toast(i18nT("common.success", "Done"), "success");
        });
      },
    });

    // Diagnostics (Wave 2 Shell 5)
    registry.registerPage("diagnostics", {
      order: 70,
      icon: "🩺",
      titleKey: "nav.diagnostics",
      title: "Diagnostics",
      render: function () {
        return (
          '<div class="page-header">' +
          '  <div><h1 class="page-title">' + i18nT("diag.page_title", "Diagnostics") + '</h1>' +
          '  <p class="page-subtitle">' + i18nT("diag.page_subtitle", "") + '</p></div>' +
          '  <div class="ctrl">' +
          '    <button id="ph-diag-copy" class="btn">' + i18nT("diag.copy_bundle", "Copy Diagnostics Text") + '</button>' +
          '    <button id="ph-diag-zip" class="btn primary">' + i18nT("diag.export_archive", "Export Redacted ZIP") + '</button>' +
          '    <button id="ph-diag-upd" class="btn">' + i18nT("diag.check_updates", "Check for Updates") + '</button>' +
          '  </div>' +
          '</div>' +
          '<div class="card"><div class="muted">' + i18nT("diag.wip_banner", "") + '</div></div>' +
          '<div class="card"><h3>' + i18nT("diag.snapshot_title", "Runtime Snapshot") + '</h3><div id="ph-diag-grid"></div></div>'
        );
      },
      mount: function (rootEl, ctx) {
        var grid = rootEl.querySelector("#ph-diag-grid");
        ctx.renderSkeleton(grid, 2);
        ctx.safeJson("get_diagnostics_json").then(function (d) {
          if (!grid || !d) return;
          grid.innerHTML = "";
          Object.keys(d).forEach(function (k) {
            var row = document.createElement("div");
            row.className = "row";
            var ke = document.createElement("span");
            ke.className = "muted";
            ke.textContent = k;
            var ve = document.createElement("code");
            ve.textContent = String(d[k]);
            row.append(ke, ve);
            grid.appendChild(row);
          });
        }).catch(function (err) {
          ctx.renderError(grid, err.message, function () { renderCurrentPage(true); });
        });

        var copyBtn = rootEl.querySelector("#ph-diag-copy");
        if (copyBtn) copyBtn.addEventListener("click", async function () {
          var ok = await ctx.safeCall("copy_diagnostics");
          if (ok) ctx.toast(i18nT("common.copied", "Copied"), "success");
        });
        var zipBtn = rootEl.querySelector("#ph-diag-zip");
        if (zipBtn) zipBtn.addEventListener("click", async function () {
          var p = await ctx.safeCall("export_diagnostics_zip");
          if (p) ctx.toast(p, "success");
        });
        var updBtn = rootEl.querySelector("#ph-diag-upd");
        if (updBtn) updBtn.addEventListener("click", async function () {
          var res = await ctx.safeJson("check_update_sync");
          if (res && !res.failed) {
            ctx.toast((res.isNewer ? "🎉 " + res.latest : "✅ v" + res.latest), "success");
          }
        });
      },
    });
  }

  function wireShellControls() {
    if (typeof document === "undefined") return;
    var b = bridge();

    // 6px borderless edge resize (#02)
    document.querySelectorAll(".resize-edge[data-resize-edge]").forEach(function (el) {
      el.addEventListener("mousedown", function (ev) {
        if (ev.button !== 0) return;
        var edge = el.getAttribute("data-resize-edge");
        if (b && edge) b.safeBridgeCallWithOptions("window_start_resize", [edge], { silent: true, retries: 1 }).catch(function () {});
      });
    });

    // Titlebar buttons
    var connPill = document.getElementById("tb-conn-pill");
    if (connPill) connPill.addEventListener("click", function () { appApi.navigate("link"); });

    var searchPill = document.getElementById("tb-search-pill");
    if (searchPill) searchPill.addEventListener("click", function () {
      if (b) b.safeBridgeCall("open_palette").catch(function () {});
    });

    var resBtn = document.getElementById("tb-resident-btn");
    if (resBtn) resBtn.addEventListener("click", async function () {
      if (!b) return;
      await b.safeBridgeJson("toggle_pet_resident");
      await appApi.refreshShellState();
    });

    var langBtn = document.getElementById("tb-lang-btn");
    if (langBtn) langBtn.addEventListener("click", async function () {
      if (!b) return;
      var next = _locale === "zh-TW" ? "en" : "zh-TW";
      await b.safeBridgeCall("set_setting", "locale", next);
      await appApi.refreshShellState();
    });

    var themeBtn = document.getElementById("tb-theme-btn");
    if (themeBtn) themeBtn.addEventListener("click", async function () {
      if (!b) return;
      var curTheme = (_state && _state.config && _state.config.ui && _state.config.ui.theme) || "dark";
      var nextTheme = curTheme === "light" ? "dark" : "light";
      await b.safeBridgeCall("set_setting", "theme", nextTheme);
      await appApi.refreshShellState();
    });

    var minBtn = document.getElementById("tb-min");
    if (minBtn) minBtn.addEventListener("click", function () { if (b) b.safeBridgeCall("window_minimize"); });
    var maxBtn = document.getElementById("tb-max");
    if (maxBtn) maxBtn.addEventListener("click", async function () {
      if (!b) return;
      var maxState = await b.safeBridgeCall("window_toggle_maximize");
      if (_state) _state.maximized = Boolean(maxState);
      updateTitlebarChrome();
    });
    var closeBtn = document.getElementById("tb-close");
    if (closeBtn) closeBtn.addEventListener("click", function () { if (b) b.safeBridgeCall("window_close"); });

    // Sidebar collapse toggle
    var colBtn = document.getElementById("sidebar-collapse-btn");
    if (colBtn) colBtn.addEventListener("click", function () { appApi.toggleSidebar(); });

    // Sidebar drag resizer (120-320dp, #03)
    var resizer = document.getElementById("sidebar-resizer");
    var sidebar = document.getElementById("app-sidebar");
    if (resizer && sidebar) {
      var dragging = false;
      resizer.addEventListener("mousedown", function (ev) {
        if (ev.button !== 0 || sidebar.classList.contains("collapsed")) return;
        dragging = true;
        resizer.classList.add("dragging");
        ev.preventDefault();
      });
      window.addEventListener("mousemove", function (ev) {
        if (!dragging) return;
        var w = Math.round(clamp(ev.clientX, 120, 320));
        document.documentElement.style.setProperty("--sidebar-width", w + "px");
        if (_state && _state.config && _state.config.ui) _state.config.ui.sidebarWidthDp = w;
      });
      window.addEventListener("mouseup", function () {
        if (!dragging) return;
        dragging = false;
        resizer.classList.remove("dragging");
        var w = _state && _state.config && _state.config.ui ? _state.config.ui.sidebarWidthDp : 220;
        if (b) b.safeBridgeCallWithOptions("set_setting", ["ui.sidebarWidthDp", w], { silent: true }).catch(function () {});
      });
    }

    // Keyboard shortcuts (#14): Ctrl+K, Ctrl+B, Ctrl+1..8, Ctrl+,, Ctrl+R
    document.addEventListener("keydown", function (ev) {
      var mod = ev.ctrlKey || ev.metaKey;
      if (!mod) return;
      var k = String(ev.key || "").toLowerCase();
      if (k === "k") {
        ev.preventDefault();
        if (b) b.safeBridgeCall("open_palette");
      } else if (k === "b") {
        ev.preventDefault();
        appApi.toggleSidebar();
      } else if (k === ",") {
        ev.preventDefault();
        appApi.navigate("settings");
      } else if (k === "r") {
        ev.preventDefault();
        appApi.refreshShellState().then(function () { renderCurrentPage(true); });
      } else if (/^[1-8]$/.test(k)) {
        ev.preventDefault();
        var list = registry.listPages();
        var idx = parseInt(k, 10) - 1;
        if (list[idx]) appApi.navigate(list[idx].id);
      }
    });

    window.addEventListener("hashchange", function () {
      var parsed = parseHashRoute();
      if (parsed.pageId && registry.getPage(parsed.pageId) && (parsed.pageId !== _activePageId || parsed.hasParams)) {
        appApi.navigate(parsed.pageId, { skipHash: true, params: parsed.hasParams ? parsed.params : null });
      }
    });

    window.addEventListener("i18n.changed", function (ev) {
      if (ev && ev.detail) i18nApi.apply(ev.detail);
    });
  }

  var appApi = {
    registerPage: function (id, def) {
      var entry = registry.registerPage(id, def);
      if (_initialized) renderSidebar();
      return entry;
    },
    listPages: function () { return registry.listPages(); },
    getActivePageId: function () { return _activePageId; },
    consumePageParams: function (id) { return consumePageParams(id || _activePageId); },
    parseHashRoute: parseHashRoute,
    getState: function () { return _state; },
    navigate: function (id, opts) {
      var parsed = parseHashRoute(id);
      var target = parsed.pageId;
      var pg = registry.getPage(target) || registry.listPages()[0];
      if (!pg) return false;
      var mergedParams = Object.assign({}, parsed.params || {}, (opts && opts.params) || {});
      var hasParams = Object.keys(mergedParams).length > 0;
      if (hasParams) {
        _pendingPageParams[pg.id] = mergedParams;
      }
      var qsSuffix = hasParams ? ("?" + encodeHashQuery(mergedParams)) : "";
      var nextHash = "#/" + pg.id + qsSuffix;
      var samePage = _activePageId === pg.id;
      if (samePage && hasParams && !(opts && opts.forceRerender) && _initialized) {
        if (!(opts && opts.skipHash) && typeof location !== "undefined" && location.hash !== nextHash) {
          location.hash = nextHash;
        }
        if (typeof window !== "undefined" && typeof CustomEvent === "function") {
          window.dispatchEvent(new CustomEvent("page.params", { detail: { pageId: pg.id, params: mergedParams } }));
        }
        return true;
      }
      _activePageId = pg.id;
      if (!(opts && opts.skipHash) && typeof location !== "undefined") {
        if (location.hash !== nextHash) location.hash = nextHash;
      }
      renderCurrentPage(false);
      var b = bridge();
      if (b && _state) {
        b.safeBridgeCallWithOptions("set_setting", ["ui.lastTab", pg.id], { silent: true, retries: 1 }).catch(function () {});
      }
      return true;
    },
    toggleSidebar: async function () {
      var uiCfgObj = (_state && _state.config && _state.config.ui) || {};
      var next = !Boolean(uiCfgObj.sidebarCollapsed);
      uiCfgObj.sidebarCollapsed = next;
      applySidebarLayout(uiCfgObj);
      var b = bridge();
      if (b) {
        await b.safeBridgeCallWithOptions("set_setting", ["ui.sidebarCollapsed", next], { silent: true }).catch(function () {});
      }
    },
    onLocaleUpdated: function () {
      renderSidebar();
      updateTitlebarChrome();
      renderCurrentPage(true);
    },
    rerenderCurrent: function () {
      renderCurrentPage(true);
    },
    refreshShellState: async function () {
      var b = bridge();
      if (!b || _refreshInFlight) return _state;
      _refreshInFlight = true;
      try {
        var snap = await b.safeBridgeJson("get_shell_state");
        if (snap) {
          _state = snap;
          if (snap.i18nBundle) {
            i18nApi.setBundle(snap.locale || _locale, snap.i18nBundle);
          }
          var uiCfg = (snap.config && snap.config.ui) || {};
          applyTheme(uiCfg, snap.customBgDataUrl || "");
          applySidebarLayout(uiCfg);
          updateTitlebarChrome();
        }
        return _state;
      } finally {
        _refreshInFlight = false;
      }
    },
    boot: async function () {
      if (_initialized) return;
      _initialized = true;
      registerPlaceholderPages();
      wireShellControls();

      var stage = document.getElementById("page-stage");
      var b = bridge();
      var initialRoute = parseHashRoute();
      var hashId = initialRoute.pageId;

      // Render skeleton immediately before waiting on pywebview bridge (C2 anti-blank guarantee)
      if (stage && b) b.renderSkeleton(stage, 3);
      renderSidebar();

      try {
        await appApi.refreshShellState();
        var uiCfg = (_state && _state.config && _state.config.ui) || {};
        var initialTab = hashId || uiCfg.startupTab || "home";
        var targetPage = registry.getPage(initialTab) ? initialTab : "home";
        appApi.navigate(targetPage, {
          skipHash: initialRoute.hasParams && targetPage === hashId,
          params: (initialRoute.hasParams && targetPage === hashId) ? initialRoute.params : null,
        });
      } catch (err) {
        if (stage && b) {
          b.renderErrorCard(stage, err.message || String(err), function () {
            _initialized = false;
            appApi.boot();
          });
        }
      }
    },
  };

  if (typeof window !== "undefined" && typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () { appApi.boot(); });
    } else {
      setTimeout(function () { appApi.boot(); }, 0);
    }
  }

  return {
    theme: {
      BG_THEMES: BG_THEMES,
      ACCENT_PRESETS: ACCENT_PRESETS,
      hexToRgb: hexToRgb,
      compositeOver: compositeOver,
      relativeLuminance: relativeLuminance,
      contrastRatio: contrastRatio,
      computeThemeTokens: computeThemeTokens,
      applyTheme: applyTheme,
    },
    i18n: i18nApi,
    app: appApi,
    createPageRegistry: createPageRegistry,
  };
});
