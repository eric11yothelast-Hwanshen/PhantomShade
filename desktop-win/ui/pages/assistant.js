/* PhantomShade v0.8.0 — Optional BYOK AI Assistant Page & Safe Markdown Renderer (#45) */
(function (root, factory) {
  var exported = factory(root);
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }
  if (root) {
    root.PhantomMarkdown = {
      escapeHtml: exported.escapeHtml,
      highlightCodeBlock: exported.highlightCodeBlock,
      renderChatMarkdown: exported.renderChatMarkdown,
    };
    if (root.PhantomApp && typeof root.PhantomApp.registerPage === "function") {
      root.PhantomApp.registerPage("assistant", exported);
    }
  }
})(typeof window !== "undefined" ? window : globalThis, function (root) {
  "use strict";

  var CODE_TOKEN_RE = /(&quot;(?:(?!&quot;)[^\n])*?&quot;|&#39;(?:(?!&#39;)[^\n])*?&#39;)|(&(?:amp|lt|gt|quot|#39);)|(\/\/[^\n]*|#[^\n]*)|\b(const|let|var|function|return|if|else|for|while|switch|case|break|continue|class|extends|import|from|export|default|async|await|try|catch|finally|throw|new|def|elif|pass|with|as|lambda|yield|pub|fn|struct|impl|val|fun|object|true|false|null|None|True|False)\b|\b(\d+(?:\.\d+)?)\b/g;

  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function highlightCodeBlock(escapedCode, lang) {
    // Single-pass tokenizer on pre-escaped HTML so tags and entities (e.g. &#39;) are never corrupted
    return String(escapedCode || "").replace(CODE_TOKEN_RE, function (m, strTok, entTok, cmtTok, kwTok, numTok) {
      if (strTok) return '<span class="md-str">' + strTok + "</span>";
      if (entTok) return entTok;
      if (cmtTok) return '<span class="md-cmt">' + cmtTok + "</span>";
      if (kwTok) return '<span class="md-kw">' + kwTok + "</span>";
      if (numTok) return '<span class="md-num">' + numTok + "</span>";
      return m;
    });
  }

  function renderChatMarkdown(md, copyLabel) {
    var copyText = escapeHtml(copyLabel || "Copy");
    var escaped = escapeHtml(md || "");
    var codeBlocks = [];

    // 1. Extract fenced code blocks first
    var withTokens = escaped.replace(/```([A-Za-z0-9_+-]*)[ \t]*\r?\n([\s\S]*?)```/g, function (_m, lang, body) {
      var cleanLang = String(lang || "text").replace(/[^A-Za-z0-9_+-]/g, "") || "text";
      var trimmed = String(body || "").replace(/\r?\n$/, "");
      var rawPlain = trimmed
        .replace(/&#39;/g, "'")
        .replace(/&quot;/g, '"')
        .replace(/&gt;/g, ">")
        .replace(/&lt;/g, "<")
        .replace(/&amp;/g, "&");
      var idx = codeBlocks.length;
      codeBlocks.push(
        '<div class="md-code-wrap" style="border:1px solid var(--border);border-radius:8px;overflow:hidden;margin:6px 0;background:var(--code-bg);">' +
          '<div class="md-code-head" style="display:flex;align-items:center;justify-content:space-between;padding:4px 10px;border-bottom:1px solid var(--border);font-size:11px;color:var(--text-muted);">' +
            '<span class="mono">' + cleanLang + "</span>" +
            '<button type="button" class="btn sm md-copy-btn" data-code="' + escapeHtml(rawPlain) + '">' + copyText + "</button>" +
          "</div>" +
          '<pre class="mono" style="margin:0;padding:10px;overflow-x:auto;white-space:pre-wrap;word-break:break-word;"><code>' +
            highlightCodeBlock(trimmed, cleanLang) +
          "</code></pre>" +
        "</div>"
      );
      return "\u0000CODEBLOCK" + idx + "\u0000";
    });

    function inlineFmt(text) {
      return text
        .replace(/`([^`\n]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*\n]+)\*/g, "<em>$1</em>")
        .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    }

    var lines = withTokens.split(/\r?\n/);
    var out = [];
    var listTag = "";

    function closeList() {
      if (listTag) {
        out.push("</" + listTag + ">");
        listTag = "";
      }
    }

    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      var tokMatch = line.match(/^\u0000CODEBLOCK(\d+)\u0000$/);
      if (tokMatch) {
        closeList();
        out.push(codeBlocks[Number(tokMatch[1])] || "");
        continue;
      }
      var mHead = line.match(/^(#{1,4})\s+(.+)$/);
      var mUl = line.match(/^\s*[-*]\s+(.+)$/);
      var mOl = line.match(/^\s*\d+\.\s+(.+)$/);
      if (mHead) {
        closeList();
        var tag = mHead[1].length <= 2 ? "h3" : "h4";
        out.push("<" + tag + ">" + inlineFmt(mHead[2]) + "</" + tag + ">");
      } else if (mUl) {
        if (listTag !== "ul") {
          closeList();
          listTag = "ul";
          out.push('<ul style="padding-left:18px;margin:4px 0;">');
        }
        out.push("<li>" + inlineFmt(mUl[1]) + "</li>");
      } else if (mOl) {
        if (listTag !== "ol") {
          closeList();
          listTag = "ol";
          out.push('<ol style="padding-left:18px;margin:4px 0;">');
        }
        out.push("<li>" + inlineFmt(mOl[1]) + "</li>");
      } else {
        closeList();
        if (line.trim()) {
          // Restore inline code block token if present within line
          var replaced = inlineFmt(line).replace(/\u0000CODEBLOCK(\d+)\u0000/g, function (_m, id) {
            return codeBlocks[Number(id)] || "";
          });
          out.push("<div>" + replaced + "</div>");
        } else {
          out.push("<br/>");
        }
      }
    }
    closeList();
    return out.join("");
  }

  function renderByokCard(cfg, presets, t, collapsed) {
    var c = cfg || {};
    var prov = c.provider || "none";
    var presetBtns = Object.keys(presets || {}).map(function (pid) {
      var p = presets[pid];
      return (
        '<button type="button" class="btn sm opt ai-preset-btn' + (prov === pid ? " active" : "") + '" data-preset="' + escapeHtml(pid) + '">' +
          escapeHtml(t("chat.provider_" + pid, p.name || pid)) +
        "</button>"
      );
    }).join("");

    var bodyCls = collapsed ? " hidden" : "";
    var savedKeyNote = c.hasApiKey
      ? '<span class="badge ok">' + escapeHtml(t("chat.apikey_saved", "Saved key: {masked}", { masked: c.maskedApiKey || "***" })) + "</span>"
      : "";

    return (
      '<div class="card' + bodyCls + '" id="ai-byok-card">' +
      '  <div class="card-head">' +
      '    <div><h3>' + escapeHtml(t("chat.guide_title", "Optional BYOK AI Assistant Setup")) + "</h3>" +
      '    <p class="muted">' + escapeHtml(t("chat.guide_desc", "Enter your own OpenAI-compatible API endpoint or local Ollama URL.")) + "</p></div>" +
      savedKeyNote +
      "  </div>" +
      '  <div class="surface-note"><span class="muted">🔒 ' + escapeHtml(t("chat.privacy_note", "Stored locally with DPAPI encryption in ai_byok.json.")) + "</span></div>" +
      '  <div class="row"><div class="row-label"><strong>' + escapeHtml(t("chat.provider_label", "Provider Preset")) + '</strong></div><div class="ctrl">' + presetBtns + "</div></div>" +
      '  <div class="row"><div class="row-label"><label for="ai-endpoint">' + escapeHtml(t("chat.endpoint_label", "API Base URL")) + '</label></div><div class="ctrl grow"><input id="ai-endpoint" type="text" style="flex:1;min-width:220px;" value="' + escapeHtml(c.endpoint || "") + '" placeholder="' + escapeHtml(t("chat.endpoint_placeholder", "https://api.openai.com/v1")) + '" /></div></div>' +
      '  <div class="row"><div class="row-label"><label for="ai-model">' + escapeHtml(t("chat.model_label", "Model Name")) + '</label></div><div class="ctrl grow"><input id="ai-model" type="text" style="flex:1;min-width:200px;" value="' + escapeHtml(c.model || "") + '" placeholder="' + escapeHtml(t("chat.model_placeholder", "gpt-4o-mini")) + '" /></div></div>' +
      '  <div class="row"><div class="row-label"><label for="ai-apikey">' + escapeHtml(t("chat.apikey_label", "API Key (encrypted at rest)")) + '</label></div><div class="ctrl grow"><input id="ai-apikey" type="password" style="flex:1;min-width:200px;background:var(--surface-elevated);color:var(--text-primary);border:1px solid var(--border);border-radius:8px;padding:6px 10px;" value="" placeholder="' + escapeHtml(t("chat.apikey_placeholder", "Leave blank to keep saved key")) + '" /><button id="ai-clear-key" type="button" class="btn sm">' + escapeHtml(t("chat.btn_clear_key", "Clear Key")) + "</button></div></div>" +
      '  <div class="row"><div class="row-label"><label for="ai-sys-prompt">' + escapeHtml(t("chat.system_prompt_label", "System Prompt (optional)")) + '</label></div><div class="ctrl grow"><input id="ai-sys-prompt" type="text" style="flex:1;min-width:220px;" value="' + escapeHtml(c.systemPrompt || "") + '" placeholder="' + escapeHtml(t("chat.system_prompt_placeholder", "Concise desktop assistant")) + '" /></div></div>' +
      '  <div class="row"><div class="row-label"><label for="ai-temp">' + escapeHtml(t("chat.temperature_label", "Temperature")) + '</label></div><div class="ctrl"><input id="ai-temp" type="range" min="0" max="2" step="0.1" value="' + escapeHtml(c.temperature != null ? c.temperature : 0.7) + '" /><span id="ai-temp-val" class="mono">' + escapeHtml(c.temperature != null ? c.temperature : 0.7) + "</span></div></div>" +
      '  <div class="row"><div class="row-label"><label for="ai-enabled">' + escapeHtml(t("chat.enabled_label", "Enable AI Assistant")) + '</label></div><div class="ctrl"><input id="ai-enabled" type="checkbox"' + (c.enabled ? " checked" : "") + ' /></div></div>' +
      '  <div class="ctrl">' +
      '    <button id="ai-test-btn" type="button" class="btn">' + escapeHtml(t("chat.btn_test", "Test Connection")) + "</button>" +
      '    <button id="ai-save-btn" type="button" class="btn primary">' + escapeHtml(t("chat.btn_save", "Save & Enable")) + "</button>" +
      '    <span id="ai-test-status" class="muted"></span>' +
      "  </div>" +
      "</div>"
    );
  }

  function renderPage(ctx) {
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    return (
      '<div class="page-header">' +
      '  <div><h1 class="page-title">' + escapeHtml(t("chat.page_title", "AI Assistant (BYOK)")) + "</h1>" +
      '  <p class="page-subtitle">' + escapeHtml(t("chat.page_subtitle", "Zero default cloud endpoints · Local DPAPI key encryption · Markdown & SSE streaming")) + "</p></div>" +
      '  <div class="ctrl">' +
      '    <span id="ai-status-badge" class="badge">' + escapeHtml(t("chat.byok_badge_off", "BYOK: Not Configured")) + "</span>" +
      '    <button id="ai-toggle-cfg" type="button" class="btn sm">' + escapeHtml(t("chat.btn_settings", "Endpoint Settings")) + "</button>" +
      '    <button id="ai-pop-floating" type="button" class="btn sm">' + escapeHtml(t("chat.btn_floating", "Pop-out Floating Chat")) + "</button>" +
      '    <button id="ai-clear-chat" type="button" class="btn sm">' + escapeHtml(t("chat.btn_clear", "Clear Chat")) + "</button>" +
      "  </div>" +
      "</div>" +
      '<div id="ai-stage-body">' +
      '  <div class="skeleton-wrap"><div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div></div>' +
      "</div>"
    );
  }

  function mountPage(rootEl, ctx) {
    var alive = true;
    var pollTimer = null;
    var presets = {};
    var chatState = null;
    var showCfg = false;
    var selectedProvider = "none";
    var t = ctx && typeof ctx.t === "function" ? ctx.t : function (_k, fb) { return fb || ""; };
    var qs = function (sel) { return rootEl && typeof rootEl.querySelector === "function" ? rootEl.querySelector(sel) : null; };

    function stopPoll() {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    }

    function startPollIfNeeded() {
      if (chatState && chatState.streaming && !pollTimer) {
        pollTimer = setInterval(async function () {
          if (!alive) { stopPoll(); return; }
          try {
            var next = await ctx.safeJson("chat_get_state", 0);
            if (!alive || !next) return;
            chatState = next;
            renderMessagesOnly();
            if (!chatState.streaming) stopPoll();
          } catch (_) {
            stopPoll();
          }
        }, 250);
      } else if (!chatState || !chatState.streaming) {
        stopPoll();
      }
    }

    function wireCodeCopyButtons(scopeEl) {
      if (!scopeEl || typeof scopeEl.querySelectorAll !== "function") return;
      scopeEl.querySelectorAll(".md-copy-btn").forEach(function (btn) {
        btn.addEventListener("click", async function () {
          var code = btn.getAttribute("data-code") || "";
          await ctx.safeCall("copy_text", code);
          btn.textContent = t("chat.btn_copied", "Copied");
          setTimeout(function () { if (alive) btn.textContent = t("chat.btn_copy_code", "Copy"); }, 1200);
        });
      });
    }

    function renderMessagesOnly() {
      var listEl = qs("#ai-msg-list");
      var sendBtn = qs("#ai-send-btn");
      var stopBtn = qs("#ai-stop-btn");
      if (!listEl || !chatState) return;
      var msgs = Array.isArray(chatState.messages) ? chatState.messages : [];
      if (!msgs.length) {
        listEl.innerHTML = '<div class="muted" style="padding:18px;text-align:center;">' + escapeHtml(t("chat.empty_history", "No messages yet.")) + "</div>";
      } else {
        var html = "";
        msgs.forEach(function (m) {
          var isUser = m.role === "user";
          var roleLbl = isUser ? t("chat.role_user", "You") : t("chat.role_assistant", "Assistant");
          var bubbleStyle = isUser
            ? "align-self:flex-end;background:var(--selected-bg);border:1px solid var(--accent);max-width:82%;"
            : "align-self:flex-start;background:var(--surface-elevated);border:1px solid var(--border);max-width:92%;";
          var bodyHtml = isUser
            ? '<div style="white-space:pre-wrap;">' + escapeHtml(m.content || "") + "</div>"
            : renderChatMarkdown(m.content || (m.status === "streaming" ? t("chat.streaming", "Streaming…") : ""), t("chat.btn_copy_code", "Copy"));
          var errHtml = "";
          if (m.status === "error") {
            errHtml =
              '<div class="surface-note" style="border-color:var(--error);margin-top:6px;">' +
              '  <span style="color:var(--error);">' + escapeHtml(t("chat.err_offline", "Unable to reach endpoint: {error}", { error: m.error || "Unknown error" })) + "</span>" +
              '  <button type="button" class="btn sm ai-retry-btn">' + escapeHtml(t("chat.btn_retry", "Retry")) + "</button>" +
              "</div>";
          } else if (m.status === "cancelled") {
            errHtml = '<div class="muted" style="margin-top:4px;">' + escapeHtml(t("chat.cancelled", "Cancelled")) + "</div>";
          }
          html +=
            '<div class="card" style="padding:10px 12px;gap:6px;' + bubbleStyle + '">' +
            '  <div class="card-head"><strong style="font-size:12px;color:var(--accent-text);">' + escapeHtml(roleLbl) + (m.model ? ' <span class="muted mono">' + escapeHtml(m.model) + "</span>" : "") + "</strong></div>" +
            '  <div>' + bodyHtml + "</div>" +
            errHtml +
            "</div>";
        });
        listEl.innerHTML = html;
        wireCodeCopyButtons(listEl);
        listEl.querySelectorAll(".ai-retry-btn").forEach(function (btn) {
          btn.addEventListener("click", async function () {
            var res = await ctx.safeJson("chat_retry_last");
            if (res && res.state) {
              chatState = res.state;
              renderMessagesOnly();
              startPollIfNeeded();
            }
          });
        });
        if (typeof listEl.scrollTop === "number" && typeof listEl.scrollHeight === "number") {
          listEl.scrollTop = listEl.scrollHeight;
        }
      }
      if (sendBtn) sendBtn.disabled = Boolean(chatState.streaming);
      if (stopBtn && stopBtn.classList) stopBtn.classList.toggle("hidden", !chatState.streaming);
    }

    function renderWorkspace() {
      var body = qs("#ai-stage-body");
      var badge = qs("#ai-status-badge");
      if (!body || !chatState) return;
      var cfg = chatState.config || {};
      var configured = Boolean(chatState.configured);
      selectedProvider = cfg.provider || "none";

      if (badge) {
        badge.className = "badge " + (configured ? "ok" : "warn");
        badge.textContent = configured
          ? t("chat.byok_badge_on", "BYOK: Ready ({provider})", { provider: cfg.provider || "custom" })
          : t("chat.byok_badge_off", "BYOK: Not Configured");
      }

      var collapseByok = configured && !showCfg;
      var html = renderByokCard(cfg, presets, t, collapseByok);
      if (configured) {
        html +=
          '<div class="card" style="gap:10px;">' +
          '  <div id="ai-msg-list" style="display:flex;flex-direction:column;gap:10px;max-height:420px;overflow-y:auto;padding-right:4px;"></div>' +
          '  <div class="ctrl" style="align-items:stretch;">' +
          '    <textarea id="ai-prompt-input" rows="2" style="flex:1;min-width:220px;background:var(--surface-elevated);color:var(--text-primary);border:1px solid var(--border);border-radius:8px;padding:8px 10px;resize:vertical;font-family:inherit;" placeholder="' + escapeHtml(t("chat.input_placeholder", "Ask a question…")) + '"></textarea>' +
          '    <button id="ai-send-btn" type="button" class="btn primary">' + escapeHtml(t("chat.btn_send", "Send")) + "</button>" +
          '    <button id="ai-stop-btn" type="button" class="btn danger hidden">' + escapeHtml(t("chat.btn_stop", "Stop")) + "</button>" +
          "  </div>" +
          "</div>";
      }
      body.innerHTML = html;

      // Wire BYOK controls
      if (rootEl && typeof rootEl.querySelectorAll === "function") {
        rootEl.querySelectorAll(".ai-preset-btn").forEach(function (btn) {
          btn.addEventListener("click", function () {
            var pid = btn.getAttribute("data-preset") || "openai_compat";
            selectedProvider = pid;
            var p = presets[pid];
            if (p) {
              if (qs("#ai-endpoint")) qs("#ai-endpoint").value = p.endpoint || "";
              if (qs("#ai-model")) qs("#ai-model").value = p.model || "";
              if (qs("#ai-enabled")) qs("#ai-enabled").checked = true;
            }
            rootEl.querySelectorAll(".ai-preset-btn").forEach(function (b) {
              if (b.classList) b.classList.toggle("active", b === btn);
            });
          });
        });
      }

      if (qs("#ai-temp")) qs("#ai-temp").addEventListener("input", function () {
        if (qs("#ai-temp-val")) qs("#ai-temp-val").textContent = qs("#ai-temp").value;
      });

      function gatherPatch() {
        return {
          provider: selectedProvider === "none" ? "openai_compat" : selectedProvider,
          endpoint: qs("#ai-endpoint") ? qs("#ai-endpoint").value.trim() : "",
          model: qs("#ai-model") ? qs("#ai-model").value.trim() : "",
          apiKey: qs("#ai-apikey") ? qs("#ai-apikey").value.trim() : "",
          systemPrompt: qs("#ai-sys-prompt") ? qs("#ai-sys-prompt").value : "",
          temperature: qs("#ai-temp") ? Number(qs("#ai-temp").value) : 0.7,
          enabled: Boolean(qs("#ai-enabled") && qs("#ai-enabled").checked),
        };
      }

      if (qs("#ai-save-btn")) qs("#ai-save-btn").addEventListener("click", async function () {
        var res = await ctx.safeJson("ai_save_config", JSON.stringify(gatherPatch()));
        if (!alive) return;
        if (res && res.ok) {
          showCfg = false;
          ctx.toast(t("chat.saved_ok", "BYOK settings saved"), "success");
          await loadState();
        } else {
          ctx.toast((res && res.error) || t("common.error", "Error"), "error");
        }
      });

      if (qs("#ai-clear-key")) qs("#ai-clear-key").addEventListener("click", async function () {
        await ctx.safeJson("ai_clear_api_key");
        if (alive) await loadState();
      });

      if (qs("#ai-test-btn")) qs("#ai-test-btn").addEventListener("click", async function () {
        await ctx.safeJson("ai_save_config", JSON.stringify(gatherPatch()));
        var res = await ctx.safeJson("ai_test_connection");
        if (!alive) return;
        var stEl = qs("#ai-test-status");
        if (res && res.ok) {
          if (stEl) stEl.textContent = t("chat.test_ok", "Connection OK ({ms} ms)", { ms: res.latencyMs || 0 });
        } else {
          if (stEl) stEl.textContent = t("chat.test_fail", "Connection failed: {error}", { error: (res && res.error) || "error" });
        }
      });

      if (configured) {
        renderMessagesOnly();
        startPollIfNeeded();

        async function doSend() {
          var inp = qs("#ai-prompt-input");
          var txt = inp ? inp.value.trim() : "";
          if (!txt) return;
          if (inp) inp.value = "";
          var res = await ctx.safeJson("chat_send_message", txt);
          if (!alive) return;
          if (res && res.ok && res.state) {
            chatState = res.state;
            renderMessagesOnly();
            startPollIfNeeded();
          } else {
            ctx.toast((res && res.error) || t("common.error", "Error"), "error");
          }
        }

        if (qs("#ai-send-btn")) qs("#ai-send-btn").addEventListener("click", doSend);
        if (qs("#ai-prompt-input")) qs("#ai-prompt-input").addEventListener("keydown", function (ev) {
          if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            doSend();
          }
        });
        if (qs("#ai-stop-btn")) qs("#ai-stop-btn").addEventListener("click", async function () {
          await ctx.safeJson("chat_cancel_stream");
          await loadState();
        });
      }
    }

    async function loadState() {
      var body = qs("#ai-stage-body");
      try {
        var pair = await Promise.all([
          ctx.safeJson("ai_get_presets"),
          ctx.safeJson("chat_get_state", 0),
        ]);
        if (!alive) return;
        presets = (pair && pair[0]) || {};
        chatState = (pair && pair[1]) || { configured: false, config: {}, messages: [] };
        renderWorkspace();
      } catch (err) {
        if (!alive) return;
        if (ctx.renderError && body) {
          ctx.renderError(body, err.message || String(err), loadState);
        }
      }
    }

    if (qs("#ai-toggle-cfg")) qs("#ai-toggle-cfg").addEventListener("click", function () {
      showCfg = !showCfg;
      renderWorkspace();
    });
    if (qs("#ai-pop-floating")) qs("#ai-pop-floating").addEventListener("click", async function () {
      await ctx.safeJson("open_floating_chat");
    });
    if (qs("#ai-clear-chat")) qs("#ai-clear-chat").addEventListener("click", async function () {
      await ctx.safeJson("chat_clear_history");
      if (alive) await loadState();
    });

    loadState();

    return function unmount() {
      alive = false;
      stopPoll();
    };
  }

  return {
    id: "assistant",
    order: 15,
    icon: "🤖",
    titleKey: "chat.nav_title",
    title: "AI Assistant",
    escapeHtml: escapeHtml,
    highlightCodeBlock: highlightCodeBlock,
    renderChatMarkdown: renderChatMarkdown,
    render: renderPage,
    mount: mountPage,
  };
});
