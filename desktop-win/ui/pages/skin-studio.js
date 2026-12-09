/* PhantomShade v0.8.0 — Skin Studio & Character Ecosystem Workbench (Shell 3: #31–#44) */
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

  var ALL_STATES = [
    "idle",
    "thinking",
    "coding",
    "building",
    "listening",
    "processing",
    "error",
    "done",
    "sleeping",
    "dragging",
    "petting",
  ];

  var REACTION_EVENTS = ["PreToolUse", "Building", "Error", "Success"];
  var PERSONA_CATEGORIES = ["morning", "coding", "error", "idle", "petting", "shake"];

  function esc(v) {
    return String(v == null ? "" : v)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function formatMmSs(sec) {
    var s = Math.max(0, Math.floor(Number(sec) || 0));
    var m = Math.floor(s / 60);
    var r = s % 60;
    return String(m).padStart(2, "0") + ":" + String(r).padStart(2, "0");
  }

  function getPreviewApi() {
    if (root && root.PhantomPetPreview) return root.PhantomPetPreview;
    if (typeof require === "function") {
      try {
        return require("./pet-preview.js");
      } catch (_) {}
    }
    return null;
  }

  function ensurePreviewScriptLoaded(onLoaded) {
    if (getPreviewApi()) {
      if (typeof onLoaded === "function") onLoaded(getPreviewApi());
      return;
    }
    if (typeof document === "undefined" || !document.head || typeof document.head.appendChild !== "function") {
      return;
    }
    var existing = typeof document.getElementById === "function"
      ? document.getElementById("ps-pet-preview-script")
      : null;
    if (existing) {
      existing.addEventListener("load", function () {
        if (typeof onLoaded === "function") onLoaded(getPreviewApi());
      });
      return;
    }
    var sc = document.createElement("script");
    sc.id = "ps-pet-preview-script";
    sc.src = "pages/pet-preview.js";
    sc.onload = function () {
      if (typeof onLoaded === "function") onLoaded(getPreviewApi());
    };
    document.head.appendChild(sc);
  }

  function injectStudioStyles() {
    if (typeof document === "undefined" || !document.head || typeof document.head.appendChild !== "function") {
      return;
    }
    if (typeof document.getElementById === "function" && document.getElementById("phantom-skin-studio-style")) {
      return;
    }
    var st = document.createElement("style");
    st.id = "phantom-skin-studio-style";
    st.textContent = [
      ".ps-studio-layout { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(290px, 370px); gap: 14px; align-items: start; }",
      "@media (max-width: 1020px) { .ps-studio-layout { grid-template-columns: 1fr; } }",
      ".ps-studio-sticky { position: sticky; top: 10px; }",
      ".ps-subtabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }",
      ".ps-subtab-panel { display: flex; flex-direction: column; gap: 12px; }",
      ".ps-filter-bar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }",
      ".ps-filter-bar input[type='search'] { flex: 1; min-width: 180px; }",
      ".ps-skin-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 10px; }",
      ".ps-skin-card { background: var(--surface-elevated); border: 1px solid var(--border); border-radius: calc(var(--card-radius) * 0.85); padding: 10px; display: flex; flex-direction: column; gap: 7px; cursor: pointer; transition: border-color 120ms ease; }",
      ".ps-skin-card:hover { border-color: var(--accent); }",
      ".ps-skin-card.active { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }",
      ".ps-skin-card.disabled-card { opacity: 0.65; }",
      ".ps-skin-thumb { height: 84px; border-radius: 8px; background: var(--code-bg); display: flex; align-items: center; justify-content: center; font-size: 40px; position: relative; overflow: hidden; }",
      ".ps-skin-thumb img { max-width: 72px; max-height: 72px; object-fit: contain; }",
      ".ps-fav-star { position: absolute; top: 5px; right: 6px; background: transparent; border: none; font-size: 16px; cursor: pointer; color: var(--warning); padding: 2px; }",
      ".ps-badges-row { display: flex; flex-wrap: wrap; gap: 4px; }",
      ".ps-tag-chip { font-size: 11px; padding: 1px 7px; border-radius: 999px; background: var(--code-bg); border: 1px solid var(--border); color: var(--text-secondary); }",
      ".ps-card-actions { display: flex; flex-wrap: wrap; gap: 5px; margin-top: auto; }",
      ".ps-card-actions .btn { flex: 1 1 auto; justify-content: center; }",
      ".ps-health-banner { border: 1px solid var(--accent); background: var(--surface-elevated); border-radius: var(--card-radius); padding: 10px 14px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 10px; }",
      ".ps-preview-card { display: flex; flex-direction: column; gap: 10px; }",
      ".ps-preview-sub { font-size: 11.5px; }",
      ".ps-error-banner { border: 1px solid var(--error); background: rgba(185, 28, 28, 0.14); border-radius: 8px; padding: 8px 10px; }",
      ".ps-stage-viewport { position: relative; height: 246px; border-radius: 10px; background: var(--code-bg); border: 1px solid var(--border); overflow: hidden; display: flex; align-items: center; justify-content: center; user-select: none; }",
      ".ps-pet-wrap { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; transition: transform 140ms ease-out; transform-origin: center center; }",
      ".ps-pet-avatar { width: 140px; height: 140px; display: flex; align-items: center; justify-content: center; position: relative; transition: transform 120ms ease-out; }",
      ".ps-layer-emoji { font-size: 74px; line-height: 1; }",
      ".ps-layer-svg, .ps-layer-svg svg { width: 136px; height: 136px; display: block; }",
      ".ps-layer-img { max-width: 136px; max-height: 136px; object-fit: contain; }",
      ".ps-layer-canvas { max-width: 136px; max-height: 136px; image-rendering: pixelated; }",
      ".ps-pet-shadow { position: absolute; bottom: 4px; width: 76px; height: 12px; border-radius: 50%; background: rgba(0, 0, 0, 0.35); filter: blur(3px); }",
      ".ps-particles-layer { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }",
      ".ps-particle { position: absolute; font-size: 16px; transform: translate(-50%, -50%); pointer-events: none; }",
      ".ps-quote-bubble { position: absolute; top: 8px; left: 10px; right: 10px; background: var(--popup-bg); border: 1px solid var(--accent); border-radius: 9px; padding: 6px 10px; font-size: 12px; color: var(--text-primary); z-index: 4; text-align: center; }",
      ".ps-probe-badge { position: absolute; bottom: 8px; left: 8px; font-size: 11px; padding: 2px 7px; border-radius: 999px; background: var(--surface); border: 1px solid var(--border); z-index: 4; }",
      ".ps-headphones-badge { position: absolute; top: -10px; right: 12px; font-size: 20px; z-index: 3; }",
      ".ps-fallback-pill { margin-top: 4px; font-size: 11px; color: var(--warning); }",
      ".ps-state-pills { display: flex; flex-wrap: wrap; gap: 5px; }",
      ".ps-zoom-row { margin-top: 4px; }",
      ".ps-slot-card { background: var(--surface-elevated); border: 1px solid var(--border); border-radius: 10px; padding: 10px; display: flex; flex-direction: column; gap: 8px; }",
      ".ps-quote-item { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 6px 9px; border-radius: 8px; background: var(--surface-elevated); border: 1px solid var(--border); }",
      ".ps-inline-editor { background: var(--surface-elevated); border: 1px solid var(--accent); border-radius: 10px; padding: 10px; display: flex; flex-direction: column; gap: 8px; }",
    ].join("\n");
    document.head.appendChild(st);
  }

  function renderPage(ctx) {
    var t = (ctx && ctx.t) || function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      "  <div>" +
      '    <h1 class="page-title">' + esc(t("studio.skin.title", "Pet & Skin Studio")) + "</h1>" +
      '    <p class="page-subtitle">' + esc(t("studio.skin.subtitle", "Import custom skin packs, preview motions, customize reactions, persona quotes, multi-pet slots & health reminders.")) + "</p>" +
      "  </div>" +
      '  <div class="ctrl">' +
      '    <button id="skin-btn-import-zip" type="button" class="btn primary">' + esc(t("studio.skin.import_zip", "Import .zip")) + "</button>" +
      '    <button id="skin-btn-import-dir" type="button" class="btn">' + esc(t("studio.skin.import_folder", "Import Folder")) + "</button>" +
      '    <button id="skin-btn-export-tpl" type="button" class="btn">' + esc(t("studio.skin.export_template", "Export Blank Template")) + "</button>" +
      '    <button id="skin-btn-refresh" type="button" class="btn">' + esc(t("studio.skin.refresh", "Refresh")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div id="skin-error-slot"></div>' +
      '<div id="skin-health-banner" class="ps-health-banner hidden"></div>' +
      '<div id="skin-skeleton-box" class="skeleton-wrap">' +
      '  <div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div>' +
      '  <div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div>' +
      "</div>" +
      '<div id="skin-studio-main" class="ps-studio-layout hidden">' +
      '  <div class="ps-studio-left">' +
      '    <div class="ps-subtabs">' +
      '      <button type="button" class="btn opt active" data-studio-tab="gallery">' + esc(t("studio.tab.gallery", "Character Gallery")) + "</button>" +
      '      <button type="button" class="btn opt" data-studio-tab="builder">' + esc(t("studio.tab.builder", "Upload & Builder")) + "</button>" +
      '      <button type="button" class="btn opt" data-studio-tab="persona">' + esc(t("studio.tab.persona", "Reactions & Voice")) + "</button>" +
      '      <button type="button" class="btn opt" data-studio-tab="interactions">' + esc(t("studio.tab.interactions", "Multi-Pet & Physics")) + "</button>" +
      '      <button type="button" class="btn opt" data-studio-tab="health">' + esc(t("studio.tab.health", "Appearance & Health")) + "</button>" +
      "    </div>" +
      // Tab 1: Gallery
      '    <div id="tab-panel-gallery" class="ps-subtab-panel">' +
      '      <section class="card">' +
      '        <div class="card-head"><h3>' + esc(t("studio.skin.installed", "Installed Skin Packs")) + '</h3><span id="skin-count-badge" class="badge">0</span></div>' +
      '        <div class="ps-filter-bar">' +
      '          <input id="skin-search" type="search" placeholder="' + esc(t("studio.skin.search_placeholder", "Search packs by name, author, or tag…")) + '" />' +
      '          <button type="button" class="btn sm opt active" data-skin-cat="all">' + esc(t("studio.skin.filter_all", "All")) + "</button>" +
      '          <button type="button" class="btn sm opt" data-skin-cat="builtin">' + esc(t("studio.skin.filter_builtin", "Built-in")) + "</button>" +
      '          <button type="button" class="btn sm opt" data-skin-cat="custom">' + esc(t("studio.skin.filter_custom", "Custom Imported")) + "</button>" +
      '          <button type="button" class="btn sm opt" data-skin-cat="favorites">' + esc(t("studio.skin.filter_favorites", "Favorites")) + "</button>" +
      '          <select id="skin-tag-filter"><option value="">' + esc(t("studio.skin.tag_all", "All Tags")) + "</option></select>" +
      "        </div>" +
      '        <div id="skin-meta-editor" class="ps-inline-editor hidden"></div>' +
      '        <div id="skin-grid" class="ps-skin-grid"></div>' +
      "      </section>" +
      "    </div>" +
      // Tab 2: Upload & Builder
      '    <div id="tab-panel-builder" class="ps-subtab-panel hidden">' +
      '      <section class="card">' +
      '        <h3>' + esc(t("studio.builder.title", "Upload Assets & Build Custom Skin")) + "</h3>" +
      '        <p class="muted">' + esc(t("studio.builder.subtitle", "Preview PNG, GIF, APNG, WebP, SVG, or Sprite Sheets live on the stage before saving.")) + "</p>" +
      '        <div class="grid-2">' +
      '          <label class="ctrl"><span>' + esc(t("studio.builder.pack_name", "New Pack Name")) + '</span><input id="bld-name" type="text" placeholder="' + esc(t("studio.builder.pack_name_ph", "e.g. Neon Fox")) + '" /></label>' +
      '          <label class="ctrl"><span>' + esc(t("studio.builder.author", "Author")) + '</span><input id="bld-author" type="text" value="User" /></label>' +
      "        </div>" +
      '        <div class="row"><span class="muted">' + esc(t("studio.builder.tags", "Tags (comma-separated)")) + '</span><input id="bld-tags" type="text" value="custom" /></div>' +
      '        <div class="row">' +
      '          <div><strong>' + esc(t("studio.builder.pick_file", "Choose Image / Sprite Sheet")) + '</strong><div class="muted">' + esc(t("studio.builder.drop_hint", "Supports .png, .gif, .apng, .webp, .svg, .jpg (<= 2 MB)")) + "</div></div>" +
      '          <input id="bld-file" type="file" accept=".png,.gif,.apng,.webp,.svg,.jpg,.jpeg" />' +
      "        </div>" +
      '        <div id="bld-inspect-info" class="surface-note hidden"></div>' +
      '        <div class="row"><span>' + esc(t("studio.builder.target_state", "Assign to State")) + '</span><select id="bld-state">' +
      ALL_STATES.map(function (st) { return '<option value="' + st + '">' + st + "</option>"; }).join("") +
      "        </select></div>" +
      '        <div class="row"><span>' + esc(t("studio.builder.is_spritesheet", "Treat as Sprite Sheet")) + '</span><input id="bld-is-sheet" type="checkbox" /></div>' +
      '        <div id="bld-sheet-opts" class="ctrl hidden">' +
      '          <label class="ctrl"><span>' + esc(t("studio.builder.frame_w", "Frame W (px)")) + '</span><input id="bld-fw" type="number" min="8" max="512" value="48" style="width:70px" /></label>' +
      '          <label class="ctrl"><span>' + esc(t("studio.builder.frame_h", "Frame H (px)")) + '</span><input id="bld-fh" type="number" min="8" max="512" value="48" style="width:70px" /></label>' +
      '          <label class="ctrl"><span>' + esc(t("studio.builder.fps", "FPS")) + '</span><input id="bld-fps" type="number" min="1" max="60" value="10" style="width:65px" /></label>' +
      '          <label class="ctrl"><span>' + esc(t("studio.builder.frames", "Frames (0=auto)")) + '</span><input id="bld-frames" type="number" min="0" max="128" value="0" style="width:70px" /></label>' +
      "        </div>" +
      '        <div class="ctrl">' +
      '          <button id="bld-assign-btn" type="button" class="btn" disabled>' + esc(t("studio.builder.assign_state", "Stage State Asset")) + "</button>" +
      '          <button id="bld-create-btn" type="button" class="btn primary" disabled>' + esc(t("studio.builder.create_pack", "Create & Install Skin Pack")) + "</button>" +
      "        </div>" +
      '        <h4>' + esc(t("studio.builder.staged_states", "Staged States")) + "</h4>" +
      '        <div id="bld-staged-list"><div class="muted">' + esc(t("studio.builder.staged_none", "No states staged yet.")) + "</div></div>" +
      "      </section>" +
      "    </div>" +
      // Tab 3: Reactions, Persona Quotes & Character Voice
      '    <div id="tab-panel-persona" class="ps-subtab-panel hidden">' +
      '      <section class="card">' +
      '        <div class="card-head"><h3>' + esc(t("studio.reaction.title", "Agent Reaction Mapping")) + '</h3><select id="react-skin-sel"></select></div>' +
      '        <p class="muted">' + esc(t("studio.reaction.subtitle", "")) + "</p>" +
      '        <div id="react-rows"></div>' +
      '        <div class="ctrl">' +
      '          <button id="react-save-btn" type="button" class="btn primary sm">' + esc(t("studio.reaction.save", "Save Mapping")) + "</button>" +
      '          <button id="react-reset-btn" type="button" class="btn sm">' + esc(t("studio.reaction.reset_defaults", "Restore Default Mapping")) + "</button>" +
      "        </div>" +
      "      </section>" +
      '      <section class="card">' +
      '        <div class="card-head"><h3>' + esc(t("studio.persona.title", "Character Persona Quotes")) + '</h3><button id="pq-test-btn" type="button" class="btn sm">' + esc(t("studio.persona.test_pick", "Preview Random Line")) + "</button></div>" +
      '        <p class="muted">' + esc(t("studio.persona.subtitle", "")) + "</p>" +
      '        <div class="ctrl">' +
      '          <select id="pq-cat-sel">' +
      PERSONA_CATEGORIES.map(function (c) { return '<option value="' + c + '">' + esc(t("studio.persona.cat_" + c, c)) + "</option>"; }).join("") +
      "          </select>" +
      '          <select id="pq-loc-sel"><option value="zh-TW">' + esc(t("studio.persona.locale_zh", "繁體中文")) + '</option><option value="en">' + esc(t("studio.persona.locale_en", "English")) + "</option></select>" +
      "        </div>" +
      '        <div class="ctrl"><input id="pq-new-input" type="text" style="flex:1" placeholder="' + esc(t("studio.persona.input_ph", "Add a character quote…")) + '" /><button id="pq-add-btn" type="button" class="btn primary sm">' + esc(t("studio.persona.add", "Add Quote")) + "</button></div>" +
      '        <div id="pq-list"></div>' +
      "      </section>" +
      '      <section class="card">' +
      '        <h3>' + esc(t("studio.voice_profile.title", "Character TTS Voice Profile")) + "</h3>" +
      '        <p class="muted">' + esc(t("studio.voice_profile.subtitle", "")) + "</p>" +
      '        <div class="row"><span>' + esc(t("studio.voice_profile.voice_name", "System Voice")) + '</span><select id="vp-voice-sel"><option value="">' + esc(t("studio.voice_profile.system_default", "Use Global Default")) + "</option></select></div>" +
      '        <div class="row"><span>' + esc(t("studio.voice_profile.rate", "Speech Rate")) + '</span><div class="ctrl"><input id="vp-rate" type="range" min="0.5" max="2.0" step="0.05" value="1.0" /><span id="vp-rate-val" class="mono">1.00x</span></div></div>' +
      '        <div class="row"><span>' + esc(t("studio.voice_profile.pitch", "Voice Pitch")) + '</span><div class="ctrl"><input id="vp-pitch" type="range" min="0.5" max="2.0" step="0.05" value="1.0" /><span id="vp-pitch-val" class="mono">1.00x</span></div></div>' +
      '        <div class="ctrl"><button id="vp-save-btn" type="button" class="btn primary sm">' + esc(t("studio.voice_profile.save", "Save Voice Profile")) + '</button><button id="vp-test-btn" type="button" class="btn sm">' + esc(t("studio.voice_profile.test", "Test Character Voice")) + "</button></div>" +
      "      </section>" +
      "    </div>" +
      // Tab 4: Multi-Pet, Gaze, Edge Probe, Effects, Rhythm, Search
      '    <div id="tab-panel-interactions" class="ps-subtab-panel hidden">' +
      '      <section class="card">' +
      '        <div class="card-head"><h3>' + esc(t("studio.slots.title", "Multi-Pet Desktop Slots (1–3)")) + '</h3><label class="ctrl"><span>' + esc(t("studio.slots.count_label", "Active Pet Count")) + '</span><select id="slots-count-sel"><option value="1">1</option><option value="2">2</option><option value="3">3</option></select></label></div>' +
      '        <p class="muted">' + esc(t("studio.slots.subtitle", "")) + "</p>" +
      '        <div id="slots-list"></div>' +
      "      </section>" +
      '      <div class="grid-2">' +
      '        <section class="card">' +
      '          <h3>' + esc(t("studio.interact.title", "Cursor Gaze & Physical Interactions")) + "</h3>" +
      '          <div class="row"><div><div>' + esc(t("studio.interact.gaze_enable", "Cursor eye tracking (±12° max)")) + '</div><div class="muted">' + esc(t("studio.interact.gaze_hint", "")) + '</div></div><input id="int-gaze" type="checkbox" checked /></div>' +
      '          <div class="row"><span>' + esc(t("studio.interact.proximity_mode", "Cursor proximity response")) + '</span><select id="int-prox"><option value="off">' + esc(t("studio.interact.prox_off", "Off")) + '</option><option value="avoid">' + esc(t("studio.interact.prox_avoid", "Playfully avoid cursor")) + '</option><option value="wave">' + esc(t("studio.interact.prox_wave", "Wave hello")) + "</option></select></div>" +
      '          <div class="ctrl"><button id="int-btn-click" type="button" class="btn sm">' + esc(t("studio.interact.trigger_click", "Simulate Click")) + '</button><button id="int-btn-pet" type="button" class="btn sm">' + esc(t("studio.interact.trigger_pet", "Simulate Headpat")) + '</button><button id="int-btn-shake" type="button" class="btn sm">' + esc(t("studio.interact.trigger_shake", "Simulate Shake")) + "</button></div>" +
      "        </section>" +
      '        <section class="card">' +
      '          <h3>' + esc(t("studio.effects.title", "Visual Effects (Low-Power 30fps Cap)")) + "</h3>" +
      '          <div class="row"><div><div>' + esc(t("studio.effects.particles", "Click & headpat heart particles (max 20)")) + '</div><div class="muted">' + esc(t("studio.effects.particles_hint", "")) + '</div></div><input id="fx-particles" type="checkbox" checked /></div>' +
      '          <div class="row"><span>' + esc(t("studio.effects.glow_intensity", "State aura glow intensity")) + '</span><select id="fx-glow"><option value="off">' + esc(t("studio.effects.glow_off", "Off")) + '</option><option value="low">' + esc(t("studio.effects.glow_low", "Low")) + '</option><option value="medium">' + esc(t("studio.effects.glow_medium", "Medium")) + '</option><option value="high">' + esc(t("studio.effects.glow_high", "High")) + "</option></select></div>" +
      '          <div class="row"><span>' + esc(t("studio.effects.drop_shadow", "Bottom ground drop shadow")) + '</span><input id="fx-shadow" type="checkbox" checked /></div>' +
      "        </section>" +
      "      </div>" +
      '      <div class="grid-2">' +
      '        <section class="card">' +
      '          <div class="card-head"><h3>' + esc(t("studio.probe.title", "Screen-Edge Probe Hide Mode")) + '</h3><span id="probe-status-badge" class="badge">normal</span></div>' +
      '          <div class="row"><span>' + esc(t("studio.probe.enable", "Tuck half-body at left/right edges")) + '</span><input id="probe-en" type="checkbox" /></div>' +
      '          <div class="row"><span>' + esc(t("studio.probe.peek_ratio", "Visible peek width")) + '</span><div class="ctrl"><input id="probe-ratio" type="range" min="0.2" max="0.8" step="0.05" value="0.45" /><span id="probe-ratio-val" class="mono">45%</span></div></div>' +
      '          <div class="row"><span>' + esc(t("studio.probe.rehide_sec", "Auto-rehide delay (s)")) + '</span><input id="probe-delay" type="number" min="1" max="30" value="4" style="width:76px" /></div>' +
      '          <button id="probe-sim-btn" type="button" class="btn sm">' + esc(t("studio.probe.sim_notify", "Simulate New Notification Reveal")) + "</button>" +
      "        </section>" +
      '        <section class="card">' +
      '          <div class="card-head"><h3>' + esc(t("studio.rhythm.title", "Music Beat Rhythm Mode")) + '</h3><span id="rhythm-status-badge" class="badge">' + esc(t("studio.rhythm.status_off", "Off")) + "</span></div>" +
      '          <p class="muted">' + esc(t("studio.rhythm.optin_notice", "")) + "</p>" +
      '          <div class="row"><span>' + esc(t("studio.rhythm.enable", "Enable beat sway & headphones mode")) + '</span><input id="rhythm-en" type="checkbox" /></div>' +
      '          <div class="row"><span>' + esc(t("studio.rhythm.sensitivity", "Beat sensitivity")) + '</span><div class="ctrl"><input id="rhythm-sens" type="range" min="0.4" max="2.5" step="0.1" value="1.0" /><span id="rhythm-sens-val" class="mono">1.0x</span></div></div>' +
      '          <button id="rhythm-test-btn" type="button" class="btn sm">' + esc(t("studio.rhythm.test_beat", "Preview Beat Animation")) + "</button>" +
      "        </section>" +
      "      </div>" +
      '      <section class="card">' +
      '        <h3>' + esc(t("studio.search.title", "Command Bar Web Search")) + "</h3>" +
      '        <div class="row"><div><div>' + esc(t("studio.search.engine_label", "Default search engine")) + '</div><div class="muted">' + esc(t("studio.search.hint", "")) + '</div></div><select id="search-eng-sel"><option value="google">' + esc(t("studio.search.google", "Google")) + '</option><option value="duckduckgo">' + esc(t("studio.search.duckduckgo", "DuckDuckGo")) + "</option></select></div>" +
      "      </section>" +
      "    </div>" +
      // Tab 5: Appearance, Behaviors, Sound, Health & Pomodoro
      '    <div id="tab-panel-health" class="ps-subtab-panel hidden">' +
      '      <div class="grid-2">' +
      '        <section class="card">' +
      '          <h3>' + esc(t("studio.skin.appearance", "Appearance & Click-Through")) + "</h3>" +
      '          <div class="row"><span>' + esc(t("studio.skin.pet_scale", "Pet scale (50%–250%)")) + '</span><div class="ctrl"><input id="skin-scale" type="range" min="0.5" max="2.5" step="0.05" value="1.0" /><span id="skin-scale-val" class="mono">100%</span></div></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.flip_h", "Flip horizontal")) + '</span><input id="skin-flip" type="checkbox" /></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.idle_op", "Idle opacity")) + '</span><div class="ctrl"><input id="skin-idle-op" type="range" min="0.2" max="1" step="0.05" value="1" /><span id="skin-idle-op-val" class="mono">1.00</span></div></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.hover_op", "Hover opacity")) + '</span><div class="ctrl"><input id="skin-hover-op" type="range" min="0.2" max="1" step="0.05" value="1" /><span id="skin-hover-op-val" class="mono">1.00</span></div></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.glow_color", "Glow color")) + '</span><div class="ctrl"><input id="skin-glow" type="color" value="#60a5fa" /><button id="skin-glow-auto" type="button" class="btn sm">' + esc(t("studio.skin.glow_auto", "Auto")) + "</button></div></div>" +
      '          <div class="row"><span>' + esc(t("studio.skin.click_through", "Click-through mode")) + '</span><input id="skin-ct" type="checkbox" /></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.unlock_mod", "Unlock modifier key")) + '</span><select id="skin-ct-mod"><option value="Alt">Alt</option><option value="Ctrl">Ctrl</option><option value="Shift">Shift</option></select></div>' +
      "        </section>" +
      '        <section class="card">' +
      '          <h3>' + esc(t("studio.skin.behaviors", "Behaviors & Physics")) + "</h3>" +
      '          <div class="row"><span>' + esc(t("studio.skin.walk", "Autonomous taskbar patrol")) + '</span><input id="skin-walk" type="checkbox" /></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.sit", "Sit on foreground window")) + '</span><input id="skin-sit" type="checkbox" /></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.drop_mode", "After drag release")) + '</span><select id="skin-drop"><option value="stay">' + esc(t("studio.skin.drop_stay", "Stay in place")) + '</option><option value="edge">' + esc(t("studio.skin.drop_edge", "Snap to nearest edge")) + '</option><option value="gravity">' + esc(t("studio.skin.drop_gravity", "Gravity fall + bounce")) + "</option></select></div>" +
      '          <div class="row"><span>' + esc(t("studio.skin.sleep_min", "Idle sleep (min, 0=off)")) + '</span><input id="skin-sleep" type="number" min="0" max="120" value="10" style="width:84px" /></div>' +
      '          <h3 style="margin-top:8px">' + esc(t("studio.skin.sound_pack", "Sound Pack")) + "</h3>" +
      '          <div class="row"><span>' + esc(t("studio.skin.mute_sounds", "Mute all pet sounds")) + '</span><input id="skin-muted" type="checkbox" /></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.volume", "Volume")) + '</span><div class="ctrl"><input id="skin-snd-vol" type="range" min="0" max="1" step="0.05" value="0.7" /><span id="skin-snd-vol-val" class="mono">70%</span></div></div>' +
      '          <div class="row"><span>' + esc(t("studio.skin.sync_android", "Sync skin name to Android")) + '</span><input id="skin-sync-phone" type="checkbox" /></div>' +
      "        </section>" +
      "      </div>" +
      '      <section class="card">' +
      '        <h3>' + esc(t("studio.health.title", "Health Reminders & Hydration")) + "</h3>" +
      '        <div class="grid-2">' +
      '          <div class="row"><span>' + esc(t("studio.health.water_enable", "Hydration reminder")) + '</span><div class="ctrl"><input id="hlt-water-en" type="checkbox" /><input id="hlt-water-min" type="number" min="1" max="240" value="45" style="width:72px" /><button id="hlt-water-test" type="button" class="btn sm">' + esc(t("studio.health.test_water", "Test Hydration")) + "</button></div></div>" +
      '          <div class="row"><span>' + esc(t("studio.health.stretch_enable", "Stretch & eye-rest reminder")) + '</span><div class="ctrl"><input id="hlt-stretch-en" type="checkbox" /><input id="hlt-stretch-min" type="number" min="1" max="240" value="30" style="width:72px" /><button id="hlt-stretch-test" type="button" class="btn sm">' + esc(t("studio.health.test_stretch", "Test Stretch")) + "</button></div></div>" +
      "        </div>" +
      "      </section>" +
      '      <section class="card">' +
      '        <div class="card-head"><h3>' + esc(t("studio.skin.pomo", "Pomodoro Companion")) + '</h3><span id="skin-pomo-status" class="badge">' + esc(t("studio.skin.pomo_status", "Status: {phase}", { phase: "idle" })) + "</span></div>" +
      '        <div class="ctrl">' +
      '          <label class="ctrl"><input id="skin-pomo-en" type="checkbox" /><span>' + esc(t("studio.skin.pomo_enable", "Enable Pomodoro reminders")) + "</span></label>" +
      '          <label class="ctrl"><span>' + esc(t("studio.skin.focus_min", "Focus minutes")) + '</span><input id="skin-pomo-focus" type="number" min="5" max="120" value="25" style="width:72px" /></label>' +
      '          <label class="ctrl"><span>' + esc(t("studio.skin.break_min", "Break minutes")) + '</span><input id="skin-pomo-break" type="number" min="1" max="60" value="5" style="width:72px" /></label>' +
      '          <button id="skin-pomo-start" type="button" class="btn primary sm">' + esc(t("studio.skin.pomo_start", "Start")) + "</button>" +
      '          <button id="skin-pomo-skip" type="button" class="btn sm">' + esc(t("studio.skin.pomo_skip", "Skip")) + "</button>" +
      '          <button id="skin-pomo-reset" type="button" class="btn sm">' + esc(t("studio.skin.pomo_reset", "Reset")) + "</button>" +
      "        </div>" +
      "      </section>" +
      "    </div>" +
      "  </div>" +
      // Right Column: Persistent Live Preview Stage
      '  <aside id="skin-preview-stage" class="ps-studio-sticky"></aside>' +
      "</div>"
    );
  }

  function mountPage(rootEl, ctx) {
    if (!rootEl || !ctx) return function () {};
    injectStudioStyles();

    var alive = true;
    var t = ctx.t || function (_k, fb) { return fb || ""; };
    function qs(sel) {
      return typeof rootEl.querySelector === "function" ? rootEl.querySelector(sel) : null;
    }
    function qsa(sel) {
      return typeof rootEl.querySelectorAll === "function" ? rootEl.querySelectorAll(sel) : [];
    }
    function setHidden(el, hidden) {
      if (!el || !el.classList || typeof el.classList.toggle !== "function") return;
      el.classList.toggle("hidden", Boolean(hidden));
    }

    var state = {
      locale: "zh-TW",
      skins: [],
      activeSkin: null,
      selectedSkinId: "default",
      category: "all",
      query: "",
      tag: "",
      activeTab: "gallery",
      svgCache: {},
      effects: { particles: true, glowIntensity: "medium", dropShadow: true },
      interactions: { gazeEnabled: true, maxAngleDeg: 12, proximityMode: "wave" },
      probe: { enabled: false, state: "normal", peekRatio: 0.45, rehideDelaySec: 4 },
      rhythm: { enabled: false, sensitivity: 1.0, frame: { active: false, swayDeg: 0, headphones: false } },
      slots: [],
      voices: [],
      reactions: {},
      personaQuotes: {},
      scale: 1.0,
      stagedAsset: null,
      stagedStates: {},
    };

    var timers = [];
    function regInterval(fn, ms) {
      var id = setInterval(fn, ms);
      timers.push(id);
      return id;
    }

    var previewHandle = null;

    function initOrUpdatePreview() {
      var stageHost = qs("#skin-preview-stage");
      var api = getPreviewApi();
      if (!stageHost || !api || !alive) return;
      var skinObj = state.activeSkin;
      if (state.skins && state.skins.length) {
        var found = state.skins.find(function (s) { return s.id === state.selectedSkinId; });
        if (found && (!skinObj || skinObj.id !== found.id)) {
          skinObj = skinObj || found;
        }
      }
      var previewOpts = {
        skin: skinObj,
        svgMap: state.svgCache[state.selectedSkinId] || {},
        scale: state.scale,
        effects: state.effects,
        interactions: state.interactions,
        probe: state.probe,
        rhythm: Object.assign({ enabled: state.rhythm.enabled }, state.rhythm.frame || {}),
        t: t,
        onStateChange: function (st) {
          fetchSvgForState(state.selectedSkinId, st);
        },
        onScaleChange: function (sc) {
          state.scale = sc;
          var scEl = qs("#skin-scale");
          var scVal = qs("#skin-scale-val");
          if (scEl) scEl.value = String(sc);
          if (scVal) scVal.textContent = Math.round(sc * 100) + "%";
        },
        onInteraction: function (kind) {
          ctx.safeJson("studio_trigger_interaction", kind, 1).then(function (res) {
            if (alive && res && res.quote && previewHandle) {
              previewHandle.showQuote(res.quote);
            }
          }).catch(function () {});
        },
      };
      if (!previewHandle) {
        previewHandle = api.mountPreviewStage(stageHost, previewOpts);
      } else {
        previewHandle.update(previewOpts);
      }
    }

    async function fetchSvgForState(packId, stName) {
      if (!packId || !ctx.safeJson) return;
      var bucket = state.svgCache[packId] || (state.svgCache[packId] = {});
      if (bucket[stName] !== undefined) return;
      try {
        var res = await ctx.safeJson("studio_get_skin_svg", packId, stName);
        if (!alive) return;
        bucket[stName] = (res && res.ok && res.svg) ? res.svg : "";
        if (previewHandle && state.selectedSkinId === packId) {
          previewHandle.update({ svgMap: bucket });
        }
      } catch (_) {}
    }

    async function selectSkinForPreview(packId) {
      state.selectedSkinId = packId || "default";
      try {
        var detail = await ctx.safeJson("studio_get_skin_detail", state.selectedSkinId);
        if (alive && detail && !Array.isArray(detail) && detail.states) {
          state.activeSkin = detail;
        }
      } catch (_) {}
      await fetchSvgForState(state.selectedSkinId, previewHandle ? previewHandle.getState() : "idle");
      initOrUpdatePreview();
    }

    function switchTab(tabId) {
      state.activeTab = tabId;
      qsa("[data-studio-tab]").forEach(function (btn) {
        var tid = btn.getAttribute("data-studio-tab");
        if (btn.classList && typeof btn.classList.toggle === "function") {
          btn.classList.toggle("active", tid === tabId);
        }
      });
      ["gallery", "builder", "persona", "interactions", "health"].forEach(function (tid) {
        setHidden(qs("#tab-panel-" + tid), tid !== tabId);
      });
    }

    function renderTagFilterOptions() {
      var sel = qs("#skin-tag-filter");
      if (!sel || typeof document === "undefined") return;
      var tags = {};
      state.skins.forEach(function (s) {
        (s.tags || []).forEach(function (tg) {
          tags[String(tg)] = true;
        });
      });
      var prev = sel.value || state.tag || "";
      sel.innerHTML = '<option value="">' + esc(t("studio.skin.tag_all", "All Tags")) + "</option>";
      Object.keys(tags).sort().forEach(function (tg) {
        var opt = document.createElement("option");
        opt.value = tg;
        opt.textContent = tg;
        sel.appendChild(opt);
      });
      sel.value = prev;
    }

    function renderMetaEditor(skin) {
      var box = qs("#skin-meta-editor");
      if (!box || typeof document === "undefined") return;
      if (!skin) {
        setHidden(box, true);
        box.innerHTML = "";
        return;
      }
      box.innerHTML =
        '<div class="row"><strong>' + esc(t("studio.skin.edit_meta", "Edit Name & Tags")) + "</strong></div>" +
        '<div class="grid-2">' +
        '  <label class="ctrl"><span>' + esc(t("studio.skin.meta_name", "Character Name")) + '</span><input id="meta-edit-name" type="text" value="' + esc(skin.name || "") + '" /></label>' +
        '  <label class="ctrl"><span>' + esc(t("studio.skin.meta_tags", "Tags (comma-separated)")) + '</span><input id="meta-edit-tags" type="text" value="' + esc((skin.tags || []).join(", ")) + '" /></label>' +
        "</div>" +
        '<div class="ctrl"><button id="meta-save-btn" type="button" class="btn primary sm">' + esc(t("studio.skin.save_meta", "Save Info")) + '</button><button id="meta-cancel-btn" type="button" class="btn sm">' + esc(t("studio.skin.cancel", "Cancel")) + "</button></div>";
      setHidden(box, false);

      var saveBtn = box.querySelector("#meta-save-btn");
      var cancelBtn = box.querySelector("#meta-cancel-btn");
      if (cancelBtn) cancelBtn.addEventListener("click", function () { renderMetaEditor(null); });
      if (saveBtn) {
        saveBtn.addEventListener("click", async function () {
          var newName = (box.querySelector("#meta-edit-name") || {}).value || "";
          var newTags = (box.querySelector("#meta-edit-tags") || {}).value || "";
          var res = await ctx.safeJson("studio_update_skin_meta", skin.id, JSON.stringify({ name: newName, tags: newTags }));
          if (res && res.ok) {
            renderMetaEditor(null);
            await refreshSkinsList();
          } else if (res && res.error) {
            ctx.toast(res.error, "error");
          }
        });
      }
    }

    function renderSkinsGrid() {
      var grid = qs("#skin-grid");
      var countBadge = qs("#skin-count-badge");
      if (!grid || typeof document === "undefined") return;

      var q = state.query.trim().toLowerCase();
      var list = state.skins.filter(function (s) {
        if (state.category === "builtin" && !s.builtin) return false;
        if (state.category === "custom" && s.builtin) return false;
        if (state.category === "favorites" && !s.favorite) return false;
        if (state.tag && (s.tags || []).indexOf(state.tag) < 0) return false;
        if (q) {
          var i18nStr = s.nameI18n ? Object.values(s.nameI18n).join(" ") : "";
          var hay = [s.id, s.name, s.author, i18nStr, (s.tags || []).join(" ")].join(" ").toLowerCase();
          if (hay.indexOf(q) < 0) return false;
        }
        return true;
      });

      if (countBadge) countBadge.textContent = String(list.length);
      grid.innerHTML = "";
      if (!list.length) {
        grid.innerHTML = '<div class="muted">' + esc(t("studio.skin.none", "No skin packs found.")) + "</div>";
        return;
      }

      list.forEach(function (s) {
        var card = document.createElement("div");
        card.className = "ps-skin-card" + (s.active ? " active" : "") + (s.disabled ? " disabled-card" : "");
        card.addEventListener("click", function (ev) {
          if (ev && ev.target && typeof ev.target.closest === "function" && ev.target.closest("button")) return;
          selectSkinForPreview(s.id);
        });

        var thumb = document.createElement("div");
        thumb.className = "ps-skin-thumb";
        var srcUrl = s.previewDataUrl || s.previewUrl;
        if (srcUrl) {
          var img = document.createElement("img");
          img.src = srcUrl;
          img.alt = s.name || s.id;
          img.onerror = function () {
            thumb.textContent = "👻";
          };
          thumb.appendChild(img);
        } else {
          thumb.textContent = s.preview && s.preview.length <= 4 ? s.preview : (s.hasLive2d ? "🧸" : "👻");
        }

        var favBtn = document.createElement("button");
        favBtn.type = "button";
        favBtn.className = "ps-fav-star";
        favBtn.title = s.favorite ? t("studio.skin.unfavorite", "Unfavorite") : t("studio.skin.favorite", "Favorite");
        favBtn.textContent = s.favorite ? "★" : "☆";
        favBtn.addEventListener("click", async function (ev) {
          if (ev && typeof ev.stopPropagation === "function") ev.stopPropagation();
          await ctx.safeJson("studio_toggle_favorite", s.id);
          if (alive) await refreshSkinsList();
        });
        thumb.appendChild(favBtn);

        var titleEl = document.createElement("strong");
        var locName = (s.nameI18n && s.nameI18n[state.locale]) || s.name || s.id;
        titleEl.textContent = locName;

        var metaEl = document.createElement("div");
        metaEl.className = "muted";
        metaEl.textContent = (s.author || "PhantomShade") + " · v" + (s.version || "1.0") + " · " + t("studio.skin.states_count", "{count} states", { count: s.stateCount || 1 });

        var badges = document.createElement("div");
        badges.className = "ps-badges-row";
        var catB = document.createElement("span");
        catB.className = "badge";
        catB.textContent = s.builtin ? t("studio.skin.builtin_badge", "Built-in") : t("studio.skin.custom_badge", "Custom");
        badges.appendChild(catB);
        if (s.isDefault) {
          var defB = document.createElement("span");
          defB.className = "badge ok";
          defB.textContent = t("studio.skin.default_badge", "Default");
          badges.appendChild(defB);
        }
        if (s.disabled) {
          var disB = document.createElement("span");
          disB.className = "badge warn";
          disB.textContent = t("studio.skin.disabled_badge", "Disabled");
          badges.appendChild(disB);
        }
        (s.tags || []).slice(0, 4).forEach(function (tg) {
          var chip = document.createElement("span");
          chip.className = "ps-tag-chip";
          chip.textContent = tg;
          badges.appendChild(chip);
        });

        var actions = document.createElement("div");
        actions.className = "ps-card-actions";

        var applyBtn = document.createElement("button");
        applyBtn.type = "button";
        applyBtn.className = "btn sm " + (s.active ? "primary" : "");
        applyBtn.textContent = s.active ? t("studio.skin.active", "Active") : t("studio.skin.apply", "Apply");
        applyBtn.disabled = Boolean(s.active || s.disabled);
        applyBtn.addEventListener("click", async function () {
          await ctx.safeJson("studio_apply_skin", s.id, 1);
          state.selectedSkinId = s.id;
          if (ctx.refreshState) await ctx.refreshState();
          if (alive) await refreshSkinsList();
          await selectSkinForPreview(s.id);
        });
        actions.appendChild(applyBtn);

        if (!s.isDefault && !s.disabled) {
          var defBtn = document.createElement("button");
          defBtn.type = "button";
          defBtn.className = "btn sm";
          defBtn.textContent = t("studio.skin.set_default", "Set Default");
          defBtn.addEventListener("click", async function () {
            await ctx.safeJson("studio_set_default_skin", s.id);
            if (alive) await refreshSkinsList();
          });
          actions.appendChild(defBtn);
        }

        var editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "btn sm";
        editBtn.textContent = "✎";
        editBtn.title = t("studio.skin.edit_meta", "Edit Name & Tags");
        editBtn.addEventListener("click", function () {
          renderMetaEditor(s);
        });
        actions.appendChild(editBtn);

        if (s.deletable && !s.builtin) {
          var delBtn = document.createElement("button");
          delBtn.type = "button";
          delBtn.className = "btn sm danger";
          delBtn.textContent = t("studio.skin.delete", "Delete");
          delBtn.addEventListener("click", async function () {
            await ctx.safeJson("studio_delete_skin", s.id);
            if (ctx.refreshState) await ctx.refreshState();
            if (alive) await refreshSkinsList();
          });
          actions.appendChild(delBtn);
        } else if (s.id !== "default") {
          var disBtn = document.createElement("button");
          disBtn.type = "button";
          disBtn.className = "btn sm";
          disBtn.textContent = s.disabled ? t("studio.skin.enable", "Enable") : t("studio.skin.disable", "Disable");
          disBtn.addEventListener("click", async function () {
            await ctx.safeJson("studio_set_disabled", s.id, !s.disabled);
            if (alive) await refreshSkinsList();
          });
          actions.appendChild(disBtn);
        }

        card.append(thumb, titleEl, metaEl, badges, actions);
        grid.appendChild(card);
      });
    }

    async function refreshSkinsList() {
      var res = await ctx.safeJson("studio_list_skins", "");
      if (!alive) return;
      if (Array.isArray(res) && res.length) {
        state.skins = res;
      } else {
        var fallback = await ctx.safeJson("list_skins");
        if (alive && Array.isArray(fallback)) state.skins = fallback;
      }
      renderTagFilterOptions();
      renderSkinsGrid();
      renderSkinSelectors();
    }

    function renderSkinSelectors() {
      var reactSel = qs("#react-skin-sel");
      if (reactSel && typeof document !== "undefined") {
        var prev = reactSel.value || state.selectedSkinId;
        reactSel.innerHTML = "";
        state.skins.forEach(function (s) {
          var opt = document.createElement("option");
          opt.value = s.id;
          opt.textContent = s.name || s.id;
          reactSel.appendChild(opt);
        });
        reactSel.value = state.skins.some(function (s) { return s.id === prev; }) ? prev : (state.skins[0] ? state.skins[0].id : "default");
      }
      renderSlotsPanel();
    }

    function renderReactionsPanel(reactions) {
      var box = qs("#react-rows");
      if (!box || typeof document === "undefined") return;
      state.reactions = reactions || {};
      box.innerHTML = "";
      REACTION_EVENTS.forEach(function (evName) {
        var entry = state.reactions[evName] || { state: "idle", sound: "" };
        var row = document.createElement("div");
        row.className = "row";

        var lbl = document.createElement("div");
        lbl.textContent = t("studio.reaction.ev_" + evName, evName);

        var ctrls = document.createElement("div");
        ctrls.className = "ctrl";

        var stSel = document.createElement("select");
        stSel.setAttribute("data-react-state", evName);
        ALL_STATES.forEach(function (st) {
          var op = document.createElement("option");
          op.value = st;
          op.textContent = st;
          stSel.appendChild(op);
        });
        stSel.value = entry.state || "idle";

        var sndInp = document.createElement("input");
        sndInp.type = "text";
        sndInp.setAttribute("data-react-sound", evName);
        sndInp.placeholder = t("studio.reaction.sound_ph", "sounds/done.wav (empty=silent)");
        sndInp.value = entry.sound || "";

        var testBtn = document.createElement("button");
        testBtn.type = "button";
        testBtn.className = "btn sm";
        testBtn.textContent = t("studio.reaction.test", "Test");
        testBtn.addEventListener("click", async function () {
          var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
          var r = await ctx.safeJson("studio_test_reaction", pid, evName);
          if (previewHandle && r && r.reaction) {
            previewHandle.setState(r.reaction.state || stSel.value || "idle");
          } else if (previewHandle) {
            previewHandle.setState(stSel.value || "idle");
          }
        });

        ctrls.append(stSel, sndInp, testBtn);
        row.append(lbl, ctrls);
        box.appendChild(row);
      });
    }

    function renderPersonaQuotesList() {
      var box = qs("#pq-list");
      var cat = (qs("#pq-cat-sel") || {}).value || "morning";
      var loc = (qs("#pq-loc-sel") || {}).value || "zh-TW";
      if (!box || typeof document === "undefined") return;
      var bucket = (state.personaQuotes && state.personaQuotes[cat]) || {};
      var arr = Array.isArray(bucket[loc]) ? bucket[loc] : [];
      box.innerHTML = "";
      if (!arr.length) {
        box.innerHTML = '<div class="muted">' + esc(t("common.empty", "No items yet")) + "</div>";
        return;
      }
      arr.forEach(function (line, idx) {
        var row = document.createElement("div");
        row.className = "ps-quote-item";
        var txt = document.createElement("span");
        txt.textContent = line;
        var delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "btn sm danger";
        delBtn.textContent = t("studio.persona.delete", "Remove");
        delBtn.addEventListener("click", async function () {
          var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
          var res = await ctx.safeJson("studio_remove_persona_quote", pid, cat, idx, loc);
          if (alive && res && res.ok) {
            state.personaQuotes = res.quotes || {};
            renderPersonaQuotesList();
          }
        });
        row.append(txt, delBtn);
        box.appendChild(row);
      });
    }

    async function loadPersonaAndReactionsForSkin(packId) {
      var pid = packId || state.selectedSkinId || "default";
      var rRes = await ctx.safeJson("studio_get_reactions", pid);
      if (alive && rRes && rRes.reactions) renderReactionsPanel(rRes.reactions);
      var pRes = await ctx.safeJson("studio_get_persona", pid);
      if (alive && pRes && pRes.quotes) {
        state.personaQuotes = pRes.quotes;
        renderPersonaQuotesList();
      }
      var detail = await ctx.safeJson("studio_get_skin_detail", pid);
      if (alive && detail && detail.voice && detail.voice.ttsProfile) {
        var vp = detail.voice.ttsProfile;
        if (qs("#vp-voice-sel")) qs("#vp-voice-sel").value = vp.voiceName || "";
        if (qs("#vp-rate")) {
          qs("#vp-rate").value = String(vp.rate != null ? vp.rate : 1.0);
          if (qs("#vp-rate-val")) qs("#vp-rate-val").textContent = Number(qs("#vp-rate").value).toFixed(2) + "x";
        }
        if (qs("#vp-pitch")) {
          qs("#vp-pitch").value = String(vp.pitch != null ? vp.pitch : 1.0);
          if (qs("#vp-pitch-val")) qs("#vp-pitch-val").textContent = Number(qs("#vp-pitch").value).toFixed(2) + "x";
        }
      }
    }

    function renderSlotsPanel() {
      var box = qs("#slots-list");
      var countSel = qs("#slots-count-sel");
      if (!box || typeof document === "undefined") return;
      var slots = Array.isArray(state.slots) ? state.slots : [];
      var enabledCount = slots.filter(function (s) { return s.enabled; }).length || 1;
      if (countSel) countSel.value = String(Math.max(1, Math.min(3, enabledCount)));
      box.innerHTML = "";
      slots.forEach(function (sc) {
        var card = document.createElement("div");
        card.className = "ps-slot-card";
        var head = document.createElement("div");
        head.className = "row";
        var ttl = document.createElement("strong");
        ttl.textContent = sc.slot === 1
          ? t("studio.slots.slot_primary", "Slot #{slot} (Primary — AI & Voice)", { slot: sc.slot })
          : t("studio.slots.slot_companion", "Slot #{slot} (Companion Roam)", { slot: sc.slot });
        var enWrap = document.createElement("label");
        enWrap.className = "ctrl";
        var enCb = document.createElement("input");
        enCb.type = "checkbox";
        enCb.checked = Boolean(sc.enabled);
        enCb.disabled = sc.slot === 1;
        var enLbl = document.createElement("span");
        enLbl.textContent = t("studio.slots.enabled", "Enabled");
        enWrap.append(enCb, enLbl);
        head.append(ttl, enWrap);

        var row2 = document.createElement("div");
        row2.className = "ctrl";
        var skinSel = document.createElement("select");
        state.skins.forEach(function (sk) {
          var op = document.createElement("option");
          op.value = sk.id;
          op.textContent = sk.name || sk.id;
          skinSel.appendChild(op);
        });
        skinSel.value = sc.skinId || "default";

        var scInp = document.createElement("input");
        scInp.type = "number";
        scInp.min = "0.5";
        scInp.max = "2.5";
        scInp.step = "0.05";
        scInp.value = String(sc.scale != null ? sc.scale : 1.0);
        scInp.style.width = "74px";

        var xInp = document.createElement("input");
        xInp.type = "number";
        xInp.value = String(sc.x != null ? sc.x : 120);
        xInp.style.width = "74px";

        var yInp = document.createElement("input");
        yInp.type = "number";
        yInp.value = String(sc.y != null ? sc.y : 120);
        yInp.style.width = "74px";

        var roamCb = document.createElement("input");
        roamCb.type = "checkbox";
        roamCb.checked = Boolean(sc.roamEnabled);
        roamCb.disabled = sc.slot === 1;

        var saveBtn = document.createElement("button");
        saveBtn.type = "button";
        saveBtn.className = "btn sm primary";
        saveBtn.textContent = t("studio.slots.save", "Apply Slot");
        saveBtn.addEventListener("click", async function () {
          var patch = {
            enabled: Boolean(enCb.checked),
            skinId: skinSel.value,
            scale: Number(scInp.value),
            x: Number(xInp.value),
            y: Number(yInp.value),
            roamEnabled: Boolean(roamCb.checked),
          };
          var res = await ctx.safeJson("studio_configure_slot", sc.slot, JSON.stringify(patch));
          if (alive && res && res.ok) {
            var sl = await ctx.safeJson("studio_get_slots");
            if (Array.isArray(sl)) state.slots = sl;
            renderSlotsPanel();
            ctx.toast(t("common.success", "Saved"), "success");
          }
        });

        row2.append(skinSel, scInp, xInp, yInp, roamCb, saveBtn);
        card.append(head, row2);
        box.appendChild(card);
      });
    }

    function renderHealthBanner(health) {
      var banner = qs("#skin-health-banner");
      if (!banner || typeof document === "undefined") return;
      var prompt = health && health.activePrompt;
      if (!prompt) {
        setHidden(banner, true);
        banner.innerHTML = "";
        return;
      }
      banner.innerHTML = "";
      var left = document.createElement("div");
      var badge = document.createElement("strong");
      badge.textContent = (prompt.title || t("studio.health.active_banner", "Reminder")) + ": ";
      var msg = document.createElement("span");
      msg.textContent = prompt.message || "";
      left.append(badge, msg);

      var btns = document.createElement("div");
      btns.className = "ctrl";
      var snoozeBtn = document.createElement("button");
      snoozeBtn.type = "button";
      snoozeBtn.className = "btn sm primary";
      snoozeBtn.textContent = t("studio.health.snooze_5m", "Remind in 5 min");
      snoozeBtn.addEventListener("click", async function () {
        var res = await ctx.safeJson("studio_snooze_reminder", prompt.kind || "water", 5);
        if (alive && res && res.health) renderHealthBanner(res.health);
      });
      var disBtn = document.createElement("button");
      disBtn.type = "button";
      disBtn.className = "btn sm";
      disBtn.textContent = t("studio.health.dismiss", "Dismiss");
      disBtn.addEventListener("click", async function () {
        var res = await ctx.safeJson("studio_dismiss_reminder");
        if (alive && res && res.health) renderHealthBanner(res.health);
      });
      btns.append(snoozeBtn, disBtn);
      banner.append(left, btns);
      setHidden(banner, false);
    }

    function applyAppearanceFields(a) {
      if (!a) return;
      if (a.scale != null) {
        state.scale = Number(a.scale);
        if (qs("#skin-scale")) qs("#skin-scale").value = String(state.scale);
        if (qs("#skin-scale-val")) qs("#skin-scale-val").textContent = Math.round(state.scale * 100) + "%";
      }
      if (qs("#skin-flip")) qs("#skin-flip").checked = Boolean(a.flipH);
      if (qs("#skin-idle-op")) {
        qs("#skin-idle-op").value = String(a.idleOpacity != null ? a.idleOpacity : 1.0);
        if (qs("#skin-idle-op-val")) qs("#skin-idle-op-val").textContent = Number(qs("#skin-idle-op").value).toFixed(2);
      }
      if (qs("#skin-hover-op")) {
        qs("#skin-hover-op").value = String(a.hoverOpacity != null ? a.hoverOpacity : 1.0);
        if (qs("#skin-hover-op-val")) qs("#skin-hover-op-val").textContent = Number(qs("#skin-hover-op").value).toFixed(2);
      }
      if (qs("#skin-glow") && a.glowColor) qs("#skin-glow").value = a.glowColor;
      if (qs("#skin-ct")) qs("#skin-ct").checked = Boolean(a.clickThrough);
      if (qs("#skin-ct-mod") && a.clickThroughModifier) qs("#skin-ct-mod").value = a.clickThroughModifier;
      if (qs("#skin-walk")) qs("#skin-walk").checked = Boolean(a.walkEnabled);
      if (qs("#skin-sit")) qs("#skin-sit").checked = Boolean(a.sitEnabled);
      if (qs("#skin-drop") && a.dropMode) qs("#skin-drop").value = a.dropMode;
      if (qs("#skin-sleep") && a.idleSleepMin != null) qs("#skin-sleep").value = String(a.idleSleepMin);
      if (qs("#skin-muted")) qs("#skin-muted").checked = Boolean(a.soundMuted);
      if (qs("#skin-snd-vol")) {
        var v = a.soundVolume != null ? a.soundVolume : 0.7;
        qs("#skin-snd-vol").value = String(v);
        if (qs("#skin-snd-vol-val")) qs("#skin-snd-vol-val").textContent = Math.round(v * 100) + "%";
      }
      if (qs("#skin-sync-phone")) qs("#skin-sync-phone").checked = Boolean(a.syncToPhone);
      if (qs("#skin-pomo-en")) qs("#skin-pomo-en").checked = Boolean(a.pomodoroEnabled);
      if (qs("#skin-pomo-focus") && a.focusMin != null) qs("#skin-pomo-focus").value = String(a.focusMin);
      if (qs("#skin-pomo-break") && a.breakMin != null) qs("#skin-pomo-break").value = String(a.breakMin);
    }

    async function patchAppearance(patch) {
      if (!ctx.safeJson) return;
      var res = await ctx.safeJson("set_appearance", JSON.stringify(patch));
      if (res && res.error) ctx.toast(res.error, "error");
      else if (ctx.refreshState) await ctx.refreshState();
    }

    // #23 item 5: push drag-time appearance edits straight to the live desktop pet
    var liveScaleTimer = null;
    var liveAppearanceTimer = null;

    function previewScaleLive(val) {
      if (liveScaleTimer) clearTimeout(liveScaleTimer);
      liveScaleTimer = setTimeout(function () {
        liveScaleTimer = null;
        if (!alive || !ctx.safeJson) return;
        Promise.resolve(ctx.safeJson("set_pet_scale_quick", Number(val))).catch(function () {});
      }, 120);
    }

    function previewAppearanceLive(patch) {
      if (liveAppearanceTimer) clearTimeout(liveAppearanceTimer);
      liveAppearanceTimer = setTimeout(function () {
        liveAppearanceTimer = null;
        if (!alive) return;
        patchAppearance(patch);
      }, 160);
    }

    async function refreshPomodoroAndHealth() {
      if (!ctx.safeJson || !alive) return;
      try {
        var ps = await ctx.safeJson("get_pomodoro_state");
        if (alive && ps) {
          var labelEl = qs("#skin-pomo-status");
          if (labelEl) {
            var phaseTxt = (ps.phase || "idle") + (ps.remainingSec ? " (" + formatMmSs(ps.remainingSec) + ")" : "");
            labelEl.textContent = t("studio.skin.pomo_status", "Status: {phase}", { phase: phaseTxt });
          }
        }
        var hs = await ctx.safeJson("studio_get_health_state");
        if (alive && hs && !Array.isArray(hs)) renderHealthBanner(hs);
      } catch (_) {}
    }

    async function loadAll() {
      var errSlot = qs("#skin-error-slot");
      var skel = qs("#skin-skeleton-box");
      var mainBox = qs("#skin-studio-main");
      if (!ctx.safeJson) return;
      try {
        var boot = await ctx.safeJson("studio_get_bootstrap");
        if (!alive) return;
        if (boot && !Array.isArray(boot) && Array.isArray(boot.skins)) {
          state.locale = boot.locale || state.locale;
          state.skins = boot.skins || [];
          state.activeSkin = boot.activeSkin || null;
          state.selectedSkinId = boot.activeSkinId || (boot.activeSkin && boot.activeSkin.id) || "default";
          state.effects = boot.effects || state.effects;
          state.interactions = boot.interactions || state.interactions;
          state.probe = boot.probe || state.probe;
          state.rhythm = boot.rhythm || state.rhythm;
          state.slots = boot.slots || [];
          state.voices = boot.voices || [];
          applyAppearanceFields(boot.appearance);
          renderHealthBanner(boot.health);
        } else {
          // Fallback for minimal mock test harnesses
          var skins = await ctx.safeJson("list_skins");
          var appData = await ctx.safeJson("get_appearance");
          if (!alive) return;
          state.skins = Array.isArray(skins) ? skins : [];
          applyAppearanceFields(appData);
        }

        // Sync UI controls from loaded state
        if (qs("#fx-particles")) qs("#fx-particles").checked = state.effects.particles !== false;
        if (qs("#fx-glow")) qs("#fx-glow").value = state.effects.glowIntensity || "medium";
        if (qs("#fx-shadow")) qs("#fx-shadow").checked = state.effects.dropShadow !== false;
        if (qs("#int-gaze")) qs("#int-gaze").checked = state.interactions.gazeEnabled !== false;
        if (qs("#int-prox")) qs("#int-prox").value = state.interactions.proximityMode || "wave";
        if (qs("#probe-en")) qs("#probe-en").checked = Boolean(state.probe.enabled);
        if (qs("#probe-ratio")) {
          qs("#probe-ratio").value = String(state.probe.peekRatio != null ? state.probe.peekRatio : 0.45);
          if (qs("#probe-ratio-val")) qs("#probe-ratio-val").textContent = Math.round(Number(qs("#probe-ratio").value) * 100) + "%";
        }
        if (qs("#probe-delay") && state.probe.rehideDelaySec != null) qs("#probe-delay").value = String(state.probe.rehideDelaySec);
        if (qs("#probe-status-badge")) qs("#probe-status-badge").textContent = t("studio.probe.status", "Probe: {state}", { state: state.probe.state || "normal" });
        if (qs("#rhythm-en")) qs("#rhythm-en").checked = Boolean(state.rhythm.enabled);
        if (qs("#rhythm-sens")) {
          qs("#rhythm-sens").value = String(state.rhythm.sensitivity != null ? state.rhythm.sensitivity : 1.0);
          if (qs("#rhythm-sens-val")) qs("#rhythm-sens-val").textContent = Number(qs("#rhythm-sens").value).toFixed(1) + "x";
        }
        if (qs("#rhythm-status-badge")) {
          qs("#rhythm-status-badge").textContent = state.rhythm.enabled
            ? t("studio.rhythm.status_on", "Active · {backend}", { backend: state.rhythm.backend || "wasapi" })
            : t("studio.rhythm.status_off", "Off");
        }
        if (qs("#search-eng-sel") && boot && boot.search && boot.search.engine) {
          qs("#search-eng-sel").value = boot.search.engine;
        }
        if (boot && boot.health) {
          if (qs("#hlt-water-en")) qs("#hlt-water-en").checked = Boolean(boot.health.waterEnabled);
          if (qs("#hlt-water-min") && boot.health.waterIntervalMin) qs("#hlt-water-min").value = String(boot.health.waterIntervalMin);
          if (qs("#hlt-stretch-en")) qs("#hlt-stretch-en").checked = Boolean(boot.health.stretchEnabled);
          if (qs("#hlt-stretch-min") && boot.health.stretchIntervalMin) qs("#hlt-stretch-min").value = String(boot.health.stretchIntervalMin);
        }

        // Voices select
        var vpSel = qs("#vp-voice-sel");
        if (vpSel && typeof document !== "undefined") {
          vpSel.innerHTML = '<option value="">' + esc(t("studio.voice_profile.system_default", "Use Global Default")) + "</option>";
          state.voices.forEach(function (v) {
            var opt = document.createElement("option");
            opt.value = v.name || v.id || "";
            opt.textContent = v.name || v.id || "";
            vpSel.appendChild(opt);
          });
        }

        if (errSlot) errSlot.innerHTML = "";
        setHidden(skel, true);
        setHidden(mainBox, false);

        renderTagFilterOptions();
        renderSkinsGrid();
        renderSkinSelectors();
        await fetchSvgForState(state.selectedSkinId, "idle");
        await loadPersonaAndReactionsForSkin(state.selectedSkinId);
        initOrUpdatePreview();
        await refreshPomodoroAndHealth();
      } catch (err) {
        if (!alive) return;
        setHidden(skel, true);
        if (errSlot && ctx.renderError) {
          ctx.renderError(errSlot, (err && err.message) || String(err), loadAll);
        }
      }
    }

    // Bind navigation tabs & gallery filters
    qsa("[data-studio-tab]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        switchTab(btn.getAttribute("data-studio-tab") || "gallery");
      });
    });

    qsa("[data-skin-cat]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        state.category = btn.getAttribute("data-skin-cat") || "all";
        qsa("[data-skin-cat]").forEach(function (b) {
          if (b.classList && typeof b.classList.toggle === "function") {
            b.classList.toggle("active", b.getAttribute("data-skin-cat") === state.category);
          }
        });
        renderSkinsGrid();
      });
    });

    var searchInp = qs("#skin-search");
    if (searchInp) searchInp.addEventListener("input", function () {
      state.query = searchInp.value || "";
      renderSkinsGrid();
    });
    var tagSel = qs("#skin-tag-filter");
    if (tagSel) tagSel.addEventListener("change", function () {
      state.tag = tagSel.value || "";
      renderSkinsGrid();
    });

    // Header actions: import zip/folder, export blank template, refresh
    var btnZip = qs("#skin-btn-import-zip");
    if (btnZip) btnZip.addEventListener("click", async function () {
      var res = await ctx.safeJson("studio_import_dialog", "zip");
      if (res && res.ok) await refreshSkinsList();
      else if (res && res.error) ctx.toast(res.error, "error");
    });
    var btnDir = qs("#skin-btn-import-dir");
    if (btnDir) btnDir.addEventListener("click", async function () {
      var res = await ctx.safeJson("studio_import_dialog", "folder");
      if (res && res.ok) await refreshSkinsList();
      else if (res && res.error) ctx.toast(res.error, "error");
    });
    var btnTpl = qs("#skin-btn-export-tpl");
    if (btnTpl) btnTpl.addEventListener("click", async function () {
      var res = await ctx.safeJson("studio_export_template", "", "My Custom Pet");
      if (res && res.ok) ctx.toast(t("studio.skin.template_exported", "Exported: {path}", { path: res.path }), "success");
      else if (res && res.error) ctx.toast(res.error, "error");
    });
    var btnRefresh = qs("#skin-btn-refresh");
    if (btnRefresh) btnRefresh.addEventListener("click", loadAll);

    // Tab 2: Builder upload & live inspection
    var fileInp = qs("#bld-file");
    var isSheetCb = qs("#bld-is-sheet");
    if (isSheetCb) isSheetCb.addEventListener("change", function () {
      setHidden(qs("#bld-sheet-opts"), !isSheetCb.checked);
    });
    if (fileInp) {
      fileInp.addEventListener("change", function () {
        var f = fileInp.files && fileInp.files[0];
        if (!f) return;
        var api = getPreviewApi();
        if (api) {
          var v = api.validateClientFile({ name: f.name, size: f.size });
          if (!v.ok) {
            if (previewHandle) previewHandle.showError(v.error);
            ctx.toast(v.error, "error");
            return;
          }
        }
        if (typeof FileReader === "undefined") return;
        var reader = new FileReader();
        reader.onload = async function () {
          var dataUrl = String(reader.result || "");
          var insp = await ctx.safeJson("studio_inspect_asset", JSON.stringify({ filename: f.name, dataBase64: dataUrl }));
          if (!alive) return;
          var infoBox = qs("#bld-inspect-info");
          if (!insp || !insp.ok) {
            var errMsg = (insp && insp.error) || "Invalid or corrupt image file";
            if (previewHandle) previewHandle.showError(errMsg);
            if (infoBox) {
              infoBox.textContent = errMsg;
              setHidden(infoBox, false);
            }
            return;
          }
          if (previewHandle) previewHandle.clearError();
          state.stagedAsset = { filename: f.name, dataBase64: insp.dataUrl || dataUrl, info: insp };
          if (infoBox) {
            infoBox.textContent = f.name + " · " + insp.width + "×" + insp.height + " · " + String(insp.format || "").toUpperCase() + (insp.animated ? " (animated)" : "");
            setHidden(infoBox, false);
          }
          if (insp.suggestSpritesheet && isSheetCb) {
            isSheetCb.checked = true;
            setHidden(qs("#bld-sheet-opts"), false);
            if (qs("#bld-fw")) qs("#bld-fw").value = String(insp.suggestedFrameW || 48);
            if (qs("#bld-fh")) qs("#bld-fh").value = String(insp.suggestedFrameH || 48);
            if (qs("#bld-frames")) qs("#bld-frames").value = String(insp.suggestedFrames || 0);
          }
          var assignBtn = qs("#bld-assign-btn");
          if (assignBtn) assignBtn.disabled = false;

          var stName = (qs("#bld-state") || {}).value || "idle";
          if (previewHandle) {
            var previewAssetObj = (isSheetCb && isSheetCb.checked)
              ? {
                  type: "spritesheet",
                  dataUrl: insp.dataUrl || dataUrl,
                  frameW: Number((qs("#bld-fw") || {}).value || 48),
                  frameH: Number((qs("#bld-fh") || {}).value || 48),
                  fps: Number((qs("#bld-fps") || {}).value || 10),
                  frames: Number((qs("#bld-frames") || {}).value || 0),
                }
              : { type: "image", dataUrl: insp.dataUrl || dataUrl };
            previewHandle.update({ state: stName, overrideAsset: { state: stName, asset: previewAssetObj } });
          }
        };
        reader.readAsDataURL(f);
      });
    }

    function renderStagedStatesList() {
      var listBox = qs("#bld-staged-list");
      var createBtn = qs("#bld-create-btn");
      var keys = Object.keys(state.stagedStates);
      if (createBtn) createBtn.disabled = !state.stagedStates.idle;
      if (!listBox || typeof document === "undefined") return;
      listBox.innerHTML = "";
      if (!keys.length) {
        listBox.innerHTML = '<div class="muted">' + esc(t("studio.builder.staged_none", "No states staged yet.")) + "</div>";
        return;
      }
      keys.forEach(function (stName) {
        var entry = state.stagedStates[stName];
        var row = document.createElement("div");
        row.className = "row";
        var lbl = document.createElement("span");
        lbl.textContent = stName + " → " + (entry.filename || entry.type);
        var rmBtn = document.createElement("button");
        rmBtn.type = "button";
        rmBtn.className = "btn sm danger";
        rmBtn.textContent = "✕";
        rmBtn.addEventListener("click", function () {
          delete state.stagedStates[stName];
          renderStagedStatesList();
        });
        row.append(lbl, rmBtn);
        listBox.appendChild(row);
      });
    }

    var assignBtn = qs("#bld-assign-btn");
    if (assignBtn) assignBtn.addEventListener("click", function () {
      if (!state.stagedAsset) return;
      var stName = (qs("#bld-state") || {}).value || "idle";
      var asSheet = Boolean(isSheetCb && isSheetCb.checked);
      state.stagedStates[stName] = {
        type: asSheet ? "spritesheet" : "image",
        spritesheet: asSheet,
        filename: state.stagedAsset.filename,
        dataBase64: state.stagedAsset.dataBase64,
        frameW: Number((qs("#bld-fw") || {}).value || 48),
        frameH: Number((qs("#bld-fh") || {}).value || 48),
        fps: Number((qs("#bld-fps") || {}).value || 10),
        frames: Number((qs("#bld-frames") || {}).value || 0),
      };
      renderStagedStatesList();
    });

    var createPackBtn = qs("#bld-create-btn");
    if (createPackBtn) createPackBtn.addEventListener("click", async function () {
      var name = ((qs("#bld-name") || {}).value || "").trim() || "Custom Pet";
      var author = ((qs("#bld-author") || {}).value || "").trim() || "User";
      var tags = ((qs("#bld-tags") || {}).value || "").trim();
      var res = await ctx.safeJson("studio_create_skin_from_assets", JSON.stringify({
        name: name,
        author: author,
        tags: tags,
        states: state.stagedStates,
      }));
      if (res && res.ok) {
        ctx.toast(t("studio.builder.created_ok", "Installed: {name}", { name: name }), "success");
        state.stagedStates = {};
        renderStagedStatesList();
        await refreshSkinsList();
        switchTab("gallery");
      } else if (res && res.error) {
        ctx.toast(res.error, "error");
      }
    });

    // Tab 3: Reaction Mapping, Persona Quotes & Character Voice
    var reactSkinSel = qs("#react-skin-sel");
    if (reactSkinSel) reactSkinSel.addEventListener("change", function () {
      loadPersonaAndReactionsForSkin(reactSkinSel.value);
    });
    var reactSaveBtn = qs("#react-save-btn");
    if (reactSaveBtn) reactSaveBtn.addEventListener("click", async function () {
      var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
      var mapping = {};
      REACTION_EVENTS.forEach(function (evName) {
        var stEl = qs("[data-react-state='" + evName + "']");
        var sndEl = qs("[data-react-sound='" + evName + "']");
        mapping[evName] = {
          state: (stEl && stEl.value) || "idle",
          sound: (sndEl && sndEl.value.trim()) || "",
        };
      });
      var res = await ctx.safeJson("studio_set_reactions", pid, JSON.stringify(mapping));
      if (res && res.ok) ctx.toast(t("studio.reaction.saved", "Saved"), "success");
      else if (res && res.error) ctx.toast(res.error, "error");
    });
    var reactResetBtn = qs("#react-reset-btn");
    if (reactResetBtn) reactResetBtn.addEventListener("click", async function () {
      var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
      var res = await ctx.safeJson("studio_reset_reactions", pid);
      if (alive && res && res.ok) {
        renderReactionsPanel(res.reactions);
        ctx.toast(t("studio.reaction.reset_ok", "Reset to defaults"), "success");
      }
    });

    var pqCatSel = qs("#pq-cat-sel");
    var pqLocSel = qs("#pq-loc-sel");
    if (pqCatSel) pqCatSel.addEventListener("change", renderPersonaQuotesList);
    if (pqLocSel) pqLocSel.addEventListener("change", renderPersonaQuotesList);
    var pqAddBtn = qs("#pq-add-btn");
    if (pqAddBtn) pqAddBtn.addEventListener("click", async function () {
      var inp = qs("#pq-new-input");
      var text = (inp && inp.value.trim()) || "";
      if (!text) return;
      var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
      var cat = (pqCatSel && pqCatSel.value) || "idle";
      var loc = (pqLocSel && pqLocSel.value) || "zh-TW";
      var res = await ctx.safeJson("studio_add_persona_quote", pid, cat, text, loc);
      if (alive && res && res.ok) {
        if (inp) inp.value = "";
        state.personaQuotes = res.quotes || {};
        renderPersonaQuotesList();
      }
    });
    var pqTestBtn = qs("#pq-test-btn");
    if (pqTestBtn) pqTestBtn.addEventListener("click", async function () {
      var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
      var cat = (pqCatSel && pqCatSel.value) || "idle";
      var loc = (pqLocSel && pqLocSel.value) || "zh-TW";
      var res = await ctx.safeJson("studio_pick_persona_quote", pid, cat, loc);
      if (alive && res && res.quote) {
        if (previewHandle) previewHandle.showQuote(res.quote);
        ctx.toast(res.quote, "info");
      }
    });

    var vpRate = qs("#vp-rate");
    var vpPitch = qs("#vp-pitch");
    if (vpRate) vpRate.addEventListener("input", function () {
      if (qs("#vp-rate-val")) qs("#vp-rate-val").textContent = Number(vpRate.value).toFixed(2) + "x";
    });
    if (vpPitch) vpPitch.addEventListener("input", function () {
      if (qs("#vp-pitch-val")) qs("#vp-pitch-val").textContent = Number(vpPitch.value).toFixed(2) + "x";
    });
    var vpSaveBtn = qs("#vp-save-btn");
    if (vpSaveBtn) vpSaveBtn.addEventListener("click", async function () {
      var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
      var prof = {
        voiceName: (qs("#vp-voice-sel") && qs("#vp-voice-sel").value) || "",
        rate: Number((vpRate && vpRate.value) || 1.0),
        pitch: Number((vpPitch && vpPitch.value) || 1.0),
      };
      var res = await ctx.safeJson("studio_set_skin_voice", pid, JSON.stringify(prof));
      if (res && res.ok) ctx.toast(t("studio.voice_profile.saved", "Saved"), "success");
    });
    var vpTestBtn = qs("#vp-test-btn");
    if (vpTestBtn) vpTestBtn.addEventListener("click", async function () {
      var pid = (qs("#react-skin-sel") || {}).value || state.selectedSkinId;
      var res = await ctx.safeJson("studio_test_skin_voice", pid, "");
      if (res && res.sample && previewHandle) previewHandle.showQuote(res.sample);
    });

    // Tab 4: Multi-pet, interactions, probe, effects, rhythm, search
    var slotsCountSel = qs("#slots-count-sel");
    if (slotsCountSel) slotsCountSel.addEventListener("change", async function () {
      var res = await ctx.safeJson("studio_set_slots_count", Number(slotsCountSel.value));
      if (alive && res && res.ok && Array.isArray(res.slots)) {
        state.slots = res.slots;
        renderSlotsPanel();
      }
    });

    function saveInteractionsPatch(patch) {
      Object.assign(state.interactions, patch);
      initOrUpdatePreview();
      ctx.safeJson("studio_set_interactions", JSON.stringify(patch));
    }
    var intGaze = qs("#int-gaze");
    var intProx = qs("#int-prox");
    if (intGaze) intGaze.addEventListener("change", function () { saveInteractionsPatch({ gazeEnabled: Boolean(intGaze.checked) }); });
    if (intProx) intProx.addEventListener("change", function () { saveInteractionsPatch({ proximityMode: intProx.value }); });
    [["#int-btn-click", "click"], ["#int-btn-pet", "petting"], ["#int-btn-shake", "shake"]].forEach(function (pair) {
      var el = qs(pair[0]);
      if (el) el.addEventListener("click", async function () {
        var res = await ctx.safeJson("studio_trigger_interaction", pair[1], 1);
        if (previewHandle) previewHandle.triggerInteraction(pair[1], res && res.quote);
      });
    });

    function saveEffectsPatch(patch) {
      Object.assign(state.effects, patch);
      initOrUpdatePreview();
      ctx.safeJson("studio_set_effects", JSON.stringify(patch));
    }
    var fxParticles = qs("#fx-particles");
    var fxGlow = qs("#fx-glow");
    var fxShadow = qs("#fx-shadow");
    if (fxParticles) fxParticles.addEventListener("change", function () { saveEffectsPatch({ particles: Boolean(fxParticles.checked) }); });
    if (fxGlow) fxGlow.addEventListener("change", function () { saveEffectsPatch({ glowIntensity: fxGlow.value }); });
    if (fxShadow) fxShadow.addEventListener("change", function () { saveEffectsPatch({ dropShadow: Boolean(fxShadow.checked) }); });

    var probeEn = qs("#probe-en");
    var probeRatio = qs("#probe-ratio");
    var probeDelay = qs("#probe-delay");
    function saveProbePatch(patch) {
      Object.assign(state.probe, patch);
      initOrUpdatePreview();
      ctx.safeJson("studio_set_probe_config", JSON.stringify(patch)).then(function (res) {
        if (alive && res && res.probe && qs("#probe-status-badge")) {
          state.probe = res.probe;
          qs("#probe-status-badge").textContent = t("studio.probe.status", "Probe: {state}", { state: res.probe.state || "normal" });
        }
      }).catch(function () {});
    }
    if (probeEn) probeEn.addEventListener("change", function () { saveProbePatch({ enabled: Boolean(probeEn.checked), state: probeEn.checked ? "tucked_right" : "normal" }); });
    if (probeRatio) {
      probeRatio.addEventListener("input", function () {
        if (qs("#probe-ratio-val")) qs("#probe-ratio-val").textContent = Math.round(Number(probeRatio.value) * 100) + "%";
      });
      probeRatio.addEventListener("change", function () { saveProbePatch({ peekRatio: Number(probeRatio.value) }); });
    }
    if (probeDelay) probeDelay.addEventListener("change", function () { saveProbePatch({ rehideDelaySec: Number(probeDelay.value) }); });
    var probeSimBtn = qs("#probe-sim-btn");
    if (probeSimBtn) probeSimBtn.addEventListener("click", async function () {
      var res = await ctx.safeJson("studio_trigger_probe_notify");
      if (alive && res && res.probe) {
        state.probe = res.probe;
        if (qs("#probe-status-badge")) qs("#probe-status-badge").textContent = t("studio.probe.status", "Probe: {state}", { state: res.probe.state || "revealed_right" });
        initOrUpdatePreview();
      }
    });

    var rhythmEn = qs("#rhythm-en");
    var rhythmSens = qs("#rhythm-sens");
    function saveRhythmPatch(patch) {
      Object.assign(state.rhythm, patch);
      initOrUpdatePreview();
      ctx.safeJson("studio_set_rhythm_config", JSON.stringify(patch)).then(function (res) {
        if (alive && res && res.rhythm && qs("#rhythm-status-badge")) {
          state.rhythm = res.rhythm;
          qs("#rhythm-status-badge").textContent = res.rhythm.enabled
            ? (res.rhythm.available ? t("studio.rhythm.status_on", "Active · {backend}", { backend: res.rhythm.backend }) : t("studio.rhythm.status_degraded", "Silent fallback ({backend})", { backend: res.rhythm.backend || "none" }))
            : t("studio.rhythm.status_off", "Off");
        }
      }).catch(function () {});
    }
    if (rhythmEn) rhythmEn.addEventListener("change", function () { saveRhythmPatch({ enabled: Boolean(rhythmEn.checked) }); });
    if (rhythmSens) {
      rhythmSens.addEventListener("input", function () {
        if (qs("#rhythm-sens-val")) qs("#rhythm-sens-val").textContent = Number(rhythmSens.value).toFixed(1) + "x";
      });
      rhythmSens.addEventListener("change", function () { saveRhythmPatch({ sensitivity: Number(rhythmSens.value) }); });
    }
    var rhythmTestBtn = qs("#rhythm-test-btn");
    if (rhythmTestBtn) rhythmTestBtn.addEventListener("click", function () {
      state.rhythm.enabled = true;
      state.rhythm.frame = { active: true, swayDeg: 6, headphones: true };
      if (rhythmEn) rhythmEn.checked = true;
      initOrUpdatePreview();
    });

    var searchEngSel = qs("#search-eng-sel");
    if (searchEngSel) searchEngSel.addEventListener("change", function () {
      ctx.safeJson("studio_set_search_config", searchEngSel.value);
    });

    // Tab 5: Appearance, Behaviors, Sounds, Health & Pomodoro
    var scaleInp = qs("#skin-scale");
    if (scaleInp) {
      scaleInp.addEventListener("input", function () {
        var val = Number(scaleInp.value);
        state.scale = val;
        if (qs("#skin-scale-val")) qs("#skin-scale-val").textContent = Math.round(val * 100) + "%";
        if (previewHandle) previewHandle.setScale(val);
        previewScaleLive(val);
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
    if (glowInp) {
      glowInp.addEventListener("input", function () { previewAppearanceLive({ glowColor: glowInp.value }); });
      glowInp.addEventListener("change", function () { patchAppearance({ glowColor: glowInp.value }); });
    }
    var glowAuto = qs("#skin-glow-auto");
    if (glowAuto) glowAuto.addEventListener("click", function () { patchAppearance({ glowColor: "" }); });

    [
      ["#skin-flip", "flipH"],
      ["#skin-ct", "clickThrough"],
      ["#skin-walk", "walkEnabled"],
      ["#skin-sit", "sitEnabled"],
      ["#skin-muted", "soundMuted"],
      ["#skin-sync-phone", "syncToPhone"],
      ["#skin-pomo-en", "pomodoroEnabled"],
    ].forEach(function (pair) {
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

    function saveHealthFields() {
      var patch = {
        waterEnabled: Boolean(qs("#hlt-water-en") && qs("#hlt-water-en").checked),
        waterIntervalMin: Number((qs("#hlt-water-min") && qs("#hlt-water-min").value) || 45),
        stretchEnabled: Boolean(qs("#hlt-stretch-en") && qs("#hlt-stretch-en").checked),
        stretchIntervalMin: Number((qs("#hlt-stretch-min") && qs("#hlt-stretch-min").value) || 30),
      };
      ctx.safeJson("studio_set_health_config", JSON.stringify(patch));
    }
    ["#hlt-water-en", "#hlt-water-min", "#hlt-stretch-en", "#hlt-stretch-min"].forEach(function (sel) {
      var el = qs(sel);
      if (el) el.addEventListener("change", saveHealthFields);
    });
    var waterTestBtn = qs("#hlt-water-test");
    if (waterTestBtn) waterTestBtn.addEventListener("click", async function () {
      var res = await ctx.safeJson("studio_trigger_health_test", "water");
      if (alive && res && res.health) renderHealthBanner(res.health);
    });
    var stretchTestBtn = qs("#hlt-stretch-test");
    if (stretchTestBtn) stretchTestBtn.addEventListener("click", async function () {
      var res = await ctx.safeJson("studio_trigger_health_test", "stretch");
      if (alive && res && res.health) renderHealthBanner(res.health);
    });

    var focusInp = qs("#skin-pomo-focus");
    if (focusInp) focusInp.addEventListener("change", function () { patchAppearance({ focusMin: Number(focusInp.value) }); });
    var breakInp = qs("#skin-pomo-break");
    if (breakInp) breakInp.addEventListener("change", function () { patchAppearance({ breakMin: Number(breakInp.value) }); });
    [["#skin-pomo-start", "start"], ["#skin-pomo-skip", "skip"], ["#skin-pomo-reset", "reset"]].forEach(function (pair) {
      var el = qs(pair[0]);
      if (el) el.addEventListener("click", async function () {
        await ctx.safeJson("pomodoro_action", pair[1]);
        if (alive) await refreshPomodoroAndHealth();
      });
    });

    ensurePreviewScriptLoaded(function () {
      if (alive) initOrUpdatePreview();
    });
    loadAll();
    regInterval(refreshPomodoroAndHealth, 5000);

    return function unmount() {
      alive = false;
      for (var i = 0; i < timers.length; i++) {
        clearInterval(timers[i]);
      }
      timers = [];
      if (liveScaleTimer) { clearTimeout(liveScaleTimer); liveScaleTimer = null; }
      if (liveAppearanceTimer) { clearTimeout(liveAppearanceTimer); liveAppearanceTimer = null; }
      if (previewHandle && typeof previewHandle.destroy === "function") {
        previewHandle.destroy();
        previewHandle = null;
      }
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
