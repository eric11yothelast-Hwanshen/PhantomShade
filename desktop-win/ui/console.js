/* PhantomShade Console - full-screen control center logic (plain JS)
 *
 * Polls get_about() / get_history() every 2s and renders every control.
 * Closing this window only closes the console; the pet and tray keep running.
 * The Quit button closes every window (guaranteed exit).
 */
"use strict";

const $ = function (id) { return document.getElementById(id); };
const api = function () { return window.pywebview ? window.pywebview.api : null; };

let about = null;

/* ── refresh ───────────────────────────────── */
async function refresh() {
  const a = api();
  if (!a) return;
  try {
    about = JSON.parse(await a.get_about());
    renderStatus();
    renderHistory();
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
  setOpt("dnd-on", about.dnd); setOpt("dnd-off", !about.dnd);
  setOpt("clip-on", about.clipboardSync); setOpt("clip-off", !about.clipboardSync);
  setOpt("as-on", about.autostart); setOpt("as-off", !about.autostart);
  setOpt("pet-s", about.petScale === 0.8); setOpt("pet-m", about.petScale === 1); setOpt("pet-l", about.petScale === 1.2);
  $("ttl").value = about.bubbleTtl;
  $("ttl-val").textContent = about.bubbleTtl + "s";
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
  if (!items.length) {
    box.innerHTML = "<div class='empty'>No notifications yet</div>";
    return;
  }
  let html = "";
  items.slice().reverse().forEach(function (it) {
    const t = new Date(it.ts);
    const hh = String(t.getHours()).padStart(2, "0");
    const mm = String(t.getMinutes()).padStart(2, "0");
    const text = String(it.text == null ? "" : it.text)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    html += "<div class='hist-line' data-level='" + (it.level || "info") + "'>" +
      "<span class='t'>" + hh + ":" + mm + "</span>" + text + "</div>";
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

bind("pet-show", function () { const a = api(); if (a) a.show_pet(); });
bind("pet-hide", function () { const a = api(); if (a) a.hide_pet(); });
bind("pet-reset", function () { const a = api(); if (a) a.reset_position(); });
bind("pet-s", function () { set("petScale", 0.8); });
bind("pet-m", function () { set("petScale", 1.0); });
bind("pet-l", function () { set("petScale", 1.2); });

bind("dnd-on", function () { set("dnd", true); });
bind("dnd-off", function () { set("dnd", false); });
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
  await a.send_command(text);
});
$("cmd-input").addEventListener("keydown", function (e) {
  if (e.key === "Enter") { $("cmd-run").click(); }
});

bind("about-releases", function () {
  const a = api();
  if (a) a.run_command("download page");
});

/* ── startup + polling ─────────────────────── */
refresh();
setInterval(refresh, 2000);
