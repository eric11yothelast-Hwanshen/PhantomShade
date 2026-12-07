/* 幻影 PhantomShade — 桌寵前端邏輯（原生 JS，無框架）
 *
 * v0.2.0：單擊桌寵 → 快捷選單（設定/關於/歷史/勿擾/隱藏/離開），
 *         雙擊 → 指令輸入框；所有功能按得到、看得到（外行人友善）。
 *
 * Python → JS 推送：window.Phantom.onState/onSay/onApproval/setHidden/onUpdateResult
 * JS → Python：window.pywebview.api.*
 */
"use strict";

/* ── Python 推送入口 ────────────────────────── */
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
      "⚠ 指令審批：" + payload.toolName + "\n" + payload.summary,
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
      box.textContent = "⚠ 檢查更新失敗（離線或 GitHub 限流），稍後再試";
      return;
    }
    if (payload.isNewer) {
      box.textContent = "🎉 有新版本 " + payload.latest + " 可下載！\n\n" + (payload.notes || "");
    } else {
      box.textContent = "✅ 已是最新版本（" + payload.latest + "）";
    }
  },
};

/* ── 氣泡 ──────────────────────────────────── */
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

/* ── 快捷選單 / 面板 ────────────────────────── */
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
    dndBtn.textContent = aboutInfo.dnd ? "🔔 取消勿擾" : "🔕 勿擾";
    const hideBtn = menuEl.querySelector('[data-act="hide"]');
    hideBtn.style.display = aboutInfo.hasTray ? "" : "none";
  } catch (e) { /* pywebview 尚未就緒 */ }
}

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
      showBubble(aboutInfo.dnd ? "🔕 勿擾開啟：氣泡只進歷史記錄" : "🔔 勿擾關閉：恢復氣泡通知", "info", 5000);
    }
  } else if (act === "hide") {
    if (window.pywebview) window.pywebview.api.hide_pet();
  } else if (act === "help") {
    showBubble(
      "👻 操作指南：單擊=選單 · 雙擊=指令 · 拖曳=移動\n指令例：開記事本 / 找手機 / 筆記 買牛奶 / 檢查更新 / 晚安",
      "info", 12000
    );
  } else if (act === "quit") {
    if (window.pywebview) window.pywebview.api.quit_app();
  }
});

document.getElementById("panel-close").addEventListener("click", function () {
  panelEl.classList.add("hidden");
});

/* ── 面板內容渲染 ───────────────────────────── */
async function openPanel(name) {
  closeAllPopups();
  panelEl.classList.remove("hidden");
  if (name === "settings") {
    panelTitle.textContent = "⚙️ 設定";
    panelBody.innerHTML = "<div class='muted'>載入中…</div>";
    await renderSettings();
  } else if (name === "about") {
    panelTitle.textContent = "ℹ️ 關於與更新";
    panelBody.innerHTML = "<div class='muted'>載入中…</div>";
    await renderAbout();
  } else if (name === "history") {
    panelTitle.textContent = "📜 歷史訊息（最近 20 則）";
    panelBody.innerHTML = "<div class='muted'>載入中…</div>";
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

async function renderSettings() {
  const info = await fetchAbout();
  if (!info) { panelBody.innerHTML = "<div class='muted'>無法載入設定</div>"; return; }
  panelBody.innerHTML =
    "<div class='section-title'>更新</div>" +
    setRow("更新通道", chip("set-channel-stable", "正式版", info.channel !== "beta") + chip("set-channel-beta", "測試版", info.channel === "beta")) +
    setRow("啟動時自動檢查", chip("set-autocheck", info.autoCheck ? "開" : "關", info.autoCheck)) +
    "<div class='section-title'>通知</div>" +
    setRow("勿擾模式", chip("set-dnd", info.dnd ? "開" : "關", info.dnd)) +
    setRow("氣泡顯示秒數", "<input type='range' id='set-ttl' min='3' max='20' step='1' value='" + info.bubbleTtl + "' style='width:90px'><span id='set-ttl-val' class='muted'>" + info.bubbleTtl + "s</span>") +
    "<div class='section-title'>跨端</div>" +
    setRow("剪貼簿同步", chip("set-clip", info.clipboardSync ? "開" : "關", info.clipboardSync)) +
    setRow("連線埠", "<span class='muted'>" + (info.wsEnabled ? info.wsPort : "已停用") + "</span>") +
    "<div class='section-title'>桌寵</div>" +
    setRow("大小", chip("set-scale-08", "小", info.petScale === 0.8) + chip("set-scale-10", "中", info.petScale === 1) + chip("set-scale-12", "大", info.petScale === 1.2)) +
    setRow("開機自動啟動", chip("set-autostart", info.autostart ? "開" : "關", info.autostart)) +
    "<button class='panel-btn outline' id='set-resetpos'>📍 位置重設（回到畫面內）</button>" +
    "<div class='muted' style='margin-top:8px'>語音喚醒：" + (info.voiceRunning ? "運行中 ✅" : "未啟動") + "</div>";

  const api = window.pywebview ? window.pywebview.api : null;
  const bind = function (id, fn) {
    const el = document.getElementById(id);
    if (el) el.addEventListener("click", fn);
  };
  bind("set-channel-stable", function () { api && api.set_setting("channel", "stable"); renderSettings(); });
  bind("set-channel-beta", function () { api && api.set_setting("channel", "beta"); renderSettings(); });
  bind("set-autocheck", function () { api && api.set_setting("autoCheck", !info.autoCheck); renderSettings(); });
  bind("set-dnd", function () { api && api.set_setting("dnd", !info.dnd); renderSettings(); });
  bind("set-clip", function () { api && api.set_setting("clipboardSync", !info.clipboardSync); renderSettings(); });
  bind("set-autostart", function () { api && api.set_setting("autostart", !info.autostart); renderSettings(); });
  bind("set-scale-08", function () { api && api.set_setting("petScale", 0.8); applyPetScale(0.8); renderSettings(); });
  bind("set-scale-10", function () { api && api.set_setting("petScale", 1.0); applyPetScale(1.0); renderSettings(); });
  bind("set-scale-12", function () { api && api.set_setting("petScale", 1.2); applyPetScale(1.2); renderSettings(); });
  bind("set-resetpos", function () { api && api.reset_position(); showBubble("📍 已回到畫面內", "success", 4000); });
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
  if (!info) { panelBody.innerHTML = "<div class='muted'>無法載入</div>"; return; }
  panelBody.innerHTML =
    "<div style='text-align:center;font-size:28px;margin:4px 0'>👻</div>" +
    "<div style='text-align:center;font-weight:bold;color:#e2e8f0'>幻影 PhantomShade v" + info.version + "</div>" +
    "<div class='muted' style='text-align:center;margin-bottom:6px'>AI Agent 狀態感知桌寵 × 離線語音喚醒中樞</div>" +
    setRow("更新通道", info.channel === "beta" ? "測試版" : "正式版") +
    setRow("語音喚醒", info.voiceRunning ? "運行中 ✅" : "未啟動") +
    setRow("跨端連線", info.wsEnabled ? "埠 " + info.wsPort : "已停用") +
    setRow("系統托盤", info.hasTray ? "可用 ✅" : "不可用") +
    "<button class='panel-btn' id='about-check'>🔄 檢查更新</button>" +
    "<button class='panel-btn outline' id='about-open'>📦 打開下載頁</button>" +
    "<div id='update-result' class='muted'>點「檢查更新」查看結果</div>" +
    "<div class='muted' style='margin-top:6px'>倉庫：github.com/" + "eric11yothelast-Hwanshen/PhantomShade</div>";
  const api = window.pywebview ? window.pywebview.api : null;
  const checkBtn = document.getElementById("about-check");
  if (checkBtn) checkBtn.addEventListener("click", function () {
    document.getElementById("update-result").textContent = "檢查中… ⏳";
    api && api.check_update();
  });
  const openBtn = document.getElementById("about-open");
  if (openBtn) openBtn.addEventListener("click", function () { api && api.run_command("下載頁"); });
}

async function renderHistory() {
  let items = [];
  if (window.pywebview) {
    try { items = JSON.parse(await window.pywebview.api.get_history()) || []; } catch (e) {}
  }
  if (!items.length) {
    panelBody.innerHTML = "<div class='muted'>還沒有歷史訊息</div>";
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

/* ── 拖拽 + 單擊/雙擊手勢 ───────────────────── */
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
      toggleCommander();  // 雙擊 → 指令輸入框
    } else {
      toggleMenu();       // 單擊 → 快捷選單
    }
    lastTapAt = now;
  }
})();

/* ── 指令輸入框 ─────────────────────────────── */
function toggleCommander() {
  const commander = document.getElementById("commander");
  const input = document.getElementById("command-input");
  if (commander.classList.contains("hidden")) {
    commander.classList.remove("hidden");
    input.value = "";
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
  if (window.pywebview) await window.pywebview.api.send_command(text);
}

document.getElementById("command-send").addEventListener("click", submitCommand);
document.getElementById("command-input").addEventListener("keydown", function (e) {
  if (e.key === "Enter") submitCommand();
  if (e.key === "Escape") document.getElementById("commander").classList.add("hidden");
});

/* ── 啟動：載入寵物大小 + 提示氣泡 ──────────── */
(async function init() {
  const info = await fetchAbout();
  if (info && info.petScale) applyPetScale(info.petScale);
  showBubble("👻 幻影已啟動：單擊=選單 · 雙擊=指令 · 拖曳=移動", "info", 6000);
})();
