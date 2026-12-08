/* PhantomShade v0.8.0 — Tools, Hooks Hub, Remote Phone Toolbox, Notification/Audit Center,
 * Approval Rules, Silent Autostart & Update Center (#50, #51, #54, #55, #56, #57, #100)
 */
(function (root, factory) {
  var exported = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }
  if (root) {
    root.PhantomUpdateDialog = exported.UpdateDialog;
    var registerBoth = function () {
      if (root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
        root.PhantomApp.registerPage("tools-hooks", exported);
        root.PhantomApp.registerPage("notifications", exported.notificationsPage);
      }
    };
    registerBoth();
    if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
      document.addEventListener("DOMContentLoaded", function () {
        setTimeout(function () {
          registerBoth();
          if (root.PhantomApp && typeof root.PhantomApp.getActivePageId === "function") {
            var cur = root.PhantomApp.getActivePageId();
            if ((cur === "tools-hooks" || cur === "notifications") && typeof root.PhantomApp.rerenderCurrent === "function") {
              root.PhantomApp.rerenderCurrent();
            }
          }
          if (
            typeof window !== "undefined" &&
            typeof document.getElementById === "function" &&
            document.getElementById("app-titlebar") &&
            !document.getElementById("tb-update-btn") &&
            typeof document.querySelector === "function" &&
            typeof document.createElement === "function"
          ) {
            var tbRight = document.querySelector("#app-titlebar .titlebar-right");
            if (tbRight) {
              var updBtn = document.createElement("button");
              updBtn.id = "tb-update-btn";
              updBtn.type = "button";
              updBtn.className = "tb-chip";
              var trFn = (root.PhantomI18n && typeof root.PhantomI18n.t === "function")
                ? root.PhantomI18n.t
                : function (_k, fb) { return fb || ""; };
              updBtn.title = trFn("tools.update_btn_check", "Check for Updates");
              updBtn.textContent = "⬆ " + trFn("tools.update_title", "Update Center");
              updBtn.addEventListener("click", function () {
                var b = root.PhantomBridge || null;
                var ctx = {
                  t: trFn,
                  safeCall: b ? b.safeBridgeCall : null,
                  safeJson: b ? b.safeBridgeJson : null,
                  toast: b ? b.showToast : function () {},
                };
                exported.UpdateDialog.open(ctx);
              });
              var winCtrl = tbRight.querySelector(".tb-win-controls");
              if (winCtrl && typeof tbRight.insertBefore === "function") {
                tbRight.insertBefore(updBtn, winCtrl);
              } else if (typeof tbRight.appendChild === "function") {
                tbRight.appendChild(updBtn);
              }
            }
          }
        }, 0);
      });
    }
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderReleaseMarkdown(md) {
    var escaped = escapeHtml(md || "");
    var lines = escaped.split(/\r?\n/);
    var out = [];
    var inList = false;

    function inlineFmt(text) {
      return text
        .replace(/`([^`\n]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\[([^\]]+)\]\((https:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    }

    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      var mHead = line.match(/^(#{1,4})\s+(.+)$/);
      var mList = line.match(/^\s*[-*]\s+(.+)$/);
      if (mHead) {
        if (inList) { out.push("</ul>"); inList = false; }
        var tag = mHead[1].length <= 2 ? "h3" : "h4";
        out.push("<" + tag + ">" + inlineFmt(mHead[2]) + "</" + tag + ">");
      } else if (mList) {
        if (!inList) { out.push('<ul style="padding-left:18px;">'); inList = true; }
        out.push("<li>" + inlineFmt(mList[1]) + "</li>");
      } else {
        if (inList) { out.push("</ul>"); inList = false; }
        if (line.trim()) out.push("<div>" + inlineFmt(line) + "</div>");
        else out.push("<br/>");
      }
    }
    if (inList) out.push("</ul>");
    return out.join("");
  }

  function formatDiffHtml(diffText) {
    return escapeHtml(diffText || "")
      .split(/\r?\n/)
      .map(function (ln) {
        if (ln.indexOf("+") === 0 && ln.indexOf("+++") !== 0) {
          return '<div style="color:var(--success);">' + ln + "</div>";
        }
        if (ln.indexOf("-") === 0 && ln.indexOf("---") !== 0) {
          return '<div style="color:var(--error);">' + ln + "</div>";
        }
        if (ln.indexOf("@@") === 0) {
          return '<div style="color:var(--accent-text);">' + ln + "</div>";
        }
        return "<div>" + ln + "</div>";
      })
      .join("");
  }

  /* ── #57 Reusable Update Center Dialog ─────────────────── */
  var UpdateDialog = {
    open: async function (ctx) {
      if (typeof document === "undefined" || !ctx || !ctx.safeJson) return;
      var t = typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
      var oldModal = document.getElementById("ps-update-modal");
      if (oldModal && oldModal.parentNode) oldModal.parentNode.removeChild(oldModal);

      var overlay = document.createElement("div");
      overlay.id = "ps-update-modal";
      overlay.style.cssText =
        "position:fixed;inset:0;z-index:9500;background:rgba(0,0,0,0.58);display:flex;align-items:center;justify-content:center;padding:18px;";

      var card = document.createElement("div");
      card.className = "card";
      card.style.cssText = "width:min(640px,100%);max-height:82vh;overflow-y:auto;background:var(--popup-bg);";
      card.innerHTML =
        '<div class="card-head"><h3>' + escapeHtml(t("tools.update_title", "Update Center")) + '</h3><button id="upd-dlg-close" type="button" class="btn sm">×</button></div>' +
        '<div id="upd-dlg-body"><div class="muted">' + escapeHtml(t("common.loading", "Loading…")) + "</div></div>";

      overlay.appendChild(card);
      document.body.appendChild(overlay);

      var dlgPoll = null;
      function closeDlg() {
        if (dlgPoll) { clearInterval(dlgPoll); dlgPoll = null; }
        if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
      }

      var closeBtn = card.querySelector("#upd-dlg-close");
      if (closeBtn) closeBtn.addEventListener("click", closeDlg);
      overlay.addEventListener("click", function (ev) { if (ev.target === overlay) closeDlg(); });

      async function refreshDlg() {
        var checkRes = await ctx.safeJson("update_center_check", null);
        var body = card.querySelector("#upd-dlg-body");
        if (!body) return;
        var st = (checkRes && checkRes.updateState) || {};
        var ch = (checkRes && checkRes.channel) || "stable";
        var phase = st.phase || "idle";
        var pct = Number(st.progress || 0);
        var notesHtml = checkRes && (checkRes.body || checkRes.notes)
          ? '<div class="surface-note" style="max-height:240px;overflow-y:auto;">' + renderReleaseMarkdown(checkRes.body || checkRes.notes) + "</div>"
          : "";
        var statusLine = !checkRes || checkRes.offline
          ? '<span class="badge warn">' + escapeHtml(t("tools.update_offline", "Offline / rate-limited")) + "</span>"
          : checkRes.isNewer
            ? '<span class="badge ok">' + escapeHtml(t("tools.update_latest", "Latest: {ver}", { ver: checkRes.latest })) + "</span>"
            : '<span class="badge ok">' + escapeHtml(t("tools.update_uptodate", "Up to date")) + "</span>";

        body.innerHTML =
          '<div class="ctrl" style="justify-content:space-between;">' +
          '  <span>' + escapeHtml(t("tools.update_current", "Current: v{ver}", { ver: (checkRes && checkRes.currentVersion) || "" })) + "</span>" +
             statusLine +
          "</div>" +
          '<div class="ctrl">' +
          '  <label class="muted">' + escapeHtml(t("tools.update_channel", "Channel")) + "</label>" +
          '  <select id="upd-dlg-ch"><option value="stable"' + (ch === "stable" ? " selected" : "") + '>' + escapeHtml(t("tools.update_stable", "Stable")) + '</option><option value="beta"' + (ch === "beta" ? " selected" : "") + '>' + escapeHtml(t("tools.update_beta", "Beta")) + "</option></select>" +
          '  <button id="upd-dlg-recheck" type="button" class="btn sm">' + escapeHtml(t("tools.update_check", "Check Updates")) + "</button>" +
          (checkRes && checkRes.isNewer && phase !== "downloading" && phase !== "ready"
            ? '<button id="upd-dlg-dl" type="button" class="btn sm primary">' + escapeHtml(t("tools.update_download", "Download Update")) + "</button>"
            : "") +
          (phase === "downloading"
            ? '<button id="upd-dlg-cancel" type="button" class="btn sm danger">' + escapeHtml(t("tools.update_cancel", "Cancel")) + "</button>"
            : "") +
          (phase === "ready"
            ? '<button id="upd-dlg-apply" type="button" class="btn sm success">' + escapeHtml(t("tools.update_apply", "Restart & Apply")) + "</button>"
            : "") +
          "</div>" +
          (phase === "downloading" || phase === "ready"
            ? '<div style="height:10px;border-radius:999px;background:var(--code-bg);overflow:hidden;"><div style="height:100%;width:' + pct + '%;background:var(--accent);"></div></div>'
            : "") +
          notesHtml;

        if (body.querySelector("#upd-dlg-ch")) body.querySelector("#upd-dlg-ch").addEventListener("change", async function (e) {
          await ctx.safeJson("update_center_set_channel", e.target.value);
          refreshDlg();
        });
        if (body.querySelector("#upd-dlg-recheck")) body.querySelector("#upd-dlg-recheck").addEventListener("click", refreshDlg);
        if (body.querySelector("#upd-dlg-dl")) body.querySelector("#upd-dlg-dl").addEventListener("click", async function () {
          await ctx.safeJson("update_center_download");
          if (!dlgPoll) dlgPoll = setInterval(refreshDlg, 800);
          refreshDlg();
        });
        if (body.querySelector("#upd-dlg-cancel")) body.querySelector("#upd-dlg-cancel").addEventListener("click", async function () {
          await ctx.safeJson("update_center_cancel");
          refreshDlg();
        });
        if (body.querySelector("#upd-dlg-apply")) body.querySelector("#upd-dlg-apply").addEventListener("click", async function () {
          await ctx.safeJson("update_center_apply");
        });
      }

      refreshDlg();
    },
  };

  /* ═══════════════════════════════════════════════════════════
   * Page 1: Tools & Hooks (#50, #51, #56, #57)
   * ═══════════════════════════════════════════════════════════ */
  function renderToolsPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + escapeHtml(t("tools.hub_title", "Tools, Hooks & Remote Control")) + "</h1>" +
      '  <p class="page-subtitle">' + escapeHtml(t("tools.hub_subtitle", "Extensible AI Agent hooks, remote phone toolbox, silent autostart, and update center.")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <span id="th-heartbeat-pill" class="status-chip"><span id="th-heartbeat-dot" class="status-dot waiting"></span><span id="th-heartbeat-lbl">127.0.0.1:47825</span></span>' +
      '    <button id="th-hook-test" type="button" class="btn primary sm">' + escapeHtml(t("tools.test_hook", "Send Simulated Coding/Error")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div id="th-stage-body">' +
      '  <div class="skeleton-wrap"><div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div></div>' +
      "</div>"
    );
  }

  function mountToolsPage(rootEl, ctx) {
    var alive = true;
    var hbTimer = null;
    var agents = [];
    var phoneStatus = {};
    var autostartInfo = { mode: "off", command: "" };
    var updateInfo = { currentVersion: "", channel: "stable", updateState: {} };
    var lastCheckResult = null;
    var diffPreview = null;
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var qs = function (sel) { return rootEl && typeof rootEl.querySelector === "function" ? rootEl.querySelector(sel) : null; };

    function updateHeartbeatUi(res, paused) {
      var dot = qs("#th-heartbeat-dot");
      var lbl = qs("#th-heartbeat-lbl");
      if (!dot || !lbl) return;
      if (paused) {
        dot.className = "status-dot waiting";
        lbl.textContent = t("tools.heartbeat_paused", "Polling paused (hidden)");
        return;
      }
      if (res && res.ok) {
        dot.className = "status-dot online";
        lbl.textContent = t("tools.heartbeat_live", "Hook Server Online ({ms} ms · v{ver})", {
          ms: res.latencyMs || 0,
          ver: res.version || "",
        });
      } else {
        dot.className = "status-dot offline";
        lbl.textContent = t("tools.heartbeat_down", "Hook Server Offline (127.0.0.1:47825)");
      }
    }

    async function pollHeartbeat() {
      if (!alive) return;
      if (typeof document !== "undefined" && document.hidden) {
        updateHeartbeatUi(null, true);
        return;
      }
      try {
        var res = await ctx.safeJson("hooks_health_check");
        if (alive) updateHeartbeatUi(res, false);
      } catch (_) {
        if (alive) updateHeartbeatUi(null, false);
      }
    }

    function onVisibilityChange() {
      if (typeof document !== "undefined" && !document.hidden) pollHeartbeat();
      else updateHeartbeatUi(null, true);
    }

    if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
      document.addEventListener("visibilitychange", onVisibilityChange);
    }

    function renderWorkspace() {
      var body = qs("#th-stage-body");
      if (!body) return;
      var st = (ctx && typeof ctx.getState === "function" && ctx.getState()) || {};
      var exts = Array.isArray(st.extWindows) ? st.extWindows : [];

      var agentCards = agents.map(function (ag) {
        var detBadge = ag.detected
          ? '<span class="badge ok">' + escapeHtml(t("tools.agent_detected", "Detected")) + "</span>"
          : '<span class="badge">' + escapeHtml(t("tools.agent_missing", "Not Detected")) + "</span>";
        var hookBadge = ag.hookInstalled
          ? '<span class="badge ok">' + escapeHtml(t("tools.agent_hooked", "Hook Installed")) + "</span>"
          : '<span class="badge warn">' + escapeHtml(t("tools.agent_unhooked", "Not Hooked")) + "</span>";
        return (
          '<div class="device-row">' +
          '  <div class="card-head">' +
          '    <div><strong>' + escapeHtml(ag.name || ag.id) + '</strong> <span class="muted mono">' + escapeHtml(ag.format || "") + "</span></div>" +
          '    <div class="ctrl">' + detBadge + hookBadge + "</div>" +
          "  </div>" +
          '  <div class="muted mono" style="word-break:break-all;">' + escapeHtml(ag.configFile || "") + "</div>" +
          '  <div class="ctrl">' +
          '    <button type="button" class="btn sm th-hook-preview" data-agent="' + escapeHtml(ag.id) + '">' + escapeHtml(t("tools.btn_preview_diff", "Preview Diff")) + "</button>" +
          '    <button type="button" class="btn sm primary th-hook-install" data-agent="' + escapeHtml(ag.id) + '">' + escapeHtml(t("tools.btn_install_hook", "Install (.bak Backup)")) + "</button>" +
          (ag.hookInstalled
            ? '<button type="button" class="btn sm danger th-hook-uninst" data-agent="' + escapeHtml(ag.id) + '">' + escapeHtml(t("tools.btn_uninstall_hook", "Remove Hook")) + "</button>"
            : "") +
          "  </div>" +
          "</div>"
        );
      }).join("");

      var diffCard = diffPreview
        ? '<div class="card" id="th-diff-card">' +
          '  <div class="card-head"><h3>' + escapeHtml(t("tools.diff_title", "Config Diff Preview — {name}", { name: diffPreview.name || diffPreview.id })) + '</h3><button id="th-diff-close" type="button" class="btn sm">×</button></div>' +
          '  <div class="muted mono">' + escapeHtml(diffPreview.configFile || "") + "</div>" +
          '  <div class="code-block">' + (diffPreview.diff ? formatDiffHtml(diffPreview.diff) : '<span class="muted">' + escapeHtml(t("tools.diff_empty", "No changes needed.")) + "</span>") + "</div>" +
          "</div>"
        : "";

      // Phone telemetry summary (#51)
      var devs = phoneStatus.devices || {};
      var devKeys = Object.keys(devs);
      var firstDev = devKeys.length ? devs[devKeys[0]] : null;
      var rttMap = phoneStatus.rtt || {};
      var rttKeys = Object.keys(rttMap);
      var firstRtt = rttKeys.length ? rttMap[rttKeys[0]] : null;
      var phoneConnBadge = phoneStatus.connected
        ? '<span class="badge ok">' + escapeHtml(t("tools.phone_online", "Phone Online")) + "</span>"
        : '<span class="badge warn">' + escapeHtml(t("tools.phone_offline", "Phone Offline")) + "</span>";
      var phoneChips = "";
      if (firstDev && firstDev.battery != null && Number(firstDev.battery) >= 0) {
        phoneChips += '<span class="status-chip ok">🔋 ' + escapeHtml(t("tools.phone_battery", "Battery: {pct}%{charging}", { pct: firstDev.battery, charging: firstDev.charging ? " ⚡" : "" })) + "</span>";
      }
      if (firstRtt && firstRtt.rttMs != null) {
        phoneChips += '<span class="status-chip">📡 ' + escapeHtml(t("tools.phone_latency", "RTT: {ms} ms", { ms: firstRtt.rttMs })) + "</span>";
      }

      var curMode = autostartInfo.mode || "off";
      var updSt = updateInfo.updateState || {};
      var updPhase = updSt.phase || "idle";
      var updNotesHtml = lastCheckResult && (lastCheckResult.body || lastCheckResult.notes)
        ? '<div class="surface-note" style="max-height:180px;overflow-y:auto;">' + renderReleaseMarkdown(lastCheckResult.body || lastCheckResult.notes) + "</div>"
        : "";

      var extHtml = exts.length
        ? exts.map(function (ew) {
            return '<button type="button" class="btn sm th-open-ext" data-ext="' + escapeHtml(ew.id) + '">' + escapeHtml(ew.title || ew.id) + "</button>";
          }).join("")
        : '<span class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</span>";

      body.innerHTML =
        diffCard +
        '<div class="grid-2">' +
        '  <div class="card">' +
        '    <div class="card-head"><h3>' + escapeHtml(t("tools.hooks_title", "AI Agent Hooks")) + '</h3><span class="badge">' + escapeHtml(agents.length) + "</span></div>" +
        '    <div style="display:flex;flex-direction:column;gap:8px;">' + (agentCards || '<div class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</div>") + "</div>" +
        "  </div>" +
        '  <div style="display:flex;flex-direction:column;gap:var(--list-gap);">' +
        '    <div class="card">' +
        '      <div class="card-head"><h3>' + escapeHtml(t("tools.phone_box_title", "Remote Phone Toolbox")) + "</h3>" + phoneConnBadge + "</div>" +
        '      <div class="chip-row">' + phoneChips + '<button id="th-phone-refresh" type="button" class="btn sm">' + escapeHtml(t("tools.phone_status_refresh", "Refresh Status")) + "</button></div>" +
        '      <div class="ctrl"><button id="th-phone-ring" type="button" class="btn primary sm">🔔 ' + escapeHtml(t("tools.phone_ring", "Ring / Find My Phone")) + '</button><button id="th-pet-show" type="button" class="btn sm">' + escapeHtml(t("tools.phone_pet_show", "Show Phone Pet")) + '</button><button id="th-pet-hide" type="button" class="btn sm">' + escapeHtml(t("tools.phone_pet_hide", "Hide Phone Pet")) + "</button></div>" +
        '      <div class="ctrl"><input id="th-url-input" type="text" style="flex:1;" placeholder="' + escapeHtml(t("tools.phone_url_placeholder", "https://example.com")) + '" /><button id="th-url-send" type="button" class="btn sm">' + escapeHtml(t("tools.phone_push_url", "Open URL on Phone")) + "</button></div>" +
        '      <div class="ctrl"><input id="th-msg-input" type="text" style="flex:1;" placeholder="' + escapeHtml(t("tools.phone_msg_placeholder", "Reminder message…")) + '" /><button id="th-msg-send" type="button" class="btn sm">' + escapeHtml(t("tools.phone_push_msg", "Push Reminder")) + "</button></div>" +
        "    </div>" +
        '    <div class="card">' +
        '      <h3>' + escapeHtml(t("tools.autostart_title", "Windows Startup Mode")) + "</h3>" +
        '      <select id="th-autostart-mode">' +
        '        <option value="off"' + (curMode === "off" ? " selected" : "") + ">" + escapeHtml(t("tools.autostart_off", "Disabled")) + "</option>" +
        '        <option value="normal"' + (curMode === "normal" ? " selected" : "") + ">" + escapeHtml(t("tools.autostart_normal", "Start & Open Main Window")) + "</option>" +
        '        <option value="silent"' + (curMode === "silent" ? " selected" : "") + ">" + escapeHtml(t("tools.autostart_silent", "Silent Resident (--resident)")) + "</option>" +
        "      </select>" +
        (autostartInfo.command ? '<div class="code-block">' + escapeHtml(autostartInfo.command) + "</div>" : "") +
        '      <div class="ctrl"><button id="th-autostart-apply" type="button" class="btn sm primary">' + escapeHtml(t("tools.autostart_apply", "Apply Startup Mode")) + "</button></div>" +
        "    </div>" +
        '    <div class="card">' +
        '      <div class="card-head"><h3>' + escapeHtml(t("tools.update_title", "Update Center")) + '</h3><span class="badge">' + escapeHtml(t("tools.update_current", "Current: v{ver}", { ver: updateInfo.currentVersion || "" })) + "</span></div>" +
        '      <div class="ctrl">' +
        '        <select id="th-upd-channel"><option value="stable"' + (updateInfo.channel === "stable" ? " selected" : "") + '>' + escapeHtml(t("tools.update_stable", "Stable")) + '</option><option value="beta"' + (updateInfo.channel === "beta" ? " selected" : "") + '>' + escapeHtml(t("tools.update_beta", "Beta")) + "</option></select>" +
        '        <button id="th-upd-check" type="button" class="btn sm primary">' + escapeHtml(t("tools.update_check", "Check Updates")) + "</button>" +
        '        <button id="th-upd-dialog" type="button" class="btn sm">' + escapeHtml(t("tools.update_open_dialog", "Open Update Dialog")) + "</button>" +
        (updPhase === "ready" ? '<button id="th-upd-apply" type="button" class="btn sm success">' + escapeHtml(t("tools.update_apply", "Restart & Apply")) + "</button>" : "") +
        "      </div>" +
               updNotesHtml +
        "    </div>" +
        '    <div class="card">' +
        '      <h3>' + escapeHtml(t("tools.ext_title", "Registered Extensions")) + "</h3>" +
        '      <div class="chip-row">' + extHtml + "</div>" +
        "    </div>" +
        "  </div>" +
        "</div>";

      // Wire agent hook actions
      if (rootEl && typeof rootEl.querySelectorAll === "function") {
        rootEl.querySelectorAll(".th-hook-preview").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            diffPreview = await ctx.safeJson("hooks_preview_diff", btn.getAttribute("data-agent") || "");
            if (alive) renderWorkspace();
          });
        });
        rootEl.querySelectorAll(".th-hook-install").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            var res = await ctx.safeJson("hooks_install", btn.getAttribute("data-agent") || "");
            if (alive) {
              ctx.toast((res && res.ok) ? t("common.success", "Done") : ((res && res.error) || t("common.error", "Error")), (res && res.ok) ? "success" : "error");
              await loadAll();
            }
          });
        });
        rootEl.querySelectorAll(".th-hook-uninst").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            var res = await ctx.safeJson("hooks_uninstall", btn.getAttribute("data-agent") || "");
            if (alive) {
              ctx.toast((res && res.ok) ? t("common.success", "Done") : t("common.error", "Error"), (res && res.ok) ? "success" : "error");
              await loadAll();
            }
          });
        });
        rootEl.querySelectorAll(".th-open-ext").forEach(function (btn) {
          btn.addEventListener("click", function () {
            ctx.safeCall("open_ext_window", btn.getAttribute("data-ext") || "");
          });
        });
      }
      if (qs("#th-diff-close")) qs("#th-diff-close").addEventListener("click", function () {
        diffPreview = null;
        renderWorkspace();
      });

      // Wire remote phone toolbox (#51)
      if (qs("#th-phone-refresh")) qs("#th-phone-refresh").addEventListener("click", async function () {
        phoneStatus = (await ctx.safeJson("tools_get_phone_status", true)) || phoneStatus;
        if (alive) renderWorkspace();
      });
      if (qs("#th-phone-ring")) qs("#th-phone-ring").addEventListener("click", async function () {
        var r = await ctx.safeJson("tools_find_my_phone", 30);
        ctx.toast((r && r.ok) ? t("common.success", "Done") : ((r && r.error) || t("tools.phone_offline", "Offline")), (r && r.ok) ? "success" : "error");
      });
      if (qs("#th-url-send")) qs("#th-url-send").addEventListener("click", async function () {
        var u = qs("#th-url-input") ? qs("#th-url-input").value.trim() : "";
        var r = await ctx.safeJson("tools_push_url_to_phone", u);
        ctx.toast((r && r.ok) ? t("common.success", "Done") : ((r && r.error) || t("common.error", "Error")), (r && r.ok) ? "success" : "error");
      });
      if (qs("#th-msg-send")) qs("#th-msg-send").addEventListener("click", async function () {
        var m = qs("#th-msg-input") ? qs("#th-msg-input").value.trim() : "";
        var r = await ctx.safeJson("tools_push_reminder_to_phone", m, "info");
        ctx.toast((r && r.ok) ? t("common.success", "Done") : ((r && r.error) || t("common.error", "Error")), (r && r.ok) ? "success" : "error");
      });
      if (qs("#th-pet-show")) qs("#th-pet-show").addEventListener("click", async function () {
        var r = await ctx.safeJson("tools_toggle_phone_pet", true);
        ctx.toast((r && r.ok) ? t("common.success", "Done") : t("tools.phone_not_supported", "Not connected or unsupported"), (r && r.ok) ? "success" : "info");
      });
      if (qs("#th-pet-hide")) qs("#th-pet-hide").addEventListener("click", async function () {
        var r = await ctx.safeJson("tools_toggle_phone_pet", false);
        ctx.toast((r && r.ok) ? t("common.success", "Done") : t("tools.phone_not_supported", "Not connected or unsupported"), (r && r.ok) ? "success" : "info");
      });

      // Wire autostart silent mode (#56)
      if (qs("#th-autostart-apply")) qs("#th-autostart-apply").addEventListener("click", async function () {
        var m = qs("#th-autostart-mode") ? qs("#th-autostart-mode").value : "off";
        var enabled = m !== "off";
        var silent = m === "silent";
        autostartInfo = (await ctx.safeJson("set_autostart_mode", enabled, silent)) || autostartInfo;
        if (alive) {
          ctx.toast(t("common.success", "Done"), "success");
          renderWorkspace();
        }
      });

      // Wire update center (#57)
      if (qs("#th-upd-channel")) qs("#th-upd-channel").addEventListener("change", async function () {
        await ctx.safeJson("update_center_set_channel", qs("#th-upd-channel").value);
        updateInfo = (await ctx.safeJson("update_center_get_status")) || updateInfo;
      });
      if (qs("#th-upd-check")) qs("#th-upd-check").addEventListener("click", async function () {
        lastCheckResult = await ctx.safeJson("update_center_check", qs("#th-upd-channel") ? qs("#th-upd-channel").value : null);
        if (alive) {
          if (lastCheckResult && lastCheckResult.offline) ctx.toast(t("tools.update_offline", "Offline"), "info");
          renderWorkspace();
        }
      });
      if (qs("#th-upd-dialog")) qs("#th-upd-dialog").addEventListener("click", function () {
        UpdateDialog.open(ctx);
      });
      if (qs("#th-upd-apply")) qs("#th-upd-apply").addEventListener("click", function () {
        ctx.safeJson("update_center_apply");
      });
    }

    async function loadAll() {
      var body = qs("#th-stage-body");
      try {
        var res = await Promise.all([
          ctx.safeJson("hooks_list_agents"),
          ctx.safeJson("tools_get_phone_status", false),
          ctx.safeJson("get_autostart_mode"),
          ctx.safeJson("update_center_get_status"),
        ]);
        if (!alive) return;
        agents = Array.isArray(res[0]) ? res[0] : [];
        phoneStatus = res[1] || {};
        autostartInfo = res[2] || autostartInfo;
        updateInfo = res[3] || updateInfo;
        renderWorkspace();
        pollHeartbeat();
      } catch (err) {
        if (!alive) return;
        if (ctx.renderError && body) ctx.renderError(body, err.message || String(err), loadAll);
      }
    }

    if (qs("#th-hook-test")) qs("#th-hook-test").addEventListener("click", async function () {
      await ctx.safeJson("test_agent_hook");
      ctx.toast(t("common.success", "Done"), "success");
    });

    loadAll();
    hbTimer = setInterval(pollHeartbeat, 5000);

    return function unmount() {
      alive = false;
      if (hbTimer) { clearInterval(hbTimer); hbTimer = null; }
      if (typeof document !== "undefined" && typeof document.removeEventListener === "function") {
        document.removeEventListener("visibilitychange", onVisibilityChange);
      }
    };
  }

  /* ═══════════════════════════════════════════════════════════
   * Page 2: Notification, Audit & Approval Rules Center (#54, #55, #100)
   * ═══════════════════════════════════════════════════════════ */
  function renderNotifPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var st = ctx && typeof ctx.getState === "function" ? ctx.getState() : null;
    var dnd = Boolean(st && st.stats && st.stats.dnd);
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + escapeHtml(t("notif.page_title", "Notifications & Audit")) + "</h1>" +
      '  <p class="page-subtitle">' + escapeHtml(t("notif.page_subtitle", "3D filtered notifications, UTF-8-BOM CSV/JSON export, and approval rules.")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <button id="nf-dnd-btn" type="button" class="btn sm ' + (dnd ? "primary" : "") + '">' + escapeHtml(t("notif.dnd_toggle", "Do Not Disturb")) + ": " + (dnd ? "ON" : "OFF") + "</button>" +
      '    <button id="nf-test-btn" type="button" class="btn sm">' + escapeHtml(t("notif.send_test", "Send Test Bubble")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div class="ctrl" style="margin-bottom:4px;">' +
      '  <button id="nf-tab-hist" type="button" class="btn opt active">' + escapeHtml(t("tools.notif_tab_history", "Notifications")) + "</button>" +
      '  <button id="nf-tab-audit" type="button" class="btn opt">' + escapeHtml(t("tools.notif_tab_audit", "Audit Log")) + "</button>" +
      '  <button id="nf-tab-rules" type="button" class="btn opt">' + escapeHtml(t("tools.notif_tab_rules", "Approvals & Rules")) + "</button>" +
      "</div>" +
      '<div id="nf-stage-body">' +
      '  <div class="skeleton-wrap"><div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div></div>' +
      "</div>"
    );
  }

  function mountNotifPage(rootEl, ctx) {
    var alive = true;
    var activeTab = "history";
    var filters = { query: "", source: "all", level: "all", dateFrom: "", dateTo: "" };
    var selectedIds = {};
    var notifData = { items: [], total: 0, filtered: 0 };
    var auditItems = [];
    var rulesData = { enabled: true, blacklist: [], whitelist: [], sessionAllowed: [] };
    var pendingApprovals = [];
    var approvalHistory = [];
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var qs = function (sel) { return rootEl && typeof rootEl.querySelector === "function" ? rootEl.querySelector(sel) : null; };

    function renderHistoryTab() {
      var body = qs("#nf-stage-body");
      if (!body) return;
      var items = Array.isArray(notifData.items) ? notifData.items : [];
      var selCount = Object.keys(selectedIds).filter(function (k) { return selectedIds[k]; }).length;

      var rowsHtml = items.length
        ? items.map(function (it) {
            var checked = selectedIds[String(it.id)] ? " checked" : "";
            return (
              '<div class="row">' +
              '  <div class="ctrl grow">' +
              '    <input type="checkbox" class="nf-row-chk" data-id="' + escapeHtml(it.id) + '"' + checked + " />" +
              '    <span class="badge">' + escapeHtml(it.source || "system") + "</span>" +
              '    <span class="badge ' + (it.level === "error" ? "danger" : (it.level === "warn" ? "warn" : "ok")) + '">' + escapeHtml(it.level || "info") + "</span>" +
              '    <span>' + escapeHtml(it.text || "") + "</span>" +
              "  </div>" +
              '  <div class="ctrl">' +
              '    <span class="muted mono">' + escapeHtml(new Date(it.ts || 0).toLocaleString()) + "</span>" +
              '    <button type="button" class="btn sm nf-copy-btn" data-text="' + escapeHtml(it.text || "") + '">' + escapeHtml(t("tools.notif_copy", "Copy")) + "</button>" +
              '    <button type="button" class="btn sm danger nf-del-btn" data-id="' + escapeHtml(it.id) + '">' + escapeHtml(t("tools.notif_delete", "Delete")) + "</button>" +
              "  </div>" +
              "</div>"
            );
          }).join("")
        : '<div class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</div>";

      body.innerHTML =
        '<div class="card">' +
        '  <div class="ctrl">' +
        '    <input id="nf-q" type="search" value="' + escapeHtml(filters.query) + '" placeholder="' + escapeHtml(t("tools.notif_search_ph", "Filter text…")) + '" style="flex:1;min-width:160px;" />' +
        '    <select id="nf-src">' +
        '      <option value="all">' + escapeHtml(t("tools.notif_all", "All")) + " (Source)</option>" +
        '      <option value="agent-hook"' + (filters.source === "agent-hook" ? " selected" : "") + ">agent-hook</option>" +
        '      <option value="voice"' + (filters.source === "voice" ? " selected" : "") + ">voice</option>" +
        '      <option value="phone"' + (filters.source === "phone" ? " selected" : "") + ">phone</option>" +
        '      <option value="system"' + (filters.source === "system" ? " selected" : "") + ">system</option>" +
        "    </select>" +
        '    <select id="nf-lvl">' +
        '      <option value="all">' + escapeHtml(t("tools.notif_all", "All")) + " (Level)</option>" +
        '      <option value="info"' + (filters.level === "info" ? " selected" : "") + ">info</option>" +
        '      <option value="success"' + (filters.level === "success" ? " selected" : "") + ">success</option>" +
        '      <option value="warn"' + (filters.level === "warn" ? " selected" : "") + ">warn</option>" +
        '      <option value="error"' + (filters.level === "error" ? " selected" : "") + ">error</option>" +
        "    </select>" +
        '    <label class="muted">' + escapeHtml(t("tools.notif_from", "From")) + ' <input id="nf-from" type="date" value="' + escapeHtml(filters.dateFrom) + '" style="background:var(--surface-elevated);color:var(--text-primary);border:1px solid var(--border);border-radius:8px;padding:4px 8px;" /></label>' +
        '    <label class="muted">' + escapeHtml(t("tools.notif_to", "To")) + ' <input id="nf-to" type="date" value="' + escapeHtml(filters.dateTo) + '" style="background:var(--surface-elevated);color:var(--text-primary);border:1px solid var(--border);border-radius:8px;padding:4px 8px;" /></label>' +
        "  </div>" +
        '  <div class="ctrl">' +
        '    <button id="nf-exp-csv" type="button" class="btn sm">' + escapeHtml(t("tools.notif_export_csv", "Export CSV")) + "</button>" +
        '    <button id="nf-exp-json" type="button" class="btn sm">' + escapeHtml(t("tools.notif_export_json", "Export JSON")) + "</button>" +
        '    <button id="nf-del-batch" type="button" class="btn sm danger"' + (selCount ? "" : " disabled") + ">" + escapeHtml(t("tools.notif_delete_selected", "Delete Selected ({count})", { count: selCount })) + "</button>" +
        '    <input id="nf-prune-days" type="number" min="0" max="365" value="30" style="width:72px;" />' +
        '    <button id="nf-prune-btn" type="button" class="btn sm">' + escapeHtml(t("tools.notif_prune_btn", "Prune Old")) + "</button>" +
        '    <span class="muted mono">' + escapeHtml(notifData.filtered + " / " + notifData.total) + "</span>" +
        "  </div>" +
        '  <div>' + rowsHtml + "</div>" +
        "</div>";

      if (qs("#nf-q")) qs("#nf-q").addEventListener("input", function () { filters.query = qs("#nf-q").value; loadTab(); });
      if (qs("#nf-src")) qs("#nf-src").addEventListener("change", function () { filters.source = qs("#nf-src").value; loadTab(); });
      if (qs("#nf-lvl")) qs("#nf-lvl").addEventListener("change", function () { filters.level = qs("#nf-lvl").value; loadTab(); });
      if (qs("#nf-from")) qs("#nf-from").addEventListener("change", function () { filters.dateFrom = qs("#nf-from").value; loadTab(); });
      if (qs("#nf-to")) qs("#nf-to").addEventListener("change", function () { filters.dateTo = qs("#nf-to").value; loadTab(); });

      if (qs("#nf-exp-csv")) qs("#nf-exp-csv").addEventListener("click", async function () {
        var r = await ctx.safeJson("notif_export", "csv", JSON.stringify(filters));
        if (r && r.ok) ctx.toast(t("common.copied", "Exported") + ": " + r.path, "success");
      });
      if (qs("#nf-exp-json")) qs("#nf-exp-json").addEventListener("click", async function () {
        var r = await ctx.safeJson("notif_export", "json", JSON.stringify(filters));
        if (r && r.ok) ctx.toast(t("common.copied", "Exported") + ": " + r.path, "success");
      });
      if (qs("#nf-del-batch")) qs("#nf-del-batch").addEventListener("click", async function () {
        var ids = Object.keys(selectedIds).filter(function (k) { return selectedIds[k]; }).map(Number);
        if (!ids.length) return;
        await ctx.safeJson("notif_delete_batch", JSON.stringify(ids));
        selectedIds = {};
        loadTab();
      });
      if (qs("#nf-prune-btn")) qs("#nf-prune-btn").addEventListener("click", async function () {
        var days = parseInt(qs("#nf-prune-days") ? qs("#nf-prune-days").value : 30, 10);
        await ctx.safeJson("notif_prune_older", days);
        loadTab();
      });

      if (rootEl && typeof rootEl.querySelectorAll === "function") {
        rootEl.querySelectorAll(".nf-row-chk").forEach(function (chk) {
          chk.addEventListener("change", function () {
            var id = chk.getAttribute("data-id") || "";
            selectedIds[id] = Boolean(chk.checked);
            var cnt = Object.keys(selectedIds).filter(function (k) { return selectedIds[k]; }).length;
            var btn = qs("#nf-del-batch");
            if (btn) {
              btn.disabled = cnt === 0;
              btn.textContent = t("tools.notif_delete_selected", "Delete Selected ({count})", { count: cnt });
            }
          });
        });
        rootEl.querySelectorAll(".nf-copy-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeCall("copy_text", btn.getAttribute("data-text") || "");
            ctx.toast(t("common.copied", "Copied"), "success");
          });
        });
        rootEl.querySelectorAll(".nf-del-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeJson("notif_delete", Number(btn.getAttribute("data-id") || 0));
            loadTab();
          });
        });
      }
    }

    function renderAuditTab() {
      var body = qs("#nf-stage-body");
      if (!body) return;
      var rowsHtml = auditItems.length
        ? auditItems.map(function (a) {
            return (
              '<div class="audit-row">' +
              '  <span class="muted mono">' + escapeHtml(new Date(a.ts || 0).toLocaleString()) + "</span>" +
              '  <span>' + escapeHtml(a.deviceName || a.deviceId || "local") + "</span>" +
              '  <span class="mono">' + escapeHtml(a.type || "") + "</span>" +
              '  <span>' + escapeHtml(a.summary || "") + "</span>" +
              '  <span class="badge ' + (a.result === "allowed" ? "ok" : "danger") + '">' + escapeHtml(a.result || "") + "</span>" +
              "</div>"
            );
          }).join("")
        : '<div class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</div>";

      body.innerHTML = '<div class="card"><div class="audit-list">' + rowsHtml + "</div></div>";
    }

    function renderRulesTab() {
      var body = qs("#nf-stage-body");
      if (!body) return;

      var pendingHtml = pendingApprovals.length
        ? pendingApprovals.map(function (p) {
            return (
              '<div class="device-row">' +
              '  <div class="card-head"><strong>' + escapeHtml(p.toolName || "tool") + '</strong><span class="muted mono">' + escapeHtml(p.requestId || "") + "</span></div>" +
              '  <div class="code-block">' + escapeHtml(p.summary || "") + "</div>" +
              '  <div class="ctrl">' +
              '    <button type="button" class="btn sm success ap-act" data-rid="' + escAttr(p.requestId) + '" data-dec="allow" data-sess="0">' + escapeHtml(t("tools.rules_allow", "Allow Once")) + "</button>" +
              '    <button type="button" class="btn sm primary ap-act" data-rid="' + escAttr(p.requestId) + '" data-dec="allow" data-sess="1">' + escapeHtml(t("tools.rules_allow_session", "Always Allow This Tool (Session)")) + "</button>" +
              '    <button type="button" class="btn sm danger ap-act" data-rid="' + escAttr(p.requestId) + '" data-dec="deny" data-sess="0">' + escapeHtml(t("tools.rules_deny", "Deny")) + "</button>" +
              "  </div>" +
              "</div>"
            );
          }).join("")
        : '<div class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</div>";

      function renderChips(listType, arr) {
        if (!arr || !arr.length) return '<span class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</span>";
        return arr.map(function (pat) {
          return (
            '<span class="status-chip">' +
            '  <span class="mono">' + escapeHtml(pat) + "</span>" +
            '  <button type="button" class="btn sm rule-rm-btn" data-list="' + escapeHtml(listType) + '" data-pat="' + escapeHtml(pat) + '">×</button>' +
            "</span>"
          );
        }).join("");
      }

      var sessChips = (rulesData.sessionAllowed || []).length
        ? rulesData.sessionAllowed.map(function (s) { return '<span class="status-chip ok mono">' + escapeHtml(s) + "</span>"; }).join("")
        : '<span class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</span>";

      var histHtml = approvalHistory.length
        ? approvalHistory.map(function (h) {
            return (
              '<div class="row">' +
              '  <div class="ctrl grow">' +
              '    <span class="badge ' + (h.decision === "allow" ? "ok" : "danger") + '">' + escapeHtml(h.decision || "") + "</span>" +
              '    <span class="badge">' + escapeHtml(h.ruleType || "manual") + "</span>" +
              '    <strong>' + escapeHtml(h.toolName || "") + "</strong>" +
              '    <span class="muted">' + escapeHtml(h.reason || h.summary || "") + "</span>" +
              "  </div>" +
              '  <span class="muted mono">' + escapeHtml(new Date(h.ts || 0).toLocaleString()) + "</span>" +
              "</div>"
            );
          }).join("")
        : '<div class="muted">' + escapeHtml(t("common.empty", "No items yet")) + "</div>";

      body.innerHTML =
        '<div class="card"><h3>' + escapeHtml(t("tools.rules_pending_title", "Pending Approvals")) + "</h3>" + pendingHtml + "</div>" +
        '<div class="card">' +
        '  <div class="card-head"><h3>' + escapeHtml(t("tools.rules_session_title", "Session Allowlist")) + '</h3><button id="ap-sess-clr" type="button" class="btn sm">' + escapeHtml(t("tools.rules_session_clear", "Clear Session Allowlist")) + "</button></div>" +
        '  <div class="chip-row">' + sessChips + "</div>" +
        "</div>" +
        '<div class="grid-2">' +
        '  <div class="card">' +
        '    <h3>' + escapeHtml(t("tools.rules_blacklist", "Blacklist Keywords (Auto-Deny)")) + "</h3>" +
        '    <div class="ctrl"><input id="ap-bl-in" type="text" style="flex:1;" placeholder="' + escapeHtml(t("tools.rules_pattern_ph", "Keyword or re:regex…")) + '" /><button id="ap-bl-add" type="button" class="btn sm danger">' + escapeHtml(t("tools.rules_add", "Add Rule")) + "</button></div>" +
        '    <div class="chip-row">' + renderChips("blacklist", rulesData.blacklist) + "</div>" +
        "  </div>" +
        '  <div class="card">' +
        '    <h3>' + escapeHtml(t("tools.rules_whitelist", "Whitelist Keywords (Auto-Allow)")) + "</h3>" +
        '    <div class="ctrl"><input id="ap-wl-in" type="text" style="flex:1;" placeholder="' + escapeHtml(t("tools.rules_pattern_ph", "Keyword or re:regex…")) + '" /><button id="ap-wl-add" type="button" class="btn sm primary">' + escapeHtml(t("tools.rules_add", "Add Rule")) + "</button></div>" +
        '    <div class="chip-row">' + renderChips("whitelist", rulesData.whitelist) + "</div>" +
        "  </div>" +
        "</div>" +
        '<div class="card"><h3>' + escapeHtml(t("tools.rules_history_title", "Approval History")) + "</h3>" + histHtml + "</div>";

      if (qs("#ap-sess-clr")) qs("#ap-sess-clr").addEventListener("click", async function () {
        await ctx.safeJson("approval_session_clear");
        loadTab();
      });
      if (qs("#ap-bl-add")) qs("#ap-bl-add").addEventListener("click", async function () {
        var pat = qs("#ap-bl-in") ? qs("#ap-bl-in").value.trim() : "";
        if (!pat) return;
        rulesData.blacklist = (rulesData.blacklist || []).concat([pat]);
        await ctx.safeJson("approval_rules_save", JSON.stringify(rulesData));
        loadTab();
      });
      if (qs("#ap-wl-add")) qs("#ap-wl-add").addEventListener("click", async function () {
        var pat = qs("#ap-wl-in") ? qs("#ap-wl-in").value.trim() : "";
        if (!pat) return;
        rulesData.whitelist = (rulesData.whitelist || []).concat([pat]);
        await ctx.safeJson("approval_rules_save", JSON.stringify(rulesData));
        loadTab();
      });
      if (rootEl && typeof rootEl.querySelectorAll === "function") {
        rootEl.querySelectorAll(".rule-rm-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            var lt = btn.getAttribute("data-list");
            var pat = btn.getAttribute("data-pat");
            rulesData[lt] = (rulesData[lt] || []).filter(function (x) { return x !== pat; });
            await ctx.safeJson("approval_rules_save", JSON.stringify(rulesData));
            loadTab();
          });
        });
        rootEl.querySelectorAll(".ap-act").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeJson(
              "resolve_approval_with_session",
              btn.getAttribute("data-rid") || "",
              btn.getAttribute("data-dec") || "deny",
              btn.getAttribute("data-sess") === "1"
            );
            loadTab();
          });
        });
      }
    }

    function escAttr(v) { return escapeHtml(v); }

    async function loadTab() {
      var body = qs("#nf-stage-body");
      try {
        if (activeTab === "audit") {
          auditItems = (await ctx.safeJson("audit_query_advanced", JSON.stringify(filters))) || [];
          if (alive) renderAuditTab();
        } else if (activeTab === "rules") {
          var rr = await Promise.all([
            ctx.safeJson("approval_rules_get"),
            ctx.safeJson("approval_pending_list"),
            ctx.safeJson("approval_history_list", 100, ""),
          ]);
          if (!alive) return;
          rulesData = rr[0] || rulesData;
          pendingApprovals = Array.isArray(rr[1]) ? rr[1] : [];
          approvalHistory = Array.isArray(rr[2]) ? rr[2] : [];
          renderRulesTab();
        } else {
          notifData = (await ctx.safeJson("notif_query", JSON.stringify(filters))) || notifData;
          if (alive) renderHistoryTab();
        }
      } catch (err) {
        if (!alive) return;
        if (ctx.renderError && body) ctx.renderError(body, err.message || String(err), loadTab);
      }
    }

    function selectSubTab(next) {
      activeTab = next;
      [["#nf-tab-hist", "history"], ["#nf-tab-audit", "audit"], ["#nf-tab-rules", "rules"]].forEach(function (pair) {
        var el = qs(pair[0]);
        if (el && el.classList) el.classList.toggle("active", pair[1] === next);
      });
      loadTab();
    }

    if (qs("#nf-tab-hist")) qs("#nf-tab-hist").addEventListener("click", function () { selectSubTab("history"); });
    if (qs("#nf-tab-audit")) qs("#nf-tab-audit").addEventListener("click", function () { selectSubTab("audit"); });
    if (qs("#nf-tab-rules")) qs("#nf-tab-rules").addEventListener("click", function () { selectSubTab("rules"); });
    if (qs("#nf-dnd-btn")) qs("#nf-dnd-btn").addEventListener("click", async function () {
      var cur = Boolean(ctx.getState() && ctx.getState().stats && ctx.getState().stats.dnd);
      await ctx.safeCall("set_setting", "dnd", !cur);
      if (ctx.refreshState) await ctx.refreshState();
      if (alive && root.PhantomApp) root.PhantomApp.rerenderCurrent();
    });
    if (qs("#nf-test-btn")) qs("#nf-test-btn").addEventListener("click", function () {
      ctx.safeCall("run_command", "test bubble");
    });

    loadTab();

    return function unmount() {
      alive = false;
    };
  }

  var notificationsPage = {
    id: "notifications",
    order: 50,
    icon: "🔔",
    titleKey: "nav.notifications",
    title: "Notifications & Audit",
    render: renderNotifPage,
    mount: mountNotifPage,
  };

  return {
    id: "tools-hooks",
    order: 60,
    icon: "🧩",
    titleKey: "nav.tools_hooks",
    title: "Tools & Hooks",
    render: renderToolsPage,
    mount: mountToolsPage,
    notificationsPage: notificationsPage,
    escapeHtml: escapeHtml,
    renderReleaseMarkdown: renderReleaseMarkdown,
    UpdateDialog: UpdateDialog,
  };
});
