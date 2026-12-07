"use strict";

(function () {
  const $ = (id) => document.getElementById(id);

  let lastPairingPayload = "";
  let knownDevices = [];

  function api() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function fmtTime(tsMs) {
    if (!tsMs) return "—";
    try {
      return new Date(tsMs).toLocaleString();
    } catch (_) {
      return String(tsMs);
    }
  }

  // Minimal deterministic visual matrix fallback when python-qrcode PNG is unavailable.
  // Renders a crisp QR-style finder + data matrix on <canvas> while keeping copy-code exact.
  function renderFallbackMatrix(canvas, text) {
    const ctx = canvas.getContext("2d");
    const size = 29;
    const scale = Math.floor(canvas.width / (size + 4));
    const offset = Math.floor((canvas.width - size * scale) / 2);
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#0f172a";

    const drawFinder = (gx, gy) => {
      for (let y = 0; y < 7; y++) {
        for (let x = 0; x < 7; x++) {
          const border = x === 0 || x === 6 || y === 0 || y === 6;
          const core = x >= 2 && x <= 4 && y >= 2 && y <= 4;
          if (border || core) {
            ctx.fillRect(offset + (gx + x) * scale, offset + (gy + y) * scale, scale, scale);
          }
        }
      }
    };
    drawFinder(0, 0);
    drawFinder(size - 7, 0);
    drawFinder(0, size - 7);

    let seed = 2166136261;
    for (let i = 0; i < text.length; i++) {
      seed ^= text.charCodeAt(i);
      seed = Math.imul(seed, 16777619) >>> 0;
    }
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        const inFinder =
          (x < 8 && y < 8) || (x >= size - 8 && y < 8) || (x < 8 && y >= size - 8);
        if (inFinder) continue;
        seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
        if ((seed >>> 24) & 1) {
          ctx.fillRect(offset + x * scale, offset + y * scale, scale, scale);
        }
      }
    }
  }

  function renderQr(info) {
    const img = $("qr-img");
    const canvas = $("qr-canvas");
    const err = $("qr-error");

    if (!info.qrPayload) {
      img.classList.add("hidden");
      canvas.classList.add("hidden");
      err.classList.remove("hidden");
      err.textContent = info.payloadError || "Pairing payload unavailable";
      return;
    }
    err.classList.add("hidden");
    if (info.qrPngBase64) {
      img.src = "data:image/png;base64," + info.qrPngBase64;
      img.classList.remove("hidden");
      canvas.classList.add("hidden");
    } else {
      img.classList.add("hidden");
      canvas.classList.remove("hidden");
      renderFallbackMatrix(canvas, info.qrPayload);
    }
  }

  async function refreshPairing() {
    const a = api();
    if (!a || !a.get_pairing_info) return;
    try {
      const info = JSON.parse(await a.get_pairing_info());
      lastPairingPayload = info.qrPayload || "";
      $("info-host").textContent = info.hostname || "—";
      $("info-addr").textContent = (info.lanIp || "—") + ":" + (info.port || 47826);
      $("info-fp").textContent = info.fingerprint || "unavailable";
      $("badge-mode").textContent = "Mode: " + (info.authMode || "compatible");
      $("badge-mode").className =
        "badge " + (info.authMode === "strict" ? "ok" : "warn");
      $("mode-strict").classList.toggle("active", info.authMode === "strict");
      $("mode-compat").classList.toggle("active", info.authMode !== "strict");
      renderQr(info);
    } catch (e) {
      $("copy-status").textContent = "Failed to load pairing info: " + e;
    }
  }

  async function refreshFirewall() {
    const a = api();
    if (!a || !a.get_firewall_status) return;
    try {
      const fw = JSON.parse(await a.get_firewall_status());
      const badge = $("fw-status");
      const manual = $("fw-manual");
      if (!fw.isWindows) {
        badge.textContent = "Non-Windows";
        badge.className = "badge";
      } else if (fw.allAllowed) {
        badge.textContent = "Allowed";
        badge.className = "badge ok";
      } else {
        badge.textContent =
          "TCP:" + (fw.tcpAllowed ? "OK" : "Blocked") +
          " · UDP:" + (fw.udpAllowed ? "OK" : "Blocked");
        badge.className = "badge warn";
      }
      if (fw.manualCommands && fw.manualCommands.length && !fw.allAllowed) {
        manual.textContent = fw.manualCommands.join("\n");
        manual.classList.remove("hidden");
      } else {
        manual.classList.add("hidden");
      }
    } catch (e) {
      $("fw-message").textContent = "Firewall check failed: " + e;
    }
  }

  async function refreshDevices() {
    const a = api();
    if (!a || !a.list_paired_devices) return;
    try {
      const devices = JSON.parse(await a.list_paired_devices());
      knownDevices = devices;
      $("dev-count").textContent = devices.length + " device(s)";
      const container = $("devices-list");
      container.innerHTML = "";

      const filterSel = $("audit-filter");
      const currentFilter = filterSel.value;
      filterSel.innerHTML = '<option value="">All devices</option>';
      devices.forEach((d) => {
        const opt = document.createElement("option");
        opt.value = d.deviceId;
        opt.textContent = d.name + " (" + d.deviceId.slice(0, 8) + ")";
        filterSel.appendChild(opt);
      });
      filterSel.value = currentFilter;

      if (!devices.length) {
        const empty = document.createElement("div");
        empty.className = "muted";
        empty.textContent = "No paired devices yet. Scan the QR code from the Android app.";
        container.appendChild(empty);
        return;
      }

      devices.forEach((dev) => {
        const row = document.createElement("div");
        row.className = "device-row";

        const top = document.createElement("div");
        top.className = "row";

        const left = document.createElement("div");
        const nameEl = document.createElement("strong");
        nameEl.textContent = dev.name || "Android";
        left.appendChild(nameEl);

        const meta = document.createElement("div");
        meta.className = "muted";
        meta.textContent =
          "ID: " + dev.deviceId + " · Last seen: " + fmtTime(dev.lastSeen);
        left.appendChild(meta);

        const right = document.createElement("div");
        right.className = "ctrl";
        const statusBadge = document.createElement("span");
        statusBadge.className = "badge " + (dev.online ? "ok" : "");
        statusBadge.textContent = dev.online ? "Online" : "Offline";
        right.appendChild(statusBadge);

        const revokeBtn = document.createElement("button");
        revokeBtn.className = "btn danger";
        revokeBtn.textContent = "Revoke";
        revokeBtn.addEventListener("click", async () => {
          await a.revoke_device(dev.deviceId);
          await refreshAll();
        });
        right.appendChild(revokeBtn);

        top.appendChild(left);
        top.appendChild(right);
        row.appendChild(top);

        const permGrid = document.createElement("div");
        permGrid.className = "perm-grid";
        const perms = dev.permissions || {};
        const defs = [
          ["allowUrlOpen", "Allow URL Open"],
          ["allowClipboardSync", "Allow Clipboard Sync"],
          ["allowVoiceCommand", "Allow Voice Command"],
          ["allowApproval", "Allow Approval"],
        ];
        defs.forEach(([key, label]) => {
          const lbl = document.createElement("label");
          const cb = document.createElement("input");
          cb.type = "checkbox";
          cb.checked = perms[key] !== false;
          cb.addEventListener("change", async () => {
            const patch = {};
            patch[key] = cb.checked;
            await a.set_device_permissions(dev.deviceId, JSON.stringify(patch));
          });
          lbl.appendChild(cb);
          lbl.appendChild(document.createTextNode(label));
          permGrid.appendChild(lbl);
        });
        row.appendChild(permGrid);
        container.appendChild(row);
      });
    } catch (e) {
      $("devices-list").textContent = "Failed to load devices: " + e;
    }
  }

  async function refreshAudit() {
    const a = api();
    if (!a || !a.get_audit_log) return;
    try {
      const devId = $("audit-filter").value || "";
      const entries = JSON.parse(await a.get_audit_log(100, devId));
      const container = $("audit-list");
      container.innerHTML = "";
      if (!entries.length) {
        const empty = document.createElement("div");
        empty.className = "muted";
        empty.textContent = "No audit events recorded yet.";
        container.appendChild(empty);
        return;
      }
      entries.forEach((ev) => {
        const row = document.createElement("div");
        row.className = "audit-row";

        const ts = document.createElement("span");
        ts.className = "muted";
        ts.textContent = fmtTime(ev.ts);

        const dev = document.createElement("span");
        dev.textContent = ev.deviceName || ev.deviceId || "unknown";

        const typ = document.createElement("code");
        typ.textContent = ev.type || "";

        const sum = document.createElement("span");
        sum.textContent = ev.summary || "";

        const res = document.createElement("span");
        res.className =
          "badge " +
          (ev.result === "allowed"
            ? "ok"
            : ev.result === "blocked-by-permission"
            ? "warn"
            : "danger");
        res.textContent = ev.result || "";

        row.appendChild(ts);
        row.appendChild(dev);
        row.appendChild(typ);
        row.appendChild(sum);
        row.appendChild(res);
        container.appendChild(row);
      });
    } catch (e) {
      $("audit-list").textContent = "Failed to load audit log: " + e;
    }
  }

  async function refreshAll() {
    await Promise.all([
      refreshPairing(),
      refreshFirewall(),
      refreshDevices(),
      refreshAudit(),
    ]);
  }

  function wireEvents() {
    $("btn-refresh").addEventListener("click", refreshAll);

    $("btn-copy-payload").addEventListener("click", async () => {
      if (!lastPairingPayload) return;
      const a = api();
      let ok = false;
      if (a && a.copy_text) {
        ok = Boolean(await a.copy_text(lastPairingPayload));
      } else if (navigator.clipboard) {
        await navigator.clipboard.writeText(lastPairingPayload);
        ok = true;
      }
      $("copy-status").textContent = ok
        ? "Pairing code copied to clipboard."
        : "Copy failed.";
    });

    $("btn-reset-key").addEventListener("click", async () => {
      const a = api();
      if (!a || !a.reset_pairing_key) return;
      await a.reset_pairing_key();
      $("copy-status").textContent = "Pairing key rotated.";
      await refreshPairing();
    });

    $("mode-strict").addEventListener("click", async () => {
      const a = api();
      if (!a || !a.set_auth_mode) return;
      await a.set_auth_mode("strict");
      await refreshPairing();
    });

    $("mode-compat").addEventListener("click", async () => {
      const a = api();
      if (!a || !a.set_auth_mode) return;
      await a.set_auth_mode("compatible");
      await refreshPairing();
    });

    $("btn-fw-allow").addEventListener("click", async () => {
      const a = api();
      if (!a || !a.allow_firewall) return;
      $("fw-message").textContent = "Requesting administrator permission (UAC)…";
      const res = JSON.parse(await a.allow_firewall());
      if (res.ok) {
        $("fw-message").textContent = "Firewall rules applied.";
      } else {
        $("fw-message").textContent =
          res.error || "Administrator permission required. Run the commands below manually:";
        if (res.manualCommands && res.manualCommands.length) {
          $("fw-manual").textContent = res.manualCommands.join("\n");
          $("fw-manual").classList.remove("hidden");
        }
      }
      await refreshFirewall();
    });

    $("audit-filter").addEventListener("change", refreshAudit);

    $("btn-audit-clear").addEventListener("click", async () => {
      const a = api();
      if (!a || !a.clear_audit_log) return;
      await a.clear_audit_log();
      await refreshAudit();
    });
  }

  window.addEventListener("DOMContentLoaded", () => {
    wireEvents();
    if (window.pywebview && window.pywebview.api) {
      refreshAll();
    } else {
      window.addEventListener("pywebviewready", refreshAll);
    }
  });
})();
