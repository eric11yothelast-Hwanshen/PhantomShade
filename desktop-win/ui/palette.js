/* PhantomShade v0.8.0 Command Palette — Provider Registry, Safe Bridge & Live I18n (C4, C7, #13) */
(function (root, factory) {
  var exported = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }
  if (root) {
    root.PhantomPalette = exported.api;
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  function fuzzyScore(text, query) {
    var hay = String(text || "").toLowerCase();
    var needle = String(query || "").trim().toLowerCase();
    if (!needle) return 1;
    if (!hay) return 0;
    if (hay === needle) return 100;
    if (hay.indexOf(needle) === 0) return 85;
    var subIdx = hay.indexOf(needle);
    if (subIdx >= 0) return Math.max(40, 70 - subIdx);

    var hi = 0;
    var streak = 0;
    var score = 0;
    for (var ni = 0; ni < needle.length; ni++) {
      var ch = needle[ni];
      var found = hay.indexOf(ch, hi);
      if (found < 0) return 0;
      streak = found === hi ? streak + 1 : 0;
      score += 5 + streak * 3;
      hi = found + 1;
    }
    return score;
  }

  function filterPaletteItems(items, query) {
    var list = Array.isArray(items) ? items : [];
    var needle = String(query || "").trim();
    if (!needle) return list.slice();
    var scored = [];
    for (var i = 0; i < list.length; i++) {
      var it = list[i];
      if (!it) continue;
      var s1 = fuzzyScore(it.label || it.title || "", needle);
      var s2 = fuzzyScore(it.keywords || "", needle);
      var s3 = fuzzyScore(it.command || it.id || "", needle);
      var best = Math.max(s1, s2, s3);
      if (best > 0) {
        scored.push({ item: it, score: best, index: i });
      }
    }
    scored.sort(function (a, b) {
      if (b.score !== a.score) return b.score - a.score;
      return a.index - b.index;
    });
    return scored.map(function (entry) { return entry.item; });
  }

  function createProviderRegistry() {
    var providers = [];
    return {
      registerProvider: function (fn) {
        if (typeof fn !== "function") {
          throw new Error("Palette provider must be a function");
        }
        if (providers.indexOf(fn) < 0) {
          providers.push(fn);
        }
        return fn;
      },
      unregisterProvider: function (fn) {
        var idx = providers.indexOf(fn);
        if (idx >= 0) providers.splice(idx, 1);
      },
      listProviders: function () {
        return providers.slice();
      },
      collectItems: async function (ctx) {
        var out = [];
        var seen = Object.create(null);
        for (var i = 0; i < providers.length; i++) {
          var fn = providers[i];
          try {
            var batch = await Promise.resolve(fn(ctx));
            if (!Array.isArray(batch)) continue;
            for (var j = 0; j < batch.length; j++) {
              var item = batch[j];
              if (!item || !item.id) continue;
              if (seen[item.id]) continue;
              seen[item.id] = true;
              out.push(item);
            }
          } catch (_) {
            // Isolate faulty provider without breaking palette
          }
        }
        return out;
      },
    };
  }

  var registry = createProviderRegistry();
  var _bundle = {};
  var _allItems = [];
  var _filtered = [];
  var _selectedIdx = 0;

  function tr(key, fallback, vars) {
    var raw = Object.prototype.hasOwnProperty.call(_bundle, key) ? _bundle[key] : (fallback || key);
    var out = String(raw);
    if (vars && typeof vars === "object") {
      Object.keys(vars).forEach(function (k) {
        out = out.split("{" + k + "}").join(String(vars[k]));
      });
    }
    return out;
  }

  function applyDomI18n() {
    if (typeof document === "undefined") return;
    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      var k = el.getAttribute("data-i18n");
      if (k) el.textContent = tr(k, el.textContent);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      var k = el.getAttribute("data-i18n-placeholder");
      if (k) el.setAttribute("placeholder", tr(k, el.getAttribute("placeholder") || ""));
    });
  }

  function bridge() {
    return root && root.PhantomBridge ? root.PhantomBridge : null;
  }

  // Default Provider 1: Backend items (built-in commands, macros, ext modules)
  registry.registerProvider(async function () {
    var b = bridge();
    if (!b) return [];
    var items = await b.safeBridgeJson("get_palette_items");
    return Array.isArray(items) ? items : [];
  });

  // Default Provider 2: SPA page quick navigation entries
  registry.registerProvider(function () {
    var pages = [
      ["home", "nav.home", "home overview"],
      ["pet-skins", "nav.pet_skins", "pet skin studio appearance pomodoro"],
      ["voice-macros", "nav.voice_macros", "voice wake asr tts macro alias"],
      ["link", "nav.link", "pair phone qr firewall devices audit"],
      ["notifications", "nav.notifications", "notifications dnd history"],
      ["tools-hooks", "nav.tools_hooks", "tools hooks ai agents"],
      ["diagnostics", "nav.diagnostics", "diagnostics logs update"],
      ["settings", "nav.settings", "settings theme background accent font hotkey language"],
    ];
    return pages.map(function (entry) {
      var name = tr(entry[1], entry[0]);
      return {
        id: "page:" + entry[0],
        kind: "page",
        pageId: entry[0],
        label: tr("palette.page_prefix", "Go to: {name}", { name: name }),
        keywords: entry[0] + " " + entry[2] + " " + name,
      };
    });
  });

  async function executeItem(it) {
    if (!it) return;
    var b = bridge();
    if (!b) return;
    if (typeof it.run === "function") {
      await Promise.resolve(it.run(it, b));
    } else if (it.kind === "page" && it.pageId) {
      await b.safeBridgeCall("navigate_to_page", it.pageId);
    } else if (it.kind === "ext" && it.extId) {
      await b.safeBridgeCall("open_ext_window", it.extId);
    } else if (it.command) {
      await b.safeBridgeCall("run_command", it.command);
    }
    await b.safeBridgeCallWithOptions("close_palette", [], { silent: true }).catch(function () {});
  }

  function kindBadgeLabel(kind) {
    var key = "palette.kind." + String(kind || "command");
    return tr(key, String(kind || "command").toUpperCase());
  }

  function renderList() {
    if (typeof document === "undefined") return;
    var listEl = document.getElementById("palette-list");
    var cntEl = document.getElementById("palette-count");
    if (cntEl) {
      cntEl.textContent = tr("palette.items_count", "{count} items", { count: _filtered.length });
    }
    if (!listEl) return;
    listEl.innerHTML = "";
    if (!_filtered.length) {
      var empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = tr("palette.empty", "No matching commands");
      listEl.appendChild(empty);
      return;
    }
    if (_selectedIdx >= _filtered.length) _selectedIdx = _filtered.length - 1;
    if (_selectedIdx < 0) _selectedIdx = 0;

    _filtered.forEach(function (it, idx) {
      var row = document.createElement("div");
      row.className = "item" + (idx === _selectedIdx ? " selected" : "");
      var left = document.createElement("div");
      var lbl = document.createElement("div");
      lbl.className = "item-label";
      lbl.textContent = it.label || it.title || it.id || "";
      left.appendChild(lbl);
      if (it.keywords) {
        var sub = document.createElement("div");
        sub.className = "item-sub";
        sub.textContent = it.keywords;
        left.appendChild(sub);
      }
      var badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = kindBadgeLabel(it.kind);
      row.append(left, badge);
      row.addEventListener("click", function () { executeItem(it); });
      listEl.appendChild(row);
    });
  }

  async function reloadPalette() {
    var b = bridge();
    if (b) {
      try {
        var bundle = await b.safeBridgeJson("get_i18n_bundle");
        if (bundle && typeof bundle === "object") {
          _bundle = bundle;
          applyDomI18n();
        }
      } catch (_) {}
      try {
        var theme = await b.safeBridgeJson("get_settings");
        if (theme && theme.ui && theme.ui.theme && typeof document !== "undefined") {
          document.documentElement.setAttribute(
            "data-theme",
            theme.ui.theme === "light" ? "light" : "dark"
          );
        }
      } catch (_) {}
    }

    _allItems = await registry.collectItems({ tr: tr, bridge: b });
    var input = typeof document !== "undefined" ? document.getElementById("palette-input") : null;
    var query = input ? input.value : "";
    _filtered = filterPaletteItems(_allItems, query);
    _selectedIdx = 0;
    renderList();
  }

  function wireBrowserDom() {
    if (typeof document === "undefined") return;
    var input = document.getElementById("palette-input");
    if (input) {
      input.addEventListener("input", function () {
        _filtered = filterPaletteItems(_allItems, input.value);
        _selectedIdx = 0;
        renderList();
      });
    }
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        if (_filtered.length) _selectedIdx = (_selectedIdx + 1) % _filtered.length;
        renderList();
      } else if (ev.key === "ArrowUp") {
        ev.preventDefault();
        if (_filtered.length) _selectedIdx = (_selectedIdx - 1 + _filtered.length) % _filtered.length;
        renderList();
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        if (_filtered[_selectedIdx]) executeItem(_filtered[_selectedIdx]);
      } else if (ev.key === "Escape") {
        ev.preventDefault();
        var b = bridge();
        if (b) b.safeBridgeCallWithOptions("close_palette", [], { silent: true }).catch(function () {});
      }
    });
    if (typeof window !== "undefined") {
      window.addEventListener("i18n.changed", function () {
        reloadPalette();
      });
    }
    reloadPalette();
  }

  if (typeof window !== "undefined" && typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", wireBrowserDom);
    } else {
      setTimeout(wireBrowserDom, 0);
    }
  }

  return {
    fuzzyScore: fuzzyScore,
    filterPaletteItems: filterPaletteItems,
    createProviderRegistry: createProviderRegistry,
    api: {
      registerProvider: registry.registerProvider,
      unregisterProvider: registry.unregisterProvider,
      listProviders: registry.listProviders,
      reload: reloadPalette,
      focus: function () {
        var el = typeof document !== "undefined" ? document.getElementById("palette-input") : null;
        if (el) {
          el.focus();
          el.select();
        }
      },
    },
  };
});
