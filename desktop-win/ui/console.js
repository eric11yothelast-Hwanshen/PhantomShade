/* PhantomShade Console - control center logic (plain JS)
 *
 * Polls get_about() / get_update_state() every 2 s and renders every control.
 * Closing this window only closes the console; the pet and tray keep running.
 * The Quit button closes every window (guaranteed exit).
 *
 * v0.4.0: manual Refresh, polling pauses while the window is hidden, history
 * full timestamps + level filter, command history (up/down), test bubble,
 * in-app self-update (progress / cancel / restart-to-update), update badge.
 *
 * v0.5.0 fixes:
 * - The whole self-update card was invisible: `class="hidden"` is
 *   `display:none !important`, so `el.style.display = ""` never brought the
 *   progress bar / Cancel button / Restart row back. Everything now toggles the
 *   class instead.
 * - The history list re-rendered on every 2 s poll, which threw the scroll
 *   position to the top; it now re-renders only when the data changed and keeps
 *   the scroll offset.
 * - The bubble-duration slider was overwritten by the poll while dragging.
 * - New: pairing address + copy, copy diagnostics, console-on-start toggle,
 *   Ctrl+R refresh, Ctrl+K command focus, command suggestions.
 */
"use strict";

const $ = function (id) { return document.getElementById(id); };
const api = function () { return window.pywebview ? window.pywebview.api : null; };

let about = null;
let histFilter = "all";
let cmdHistory = [];
let cmdHistoryIndex = -1;
let updateState = { phase: "idle" };
let lastHistoryKey = "";
let ttlDragging = false;

function show(el, visible) {
  if (!el) return;
  el.classList.toggle("hidden", !visible);
}

/* ── refresh ───────────────────────────────── */
async function refresh() {
  const a = api();
  if (!a || document.hidden) return;  // v0.4.0: no polling while hidden
  try {
    about = JSON.parse(await a.get_about());
    renderStatus();
    await renderHistory();
    try { updateState = JSON.parse(await a.get_update_state()); } catch (e) { /* keep previous */ }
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
  $("voice-note").textContent = about.voiceRunning
    ? "Wake word listening. Change the phrase in models/keywords.txt."
    : "Needs the sherpa-onnx model (~38 MB). Download it with the button above.";

  const link = $("st-link");
  link.textContent = "Link: " + (about.wsEnabled ? "port " + about.wsPort : "disabled");
  link.className = "chip-status " + (about.wsEnabled ? "on" : "off");
  $("ws-port").textContent = about.wsEnabled ? about.wsPort : "disabled";
  $("pair-ip").textContent = about.lanIp ? about.lanIp + ":" + about.wsPort : "-";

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
  setOpt("cs-on", about.consoleOnStart); setOpt("cs-off", !about.consoleOnStart);
  setOpt("pet-s", about.petScale === 0.8); setOpt("pet-m", about.petScale === 1); setOpt("pet-l", about.petScale === 1.2);
  setOpt("hf-all", histFilter === "all"); setOpt("hf-success", histFilter === "success");
  setOpt("hf-warn", histFilter === "warn"); setOpt("hf-error", histFilter === "error");
  // v0.5.0: never fight the user's slider drag
  if (!ttlDragging && document.activeElement !== $("ttl")) {
    if ($("ttl").value !== String(about.bubbleTtl)) $("ttl").value = about.bubbleTtl;
    $("ttl-val").textContent = about.bubbleTtl + "s";
  }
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

  const showBadge = st.phase === "downloading" || st.phase === "ready" || st.phase === "applying";
  show(badge, showBadge);
  badge.textContent = st.phase === "ready" ? "🔔 Update ready!" : "🔔 Updating...";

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
    $("upd-apply").textContent = "🔁 Restart to Update" + (st.version ? " (" + st.version + ")" : "");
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
  // v0.5.0: skip the DOM rebuild when nothing changed, and keep the scroll offset
  // (the old version scrolled back to the top every 2 s while reading).
  const key = histFilter + "|" + filtered.length + "|" + (filtered.length ? filtered[filtered.length - 1].ts + ":" + filtered[filtered.length - 1].text : "");
  if (key === lastHistoryKey) return;
  lastHistoryKey = key;
  const scroll = box.scrollTop;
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
  box.scrollTop = scroll;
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
bind("cs-on", function () { set("consoleOnStart", true); });
bind("cs-off", function () { set("consoleOnStart", false); });

bind("dnd-on", function () { set("dnd", true); });
bind("dnd-off", function () { set("dnd", false); });
bind("hf-all", function () { histFilter = "all"; lastHistoryKey = ""; refresh(); });
bind("hf-success", function () { histFilter = "success"; lastHistoryKey = ""; refresh(); });
bind("hf-warn", function () { histFilter = "warn"; lastHistoryKey = ""; refresh(); });
bind("hf-error", function () { histFilter = "error"; lastHistoryKey = ""; refresh(); });
bind("hist-test", function () {  // v0.4.0: send a test bubble
  const a = api();
  if (a) a.run_command("test bubble");
});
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

bind("diag-copy", async function () {
  const a = api();
  if (!a) return;
  const ok = await a.copy_diagnostics();
  $("diag-note").textContent = ok
    ? "📋 Diagnostics copied to the clipboard (local only)."
    : "⚠ Could not copy diagnostics.";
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
ttlEl.addEventListener("pointerdown", function () { ttlDragging = true; });
ttlEl.addEventListener("pointerup", function () { ttlDragging = false; });
ttlEl.addEventListener("blur", function () { ttlDragging = false; });
ttlEl.addEventListener("input", function () {
  $("ttl-val").textContent = ttlEl.value + "s";
});
ttlEl.addEventListener("change", function () {
  ttlDragging = false;
  set("bubbleTtl", parseInt(ttlEl.value, 10));
});

bind("upd-check", async function () {
  const a = api();
  if (!a) return;
  const box = $("upd-result");
  box.className = "result";
  box.textContent = "Checking... ⏳";
  let r = null;
  try { r = JSON.parse(await a.check_update_sync()); } catch (e) { /* failed */ }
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

/* v0.5.0: keyboard shortcuts (Ctrl+R refresh, Ctrl+K command box) */
document.addEventListener("keydown", function (e) {
  const mod = e.ctrlKey || e.metaKey;
  if (!mod) return;
  const key = (e.key || "").toLowerCase();
  if (key === "r") { e.preventDefault(); refresh(); }
  else if (key === "k") {
    e.preventDefault();
    const input = $("cmd-input");
    if (input) { input.focus(); input.select(); }
  }
});

/* ── startup + polling ─────────────────────── */
document.addEventListener("visibilitychange", function () {
  if (!document.hidden) refresh();  // v0.4.0: refresh right after un-hide
});

(async function init() {
  const a = api();
  if (a) {
    try { cmdHistory = JSON.parse(await a.get_command_history()) || []; } catch (e) { /* none yet */ }
  }
  refresh();
  setInterval(refresh, 2000);
})();
