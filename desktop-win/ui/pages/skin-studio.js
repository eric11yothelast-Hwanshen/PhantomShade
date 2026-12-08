/* PhantomShade v0.8.0 — Pet & Skin Studio Page (#04, #89, #90, #96) */
(function (root, factory) {
  var pageDef = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = pageDef;
  }
  if (root && root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
    root.PhantomApp.registerPage("pet-skins", pageDef);
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatMmSs(sec) {
    var s = Math.max(0, parseInt(sec || 0, 10) || 0);
    var m = Math.floor(s / 60);
    var r = s % 60;
    return String(m).padStart(2, "0") + ":" + String(r).padStart(2, "0");
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + esc(t("studio.skin.title", "Pet & Skin Studio")) + "</h1>" +
      '  <p class="page-subtitle">' + esc(t("studio.skin.subtitle", "")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <button id="skin-btn-import-zip" type="button" class="btn primary">' + esc(t("studio.skin.import_zip", "Import .zip")) + "</button>" +
      '    <button id="skin-btn-import-dir" type="button" class="btn">' + esc(t("studio.skin.import_folder", "Import Folder")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div id="skin-error-slot"></div>' +
      // Installed skins card
      '<section class="card">' +
      '  <div class="card-head">' +
      '    <h3>' + esc(t("studio.skin.installed", "Installed Skin Packs")) + "</h3>" +
      '    <button id="skin-btn-refresh" type="button" class="btn sm">' + esc(t("common.refresh", "Refresh")) + "</button>" +
      "  </div>" +
      '  <div id="skin-grid" class="skin-grid">' +
      '    <div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div></div>' +
      '    <div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div></div>' +
      "  </div>" +
      "</section>" +
      // Appearance & Sound
      '<div class="grid-2">' +
      '  <section class="card">' +
      '    <h3>' + esc(t("studio.skin.appearance", "Appearance & Click-Through")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="skin-scale">' + esc(t("studio.skin.pet_scale", "Pet scale (50%–250%)")) + '</label></div>' +
      '      <div class="ctrl"><input id="skin-scale" type="range" min="0.5" max="2.5" step="0.05" value="1" /><span id="skin-scale-val" class="mono">100%</span></div></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-flip">' + esc(t("studio.skin.flip_h", "Flip horizontal")) + '</label></div>' +
      '      <input id="skin-flip" type="checkbox" /></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-idle-op">' + esc(t("studio.skin.idle_op", "Idle opacity")) + '</label></div>' +
      '      <div class="ctrl"><input id="skin-idle-op" type="range" min="0.2" max="1" step="0.05" value="1" /><span id="skin-idle-op-val" class="mono">1.00</span></div></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-hover-op">' + esc(t("studio.skin.hover_op", "Hover opacity")) + '</label></div>' +
      '      <div class="ctrl"><input id="skin-hover-op" type="range" min="0.3" max="1" step="0.05" value="1" /><span id="skin-hover-op-val" class="mono">1.00</span></div></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-glow">' + esc(t("studio.skin.glow_color", "Glow color")) + '</label></div>' +
      '      <div class="ctrl"><input id="skin-glow" type="color" value="#a78bfa" />' +
      '      <button id="skin-glow-auto" type="button" class="btn sm">' + esc(t("studio.skin.glow_auto", "Auto")) + "</button></div></div>" +
      '    <div class="row"><div class="row-label"><label for="skin-ct">' + esc(t("studio.skin.click_through", "Click-through mode")) + '</label></div>' +
      '      <input id="skin-ct" type="checkbox" /></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-ct-mod">' + esc(t("studio.skin.unlock_mod", "Unlock modifier key")) + '</label></div>' +
      '      <select id="skin-ct-mod"><option value="Alt">Alt</option><option value="Ctrl">Ctrl</option><option value="Shift">Shift</option></select></div>' +
      "  </section>" +
      // Behaviors & Sound & Pomodoro
      '  <section class="card">' +
      '    <h3>' + esc(t("studio.skin.behaviors", "Behaviors & Physics")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="skin-walk">' + esc(t("studio.skin.walk", "Autonomous taskbar patrol")) + '</label></div>' +
      '      <input id="skin-walk" type="checkbox" /></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-sit">' + esc(t("studio.skin.sit", "Sit on foreground window")) + '</label></div>' +
      '      <input id="skin-sit" type="checkbox" /></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-drop">' + esc(t("studio.skin.drop_mode", "After drag release")) + '</label></div>' +
      '      <select id="skin-drop">' +
      '        <option value="stay">' + esc(t("studio.skin.drop_stay", "Stay in place")) + "</option>" +
      '        <option value="edge">' + esc(t("studio.skin.drop_edge", "Snap to nearest edge")) + "</option>" +
      '        <option value="gravity">' + esc(t("studio.skin.drop_gravity", "Gravity fall + bounce")) + "</option>" +
      "      </select></div>" +
      '    <div class="row"><div class="row-label"><label for="skin-sleep">' + esc(t("studio.skin.sleep_min", "Idle sleep (min, 0=off)")) + '</label></div>' +
      '      <input id="skin-sleep" type="number" min="0" max="120" value="5" style="width:90px" /></div>' +
      '    <h3 style="margin-top:8px">' + esc(t("studio.skin.sound_pack", "Sound Pack")) + "</h3>" +
      '    <div class="row"><div class="row-label"><label for="skin-muted">' + esc(t("studio.skin.mute_sounds", "Mute all pet sounds")) + '</label></div>' +
      '      <input id="skin-muted" type="checkbox" /></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-snd-vol">' + esc(t("studio.skin.volume", "Volume")) + '</label></div>' +
      '      <div class="ctrl"><input id="skin-snd-vol" type="range" min="0" max="1" step="0.05" value="0.7" /><span id="skin-snd-vol-val" class="mono">70%</span></div></div>' +
      '    <div class="row"><div class="row-label"><label for="skin-sync-phone">' + esc(t("studio.skin.sync_android", "Sync skin name to Android")) + '</label></div>' +
      '      <input id="skin-sync-phone" type="checkbox" /></div>' +
      "  </section>" +
      "</div>" +
      // Pomodoro section
      '<section class="card">' +
      '  <div class="card-head">' +
      '    <h3>' + esc(t("studio.skin.pomo", "Pomodoro Companion")) + "</h3>" +
      '    <span id="skin-pomo-status" class="badge">' + esc(t("studio.skin.pomo_status", "Status: {phase}", { phase: "idle" })) + "</span>" +
      "  </div>" +
      '  <div class="ctrl">' +
      '    <label class="ctrl"><input id="skin-pomo-en" type="checkbox" /><span>' + esc(t("studio.skin.pomo_enable", "Enable Pomodoro reminders")) + "</span></label>" +
      '    <label class="ctrl"><span>' + esc(t("studio.skin.focus_min", "Focus minutes")) + '</span><input id="skin-pomo-focus" type="number" min="5" max="120" value="25" style="width:76px" /></label>' +
      '    <label class="ctrl"><span>' + esc(t("studio.skin.break_min", "Break minutes")) + '</span><input id="skin-pomo-break" type="number" min="1" max="60" value="5" style="width:76px" /></label>' +
      '    <button id="skin-pomo-start" type="button" class="btn primary sm">' + esc(t("studio.skin.pomo_start", "Start")) + "</button>" +
      '    <button id="skin-pomo-skip" type="button" class="btn sm">' + esc(t("studio.skin.pomo_skip", "Skip")) + "</button>" +
      '    <button id="skin-pomo-reset" type="button" class="btn sm">' + esc(t("studio.skin.pomo_reset", "Reset")) + "</button>" +
      "  </div>" +
      "</section>"
    );
  }

  function mountPage(rootEl, ctx) {
    if (!rootEl || !ctx) return function () {};
    var alive = true;
    var t = ctx.t || function (_k, fb) { return fb || ""; };
    function qs(sel) { return rootEl.querySelector(sel); }

    async function patchAppearance(patch) {
      if (!ctx.safeJson) return;
      var res = await ctx.safeJson("set_appearance", JSON.stringify(patch));
      if (res && res.error) {
        ctx.toast(res.error, "error");
      } else if (ctx.refreshState) {
        await ctx.refreshState();
      }
    }

    async function loadSkins() {
      var grid = qs("#skin-grid");
      var errSlot = qs("#skin-error-slot");
      if (!grid || !ctx.safeJson) return;
      try {
        var skins = await ctx.safeJson("list_skins");
        if (!alive) return;
        if (errSlot) errSlot.innerHTML = "";
        grid.innerHTML = "";
        if (!skins || !skins.length) {
          grid.innerHTML = '<div class="muted">' + esc(t("studio.skin.none", "No skin packs found.")) + "</div>";
          return;
        }
        skins.forEach(function (s) {
          var card = document.createElement("div");
          card.className = "skin-card" + (s.active ? " active" : "");

          var prev = document.createElement("div");
          prev.className = "skin-preview";
          if (s.previewUrl) {
            var img = document.createElement("img");
            img.src = s.previewUrl;
            img.alt = s.name || s.id || "";
            prev.appendChild(img);
          } else {
            prev.textContent = s.hasLive2d ? "🧸" : "👻";
          }

          var nameEl = document.createElement("strong");
          nameEl.textContent = s.name || s.id;
          var metaEl = document.createElement("div");
          metaEl.className = "muted";
          metaEl.textContent = (s.author || "PhantomShade") + " · v" + (s.version || "1.0");

          var btns = document.createElement("div");
          btns.className = "skin-btns";

          var applyBtn = document.createElement("button");
          applyBtn.type = "button";
          applyBtn.className = "btn sm " + (s.active ? "primary" : "");
          applyBtn.textContent = s.active ? t("studio.skin.active", "Active") : t("studio.skin.apply", "Apply");
          applyBtn.disabled = Boolean(s.active);
          applyBtn.addEventListener("click", async function () {
            await ctx.safeJson("set_active_skin", s.id);
            if (ctx.refreshState) await ctx.refreshState();
            if (alive) await loadSkins();
          });
          btns.appendChild(applyBtn);

          if (!s.builtin) {
            var delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "btn sm danger";
            delBtn.textContent = t("studio.skin.delete", "Delete");
            delBtn.addEventListener("click", async function () {
              await ctx.safeJson("delete_skin", s.id);
              if (ctx.refreshState) await ctx.refreshState();
              if (alive) await loadSkins();
            });
            btns.appendChild(delBtn);
          }

          card.append(prev, nameEl, metaEl, btns);
          grid.appendChild(card);
        });
      } catch (err) {
        if (!alive) return;
        if (errSlot && ctx.renderError) {
          ctx.renderError(errSlot, err.message || String(err), loadAll);
        }
      }
    }

    async function loadAppearance() {
      if (!ctx.safeJson) return;
      var a = await ctx.safeJson("get_appearance");
      if (!alive || !a) return;
      var scaleEl = qs("#skin-scale");
      var scaleVal = qs("#skin-scale-val");
      if (scaleEl) scaleEl.value = a.scale != null ? a.scale : 1.0;
      if (scaleVal) scaleVal.textContent = Math.round((a.scale != null ? a.scale : 1.0) * 100) + "%";
      if (qs("#skin-flip")) qs("#skin-flip").checked = Boolean(a.flipH);
      if (qs("#skin-idle-op")) {
        qs("#skin-idle-op").value = a.idleOpacity != null ? a.idleOpacity : 1.0;
        if (qs("#skin-idle-op-val")) qs("#skin-idle-op-val").textContent = Number(qs("#skin-idle-op").value).toFixed(2);
      }
      if (qs("#skin-hover-op")) {
        qs("#skin-hover-op").value = a.hoverOpacity != null ? a.hoverOpacity : 1.0;
        if (qs("#skin-hover-op-val")) qs("#skin-hover-op-val").textContent = Number(qs("#skin-hover-op").value).toFixed(2);
      }
      if (qs("#skin-glow") && a.glowColor) qs("#skin-glow").value = a.glowColor;
      if (qs("#skin-ct")) qs("#skin-ct").checked = Boolean(a.clickThrough);
      if (qs("#skin-ct-mod") && a.clickThroughModifier) qs("#skin-ct-mod").value = a.clickThroughModifier;
      if (qs("#skin-walk")) qs("#skin-walk").checked = Boolean(a.walkEnabled);
      if (qs("#skin-sit")) qs("#skin-sit").checked = Boolean(a.sitEnabled);
      if (qs("#skin-drop") && a.dropMode) qs("#skin-drop").value = a.dropMode;
      if (qs("#skin-sleep") && a.idleSleepMin != null) qs("#skin-sleep").value = a.idleSleepMin;
      if (qs("#skin-muted")) qs("#skin-muted").checked = Boolean(a.soundMuted);
      if (qs("#skin-snd-vol")) {
        var v = a.soundVolume != null ? a.soundVolume : 0.7;
        qs("#skin-snd-vol").value = v;
        if (qs("#skin-snd-vol-val")) qs("#skin-snd-vol-val").textContent = Math.round(v * 100) + "%";
      }
      if (qs("#skin-sync-phone")) qs("#skin-sync-phone").checked = Boolean(a.syncToPhone);
      if (qs("#skin-pomo-en")) qs("#skin-pomo-en").checked = Boolean(a.pomodoroEnabled);
      if (qs("#skin-pomo-focus") && a.focusMin != null) qs("#skin-pomo-focus").value = a.focusMin;
      if (qs("#skin-pomo-break") && a.breakMin != null) qs("#skin-pomo-break").value = a.breakMin;
    }

    async function refreshPomodoro() {
      if (!ctx.safeJson) return;
      try {
        var ps = await ctx.safeJson("get_pomodoro_state");
        if (!alive || !ps) return;
        var labelEl = qs("#skin-pomo-status");
        if (labelEl) {
          var phaseTxt = (ps.phase || "idle") + (ps.remainingSec ? " (" + formatMmSs(ps.remainingSec) + ")" : "");
          labelEl.textContent = t("studio.skin.pomo_status", "Status: {phase}", { phase: phaseTxt });
        }
      } catch (_) {}
    }

    async function loadAll() {
      await loadSkins();
      await loadAppearance().catch(function (err) {
        var errSlot = qs("#skin-error-slot");
        if (errSlot && ctx.renderError) ctx.renderError(errSlot, err.message || String(err), loadAll);
      });
      await refreshPomodoro();
    }

    // Bind controls
    var btnZip = qs("#skin-btn-import-zip");
    if (btnZip) btnZip.addEventListener("click", async function () {
      var res = await ctx.safeJson("import_skin_dialog", "zip");
      if (res && res.ok) await loadSkins();
      else if (res && res.error) ctx.toast(res.error, "error");
    });

    var btnDir = qs("#skin-btn-import-dir");
    if (btnDir) btnDir.addEventListener("click", async function () {
      var res = await ctx.safeJson("import_skin_dialog", "folder");
      if (res && res.ok) await loadSkins();
      else if (res && res.error) ctx.toast(res.error, "error");
    });

    var btnRefresh = qs("#skin-btn-refresh");
    if (btnRefresh) btnRefresh.addEventListener("click", loadAll);

    var scaleInp = qs("#skin-scale");
    if (scaleInp) {
      scaleInp.addEventListener("input", function () {
        if (qs("#skin-scale-val")) qs("#skin-scale-val").textContent = Math.round(Number(scaleInp.value) * 100) + "%";
      });
      scaleInp.addEventListener("change", function () { patchAppearance({ scale: Number(scaleInp.value) }); });
    }

    var idleOp = qs("#skin-idle-op");
    if (idleOp) {
      idleOp.addEventListener("input", function () { if (qs("#skin-idle-op-val")) qs("#skin-idle-op-val").textContent = Number(idleOp.value).toFixed(2); });
      idleOp.addEventListener("change", function () { patchAppearance({ idleOpacity: Number(idleOp.value) }); });
    }

    var hoverOp = qs("#skin-hover-op");
    if (hoverOp) {
      hoverOp.addEventListener("input", function () { if (qs("#skin-hover-op-val")) qs("#skin-hover-op-val").textContent = Number(hoverOp.value).toFixed(2); });
      hoverOp.addEventListener("change", function () { patchAppearance({ hoverOpacity: Number(hoverOp.value) }); });
    }

    var glowInp = qs("#skin-glow");
    if (glowInp) glowInp.addEventListener("change", function () { patchAppearance({ glowColor: glowInp.value }); });
    var glowAuto = qs("#skin-glow-auto");
    if (glowAuto) glowAuto.addEventListener("click", function () { patchAppearance({ glowColor: "" }); });

    var checkMap = [
      ["#skin-flip", "flipH"],
      ["#skin-ct", "clickThrough"],
      ["#skin-walk", "walkEnabled"],
      ["#skin-sit", "sitEnabled"],
      ["#skin-muted", "soundMuted"],
      ["#skin-sync-phone", "syncToPhone"],
      ["#skin-pomo-en", "pomodoroEnabled"],
    ];
    checkMap.forEach(function (pair) {
      var el = qs(pair[0]);
      if (el) el.addEventListener("change", function () {
        var p = {};
        p[pair[1]] = Boolean(el.checked);
        patchAppearance(p);
      });
    });

    var modSel = qs("#skin-ct-mod");
    if (modSel) modSel.addEventListener("change", function () { patchAppearance({ clickThroughModifier: modSel.value }); });
    var dropSel = qs("#skin-drop");
    if (dropSel) dropSel.addEventListener("change", function () { patchAppearance({ dropMode: dropSel.value }); });
    var sleepInp = qs("#skin-sleep");
    if (sleepInp) sleepInp.addEventListener("change", function () { patchAppearance({ idleSleepMin: Number(sleepInp.value) }); });

    var volInp = qs("#skin-snd-vol");
    if (volInp) {
      volInp.addEventListener("input", function () { if (qs("#skin-snd-vol-val")) qs("#skin-snd-vol-val").textContent = Math.round(Number(volInp.value) * 100) + "%"; });
      volInp.addEventListener("change", function () { patchAppearance({ soundVolume: Number(volInp.value) }); });
    }

    var focusInp = qs("#skin-pomo-focus");
    if (focusInp) focusInp.addEventListener("change", function () { patchAppearance({ focusMin: Number(focusInp.value) }); });
    var breakInp = qs("#skin-pomo-break");
    if (breakInp) breakInp.addEventListener("change", function () { patchAppearance({ breakMin: Number(breakInp.value) }); });

    [["#skin-pomo-start", "start"], ["#skin-pomo-skip", "skip"], ["#skin-pomo-reset", "reset"]].forEach(function (pair) {
      var el = qs(pair[0]);
      if (el) el.addEventListener("click", async function () {
        await ctx.safeJson("pomodoro_action", pair[1]);
        if (alive) await refreshPomodoro();
      });
    });

    loadAll();
    var pomoTimer = setInterval(refreshPomodoro, 5000);

    return function unmount() {
      alive = false;
      clearInterval(pomoTimer);
    };
  }

  return {
    id: "pet-skins",
    order: 20,
    icon: "🐾",
    titleKey: "nav.pet_skins",
    title: "Pet & Skins",
    render: renderPage,
    mount: mountPage,
  };
});
