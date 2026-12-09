/* PhantomShade v0.8.0 — Bidirectional Notes, Todos & Clipboard History Page (#47, #48) */
(function (root, factory) {
  var pageDef = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = pageDef;
  }
  if (root && root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
    root.PhantomApp.registerPage("notes", pageDef);
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  var EMPTY_STATE_ART =
    '<svg viewBox="0 0 96 72" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    '<rect x="22" y="14" width="52" height="46" rx="8" opacity="0.55"/>' +
    '<path d="M32 28h32M32 38h24M32 48h16" opacity="0.8"/>' +
    '<circle cx="72" cy="18" r="7" fill="currentColor" stroke="none" opacity="0.18"/>' +
    '<path d="M72 14v8M68 18h8" opacity="0.9"/>' +
    "</svg>";

  function emptyStateHtml(title, desc, cta, action, compact) {
    return (
      '<div class="empty-state' + (compact ? " empty-state-compact" : "") + '">' +
      '  <div class="empty-state-art" aria-hidden="true">' + EMPTY_STATE_ART + "</div>" +
      "  <h4>" + esc(title) + "</h4>" +
      '  <p class="muted">' + esc(desc) + "</p>" +
      '  <button type="button" class="btn primary sm empty-state-cta" data-empty-action="' + esc(action) + '">' + esc(cta) + "</button>" +
      "</div>"
    );
  }

  function wireEmptyStateCtas(container, qs) {
    if (!container || typeof container.querySelectorAll !== "function" || typeof qs !== "function") return;
    container.querySelectorAll(".empty-state-cta").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var action = btn.getAttribute("data-empty-action") || "";
        var target = qs(
          action === "todo" ? "#todo-add-input" :
          action === "clip" ? "#clip-text-input" :
          "#note-add-input"
        );
        if (target) {
          target.scrollIntoView({ block: "nearest", behavior: "smooth" });
          target.focus();
        }
      });
    });
  }

  function reorderIdList(ids, draggedId, targetId) {
    var list = Array.isArray(ids) ? ids.slice() : [];
    var fromIdx = list.indexOf(draggedId);
    var toIdx = list.indexOf(targetId);
    if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx) return list;
    list.splice(fromIdx, 1);
    list.splice(toIdx, 0, draggedId);
    return list;
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("notes.page_title", "Cross-Device Notes, Todos & Clipboard")) + "</h1>" +
      '  <p class="page-subtitle">' + esc(t("notes.page_subtitle", "Bidirectional sync with offline SQLite queue, drag reorder, and clipboard history.")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <span id="notes-sync-badge" class="badge">—</span>' +
      '    <button id="notes-sync-btn" type="button" class="btn primary sm">' + esc(t("notes.btn_sync_now", "Sync Now")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div class="ctrl" style="margin-bottom:4px;">' +
      '  <button id="notes-tab-main" type="button" class="btn opt active">' + esc(t("notes.tab_notes", "Notes & Todos")) + "</button>" +
      '  <button id="notes-tab-clip" type="button" class="btn opt">' + esc(t("notes.tab_clipboard", "Clipboard & Images")) + "</button>" +
      "</div>" +
      '<div id="notes-stage-body">' +
      '  <div class="skeleton-wrap"><div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div></div>' +
      "</div>"
    );
  }

  function mountPage(rootEl, ctx) {
    var alive = true;
    var activeTab = "notes";
    var showCompleted = true;
    var editingNoteId = "";
    var notesList = [];
    var todosList = [];
    var clipItems = [];
    var clipMax = 30;
    var syncStatus = { connected: false, pendingQueue: 0, revision: 0 };
    var dragState = { kind: "", id: "" };
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var qs = function (sel) { return rootEl && typeof rootEl.querySelector === "function" ? rootEl.querySelector(sel) : null; };

    function updateSyncBadge() {
      var badge = qs("#notes-sync-badge");
      if (!badge) return;
      if (syncStatus.connected) {
        badge.className = "badge ok";
        badge.textContent = t("notes.sync_connected", "Phone Connected · Rev {rev}", { rev: syncStatus.revision || 0 });
      } else {
        badge.className = "badge " + (syncStatus.pendingQueue > 0 ? "warn" : "");
        badge.textContent = t("notes.sync_offline", "Offline Queue: {count} pending · Rev {rev}", {
          count: syncStatus.pendingQueue || 0,
          rev: syncStatus.revision || 0,
        });
      }
    }

    function wireDragList(container, selector, kind, currentIdsFn, onReorder) {
      if (!container || typeof container.querySelectorAll !== "function") return;
      container.querySelectorAll(selector).forEach(function (itemEl) {
        itemEl.setAttribute("draggable", "true");
        itemEl.addEventListener("dragstart", function (ev) {
          dragState.kind = kind;
          dragState.id = itemEl.getAttribute("data-id") || "";
          if (ev && ev.dataTransfer) {
            ev.dataTransfer.effectAllowed = "move";
            try { ev.dataTransfer.setData("text/plain", dragState.id); } catch (_) {}
          }
        });
        itemEl.addEventListener("dragover", function (ev) {
          if (dragState.kind === kind && ev && typeof ev.preventDefault === "function") {
            ev.preventDefault();
          }
        });
        itemEl.addEventListener("drop", async function (ev) {
          if (dragState.kind !== kind) return;
          if (ev && typeof ev.preventDefault === "function") ev.preventDefault();
          var targetId = itemEl.getAttribute("data-id") || "";
          if (!dragState.id || !targetId || dragState.id === targetId) return;
          var nextIds = reorderIdList(currentIdsFn(), dragState.id, targetId);
          dragState.kind = "";
          dragState.id = "";
          await onReorder(nextIds);
        });
      });
    }

    function renderNotesAndTodosTab() {
      var body = qs("#notes-stage-body");
      if (!body) return;

      var notesRows = "";
      if (!notesList.length) {
        notesRows = emptyStateHtml(
          t("notes.empty_notes_title", "Your first idea starts here"),
          t("notes.empty_notes", "No notes yet. Capture a thought and it will sync across your devices."),
          t("notes.empty_notes_cta", "Write a note"),
          "note",
          true
        );
      } else {
        notesRows = notesList.map(function (n) {
          var isEditing = editingNoteId === n.id;
          var bodyHtml = isEditing
            ? '<textarea class="note-edit-box" data-id="' + esc(n.id) + '" rows="2" style="width:100%;background:var(--surface);color:var(--text-primary);border:1px solid var(--border);border-radius:8px;padding:6px;">' + esc(n.content || "") + "</textarea>"
            : '<div style="white-space:pre-wrap;flex:1;">' + (n.pinned ? "📌 " : "") + esc(n.content || "") + "</div>";
          var actionsHtml = isEditing
            ? '<button type="button" class="btn sm primary note-save-btn" data-id="' + esc(n.id) + '">' + esc(t("notes.btn_save", "Save")) + "</button>"
            : '<button type="button" class="btn sm note-edit-btn" data-id="' + esc(n.id) + '">' + esc(t("notes.btn_edit", "Edit")) + "</button>";
          return (
            '<div class="device-row note-drag-item" data-id="' + esc(n.id) + '" style="cursor:grab;">' +
            '  <div class="ctrl" style="justify-content:space-between;">' +
            '    <span class="muted">☰ ' + new Date(n.updatedAt || 0).toLocaleString() + "</span>" +
            '    <div class="ctrl">' +
            '      <button type="button" class="btn sm note-pin-btn" data-id="' + esc(n.id) + '">' + esc(n.pinned ? t("notes.btn_unpin", "Unpin") : t("notes.btn_pin", "Pin")) + "</button>" +
                   actionsHtml +
            '      <button type="button" class="btn sm danger note-del-btn" data-id="' + esc(n.id) + '">' + esc(t("notes.btn_delete", "Delete")) + "</button>" +
            "    </div>" +
            "  </div>" +
               bodyHtml +
            "</div>"
          );
        }).join("");
      }

      var visibleTodos = showCompleted ? todosList : todosList.filter(function (td) { return !td.done; });
      var todoRows = "";
      if (!visibleTodos.length) {
        todoRows = emptyStateHtml(
          t("notes.empty_todos_title", "Nothing on your plate"),
          t("notes.empty_todos", "No todos yet. Add one to keep your focus on track."),
          t("notes.empty_todos_cta", "Add a todo"),
          "todo",
          true
        );
      } else {
        todoRows = visibleTodos.map(function (td) {
          var prioBadge = td.priority === 2
            ? '<span class="badge danger">' + esc(t("notes.todo_priority_2", "Urgent")) + "</span>"
            : td.priority === 1
              ? '<span class="badge warn">' + esc(t("notes.todo_priority_1", "High")) + "</span>"
              : "";
          var dueText = td.dueAt ? '<span class="muted mono">📅 ' + esc(new Date(td.dueAt).toLocaleDateString()) + "</span>" : "";
          return (
            '<div class="row todo-drag-item" data-id="' + esc(td.id) + '" style="cursor:grab;">' +
            '  <div class="ctrl grow">' +
            '    <span class="muted">☰</span>' +
            '    <input type="checkbox" class="todo-chk" data-id="' + esc(td.id) + '"' + (td.done ? " checked" : "") + " />" +
            '    <span style="' + (td.done ? "text-decoration:line-through;opacity:0.65;" : "") + '">' + esc(td.title || "") + "</span>" +
                 prioBadge + dueText +
            "  </div>" +
            '  <button type="button" class="btn sm danger todo-del-btn" data-id="' + esc(td.id) + '">' + esc(t("notes.btn_delete", "Delete")) + "</button>" +
            "</div>"
          );
        }).join("");
      }

      body.innerHTML =
        '<div class="grid-2">' +
        '  <div class="card">' +
        '    <div class="card-head"><h3>' + esc(t("notes.sec_notes", "Quick Notes")) + '</h3><span class="muted">' + esc(t("notes.drag_hint", "Drag items to reorder")) + "</span></div>" +
        '    <div class="ctrl"><input id="note-add-input" type="text" style="flex:1;" placeholder="' + esc(t("notes.note_placeholder", "Write a quick note…")) + '" /><button id="note-add-btn" type="button" class="btn primary">' + esc(t("notes.btn_add_note", "Add Note")) + "</button></div>" +
        '    <div id="notes-list-box" style="display:flex;flex-direction:column;gap:8px;">' + notesRows + "</div>" +
        "  </div>" +
        '  <div class="card">' +
        '    <div class="card-head"><h3>' + esc(t("notes.sec_todos", "Todos")) + '</h3><label class="ctrl muted" style="font-size:12px;"><input id="todo-show-done" type="checkbox"' + (showCompleted ? " checked" : "") + " />" + esc(t("notes.show_completed", "Show Completed")) + "</label></div>" +
        '    <div class="ctrl">' +
        '      <input id="todo-add-input" type="text" style="flex:1;min-width:140px;" placeholder="' + esc(t("notes.todo_placeholder", "Add a todo item…")) + '" />' +
        '      <select id="todo-prio-sel">' +
        '        <option value="0">' + esc(t("notes.todo_priority_0", "Normal")) + "</option>" +
        '        <option value="1">' + esc(t("notes.todo_priority_1", "High")) + "</option>" +
        '        <option value="2">' + esc(t("notes.todo_priority_2", "Urgent")) + "</option>" +
        "      </select>" +
        '      <button id="todo-add-btn" type="button" class="btn primary">' + esc(t("notes.btn_add_todo", "Add Todo")) + "</button>" +
        "    </div>" +
        '    <div id="todos-list-box">' + todoRows + "</div>" +
        "  </div>" +
        "</div>";

      wireEmptyStateCtas(body, qs);

      // Wire note actions
      if (qs("#note-add-btn")) qs("#note-add-btn").addEventListener("click", async function () {
        var inp = qs("#note-add-input");
        var txt = inp ? inp.value.trim() : "";
        if (!txt) return;
        await ctx.safeJson("notes_upsert", JSON.stringify({ content: txt }));
        if (inp) inp.value = "";
        await loadAll();
      });
      if (rootEl && typeof rootEl.querySelectorAll === "function") {
        rootEl.querySelectorAll(".note-pin-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeJson("notes_toggle_pin", btn.getAttribute("data-id") || "");
            await loadAll();
          });
        });
        rootEl.querySelectorAll(".note-edit-btn").forEach(function (btn) {
          btn.addEventListener("click", function () {
            editingNoteId = btn.getAttribute("data-id") || "";
            renderNotesAndTodosTab();
          });
        });
        rootEl.querySelectorAll(".note-save-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            var id = btn.getAttribute("data-id") || "";
            var box = qs('.note-edit-box[data-id="' + id + '"]');
            var content = box ? box.value.trim() : "";
            if (!content) return;
            editingNoteId = "";
            await ctx.safeJson("notes_upsert", JSON.stringify({ id: id, content: content }));
            await loadAll();
          });
        });
        rootEl.querySelectorAll(".note-del-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeJson("notes_delete", btn.getAttribute("data-id") || "");
            await loadAll();
          });
        });
        rootEl.querySelectorAll(".todo-chk").forEach(function (chk) {
          chk.addEventListener("change", async function () {
            await ctx.safeJson("todos_toggle", chk.getAttribute("data-id") || "", Boolean(chk.checked));
            await loadAll();
          });
        });
        rootEl.querySelectorAll(".todo-del-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeJson("todos_delete", btn.getAttribute("data-id") || "");
            await loadAll();
          });
        });
      }
      if (qs("#todo-show-done")) qs("#todo-show-done").addEventListener("change", function () {
        showCompleted = Boolean(qs("#todo-show-done").checked);
        renderNotesAndTodosTab();
      });
      if (qs("#todo-add-btn")) qs("#todo-add-btn").addEventListener("click", async function () {
        var inp = qs("#todo-add-input");
        var title = inp ? inp.value.trim() : "";
        if (!title) return;
        var prio = qs("#todo-prio-sel") ? parseInt(qs("#todo-prio-sel").value, 10) : 0;
        await ctx.safeJson("todos_upsert", JSON.stringify({ title: title, priority: prio }));
        if (inp) inp.value = "";
        await loadAll();
      });

      wireDragList(
        qs("#notes-list-box"),
        ".note-drag-item",
        "note",
        function () { return notesList.map(function (n) { return n.id; }); },
        async function (nextIds) {
          await ctx.safeJson("notes_reorder", JSON.stringify(nextIds));
          await loadAll();
        }
      );
      wireDragList(
        qs("#todos-list-box"),
        ".todo-drag-item",
        "todo",
        function () { return todosList.map(function (td) { return td.id; }); },
        async function (nextIds) {
          await ctx.safeJson("todos_reorder", JSON.stringify(nextIds));
          await loadAll();
        }
      );
    }

    function renderClipboardTab() {
      var body = qs("#notes-stage-body");
      if (!body) return;

      var listHtml = "";
      if (!clipItems.length) {
        listHtml = emptyStateHtml(
          t("notes.clip_empty_title", "Clipboard is clear"),
          t("notes.clip_empty", "Clipboard history is empty. Copy something or add text to sync it with your phone."),
          t("notes.clip_empty_cta", "Add text now"),
          "clip"
        );
      } else {
        listHtml = clipItems.map(function (it) {
          var isImg = it.kind === "image";
          var previewHtml = isImg && (it.thumbDataUri || it.dataUri)
            ? '<div class="ctrl"><img src="' + esc(it.thumbDataUri || it.dataUri) + '" alt="thumb" style="max-width:96px;max-height:72px;border-radius:6px;border:1px solid var(--border);" /><div><div>' + esc(it.text || "Image") + '</div><div class="muted">' + esc(t("notes.clip_image_temp", "Cleared on exit")) + "</div></div></div>"
            : '<div style="white-space:pre-wrap;word-break:break-word;">' + esc(it.text || "") + "</div>";
          var otpBadge = it.isOtp ? '<span class="badge warn">' + esc(t("notes.clip_otp_badge", "OTP Protected")) + "</span>" : "";
          return (
            '<div class="device-row">' +
            '  <div class="card-head">' +
            '    <div class="ctrl"><span class="badge">' + esc(it.src || "desktop") + "</span>" + otpBadge + '<span class="muted mono">' + new Date(it.ts || 0).toLocaleTimeString() + "</span></div>" +
            '    <div class="ctrl">' +
            (isImg ? "" : '<button type="button" class="btn sm clip-copy-btn" data-id="' + esc(it.id) + '">' + esc(t("notes.clip_copy", "Copy")) + "</button>") +
            '      <button type="button" class="btn sm primary clip-push-btn" data-id="' + esc(it.id) + '">' + esc(t("notes.clip_push", "Push to Phone")) + "</button>" +
            '      <button type="button" class="btn sm danger clip-del-btn" data-id="' + esc(it.id) + '">' + esc(t("notes.btn_delete", "Delete")) + "</button>" +
            "    </div>" +
            "  </div>" +
               previewHtml +
            "</div>"
          );
        }).join("");
      }

      body.innerHTML =
        '<div class="card">' +
        '  <div class="card-head">' +
        '    <h3>' + esc(t("notes.clip_title", "Cross-Device Clipboard History")) + "</h3>" +
        '    <div class="ctrl">' +
        '      <label class="muted" for="clip-max-input">' + esc(t("notes.clip_max_label", "Max Entries")) + "</label>" +
        '      <input id="clip-max-input" type="number" min="10" max="500" value="' + esc(clipMax) + '" style="width:76px;" />' +
        '      <button id="clip-max-btn" type="button" class="btn sm">' + esc(t("notes.clip_apply_max", "Apply Cap")) + "</button>" +
        '      <button id="clip-cap-btn" type="button" class="btn sm">' + esc(t("notes.clip_capture", "Capture System Clipboard")) + "</button>" +
        '      <button id="clip-img-btn" type="button" class="btn sm">' + esc(t("notes.clip_attach_image", "Attach Image")) + "</button>" +
        '      <input id="clip-img-file" type="file" accept="image/*" class="hidden" />' +
        '      <button id="clip-clear-btn" type="button" class="btn sm danger">' + esc(t("notes.clip_clear", "Clear History")) + "</button>" +
        "    </div>" +
        "  </div>" +
        '  <div class="ctrl"><input id="clip-text-input" type="text" style="flex:1;" placeholder="' + esc(t("notes.clip_add_placeholder", "Paste or type text…")) + '" /><button id="clip-add-btn" type="button" class="btn primary">' + esc(t("notes.clip_add_btn", "Add Text")) + "</button></div>" +
        '  <div style="display:flex;flex-direction:column;gap:8px;">' + listHtml + "</div>" +
        "</div>";

      wireEmptyStateCtas(body, qs);

      if (qs("#clip-max-btn")) qs("#clip-max-btn").addEventListener("click", async function () {
        var val = parseInt(qs("#clip-max-input") ? qs("#clip-max-input").value : 30, 10);
        await ctx.safeJson("clipboard_set_max", val || 30);
        await loadAll();
      });
      if (qs("#clip-cap-btn")) qs("#clip-cap-btn").addEventListener("click", async function () {
        var res = await ctx.safeJson("clipboard_capture_local");
        if (res && !res.ok && res.error) ctx.toast(res.error, "info");
        await loadAll();
      });
      if (qs("#clip-add-btn")) qs("#clip-add-btn").addEventListener("click", async function () {
        var inp = qs("#clip-text-input");
        var txt = inp ? inp.value : "";
        if (!txt || !txt.trim()) return;
        await ctx.safeJson("clipboard_add_text", txt);
        if (inp) inp.value = "";
        await loadAll();
      });
      if (qs("#clip-clear-btn")) qs("#clip-clear-btn").addEventListener("click", async function () {
        await ctx.safeJson("clipboard_clear_history");
        await loadAll();
      });
      if (qs("#clip-img-btn")) qs("#clip-img-btn").addEventListener("click", async function () {
        var res = await ctx.safeJson("clipboard_pick_image");
        if (res && res.ok) {
          await loadAll();
        } else if (res && res.error && qs("#clip-img-file") && typeof qs("#clip-img-file").click === "function") {
          qs("#clip-img-file").click();
        }
      });
      if (qs("#clip-img-file")) qs("#clip-img-file").addEventListener("change", function (ev) {
        var file = ev && ev.target && ev.target.files && ev.target.files[0];
        if (!file || typeof FileReader === "undefined") return;
        var reader = new FileReader();
        reader.onload = async function () {
          await ctx.safeJson("clipboard_add_image", String(reader.result || ""), file.name || "Image");
          await loadAll();
        };
        reader.readAsDataURL(file);
      });

      if (rootEl && typeof rootEl.querySelectorAll === "function") {
        rootEl.querySelectorAll(".clip-copy-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeJson("clipboard_copy_item", btn.getAttribute("data-id") || "");
            ctx.toast(t("common.copied", "Copied"), "success");
          });
        });
        rootEl.querySelectorAll(".clip-push-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            var id = btn.getAttribute("data-id") || "";
            var res = await ctx.safeJson("clipboard_push_item", id, false);
            if (res && res.blockedByOtpGuard) {
              var forceOk = typeof window !== "undefined" && typeof window.confirm === "function"
                ? window.confirm(t("notes.clip_otp_confirm", "This entry looks like an OTP code. Push anyway?"))
                : false;
              if (forceOk) {
                res = await ctx.safeJson("clipboard_push_item", id, true);
              }
            }
            if (res && res.ok) ctx.toast(t("common.success", "Done"), "success");
            else if (res && res.error) ctx.toast(res.error, "error");
          });
        });
        rootEl.querySelectorAll(".clip-del-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            await ctx.safeJson("clipboard_delete_item", btn.getAttribute("data-id") || "");
            await loadAll();
          });
        });
      }
    }

    function renderActiveTab() {
      if (activeTab === "clipboard") renderClipboardTab();
      else renderNotesAndTodosTab();
    }

    async function loadAll() {
      var body = qs("#notes-stage-body");
      try {
        var results = await Promise.all([
          ctx.safeJson("notes_list_all"),
          ctx.safeJson("todos_list_all"),
          ctx.safeJson("notes_get_sync_status"),
          ctx.safeJson("clipboard_get_history"),
        ]);
        if (!alive) return;
        notesList = (results[0] && results[0].notes) || [];
        todosList = (results[1] && results[1].todos) || [];
        syncStatus = results[2] || syncStatus;
        clipItems = (results[3] && results[3].items) || [];
        clipMax = (results[3] && results[3].maxItems) || 30;
        updateSyncBadge();
        renderActiveTab();
      } catch (err) {
        if (!alive) return;
        if (ctx.renderError && body) ctx.renderError(body, err.message || String(err), loadAll);
      }
    }

    if (qs("#notes-tab-main")) qs("#notes-tab-main").addEventListener("click", function () {
      activeTab = "notes";
      if (qs("#notes-tab-main").classList) qs("#notes-tab-main").classList.add("active");
      if (qs("#notes-tab-clip") && qs("#notes-tab-clip").classList) qs("#notes-tab-clip").classList.remove("active");
      renderActiveTab();
    });
    if (qs("#notes-tab-clip")) qs("#notes-tab-clip").addEventListener("click", function () {
      activeTab = "clipboard";
      if (qs("#notes-tab-clip").classList) qs("#notes-tab-clip").classList.add("active");
      if (qs("#notes-tab-main") && qs("#notes-tab-main").classList) qs("#notes-tab-main").classList.remove("active");
      renderActiveTab();
    });
    if (qs("#notes-sync-btn")) qs("#notes-sync-btn").addEventListener("click", async function () {
      var res = await ctx.safeJson("notes_sync_now");
      if (alive) {
        ctx.toast((res && res.ok) ? t("common.success", "Done") : t("notes.sync_offline", "Queued offline"), "info");
        await loadAll();
      }
    });

    loadAll();

    return function unmount() {
      alive = false;
    };
  }

  return {
    id: "notes",
    order: 35,
    icon: "📝",
    titleKey: "notes.nav_title",
    title: "Notes & Clipboard",
    reorderIdList: reorderIdList,
    render: renderPage,
    mount: mountPage,
  };
});
