/* PhantomShade v0.8.0 — Voice & Macro Studio SPA Page (#52 Hot-Reload & Zero-Mic Degradation) */
(function (root, factory) {
  var pageDef = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = pageDef;
  }
  if (root && root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
    root.PhantomApp.registerPage("voice-macros", pageDef);
  }
  if (
    typeof window !== "undefined" &&
    typeof document !== "undefined" &&
    document.head &&
    typeof document.querySelector === "function" &&
    typeof document.createElement === "function"
  ) {
    ["assistant.js", "notes.js", "stats.js", "tools.js"].forEach(function (fname) {
      var rel = "pages/" + fname;
      if (!document.querySelector('script[src$="' + rel + '"]')) {
        var s = document.createElement("script");
        s.src = rel;
        s.async = false;
        document.head.appendChild(s);
      }
    });
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  var EMPTY_ART =
    '<svg viewBox="0 0 96 72" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<path d="M30 34a18 18 0 0 1 36 0" opacity="0.55"/>' +
    '<rect x="41" y="16" width="14" height="26" rx="7"/>' +
    '<path d="M36 36a12 12 0 0 0 24 0M48 48v10M40 58h16" opacity="0.85"/>' +
    '<path d="M74 22l3 3M22 22l-3 3" opacity="0.6"/>' +
    "</svg>";

  function emptyStateHtml(title, desc, cta) {
    return (
      '<div class="empty-state">' +
      '  <div class="empty-state-art" aria-hidden="true">' + EMPTY_ART + "</div>" +
      "  <h4>" + esc(title) + "</h4>" +
      '  <p class="muted">' + esc(desc) + "</p>" +
      '  <button type="button" class="btn primary sm empty-state-cta">' + esc(cta) + "</button>" +
      "</div>"
    );
  }

  function buildMacroAction(actType, actVal) {
    var tp = String(actType || "open_url").trim();
    var val = String(actVal || "").trim();
    if (tp === "launch_exe") return { type: "launch_exe", path: val };
    if (tp === "send_hotkey") return { type: "send_hotkey", keys: val };
    if (tp === "run_powershell") return { type: "run_powershell", script: val };
    if (tp === "run_python") return { type: "run_python", script: val };
    if (tp === "webhook") return { type: "webhook", url: val };
    return { type: "open_url", url: val };
  }

  function extractActionValue(action) {
    if (!action || typeof action !== "object") return "";
    return String(action.url || action.path || action.keys || action.script || action.value || "");
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("studio.voice.title", "Voice & Macro Studio")) + "</h1>" +
      '  <p class="page-subtitle">' + esc(t("studio.voice.subtitle", "")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <span id="vm-mic-count-badge" class="badge">' + esc(t("voice.mic_count", "Microphones: {count}", { count: "…" })) + "</span>" +
      '    <span id="vm-wake-badge" class="badge">' + esc(t("studio.voice.wake_stopped", "Wake: Stopped")) + "</span>" +
      '    <span id="vm-asr-badge" class="badge">' + esc(t("studio.voice.asr_missing", "ASR: Not Installed")) + "</span>" +
      '    <span id="vm-tts-badge" class="badge">' + esc(t("studio.voice.tts_off", "TTS: Off")) + "</span>" +
      "  </div>" +
      "</div>" +
      '<div id="vm-error-slot"></div>' +
      '<div id="vm-no-mic-card" class="card hidden" style="border-color:var(--warning);">' +
      '  <div class="card-head"><h3>🎙 ' + esc(t("voice.no_mic_title", "No Microphone Hardware Detected")) + '</h3><button id="vm-rescan-mic" type="button" class="btn sm">' + esc(t("voice.btn_rescan", "Re-scan Microphones")) + "</button></div>" +
      '  <p class="muted">' + esc(t("voice.no_mic_desc", "0 input devices detected. Voice wake is safely paused while keywords and macros remain active.")) + "</p>" +
      "</div>" +
      '<div class="grid-2">' +
      '  <section class="card">' +
      '    <h3>' + esc(t("studio.voice.sec_mic", "1. Microphone & Offline ASR")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="vm-mic-sel">' + esc(t("studio.voice.input_device", "Input Device")) + '</label></div>' +
      '      <select id="vm-mic-sel"><option value="">' + esc(t("studio.voice.default_mic", "System Default Microphone")) + "</option></select></div>" +
      '    <div class="row"><div class="row-label"><span>' + esc(t("studio.voice.vu_level", "Live Input Level (VU)")) + '</span></div>' +
      '      <div class="vu-wrap"><div class="vu-track"><div id="vm-vu-bar" class="vu-bar"></div></div><span id="vm-vu-db" class="mono muted">-60 dB</span></div></div>' +
      '    <div class="row"><div class="row-label"><label for="vm-kws-thr">' + esc(t("studio.voice.kws_threshold", "Wake Threshold")) + '</label></div>' +
      '      <div class="ctrl"><input id="vm-kws-thr" type="range" min="0.1" max="0.6" step="0.05" value="0.25" /><span id="vm-kws-thr-val" class="mono">0.25</span></div></div>' +
      '    <div class="row"><div class="row-label"><label for="vm-asr-en">' + esc(t("studio.voice.asr_enable", "Post-Wake Offline ASR")) + '</label>' +
      '      <span class="muted">' + esc(t("studio.voice.asr_hint", "")) + "</span></div>" +
      '      <input id="vm-asr-en" type="checkbox" /></div>' +
      '    <div class="ctrl"><button id="vm-dl-asr" type="button" class="btn">' + esc(t("studio.voice.download_asr", "Download ASR Model")) + "</button></div>" +
      "  </section>" +
      '  <section class="card">' +
      '    <h3>' + esc(t("studio.voice.sec_tts", "2. Offline Voice Feedback (TTS)")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="vm-tts-en">' + esc(t("studio.voice.tts_enable", "Enable TTS Feedback")) + '</label>' +
      '      <span id="vm-tts-backend-info" class="muted"></span></div>' +
      '      <input id="vm-tts-en" type="checkbox" /></div>' +
      '    <div class="row"><div class="row-label"><label for="vm-tts-vol">' + esc(t("studio.voice.tts_vol", "Volume")) + '</label></div>' +
      '      <div class="ctrl"><input id="vm-tts-vol" type="range" min="0" max="1" step="0.05" value="0.8" /><span id="vm-tts-vol-val" class="mono">80%</span></div></div>' +
      '    <div class="row"><div class="row-label"><span>' + esc(t("studio.voice.tts_triggers", "Triggers")) + '</span></div>' +
      '      <div class="perm-grid">' +
      '        <label><input id="vm-tts-done" type="checkbox" /><span>' + esc(t("studio.voice.tts_done", "Command Done")) + "</span></label>" +
      '        <label><input id="vm-tts-err" type="checkbox" /><span>' + esc(t("studio.voice.tts_error", "Errors")) + "</span></label>" +
      '        <label><input id="vm-tts-rem" type="checkbox" /><span>' + esc(t("studio.voice.tts_remote", "Remote Notify")) + "</span></label>" +
      "      </div></div>" +
      '    <div class="ctrl">' +
      '      <button id="vm-test-tts" type="button" class="btn">' + esc(t("studio.voice.test_tts", "Test Voice")) + "</button>" +
      '      <button id="vm-save-voice" type="button" class="btn primary">' + esc(t("studio.voice.save_voice", "Save Voice Settings")) + "</button>" +
      "    </div>" +
      "  </section>" +
      "</div>" +
      '<section class="card">' +
      '  <div class="card-head">' +
      '    <h3>' + esc(t("studio.voice.sec_keywords", "3. Wake Word Editor (keywords.txt)")) + "</h3>" +
      '    <button id="vm-kw-save" type="button" class="btn primary sm">' + esc(t("studio.voice.kw_save", "Save & Hot-Reload Wake Words")) + "</button>" +
      "  </div>" +
      '  <div class="ctrl">' +
      '    <input id="vm-kw-phrase" type="text" placeholder="' + esc(t("studio.voice.kw_phrase", "Trigger phrase")) + '" style="flex:1;min-width:160px" />' +
      '    <button id="vm-kw-conv" type="button" class="btn sm">' + esc(t("studio.voice.kw_convert", "Auto Pinyin")) + "</button>" +
      '    <input id="vm-kw-tokens" type="text" placeholder="' + esc(t("studio.voice.kw_tokens", "Pinyin tokens")) + '" style="flex:1;min-width:160px" />' +
      '    <input id="vm-kw-boost" type="number" step="0.1" min="0.5" max="5" value="1.0" title="' + esc(t("studio.voice.kw_boost", "Boost")) + '" style="width:76px" />' +
      '    <button id="vm-kw-add" type="button" class="btn sm primary">' + esc(t("studio.voice.kw_add", "Add")) + "</button>" +
      "  </div>" +
      '  <div id="vm-kw-list"></div>' +
      "</section>" +
      '<section class="card">' +
      '  <div class="card-head">' +
      '    <h3>' + esc(t("studio.voice.sec_macros", "4. Macro Studio (Custom Commands & Phone Sync)")) + "</h3>" +
      '    <div class="ctrl">' +
      '      <button id="vm-macro-sync" type="button" class="btn sm">' + esc(t("studio.voice.macro_sync", "Sync to Phone")) + "</button>" +
      '      <button id="vm-macro-new" type="button" class="btn sm primary">' + esc(t("studio.voice.macro_new", "New Macro")) + "</button>" +
      "    </div>" +
      "  </div>" +
      '  <div class="ctrl">' +
      '    <input id="vm-mac-label" type="text" placeholder="' + esc(t("studio.voice.macro_label", "Label")) + '" style="min-width:150px" />' +
      '    <input id="vm-mac-triggers" type="text" placeholder="' + esc(t("studio.voice.macro_triggers", "Triggers")) + '" style="flex:1;min-width:170px" />' +
      '    <select id="vm-mac-type">' +
      '      <option value="open_url">' + esc(t("macro.act_open_url", "Open URL")) + "</option>" +
      '      <option value="launch_exe">' + esc(t("macro.act_launch_exe", "Launch App / Path")) + "</option>" +
      '      <option value="send_hotkey">' + esc(t("macro.act_send_hotkey", "Send Keyboard Hotkey")) + "</option>" +
      '      <option value="run_powershell">' + esc(t("macro.act_run_powershell", "Run PowerShell")) + "</option>" +
      '      <option value="run_python">' + esc(t("macro.act_run_python", "Run Python")) + "</option>" +
      '      <option value="webhook">' + esc(t("macro.act_webhook", "HTTP Webhook")) + "</option>" +
      "    </select>" +
      '    <input id="vm-mac-value" type="text" placeholder="' + esc(t("studio.voice.macro_value", "Value")) + '" style="flex:1;min-width:170px" />' +
      '    <button id="vm-mac-save" type="button" class="btn primary sm">' + esc(t("studio.voice.macro_save", "Save Macro")) + "</button>" +
      "  </div>" +
      '  <div id="vm-mac-list"></div>' +
      "</section>" +
      '<div class="grid-2">' +
      '  <section class="card">' +
      '    <div class="card-head"><h3>' + esc(t("studio.voice.hist_title", "Command History")) + "</h3>" +
      '      <button id="vm-hist-clear" type="button" class="btn sm danger">' + esc(t("studio.voice.hist_clear", "Clear History")) + "</button></div>" +
      '    <div id="vm-hist-list" class="audit-list"></div>' +
      "  </section>" +
      '  <section class="card">' +
      '    <h3>' + esc(t("studio.voice.alias_title", "Alias Table")) + "</h3>" +
      '    <div class="ctrl">' +
      '      <input id="vm-al-heard" type="text" placeholder="' + esc(t("studio.voice.alias_heard", "Heard")) + '" style="flex:1" />' +
      '      <input id="vm-al-canon" type="text" placeholder="' + esc(t("studio.voice.alias_target", "Canonical")) + '" style="flex:1" />' +
      '      <button id="vm-al-add" type="button" class="btn sm primary">' + esc(t("studio.voice.alias_add", "Add Alias")) + "</button>" +
      "    </div>" +
      '    <div id="vm-al-list" class="audit-list"></div>' +
      "  </section>" +
      "</div>"
    );
  }

  function mountPage(rootEl, ctx) {
    if (!rootEl || !ctx) return function () {};
    var alive = true;
    var t = ctx.t || function (_k, fb) { return fb || ""; };
    function qs(sel) { return typeof rootEl.querySelector === "function" ? rootEl.querySelector(sel) : null; }

    var kwEntries = [];
    var macrosList = [];
    var editingMacroId = null;
    var aliasesMap = {};
    var reloadPollTimer = null;

    function stopReloadPoll() {
      if (reloadPollTimer) {
        clearInterval(reloadPollTimer);
        reloadPollTimer = null;
      }
    }

    function applyReloadFeedback(res) {
      if (!alive || !res) return;
      if (!res.ok) {
        ctx.toast(res.error || t("common.error", "Error"), "error");
        return;
      }
      if (!res.restarting) {
        ctx.toast(t("voice.applied_saved_only", "Applied & saved"), "success");
        return;
      }
      ctx.toast(t("voice.reloading", "Applying hot-reload in background…"), "info");
      stopReloadPoll();
      reloadPollTimer = setInterval(async function () {
        if (!alive) { stopReloadPoll(); return; }
        try {
          var st = await ctx.safeJson("voice_get_reload_status");
          if (!alive || !st) { stopReloadPoll(); return; }
          if (!st.restarting) {
            stopReloadPoll();
            if (st.lastReloadOk === false) {
              ctx.toast(t("voice.reload_failed", "Hot-reload failed: {error}", { error: st.lastReloadMessage || "" }), "error");
            } else {
              ctx.toast(t("voice.applied_toast", "Applied"), "success");
            }
          }
        } catch (_) {
          stopReloadPoll();
        }
      }, 200);
    }

    function renderKeywords() {
      var box = qs("#vm-kw-list");
      if (!box) return;
      box.innerHTML = "";
      if (!kwEntries.length) {
        box.innerHTML = '<div class="muted">' + esc(t("common.empty", "No items yet")) + "</div>";
        return;
      }
      kwEntries.forEach(function (entry, idx) {
        var row = document.createElement("div");
        row.className = "row";
        var left = document.createElement("div");
        left.className = "ctrl";
        var chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = entry.enabled !== false;
        chk.addEventListener("change", function () { entry.enabled = Boolean(chk.checked); });
        var ph = document.createElement("strong");
        ph.textContent = entry.phrase || "";
        var tok = document.createElement("code");
        tok.textContent = entry.tokens || "";
        left.append(chk, ph, tok);

        var right = document.createElement("div");
        right.className = "ctrl";
        var bVal = document.createElement("span");
        bVal.className = "muted mono";
        bVal.textContent = ":" + Number(entry.boost || 1.0).toFixed(1);
        var del = document.createElement("button");
        del.type = "button";
        del.className = "btn sm danger";
        del.textContent = t("common.delete", "Delete");
        del.addEventListener("click", function () {
          kwEntries.splice(idx, 1);
          renderKeywords();
        });
        right.append(bVal, del);
        row.append(left, right);
        box.appendChild(row);
      });
    }

    function renderMacros() {
      var box = qs("#vm-mac-list");
      if (!box) return;
      box.innerHTML = "";
      if (!macrosList.length) {
        box.innerHTML = '<div class="muted">' + esc(t("common.empty", "No items yet")) + "</div>";
        return;
      }
      macrosList.forEach(function (m, idx) {
        var row = document.createElement("div");
        row.className = "row";
        var left = document.createElement("div");
        left.className = "row-label";
        var nm = document.createElement("strong");
        nm.textContent = m.label || m.id || "Macro";
        var meta = document.createElement("span");
        meta.className = "muted mono";
        meta.textContent = (Array.isArray(m.triggers) ? m.triggers.join(", ") : "") + " -> " +
          ((m.action && (m.action.type + ": " + extractActionValue(m.action))) || "");
        left.append(nm, meta);

        var right = document.createElement("div");
        right.className = "ctrl";
        var chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = m.enabled !== false;
        chk.addEventListener("change", async function () {
          m.enabled = Boolean(chk.checked);
          await ctx.safeJson("macro_save_and_sync", JSON.stringify(macrosList));
          if (ctx.refreshState) await ctx.refreshState();
        });
        var editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "btn sm";
        editBtn.textContent = t("macro.btn_edit", "Edit");
        editBtn.addEventListener("click", function () {
          editingMacroId = m.id;
          if (qs("#vm-mac-label")) qs("#vm-mac-label").value = m.label || "";
          if (qs("#vm-mac-triggers")) qs("#vm-mac-triggers").value = Array.isArray(m.triggers) ? m.triggers.join(", ") : "";
          if (qs("#vm-mac-type") && m.action && m.action.type) qs("#vm-mac-type").value = m.action.type;
          if (qs("#vm-mac-value")) qs("#vm-mac-value").value = extractActionValue(m.action);
        });
        var testBtn = document.createElement("button");
        testBtn.type = "button";
        testBtn.className = "btn sm";
        testBtn.textContent = t("studio.voice.macro_test", "Test");
        testBtn.addEventListener("click", async function () {
          var r = await ctx.safeJson("macro_run_test", m.id);
          if (r && r.ok) ctx.toast(r.reply || t("common.success", "Done"), "success");
          else if (r && r.error) ctx.toast(r.error, "error");
        });
        var delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn sm danger";
        delBtn.textContent = t("macro.btn_delete", "Delete");
        delBtn.addEventListener("click", async function () {
          macrosList.splice(idx, 1);
          await ctx.safeJson("macro_save_and_sync", JSON.stringify(macrosList));
          if (ctx.refreshState) await ctx.refreshState();
          if (alive) renderMacros();
        });
        right.append(chk, editBtn, testBtn, delBtn);
        row.append(left, right);
        box.appendChild(row);
      });
    }

    function renderAliases() {
      var box = qs("#vm-al-list");
      if (!box) return;
      box.innerHTML = "";
      var keys = Object.keys(aliasesMap || {});
      if (!keys.length) {
        box.innerHTML = '<div class="muted">' + esc(t("common.empty", "No items yet")) + "</div>";
        return;
      }
      keys.forEach(function (k) {
        var row = document.createElement("div");
        row.className = "row";
        var txt = document.createElement("span");
        txt.textContent = k + " → " + aliasesMap[k];
        var del = document.createElement("button");
        del.type = "button";
        del.className = "btn sm danger";
        del.textContent = t("common.delete", "Delete");
        del.addEventListener("click", async function () {
          delete aliasesMap[k];
          await ctx.safeJson("alias_save_all", JSON.stringify(aliasesMap));
          if (alive) renderAliases();
        });
        row.append(txt, del);
        box.appendChild(row);
      });
    }

    function applyHardwareState(probe) {
      var micCount = Number((probe && probe.micCount) || 0);
      var noMic = micCount === 0;
      var badge = qs("#vm-mic-count-badge");
      if (badge) {
        badge.className = "badge " + (noMic ? "warn" : "ok");
        badge.textContent = t("voice.mic_count", "Microphones: {count}", { count: micCount });
      }
      var warnCard = qs("#vm-no-mic-card");
      if (warnCard && warnCard.classList) {
        warnCard.classList.toggle("hidden", !noMic);
      }
      var sel = qs("#vm-mic-sel");
      if (sel) {
        sel.disabled = noMic;
        sel.innerHTML = '<option value="">' + esc(t("studio.voice.default_mic", "System Default Microphone")) + "</option>";
        if (probe && Array.isArray(probe.devices)) {
          probe.devices.forEach(function (d) {
            var op = document.createElement("option");
            op.value = String(d.index);
            op.textContent = d.name || ("Device " + d.index);
            sel.appendChild(op);
          });
        }
      }
    }

    async function loadAll() {
      var errSlot = qs("#vm-error-slot");
      try {
        var probe = await ctx.safeJson("voice_probe_hardware");
        if (!alive) return;
        applyHardwareState(probe || { micCount: 0, devices: [] });

        var vcfg = await ctx.safeJson("voice_get_settings");
        if (!alive) return;
        if (vcfg) {
          if (qs("#vm-wake-badge")) {
            qs("#vm-wake-badge").className = "badge " + (vcfg.voiceRunning ? "ok" : "warn");
            qs("#vm-wake-badge").textContent = vcfg.voiceRunning
              ? t("studio.voice.wake_running", "Wake: Running")
              : t("studio.voice.wake_stopped", "Wake: Stopped");
          }
          var asrReady = Boolean(vcfg.asr && vcfg.asr.installed);
          if (qs("#vm-asr-badge")) {
            qs("#vm-asr-badge").className = "badge " + (asrReady ? "ok" : "warn");
            qs("#vm-asr-badge").textContent = asrReady
              ? t("studio.voice.asr_ready", "ASR: Ready")
              : t("studio.voice.asr_missing", "ASR: Not Installed");
          }
          if (qs("#vm-tts-badge")) {
            qs("#vm-tts-badge").className = "badge " + (vcfg.ttsEnabled ? "ok" : "");
            qs("#vm-tts-badge").textContent = vcfg.ttsEnabled
              ? t("studio.voice.tts_on", "TTS: {backend}", { backend: vcfg.ttsBackend || "silent" })
              : t("studio.voice.tts_off", "TTS: Off");
          }
          if (qs("#vm-tts-backend-info")) {
            qs("#vm-tts-backend-info").textContent = t("studio.voice.tts_backend", "Detected backend: {backend}", { backend: vcfg.ttsBackend || "silent" });
          }
          if (qs("#vm-mic-sel") && vcfg.deviceIndex != null) qs("#vm-mic-sel").value = String(vcfg.deviceIndex);
          if (qs("#vm-kws-thr")) qs("#vm-kws-thr").value = Number(vcfg.keywordsThreshold != null ? vcfg.keywordsThreshold : 0.25);
          if (qs("#vm-kws-thr-val")) qs("#vm-kws-thr-val").textContent = Number(vcfg.keywordsThreshold != null ? vcfg.keywordsThreshold : 0.25).toFixed(2);
          if (qs("#vm-asr-en")) qs("#vm-asr-en").checked = vcfg.asrEnabled !== false;
          if (qs("#vm-tts-en")) qs("#vm-tts-en").checked = Boolean(vcfg.ttsEnabled);
          if (qs("#vm-tts-vol")) qs("#vm-tts-vol").value = Number(vcfg.ttsVolume != null ? vcfg.ttsVolume : 0.8);
          if (qs("#vm-tts-vol-val")) qs("#vm-tts-vol-val").textContent = Math.round(Number(vcfg.ttsVolume != null ? vcfg.ttsVolume : 0.8) * 100) + "%";
          if (qs("#vm-tts-done")) qs("#vm-tts-done").checked = vcfg.ttsOnCommandDone !== false;
          if (qs("#vm-tts-err")) qs("#vm-tts-err").checked = vcfg.ttsOnError !== false;
          if (qs("#vm-tts-rem")) qs("#vm-tts-rem").checked = Boolean(vcfg.ttsOnRemoteNotify);
        }

        var kwData = await ctx.safeJson("voice_get_keywords");
        if (alive && kwData && Array.isArray(kwData.entries)) {
          kwEntries = kwData.entries;
          renderKeywords();
        }
        var macData = await ctx.safeJson("macro_list");
        if (alive && Array.isArray(macData)) {
          macrosList = macData;
          renderMacros();
        }
        var alData = await ctx.safeJson("alias_list");
        if (alive && alData) {
          aliasesMap = alData;
          renderAliases();
        }
        var histData = await ctx.safeJson("voice_history_list", 100);
        if (alive && qs("#vm-hist-list")) {
          var hl = qs("#vm-hist-list");
          hl.innerHTML = "";
          if (!histData || !histData.length) {
            hl.innerHTML = emptyStateHtml(
              t("voice.history_empty_title", "No voice history yet"),
              t("voice.history_empty_desc", "Say a wake word or run a command and the transcript will show up here."),
              t("voice.history_empty_cta", "Refresh")
            );
            var histCta = hl.querySelector(".empty-state-cta");
            if (histCta) histCta.addEventListener("click", function () { loadAll(); });
          } else {
            histData.forEach(function (h) {
              var row = document.createElement("div");
              row.className = "row";
              var left = document.createElement("span");
              left.textContent = "[" + (h.source || "voice") + "] " + (h.rawText || "");
              var right = document.createElement("span");
              right.className = "muted";
              right.textContent = h.result || "";
              row.append(left, right);
              hl.appendChild(row);
            });
          }
        }
        if (errSlot) errSlot.innerHTML = "";
      } catch (err) {
        if (!alive) return;
        if (errSlot && ctx.renderError) ctx.renderError(errSlot, err.message || String(err), loadAll);
      }
    }

    if (qs("#vm-rescan-mic")) qs("#vm-rescan-mic").addEventListener("click", loadAll);
    if (qs("#vm-kws-thr")) qs("#vm-kws-thr").addEventListener("input", function () {
      if (qs("#vm-kws-thr-val")) qs("#vm-kws-thr-val").textContent = Number(qs("#vm-kws-thr").value).toFixed(2);
    });
    if (qs("#vm-tts-vol")) qs("#vm-tts-vol").addEventListener("input", function () {
      if (qs("#vm-tts-vol-val")) qs("#vm-tts-vol-val").textContent = Math.round(Number(qs("#vm-tts-vol").value) * 100) + "%";
    });
    if (qs("#vm-dl-asr")) qs("#vm-dl-asr").addEventListener("click", async function () {
      var st = await ctx.safeCall("voice_download_asr");
      ctx.toast(String(st || t("common.loading", "Starting…")), "info");
    });
    if (qs("#vm-test-tts")) qs("#vm-test-tts").addEventListener("click", function () {
      ctx.safeCall("voice_test_tts", "");
    });
    if (qs("#vm-save-voice")) qs("#vm-save-voice").addEventListener("click", async function () {
      var devVal = qs("#vm-mic-sel") ? qs("#vm-mic-sel").value : "";
      var patch = {
        deviceIndex: devVal === "" ? null : parseInt(devVal, 10),
        keywordsThreshold: qs("#vm-kws-thr") ? Number(qs("#vm-kws-thr").value) : 0.25,
        asrEnabled: Boolean(qs("#vm-asr-en") && qs("#vm-asr-en").checked),
        ttsEnabled: Boolean(qs("#vm-tts-en") && qs("#vm-tts-en").checked),
        ttsVolume: qs("#vm-tts-vol") ? Number(qs("#vm-tts-vol").value) : 0.8,
        ttsOnCommandDone: Boolean(qs("#vm-tts-done") && qs("#vm-tts-done").checked),
        ttsOnError: Boolean(qs("#vm-tts-err") && qs("#vm-tts-err").checked),
        ttsOnRemoteNotify: Boolean(qs("#vm-tts-rem") && qs("#vm-tts-rem").checked),
      };
      var res = await ctx.safeJson("voice_save_settings_async", JSON.stringify(patch));
      applyReloadFeedback(res);
    });

    if (qs("#vm-kw-conv")) qs("#vm-kw-conv").addEventListener("click", async function () {
      var ph = qs("#vm-kw-phrase") ? qs("#vm-kw-phrase").value.trim() : "";
      if (!ph) return;
      var res = await ctx.safeJson("voice_phrase_to_tokens", ph);
      if (res && res.tokens && qs("#vm-kw-tokens")) qs("#vm-kw-tokens").value = res.tokens;
      else if (res && res.hint) ctx.toast(res.hint, "info");
    });

    if (qs("#vm-kw-add")) qs("#vm-kw-add").addEventListener("click", function () {
      var ph = qs("#vm-kw-phrase") ? qs("#vm-kw-phrase").value.trim() : "";
      var tk = qs("#vm-kw-tokens") ? qs("#vm-kw-tokens").value.trim() : "";
      var bs = qs("#vm-kw-boost") ? Number(qs("#vm-kw-boost").value || 1.0) : 1.0;
      if (!ph || !tk) return;
      kwEntries.push({ phrase: ph, tokens: tk, boost: bs, enabled: true });
      if (qs("#vm-kw-phrase")) qs("#vm-kw-phrase").value = "";
      if (qs("#vm-kw-tokens")) qs("#vm-kw-tokens").value = "";
      renderKeywords();
    });

    if (qs("#vm-kw-save")) qs("#vm-kw-save").addEventListener("click", async function () {
      var res = await ctx.safeJson("voice_save_keywords_async", JSON.stringify(kwEntries));
      applyReloadFeedback(res);
    });

    if (qs("#vm-macro-new")) qs("#vm-macro-new").addEventListener("click", function () {
      editingMacroId = null;
      if (qs("#vm-mac-label")) qs("#vm-mac-label").value = "";
      if (qs("#vm-mac-triggers")) qs("#vm-mac-triggers").value = "";
      if (qs("#vm-mac-value")) qs("#vm-mac-value").value = "";
    });

    if (qs("#vm-mac-save")) qs("#vm-mac-save").addEventListener("click", async function () {
      var label = qs("#vm-mac-label") ? qs("#vm-mac-label").value.trim() : "";
      var trigRaw = qs("#vm-mac-triggers") ? qs("#vm-mac-triggers").value : "";
      var triggers = trigRaw.split(/[,，]/).map(function (s) { return s.trim(); }).filter(Boolean);
      var actType = qs("#vm-mac-type") ? qs("#vm-mac-type").value : "open_url";
      var actVal = qs("#vm-mac-value") ? qs("#vm-mac-value").value.trim() : "";
      if (!label || !triggers.length || !actVal) return;

      var item = {
        id: editingMacroId || ("macro_" + Date.now()),
        label: label,
        triggers: triggers,
        action: buildMacroAction(actType, actVal),
        enabled: true,
      };
      var replaced = false;
      macrosList = macrosList.map(function (m) {
        if (m.id === item.id) { replaced = true; return item; }
        return m;
      });
      if (!replaced) macrosList.push(item);
      editingMacroId = null;

      var res = await ctx.safeJson("macro_save_and_sync", JSON.stringify(macrosList));
      if (res && res.ok) ctx.toast(t("macro.saved_synced", "Macro saved & synced to phone"), "success");
      else if (res && res.error) ctx.toast(res.error, "error");
      if (ctx.refreshState) await ctx.refreshState();
      if (alive) renderMacros();
    });

    if (qs("#vm-macro-sync")) qs("#vm-macro-sync").addEventListener("click", async function () {
      await ctx.safeCall("macro_sync_now");
      ctx.toast(t("studio.voice.macro_synced", "Macros synced to phone."), "success");
    });

    if (qs("#vm-hist-clear")) qs("#vm-hist-clear").addEventListener("click", async function () {
      await ctx.safeCall("voice_history_clear");
      if (alive && qs("#vm-hist-list")) {
        var hlBox = qs("#vm-hist-list");
        hlBox.innerHTML = emptyStateHtml(
          t("voice.history_empty_title", "No voice history yet"),
          t("voice.history_empty_desc", "Say a wake word or run a command and the transcript will show up here."),
          t("voice.history_empty_cta", "Refresh")
        );
        var cta = hlBox.querySelector(".empty-state-cta");
        if (cta) cta.addEventListener("click", function () { loadAll(); });
      }
    });

    if (qs("#vm-al-add")) qs("#vm-al-add").addEventListener("click", async function () {
      var h = qs("#vm-al-heard") ? qs("#vm-al-heard").value.trim() : "";
      var c = qs("#vm-al-canon") ? qs("#vm-al-canon").value.trim() : "";
      if (!h || !c) return;
      aliasesMap[h] = c;
      await ctx.safeJson("alias_save_all", JSON.stringify(aliasesMap));
      if (qs("#vm-al-heard")) qs("#vm-al-heard").value = "";
      if (qs("#vm-al-canon")) qs("#vm-al-canon").value = "";
      if (alive) renderAliases();
    });

    loadAll();

    // Live VU meter polling at 100ms; cleared reliably in unmount()
    var vuTimer = setInterval(async function () {
      if (!alive || !ctx.safeJson) return;
      try {
        var lvl = await ctx.safeJson("voice_get_level");
        if (!alive || !lvl) return;
        var pct = Math.min(100, Math.max(0, Math.round(Number(lvl.rms || 0) * 400)));
        if (qs("#vm-vu-bar")) qs("#vm-vu-bar").style.width = pct + "%";
        if (qs("#vm-vu-db")) qs("#vm-vu-db").textContent = Math.round(Number(lvl.db != null ? lvl.db : -60)) + " dB";
      } catch (_) {}
    }, 100);

    return function unmount() {
      alive = false;
      clearInterval(vuTimer);
      stopReloadPoll();
    };
  }

  return {
    id: "voice-macros",
    order: 30,
    icon: "🎙",
    titleKey: "nav.voice_macros",
    title: "Voice & Macros",
    buildMacroAction: buildMacroAction,
    render: renderPage,
    mount: mountPage,
  };
});
