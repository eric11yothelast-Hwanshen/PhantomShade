/* PhantomShade v0.8.0 — 4-Step First-Launch Onboarding Wizard (#30) */
(function (root, factory) {
  var api = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  } else {
    root.PhantomOnboarding = api;
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  var STEPS = [
    { id: "lang_theme", step: 1, titleKey: "settings.onboard_s1_title", descKey: "settings.onboard_s1_desc" },
    { id: "pet_startup", step: 2, titleKey: "settings.onboard_s2_title", descKey: "settings.onboard_s2_desc" },
    { id: "firewall_pair", step: 3, titleKey: "settings.onboard_s3_title", descKey: "settings.onboard_s3_desc" },
    { id: "voice_test", step: 4, titleKey: "settings.onboard_s4_title", descKey: "settings.onboard_s4_desc" },
  ];

  var ACCENTS = {
    purple: "#a78bfa",
    blue: "#60a5fa",
    green: "#34d399",
    orange: "#fb923c",
    pink: "#f472b6",
    cyan: "#22d3ee",
  };

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function t(key, fallback, vars) {
    var txt = fallback || key;
    if (root.PhantomApp && root.PhantomApp.i18n && typeof root.PhantomApp.i18n.t === "function") {
      txt = root.PhantomApp.i18n.t(key, fallback);
    }
    if (vars && typeof vars === "object") {
      Object.keys(vars).forEach(function (k) {
        txt = txt.split("{" + k + "}").join(String(vars[k]));
      });
    }
    return txt;
  }

  function shouldAutoShow(status) {
    return Boolean(status && status.completed === false);
  }

  function drawFallbackQr(canvas, payload) {
    if (!canvas || !canvas.getContext) return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var size = canvas.width || 168;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, size, size);
    ctx.fillStyle = "#0f172a";
    var n = 21;
    var cell = Math.floor((size - 16) / n);
    var offset = Math.floor((size - cell * n) / 2);
    function finder(r0, c0) {
      for (var dr = 0; dr < 7; dr++) {
        for (var dc = 0; dc < 7; dc++) {
          if (dr === 0 || dr === 6 || dc === 0 || dc === 6 || (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4)) {
            ctx.fillRect(offset + (c0 + dc) * cell, offset + (r0 + dr) * cell, cell, cell);
          }
        }
      }
    }
    finder(0, 0);
    finder(0, n - 7);
    finder(n - 7, 0);
    var h = 2166136261;
    var s = String(payload || "");
    for (var i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    for (var r = 0; r < n; r++) {
      for (var c = 0; c < n; c++) {
        if ((r < 8 && c < 8) || (r < 8 && c >= n - 8) || (r >= n - 8 && c < 8)) continue;
        h ^= (r * 31 + c) & 0xff;
        h = Math.imul(h, 16777619);
        if ((h & 1) === 1) {
          ctx.fillRect(offset + c * cell, offset + r * cell, cell, cell);
        }
      }
    }
  }

  function renderWizardHtml(st) {
    var cur = Math.max(1, Math.min(4, Number((st && st.step) || 1)));
    var meta = STEPS[cur - 1];
    var cfg = (st && st.config) || {};
    var ui = cfg.ui || {};
    var loc = (st && st.locale) || ui.locale || "zh-TW";
    var theme = ui.theme || "dark";
    var bgTheme = ui.bgTheme || "midnight";
    var accentPreset = ui.accentPreset || "purple";
    var residentOn = st && st.residentEnabled !== false;
    var autostartOn = Boolean(st && st.autostart);
    var closeBeh = ui.closeBehavior || "minimize_to_tray";
    var fw = (st && st.firewall) || null;
    var pair = (st && st.pairing) || null;
    var voice = (st && st.voice) || null;

    var dots = STEPS.map(function (s) {
      return '<span class="ob-step-pill' + (s.step === cur ? " active" : (s.step < cur ? " done" : "")) + '">' + s.step + "</span>";
    }).join("");

    var bodyHtml = "";
    if (cur === 1) {
      var bgChips = ["midnight", "aurora", "obsidian", "deep_ocean"].map(function (bg) {
        return '<button type="button" class="btn sm opt ob-bg-btn' + (bgTheme === bg ? " active" : "") + '" data-bg="' + bg + '">' + esc(t("settings.bg_" + bg, bg)) + "</button>";
      }).join("");
      var accChips = Object.keys(ACCENTS).map(function (pk) {
        return '<button type="button" class="swatch-btn ob-acc-btn' + (accentPreset === pk ? " active" : "") + '" data-preset="' + pk + '" data-hex="' + ACCENTS[pk] + '"><span class="swatch-dot" style="background:' + ACCENTS[pk] + '"></span><span>' + esc(t("settings.accent_" + pk, pk)) + "</span></button>";
      }).join("");
      bodyHtml =
        '<div class="row"><div class="row-label"><strong>' + esc(t("settings.locale", "Display Language")) + '</strong></div>' +
        '  <div class="ctrl">' +
        '    <button type="button" class="btn sm opt ob-lang-btn' + (loc === "zh-TW" ? " active" : "") + '" data-loc="zh-TW">繁體中文</button>' +
        '    <button type="button" class="btn sm opt ob-lang-btn' + (loc === "en" ? " active" : "") + '" data-loc="en">English</button>' +
        '  </div></div>' +
        '<div class="row"><div class="row-label"><strong>' + esc(t("settings.theme_mode", "Color Mode")) + '</strong></div>' +
        '  <div class="ctrl">' +
        '    <button type="button" class="btn sm opt ob-theme-btn' + (theme === "dark" ? " active" : "") + '" data-theme="dark">' + esc(t("settings.theme_dark", "Dark")) + '</button>' +
        '    <button type="button" class="btn sm opt ob-theme-btn' + (theme === "light" ? " active" : "") + '" data-theme="light">' + esc(t("settings.theme_light", "Light")) + '</button>' +
        '    <button type="button" class="btn sm opt ob-theme-btn' + (theme === "system" ? " active" : "") + '" data-theme="system">' + esc(t("settings.theme_system", "System")) + '</button>' +
        '  </div></div>' +
        '<div class="row"><div class="row-label"><strong>' + esc(t("settings.bg_preset", "Background Preset")) + '</strong></div><div class="ctrl">' + bgChips + '</div></div>' +
        '<div class="row"><div class="row-label"><strong>' + esc(t("settings.accent_preset", "Accent Color")) + '</strong></div><div class="swatch-grid">' + accChips + '</div></div>';
    } else if (cur === 2) {
      bodyHtml =
        '<div class="row"><div class="row-label"><label for="ob-resident">' + esc(t("settings.resident_enabled", "Floating Pet Resident")) + '</label>' +
        '  <span class="muted">' + esc(t("home.pet.resident_hint", "Keep transparent floating ghost on desktop")) + '</span></div>' +
        '  <input id="ob-resident" type="checkbox"' + (residentOn ? " checked" : "") + ' /></div>' +
        '<div class="row"><div class="row-label"><label for="ob-autostart">' + esc(t("settings.autostart", "Launch with Windows")) + '</label></div>' +
        '  <input id="ob-autostart" type="checkbox"' + (autostartOn ? " checked" : "") + ' /></div>' +
        '<div class="row"><div class="row-label"><label for="ob-close-beh">' + esc(t("settings.close_behavior", "Window Close Behavior")) + '</label></div>' +
        '  <select id="ob-close-beh">' +
        '    <option value="minimize_to_tray"' + (closeBeh === "minimize_to_tray" ? " selected" : "") + '>' + esc(t("settings.close_tray", "Minimize to System Tray")) + '</option>' +
        '    <option value="exit_app"' + (closeBeh === "exit_app" ? " selected" : "") + '>' + esc(t("settings.close_exit", "Quit Completely")) + '</option>' +
        '  </select></div>';
    } else if (cur === 3) {
      var fwOk = fw && (fw.ok || fw.allowed || fw.ruleExists);
      var fwBadge = fw == null
        ? esc(t("link.fw.checking", "Checking…"))
        : (fwOk ? esc(t("settings.onboard_fw_ok", "Firewall rule active")) : esc(t("settings.onboard_fw_missing", "Firewall rule not detected")));
      var addr = pair ? ((pair.lanIp || "127.0.0.1") + ":" + (pair.port || 47826)) : "—";
      bodyHtml =
        '<div class="row">' +
        '  <div class="row-label"><strong>' + esc(t("link.fw.title", "Windows Firewall")) + '</strong><span class="muted">' + fwBadge + '</span></div>' +
        '  <button id="ob-fw-allow" type="button" class="btn primary sm">' + esc(t("link.fw.allow_btn", "One-Click Allow (UAC)")) + '</button>' +
        '</div>' +
        '<div class="ob-pair-grid">' +
        '  <div id="ob-qr-box" class="qr-box" style="min-width:176px;min-height:176px">' +
        (pair && pair.qrPngBase64
          ? '<img src="data:image/png;base64,' + esc(pair.qrPngBase64) + '" style="width:160px;height:160px" alt="QR" />'
          : '<canvas id="ob-qr-canvas" width="160" height="160"></canvas>') +
        '  </div>' +
        '  <div class="qr-details">' +
        '    <div><div class="muted">' + esc(t("link.qr.lan_addr", "LAN Address")) + '</div><div class="mono">' + esc(addr) + '</div></div>' +
        '    <div><div class="muted">' + esc(t("link.qr.fingerprint", "TLS Fingerprint")) + '</div><div class="mono" style="word-break:break-all">' + esc((pair && pair.fingerprint) || "—") + '</div></div>' +
        '    <div class="ctrl"><button id="ob-copy-pair" type="button" class="btn sm">' + esc(t("link.qr.copy_payload", "Copy Pairing Code")) + '</button>' +
        '    <button id="ob-refresh-pair" type="button" class="btn sm">' + esc(t("common.refresh", "Refresh")) + '</button></div>' +
        '  </div>' +
        '</div>';
    } else {
      var vRun = Boolean(voice && voice.running);
      var vStatus = vRun ? t("home.voice.running", "Listening") : t("home.voice.stopped", "Stopped");
      bodyHtml =
        '<div class="row"><div class="row-label"><strong>' + esc(t("home.voice.title", "Offline Voice Wake")) + '</strong>' +
        '  <span id="ob-voice-status" class="muted">' + esc(vStatus) + '</span></div>' +
        '  <div class="ctrl">' +
        '    <button id="ob-dl-model" type="button" class="btn sm primary">' + esc(t("settings.onboard_dl_model", "Download Wake Model")) + '</button>' +
        '    <button id="ob-cancel-dl" type="button" class="btn sm">' + esc(t("settings.onboard_cancel_dl", "Cancel")) + '</button>' +
        '    <button id="ob-start-voice" type="button" class="btn sm">' + esc(t("settings.onboard_test_voice", "Start Voice Wake")) + '</button>' +
        '  </div></div>' +
        '<div class="row"><div class="row-label"><strong>' + esc(t("notify.send_test", "Notification Check")) + '</strong>' +
        '  <span id="ob-test-msg" class="muted"></span></div>' +
        '  <button id="ob-test-notify" type="button" class="btn sm primary">' + esc(t("settings.onboard_test_notify", "Send Test Notification")) + '</button></div>';
    }

    return (
      '<div class="ob-modal card" role="dialog" aria-modal="true">' +
      '  <div class="ob-head">' +
      '    <div><h2 style="margin:0">' + esc(t("settings.onboard_title", "Welcome to PhantomShade")) + '</h2>' +
      '    <p class="muted">' + esc(t("settings.onboard_subtitle", "")) + '</p></div>' +
      '    <div class="ob-steps">' + dots + '</div>' +
      '  </div>' +
      '  <div class="ob-step-meta">' +
      '    <span class="badge">' + esc(t("settings.onboard_step_label", "Step {step} of 4", { step: cur })) + '</span>' +
      '    <h3 style="margin:6px 0 2px">' + esc(t(meta.titleKey, "")) + '</h3>' +
      '    <div class="muted">' + esc(t(meta.descKey, "")) + '</div>' +
      '  </div>' +
      '  <div class="ob-body">' + bodyHtml + '</div>' +
      '  <div class="ob-foot">' +
      '    <button id="ob-skip" type="button" class="btn sm">' + esc(t("settings.onboard_skip", "Skip Setup")) + '</button>' +
      '    <div class="ctrl">' +
      (cur > 1 ? '<button id="ob-prev" type="button" class="btn">' + esc(t("settings.onboard_prev", "Back")) + '</button>' : '') +
      (cur < 4
        ? '<button id="ob-next" type="button" class="btn primary">' + esc(t("settings.onboard_next", "Next")) + '</button>'
        : '<button id="ob-finish" type="button" class="btn success">' + esc(t("settings.onboard_finish", "Finish & Start")) + '</button>') +
      '    </div>' +
      '  </div>' +
      '</div>'
    );
  }

  function injectStyles() {
    if (typeof document === "undefined" || !document.head || document.getElementById("ps-onboarding-style")) return;
    var st = document.createElement("style");
    st.id = "ps-onboarding-style";
    st.textContent =
      ".ob-overlay{position:fixed;inset:0;z-index:8500;background:rgba(5,9,18,0.72);backdrop-filter:blur(8px);display:flex;align-items:center;justify-content:center;padding:20px}" +
      ".ob-modal{width:min(680px,96vw);max-height:90vh;overflow-y:auto;gap:14px;padding:20px;background:var(--popup-bg);border:1px solid var(--accent)}" +
      ".ob-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap}" +
      ".ob-steps{display:flex;gap:6px}" +
      ".ob-step-pill{width:26px;height:26px;border-radius:999px;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:700;border:1px solid var(--border);background:var(--surface-elevated);color:var(--text-muted)}" +
      ".ob-step-pill.active{background:var(--accent);color:var(--on-accent);border-color:var(--accent)}" +
      ".ob-step-pill.done{border-color:var(--success);color:var(--success)}" +
      ".ob-body{display:flex;flex-direction:column;gap:8px;min-height:190px}" +
      ".ob-pair-grid{display:flex;gap:16px;flex-wrap:wrap;align-items:center;margin-top:6px}" +
      ".ob-foot{display:flex;align-items:center;justify-content:space-between;padding-top:10px;border-top:1px solid var(--border)}";
    document.head.appendChild(st);
  }

  var _overlay = null;
  var _state = { step: 1, locale: "zh-TW", config: { ui: {} }, residentEnabled: true, autostart: false, firewall: null, pairing: null, voice: null };
  var _i18nListener = null;

  function bridge() {
    return root.PhantomBridge || null;
  }

  function close() {
    if (_i18nListener && typeof root.removeEventListener === "function") {
      root.removeEventListener("i18n.changed", _i18nListener);
      _i18nListener = null;
    }
    if (_overlay && _overlay.parentNode) {
      _overlay.parentNode.removeChild(_overlay);
    }
    _overlay = null;
  }

  async function refreshStepData() {
    var b = bridge();
    if (!b) return;
    try {
      var st = root.PhantomApp && root.PhantomApp.app ? root.PhantomApp.app.getState() : null;
      if (st) {
        _state.config = st.config || _state.config;
        _state.locale = st.locale || _state.locale;
        _state.autostart = Boolean(st.autostart);
        _state.residentEnabled = !(st.pet && st.pet.residentEnabled === false);
        _state.voice = st.voice && st.voice.status;
      }
      if (_state.step === 3) {
        try { _state.firewall = await b.safeBridgeJson("get_firewall_status"); } catch (_) {}
        try { _state.pairing = await b.safeBridgeJson("get_pairing_info"); } catch (_) {}
      } else if (_state.step === 4) {
        try { _state.voice = await b.safeBridgeJson("get_voice_status"); } catch (_) {}
      }
    } catch (_) {}
  }

  function bindEvents() {
    if (!_overlay) return;
    function q(sel) { return _overlay.querySelector(sel); }
    var b = bridge();

    _overlay.querySelectorAll(".ob-lang-btn").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var loc = btn.getAttribute("data-loc") || "zh-TW";
        _state.locale = loc;
        if (b) await b.safeBridgeCall("set_setting", "ui.locale", loc);
        if (root.PhantomApp && root.PhantomApp.app) {
          await root.PhantomApp.app.refreshShellState();
          root.PhantomApp.app.onLocaleUpdated();
        }
        renderCurrent();
      });
    });

    _overlay.querySelectorAll(".ob-theme-btn").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var val = btn.getAttribute("data-theme") || "dark";
        (_state.config.ui || (_state.config.ui = {})).theme = val;
        if (root.PhantomApp && root.PhantomApp.theme) root.PhantomApp.theme.applyTheme(_state.config.ui);
        if (b) await b.safeBridgeCall("set_setting", "ui.theme", val);
        renderCurrent();
      });
    });

    _overlay.querySelectorAll(".ob-bg-btn").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var bg = btn.getAttribute("data-bg") || "midnight";
        (_state.config.ui || (_state.config.ui = {})).bgTheme = bg;
        if (root.PhantomApp && root.PhantomApp.theme) root.PhantomApp.theme.applyTheme(_state.config.ui);
        if (b) await b.safeBridgeCall("set_setting", "ui.bgTheme", bg);
        renderCurrent();
      });
    });

    _overlay.querySelectorAll(".ob-acc-btn").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        var preset = btn.getAttribute("data-preset") || "purple";
        var hex = btn.getAttribute("data-hex") || "#a78bfa";
        var ui = _state.config.ui || (_state.config.ui = {});
        ui.accentPreset = preset;
        ui.accent = hex;
        if (root.PhantomApp && root.PhantomApp.theme) root.PhantomApp.theme.applyTheme(ui);
        if (b) await b.safeBridgeJson("set_settings_batch", JSON.stringify({ "ui.accentPreset": preset, "ui.accent": hex }));
        renderCurrent();
      });
    });

    if (q("#ob-resident")) q("#ob-resident").addEventListener("change", async function () {
      _state.residentEnabled = Boolean(q("#ob-resident").checked);
      if (b) await b.safeBridgeJson("toggle_pet_resident", _state.residentEnabled);
      if (root.PhantomApp && root.PhantomApp.app) await root.PhantomApp.app.refreshShellState();
    });

    if (q("#ob-autostart")) q("#ob-autostart").addEventListener("change", async function () {
      _state.autostart = Boolean(q("#ob-autostart").checked);
      if (b) await b.safeBridgeCall("set_setting", "autostart", _state.autostart);
    });

    if (q("#ob-close-beh")) q("#ob-close-beh").addEventListener("change", async function () {
      var val = q("#ob-close-beh").value;
      (_state.config.ui || (_state.config.ui = {})).closeBehavior = val;
      if (b) await b.safeBridgeCall("set_setting", "ui.closeBehavior", val);
    });

    if (q("#ob-fw-allow")) q("#ob-fw-allow").addEventListener("click", async function () {
      if (!b) return;
      _state.firewall = await b.safeBridgeJson("allow_firewall");
      renderCurrent();
    });

    if (q("#ob-copy-pair")) q("#ob-copy-pair").addEventListener("click", async function () {
      if (!b || !_state.pairing || !_state.pairing.qrPayload) return;
      await b.safeBridgeCall("copy_text", _state.pairing.qrPayload);
      b.showToast(t("common.copied", "Copied"), "success");
    });

    if (q("#ob-refresh-pair")) q("#ob-refresh-pair").addEventListener("click", async function () {
      await refreshStepData();
      renderCurrent();
    });

    if (q("#ob-dl-model")) q("#ob-dl-model").addEventListener("click", async function () {
      if (!b) return;
      var res = await b.safeBridgeCall("download_models", "zh-en");
      b.showToast(String(res || "started"), "info");
    });

    if (q("#ob-cancel-dl")) q("#ob-cancel-dl").addEventListener("click", async function () {
      if (b) await b.safeBridgeCall("cancel_model_download");
    });

    if (q("#ob-start-voice")) q("#ob-start-voice").addEventListener("click", async function () {
      if (!b) return;
      await b.safeBridgeCall("start_voice");
      _state.voice = await b.safeBridgeJson("get_voice_status");
      renderCurrent();
    });

    if (q("#ob-test-notify")) q("#ob-test-notify").addEventListener("click", async function () {
      if (!b) return;
      var res = await b.safeBridgeJson("send_test_notification", "");
      if (q("#ob-test-msg") && res) q("#ob-test-msg").textContent = res.message || "";
    });

    if (q("#ob-prev")) q("#ob-prev").addEventListener("click", async function () {
      _state.step = Math.max(1, _state.step - 1);
      await refreshStepData();
      renderCurrent();
    });

    if (q("#ob-next")) q("#ob-next").addEventListener("click", async function () {
      _state.step = Math.min(4, _state.step + 1);
      await refreshStepData();
      renderCurrent();
    });

    if (q("#ob-skip")) q("#ob-skip").addEventListener("click", async function () {
      if (b) await b.safeBridgeJson("complete_onboarding", true);
      close();
    });

    if (q("#ob-finish")) q("#ob-finish").addEventListener("click", async function () {
      if (b) await b.safeBridgeJson("complete_onboarding", false);
      if (root.PhantomApp && root.PhantomApp.app) await root.PhantomApp.app.refreshShellState();
      close();
    });
  }

  function renderCurrent() {
    if (!_overlay) return;
    _overlay.innerHTML = renderWizardHtml(_state);
    if (_state.step === 3 && _state.pairing && !_state.pairing.qrPngBase64) {
      drawFallbackQr(_overlay.querySelector("#ob-qr-canvas"), _state.pairing.qrPayload || "phantomshade");
    }
    bindEvents();
  }

  async function open(startStep) {
    if (typeof document === "undefined" || !document.body) return;
    injectStyles();
    close();
    _state.step = Math.max(1, Math.min(4, Number(startStep || 1)));
    await refreshStepData();

    _overlay = document.createElement("div");
    _overlay.id = "ps-onboarding-overlay";
    _overlay.className = "ob-overlay";
    document.body.appendChild(_overlay);
    renderCurrent();

    _i18nListener = function (ev) {
      if (ev && ev.detail && ev.detail.locale) {
        _state.locale = ev.detail.locale;
      }
      renderCurrent();
    };
    if (typeof root.addEventListener === "function") {
      root.addEventListener("i18n.changed", _i18nListener);
    }
  }

  var _bootChecked = false;
  async function checkAndAutoOpen() {
    if (_bootChecked || typeof document === "undefined") return false;
    _bootChecked = true;
    var hashStr = (typeof location !== "undefined" && location.hash) ? String(location.hash) : "";
    if (hashStr.indexOf("aux=") >= 0) return false;
    var b = bridge();
    if (!b) return false;
    try {
      var st = await b.safeBridgeJson("get_onboarding_status");
      if (shouldAutoShow(st)) {
        await open(1);
        return true;
      }
    } catch (_) {}
    return false;
  }

  if (typeof window !== "undefined" && typeof document !== "undefined") {
    setTimeout(function () { checkAndAutoOpen(); }, 450);
  }

  return {
    STEPS: STEPS,
    shouldAutoShow: shouldAutoShow,
    renderWizardHtml: renderWizardHtml,
    open: open,
    close: close,
    checkAndAutoOpen: checkAndAutoOpen,
  };
});
