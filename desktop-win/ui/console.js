/* PhantomShade Console - full-screen control center logic (plain JS)
 *
 * Polls get_about() / get_history() / get_update_state() every 2s and renders
 * every control. Closing this window only closes the console; the pet and tray
 * keep running. The Quit button closes every window (guaranteed exit).
 *
 * v0.4.0: manual Refresh, polling pauses while the window is hidden, history
 * full timestamps + level filter, command history (up/down), test bubble,
 * in-app self-update (progress / cancel / restart-to-update), update badge.
 */
"use strict";

const $ = function (id) { return document.getElementById(id); };
const api = function () { return window.pywebview ? window.pywebview.api : null; };

let about = null;
let histFilter = "all";
let cmdHistory = [];
let cmdHistoryIndex = -1;
let updateState = { phase: "idle" };

/* ── refresh ───────────────────────────────── */
async function refresh() {
  const a = api();
  if (!a || document.hidden) return;  // v0.4.0: no polling while hidden
  try {
    about = JSON.parse(await a.get_about());
    renderStatus();
    renderHistory();
    try { updateState = JSON.parse(await a.get_update_state()); } catch (e) {}
    renderUpdateState();
  } catch (e) { /* pywebview bridge not ready yet */ }
}

function renderStatus() {
  if (!about) return;
  $("ver").textContent = "v" + about.version;
  $("about-ver").textContent = "v" + about.version + (about.channel === "beta" ? " (beta channel)" : "");

  const voice = $("st-voice");
  voice.textContent = "Voice: " + (about.voiceRunning ? "running" : "off");
  voice.className = "chip-status " + (about.voiceRunning ? "on" : "off");
  $("voice-status").textContent = about.voiceRunning ? "running ✅" : "not started";

  const link = $("st-link");
  link.textContent = "Link: " + (about.wsEnabled ? "port " + about.wsPort : "disabled");
  link.className = "chip-status " + (about.wsEnabled ? "on" : "off");
  $("ws-port").textContent = about.wsEnabled ? about.wsPort : "disabled";

  const tray = $("st-tray");
  tray.textContent = "Tray: " + (about.hasTray ? "available" : "unavailable");
  tray.className = "chip-status " + (about.hasTray ? "on" : "off");

  // option-button active states
  setOpt("ch-stable", about.channel !== "beta"); setOpt("ch-beta", about.channel === "beta");
  setOpt("ac-on", about.autoCheck); setOpt("ac-off", !about.autoCheck);
  setOpt("ad-on", about.autoDownload); setOpt("ad-off", !about.autoDownload);
  setOpt("dnd-on", about.dnd); setOpt("dnd-off", !about.dnd);
  setOpt("clip-on", about.clipboardSync); setOpt("clip-off", !about.clipboardSync);
  setOpt("as-on", about.autostart); setOpt("as-off", !about.autostart);
  setOpt("pet-s", about.petScale === 0.8); setOpt("pet-m", about.petScale === 1); setOpt("pet-l", about.petScale === 1.2);
  setOpt("hf-all", histFilter === "all"); setOpt("hf-success", histFilter === "success");
  setOpt("hf-warn", histFilter === "warn"); setOpt("hf-error", histFilter === "error");
  $("ttl").value = about.bubbleTtl;
  $("ttl-val").textContent = about.bubbleTtl + "s";
}

/* ── v0.4.0: self-update card ──────────────── */
function renderUpdateState() {
  const st = updateState || { phase: "idle" };
  const badge = $("st-update");
  const prog = $("upd-progress");
  const fill = $("upd-progress-fill");
  const label = $("upd-progress-label");
  const cancelBtn = $("upd-cancel");
  const applyRow = $("upd-apply-row");
  const dlBtn = $("upd-dl");

  const showBadge = st.phase === "downloading" || st.phase === "ready";
  badge.style.display = showBadge ? "" : "none";
  badge.textContent = st.phase === "ready" ? "🔔 Update ready!" : "🔔 Updating...";

  if (st.phase === "downloading") {
    prog.style.display = "";
    fill.style.width = (st.progress || 0) + "%";
    const mb = st.downloadedBytes ? (st.downloadedBytes / 1048576).toFixed(1) : "0";
    const total = st.totalBytes ? (st.totalBytes / 1048576).toFixed(1) : "?";
    label.textContent = "⬇ Downloading " + (st.version || "") + " ... " +
      (st.progress || 0) + "% (" + mb + " / " + total + " MB)";
    cancelBtn.style.display = "";
    dlBtn.disabled = true;
    applyRow.style.display = "none";
  } else if (st.phase === "ready") {
    prog.style.display = "none";
    cancelBtn.style.display = "none";
    dlBtn.disabled = true;
    applyRow.style.display = "";
    $("upd-apply").textContent = "🔁 Restart to Update" + (st.version ? " (" + st.version + ")" : "");
  } else if (st.phase === "error") {
    prog.style.display = "none";
    cancelBtn.style.display = "none";
    dlBtn.disabled = false;
    applyRow.style.display = "none";
    const box = $("upd-result");
    box.className = "result bad";
    box.textContent = "⚠ " + (st.error || "Update failed.");
  } else {
    prog.style.display = "none";
    cancelBtn.style.display = "none";
    dlBtn.disabled = false;
    applyRow.style.display = "none";
  }
}

function setOpt(id, active) {
  const el = $(id);
  if (el) el.classList.toggle("active", !!active);
}

async function renderHistory() {
  const a = api();
  if (!a) return;
  let items = [];
  try { items = JSON.parse(await a.get_history()) || []; } catch (e) { return; }
  const box = $("history");
  const filtered = histFilter === "all" ? items : items.filter(function (it) {
    return (it.level || "info") === histFilter;
  });
  if (!filtered.length) {
    box.innerHTML = "<div class='empty'>No notifications" + (histFilter === "all" ? " yet" : " at this level") + "</div>";
    return;
  }
  let html = "";
  filtered.slice().reverse().forEach(function (it) {
    // v0.4.0: full date + time (history spans days)
    const t = new Date(it.ts);
    const pad = function (n) { return String(n).padStart(2, "0"); };
    const stamp = t.getFullYear() + "-" + pad(t.getMonth() + 1) + "-" + pad(t.getDate()) +
      " " + pad(t.getHours()) + ":" + pad(t.getMinutes()) + ":" + pad(t.getSeconds());
    const text = String(it.text == null ? "" : it.text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    html += "<div class='hist-line' data-level='" + (it.level || "info") + "'>" +
      "<span class='t'>" + stamp + "</span> " +
      "<span class='lv'>" + (it.level || "info") + "</span> " + text + "</div>";
  });
  box.innerHTML = html;
}

/* ── helpers ───────────────────────────────── */
async function set(key, value) {
  const a = api();
  if (!a) return;
  await a.set_setting(key, value);
  await refresh();
}

function bind(id, fn) {
  const el = $(id);
  if (el) el.addEventListener("click", fn);
}

/* ── wiring ────────────────────────────────── */
bind("btn-quit", function () { const a = api(); if (a) a.quit_app(); });
bind("btn-refresh", function () { refresh(); });  // v0.4.0: manual refresh

bind("pet-show", function () { const a = api(); if (a) a.show_pet(); });
bind("pet-hide", function () { const a = api(); if (a) a.hide_pet(); });
bind("pet-reset", function () { const a = api(); if (a) a.reset_position(); });
bind("pet-s", function () { set("petScale", 0.8); });
bind("pet-m", function () { set("petScale", 1.0); });
bind("pet-l", function () { set("petScale", 1.2); });

bind("dnd-on", function () { set("dnd", true); });
bind("dnd-off", function () { set("dnd", false); });
bind("hf-all", function () { histFilter = "all"; refresh(); });
bind("hf-success", function () { histFilter = "success"; refresh(); });
bind("hf-warn", function () { histFilter = "warn"; refresh(); });
bind("hf-error", function () { histFilter = "error"; refresh(); });
bind("hist-test", function () {  // v0.4.0: send a test bubble
  const a = api();
  if (a) a.run_command("test bubble");
});
bind("hist-clear", async function () {
  const a = api();
  if (!a) return;
  await a.clear_history();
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

bind("voice-start", async function () {
  const a = api();
  if (!a) return;
  const r = await a.start_voice();
  if (r && r !== "ok") alert("Voice wake could not start:\n" + r);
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
  if (r === "busy") alert("A download is already running.");
});

$("ttl").addEventListener("input", function () {
  $("ttl-val").textContent = $("ttl").value + "s";
});
$("ttl").addEventListener("change", function () {
  set("bubbleTtl", parseInt($("ttl").value, 10));
});

bind("upd-check", async function () {
  const a = api();
  if (!a) return;
  const box = $("upd-result");
  box.className = "result";
  box.textContent = "Checking... ⏳";
  let r = null;
  try { r = JSON.parse(await a.check_update_sync()); } catch (e) {}
  if (!r || r.failed) {
    box.className = "result bad";
    box.textContent = "⚠ Update check failed (offline or GitHub rate limit), try again later.";
    return;
  }
  if (r.isNewer) {
    box.className = "result new";
    box.textContent = "🎉 New version " + r.latest + " available!\n\n" + (r.notes || "") +
      "\n\nDownload: " + r.url;
  } else {
    box.className = "result ok";
    box.textContent = "✅ Up to date (" + r.latest + ")";
  }
});

bind("upd-dl", async function () {  // v0.4.0: in-app download + install
  const a = api();
  if (!a) return;
  const box = $("upd-result");
  const r = await a.download_update();
  if (r === "started" || r === "downloading") {
    box.className = "result";
    box.textContent = "⬇ Downloading in the background... (progress above)";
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
  refresh();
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

bind("cmd-findphone", function () {
  const a = api();
  if (a) a.run_command("find my phone");
});
bind("cmd-run", async function () {
  const a = api();
  const input = $("cmd-input");
  const text = input.value.trim();
  if (!a || !text) return;
  input.value = "";
  cmdHistoryIndex = -1;
  await a.send_command(text);
});
$("cmd-input").addEventListener("keydown", function (e) {
  if (e.key === "Enter") { $("cmd-run").click(); return; }
  // v0.4.0: up/down walks the persisted command history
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

bind("about-releases", function () {
  const a = api();
  if (a) a.run_command("download page");
});

/* ── startup + polling ─────────────────────── */
document.addEventListener("visibilitychange", function () {
  if (!document.hidden) refresh();  // v0.4.0: refresh right after un-hide
});

(async function init() {
  const a = api();
  if (a) {
    try { cmdHistory = JSON.parse(await a.get_command_history()) || []; } catch (e) {}
  }
  refresh();
  setInterval(refresh, 2000);
})();
