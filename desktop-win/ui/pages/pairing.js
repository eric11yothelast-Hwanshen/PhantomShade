/* PhantomShade v0.8.0 — Link & Devices Pairing Center Page (#04, #89, #90, #96) */
(function (root, factory) {
  var pageDef = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = pageDef;
  }
  if (root && root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
    root.PhantomApp.registerPage("link", pageDef);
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

  function formatTs(ms) {
    if (!ms) return "-";
    try {
      return new Date(Number(ms)).toLocaleString();
    } catch (_) {
      return String(ms);
    }
  }

  function drawFallbackMatrix(canvas, payload) {
    if (!canvas || typeof canvas.getContext !== "function") return;
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var size = 200;
    var n = 29;
    var cell = Math.floor(size / n);
    var offset = Math.floor((size - n * cell) / 2);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, size, size);
    ctx.fillStyle = "#111111";

    function finder(r0, c0) {
      for (var dr = 0; dr < 7; dr++) {
        for (var dc = 0; dc < 7; dc++) {
          var outer = dr === 0 || dr === 6 || dc === 0 || dc === 6;
          var inner = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
          if (outer || inner) {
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
        var inFinder = (r < 8 && c < 8) || (r < 8 && c >= n - 8) || (r >= n - 8 && c < 8);
        if (inFinder) continue;
        h ^= (r * 31 + c) & 0xff;
        h = Math.imul(h, 16777619);
        if ((h & 1) === 1) {
          ctx.fillRect(offset + c * cell, offset + r * cell, cell, cell);
        }
      }
    }
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("link.title", "Link & Devices")) + "</h1>" +
      '  <p class="page-subtitle">' + esc(t("link.subtitle", "")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <span id="link-mode-badge" class="badge">' + esc(t("link.mode_badge", "Mode: {mode}", { mode: "—" })) + "</span>" +
      '    <button id="link-btn-refresh" type="button" class="btn">' + esc(t("common.refresh", "Refresh")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div id="link-error-slot"></div>' +
      '<section id="link-celebration-banner" class="card hidden" role="status" aria-live="polite" style="border-color:var(--success);background:linear-gradient(135deg, rgba(52,211,153,0.16), rgba(167,139,250,0.12))">' +
      '  <div class="card-head">' +
      '    <div class="ctrl" style="gap:10px">' +
      '      <span style="font-size:22px" aria-hidden="true">🎉</span>' +
      '      <div>' +
      '        <strong id="link-cel-title">' + esc(t("link.celebration.banner_title", "Device Paired Successfully!")) + '</strong>' +
      '        <div id="link-cel-desc" class="muted">' + esc(t("link.celebration.banner_desc", "{device} has completed handshake pairing.", { device: "Android" })) + '</div>' +
      '      </div>' +
      '    </div>' +
      '    <button id="link-cel-dismiss" type="button" class="btn sm">' + esc(t("link.celebration.dismiss", "Dismiss")) + '</button>' +
      '  </div>' +
      '</section>' +
      '<div class="grid-2">' +
      // QR Card
      '  <section class="card">' +
      '    <h3>' + esc(t("link.qr.title", "Pair New Phone (QR Code)")) + "</h3>" +
      '    <div class="qr-layout">' +
      '      <div id="link-qr-box" class="qr-box"><canvas id="link-qr-canvas" width="200" height="200"></canvas></div>' +
      '      <div class="qr-details">' +
      '        <div><div class="muted">' + esc(t("link.qr.host", "Host")) + '</div><div id="link-host" class="mono">—</div></div>' +
      '        <div><div class="muted">' + esc(t("link.qr.lan_addr", "LAN Address")) + '</div><div id="link-addr" class="mono">—</div></div>' +
      '        <div><div class="muted">' + esc(t("link.qr.fingerprint", "TLS Fingerprint (SHA-256)")) + '</div><div id="link-fp" class="mono" style="word-break:break-all">—</div></div>' +
      '        <div><div class="muted">' + esc(t("link.qr.auth_mode", "Auth Mode")) + "</div>" +
      '          <div class="ctrl" style="margin-top:4px">' +
      '            <button id="link-mode-strict" type="button" class="btn sm opt">' + esc(t("link.qr.strict", "Strict")) + "</button>" +
      '            <button id="link-mode-compat" type="button" class="btn sm opt">' + esc(t("link.qr.compatible", "Compatible")) + "</button>" +
      "          </div></div>" +
      '        <div class="row" style="padding:4px 0;border:none">' +
      '          <label class="ctrl" style="cursor:pointer"><input id="link-celebration-toggle" type="checkbox" checked /><span>' + esc(t("link.celebration.toggle", "Celebration animation on pairing")) + '</span></label>' +
      '          <button id="link-celebration-preview" type="button" class="btn sm">' + esc(t("link.celebration.preview_btn", "🎉 Preview")) + '</button>' +
      '        </div>' +
      '        <div class="ctrl">' +
      '          <button id="link-copy-qr" type="button" class="btn primary sm">' + esc(t("link.qr.copy_payload", "Copy Pairing Code")) + "</button>" +
      '          <button id="link-reset-key" type="button" class="btn sm danger">' + esc(t("link.qr.reset_key", "Reset Pairing Key")) + "</button>" +
      "        </div>" +
      '        <div id="link-qr-msg" class="muted"></div>' +
      "      </div>" +
      "    </div>" +
      "  </section>" +
      // Firewall Card
      '  <section class="card">' +
      '    <div class="card-head">' +
      '      <h3>' + esc(t("link.fw.title", "Windows Firewall")) + "</h3>" +
      '      <span id="link-fw-badge" class="badge">' + esc(t("link.fw.checking", "Checking…")) + "</span>" +
      "    </div>" +
      '    <div class="row"><div class="row-label"><strong>' + esc(t("link.fw.rule", "Rule: PhantomShade Link")) + '</strong>' +
      '      <span id="link-fw-ports" class="muted">' + esc(t("link.fw.ports", "TCP {port} (WSS) · UDP 5353 (mDNS)", { port: 47826 })) + "</span></div>" +
      '      <button id="link-fw-allow" type="button" class="btn primary">' + esc(t("link.fw.allow_btn", "One-Click Allow (UAC)")) + "</button></div>" +
      '    <div id="link-fw-msg" class="muted"></div>' +
      '    <pre id="link-fw-manual" class="code-block hidden"></pre>' +
      "  </section>" +
      "</div>" +
      // Trusted Devices Card
      '<section class="card">' +
      '  <div class="card-head">' +
      '    <h3>' + esc(t("link.devices.title", "Trusted Devices & Permissions")) + "</h3>" +
      '    <span id="link-dev-count" class="badge">' + esc(t("link.devices.count", "{count} device(s)", { count: 0 })) + "</span>" +
      "  </div>" +
      '  <div id="link-devices-list" class="devices-list"><div class="skeleton-card"><div class="skeleton-line w-65"></div></div></div>' +
      "</section>" +
      // Audit Log Card
      '<section class="card">' +
      '  <div class="card-head">' +
      '    <h3>' + esc(t("link.audit.title", "Cross-Device Audit Log")) + "</h3>" +
      '    <div class="ctrl">' +
      '      <select id="link-audit-filter"><option value="">' + esc(t("link.audit.all_devices", "All devices")) + "</option></select>" +
      '      <button id="link-audit-clear" type="button" class="btn sm danger">' + esc(t("link.audit.clear", "Clear")) + "</button>" +
      "    </div>" +
      "  </div>" +
      '  <div id="link-audit-list" class="audit-list"><div class="skeleton-card"><div class="skeleton-line w-85"></div></div></div>' +
      "</section>"
    );
  }

  function mountPage(rootEl, ctx) {
    if (!rootEl || !ctx) return function () {};
    var alive = true;
    var t = ctx.t || function (_k, fb) { return fb || ""; };
    var currentPayload = "";
    var lastDevices = [];
    var knownDeviceIds = null;
    var celHideTimer = null;
    function qs(sel) { return rootEl.querySelector(sel); }

    function isCelebrationEnabled() {
      var chk = qs("#link-celebration-toggle");
      if (chk) return Boolean(chk.checked);
      var st = ctx.getState && ctx.getState();
      var linkCfg = st && st.config && st.config.link;
      return !linkCfg || linkCfg.celebrationEnabled !== false;
    }

    function showCelebrationBanner(deviceName) {
      var banner = qs("#link-celebration-banner");
      if (!banner) return;
      var dev = String(deviceName || "").trim() || t("pet.hover.phone", "Phone");
      if (qs("#link-cel-title")) qs("#link-cel-title").textContent = t("link.celebration.banner_title", "Device Paired Successfully!");
      if (qs("#link-cel-desc")) qs("#link-cel-desc").textContent = t("link.celebration.banner_desc", "{device} has completed handshake pairing.", { device: dev });
      banner.classList.remove("hidden");
      if (celHideTimer) clearTimeout(celHideTimer);
      celHideTimer = setTimeout(function () {
        if (alive && banner) banner.classList.add("hidden");
      }, 5500);
    }

    async function refreshPairing() {
      if (!ctx.safeJson) return;
      var info = await ctx.safeJson("get_pairing_info");
      if (!alive || !info) return;
      currentPayload = info.qrPayload || "";
      if (qs("#link-host")) qs("#link-host").textContent = info.hostname || "—";
      if (qs("#link-addr")) qs("#link-addr").textContent = (info.lanIp || "127.0.0.1") + ":" + (info.port || 47826);
      if (qs("#link-fp")) qs("#link-fp").textContent = info.fingerprint || "—";

      var mode = info.authMode || "strict";
      if (qs("#link-mode-badge")) qs("#link-mode-badge").textContent = t("link.mode_badge", "Mode: {mode}", { mode: mode });
      if (qs("#link-mode-strict")) qs("#link-mode-strict").classList.toggle("active", mode === "strict");
      if (qs("#link-mode-compat")) qs("#link-mode-compat").classList.toggle("active", mode === "compatible");

      if (qs("#link-fw-ports")) {
        qs("#link-fw-ports").textContent = t("link.fw.ports", "TCP {port} (WSS) · UDP 5353 (mDNS)", { port: info.port || 47826 });
      }

      var qrBox = qs("#link-qr-box");
      if (qrBox) {
        qrBox.innerHTML = "";
        if (info.qrPngBase64) {
          var img = document.createElement("img");
          img.src = "data:image/png;base64," + info.qrPngBase64;
          img.alt = t("link.qr.title", "QR");
          qrBox.appendChild(img);
        } else {
          var cvs = document.createElement("canvas");
          cvs.width = 200;
          cvs.height = 200;
          qrBox.appendChild(cvs);
          drawFallbackMatrix(cvs, currentPayload);
        }
      }
      if (qs("#link-qr-msg") && info.payloadError) {
        qs("#link-qr-msg").textContent = info.payloadError;
      }
    }

    async function refreshFirewall() {
      if (!ctx.safeJson) return;
      var st = await ctx.safeJson("get_firewall_status");
      if (!alive || !st) return;
      var badge = qs("#link-fw-badge");
      var allowBtn = qs("#link-fw-allow");
      var manEl = qs("#link-fw-manual");
      if (!st.isWindows) {
        if (badge) { badge.className = "badge"; badge.textContent = t("link.fw.non_windows", "Non-Windows"); }
        if (allowBtn) allowBtn.disabled = true;
      } else if (st.allAllowed) {
        if (badge) { badge.className = "badge ok"; badge.textContent = t("link.fw.allowed", "Allowed"); }
        if (allowBtn) allowBtn.disabled = false;
        if (manEl) manEl.classList.add("hidden");
      } else {
        if (badge) {
          badge.className = "badge warn";
          badge.textContent = t("link.fw.blocked", "TCP:{tcp} · UDP:{udp}", {
            tcp: st.tcpAllowed ? "OK" : "NO",
            udp: st.udpAllowed ? "OK" : "NO",
          });
        }
        if (manEl && Array.isArray(st.manualCommands) && st.manualCommands.length) {
          manEl.textContent = st.manualCommands.join("\n");
          manEl.classList.remove("hidden");
        }
      }
    }

    async function refreshDevices() {
      if (!ctx.safeJson) return;
      var list = await ctx.safeJson("list_paired_devices");
      if (!alive) return;
      var devList = Array.isArray(list) ? list : [];
      var prevKnown = knownDeviceIds;
      var nextKnown = {};
      var newlyPaired = null;
      devList.forEach(function (d) {
        if (d && d.deviceId) {
          nextKnown[d.deviceId] = true;
          if (prevKnown && !prevKnown[d.deviceId] && !newlyPaired) {
            newlyPaired = d;
          }
        }
      });
      knownDeviceIds = nextKnown;
      lastDevices = devList;

      if (newlyPaired && isCelebrationEnabled()) {
        showCelebrationBanner(newlyPaired.name || newlyPaired.deviceId || "");
      }

      var wrap = qs("#link-devices-list");
      var cntBadge = qs("#link-dev-count");
      var sel = qs("#link-audit-filter");
      if (cntBadge) cntBadge.textContent = t("link.devices.count", "{count} device(s)", { count: devList.length });

      if (sel) {
        var prevVal = sel.value;
        sel.innerHTML = '<option value="">' + esc(t("link.audit.all_devices", "All devices")) + "</option>";
        devList.forEach(function (d) {
          var opt = document.createElement("option");
          opt.value = d.deviceId || "";
          opt.textContent = d.name || d.deviceId || "";
          sel.appendChild(opt);
        });
        sel.value = prevVal;
      }

      if (!wrap) return;
      wrap.innerHTML = "";
      if (!devList.length) {
        wrap.innerHTML = '<div class="muted">' + esc(t("link.devices.empty", "No paired devices yet.")) + "</div>";
        return;
      }

      devList.forEach(function (d) {
        var row = document.createElement("div");
        row.className = "device-row";

        var head = document.createElement("div");
        head.className = "card-head";
        var infoDiv = document.createElement("div");
        var titleEl = document.createElement("strong");
        titleEl.textContent = (d.name || d.deviceId) + " ";
        var statusBadge = document.createElement("span");
        statusBadge.className = "badge " + (d.online ? "ok" : "");
        statusBadge.textContent = d.online ? t("link.devices.online", "Online") : t("link.devices.offline", "Offline");
        infoDiv.append(titleEl, statusBadge);

        var subEl = document.createElement("div");
        subEl.className = "muted";
        subEl.textContent = t("link.devices.last_seen", "ID: {id} · Last seen: {time}", {
          id: d.deviceId || "",
          time: formatTs(d.lastSeen),
        });
        infoDiv.appendChild(subEl);

        var revBtn = document.createElement("button");
        revBtn.type = "button";
        revBtn.className = "btn sm danger";
        revBtn.textContent = t("link.devices.revoke", "Revoke");
        revBtn.addEventListener("click", async function () {
          await ctx.safeJson("revoke_device", d.deviceId);
          if (ctx.refreshState) await ctx.refreshState();
          if (alive) { await refreshDevices(); await refreshAudit(); }
        });
        head.append(infoDiv, revBtn);

        var permGrid = document.createElement("div");
        permGrid.className = "perm-grid";
        var perms = Object.assign({}, d.permissions || {});
        [
          ["allowUrlOpen", t("link.perm.url_open", "Allow URL Open")],
          ["allowClipboardSync", t("link.perm.clipboard", "Allow Clipboard Sync")],
          ["allowVoiceCommand", t("link.perm.voice", "Allow Voice Command")],
          ["allowApproval", t("link.perm.approval", "Allow Approval")],
        ].forEach(function (pair) {
          var lbl = document.createElement("label");
          var chk = document.createElement("input");
          chk.type = "checkbox";
          chk.checked = Boolean(perms[pair[0]]);
          chk.addEventListener("change", async function () {
            perms[pair[0]] = Boolean(chk.checked);
            await ctx.safeJson("set_device_permissions", d.deviceId, JSON.stringify(perms));
          });
          var span = document.createElement("span");
          span.textContent = pair[1];
          lbl.append(chk, span);
          permGrid.appendChild(lbl);
        });

        row.append(head, permGrid);
        wrap.appendChild(row);
      });
    }

    async function refreshAudit() {
      if (!ctx.safeJson) return;
      var filterId = qs("#link-audit-filter") ? qs("#link-audit-filter").value : "";
      var rows = await ctx.safeJson("get_audit_log", 200, filterId);
      if (!alive) return;
      var wrap = qs("#link-audit-list");
      if (!wrap) return;
      wrap.innerHTML = "";
      if (!rows || !rows.length) {
        wrap.innerHTML = '<div class="muted">' + esc(t("link.audit.empty", "No audit events recorded yet.")) + "</div>";
        return;
      }
      rows.forEach(function (r) {
        var line = document.createElement("div");
        line.className = "audit-row";
        [
          formatTs(r.ts),
          r.deviceName || r.deviceId || "—",
          r.type || "—",
          r.summary || "",
          r.result || "",
        ].forEach(function (val) {
          var cell = document.createElement("span");
          cell.textContent = String(val);
          line.appendChild(cell);
        });
        wrap.appendChild(line);
      });
    }

    async function loadAll() {
      var errSlot = qs("#link-error-slot");
      try {
        await refreshPairing();
        if (errSlot) errSlot.innerHTML = "";
        await Promise.all([refreshFirewall(), refreshDevices(), refreshAudit()]);
      } catch (err) {
        if (!alive) return;
        if (errSlot && ctx.renderError) ctx.renderError(errSlot, err.message || String(err), loadAll);
      }
    }

    var celToggle = qs("#link-celebration-toggle");
    if (celToggle) {
      var initState = ctx.getState && ctx.getState();
      var initLink = initState && initState.config && initState.config.link;
      celToggle.checked = !initLink || initLink.celebrationEnabled !== false;
      celToggle.addEventListener("change", async function () {
        await ctx.safeCall("set_setting", "link.celebrationEnabled", Boolean(celToggle.checked));
        if (ctx.refreshState) await ctx.refreshState();
      });
    }
    if (qs("#link-celebration-preview")) {
      qs("#link-celebration-preview").addEventListener("click", async function () {
        var targetName = (lastDevices[0] && (lastDevices[0].name || lastDevices[0].deviceId)) || "";
        var res = await ctx.safeJson("trigger_pairing_celebration", targetName, false);
        if (!alive) return;
        if (res && res.skipped) {
          ctx.toast(t("link.celebration.disabled_hint", "Pairing celebration is currently turned off."), "info");
        } else {
          showCelebrationBanner((res && res.deviceName) || targetName);
        }
      });
    }
    if (qs("#link-cel-dismiss")) {
      qs("#link-cel-dismiss").addEventListener("click", function () {
        if (qs("#link-celebration-banner")) qs("#link-celebration-banner").classList.add("hidden");
      });
    }

    function onPairingSuccessEvent(ev) {
      if (!alive || !isCelebrationEnabled()) return;
      var detail = (ev && ev.detail) || {};
      showCelebrationBanner(detail.deviceName || "");
    }
    if (typeof window !== "undefined") {
      window.addEventListener("phantom.pairing_success", onPairingSuccessEvent);
    }

    if (qs("#link-btn-refresh")) qs("#link-btn-refresh").addEventListener("click", loadAll);
    if (qs("#link-mode-strict")) qs("#link-mode-strict").addEventListener("click", async function () {
      await ctx.safeJson("set_auth_mode", "strict");
      if (alive) await refreshPairing();
    });
    if (qs("#link-mode-compat")) qs("#link-mode-compat").addEventListener("click", async function () {
      await ctx.safeJson("set_auth_mode", "compatible");
      if (alive) await refreshPairing();
    });
    if (qs("#link-copy-qr")) qs("#link-copy-qr").addEventListener("click", async function () {
      if (!currentPayload) {
        ctx.toast(t("link.qr.unavailable", "Pairing payload unavailable"), "error");
        return;
      }
      var ok = await ctx.safeCall("copy_text", currentPayload);
      ctx.toast(ok ? t("link.qr.copied", "Copied") : t("link.qr.copy_failed", "Copy failed"), ok ? "success" : "error");
    });
    if (qs("#link-reset-key")) qs("#link-reset-key").addEventListener("click", async function () {
      await ctx.safeJson("reset_pairing_key");
      ctx.toast(t("link.qr.key_rotated", "Pairing key rotated."), "success");
      if (alive) await refreshPairing();
    });
    if (qs("#link-fw-allow")) qs("#link-fw-allow").addEventListener("click", async function () {
      if (qs("#link-fw-msg")) qs("#link-fw-msg").textContent = t("link.fw.uac_pending", "Requesting administrator permission…");
      var res = await ctx.safeJson("allow_firewall");
      if (!alive) return;
      if (res && res.ok) {
        if (qs("#link-fw-msg")) qs("#link-fw-msg").textContent = t("link.fw.uac_applied", "Firewall rules applied.");
      } else {
        if (qs("#link-fw-msg")) qs("#link-fw-msg").textContent = t("link.fw.uac_manual", "Manual firewall commands:");
        if (qs("#link-fw-manual") && res && res.manualCommands) {
          qs("#link-fw-manual").textContent = res.manualCommands.join("\n");
          qs("#link-fw-manual").classList.remove("hidden");
        }
      }
      await refreshFirewall();
    });
    if (qs("#link-audit-filter")) qs("#link-audit-filter").addEventListener("change", refreshAudit);
    if (qs("#link-audit-clear")) qs("#link-audit-clear").addEventListener("click", async function () {
      await ctx.safeCall("clear_audit_log");
      if (alive) await refreshAudit();
    });

    loadAll();
    var timer = setInterval(function () {
      if (alive) { refreshDevices(); refreshAudit(); }
    }, 6000);

    return function unmount() {
      alive = false;
      clearInterval(timer);
      if (celHideTimer) clearTimeout(celHideTimer);
      if (typeof window !== "undefined") {
        window.removeEventListener("phantom.pairing_success", onPairingSuccessEvent);
      }
    };
  }

  return {
    id: "link",
    order: 40,
    icon: "📱",
    titleKey: "nav.link",
    title: "Link & Devices",
    render: renderPage,
    mount: mountPage,
  };
});
