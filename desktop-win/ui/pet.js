/* 幻影 PhantomShade — 桌寵前端邏輯（原生 JS，無框架）
 *
 * Python → JS 推送入口：window.Phantom.onState / onSay / onApproval / setHidden
 * JS → Python：window.pywebview.api.drag_move / drag_end / decide / send_command
 */
"use strict";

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
      toggleCommander();
    } else {
      showBubble("雙擊可下指令 ✨", "info", 2500);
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

/* ── 啟動提示（前端載入完成即顯示；Python 端的推送要等視窗就緒）── */
showBubble("👻 幻影已啟動：拖我移動 · 雙擊下指令", "info", 6000);
