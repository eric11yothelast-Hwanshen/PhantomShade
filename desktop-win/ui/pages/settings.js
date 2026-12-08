/* PhantomShade v0.8.0 — Settings Center Page (#06–#14, #15) */
(function (root, factory) {
  var pageDef = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = pageDef;
  }
  if (root && root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
    root.PhantomApp.registerPage("settings", pageDef);
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  var ACCENT_SWATCHES = [
    ["purple", "#a78bfa", "settings.accent_purple"],
    ["blue", "#6ea8fe", "settings.accent_blue"],
    ["green", "#34d399", "settings.accent_green"],
    ["orange", "#fb923c", "settings.accent_orange"],
    ["pink", "#f472b6", "settings.accent_pink"],
    ["cyan", "#22d3ee", "settings.accent_cyan"],
  ];

  var BG_PRESETS = [
    ["midnight", "settings.bg_midnight"],
    ["aurora", "settings.bg_aurora"],
    ["obsidian", "settings.bg_obsidian"],
    ["deep_ocean", "settings.bg_deep_ocean"],
  ];

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var st = ctx && typeof ctx.getState === "function" ? ctx.getState() : null;
    if (!st) {
      return (
        '<div class="page-header"><div><h1 class="page-title">' + esc(t("settings.title", "Settings Center")) + '</h1></div></div>' +
        '<div class="skeleton-wrap"><div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div></div></div>'
      );
    }

    var cfg = st.config || {};
    var ui = cfg.ui || {};
    var pet = cfg.pet || {};
    var hk = cfg.hotkey || {};
    var loc = st.locale || ui.locale || "zh-TW";
    var presets = Array.isArray(st.hotkeyPresets) && st.hotkeyPresets.length
      ? st.hotkeyPresets
      : [
          { id: "ctrl_k", modifiers: ["ctrl"], vk: 0x4b, label: "Ctrl+K" },
          { id: "alt_space", modifiers: ["alt"], vk: 0x20, label: "Alt+Space" },
          { id: "ctrl_shift_k", modifiers: ["ctrl", "shift"], vk: 0x4b, label: "Ctrl+Shift+K" },
          { id: "ctrl_alt_p", modifiers: ["ctrl", "alt"], vk: 0x50, label: "Ctrl+Alt+P" },
        ];

    var pages = root.PhantomApp && typeof root.PhantomApp.listPages === "function"
      ? root.PhantomApp.listPages()
      : [
          { id: "home", titleKey: "nav.home" },
          { id: "pet-skins", titleKey: "nav.pet_skins" },
          { id: "voice-macros", titleKey: "nav.voice_macros" },
          { id: "link", titleKey: "nav.link" },
          { id: "notifications", titleKey: "nav.notifications" },
          { id: "tools-hooks", titleKey: "nav.tools_hooks" },
          { id: "diagnostics", titleKey: "nav.diagnostics" },
          { id: "settings", titleKey: "nav.settings" },
        ];

    var bgBtnsHtml = BG_PRESETS.map(function (p) {
      var active = (ui.bgTheme || "midnight") === p[0] ? " active" : "";
      return '<button type="button" class="btn sm opt set-bg-btn' + active + '" data-bg="' + esc(p[0]) + '">' + esc(t(p[1], p[0])) + "</button>";
    }).join("");

    var swatchHtml = ACCENT_SWATCHES.map(function (s) {
      var active = (ui.accentPreset || "purple") === s[0] ? " active" : "";
      return (
        '<button type="button" class="swatch-btn' + active + '" data-preset="' + esc(s[0]) + '" data-hex="' + esc(s[1]) + '">' +
        '  <span class="swatch-dot" style="background:' + esc(s[1]) + '"></span>' +
        "  <span>" + esc(t(s[2], s[0])) + "</span>" +
        "</button>"
      );
    }).join("");

    var tabOptionsHtml = pages.map(function (pg) {
      var sel = (ui.startupTab || "home") === pg.id ? " selected" : "";
      var label = pg.titleKey ? t(pg.titleKey, pg.title || pg.id) : (pg.title || pg.id);
      return '<option value="' + esc(pg.id) + '"' + sel + ">" + esc(label) + "</option>";
    }).join("");

    var curHkLabel = hk.label || "Ctrl+K";
    var hkOptionsHtml = presets.map(function (p) {
      var sel = p.label === curHkLabel ? " selected" : "";
      return '<option value="' + esc(p.id) + '"' + sel + ">" + esc(p.label) + "</option>";
    }).join("");

    var bgFileName = ui.customBgPath ? String(ui.customBgPath).split(/[\\/]/).pop() : t("settings.custom_bg_none", "Using preset gradient");

    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("settings.title", "Settings Center")) + "</h1>" +
      '  <p class="page-subtitle">' + esc(t("settings.subtitle", "")) + "</p></div>" +
      "</div>" +
      '<div class="grid-2">' +
      // #06 Theme & Background + #15 High Contrast
      '  <section class="card">' +
      '    <h3>' + esc(t("settings.sec.theme", "Background & Theme")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="set-theme">' + esc(t("settings.theme_mode", "Color Mode")) + "</label></div>" +
      '      <select id="set-theme">' +
      '        <option value="dark"' + ((ui.theme || "dark") === "dark" ? " selected" : "") + ">" + esc(t("settings.theme_dark", "Dark")) + "</option>" +
      '        <option value="light"' + (ui.theme === "light" ? " selected" : "") + ">" + esc(t("settings.theme_light", "Light")) + "</option>" +
      '        <option value="system"' + (ui.theme === "system" ? " selected" : "") + ">" + esc(t("settings.theme_system", "System")) + "</option>" +
      "      </select></div>" +
      '    <div class="row"><div class="row-label"><span>' + esc(t("settings.bg_preset", "Background Preset")) + "</span></div>" +
      '      <div class="ctrl">' + bgBtnsHtml + "</div></div>" +
      '    <div class="row"><div class="row-label"><label for="set-hc">' + esc(t("settings.high_contrast", "High-Contrast Text (WCAG AAA)")) + "</label></div>" +
      '      <input id="set-hc" type="checkbox"' + (ui.highContrast ? " checked" : "") + " /></div>" +
      "  </section>" +
      // #07 Custom Wallpaper & Glass Scrim
      '  <section class="card">' +
      '    <h3>' + esc(t("settings.sec.custom_bg", "Custom Background & Glass")) + "</h3>" +
      '    <div class="row"><div class="row-label"><span>' + esc(t("settings.custom_bg_image", "Custom Wallpaper")) + "</span>" +
      '      <span id="set-bg-name" class="muted mono">' + esc(bgFileName) + "</span></div>" +
      '      <div class="ctrl">' +
      '        <button id="set-bg-pick" type="button" class="btn sm primary">' + esc(t("settings.custom_bg_pick", "Choose Image…")) + "</button>" +
      '        <button id="set-bg-clear" type="button" class="btn sm">' + esc(t("settings.custom_bg_clear", "Remove Wallpaper")) + "</button>" +
      "      </div></div>" +
      '    <div class="row"><div class="row-label"><label for="set-op">' + esc(t("settings.surface_opacity", "Card Opacity")) + "</label></div>" +
      '      <div class="ctrl"><input id="set-op" type="range" min="0.55" max="0.96" step="0.01" value="' + esc(ui.surfaceOpacity != null ? ui.surfaceOpacity : 0.78) + '" /><span id="set-op-val" class="mono">' + Math.round((ui.surfaceOpacity != null ? ui.surfaceOpacity : 0.78) * 100) + "%</span></div></div>" +
      '    <div class="row"><div class="row-label"><label for="set-scrim">' + esc(t("settings.scrim_alpha", "Scrim Darkness")) + "</label></div>" +
      '      <div class="ctrl"><input id="set-scrim" type="range" min="0.15" max="0.85" step="0.01" value="' + esc(ui.scrimAlpha != null ? ui.scrimAlpha : 0.52) + '" /><span id="set-scrim-val" class="mono">' + Math.round((ui.scrimAlpha != null ? ui.scrimAlpha : 0.52) * 100) + "%</span></div></div>" +
      '    <div class="row"><div class="row-label"><label for="set-blur">' + esc(t("settings.blur_level", "Backdrop Blur")) + "</label></div>" +
      '      <select id="set-blur">' +
      '        <option value="low"' + (ui.blurLevel === "low" ? " selected" : "") + ">" + esc(t("settings.blur_low", "Low")) + "</option>" +
      '        <option value="medium"' + ((ui.blurLevel || "medium") === "medium" ? " selected" : "") + ">" + esc(t("settings.blur_medium", "Medium")) + "</option>" +
      '        <option value="high"' + (ui.blurLevel === "high" ? " selected" : "") + ">" + esc(t("settings.blur_high", "High")) + "</option>" +
      "      </select></div>" +
      "  </section>" +
      // #08 Accent Color
      '  <section class="card">' +
      '    <h3>' + esc(t("settings.sec.accent", "Accent Color")) + "</h3>" +
      '    <div class="row"><div class="row-label"><span>' + esc(t("settings.accent_preset", "Preset Palette")) + "</span></div>" +
      '      <div class="swatch-grid">' + swatchHtml + "</div></div>" +
      '    <div class="row"><div class="row-label"><label for="set-accent-hex">' + esc(t("settings.accent_hex", "Custom HEX")) + "</label></div>" +
      '      <div class="ctrl"><input id="set-accent-color" type="color" value="' + esc(ui.accent || "#a78bfa") + '" />' +
      '      <input id="set-accent-hex" type="text" class="mono" value="' + esc(ui.accent || "#a78bfa") + '" style="width:100px" /></div></div>' +
      "  </section>" +
      // #09 Density, Font Scale & Cards
      '  <section class="card">' +
      '    <h3>' + esc(t("settings.sec.layout", "Density, Scale & Cards")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="set-density">' + esc(t("settings.density", "UI Density")) + "</label></div>" +
      '      <select id="set-density">' +
      '        <option value="compact"' + (ui.density === "compact" ? " selected" : "") + ">" + esc(t("settings.density_compact", "Compact (10px)")) + "</option>" +
      '        <option value="standard"' + ((ui.density || "standard") === "standard" ? " selected" : "") + ">" + esc(t("settings.density_standard", "Standard (14px)")) + "</option>" +
      '        <option value="comfortable"' + (ui.density === "comfortable" ? " selected" : "") + ">" + esc(t("settings.density_comfortable", "Comfortable (18px)")) + "</option>" +
      "      </select></div>" +
      '    <div class="row"><div class="row-label"><label for="set-font-scale">' + esc(t("settings.font_scale", "Global Font Scale")) + "</label></div>" +
      '      <div class="ctrl"><input id="set-font-scale" type="range" min="0.85" max="1.30" step="0.05" value="' + esc(ui.fontScale != null ? ui.fontScale : 1.0) + '" /><span id="set-font-scale-val" class="mono">' + Math.round((ui.fontScale != null ? ui.fontScale : 1.0) * 100) + "%</span></div></div>" +
      '    <div class="row"><div class="row-label"><label for="set-bubble-scale">' + esc(t("settings.bubble_font_scale", "Bubble Font Scale")) + "</label></div>" +
      '      <div class="ctrl"><input id="set-bubble-scale" type="range" min="0.85" max="1.30" step="0.05" value="' + esc(ui.bubbleFontScale != null ? ui.bubbleFontScale : 1.0) + '" /><span id="set-bubble-scale-val" class="mono">' + Math.round((ui.bubbleFontScale != null ? ui.bubbleFontScale : 1.0) * 100) + "%</span></div></div>" +
      '    <div class="row"><div class="row-label"><label for="set-card-style">' + esc(t("settings.card_style", "Card Style")) + "</label></div>" +
      '      <select id="set-card-style">' +
      '        <option value="glass"' + ((ui.cardStyle || "glass") === "glass" ? " selected" : "") + ">" + esc(t("settings.card_glass", "Frosted Glass")) + "</option>" +
      '        <option value="flat"' + (ui.cardStyle === "flat" ? " selected" : "") + ">" + esc(t("settings.card_flat", "Minimal Flat")) + "</option>" +
      "      </select></div>" +
      '    <div class="row"><div class="row-label"><label for="set-radius">' + esc(t("settings.corner_radius", "Corner Radius")) + "</label></div>" +
      '      <div class="ctrl"><input id="set-radius" type="range" min="4" max="24" step="1" value="' + esc(ui.cornerRadius != null ? ui.cornerRadius : 14) + '" /><span id="set-radius-val" class="mono">' + esc(ui.cornerRadius != null ? ui.cornerRadius : 14) + " px</span></div></div>" +
      "  </section>" +
      // #10 Motion & Page Transitions
      '  <section class="card">' +
      '    <h3>' + esc(t("settings.sec.motion", "Motion & Transitions")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="set-anim">' + esc(t("settings.anim_mode", "Animation Mode")) + "</label></div>" +
      '      <select id="set-anim">' +
      '        <option value="balanced"' + ((ui.animMode || "balanced") === "balanced" ? " selected" : "") + ">" + esc(t("settings.anim_balanced", "Balanced")) + "</option>" +
      '        <option value="power_saver"' + (ui.animMode === "power_saver" ? " selected" : "") + ">" + esc(t("settings.anim_power_saver", "Power Saver")) + "</option>" +
      "      </select></div>" +
      '    <div class="row"><div class="row-label"><label for="set-trans">' + esc(t("settings.page_transition", "Page Transition")) + "</label></div>" +
      '      <select id="set-trans">' +
      '        <option value="fade"' + ((ui.pageTransition || "fade") === "fade" ? " selected" : "") + ">" + esc(t("settings.trans_fade", "Fade")) + "</option>" +
      '        <option value="slide"' + (ui.pageTransition === "slide" ? " selected" : "") + ">" + esc(t("settings.trans_slide", "Slide")) + "</option>" +
      '        <option value="scale"' + (ui.pageTransition === "scale" ? " selected" : "") + ">" + esc(t("settings.trans_scale", "Scale")) + "</option>" +
      '        <option value="slide_fade"' + (ui.pageTransition === "slide_fade" ? " selected" : "") + ">" + esc(t("settings.trans_slide_fade", "Slide + Fade")) + "</option>" +
      '        <option value="none"' + (ui.pageTransition === "none" ? " selected" : "") + ">" + esc(t("settings.trans_none", "None")) + "</option>" +
      "      </select></div>" +
      "  </section>" +
      // #12 Window, Startup & Resident + #13 Language
      '  <section class="card">' +
      '    <h3>' + esc(t("settings.sec.window", "Window, Startup & Resident")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="set-close-beh">' + esc(t("settings.close_behavior", "Window Close Behavior")) + "</label></div>" +
      '      <select id="set-close-beh">' +
      '        <option value="minimize_to_tray"' + ((ui.closeBehavior || "minimize_to_tray") === "minimize_to_tray" ? " selected" : "") + ">" + esc(t("settings.close_tray", "Minimize to Tray")) + "</option>" +
      '        <option value="exit_app"' + (ui.closeBehavior === "exit_app" ? " selected" : "") + ">" + esc(t("settings.close_exit", "Quit Completely")) + "</option>" +
      "      </select></div>" +
      '    <div class="row"><div class="row-label"><label for="set-startup-tab">' + esc(t("settings.startup_tab", "Default Startup Page")) + "</label></div>" +
      '      <select id="set-startup-tab">' + tabOptionsHtml + "</select></div>" +
      '    <div class="row"><div class="row-label"><label for="set-res">' + esc(t("settings.resident_enabled", "Floating Pet Resident")) + "</label></div>" +
      '      <input id="set-res" type="checkbox"' + (pet.residentEnabled !== false ? " checked" : "") + " /></div>" +
      '    <div class="row"><div class="row-label"><label for="set-splash">' + esc(t("settings.splash_enabled", "Show Native Startup Splash")) + "</label></div>" +
      '      <input id="set-splash" type="checkbox"' + (ui.splash !== false ? " checked" : "") + " /></div>" +
      '    <div class="row"><div class="row-label"><label for="set-autostart">' + esc(t("settings.autostart", "Launch with Windows")) + "</label></div>" +
      '      <input id="set-autostart" type="checkbox"' + (st.autostart ? " checked" : "") + " /></div>" +
      '    <div class="row"><div class="row-label"><label for="set-titlebar">' + esc(t("settings.custom_titlebar", "Use Custom Frameless Titlebar")) + "</label></div>" +
      '      <input id="set-titlebar" type="checkbox"' + (ui.useCustomTitleBar !== false ? " checked" : "") + " /></div>" +
      '    <h3 style="margin-top:8px">' + esc(t("settings.sec.language", "Language")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="set-locale">' + esc(t("settings.locale", "Display Language")) + "</label></div>" +
      '      <select id="set-locale">' +
      '        <option value="zh-TW"' + (loc === "zh-TW" ? " selected" : "") + ">" + esc(t("settings.locale_zh", "繁體中文")) + "</option>" +
      '        <option value="en"' + (loc === "en" ? " selected" : "") + ">" + esc(t("settings.locale_en", "English")) + "</option>" +
      "      </select></div>" +
      "  </section>" +
      "</div>" +
      // #14 Global Hotkey & Shortcuts Table
      '<section class="card">' +
      '  <div class="card-head">' +
      '    <h3>' + esc(t("settings.sec.shortcuts", "Shortcuts & Global Hotkey")) + "</h3>" +
      '    <span id="set-hk-cur" class="badge">' + esc(t("settings.hotkey_current", "Active Shortcut")) + ": " + esc(curHkLabel) + "</span>" +
      "  </div>" +
      '  <div class="row"><div class="row-label"><label for="set-hk-en">' + esc(t("settings.hotkey_enabled", "Enable Global Command Palette Hotkey")) + "</label></div>" +
      '    <input id="set-hk-en" type="checkbox"' + (hk.enabled !== false ? " checked" : "") + " /></div>" +
      '  <div class="row"><div class="row-label"><label for="set-hk-preset">' + esc(t("settings.hotkey_combo", "Global Hotkey Preset")) + "</label></div>" +
      '    <div class="ctrl"><select id="set-hk-preset">' + hkOptionsHtml + "</select>" +
      '    <button id="set-hk-apply" type="button" class="btn primary sm">' + esc(t("settings.hotkey_apply", "Apply Hotkey")) + "</button></div></div>" +
      '  <div class="muted" style="margin-top:4px">' + esc(t("settings.shortcuts_list", "In-App Keyboard Shortcuts")) + "</div>" +
      '  <table class="data-table"><tbody id="set-shortcuts-body"></tbody></table>' +
      "</section>"
    );
  }

  function mountPage(rootEl, ctx) {
    if (!rootEl || !ctx) return function () {};
    var alive = true;
    var t = ctx.t || function (_k, fb) { return fb || ""; };
    function qs(sel) { return rootEl.querySelector(sel); }

    function previewTheme(patch) {
      var st = ctx.getState();
      if (!st || !st.config) return;
      var ui = st.config.ui || (st.config.ui = {});
      Object.assign(ui, patch || {});
      if (ctx.applyTheme) ctx.applyTheme(ui, st.customBgDataUrl || "");
    }

    async function saveSetting(key, val, uiPatch) {
      if (uiPatch) previewTheme(uiPatch);
      if (!ctx.safeCall) return;
      await ctx.safeCall("set_setting", key, val);
    }

    async function loadShortcuts() {
      var tbody = qs("#set-shortcuts-body");
      if (!tbody || !ctx.safeJson) return;
      try {
        var rows = await ctx.safeJson("get_shortcuts_catalog");
        if (!alive || !Array.isArray(rows)) return;
        tbody.innerHTML = "";
        rows.forEach(function (r) {
          var tr = document.createElement("tr");
          var tdCombo = document.createElement("td");
          var code = document.createElement("code");
          code.textContent = r.combo || "";
          tdCombo.appendChild(code);
          var tdDesc = document.createElement("td");
          tdDesc.textContent = r.desc || "";
          var tdScope = document.createElement("td");
          tdScope.className = "muted";
          tdScope.textContent = r.scope || "";
          tr.append(tdCombo, tdDesc, tdScope);
          tbody.appendChild(tr);
        });
      } catch (_) {}
    }

    if (qs("#set-theme")) qs("#set-theme").addEventListener("change", function () {
      saveSetting("ui.theme", qs("#set-theme").value, { theme: qs("#set-theme").value });
    });

    rootEl.querySelectorAll(".set-bg-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var bg = btn.getAttribute("data-bg") || "midnight";
        rootEl.querySelectorAll(".set-bg-btn").forEach(function (b) { b.classList.toggle("active", b === btn); });
        saveSetting("ui.bgTheme", bg, { bgTheme: bg });
      });
    });

    if (qs("#set-hc")) qs("#set-hc").addEventListener("change", function () {
      var on = Boolean(qs("#set-hc").checked);
      saveSetting("ui.highContrast", on, { highContrast: on });
    });

    if (qs("#set-bg-pick")) qs("#set-bg-pick").addEventListener("click", async function () {
      var res = await ctx.safeJson("pick_custom_background");
      if (!alive || !res) return;
      if (res.ok) {
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
      } else if (!res.cancelled && res.error) {
        ctx.toast(res.error, "error");
      }
    });

    if (qs("#set-bg-clear")) qs("#set-bg-clear").addEventListener("click", async function () {
      await ctx.safeJson("clear_custom_background");
      if (ctx.refreshState) await ctx.refreshState();
      if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
    });

    if (qs("#set-op")) {
      qs("#set-op").addEventListener("input", function () {
        var v = Number(qs("#set-op").value);
        if (qs("#set-op-val")) qs("#set-op-val").textContent = Math.round(v * 100) + "%";
        previewTheme({ surfaceOpacity: v });
      });
      qs("#set-op").addEventListener("change", function () {
        saveSetting("ui.surfaceOpacity", Number(qs("#set-op").value));
      });
    }

    if (qs("#set-scrim")) {
      qs("#set-scrim").addEventListener("input", function () {
        var v = Number(qs("#set-scrim").value);
        if (qs("#set-scrim-val")) qs("#set-scrim-val").textContent = Math.round(v * 100) + "%";
        previewTheme({ scrimAlpha: v });
      });
      qs("#set-scrim").addEventListener("change", function () {
        saveSetting("ui.scrimAlpha", Number(qs("#set-scrim").value));
      });
    }

    if (qs("#set-blur")) qs("#set-blur").addEventListener("change", function () {
      saveSetting("ui.blurLevel", qs("#set-blur").value, { blurLevel: qs("#set-blur").value });
    });

    rootEl.querySelectorAll(".swatch-btn").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var preset = btn.getAttribute("data-preset") || "purple";
        var hex = btn.getAttribute("data-hex") || "#a78bfa";
        rootEl.querySelectorAll(".swatch-btn").forEach(function (b) { b.classList.toggle("active", b === btn); });
        if (qs("#set-accent-hex")) qs("#set-accent-hex").value = hex;
        if (qs("#set-accent-color")) qs("#set-accent-color").value = hex;
        previewTheme({ accentPreset: preset, accent: hex });
        await ctx.safeJson("set_settings_batch", JSON.stringify({ "ui.accentPreset": preset, "ui.accent": hex }));
      });
    });

    if (qs("#set-accent-color")) qs("#set-accent-color").addEventListener("change", async function () {
      var hex = qs("#set-accent-color").value;
      if (qs("#set-accent-hex")) qs("#set-accent-hex").value = hex;
      previewTheme({ accentPreset: "custom", accent: hex });
      await ctx.safeJson("set_settings_batch", JSON.stringify({ "ui.accentPreset": "custom", "ui.accent": hex }));
    });

    if (qs("#set-accent-hex")) qs("#set-accent-hex").addEventListener("change", async function () {
      var hex = String(qs("#set-accent-hex").value || "").trim();
      if (!/^#[0-9a-fA-F]{6}$/.test(hex)) return;
      if (qs("#set-accent-color")) qs("#set-accent-color").value = hex;
      previewTheme({ accentPreset: "custom", accent: hex });
      await ctx.safeJson("set_settings_batch", JSON.stringify({ "ui.accentPreset": "custom", "ui.accent": hex }));
    });

    if (qs("#set-density")) qs("#set-density").addEventListener("change", function () {
      saveSetting("ui.density", qs("#set-density").value, { density: qs("#set-density").value });
    });

    if (qs("#set-font-scale")) {
      qs("#set-font-scale").addEventListener("input", function () {
        var v = Number(qs("#set-font-scale").value);
        if (qs("#set-font-scale-val")) qs("#set-font-scale-val").textContent = Math.round(v * 100) + "%";
        previewTheme({ fontScale: v });
      });
      qs("#set-font-scale").addEventListener("change", function () {
        saveSetting("ui.fontScale", Number(qs("#set-font-scale").value));
      });
    }

    if (qs("#set-bubble-scale")) {
      qs("#set-bubble-scale").addEventListener("input", function () {
        var v = Number(qs("#set-bubble-scale").value);
        if (qs("#set-bubble-scale-val")) qs("#set-bubble-scale-val").textContent = Math.round(v * 100) + "%";
      });
      qs("#set-bubble-scale").addEventListener("change", function () {
        saveSetting("ui.bubbleFontScale", Number(qs("#set-bubble-scale").value));
      });
    }

    if (qs("#set-card-style")) qs("#set-card-style").addEventListener("change", function () {
      saveSetting("ui.cardStyle", qs("#set-card-style").value, { cardStyle: qs("#set-card-style").value });
    });

    if (qs("#set-radius")) {
      qs("#set-radius").addEventListener("input", function () {
        var v = parseInt(qs("#set-radius").value, 10);
        if (qs("#set-radius-val")) qs("#set-radius-val").textContent = v + " px";
        previewTheme({ cornerRadius: v });
      });
      qs("#set-radius").addEventListener("change", function () {
        saveSetting("ui.cornerRadius", parseInt(qs("#set-radius").value, 10));
      });
    }

    if (qs("#set-anim")) qs("#set-anim").addEventListener("change", function () {
      saveSetting("ui.animMode", qs("#set-anim").value, { animMode: qs("#set-anim").value });
    });

    if (qs("#set-trans")) qs("#set-trans").addEventListener("change", function () {
      saveSetting("ui.pageTransition", qs("#set-trans").value, { pageTransition: qs("#set-trans").value });
    });

    if (qs("#set-close-beh")) qs("#set-close-beh").addEventListener("change", function () {
      saveSetting("ui.closeBehavior", qs("#set-close-beh").value);
    });

    if (qs("#set-startup-tab")) qs("#set-startup-tab").addEventListener("change", function () {
      saveSetting("ui.startupTab", qs("#set-startup-tab").value);
    });

    if (qs("#set-res")) qs("#set-res").addEventListener("change", async function () {
      await ctx.safeJson("toggle_pet_resident", Boolean(qs("#set-res").checked));
      if (ctx.refreshState) await ctx.refreshState();
    });

    if (qs("#set-splash")) qs("#set-splash").addEventListener("change", function () {
      saveSetting("ui.splash", Boolean(qs("#set-splash").checked));
    });

    if (qs("#set-autostart")) qs("#set-autostart").addEventListener("change", function () {
      saveSetting("autostart", Boolean(qs("#set-autostart").checked));
    });

    if (qs("#set-titlebar")) qs("#set-titlebar").addEventListener("change", function () {
      saveSetting("ui.useCustomTitleBar", Boolean(qs("#set-titlebar").checked));
    });

    if (qs("#set-locale")) qs("#set-locale").addEventListener("change", async function () {
      var val = qs("#set-locale").value;
      await ctx.safeCall("set_setting", "locale", val);
      if (ctx.refreshState) await ctx.refreshState();
      if (alive && root.PhantomApp) root.PhantomApp.onLocaleUpdated();
    });

    if (qs("#set-hk-apply")) qs("#set-hk-apply").addEventListener("click", async function () {
      var st = ctx.getState() || {};
      var presets = st.hotkeyPresets || [
        { id: "ctrl_k", modifiers: ["ctrl"], vk: 0x4b, label: "Ctrl+K" },
        { id: "alt_space", modifiers: ["alt"], vk: 0x20, label: "Alt+Space" },
        { id: "ctrl_shift_k", modifiers: ["ctrl", "shift"], vk: 0x4b, label: "Ctrl+Shift+K" },
        { id: "ctrl_alt_p", modifiers: ["ctrl", "alt"], vk: 0x50, label: "Ctrl+Alt+P" },
      ];
      var selId = qs("#set-hk-preset") ? qs("#set-hk-preset").value : "ctrl_k";
      var chosen = presets.find(function (p) { return p.id === selId; }) || presets[0];
      var enabled = Boolean(qs("#set-hk-en") && qs("#set-hk-en").checked);
      var res = await ctx.safeJson("update_hotkey", JSON.stringify(chosen.modifiers), chosen.vk, enabled);
      if (!alive || !res) return;
      if (res.conflict) {
        ctx.toast(t("settings.hotkey_conflict", "Hotkey conflicted with another app"), "error");
      } else {
        if (qs("#set-hk-cur")) qs("#set-hk-cur").textContent = t("settings.hotkey_current", "Active Shortcut") + ": " + (res.label || chosen.label);
        ctx.toast(t("settings.hotkey_saved", "Global hotkey updated to {label}", { label: res.label || chosen.label }), "success");
      }
      await loadShortcuts();
    });

    loadShortcuts();

    return function unmount() {
      alive = false;
    };
  }

  return {
    id: "settings",
    order: 80,
    icon: "⚙️",
    titleKey: "nav.settings",
    title: "Settings",
    render: renderPage,
    mount: mountPage,
  };
});
