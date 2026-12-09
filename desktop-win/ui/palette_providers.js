/* PhantomShade v0.8.0 — Command Palette Multi-Module Search Providers (#53, C4)
 *
 * Registers 5 providers onto `window.PhantomPalette.registerProvider`:
 * 1. Settings (consumes C1 `get_config_schema` keys)
 * 2. Skin Packs (consumes `list_skins`)
 * 3. Notes & Todos (consumes `notes_list_all` & `todos_list_all`)
 * 4. Recent Notifications (consumes `notif_query` / `get_history`)
 * 5. Shell 4 Pages & Quick Actions (`assistant`, `notes`, `stats`, Floating Chat, Ring Phone)
 */
(function (root, factory) {
  var exported = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }
  if (root && root.PhantomPalette && typeof root.PhantomPalette.registerProvider === "function") {
    exported.installProviders(root.PhantomPalette);
    if (typeof document !== "undefined") {
      exported.attachDomGrouping();
    }
    if (typeof root.PhantomPalette.reload === "function") {
      root.PhantomPalette.reload();
    }
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  function defaultTr(ctx) {
    if (ctx && typeof ctx.tr === "function") return ctx.tr;
    return function (_k, fb) { return fb || ""; };
  }

  function resolveBridge(ctx) {
    if (ctx && ctx.bridge) return ctx.bridge;
    return root && root.PhantomBridge ? root.PhantomBridge : null;
  }

  function createSettingsProvider() {
    return async function (ctx) {
      var b = resolveBridge(ctx);
      var tr = defaultTr(ctx);
      if (!b) return [];
      var schema = await b.safeBridgeJson("get_config_schema");
      var fields = (schema && schema.fields) || {};
      var groupLabel = tr("tools.palette_group_setting", "Settings");
      return Object.keys(fields).map(function (path) {
        var spec = fields[path] || {};
        var desc = spec.description || path;
        return {
          id: "setting:" + path,
          kind: "setting",
          group: groupLabel,
          settingPath: path,
          label: path + (desc && desc !== path ? " — " + desc : ""),
          keywords: "settings " + path + " " + desc,
          run: function (_it, bridgeObj) {
            return bridgeObj.safeBridgeCall("navigate_to_page", "settings?anchor=" + encodeURIComponent(path));
          },
        };
      });
    };
  }

  function createSkinsProvider() {
    return async function (ctx) {
      var b = resolveBridge(ctx);
      var tr = defaultTr(ctx);
      if (!b) return [];
      var skins = await b.safeBridgeJson("list_skins");
      if (!Array.isArray(skins)) return [];
      var groupLabel = tr("tools.palette_group_skin", "Skin Packs");
      return skins.map(function (sk) {
        var sid = String(sk.id || sk.name || "");
        var name = String(sk.name || sid);
        return {
          id: "skin:" + sid,
          kind: "skin",
          group: groupLabel,
          skinId: sid,
          label: name + (sk.active ? " ★" : ""),
          keywords: "skin pack pet theme " + sid + " " + name,
          run: async function (_it, bridgeObj) {
            try {
              await bridgeObj.safeBridgeCall("set_active_skin", sid);
            } catch (_) {
              await bridgeObj.safeBridgeCall("navigate_to_page", "pet-skins");
            }
          },
        };
      });
    };
  }

  function createNotesTodosProvider() {
    return async function (ctx) {
      var b = resolveBridge(ctx);
      var tr = defaultTr(ctx);
      if (!b) return [];
      var groupLabel = tr("tools.palette_group_note", "Notes & Todos");
      var out = [];

      try {
        var nr = await b.safeBridgeJson("notes_list_all");
        var notes = (nr && nr.notes) || [];
        notes.slice(0, 25).forEach(function (n) {
          var txt = String(n.content || "").trim();
          if (!txt) return;
          out.push({
            id: "note:" + n.id,
            kind: "note",
            group: groupLabel,
            label: (n.pinned ? "📌 " : "📝 ") + txt.slice(0, 72),
            keywords: "note memo 筆記 " + txt,
            run: function (_it, bridgeObj) {
              return bridgeObj.safeBridgeCall("navigate_to_page", "notes");
            },
          });
        });
      } catch (_) {}

      try {
        var trRes = await b.safeBridgeJson("todos_list_all");
        var todos = (trRes && trRes.todos) || [];
        todos.slice(0, 25).forEach(function (td) {
          var title = String(td.title || "").trim();
          if (!title) return;
          out.push({
            id: "todo:" + td.id,
            kind: "todo",
            group: groupLabel,
            label: (td.done ? "☑ " : "☐ ") + title.slice(0, 72),
            keywords: "todo task 待辦 " + title,
            run: function (_it, bridgeObj) {
              return bridgeObj.safeBridgeCall("navigate_to_page", "notes");
            },
          });
        });
      } catch (_) {}

      return out;
    };
  }

  function createNotificationsProvider() {
    return async function (ctx) {
      var b = resolveBridge(ctx);
      var tr = defaultTr(ctx);
      if (!b) return [];
      var groupLabel = tr("tools.palette_group_notif", "Notifications");
      var rows = [];
      try {
        var qRes = await b.safeBridgeJson("notif_query", JSON.stringify({ limit: 15 }));
        if (qRes && Array.isArray(qRes.items)) rows = qRes.items;
      } catch (_) {
        try {
          var hRes = await b.safeBridgeJson("get_history", "", "", 15);
          if (Array.isArray(hRes)) rows = hRes.slice().reverse();
        } catch (_) {}
      }

      return rows.map(function (r) {
        var text = String(r.text || "").trim();
        return {
          id: "notif:" + r.id,
          kind: "notification",
          group: groupLabel,
          label: "[" + (r.source || "system") + "] " + text.slice(0, 72),
          keywords: "notification alert history 通知 " + (r.source || "") + " " + (r.level || "") + " " + text,
          run: async function (_it, bridgeObj) {
            if (text) {
              try { await bridgeObj.safeBridgeCall("copy_text", text); } catch (_) {}
            }
            return bridgeObj.safeBridgeCall("navigate_to_page", "notifications");
          },
        };
      });
    };
  }

  function createShell4ActionsProvider() {
    return function (ctx) {
      var tr = defaultTr(ctx);
      var groupLabel = tr("tools.palette_group_action", "Quick Actions");
      return [
        {
          id: "page:assistant",
          kind: "page",
          group: groupLabel,
          pageId: "assistant",
          label: tr("palette.page_prefix", "Go to: {name}", { name: tr("chat.nav_title", "AI Assistant") }),
          keywords: "assistant ai chat byok markdown ollama 對話 助手",
        },
        {
          id: "page:notes",
          kind: "page",
          group: groupLabel,
          pageId: "notes",
          label: tr("palette.page_prefix", "Go to: {name}", { name: tr("notes.nav_title", "Notes & Clipboard") }),
          keywords: "notes todos clipboard image 筆記 待辦 剪貼簿",
        },
        {
          id: "page:stats",
          kind: "page",
          group: groupLabel,
          pageId: "stats",
          label: tr("palette.page_prefix", "Go to: {name}", { name: tr("stats.nav_title", "Statistics") }),
          keywords: "stats charts analytics 7d pomodoro 統計 圖表",
        },
        {
          id: "action:floating_chat",
          kind: "action",
          group: groupLabel,
          label: tr("chat.btn_floating", "Pop-out Floating Chat"),
          keywords: "floating chat quick ai 懸浮對話",
          run: function (_it, bridgeObj) {
            return bridgeObj.safeBridgeCall("open_floating_chat");
          },
        },
        {
          id: "action:ring_phone",
          kind: "action",
          group: groupLabel,
          label: tr("tools.phone_ring", "Ring / Find My Phone"),
          keywords: "find my phone ring 找手機 響鈴",
          run: function (_it, bridgeObj) {
            return bridgeObj.safeBridgeCall("tools_find_my_phone", 30);
          },
        },
        {
          id: "action:capture_clipboard",
          kind: "action",
          group: groupLabel,
          label: tr("notes.clip_capture", "Capture System Clipboard"),
          keywords: "clipboard capture copy 剪貼簿",
          run: function (_it, bridgeObj) {
            return bridgeObj.safeBridgeCall("clipboard_capture_local");
          },
        },
      ];
    };
  }

  function groupPaletteItems(items, tr) {
    var tFn = typeof tr === "function" ? tr : function (_k, fb) { return fb || ""; };
    var groups = {};
    var order = [];
    (items || []).forEach(function (it) {
      if (!it) return;
      var g = it.group || tFn("palette.kind." + String(it.kind || "command"), String(it.kind || "command").toUpperCase());
      if (!Object.prototype.hasOwnProperty.call(groups, g)) {
        groups[g] = [];
        order.push(g);
      }
      groups[g].push(it);
    });
    return order.map(function (gName) {
      return { group: gName, items: groups[gName] };
    });
  }

  function installProviders(paletteApi) {
    if (!paletteApi || typeof paletteApi.registerProvider !== "function") return [];
    if (root) root.__psPaletteProvidersLoaded = true;
    if (paletteApi._shell4ProvidersInstalled) return [];
    paletteApi._shell4ProvidersInstalled = true;
    return [
      paletteApi.registerProvider(createShell4ActionsProvider()),
      paletteApi.registerProvider(createSettingsProvider()),
      paletteApi.registerProvider(createSkinsProvider()),
      paletteApi.registerProvider(createNotesTodosProvider()),
      paletteApi.registerProvider(createNotificationsProvider()),
    ];
  }

  function attachDomGrouping() {
    if (typeof document === "undefined" || typeof MutationObserver === "undefined") return null;
    var listEl = document.getElementById("palette-list");
    if (!listEl) return null;
    var decorating = false;
    var obs = new MutationObserver(function () {
      if (decorating) return;
      var items = listEl.querySelectorAll(".item");
      if (!items.length || listEl.querySelector(".palette-group-hdr")) return;
      decorating = true;
      try {
        var lastBadge = "";
        Array.prototype.forEach.call(items, function (rowEl) {
          var badge = rowEl.querySelector(".badge");
          var grp = badge ? badge.textContent : "";
          if (grp && grp !== lastBadge) {
            lastBadge = grp;
            var hdr = document.createElement("div");
            hdr.className = "palette-group-hdr";
            hdr.style.cssText = "padding:4px 10px 2px;font-size:10.5px;font-weight:700;opacity:0.65;text-transform:uppercase;letter-spacing:0.04em;";
            hdr.textContent = grp;
            listEl.insertBefore(hdr, rowEl);
          }
        });
      } finally {
        decorating = false;
      }
    });
    obs.observe(listEl, { childList: true });
    return obs;
  }

  return {
    createSettingsProvider: createSettingsProvider,
    createSkinsProvider: createSkinsProvider,
    createNotesTodosProvider: createNotesTodosProvider,
    createNotificationsProvider: createNotificationsProvider,
    createShell4ActionsProvider: createShell4ActionsProvider,
    groupPaletteItems: groupPaletteItems,
    installProviders: installProviders,
    attachDomGrouping: attachDomGrouping,
  };
});
