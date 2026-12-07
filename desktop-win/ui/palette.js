/* PhantomShade Command Palette logic (#43)
 *
 * Pure fuzzy-search helper (`fuzzyScore` & `filterPaletteItems`) is exported
 * for Node/unit testing when `module.exports` is available, and wired to the
 * pywebview bridge in the browser.
 */
"use strict";

function fuzzyScore(text, query) {
  const hay = String(text || "").toLowerCase();
  const q = String(query || "").trim().toLowerCase();
  if (!q) return 1;
  const idx = hay.indexOf(q);
  if (idx === 0) return 100;
  if (idx > 0) return 60 - Math.min(idx, 40);
  // Subsequence match
  let qi = 0;
  for (let i = 0; i < hay.length && qi < q.length; i++) {
    if (hay[i] === q[qi]) qi++;
  }
  return qi === q.length ? 25 : 0;
}

function filterPaletteItems(items, query) {
  const list = Array.isArray(items) ? items : [];
  const q = String(query || "").trim();
  if (!q) return list.slice();
  return list
    .map(function (it) {
      const sTitle = fuzzyScore(it.title || "", q);
      const sCmd = fuzzyScore(it.command || "", q);
      const sKw = fuzzyScore(it.keywords || "", q);
      const score = Math.max(sTitle * 2, sCmd * 1.5, sKw);
      return { item: it, score: score };
    })
    .filter(function (entry) { return entry.score > 0; })
    .sort(function (a, b) { return b.score - a.score; })
    .map(function (entry) { return entry.item; });
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { fuzzyScore: fuzzyScore, filterPaletteItems: filterPaletteItems };
}

if (typeof window !== "undefined" && typeof document !== "undefined") {
  (function () {
    const api = function () { return window.pywebview ? window.pywebview.api : null; };
    const input = document.getElementById("palette-input");
    const listEl = document.getElementById("palette-list");
    const countEl = document.getElementById("palette-count");

    let allItems = [];
    let filtered = [];
    let activeIdx = 0;

    function esc(s) {
      return String(s == null ? "" : s)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
    }

    function render() {
      filtered = filterPaletteItems(allItems, input ? input.value : "");
      if (activeIdx >= filtered.length) activeIdx = Math.max(0, filtered.length - 1);
      if (countEl) countEl.textContent = filtered.length + " items";
      if (!listEl) return;
      if (!filtered.length) {
        listEl.innerHTML = "<div class='empty'>No matching commands</div>";
        return;
      }
      listEl.innerHTML = filtered.map(function (it, idx) {
        return "<div class='item" + (idx === activeIdx ? " active" : "") + "' data-idx='" + idx + "'>" +
          "<span>" + esc(it.title) + "</span>" +
          "<span class='kind'>" + esc(it.kind || "command") + "</span>" +
          "</div>";
      }).join("");
    }

    async function executeItem(it) {
      const a = api();
      if (!a || !it) return;
      if (it.kind === "ext" && it.extId) {
        await a.open_ext_window(it.extId);
      } else if (it.command) {
        await a.run_command(it.command);
      }
      if (input) input.value = "";
      await a.close_palette();
    }

    async function loadItems() {
      const a = api();
      if (!a) return;
      try {
        allItems = JSON.parse(await a.get_palette_items()) || [];
      } catch (e) {
        allItems = [];
      }
      activeIdx = 0;
      render();
    }

    window.PhantomPalette = {
      focus: function () {
        loadItems();
        if (input) { input.focus(); input.select(); }
      },
    };

    if (input) {
      input.addEventListener("input", function () { activeIdx = 0; render(); });
      input.addEventListener("keydown", function (e) {
        if (e.key === "ArrowDown") {
          e.preventDefault();
          if (filtered.length) { activeIdx = (activeIdx + 1) % filtered.length; render(); }
        } else if (e.key === "ArrowUp") {
          e.preventDefault();
          if (filtered.length) { activeIdx = (activeIdx - 1 + filtered.length) % filtered.length; render(); }
        } else if (e.key === "Enter") {
          e.preventDefault();
          if (filtered[activeIdx]) {
            executeItem(filtered[activeIdx]);
          } else if (input.value.trim()) {
            executeItem({ kind: "command", command: input.value.trim() });
          }
        } else if (e.key === "Escape") {
          const a = api();
          if (a) a.close_palette();
        }
      });
    }

    if (listEl) {
      listEl.addEventListener("click", function (e) {
        const row = e.target.closest(".item");
        if (!row) return;
        const idx = parseInt(row.getAttribute("data-idx"), 10);
        if (!Number.isNaN(idx) && filtered[idx]) executeItem(filtered[idx]);
      });
    }

    window.addEventListener("pywebviewready", loadItems);
    setTimeout(loadItems, 250);
  })();
}
