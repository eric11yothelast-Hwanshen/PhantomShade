/* PhantomShade Voice & Macro Studio frontend logic (#29-#37). */
(function () {
  "use strict";

  const state = {
    keywords: [],
    macros: [],
    aliases: {},
    history: [],
    vuTimer: null,
  };

  function api() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = String(msg || "");
    el.classList.remove("hidden");
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add("hidden"), 3200);
  }

  function setChip(id, text, on) {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
    el.classList.toggle("on", Boolean(on));
    el.classList.toggle("off", !on);
  }

  async function loadDevices() {
    const bridge = api();
    if (!bridge || !bridge.voice_list_devices) return;
    const sel = document.getElementById("mic-select");
    const list = JSON.parse(await bridge.voice_list_devices());
    sel.innerHTML = "";
    const defOpt = document.createElement("option");
    defOpt.value = "default";
    defOpt.textContent = "System Default Microphone";
    sel.appendChild(defOpt);
    for (const d of list) {
      const opt = document.createElement("option");
      opt.value = String(d.index);
      opt.textContent = `[${d.index}] ${d.name} (${d.channels}ch)`;
      sel.appendChild(opt);
    }
  }

  async function loadVoiceSettings() {
    const bridge = api();
    if (!bridge || !bridge.voice_get_settings) return;
    const cfg = JSON.parse(await bridge.voice_get_settings());
    const sel = document.getElementById("mic-select");
    sel.value = cfg.deviceIndex == null ? "default" : String(cfg.deviceIndex);

    const th = Number(cfg.keywordsThreshold ?? 0.25);
    document.getElementById("kws-threshold").value = th.toFixed(2);
    document.getElementById("kws-threshold-val").textContent = th.toFixed(2);
    document.getElementById("asr-enabled").checked = Boolean(cfg.asrEnabled);

    document.getElementById("tts-enabled").checked = Boolean(cfg.ttsEnabled);
    const volPct = Math.round(Number(cfg.ttsVolume ?? 0.85) * 100);
    document.getElementById("tts-volume").value = String(volPct);
    document.getElementById("tts-volume-val").textContent = `${volPct}%`;
    document.getElementById("tts-on-done").checked = Boolean(cfg.ttsOnCommandDone);
    document.getElementById("tts-on-error").checked = Boolean(cfg.ttsOnError);
    document.getElementById("tts-on-remote").checked = Boolean(cfg.ttsOnRemoteNotify);
    document.getElementById("tts-backend").textContent = cfg.ttsBackend || "silent";

    setChip("chip-kws", cfg.voiceRunning ? "Wake: Running" : "Wake: Stopped", cfg.voiceRunning);
    const asrReady = Boolean(cfg.asr && cfg.asr.installed);
    setChip("chip-asr", asrReady ? "ASR: Ready" : "ASR: Not Installed", asrReady);
    setChip("chip-tts", cfg.ttsEnabled ? `TTS: ${cfg.ttsBackend || "on"}` : "TTS: Off", cfg.ttsEnabled);
  }

  async function saveVoiceSettings(patch) {
    const bridge = api();
    if (!bridge || !bridge.voice_save_settings) return;
    const res = JSON.parse(await bridge.voice_save_settings(JSON.stringify(patch)));
    if (res.ok) {
      showToast(res.restarted ? "Voice settings saved & spotter restarted." : "Voice settings saved.");
      await loadVoiceSettings();
    } else {
      showToast(`Save failed: ${res.error || "unknown"}`);
    }
  }

  function startVuPolling() {
    if (state.vuTimer) clearInterval(state.vuTimer);
    state.vuTimer = setInterval(async () => {
      const bridge = api();
      if (!bridge || !bridge.voice_get_level) return;
      try {
        const lv = JSON.parse(await bridge.voice_get_level());
        const db = Number(lv.db ?? -60);
        const pct = Math.max(0, Math.min(100, ((db + 60) / 60) * 100));
        document.getElementById("vu-bar").style.width = `${pct.toFixed(1)}%`;
        document.getElementById("vu-db").textContent = `${db.toFixed(1)} dB`;
      } catch (_err) {
        // ignore transient polling errors
      }
    }, 100);
  }

  // ── Wake Word Editor (#31) ─────────────────────────────────
  async function loadKeywords() {
    const bridge = api();
    if (!bridge || !bridge.voice_get_keywords) return;
    const res = JSON.parse(await bridge.voice_get_keywords());
    state.keywords = Array.isArray(res.entries) ? res.entries : [];
    renderKeywords();
  }

  function renderKeywords() {
    const tbody = document.getElementById("kw-tbody");
    tbody.innerHTML = "";
    state.keywords.forEach((item, idx) => {
      const tr = document.createElement("tr");

      const tdOn = document.createElement("td");
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.checked = item.enabled !== false;
      chk.addEventListener("change", () => { item.enabled = chk.checked; });
      tdOn.appendChild(chk);

      const tdPhrase = document.createElement("td");
      tdPhrase.textContent = item.phrase || "(none)";

      const tdTokens = document.createElement("td");
      tdTokens.className = "mono";
      tdTokens.textContent = item.tokens || "";

      const tdBoost = document.createElement("td");
      tdBoost.className = "mono";
      tdBoost.textContent = item.boost != null ? String(item.boost) : "-";

      const tdAct = document.createElement("td");
      const delBtn = document.createElement("button");
      delBtn.className = "btn sm danger";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", () => {
        state.keywords.splice(idx, 1);
        renderKeywords();
      });
      tdAct.appendChild(delBtn);

      tr.append(tdOn, tdPhrase, tdTokens, tdBoost, tdAct);
      tbody.appendChild(tr);
    });
  }

  // ── Macro Studio (#35, #36) ────────────────────────────────
  async function loadMacros() {
    const bridge = api();
    if (!bridge || !bridge.macro_list) return;
    state.macros = JSON.parse(await bridge.macro_list());
    renderMacros();
  }

  function describeAction(action) {
    if (!action) return "";
    const t = action.type || "";
    const detail = action.path || action.url || action.keys || action.script || "";
    return `${t}: ${String(detail).slice(0, 48)}`;
  }

  function renderMacros() {
    const tbody = document.getElementById("macro-tbody");
    tbody.innerHTML = "";
    state.macros.forEach((m, idx) => {
      const tr = document.createElement("tr");

      const tdOn = document.createElement("td");
      const chk = document.createElement("input");
      chk.type = "checkbox";
      chk.checked = m.enabled !== false;
      chk.addEventListener("change", async () => {
        m.enabled = chk.checked;
        await persistMacros();
      });
      tdOn.appendChild(chk);

      const tdLabel = document.createElement("td");
      tdLabel.textContent = m.label || m.id;

      const tdTrig = document.createElement("td");
      tdTrig.textContent = (m.triggers || []).join(", ");

      const tdAct = document.createElement("td");
      tdAct.className = "mono";
      tdAct.textContent = describeAction(m.action);

      const tdBtns = document.createElement("td");
      const up = document.createElement("button");
      up.className = "btn sm";
      up.textContent = "↑";
      up.addEventListener("click", async () => {
        if (idx === 0) return;
        const tmp = state.macros[idx - 1];
        state.macros[idx - 1] = state.macros[idx];
        state.macros[idx] = tmp;
        await persistMacros();
      });

      const dn = document.createElement("button");
      dn.className = "btn sm";
      dn.textContent = "↓";
      dn.addEventListener("click", async () => {
        if (idx >= state.macros.length - 1) return;
        const tmp = state.macros[idx + 1];
        state.macros[idx + 1] = state.macros[idx];
        state.macros[idx] = tmp;
        await persistMacros();
      });

      const runBtn = document.createElement("button");
      runBtn.className = "btn sm";
      runBtn.textContent = "Test";
      runBtn.addEventListener("click", async () => {
        const bridge = api();
        if (!bridge || !bridge.macro_run_test) return;
        const res = JSON.parse(await bridge.macro_run_test(m.id));
        showToast(res.reply || res.error || "Done");
      });

      const delBtn = document.createElement("button");
      delBtn.className = "btn sm danger";
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", async () => {
        state.macros.splice(idx, 1);
        await persistMacros();
      });

      tdBtns.append(up, dn, runBtn, delBtn);
      tr.append(tdOn, tdLabel, tdTrig, tdAct, tdBtns);
      tbody.appendChild(tr);
    });
  }

  async function persistMacros() {
    const bridge = api();
    if (!bridge || !bridge.macro_save_all) return;
    const res = JSON.parse(await bridge.macro_save_all(JSON.stringify(state.macros)));
    if (res.ok) {
      state.macros = res.macros || [];
      renderMacros();
      showToast("Macros saved & synced to connected phones.");
    } else {
      showToast(`Macro save failed: ${res.error || "unknown"}`);
    }
  }

  // ── History & Aliases (#37) ────────────────────────────────
  async function loadHistoryAndAliases() {
    const bridge = api();
    if (!bridge) return;
    if (bridge.voice_history_list) {
      state.history = JSON.parse(await bridge.voice_history_list(100));
      renderHistory();
    }
    if (bridge.alias_list) {
      state.aliases = JSON.parse(await bridge.alias_list());
      renderAliases();
    }
  }

  function renderHistory() {
    const tbody = document.getElementById("hist-tbody");
    tbody.innerHTML = "";
    const items = state.history.slice().reverse();
    for (const h of items) {
      const tr = document.createElement("tr");
      const dt = new Date(h.ts || 0);
      const tdTs = document.createElement("td");
      tdTs.className = "mono";
      tdTs.textContent = isNaN(dt.getTime()) ? "-" : dt.toLocaleTimeString();

      const tdSrc = document.createElement("td");
      tdSrc.textContent = h.source || "";

      const tdRaw = document.createElement("td");
      tdRaw.textContent = h.rawText || "";

      const tdRes = document.createElement("td");
      tdRes.textContent = String(h.result || "").slice(0, 60);

      const tdFix = document.createElement("td");
      const btn = document.createElement("button");
      btn.className = "btn sm";
      btn.textContent = "Add Alias";
      btn.addEventListener("click", () => {
        document.getElementById("alias-heard").value = h.rawText || "";
        document.getElementById("alias-target").focus();
      });
      tdFix.appendChild(btn);

      tr.append(tdTs, tdSrc, tdRaw, tdRes, tdFix);
      tbody.appendChild(tr);
    }
  }

  function renderAliases() {
    const tbody = document.getElementById("alias-tbody");
    tbody.innerHTML = "";
    for (const [heard, canonical] of Object.entries(state.aliases)) {
      const tr = document.createElement("tr");
      const tdH = document.createElement("td");
      tdH.textContent = heard;
      const tdC = document.createElement("td");
      tdC.textContent = canonical;
      const tdDel = document.createElement("td");
      const del = document.createElement("button");
      del.className = "btn sm danger";
      del.textContent = "×";
      del.addEventListener("click", async () => {
        delete state.aliases[heard];
        const bridge = api();
        if (bridge && bridge.alias_save_all) {
          await bridge.alias_save_all(JSON.stringify(state.aliases));
          renderAliases();
        }
      });
      tdDel.appendChild(del);
      tr.append(tdH, tdC, tdDel);
      tbody.appendChild(tr);
    }
  }

  function bindEvents() {
    document.getElementById("btn-refresh-mics").addEventListener("click", loadDevices);
    document.getElementById("kws-threshold").addEventListener("input", (e) => {
      document.getElementById("kws-threshold-val").textContent = Number(e.target.value).toFixed(2);
    });
    document.getElementById("tts-volume").addEventListener("input", (e) => {
      document.getElementById("tts-volume-val").textContent = `${e.target.value}%`;
    });

    document.getElementById("btn-save-voice").addEventListener("click", () => {
      const devVal = document.getElementById("mic-select").value;
      saveVoiceSettings({
        deviceIndex: devVal === "default" ? null : Number(devVal),
        keywordsThreshold: Number(document.getElementById("kws-threshold").value),
        asrEnabled: document.getElementById("asr-enabled").checked,
        ttsEnabled: document.getElementById("tts-enabled").checked,
        ttsVolume: Number(document.getElementById("tts-volume").value) / 100.0,
        ttsOnCommandDone: document.getElementById("tts-on-done").checked,
        ttsOnError: document.getElementById("tts-on-error").checked,
        ttsOnRemoteNotify: document.getElementById("tts-on-remote").checked,
      });
    });

    document.getElementById("btn-download-asr").addEventListener("click", async () => {
      const bridge = api();
      if (!bridge || !bridge.voice_download_asr) return;
      const status = await bridge.voice_download_asr();
      showToast(status === "started" ? "Downloading ASR + Silero VAD models..." : `Download status: ${status}`);
    });

    document.getElementById("btn-test-tts").addEventListener("click", async () => {
      const bridge = api();
      if (!bridge || !bridge.voice_test_tts) return;
      const ok = await bridge.voice_test_tts("PhantomShade offline voice feedback is active.");
      showToast(ok ? "TTS test triggered." : "TTS is disabled, in DND, or no backend available.");
    });

    document.getElementById("btn-kw-convert").addEventListener("click", async () => {
      const bridge = api();
      const phrase = document.getElementById("kw-phrase").value.trim();
      if (!bridge || !bridge.voice_phrase_to_tokens || !phrase) return;
      const res = JSON.parse(await bridge.voice_phrase_to_tokens(phrase));
      if (res.ok) {
        document.getElementById("kw-tokens").value = res.tokens;
        document.getElementById("kw-hint").textContent = `Generated: ${res.tokens} @${phrase}`;
      } else {
        document.getElementById("kw-hint").textContent = `${res.hint} Example: ${res.example}`;
      }
    });

    document.getElementById("btn-kw-add").addEventListener("click", async () => {
      const phrase = document.getElementById("kw-phrase").value.trim();
      let tokens = document.getElementById("kw-tokens").value.trim();
      const boostRaw = document.getElementById("kw-boost").value.trim();
      if (!tokens && phrase && api() && api().voice_phrase_to_tokens) {
        const conv = JSON.parse(await api().voice_phrase_to_tokens(phrase));
        if (!conv.ok) {
          document.getElementById("kw-hint").textContent = `${conv.hint} Example: ${conv.example}`;
          return;
        }
        tokens = conv.tokens;
      }
      if (!tokens) {
        showToast("Enter a trigger phrase or pinyin tokens first.");
        return;
      }
      state.keywords.push({
        phrase,
        tokens,
        boost: boostRaw ? Number(boostRaw) : null,
        enabled: true,
      });
      document.getElementById("kw-phrase").value = "";
      document.getElementById("kw-tokens").value = "";
      document.getElementById("kw-boost").value = "";
      renderKeywords();
    });

    document.getElementById("btn-kw-save").addEventListener("click", async () => {
      const bridge = api();
      if (!bridge || !bridge.voice_save_keywords) return;
      const res = JSON.parse(await bridge.voice_save_keywords(JSON.stringify(state.keywords)));
      if (res.ok) {
        state.keywords = res.entries || [];
        renderKeywords();
        showToast(res.restarted ? "Keywords saved & hot-reloaded." : "Keywords saved.");
      } else {
        showToast(`Save failed: ${res.error || "unknown"}`);
      }
    });

    document.getElementById("btn-macro-add").addEventListener("click", async () => {
      const label = document.getElementById("macro-label").value.trim();
      const trigStr = document.getElementById("macro-triggers").value.trim();
      const type = document.getElementById("macro-type").value;
      const val = document.getElementById("macro-value").value.trim();
      if (!trigStr || !val) {
        showToast("Triggers and action value are required.");
        return;
      }
      const action = { type };
      if (type === "launch_exe") action.path = val;
      else if (type === "open_url") action.url = val;
      else if (type === "send_hotkey") action.keys = val;
      else if (type === "webhook") { action.url = val; action.method = "POST"; }
      else action.script = val;

      state.macros.push({
        id: `macro-${Date.now().toString(36)}`,
        label: label || trigStr.split(",")[0].trim(),
        triggers: trigStr.split(",").map((s) => s.trim()).filter(Boolean),
        action,
        enabled: true,
      });
      document.getElementById("macro-label").value = "";
      document.getElementById("macro-triggers").value = "";
      document.getElementById("macro-value").value = "";
      await persistMacros();
    });

    document.getElementById("btn-macro-sync").addEventListener("click", async () => {
      const bridge = api();
      if (!bridge || !bridge.macro_sync_now) return;
      const ok = await bridge.macro_sync_now();
      showToast(ok ? "Synced macros to phone." : "No phone connected.");
    });

    document.getElementById("btn-alias-add").addEventListener("click", async () => {
      const heard = document.getElementById("alias-heard").value.trim();
      const target = document.getElementById("alias-target").value.trim();
      if (!heard || !target) return;
      const bridge = api();
      if (!bridge || !bridge.alias_add) return;
      const res = JSON.parse(await bridge.alias_add(heard, target));
      if (res.ok) {
        state.aliases = res.aliases || {};
        document.getElementById("alias-heard").value = "";
        document.getElementById("alias-target").value = "";
        renderAliases();
        showToast(`Alias added: ${heard} -> ${target}`);
      }
    });

    document.getElementById("btn-hist-refresh").addEventListener("click", loadHistoryAndAliases);
    document.getElementById("btn-hist-clear").addEventListener("click", async () => {
      const bridge = api();
      if (!bridge || !bridge.voice_history_clear) return;
      await bridge.voice_history_clear();
      state.history = [];
      renderHistory();
      showToast("Voice history cleared.");
    });
  }

  async function init() {
    bindEvents();
    await loadDevices();
    await loadVoiceSettings();
    await loadKeywords();
    await loadMacros();
    await loadHistoryAndAliases();
    startVuPolling();
  }

  window.addEventListener("pywebviewready", init);
  if (document.readyState === "complete") {
    if (api()) init();
  } else {
    window.addEventListener("DOMContentLoaded", () => { if (api()) init(); });
  }
})();
