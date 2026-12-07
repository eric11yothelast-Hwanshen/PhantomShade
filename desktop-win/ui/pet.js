/* PhantomShade - desktop pet frontend logic (plain JS, no framework)
 *
 * v0.2.0: single-click on the pet -> quick menu (settings/about/history/DND/hide/quit),
 *         double-click -> command input; every feature is visible and clickable.
 * v0.3.0: English UI + "Console" menu button opens the full-screen control console.
 * v0.4.0: UX pack - Esc closes popups, command history (up/down), command echo,
 *         real toggle switches in Settings, in-app self-update (download progress
 *         + "Restart to update"), update badge on the About menu button.
 *
 * Python -> JS push: window.Phantom.onState/onSay/onApproval/setHidden/onUpdateResult
 * JS -> Python: window.pywebview.api.*
 */
"use strict";

let updateAvailable = false; // set by onUpdateResult; lights up the About menu button

/* ── Python push entry points ───────────────── */
window.Phantom = {
  onState: function (payload) {
    if (!payload) return;
    if (payload.state) document.body.dataset.state = payload.state;
    const text = payload.message || payload.messageEn || "";
    if (text) showBubble(text, "info", 6000);
    else if (payload.state === "idle") hideBubble();
  },

  onSay: function (payload) {
    if (!payload || !payload.text) { hideBubble(); return; }
    showBubble(payload.text, payload.level || "info", payload.ttlMs || 8000);
  },

  onApproval: function (payload) {
    if (!payload) return;
    closeAllPopups();
    showBubble(
      "⚠ Command approval: " + payload.toolName + "\n" + payload.summary,
      "warn",
      0
    );
    const actions = document.getElementById("bubble-actions");
    actions.classList.remove("hidden");
    actions.dataset.requestId = payload.requestId;
  },

  setHidden: function (hidden) {
    document.body.dataset.hidden = hidden ? "true" : "false";
  },

  onUpdateResult: function (payload) {
    const box = document.getElementById("update-result");
    if (!box || !payload) return;
    if (payload.failed) {
      box.textContent = "⚠ Update check failed (offline or GitHub rate limit), try again later";
      return;
    }
    updateAvailable = !!payload.isNewer;
    if (payload.isNewer) {
      box.textContent = "🎉 New version " + payload.latest + " available!\n\n" + (payload.notes || "");
      renderUpdateActions(payload);
    } else {
      box.textContent = "✅ Up to date (" + payload.latest + ")";
    }
  },
};

/* ── bubble ────────────────────────────────── */
let bubbleTimer = null;

function showBubble(text, level, ttlMs) {
  const bubble = document.getElementById("bubble");
  const actions = document.getElementById("bubble-actions");
  document.getElementById("bubble-text").textContent = text;
  bubble.dataset.level = level || "info";
  bubble.classList.remove("hidden");
  actions.classList.add("hidden");
  if (bubbleTimer) { clearTimeout(bubbleTimer); bubbleTimer = null; }
  if (ttlMs > 0) {
    bubbleTimer = setTimeout(hideBubble, ttlMs);
  }
}

function hideBubble() {
  document.getElementById("bubble").classList.add("hidden");
  document.getElementById("bubble-actions").classList.add("hidden");
}

document.getElementById("btn-allow").addEventListener("click", function () {
  resolveApproval("allow");
});
document.getElementById("btn-deny").addEventListener("click", function () {
  resolveApproval("deny");
});

async function resolveApproval(decision) {
  const actions = document.getElementById("bubble-actions");
  const requestId = actions.dataset.requestId;
  hideBubble();
  if (window.pywebview && requestId) {
    await window.pywebview.api.decide(requestId, decision);
  }
}

/* ── quick menu / panel ────────────────────── */
const menuEl = document.getElementById("menu");
const panelEl = document.getElementById("panel");
const panelTitle = document.getElementById("panel-title");
const panelBody = document.getElementById("panel-body");
let aboutInfo = null;

function closeAllPopups() {
  menuEl.classList.add("hidden");
  panelEl.classList.add("hidden");
}

function toggleMenu() {
  const wasHidden = menuEl.classList.contains("hidden");
  closeAllPopups();
  if (wasHidden) {
    menuEl.classList.remove("hidden");
    refreshMenuState();
  }
}

async function refreshMenuState() {
  if (!window.pywebview) return;
  try {
    aboutInfo = JSON.parse(await window.pywebview.api.get_about());
    const dndBtn = menuEl.querySelector('[data-act="dnd"]');
    dndBtn.classList.toggle("active", !!aboutInfo.dnd);
    dndBtn.textContent = aboutInfo.dnd ? "🔔 DND Off" : "🔕 Do Not Disturb";
    const hideBtn = menuEl.querySelector('[data-act="hide"]');
    hideBtn.style.display = aboutInfo.hasTray ? "" : "none";
    // v0.4.0: dot on the About button when a newer version is available
    const aboutBtn = menuEl.querySelector('[data-act="about"]');
    aboutBtn.classList.toggle("has-update", updateAvailable);
  } catch (e) { /* pywebview not ready yet */ }
}

/* ── v0.4.0: Esc closes every popup (menu / panel / command box) ── */
document.addEventListener("keydown", function (e) {
  if (e.key !== "Escape") return;
  const commander = document.getElementById("commander");
  const anyOpen = !menuEl.classList.contains("hidden") ||
    !panelEl.classList.contains("hidden") ||
    !commander.classList.contains("hidden");
  if (anyOpen) {
    closeAllPopups();
    commander.classList.add("hidden");
    e.stopPropagation();
  }
});

menuEl.addEventListener("click", function (e) {
  const btn = e.target.closest(".menu-btn");
  if (!btn) return;
  const act = btn.dataset.act;
  menuEl.classList.add("hidden");
  if (act === "command") {
    toggleCommander();
  } else if (act === "settings") {
    openPanel("settings");
  } else if (act === "about") {
    openPanel("about");
  } else if (act === "history") {
    openPanel("history");
  } else if (act === "dnd") {
    if (window.pywebview && aboutInfo) {
      window.pywebview.api.set_setting("dnd", !aboutInfo.dnd);
      aboutInfo.dnd = !aboutInfo.dnd;
      showBubble(aboutInfo.dnd ? "🔕 DND on: bubbles go to history only" : "🔔 DND off: bubbles restored", "info", 5000);
    }
  } else if (act === "console") {
    if (window.pywebview) window.pywebview.api.open_console();
  } else if (act === "hide") {
    if (window.pywebview) window.pywebview.api.hide_pet();
  } else if (act === "help") {
    showBubble(
      "👻 Guide: single-click = menu · double-click = command · drag = move\nCommand examples: notepad / find my phone / note buy milk / check update / good night",
      "info", 12000
    );
  } else if (act === "quit") {
    if (window.pywebview) window.pywebview.api.quit_app();
  }
});

document.getElementById("panel-close").addEventListener("click", function () {
  panelEl.classList.add("hidden");
});

/* ── panel content rendering ───────────────── */
async function openPanel(name) {
  closeAllPopups();
  panelEl.classList.remove("hidden");
  if (name === "settings") {
    panelTitle.textContent = "⚙️ Settings";
    panelBody.innerHTML = "<div class='muted'>Loading...</div>";
    await renderSettings();
  } else if (name === "about") {
    panelTitle.textContent = "ℹ️ About & Updates";
    panelBody.innerHTML = "<div class='muted'>Loading...</div>";
    await renderAbout();
  } else if (name === "history") {
    panelTitle.textContent = "📜 History (last 20)";
    panelBody.innerHTML = "<div class='muted'>Loading...</div>";
    await renderHistory();
  }
}

async function fetchAbout() {
  if (window.pywebview) {
    try { aboutInfo = JSON.parse(await window.pywebview.api.get_about()); } catch (e) {}
  }
  return aboutInfo;
}

function setRow(label, ctrlHtml) {
  return "<div class='set-row'><span class='set-label'>" + label + "</span><span class='set-ctrl'>" + ctrlHtml + "</span></div>";
}

function chip(id, text, active) {
  return "<button class='chip" + (active ? " active" : "") + "' id='" + id + "'>" + text + "</button>";
}

/* v0.4.0: real toggle switch for boolean settings */
function toggle(id, on) {
  return "<button class='toggle" + (on ? " on" : "") + "' id='" + id + "' role='switch' aria-checked='" + !!on + "'>" +
    "<span class='knob'></span></button>";
}

function bindToggle(id, fn) {
  const el = document.getElementById(id);
  if (el) el.addEventListener("click", fn);
}

async function renderSettings() {
  const info = await fetchAbout();
  if (!info) { panelBody.innerHTML = "<div class='muted'>Could not load settings</div>"; return; }
  panelBody.innerHTML =
    "<div class='section-title'>Updates</div>" +
    setRow("Update channel", chip("set-channel-stable", "Stable", info.channel !== "beta") + chip("set-channel-beta", "Beta", info.channel === "beta")) +
    setRow("Auto-check on start", toggle("set-autocheck", info.autoCheck)) +
    setRow("Auto-download new versions", toggle("set-autodownload", info.autoDownload)) +
    "<div class='section-title'>Notifications</div>" +
    setRow("Do Not Disturb", toggle("set-dnd", info.dnd)) +
    setRow("Bubble duration", "<input type='range' id='set-ttl' min='3' max='20' step='1' value='" + info.bubbleTtl + "' style='width:90px'><span id='set-ttl-val' class='muted'>" + info.bubbleTtl + "s</span>") +
    "<div class='section-title'>Cross-device</div>" +
    setRow("Clipboard sync", toggle("set-clip", info.clipboardSync)) +
    setRow("Link port", "<span class='muted'>" + (info.wsEnabled ? info.wsPort : "disabled") + "</span>") +
    "<div class='section-title'>Pet</div>" +
    setRow("Size", chip("set-scale-08", "S", info.petScale === 0.8) + chip("set-scale-10", "M", info.petScale === 1) + chip("set-scale-12", "L", info.petScale === 1.2)) +
    setRow("Start with Windows", toggle("set-autostart", info.autostart)) +
    "<button class='panel-btn outline' id='set-resetpos'>📍 Reset position (back on screen)</button>" +
    "<div class='muted' style='margin-top:8px'>Voice wake: " + (info.voiceRunning ? "running ✅" : "not started") + "</div>";

  const api = window.pywebview ? window.pywebview.api : null;
  const bind = function (id, fn) {
    const el = document.getElementById(id);
    if (el) el.addEventListener("click", fn);
  };
  bind("set-channel-stable", function () { api && api.set_setting("channel", "stable"); renderSettings(); });
  bind("set-channel-beta", function () { api && api.set_setting("channel", "beta"); renderSettings(); });
  bindToggle("set-autocheck", function () { api && api.set_setting("autoCheck", !info.autoCheck); renderSettings(); });
  bindToggle("set-autodownload", function () { api && api.set_setting("autoDownload", !info.autoDownload); renderSettings(); });
  bindToggle("set-dnd", function () { api && api.set_setting("dnd", !info.dnd); renderSettings(); });
  bindToggle("set-clip", function () { api && api.set_setting("clipboardSync", !info.clipboardSync); renderSettings(); });
  bindToggle("set-autostart", function () { api && api.set_setting("autostart", !info.autostart); renderSettings(); });
  bind("set-scale-08", function () { api && api.set_setting("petScale", 0.8); applyPetScale(0.8); renderSettings(); });
  bind("set-scale-10", function () { api && api.set_setting("petScale", 1.0); applyPetScale(1.0); renderSettings(); });
  bind("set-scale-12", function () { api && api.set_setting("petScale", 1.2); applyPetScale(1.2); renderSettings(); });
  bind("set-resetpos", function () { api && api.reset_position(); showBubble("📍 Moved back on screen", "success", 4000); });
  const ttl = document.getElementById("set-ttl");
  if (ttl) {
    ttl.addEventListener("input", function () {
      document.getElementById("set-ttl-val").textContent = ttl.value + "s";
    });
    ttl.addEventListener("change", function () {
      api && api.set_setting("bubbleTtl", parseInt(ttl.value, 10));
    });
  }
}

async function renderAbout() {
  const info = await fetchAbout();
  if (!info) { panelBody.innerHTML = "<div class='muted'>Could not load</div>"; return; }
  panelBody.innerHTML =
    "<div style='text-align:center;font-size:28px;margin:4px 0'>👻</div>" +
    "<div style='text-align:center;font-weight:bold;color:#e2e8f0'>PhantomShade v" + info.version + "</div>" +
    "<div class='muted' style='text-align:center;margin-bottom:6px'>AI agent-aware desktop pet × offline voice wake hub</div>" +
    setRow("Update channel", info.channel === "beta" ? "Beta" : "Stable") +
    setRow("Voice wake", info.voiceRunning ? "running ✅" : "not started") +
    setRow("Cross-device link", info.wsEnabled ? "port " + info.wsPort : "disabled") +
    setRow("System tray", info.hasTray ? "available ✅" : "unavailable") +
    "<button class='panel-btn' id='about-check'>🔄 Check for Updates</button>" +
    "<div id='update-actions'></div>" +
    "<button class='panel-btn outline' id='about-open'>📦 Open Downloads Page</button>" +
    "<div id='update-result' class='muted'>Click 'Check for Updates' to see the result</div>" +
    "<div class='muted' style='margin-top:6px'>Repo: github.com/" + "eric11yothelast-Hwanshen/PhantomShade</div>";
  const api = window.pywebview ? window.pywebview.api : null;
  const checkBtn = document.getElementById("about-check");
  if (checkBtn) checkBtn.addEventListener("click", function () {
    document.getElementById("update-result").textContent = "Checking... ⏳";
    api && api.check_update();
  });
  const openBtn = document.getElementById("about-open");
  if (openBtn) openBtn.addEventListener("click", function () { api && api.run_command("download page"); });
  // v0.4.0: reflect an already-running / verified self-update download
  if (api) {
    try {
      const st = JSON.parse(await api.get_update_state());
      if (st.phase === "downloading" || st.phase === "ready") {
        renderUpdateActions({ latest: st.version, isNewer: true });
        if (st.phase === "downloading") pollUpdateProgress();
      }
    } catch (e) { /* not ready yet */ }
  }
}

/* v0.4.0: self-update action row (download progress / restart / cancel) */
let updatePollTimer = null;

function renderUpdateActions(payload) {
  const box = document.getElementById("update-actions");
  if (!box) return;
  const api = window.pywebview ? window.pywebview.api : null;
  box.innerHTML =
    "<button class='panel-btn success' id='about-dl'>⬇ Download & Install" +
    (payload && payload.latest ? " " + payload.latest : "") + "</button>" +
    "<div id='update-progress' class='hidden'>" +
    "<div class='progress'><div class='progress-fill' id='update-progress-fill'></div></div>" +
    "<div class='muted' id='update-progress-label'></div></div>";
  const dlBtn = document.getElementById("about-dl");
  if (dlBtn) dlBtn.addEventListener("click", async function () {
    if (!api) return;
    const r = await api.download_update();
    if (r === "started" || r === "downloading") {
      dlBtn.disabled = true;
      document.getElementById("update-progress").classList.remove("hidden");
      pollUpdateProgress();
    } else if (r === "up-to-date") {
      document.getElementById("update-result").textContent = "✅ Already up to date";
    } else if (r === "no-asset") {
      document.getElementById("update-result").textContent = "⚠ This release has no in-app installer; use the downloads page";
    } else {
      document.getElementById("update-result").textContent = "⚠ Update check failed, try again later";
    }
  });
}

function pollUpdateProgress() {
  if (updatePollTimer) clearInterval(updatePollTimer);
  const api = window.pywebview ? window.pywebview.api : null;
  updatePollTimer = setInterval(async function () {
    if (!api) { clearInterval(updatePollTimer); updatePollTimer = null; return; }
    let st;
    try { st = JSON.parse(await api.get_update_state()); } catch (e) { return; }
    const fill = document.getElementById("update-progress-fill");
    const label = document.getElementById("update-progress-label");
    const prog = document.getElementById("update-progress");
    if (!fill || !label) { clearInterval(updatePollTimer); updatePollTimer = null; return; }
    if (st.phase === "downloading") {
      prog.classList.remove("hidden");
      fill.style.width = (st.progress || 0) + "%";
      const mb = st.downloadedBytes ? (st.downloadedBytes / 1048576).toFixed(1) : "0";
      const total = st.totalBytes ? (st.totalBytes / 1048576).toFixed(1) : "?";
      label.textContent = "⬇ Downloading " + st.version + " ... " + (st.progress || 0) + "% (" + mb + " / " + total + " MB)";
    } else if (st.phase === "ready") {
      clearInterval(updatePollTimer); updatePollTimer = null;
      prog.classList.add("hidden");
      const box = document.getElementById("update-actions");
      box.innerHTML = "<button class='panel-btn success' id='about-apply'>🔁 Restart to Update (" + st.version + ")</button>";
      document.getElementById("about-apply").addEventListener("click", function () {
        api && api.apply_update();
      });
      document.getElementById("update-result").textContent = "✅ " + st.version + " downloaded and verified. Restart to apply.";
    } else if (st.phase === "error") {
      clearInterval(updatePollTimer); updatePollTimer = null;
      prog.classList.add("hidden");
      document.getElementById("update-result").textContent = "⚠ " + (st.error || "Update failed");
    } else if (st.phase === "idle") {
      // cancelled or applied elsewhere
      clearInterval(updatePollTimer); updatePollTimer = null;
      prog.classList.add("hidden");
    }
  }, 1000);
}

async function renderHistory() {
  let items = [];
  if (window.pywebview) {
    try { items = JSON.parse(await window.pywebview.api.get_history()) || []; } catch (e) {}
  }
  if (!items.length) {
    panelBody.innerHTML = "<div class='muted'>No history yet</div>";
    return;
  }
  let html = "";
  items.slice().reverse().forEach(function (it) {
    const t = new Date(it.ts);
    const hh = String(t.getHours()).padStart(2, "0");
    const mm = String(t.getMinutes()).padStart(2, "0");
    html += "<div class='hist-item' data-level='" + (it.level || "info") + "'>" +
      "<span class='hist-time'>" + hh + ":" + mm + "</span>" +
      "<span class='hist-text'>" + escapeHtml(it.text) + "</span></div>";
  });
  panelBody.innerHTML = html;
}

function escapeHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function applyPetScale(scale) {
  document.documentElement.style.setProperty("--pet-scale", String(scale));
}

/* ── dragging + single/double-click gestures ─ */
(function () {
  const pet = document.getElementById("pet");
  let dragging = false;
  let lastX = 0, lastY = 0;
  let movedDist = 0;
  let lastTapAt = 0;

  pet.addEventListener("pointerdown", function (e) {
    dragging = true;
    movedDist = 0;
    lastX = e.clientX;
    lastY = e.clientY;
    pet.setPointerCapture(e.pointerId);
  });

  pet.addEventListener("pointermove", async function (e) {
    if (!dragging) return;
    const dx = e.clientX - lastX;
    const dy = e.clientY - lastY;
    lastX = e.clientX;
    lastY = e.clientY;
    movedDist += Math.abs(dx) + Math.abs(dy);
    if (movedDist > 4 && window.pywebview) {
      closeAllPopups();
      await window.pywebview.api.drag_move(dx, dy);
    }
  });

  function endDrag() {
    if (!dragging) return;
    dragging = false;
    if (movedDist > 4) {
      if (window.pywebview) window.pywebview.api.drag_end();
    } else {
      handleTap();
    }
  }
  pet.addEventListener("pointerup", endDrag);
  pet.addEventListener("pointercancel", endDrag);

  function handleTap() {
    const now = Date.now();
    if (now - lastTapAt < 350) {
      closeAllPopups();
      toggleCommander();  // double-click -> command input
    } else {
      toggleMenu();       // single-click -> quick menu
    }
    lastTapAt = now;
  }
})();

/* ── command input ─────────────────────────── */
let cmdHistory = [];       // oldest -> newest (persisted in config by Python)
let cmdHistoryIndex = -1;  // -1 = not browsing history

async function loadCommandHistory() {
  if (!window.pywebview) return;
  try { cmdHistory = JSON.parse(await window.pywebview.api.get_command_history()) || []; }
  catch (e) { cmdHistory = []; }
}

function toggleCommander() {
  const commander = document.getElementById("commander");
  const input = document.getElementById("command-input");
  if (commander.classList.contains("hidden")) {
    commander.classList.remove("hidden");
    input.value = "";
    cmdHistoryIndex = -1;
    loadCommandHistory();
    input.focus();
  } else {
    commander.classList.add("hidden");
  }
}

async function submitCommand() {
  const input = document.getElementById("command-input");
  const text = input.value.trim();
  if (!text) return;
  document.getElementById("commander").classList.add("hidden");
  // v0.4.0: echo so the user sees what was sent (voice-style feedback)
  showBubble("⌨️ " + text, "info", 4000);
  if (window.pywebview) await window.pywebview.api.send_command(text);
}

document.getElementById("command-send").addEventListener("click", submitCommand);
document.getElementById("command-input").addEventListener("keydown", function (e) {
  if (e.key === "Enter") submitCommand();
  if (e.key === "Escape") document.getElementById("commander").classList.add("hidden");
  // v0.4.0: up/down arrows walk through the persisted command history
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

/* ── startup: load pet scale + hint bubble ─── */
(async function init() {
  const info = await fetchAbout();
  if (info && info.petScale) applyPetScale(info.petScale);
  showBubble("👻 PhantomShade ready: click = menu · double-click = command · drag = move", "info", 6000);
})();
