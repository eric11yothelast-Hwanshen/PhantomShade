/* PhantomShade v0.8.0 — Home Overview Page (Bento Grid, #05) */
(function (root, factory) {
  var pageDef = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = pageDef;
  }
  if (root && root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
    root.PhantomApp.registerPage("home", pageDef);
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderTelemetryChips(conn, t) {
    var chips = [];
    var statuses = (conn && conn.deviceStatuses) || {};
    var devNames = Object.keys(statuses);
    var firstDev = devNames.length ? statuses[devNames[0]] : null;

    chips.push(
      '<span class="status-chip">' +
        esc(t("home.hero.lan_ip", "LAN IP")) + ": " +
        '<span class="mono">' + esc((conn && conn.lanIp) || "127.0.0.1") + "</span>" +
      "</span>"
    );
    chips.push(
      '<span class="status-chip">' +
        esc(t("home.hero.port", "Port")) + ": " +
        '<span class="mono">' + esc((conn && conn.wsPort) || 47826) + "</span>" +
      "</span>"
    );
    if (firstDev && firstDev.battery != null) {
      chips.push(
        '<span class="status-chip ok">' +
          esc(t("home.hero.battery", "Battery")) + ": " + esc(firstDev.battery) + "%" +
          (firstDev.charging ? " (" + esc(t("home.hero.charging", "Charging")) + ")" : "") +
        "</span>"
      );
    }
    var rtt = conn && conn.rttSummary && conn.rttSummary.lastMs != null
      ? conn.rttSummary.lastMs
      : (conn && conn.rttSummary && conn.rttSummary.avgMs != null ? conn.rttSummary.avgMs : null);
    if (rtt != null) {
      chips.push(
        '<span class="status-chip">' +
          esc(t("home.hero.rtt", "Latency")) + ": " + esc(Math.round(rtt)) + " ms" +
        "</span>"
      );
    }
    return chips.join("");
  }

  function renderLinkStatusBar(conn, t) {
    var presence = (conn && conn.devicePresence) || {};
    var paired = Array.isArray(conn && conn.pairedDevices) ? conn.pairedDevices : [];
    var rows = [];

    function reasonText(reason) {
      var key = String(reason || "").toLowerCase();
      if (key.indexOf("unauthorized") >= 0) return t("link.status.reason_unauthorized", "token rejected");
      if (key.indexOf("revoked") >= 0) return t("link.status.reason_revoked", "device revoked on this PC");
      if (key.indexOf("closed") >= 0) return t("link.status.reason_closed", "phone closed the connection");
      if (key.indexOf("network") >= 0 || key.indexOf("error") >= 0 || key.indexOf("timeout") >= 0) {
        return t("link.status.reason_network", "network interrupted / timeout");
      }
      return reason ? String(reason) : t("link.status.reason_network", "network interrupted / timeout");
    }

    function fmt(ms) {
      if (!ms) return "-";
      try { return new Date(Number(ms)).toLocaleString(); } catch (_) { return String(ms); }
    }

    paired.forEach(function (d) {
      if (!d) return;
      var did = d.deviceId || "";
      var p = presence[did] || null;
      var online = Boolean(d.online || (p && p.online));
      var name = (d.name || (p && p.name) || did || "Android");
      var line = online
        ? t("link.status.connected", "{name} connected", { name: name })
        : (p && p.lastDisconnectedAt
          ? t("link.status.disconnected_at", "Last disconnect: {time} · reason: {reason}", {
              time: fmt(p.lastDisconnectedAt),
              reason: reasonText(p.lastDisconnectReason),
            })
          : t("link.status.never", "This phone has never connected yet"));
      rows.push(
        '<div class="link-status-row">' +
          '<span class="status-dot-inline ' + (online ? "online" : "") + '"></span>' +
          '<span class="mono">' + esc(name) + "</span>" +
          '<span class="muted">' + esc(line) + "</span>" +
        "</div>"
      );
    });

    if (!rows.length) {
      rows.push(
        '<div class="link-status-row">' +
          '<span class="status-dot-inline"></span>' +
          '<span class="muted">' + esc(t("link.status.listening", "Listening on port {port} · no phone connected", { port: (conn && conn.wsPort) || 47826 })) + "</span>" +
        "</div>"
      );
    }
    return rows.join("");
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var st = ctx && typeof ctx.getState === "function" ? ctx.getState() : null;

    if (!st) {
      return (
        '<div class="page-header">' +
        '  <div><h1 class="page-title">' + esc(t("home.title", "Overview")) + "</h1>" +
        '  <p class="page-subtitle">' + esc(t("home.subtitle", "")) + "</p></div>" +
        "</div>" +
        '<div id="home-skeleton-box" class="skeleton-wrap">' +
        '  <div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div>' +
        '  <div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div>' +
        '  <div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div>' +
        "</div>"
      );
    }

    var conn = st.connection || {};
    var pet = st.pet || {};
    var appearance = pet.appearance || {};
    var voice = st.voice || {};
    var voiceStatus = voice.status || {};
    var vu = voice.vu || {};
    var stats = st.stats || {};
    var cfg = st.config || {};
    var macros = Array.isArray(st.macros) ? st.macros.slice(0, 6) : [];
    var agents = Array.isArray(st.agents) ? st.agents : [];

    var authCount = Number(conn.authenticatedCount || conn.clientCount || 0);
    var paired = Array.isArray(conn.pairedDevices) ? conn.pairedDevices : [];
    var devName = "";
    if (conn.deviceStatuses && Object.keys(conn.deviceStatuses).length) {
      devName = Object.keys(conn.deviceStatuses)[0];
    } else if (paired.length) {
      devName = paired[0].name || paired[0].deviceId || "";
    }

    var heroStatusText = !conn.wsEnabled
      ? t("home.hero.disabled", "Cross-device WebSocket server is disabled")
      : authCount > 0
        ? t("home.hero.connected", "Connected to {device}", { device: devName || "Android" })
        : t("home.hero.waiting", "Listening on port {port} for Android companion", { port: conn.wsPort || 47826 });
    var heroBadgeCls = authCount > 0 ? "ok" : (conn.wsEnabled ? "warn" : "danger");

    var resOn = pet.residentEnabled !== false;
    var activeSkin = appearance.activeSkin || cfg.activeSkin || "default";
    var scalePct = Math.round(Number(appearance.scale != null ? appearance.scale : 1.0) * 100);

    var voiceRunning = Boolean(voiceStatus.running);
    var rmsPct = Math.min(100, Math.max(0, Math.round(Number(vu.rms || 0) * 400)));
    var voiceThreshold = Number((cfg.voice && cfg.voice.keywordsThreshold) != null ? cfg.voice.keywordsThreshold : 0.25);

    var detectedAgents = agents.filter(function (a) { return a && a.detected; }).length;
    var hookedAgents = agents.filter(function (a) { return a && a.hookInstalled; }).length;
    var dndOn = Boolean(stats.dnd);

    var onboardingHtml = authCount > 0 ? "" : (
      '<div class="surface-note">' +
      '  <div class="muted">' + esc(t("home.hero.step1", "1. Open PhantomShade on your Android phone")) + "</div>" +
      '  <div class="muted">' + esc(t("home.hero.step2", "2. Scan QR or enter {addr}", { addr: (conn.lanIp || "127.0.0.1") + ":" + (conn.wsPort || 47826) })) + "</div>" +
      '  <div class="muted">' + esc(t("home.hero.step3", "3. Allow Windows Firewall TCP {port} & UDP 5353", { port: conn.wsPort || 47826 })) + "</div>" +
      "</div>"
    );

    var macrosHtml = "";
    if (!macros.length) {
      macrosHtml = '<div class="muted">' + esc(t("home.macros.empty", "No custom macros yet.")) + "</div>";
    } else {
      macrosHtml = '<div class="chip-row">';
      macros.forEach(function (m) {
        macrosHtml +=
          '<button type="button" class="btn home-macro-run" data-macro-id="' + esc(m.id || "") + '">' +
          '  <span>⚡ ' + esc(m.label || m.id || "Macro") + "</span>" +
          '  <span class="badge">' + esc(t("home.macros.run", "Run")) + "</span>" +
          "</button>";
      });
      macrosHtml += "</div>";
    }

    var stateDefs = [
      ["idle", t("home.pet.state_idle", "Idle")],
      ["thinking", t("home.pet.state_thinking", "Thinking")],
      ["coding", t("home.pet.state_coding", "Coding")],
      ["building", t("home.pet.state_building", "Building")],
      ["error", t("home.pet.state_error", "Error")],
      ["done", t("home.pet.state_done", "Done")],
    ];

    var stateBtnsHtml = stateDefs.map(function (pair) {
      return '<button type="button" class="btn sm home-pet-state-btn" data-pet-state="' + esc(pair[0]) + '">' + esc(pair[1]) + "</button>";
    }).join("");

    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("home.title", "Overview")) + "</h1>" +
      '  <p class="page-subtitle">' + esc(t("home.subtitle", "")) + "</p></div>" +
      '  <button id="home-refresh-btn" type="button" class="btn">' + esc(t("common.refresh", "Refresh")) + "</button>" +
      "</div>" +
      '<div class="bento-grid">' +
      // 1. Hero Connection Card
      '  <section class="card bento-span-7">' +
      '    <div class="card-head">' +
      '      <h3>' + esc(t("home.hero.title", "Phone Link")) + "</h3>" +
      '      <span class="badge ' + heroBadgeCls + '">' + esc(heroStatusText) + "</span>" +
      "    </div>" +
      '    <div class="chip-row">' + renderTelemetryChips(conn, t) +
      '      <span class="status-chip">' + esc(t("home.hero.devices_count", "{count} device(s) paired", { count: paired.length })) + "</span>" +
      "    </div>" +
      onboardingHtml +
      '    <div id="home-link-status" class="link-status-list">' + renderLinkStatusBar(conn, t) + "</div>" +
      '    <div class="ctrl">' +
      '      <button id="home-btn-pair" type="button" class="btn primary">' + esc(t("home.hero.btn_pair", "Open Pairing & QR")) + "</button>" +
      '      <button id="home-btn-find" type="button" class="btn">' + esc(t("home.hero.btn_find_phone", "Find My Phone")) + "</button>" +
      (authCount > 0
        ? '<button id="home-btn-disc" type="button" class="btn danger">' + esc(t("home.hero.btn_disconnect", "Disconnect")) + "</button>"
        : "") +
      "    </div>" +
      "  </section>" +
      // 2. Desktop Pet & Resident Card
      '  <section class="card bento-span-5">' +
      '    <div class="card-head">' +
      '      <h3>' + esc(t("home.pet.title", "Desktop Pet & Resident")) + "</h3>" +
      '      <button id="home-btn-skin-studio" type="button" class="btn sm">' + esc(t("home.pet.btn_studio", "Open Pet & Skins")) + "</button>" +
      "    </div>" +
      '    <div class="row">' +
      '      <div class="row-label"><label for="home-resident-chk">' + esc(t("home.pet.resident_label", "Floating Pet Resident")) + "</label>" +
      '      <span class="muted">' + esc(t("home.pet.resident_hint", "")) + "</span></div>" +
      '      <input id="home-resident-chk" type="checkbox" ' + (resOn ? "checked" : "") + " />" +
      "    </div>" +
      '    <div class="chip-row">' +
      '      <span class="status-chip">' + esc(t("home.pet.active_skin", "Active Skin")) + ": <code>" + esc(activeSkin) + "</code></span>" +
      '      <span class="status-chip">' + esc(t("home.pet.scale", "Scale")) + ": <code>" + esc(scalePct) + "%</code></span>" +
      "    </div>" +
      '    <div><div class="muted" style="margin-bottom:6px">' + esc(t("home.pet.test_state", "Test Pet State")) + "</div>" +
      '    <div class="chip-row">' + stateBtnsHtml + "</div></div>" +
      "  </section>" +
      // 3. Voice & Mic KPI Card
      '  <section class="card bento-span-4">' +
      '    <div class="card-head">' +
      '      <h3>' + esc(t("home.voice.title", "Voice Wake & Mic")) + "</h3>" +
      '      <span class="badge ' + (voiceRunning ? "ok" : "") + '">' +
      esc(voiceRunning ? t("home.voice.running", "Listening") : t("home.voice.stopped", "Stopped")) + "</span>" +
      "    </div>" +
      '    <div class="vu-wrap"><div class="vu-track"><div class="vu-bar" style="width:' + rmsPct + '%"></div></div>' +
      '    <span class="mono muted">' + esc(Math.round(Number(vu.db != null ? vu.db : -60))) + " dB</span></div>" +
      '    <div class="muted">' + esc(t("home.voice.threshold", "Threshold")) + ": <code>" + esc(voiceThreshold.toFixed(2)) + "</code></div>" +
      '    <div class="ctrl">' +
      '      <button id="home-btn-voice-toggle" type="button" class="btn ' + (voiceRunning ? "danger" : "primary") + '">' +
      esc(voiceRunning ? t("home.voice.btn_stop", "Stop Wake") : t("home.voice.btn_start", "Start Wake")) + "</button>" +
      '      <button id="home-btn-voice-studio" type="button" class="btn">' + esc(t("home.voice.btn_studio", "Voice Studio")) + "</button>" +
      "    </div>" +
      "  </section>" +
      // 4. Today Activity KPI Card
      '  <section class="card bento-span-4">' +
      '    <div class="card-head">' +
      '      <h3>' + esc(t("home.stats.title", "Today Activity")) + "</h3>" +
      '      <span class="badge ' + (dndOn ? "warn" : "ok") + '">' +
      esc(dndOn ? t("home.stats.dnd_on", "Quiet (DND On)") : t("home.stats.dnd_off", "Active")) + "</span>" +
      "    </div>" +
      '    <div class="chip-row">' +
      '      <div style="flex:1;min-width:90px"><div class="kpi-value">' + esc(stats.todayNotifications || 0) + '</div><div class="muted">' + esc(t("home.stats.today_notifs", "Today Bubbles")) + "</div></div>" +
      '      <div style="flex:1;min-width:90px"><div class="kpi-value">' + esc(stats.totalNotifications || 0) + '</div><div class="muted">' + esc(t("home.stats.notifications", "Total Notifications")) + "</div></div>" +
      '      <div style="flex:1;min-width:90px"><div class="kpi-value">' + esc(stats.commandCount || 0) + '</div><div class="muted">' + esc(t("home.stats.commands", "Saved Commands")) + "</div></div>" +
      "    </div>" +
      '    <div class="ctrl">' +
      '      <button id="home-btn-dnd" type="button" class="btn ' + (dndOn ? "primary" : "") + '">' + esc(t("home.stats.btn_toggle_dnd", "Toggle DND")) + "</button>" +
      "    </div>" +
      "  </section>" +
      // 5. AI Agent & Hooks Status Card
      '  <section class="card bento-span-4">' +
      '    <div class="card-head">' +
      '      <h3>' + esc(t("home.agent.title", "AI Agent & Hooks")) + "</h3>" +
      '      <span class="badge">' + esc(t("home.agent.http_port", "HTTP State API")) + ": " + esc(st.httpPort || 47825) + "</span>" +
      "    </div>" +
      '    <div class="chip-row">' +
      (agents.length
        ? '<span class="status-chip">' + esc(t("home.agent.detected", "{count} agent(s)", { count: detectedAgents })) + "</span>" +
          '<span class="status-chip ok">' + esc(t("home.agent.hooked", "{count} hooked", { count: hookedAgents })) + "</span>"
        : '<span class="muted">' + esc(t("home.agent.empty", "No coding agents auto-detected yet.")) + "</span>") +
      "    </div>" +
      '    <div class="ctrl">' +
      '      <button id="home-btn-test-hook" type="button" class="btn primary">' + esc(t("home.agent.test_hook", "Send Test Signal")) + "</button>" +
      '      <button id="home-btn-tools" type="button" class="btn">' + esc(t("home.agent.btn_tools", "Tools & Hooks")) + "</button>" +
      "    </div>" +
      "  </section>" +
      // 6. Quick Macros Grid
      '  <section class="card bento-span-12">' +
      '    <div class="card-head">' +
      '      <h3>' + esc(t("home.macros.title", "Quick Macros")) + "</h3>" +
      '      <button id="home-btn-macros" type="button" class="btn sm">' + esc(t("home.macros.manage", "Manage Macros")) + "</button>" +
      "    </div>" +
      macrosHtml +
      "  </section>" +
      "</div>"
    );
  }

  function mountPage(rootEl, ctx) {
    if (!rootEl || !ctx) return function () {};
    var alive = true;

    function byId(id) {
      return rootEl.querySelector("#" + id);
    }

    var btnRef = byId("home-refresh-btn");
    if (btnRef) {
      btnRef.addEventListener("click", async function () {
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
      });
    }

    var btnPair = byId("home-btn-pair");
    if (btnPair) btnPair.addEventListener("click", function () { ctx.navigate("link"); });

    var btnFind = byId("home-btn-find");
    if (btnFind) {
      btnFind.addEventListener("click", async function () {
        if (!ctx.safeCall) return;
        await ctx.safeCall("run_command", "find phone");
        ctx.toast(ctx.t("common.success", "Done"), "success");
      });
    }

    var btnDisc = byId("home-btn-disc");
    if (btnDisc) {
      btnDisc.addEventListener("click", async function () {
        if (!ctx.safeCall) return;
        await ctx.safeCall("disconnect_phone");
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
      });
    }

    var btnSkinStudio = byId("home-btn-skin-studio");
    if (btnSkinStudio) btnSkinStudio.addEventListener("click", function () { ctx.navigate("pet-skins"); });

    var chkRes = byId("home-resident-chk");
    if (chkRes) {
      chkRes.addEventListener("change", async function () {
        if (!ctx.safeJson) return;
        await ctx.safeJson("toggle_pet_resident", Boolean(chkRes.checked));
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
      });
    }

    rootEl.querySelectorAll(".home-pet-state-btn").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        if (!ctx.safeCall) return;
        var s = btn.getAttribute("data-pet-state") || "idle";
        await ctx.safeCall("test_pet_state", s, "");
      });
    });

    var btnVoiceToggle = byId("home-btn-voice-toggle");
    if (btnVoiceToggle) {
      btnVoiceToggle.addEventListener("click", async function () {
        if (!ctx.safeCall) return;
        var st = ctx.getState();
        var running = Boolean(st && st.voice && st.voice.status && st.voice.status.running);
        await ctx.safeCall(running ? "stop_voice" : "start_voice");
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
      });
    }

    var btnVoiceStudio = byId("home-btn-voice-studio");
    if (btnVoiceStudio) btnVoiceStudio.addEventListener("click", function () { ctx.navigate("voice-macros"); });

    var btnDnd = byId("home-btn-dnd");
    if (btnDnd) {
      btnDnd.addEventListener("click", async function () {
        if (!ctx.safeCall) return;
        var st = ctx.getState();
        var dnd = Boolean(st && st.stats && st.stats.dnd);
        await ctx.safeCall("set_setting", "dnd", !dnd);
        if (ctx.refreshState) await ctx.refreshState();
        if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
      });
    }

    var btnHook = byId("home-btn-test-hook");
    if (btnHook) {
      btnHook.addEventListener("click", async function () {
        if (!ctx.safeJson) return;
        await ctx.safeJson("test_agent_hook");
        ctx.toast(ctx.t("common.success", "Done"), "success");
      });
    }

    var btnTools = byId("home-btn-tools");
    if (btnTools) btnTools.addEventListener("click", function () { ctx.navigate("tools-hooks"); });

    var btnMacros = byId("home-btn-macros");
    if (btnMacros) btnMacros.addEventListener("click", function () { ctx.navigate("voice-macros"); });

    rootEl.querySelectorAll(".home-macro-run").forEach(function (btn) {
      btn.addEventListener("click", async function () {
        if (!ctx.safeJson) return;
        var id = btn.getAttribute("data-macro-id");
        if (!id) return;
        var res = await ctx.safeJson("macro_run_test", id);
        if (res && res.ok) {
          ctx.toast((res.reply || ctx.t("common.success", "Done")), "success");
        } else if (res && res.error) {
          ctx.toast(res.error, "error");
        }
      });
    });

    // #22: live connection status bar + connect/disconnect toasts
    var linkStatusEl = byId("home-link-status");
    var lastAuthCount = null;
    var lastPresenceKey = "";

    function refreshLinkStatusBar() {
      if (!alive || !linkStatusEl) return;
      var st = ctx.getState ? ctx.getState() : null;
      if (!st) return;
      var conn2 = st.connection || {};
      linkStatusEl.innerHTML = renderLinkStatusBar(conn2, ctx.t);
    }

    async function pollLinkStatus() {
      if (!alive) return;
      if (ctx.refreshState) {
        try { await ctx.refreshState(); } catch (_) {}
      }
      if (!alive) return;
      var st = ctx.getState ? ctx.getState() : null;
      if (!st) return;
      var conn2 = st.connection || {};
      var authCount2 = Number(conn2.authenticatedCount || conn2.clientCount || 0);
      var feedbackOn = !(st.config && st.config.link && st.config.link.connectionFeedback === false);

      if (lastAuthCount !== null && feedbackOn && authCount2 !== lastAuthCount) {
        if (authCount2 > lastAuthCount) {
          var onlineName = "";
          var presence2 = conn2.devicePresence || {};
          Object.keys(presence2).forEach(function (k) {
            if (!onlineName && presence2[k] && presence2[k].online) onlineName = presence2[k].name || k;
          });
          ctx.toast(ctx.t("link.toast.connected", "Phone connected: {name}", { name: onlineName || "Android" }), "success");
        } else {
          var reason = "";
          var presence3 = conn2.devicePresence || {};
          var latestTs = 0;
          Object.keys(presence3).forEach(function (k) {
            var p = presence3[k] || {};
            var ts = Number(p.lastDisconnectedAt || 0);
            if (ts >= latestTs && p.lastDisconnectReason) { latestTs = ts; reason = String(p.lastDisconnectReason); }
          });
          ctx.toast(
            ctx.t("link.toast.disconnected", "Phone disconnected: {name} ({reason})", {
              name: "Android",
              reason: reason || ctx.t("link.status.reason_network", "network interrupted / timeout"),
            }),
            "warning"
          );
        }
      }
      lastAuthCount = authCount2;

      var presence4 = conn2.devicePresence || {};
      var presenceKey = Object.keys(presence4).map(function (k) {
        var p = presence4[k] || {};
        return k + ":" + (p.online ? "1" : "0") + ":" + (p.lastDisconnectedAt || 0);
      }).sort().join("|");
      if (presenceKey !== lastPresenceKey) {
        lastPresenceKey = presenceKey;
        refreshLinkStatusBar();
      }
    }

    pollLinkStatus();
    var linkPoll = setInterval(pollLinkStatus, 5000);

    return function unmount() {
      alive = false;
      if (linkPoll) clearInterval(linkPoll);
    };
  }

  return {
    id: "home",
    order: 10,
    icon: "🏠",
    titleKey: "nav.home",
    title: "Home",
    render: renderPage,
    mount: mountPage,
  };
});
