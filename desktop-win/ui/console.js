/* PhantomShade Console - control center logic (plain JS)
 *
 * v0.7.0 (Shell 4):
 * - #42 Persistent SQLite notification center: search box, source chips, JSON export
 * - #43 / #44 Command Palette & Mini Control Dock triggers + disconnect phone
 * - #45 Desktop i18n (en / zh-TW) live re-render via data-i18n
 * - #46 Dark / Light / System themes + custom accent color
 * - #47 Live Diagnostics grid + redacted ZIP export
 * - #48 AI Agent Hooks wizard (detect, preview, backup + install, simulated test)
 * - #50 Enhanced Updates card (safe Markdown renderer, asset size, SHA-256 badge)
 * - Rule 3 Dynamic Tools (Extensions) card from api.list_ext_windows()
 */
"use strict";

function escapeHtml(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/* #50: Minimal safe Markdown renderer for GitHub Release notes.
 * Escapes ALL HTML first to prevent XSS, then converts headings, lists,
 * bold text, inline code, and https:// links.
 */
function renderReleaseMarkdown(md) {
  const escaped = escapeHtml(md || "");
  const lines = escaped.split(/\r?\n/);
  let out = [];
  let inList = false;

  function inlineFmt(text) {
    return text
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\[([^\]]+)\]\((https:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  }

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const mHead = line.match(/^(#{1,4})\s+(.+)$/);
    const mList = line.match(/^\s*[-*]\s+(.+)$/);
    if (mHead) {
      if (inList) { out.push("</ul>"); inList = false; }
      const tag = mHead[1].length <= 2 ? "h3" : "h4";
      out.push("<" + tag + ">" + inlineFmt(mHead[2]) + "</" + tag + ">");
    } else if (mList) {
      if (!inList) { out.push("<ul>"); inList = true; }
      out.push("<li>" + inlineFmt(mList[1]) + "</li>");
    } else {
      if (inList) { out.push("</ul>"); inList = false; }
      if (line.trim()) {
        out.push("<div>" + inlineFmt(line) + "</div>");
      } else {
        out.push("<br/>");
      }
    }
  }
  if (inList) out.push("</ul>");
  return out.join("");
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { escapeHtml: escapeHtml, renderReleaseMarkdown: renderReleaseMarkdown };
}

if (typeof window !== "undefined" && typeof document !== "undefined") {
  (function () {
    const $ = function (id) { return document.getElementById(id); };
    const api = function () { return window.pywebview ? window.pywebview.api : null; };

    let about = null;
    let histFilter = "all";
    let histSource = "all";
    let histQuery = "";
    let cmdHistory = [];
    let cmdHistoryIndex = -1;
    let updateState = { phase: "idle" };
    let lastHistoryKey = "";
    let lastToolsKey = "";
    let ttlDragging = false;
    let i18nDict = {};
    let currentLocale = "en";
    let pendingHookAgentId = "";

    function t(key, fallback) {
      return (i18nDict && i18nDict[key]) || fallback || key;
    }

    function show(el, visible) {
      if (!el) return;
      el.classList.toggle("hidden", !visible);
    }

    function setOpt(id, active) {
      const el = $(id);
      if (el) el.classList.toggle("active", !!active);
    }

    function bind(id, fn) {
      const el = $(id);
      if (el) el.addEventListener("click", fn);
    }

    /* ── #45 i18n ─────────────────────────────── */
    function applyTranslations() {
      document.querySelectorAll("[data-i18n]").forEach(function (el) {
        const key = el.getAttribute("data-i18n");
        if (key && i18nDict[key]) el.textContent = i18nDict[key];
      });
      document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
        const key = el.getAttribute("data-i18n-placeholder");
        if (key && i18nDict[key]) el.setAttribute("placeholder", i18nDict[key]);
      });
    }

    async function loadLocale(loc) {
      const a = api();
      if (!a) return;
      try {
        i18nDict = JSON.parse(await a.get_i18n_bundle(loc || "")) || {};
        currentLocale = loc || currentLocale;
        applyTranslations();
      } catch (e) { /* keep fallback */ }
    }

    /* ── #46 Theme + Accent ───────────────────── */
    const darkMq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    function applyTheme(mode, accent) {
      let resolved = mode || "dark";
      if (resolved === "system") {
        resolved = (darkMq && !darkMq.matches) ? "light" : "dark";
      }
      document.documentElement.setAttribute("data-theme", resolved === "light" ? "light" : "dark");
      if (accent && /^#[0-9a-fA-F]{6}$/.test(accent)) {
        document.documentElement.style.setProperty("--accent", accent);
        if ($("theme-accent") && document.activeElement !== $("theme-accent")) {
          $("theme-accent").value = accent;
        }
        if ($("theme-accent-val")) $("theme-accent-val").textContent = accent;
      }
    }
    if (darkMq && darkMq.addEventListener) {
      darkMq.addEventListener("change", function () {
        if (about && about.theme === "system") applyTheme("system", about.accent);
      });
    }

    /* ── refresh ──────────────────────────────── */
    async function refresh() {
      const a = api();
      if (!a || document.hidden) return;
      try {
        about = JSON.parse(await a.get_about());
        if (about.locale && about.locale !== currentLocale) {
          await loadLocale(about.locale);
        }
        applyTheme(about.theme || "dark", about.accent || "#2563eb");
        renderStatus();
        renderExtTools();
        await renderHistory();
        try { updateState = JSON.parse(await a.get_update_state()); } catch (e) { /* keep */ }
        renderUpdateState();
      } catch (e) { /* bridge not ready yet */ }
    }

    function renderStatus() {
      if (!about) return;
      $("ver").textContent = "v" + about.version;
      $("about-ver").textContent = "v" + about.version + (about.channel === "beta" ? " (beta)" : "");
      if ($("hotkey-label")) $("hotkey-label").textContent = about.hotkeyLabel || "Alt+Space";

      const voice = $("st-voice");
      voice.textContent = "Voice: " + (about.voiceRunning ? "running" : "off");
      voice.className = "chip-status " + (about.voiceRunning ? "on" : "off");
      $("voice-status").textContent = about.voiceRunning ? "running ✅" : "not started";
      $("voice-note").textContent = about.voiceRunning
        ? "Wake word listening. Change the phrase in models/keywords.txt."
        : "Needs the sherpa-onnx model (~38 MB). Download it with the button above.";

      const link = $("st-link");
      link.textContent = "Link: " + (about.wsEnabled ? "port " + about.wsPort + " (" + (about.clientCount || 0) + ")" : "disabled");
      link.className = "chip-status " + (about.wsEnabled ? "on" : "off");
      $("ws-port").textContent = about.wsEnabled ? about.wsPort : "disabled";
      $("pair-ip").textContent = about.lanIp ? about.lanIp + ":" + about.wsPort : "-";

      const tray = $("st-tray");
      tray.textContent = "Tray: " + (about.hasTray ? "available" : "unavailable");
      tray.className = "chip-status " + (about.hasTray ? "on" : "off");

      setOpt("ch-stable", about.channel !== "beta"); setOpt("ch-beta", about.channel === "beta");
      setOpt("ac-on", about.autoCheck); setOpt("ac-off", !about.autoCheck);
      setOpt("ad-on", about.autoDownload); setOpt("ad-off", !about.autoDownload);
      setOpt("dnd-on", about.dnd); setOpt("dnd-off", !about.dnd);
      setOpt("clip-on", about.clipboardSync); setOpt("clip-off", !about.clipboardSync);
      setOpt("as-on", about.autostart); setOpt("as-off", !about.autostart);
      setOpt("cs-on", about.consoleOnStart); setOpt("cs-off", !about.consoleOnStart);
      setOpt("sp-on", about.splash !== false); setOpt("sp-off", about.splash === false);
      setOpt("pet-s", about.petScale === 0.8); setOpt("pet-m", about.petScale === 1); setOpt("pet-l", about.petScale === 1.2);

      setOpt("th-dark", (about.theme || "dark") === "dark");
      setOpt("th-light", about.theme === "light");
      setOpt("th-system", about.theme === "system");
      setOpt("lang-en", (about.locale || "en") === "en");
      setOpt("lang-zh", about.locale === "zh-TW");

      setOpt("hf-all", histFilter === "all"); setOpt("hf-success", histFilter === "success");
      setOpt("hf-warn", histFilter === "warn"); setOpt("hf-error", histFilter === "error");
      setOpt("hs-all", histSource === "all"); setOpt("hs-agent", histSource === "agent-hook");
      setOpt("hs-voice", histSource === "voice"); setOpt("hs-phone", histSource === "phone");
      setOpt("hs-system", histSource === "system");

      if (!ttlDragging && document.activeElement !== $("ttl")) {
        if ($("ttl").value !== String(about.bubbleTtl)) $("ttl").value = about.bubbleTtl;
        $("ttl-val").textContent = about.bubbleTtl + "s";
      }
    }

    /* ── Rule 3: Dynamic Tools (Extensions) ───── */
    function renderExtTools() {
      const box = $("ext-tools-list");
      if (!box || !about) return;
      const list = Array.isArray(about.extWindows) ? about.extWindows : [];
      const key = JSON.stringify(list);
      if (key === lastToolsKey) return;
      lastToolsKey = key;
      if (!list.length) {
        box.innerHTML = "<span class='muted'>" + escapeHtml(t("tools.empty", "No extension windows registered yet.")) + "</span>";
        return;
      }
      box.innerHTML = list.map(function (ew) {
        return "<button class='btn' data-ext-id='" + escapeHtml(ew.id) + "'>🧩 " + escapeHtml(ew.title || ew.id) + "</button>";
      }).join("");
    }

    if ($("ext-tools-list")) {
      $("ext-tools-list").addEventListener("click", function (e) {
        const btn = e.target.closest("button[data-ext-id]");
        if (!btn) return;
        const a = api();
        if (a) a.open_ext_window(btn.getAttribute("data-ext-id"));
      });
    }

    /* ── #50 self-update card ─────────────────── */
    function renderUpdateState() {
      const st = updateState || { phase: "idle" };
      const badge = $("st-update");
      const prog = $("upd-progress");
      const fill = $("upd-progress-fill");
      const label = $("upd-progress-label");
      const cancelBtn = $("upd-cancel");
      const applyRow = $("upd-apply-row");
      const shaBadge = $("upd-sha-badge");
      const dlBtn = $("upd-dl");

      const showBadge = st.phase === "downloading" || st.phase === "ready" || st.phase === "applying";
      show(badge, showBadge);
      badge.textContent = st.phase === "ready"
        ? t("header.update_ready", "🔔 Update ready!")
        : t("header.updating", "🔔 Updating...");

      if (st.phase === "downloading" || st.phase === "applying") {
        show(prog, true);
        fill.style.width = (st.progress || 0) + "%";
        const mb = st.downloadedBytes ? (st.downloadedBytes / 1048576).toFixed(1) : "0";
        const total = st.totalBytes ? (st.totalBytes / 1048576).toFixed(1) : "?";
        label.textContent = "⬇ Downloading " + (st.version || "") + " ... " +
          (st.progress || 0) + "% (" + mb + " / " + total + " MB)";
        show(cancelBtn, st.phase === "downloading");
        dlBtn.disabled = true;
        show(applyRow, false);
      } else if (st.phase === "ready") {
        show(prog, false);
        show(cancelBtn, false);
        dlBtn.disabled = true;
        show(applyRow, true);
        if (shaBadge) {
          shaBadge.textContent = st.sha256Verified === true
            ? t("upd.sha_verified", "SHA-256 verified ✓")
            : (st.sha256Verified === false ? t("upd.sha_failed", "SHA-256 failed ✗") : "");
        }
        $("upd-apply").textContent = t("upd.apply_btn", "🔁 Restart to Update") + (st.version ? " (" + st.version + ")" : "");
      } else if (st.phase === "error") {
        show(prog, false);
        show(cancelBtn, false);
        dlBtn.disabled = false;
        show(applyRow, false);
        const box = $("upd-result");
        box.className = "result bad";
        box.textContent = "⚠ " + (st.error || "Update failed.");
      } else {
        show(prog, false);
        show(cancelBtn, false);
        dlBtn.disabled = false;
        show(applyRow, false);
      }
    }

    /* ── #42 notification center ──────────────── */
    async function renderHistory() {
      const a = api();
      if (!a) return;
      let items = [];
      try {
        items = JSON.parse(await a.get_history(histQuery, histSource === "all" ? "" : histSource, 200)) || [];
      } catch (e) { return; }
      const box = $("history");
      const filtered = histFilter === "all" ? items : items.filter(function (it) {
        return (it.level || "info") === histFilter;
      });
      const key = histFilter + "|" + histSource + "|" + histQuery + "|" + filtered.length + "|" +
        (filtered.length ? filtered[filtered.length - 1].ts + ":" + filtered[filtered.length - 1].text : "");
      if (key === lastHistoryKey) return;
      lastHistoryKey = key;
      const scroll = box.scrollTop;
      if (!filtered.length) {
        box.innerHTML =
          "<div class='empty-state'>" +
          "  <div class='empty-state-art' aria-hidden='true'>" +
          "    <svg viewBox='0 0 96 72' fill='none' stroke='currentColor' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>" +
          "      <path d='M30 48V34a18 18 0 0 1 36 0v14l6 8H24l6-8Z' opacity='0.65'/>" +
          "      <path d='M42 58a6 6 0 0 0 12 0' opacity='0.9'/>" +
          "      <path d='M74 22l3-3M22 22l-3-3' opacity='0.55'/>" +
          "    </svg>" +
          "  </div>" +
          "  <h4>" + escapeHtml(t("notif.empty_title", "All quiet here")) + "</h4>" +
          "  <p>" + escapeHtml(t("notif.empty", "No notifications found. Send a test bubble to preview the center.")) + "</p>" +
          "  <button type='button' class='btn sm primary empty-state-cta'>" + escapeHtml(t("notif.empty_cta", "Send a test notification")) + "</button>" +
          "</div>";
        var emptyCta = box.querySelector(".empty-state-cta");
        if (emptyCta) emptyCta.addEventListener("click", function () {
          var testBtn = $("hist-test");
          if (testBtn) testBtn.click();
        });
        return;
      }
      let html = "";
      filtered.slice().reverse().forEach(function (it) {
        const dt = new Date(it.ts);
        const pad = function (n) { return String(n).padStart(2, "0"); };
        const stamp = dt.getFullYear() + "-" + pad(dt.getMonth() + 1) + "-" + pad(dt.getDate()) +
          " " + pad(dt.getHours()) + ":" + pad(dt.getMinutes()) + ":" + pad(dt.getSeconds());
        html += "<div class='hist-line' data-level='" + escapeHtml(it.level || "info") + "'>" +
          "<span class='t'>" + stamp + "</span>" +
          "<span class='src'>" + escapeHtml(it.source || "system") + "</span>" +
          "<span class='lv'>" + escapeHtml(it.level || "info") + "</span>" +
          escapeHtml(it.text == null ? "" : it.text) + "</div>";
      });
      box.innerHTML = html;
      box.scrollTop = scroll;
    }

    /* ── #47 diagnostics panel ────────────────── */
    async function refreshDiagnostics() {
      const a = api();
      const grid = $("diag-grid");
      if (!a || !grid) return;
      try {
        const d = JSON.parse(await a.get_diagnostics_json());
        const pairs = [
          ["Python", d.python],
          ["WebView2", d.webview2],
          ["HTTP 47825", d.httpPortInUse ? "in-use (active)" : "free"],
          ["WS " + d.wsPort, d.wsPortInUse ? "in-use (active)" : "free"],
          ["Firewall", d.firewall],
          ["Microphones", d.micCount],
          ["Model SHA-256", d.modelSha256],
          ["TLS", d.tlsFingerprint],
        ];
        grid.innerHTML = pairs.map(function (kv) {
          return "<div class='diag-kv'><span class='diag-k'>" + escapeHtml(kv[0]) +
            "</span><span class='diag-v'>" + escapeHtml(kv[1]) + "</span></div>";
        }).join("");
      } catch (e) { /* ignore */ }
    }

    /* ── #48 Agent Hooks wizard ───────────────── */
    async function refreshHooksList() {
      const a = api();
      const box = $("hooks-list");
      if (!a || !box) return;
      try {
        const agents = JSON.parse(await a.detect_agent_configs()) || [];
        box.innerHTML = agents.map(function (ag) {
          const badge = ag.hookInstalled ? "✅ Hooked" : (ag.detected ? "📁 Found" : "⚪ Not found");
          return "<div class='agent-row'>" +
            "<div><strong>" + escapeHtml(ag.name) + "</strong> <span class='muted'>(" + badge + ")</span>" +
            "<div class='muted'>" + escapeHtml(ag.configFile) + "</div></div>" +
            "<button class='btn' data-hook-preview='" + escapeHtml(ag.id) + "'>Preview / Setup</button>" +
            "</div>";
        }).join("");
      } catch (e) { /* ignore */ }
    }

    if ($("hooks-list")) {
      $("hooks-list").addEventListener("click", async function (e) {
        const btn = e.target.closest("button[data-hook-preview]");
        if (!btn) return;
        const a = api();
        if (!a) return;
        const agentId = btn.getAttribute("data-hook-preview");
        const prev = JSON.parse(await a.preview_agent_hook(agentId));
        if (!prev.ok) {
          $("hooks-note").textContent = "⚠ " + (prev.error || "Preview failed");
          return;
        }
        pendingHookAgentId = agentId;
        $("hooks-preview-path").textContent = prev.configFile + (prev.exists ? " (will backup .bak)" : " (new file)");
        $("hooks-preview-code").textContent = prev.content || "";
        show($("hooks-preview-box"), true);
      });
    }

    bind("hooks-detect", refreshHooksList);
    bind("hooks-cancel", function () {
      pendingHookAgentId = "";
      show($("hooks-preview-box"), false);
    });
    bind("hooks-confirm", async function () {
      const a = api();
      if (!a || !pendingHookAgentId) return;
      const res = JSON.parse(await a.install_agent_hook(pendingHookAgentId));
      show($("hooks-preview-box"), false);
      pendingHookAgentId = "";
      $("hooks-note").textContent = res.ok
        ? "✅ Written " + res.configFile + (res.backupFile ? " (backup: " + res.backupFile + ")" : "")
        : "⚠ " + (res.error || "Write failed");
      await refreshHooksList();
    });
    bind("hooks-test", async function () {
      const a = api();
      if (!a) return;
      const res = JSON.parse(await a.test_agent_hook());
      $("hooks-note").textContent = res.ok
        ? "🧪 Sent simulated Coding & Error states to 127.0.0.1:47825/state."
        : "⚠ Simulated test failed (is local HTTP server running?).";
    });

    /* ── helpers ──────────────────────────────── */
    async function set(key, value) {
      const a = api();
      if (!a) return;
      await a.set_setting(key, value);
      await refresh();
    }

    /* ── wiring ───────────────────────────────── */
    bind("btn-quit", function () { const a = api(); if (a) a.quit_app(); });
    bind("btn-refresh", function () { refresh(); refreshDiagnostics(); });
    bind("btn-palette", function () { const a = api(); if (a) a.open_palette(); });
    bind("btn-dock", function () { const a = api(); if (a) a.open_mini_dock(); });

    bind("pet-show", function () { const a = api(); if (a) a.show_pet(); });
    bind("pet-hide", function () { const a = api(); if (a) a.hide_pet(); });
    bind("pet-reset", function () { const a = api(); if (a) a.reset_position(); });
    bind("pet-s", function () { set("petScale", 0.8); });
    bind("pet-m", function () { set("petScale", 1.0); });
    bind("pet-l", function () { set("petScale", 1.2); });
    bind("cs-on", function () { set("consoleOnStart", true); });
    bind("cs-off", function () { set("consoleOnStart", false); });
    bind("sp-on", function () { set("splash", true); });
    bind("sp-off", function () { set("splash", false); });

    bind("th-dark", function () { set("theme", "dark"); });
    bind("th-light", function () { set("theme", "light"); });
    bind("th-system", function () { set("theme", "system"); });
    if ($("theme-accent")) {
      $("theme-accent").addEventListener("change", function (e) {
        set("accent", e.target.value);
      });
    }
    bind("lang-en", async function () { await set("locale", "en"); await loadLocale("en"); });
    bind("lang-zh", async function () { await set("locale", "zh-TW"); await loadLocale("zh-TW"); });

    bind("dnd-on", function () { set("dnd", true); });
    bind("dnd-off", function () { set("dnd", false); });
    bind("hf-all", function () { histFilter = "all"; lastHistoryKey = ""; refresh(); });
    bind("hf-success", function () { histFilter = "success"; lastHistoryKey = ""; refresh(); });
    bind("hf-warn", function () { histFilter = "warn"; lastHistoryKey = ""; refresh(); });
    bind("hf-error", function () { histFilter = "error"; lastHistoryKey = ""; refresh(); });
    bind("hs-all", function () { histSource = "all"; lastHistoryKey = ""; refresh(); });
    bind("hs-agent", function () { histSource = "agent-hook"; lastHistoryKey = ""; refresh(); });
    bind("hs-voice", function () { histSource = "voice"; lastHistoryKey = ""; refresh(); });
    bind("hs-phone", function () { histSource = "phone"; lastHistoryKey = ""; refresh(); });
    bind("hs-system", function () { histSource = "system"; lastHistoryKey = ""; refresh(); });

    if ($("hist-search")) {
      $("hist-search").addEventListener("input", function (e) {
        histQuery = e.target.value || "";
        lastHistoryKey = "";
        renderHistory();
      });
    }
    bind("hist-export", async function () {
      const a = api();
      if (!a) return;
      const p = await a.export_history();
      $("hist-note").textContent = p ? ("💾 Exported to " + p) : "⚠ Export failed.";
    });
    bind("hist-test", function () { const a = api(); if (a) a.run_command("test bubble"); });
    bind("hist-clear", async function () {
      const a = api();
      if (!a) return;
      await a.clear_history();
      lastHistoryKey = "";
      await refresh();
    });

    bind("ch-stable", function () { set("channel", "stable"); });
    bind("ch-beta", function () { set("channel", "beta"); });
    bind("ac-on", function () { set("autoCheck", true); });
    bind("ac-off", function () { set("autoCheck", false); });
    bind("ad-on", function () { set("autoDownload", true); });
    bind("ad-off", function () { set("autoDownload", false); });

    bind("clip-on", function () { set("clipboardSync", true); });
    bind("clip-off", function () { set("clipboardSync", false); });
    bind("as-on", function () { set("autostart", true); });
    bind("as-off", function () { set("autostart", false); });

    bind("pair-copy", async function () {
      const a = api();
      if (!a || !about) return;
      const addr = (about.lanIp || "") + ":" + about.wsPort;
      const ok = await a.copy_text(addr);
      $("pair-note").textContent = ok
        ? "📋 Copied " + addr + " — paste it into the Android app."
        : "⚠ Could not copy; type " + addr + " manually.";
    });
    bind("btn-disconnect-phone", async function () {
      const a = api();
      if (!a) return;
      await a.disconnect_phone();
      $("pair-note").textContent = "🔌 Phone link disconnected.";
      await refresh();
    });

    bind("diag-refresh", refreshDiagnostics);
    bind("diag-copy", async function () {
      const a = api();
      if (!a) return;
      const ok = await a.copy_diagnostics();
      $("diag-note").textContent = ok
        ? "📋 Diagnostics copied to the clipboard (local only)."
        : "⚠ Could not copy diagnostics.";
    });
    bind("diag-export-zip", async function () {
      const a = api();
      if (!a) return;
      const p = await a.export_diagnostics_zip();
      $("diag-note").textContent = p
        ? "📦 Exported redacted diagnostics ZIP: " + p
        : "⚠ Could not export diagnostics ZIP.";
    });

    bind("voice-start", async function () {
      const a = api();
      if (!a) return;
      const r = await a.start_voice();
      $("voice-note").textContent = (r && r !== "ok") ? ("⚠ " + r) : "Wake word listening.";
      await refresh();
    });
    bind("voice-stop", async function () {
      const a = api();
      if (a) await a.stop_voice();
      await refresh();
    });
    bind("voice-dl", async function () {
      const a = api();
      if (!a) return;
      const r = await a.download_models("zh-en");
      $("voice-note").textContent = r === "busy"
        ? "⚠ A model download is already running."
        : "⬇ Downloading the wake model... you can keep using the app.";
    });

    const ttlEl = $("ttl");
    if (ttlEl) {
      ttlEl.addEventListener("pointerdown", function () { ttlDragging = true; });
      ttlEl.addEventListener("pointerup", function () { ttlDragging = false; });
      ttlEl.addEventListener("blur", function () { ttlDragging = false; });
      ttlEl.addEventListener("input", function () { $("ttl-val").textContent = ttlEl.value + "s"; });
      ttlEl.addEventListener("change", function () {
        ttlDragging = false;
        set("bubbleTtl", parseInt(ttlEl.value, 10));
      });
    }

    bind("upd-check", async function () {
      const a = api();
      if (!a) return;
      const box = $("upd-result");
      const meta = $("upd-meta");
      box.className = "result";
      box.textContent = t("upd.checking", "Checking... ⏳");
      if (meta) meta.textContent = "";
      let r = null;
      try { r = JSON.parse(await a.check_update_sync()); } catch (e) { /* failed */ }
      if (!r || r.failed) {
        box.className = "result bad";
        box.textContent = t("upd.failed", "⚠ Update check failed (offline or GitHub rate limit), try again later.");
        return;
      }
      if (meta && r.assetSize) {
        meta.textContent = "Installer size: " + (r.assetSize / 1048576).toFixed(2) + " MB";
      }
      if (r.isNewer) {
        box.className = "result new";
        const notesHtml = renderReleaseMarkdown(r.body || r.notes || "");
        box.innerHTML = "<div><strong>🎉 New version " + escapeHtml(r.latest) + " available!</strong></div>" +
          notesHtml +
          "<div class='muted'>URL: " + escapeHtml(r.url || "") + "</div>";
      } else {
        box.className = "result ok";
        box.textContent = t("upd.up_to_date", "✅ Up to date") + " (" + r.latest + ")";
      }
    });

    bind("upd-dl", async function () {
      const a = api();
      if (!a) return;
      const box = $("upd-result");
      const r = await a.download_update();
      if (r === "started" || r === "downloading" || r === "checking") {
        box.className = "result";
        box.textContent = "⬇ Downloading in the background... (progress above)";
        refresh();
      } else if (r === "up-to-date") {
        box.className = "result ok";
        box.textContent = "✅ Already up to date.";
      } else if (r === "no-asset") {
        box.className = "result bad";
        box.textContent = "⚠ This release has no in-app installer; use the downloads page.";
      } else {
        box.className = "result bad";
        box.textContent = "⚠ Update check failed, try again later.";
      }
    });

    bind("upd-cancel", async function () {
      const a = api();
      if (!a) return;
      await a.cancel_update();
      const box = $("upd-result");
      box.className = "result";
      box.textContent = "🛑 Update download cancelled.";
      refresh();
    });

    bind("upd-apply", async function () {
      const a = api();
      if (a) await a.apply_update();
    });

    bind("cmd-findphone", function () { const a = api(); if (a) a.run_command("find my phone"); });
    bind("cmd-run", async function () {
      const a = api();
      const input = $("cmd-input");
      const text = input.value.trim();
      if (!a || !text) return;
      input.value = "";
      cmdHistoryIndex = -1;
      await a.send_command(text);
    });
    if ($("cmd-input")) {
      $("cmd-input").addEventListener("keydown", function (e) {
        if (e.key === "Enter") { $("cmd-run").click(); return; }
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
    }

    bind("about-releases", function () { const a = api(); if (a) a.run_command("download page"); });

    document.addEventListener("keydown", function (e) {
      const mod = e.ctrlKey || e.metaKey;
      if (!mod) return;
      const key = (e.key || "").toLowerCase();
      if (key === "r") { e.preventDefault(); refresh(); refreshDiagnostics(); }
      else if (key === "k") {
        e.preventDefault();
        const input = $("cmd-input");
        if (input) { input.focus(); input.select(); }
      }
    });

    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) refresh();
    });

    (async function init() {
      const a = api();
      if (a) {
        try { cmdHistory = JSON.parse(await a.get_command_history()) || []; } catch (e) { /* none */ }
      }
      await refresh();
      await loadLocale(about ? about.locale : "en");
      await refreshDiagnostics();
      await refreshHooksList();
      setInterval(refresh, 2000);
    })();
  })();
}
