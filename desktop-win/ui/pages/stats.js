/* PhantomShade v0.8.0 — 7-Day Visual Statistics Dashboard (#49, Pure SVG, Zero Deps) */
(function (root, factory) {
  var pageDef = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = pageDef;
  }
  if (root && root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
    root.PhantomApp.registerPage("stats", pageDef);
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  var STATE_COLORS = {
    coding: "#34d399",
    building: "#fb923c",
    thinking: "#fbbf24",
    error: "#f87171",
    done: "#a78bfa",
  };

  function formatDuration(sec) {
    var s = Math.max(0, Math.round(Number(sec || 0)));
    if (s < 60) return s + "s";
    var m = Math.floor(s / 60);
    if (m < 60) return m + "m " + (s % 60) + "s";
    var h = Math.floor(m / 60);
    return h + "h " + (m % 60) + "m";
  }

  function renderEmptyStateSvg() {
    return (
      '<svg viewBox="0 0 220 130" width="220" height="130" aria-hidden="true">' +
      '  <rect x="22" y="20" width="176" height="92" rx="14" fill="none" stroke="var(--border)" stroke-width="2" stroke-dasharray="5 4"/>' +
      '  <rect x="46" y="76" width="20" height="22" rx="4" fill="var(--accent)" opacity="0.35"/>' +
      '  <rect x="78" y="60" width="20" height="38" rx="4" fill="var(--accent)" opacity="0.55"/>' +
      '  <rect x="110" y="46" width="20" height="52" rx="4" fill="var(--accent)" opacity="0.75"/>' +
      '  <rect x="142" y="68" width="20" height="30" rx="4" fill="var(--accent)" opacity="0.45"/>' +
      '  <circle cx="164" cy="36" r="10" fill="var(--accent)" opacity="0.25"/>' +
      '  <path d="M44 58 L88 42 L120 32 L152 46" fill="none" stroke="var(--accent)" stroke-width="2.5" stroke-linecap="round"/>' +
      "</svg>"
    );
  }

  function renderDailyBarSvg(days, t) {
    var rows = Array.isArray(days) ? days : [];
    var w = 440;
    var h = 190;
    var padL = 32;
    var padR = 14;
    var padT = 18;
    var padB = 30;
    var plotW = w - padL - padR;
    var plotH = h - padT - padB;
    var maxVal = 4;
    rows.forEach(function (d) {
      maxVal = Math.max(maxVal, Number(d.voiceWakes || 0), Number(d.notifications || 0));
    });

    var slotW = rows.length ? plotW / rows.length : plotW;
    var barW = Math.max(8, Math.min(18, (slotW - 10) / 2));
    var bars = "";
    for (var i = 0; i < rows.length; i++) {
      var d = rows[i];
      var wakes = Number(d.voiceWakes || 0);
      var notifs = Number(d.notifications || 0);
      var xBase = padL + i * slotW + (slotW - barW * 2 - 4) / 2;
      var h1 = Math.round((wakes / maxVal) * plotH);
      var h2 = Math.round((notifs / maxVal) * plotH);
      var y1 = padT + plotH - h1;
      var y2 = padT + plotH - h2;
      bars +=
        '<rect x="' + xBase.toFixed(1) + '" y="' + y1 + '" width="' + barW + '" height="' + h1 + '" rx="3" fill="var(--accent)">' +
        '  <title>' + esc(d.label + " " + t("stats.legend_wakes", "Voice Wakes") + ": " + wakes) + "</title>" +
        "</rect>" +
        '<rect x="' + (xBase + barW + 4).toFixed(1) + '" y="' + y2 + '" width="' + barW + '" height="' + h2 + '" rx="3" fill="#22d3ee">' +
        '  <title>' + esc(d.label + " " + t("stats.legend_notifs", "Notifications") + ": " + notifs) + "</title>" +
        "</rect>" +
        '<text x="' + (padL + i * slotW + slotW / 2).toFixed(1) + '" y="' + (h - 10) + '" text-anchor="middle" font-size="10" fill="var(--text-muted)">' + esc(d.label || "") + "</text>";
    }

    return (
      '<svg viewBox="0 0 ' + w + " " + h + '" style="width:100%;height:auto;display:block;">' +
      '  <line x1="' + padL + '" y1="' + padT + '" x2="' + padL + '" y2="' + (padT + plotH) + '" stroke="var(--border)"/>' +
      '  <line x1="' + padL + '" y1="' + (padT + plotH) + '" x2="' + (w - padR) + '" y2="' + (padT + plotH) + '" stroke="var(--border)"/>' +
      '  <text x="' + (padL - 5) + '" y="' + (padT + 8) + '" text-anchor="end" font-size="10" fill="var(--text-muted)">' + esc(maxVal) + "</text>" +
      '  <text x="' + (padL - 5) + '" y="' + (padT + plotH) + '" text-anchor="end" font-size="10" fill="var(--text-muted)">0</text>' +
         bars +
      "</svg>"
    );
  }

  function renderStateDonutSvg(stateDurations, t) {
    var keys = ["coding", "building", "thinking", "error", "done"];
    var total = keys.reduce(function (acc, k) {
      return acc + Math.max(0, Number((stateDurations && stateDurations[k]) || 0));
    }, 0);

    if (total <= 0) {
      return '<div class="muted" style="padding:16px 0;">' + esc(t("stats.no_states", "No agent state transitions recorded yet.")) + "</div>";
    }

    var cx = 74;
    var cy = 74;
    var r = 52;
    var circ = 2 * Math.PI * r;
    var offset = 0;
    var arcs = "";
    var legend = "";

    keys.forEach(function (k) {
      var val = Math.max(0, Number((stateDurations && stateDurations[k]) || 0));
      var pct = total > 0 ? (val / total) * 100 : 0;
      var segLen = (val / total) * circ;
      var color = STATE_COLORS[k] || "#a78bfa";
      if (segLen > 0) {
        arcs +=
          '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="' + color + '" stroke-width="18" ' +
          'stroke-dasharray="' + segLen.toFixed(2) + " " + circ.toFixed(2) + '" ' +
          'stroke-dashoffset="' + (-offset).toFixed(2) + '" transform="rotate(-90 ' + cx + " " + cy + ')">' +
          '  <title>' + esc(t("stats.state_" + k, k) + ": " + formatDuration(val)) + "</title>" +
          "</circle>";
        offset += segLen;
      }
      legend +=
        '<div class="row" style="padding:3px 0;">' +
        '  <span class="ctrl"><span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:' + color + ';"></span>' + esc(t("stats.state_" + k, k)) + "</span>" +
        '  <span class="mono muted">' + esc(formatDuration(val)) + " (" + pct.toFixed(0) + "%)</span>" +
        "</div>";
    });

    return (
      '<div class="ctrl" style="align-items:center;gap:16px;">' +
      '  <svg viewBox="0 0 148 148" width="148" height="148" style="flex-shrink:0;">' +
      '    <circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="var(--code-bg)" stroke-width="18"/>' +
           arcs +
      '    <text x="' + cx + '" y="' + (cy + 4) + '" text-anchor="middle" font-size="12" font-weight="700" fill="var(--text-primary)">' + esc(formatDuration(total)) + "</text>" +
      "  </svg>" +
      '  <div style="flex:1;min-width:160px;">' + legend + "</div>" +
      "</div>"
    );
  }

  function renderPomodoroSvg(days) {
    var rows = Array.isArray(days) ? days : [];
    var w = 440;
    var h = 175;
    var padL = 32;
    var padR = 14;
    var padT = 16;
    var padB = 28;
    var plotW = w - padL - padR;
    var plotH = h - padT - padB;
    var maxVal = 30;
    rows.forEach(function (d) {
      maxVal = Math.max(maxVal, Number(d.pomodoroMinutes || 0));
    });

    var slotW = rows.length ? plotW / rows.length : plotW;
    var barW = Math.max(12, Math.min(28, slotW - 14));
    var pts = [];
    var bars = "";
    for (var i = 0; i < rows.length; i++) {
      var d = rows[i];
      var mins = Number(d.pomodoroMinutes || 0);
      var bh = Math.round((mins / maxVal) * plotH);
      var x = padL + i * slotW + (slotW - barW) / 2;
      var cx = padL + i * slotW + slotW / 2;
      var y = padT + plotH - bh;
      pts.push(cx.toFixed(1) + "," + y.toFixed(1));
      bars +=
        '<rect x="' + x.toFixed(1) + '" y="' + y + '" width="' + barW + '" height="' + bh + '" rx="4" fill="#34d399" opacity="0.65">' +
        '  <title>' + esc((d.label || "") + ": " + mins + "m") + "</title>" +
        "</rect>" +
        '<text x="' + cx.toFixed(1) + '" y="' + (h - 9) + '" text-anchor="middle" font-size="10" fill="var(--text-muted)">' + esc(d.label || "") + "</text>";
    }
    var polyline = pts.length > 1 ? '<polyline fill="none" stroke="#10b981" stroke-width="2" points="' + pts.join(" ") + '"/>' : "";

    return (
      '<svg viewBox="0 0 ' + w + " " + h + '" style="width:100%;height:auto;display:block;">' +
      '  <line x1="' + padL + '" y1="' + (padT + plotH) + '" x2="' + (w - padR) + '" y2="' + (padT + plotH) + '" stroke="var(--border)"/>' +
      '  <text x="' + (padL - 5) + '" y="' + (padT + 8) + '" text-anchor="end" font-size="10" fill="var(--text-muted)">' + esc(maxVal) + "m</text>" +
         bars + polyline +
      "</svg>"
    );
  }

  function renderTopCommandsHtml(topCommands, t) {
    var items = Array.isArray(topCommands) ? topCommands : [];
    if (!items.length) {
      return '<div class="muted" style="padding:12px 0;">' + esc(t("stats.no_commands", "No command history recorded in the past 7 days.")) + "</div>";
    }
    var maxCnt = items.reduce(function (m, it) { return Math.max(m, Number(it.count || 0)); }, 1);
    return items.map(function (it) {
      var cnt = Number(it.count || 0);
      var pct = Math.max(8, Math.round((cnt / maxCnt) * 100));
      return (
        '<div style="display:flex;flex-direction:column;gap:3px;margin-bottom:6px;">' +
        '  <div class="ctrl" style="justify-content:space-between;"><span class="mono">' + esc(it.command || "") + '</span><span class="badge">' + esc(cnt) + "</span></div>" +
        '  <div style="height:8px;border-radius:999px;background:var(--code-bg);overflow:hidden;"><div style="height:100%;width:' + pct + '%;background:var(--accent);border-radius:999px;"></div></div>' +
        "</div>"
      );
    }).join("");
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("stats.page_title", "7-Day Activity Dashboard")) + "</h1>" +
      '  <p class="page-subtitle">' + esc(t("stats.page_subtitle", "Local analytics computed from history.db, audit log, and agent state transitions.")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <button id="stats-pomo-log" type="button" class="btn sm">' + esc(t("stats.btn_log_pomo", "Log 25m Focus")) + "</button>" +
      '    <button id="stats-refresh" type="button" class="btn primary sm">' + esc(t("stats.btn_refresh", "Refresh Charts")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div id="stats-stage-body">' +
      '  <div class="skeleton-wrap"><div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div></div>' +
      "</div>"
    );
  }

  function mountPage(rootEl, ctx) {
    var alive = true;
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var qs = function (sel) { return rootEl && typeof rootEl.querySelector === "function" ? rootEl.querySelector(sel) : null; };

    function renderStats(data) {
      var body = qs("#stats-stage-body");
      if (!body) return;
      var kpi = (data && data.kpi) || {};
      var days = (data && data.days) || [];
      var hasData = Boolean(data && data.hasData);

      var kpiHtml =
        '<div class="bento-grid" style="margin-bottom:10px;">' +
        '  <div class="card bento-span-6" style="grid-column:span 3;"><span class="muted">' + esc(t("stats.kpi_wakes", "7d Voice Wakes")) + '</span><div class="kpi-value">' + esc(kpi.totalWakes7d || 0) + "</div></div>" +
        '  <div class="card bento-span-6" style="grid-column:span 3;"><span class="muted">' + esc(t("stats.kpi_commands", "Commands Executed")) + '</span><div class="kpi-value">' + esc(kpi.totalCommands7d || 0) + "</div></div>" +
        '  <div class="card bento-span-6" style="grid-column:span 3;"><span class="muted">' + esc(t("stats.kpi_notifs", "Notifications")) + '</span><div class="kpi-value">' + esc(kpi.totalNotifications7d || 0) + "</div></div>" +
        '  <div class="card bento-span-6" style="grid-column:span 3;"><span class="muted">' + esc(t("stats.kpi_focus", "Focus Minutes")) + '</span><div class="kpi-value">' + esc(kpi.focusMinutes7d || 0) + "</div></div>" +
        "</div>";

      if (!hasData) {
        body.innerHTML =
          kpiHtml +
          '<div class="card" style="align-items:center;text-align:center;padding:28px 18px;">' +
            renderEmptyStateSvg() +
          '  <h3>' + esc(t("stats.empty_title", "No Activity Data Yet")) + "</h3>" +
          '  <p class="muted" style="max-width:480px;">' + esc(t("stats.empty_desc", "Use voice wake, run commands, or log a focus session to populate charts.")) + "</p>" +
          "</div>";
        return;
      }

      body.innerHTML =
        kpiHtml +
        '<div class="grid-2">' +
        '  <div class="card">' +
        '    <div class="card-head"><h3>' + esc(t("stats.chart_daily_title", "Daily Voice Wakes & Notifications")) + '</h3><div class="ctrl"><span class="badge">' + esc(t("stats.legend_wakes", "Wakes")) + '</span><span class="badge">' + esc(t("stats.legend_notifs", "Notifications")) + "</span></div></div>" +
             renderDailyBarSvg(days, t) +
        "  </div>" +
        '  <div class="card">' +
        '    <h3>' + esc(t("stats.chart_states_title", "Agent State Time Distribution")) + "</h3>" +
             renderStateDonutSvg(data.stateDurations, t) +
        "  </div>" +
        '  <div class="card">' +
        '    <h3>' + esc(t("stats.chart_commands_title", "Top Commands Ranking")) + "</h3>" +
             renderTopCommandsHtml(data.topCommands, t) +
        "  </div>" +
        '  <div class="card">' +
        '    <h3>' + esc(t("stats.chart_pomodoro_title", "Pomodoro Focus Duration")) + "</h3>" +
             renderPomodoroSvg(days) +
        "  </div>" +
        "</div>";
    }

    async function loadStats() {
      var body = qs("#stats-stage-body");
      try {
        var data = await ctx.safeJson("stats_get_7day");
        if (!alive) return;
        renderStats(data || { hasData: false, days: [], kpi: {} });
      } catch (err) {
        if (!alive) return;
        if (ctx.renderError && body) ctx.renderError(body, err.message || String(err), loadStats);
      }
    }

    if (qs("#stats-refresh")) qs("#stats-refresh").addEventListener("click", loadStats);
    if (qs("#stats-pomo-log")) qs("#stats-pomo-log").addEventListener("click", async function () {
      var res = await ctx.safeJson("stats_record_pomodoro", 25, "focus");
      if (alive && res && res.stats) renderStats(res.stats);
    });

    loadStats();

    return function unmount() {
      alive = false;
    };
  }

  return {
    id: "stats",
    order: 45,
    icon: "📊",
    titleKey: "stats.nav_title",
    title: "Statistics",
    renderEmptyStateSvg: renderEmptyStateSvg,
    renderDailyBarSvg: renderDailyBarSvg,
    renderStateDonutSvg: renderStateDonutSvg,
    renderPomodoroSvg: renderPomodoroSvg,
    renderPage: renderPage,
    render: renderPage,
    mount: mountPage,
  };
});
