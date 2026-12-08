/* PhantomShade Shared JS Bridge (Contract C2 / #76 / #89 / #90 / #96)
 *
 * - Dual bridge readiness guard: 100ms polling (10s max) + `pywebviewready` event
 * - Per-call 8s timeout + up to 3 automatic retries
 * - Friendly Toast notification + Retry UI helpers (never silent blank screen)
 * - Global window.onerror / unhandledrejection -> api.log_front_error()
 */
(function (root, factory) {
  var exported = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = exported;
  }
  if (root) {
    root.PhantomBridge = exported;
    root.safeBridgeCall = exported.safeBridgeCall;
    root.safeBridgeJson = exported.safeBridgeJson;
  }
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  var DEFAULT_POLL_MS = 100;
  var DEFAULT_READY_TIMEOUT_MS = 10000;
  var DEFAULT_CALL_TIMEOUT_MS = 8000;
  var DEFAULT_MAX_RETRIES = 3;

  var _loggingFrontError = false;
  var _hooksInstalled = false;
  var _toastHandler = null;

  function _defaultGetApi() {
    if (typeof window !== "undefined" && window.pywebview && window.pywebview.api) {
      return window.pywebview.api;
    }
    return null;
  }

  function _tr(key, fallback, vars) {
    var txt = fallback;
    if (typeof window !== "undefined" && window.PhantomI18n && typeof window.PhantomI18n.t === "function") {
      txt = window.PhantomI18n.t(key, fallback, vars);
    } else if (vars && typeof txt === "string") {
      Object.keys(vars).forEach(function (k) {
        txt = txt.replace(new RegExp("\\{" + k + "\\}", "g"), String(vars[k]));
      });
    }
    return txt;
  }

  function setToastHandler(fn) {
    _toastHandler = typeof fn === "function" ? fn : null;
  }

  function showToast(message, level) {
    var msg = String(message || "");
    if (!msg) return;
    if (_toastHandler) {
      try {
        _toastHandler(msg, level || "info");
        return;
      } catch (_) {}
    }
    if (typeof document === "undefined") return;
    var box = document.getElementById("spa-toast-container");
    if (!box) {
      box = document.createElement("div");
      box.id = "spa-toast-container";
      box.className = "spa-toast-container";
      document.body && document.body.appendChild(box);
    }
    var el = document.createElement("div");
    el.className = "spa-toast spa-toast-" + (level || "info");
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(function () {
      if (el.parentNode) el.parentNode.removeChild(el);
    }, 4200);
  }

  function logFrontError(source, message, stack, getApiFn) {
    if (_loggingFrontError) return Promise.resolve(false);
    var getter = typeof getApiFn === "function" ? getApiFn : _defaultGetApi;
    var api = getter();
    if (!api || typeof api.log_front_error !== "function") {
      return Promise.resolve(false);
    }
    _loggingFrontError = true;
    try {
      var res = api.log_front_error(
        String(source || "ui"),
        String(message || "unknown error"),
        String(stack || "")
      );
      return Promise.resolve(res)
        .catch(function () { return false; })
        .finally(function () { _loggingFrontError = false; });
    } catch (_) {
      _loggingFrontError = false;
      return Promise.resolve(false);
    }
  }

  function waitForBridge(opts) {
    var o = opts || {};
    var getApi = typeof o.getApi === "function" ? o.getApi : _defaultGetApi;
    var pollMs = o.pollIntervalMs != null ? Number(o.pollIntervalMs) : DEFAULT_POLL_MS;
    var readyTimeoutMs = o.readyTimeoutMs != null ? Number(o.readyTimeoutMs) : DEFAULT_READY_TIMEOUT_MS;
    var setTimer = o.setTimeoutFn || setTimeout;
    var clearTimer = o.clearTimeoutFn || clearTimeout;

    var immediate = getApi();
    if (immediate) return Promise.resolve(immediate);

    return new Promise(function (resolve, reject) {
      var settled = false;
      var pollTimer = null;
      var deadlineTimer = null;
      var winObj = o.eventTarget || (typeof window !== "undefined" ? window : null);

      function cleanup() {
        if (pollTimer) clearTimer(pollTimer);
        if (deadlineTimer) clearTimer(deadlineTimer);
        if (winObj && typeof winObj.removeEventListener === "function") {
          winObj.removeEventListener("pywebviewready", onReady);
        }
      }

      function finish(apiObj, err) {
        if (settled) return;
        settled = true;
        cleanup();
        if (err) reject(err);
        else resolve(apiObj);
      }

      function checkOnce() {
        var apiObj = getApi();
        if (apiObj) {
          finish(apiObj, null);
          return true;
        }
        return false;
      }

      function onReady() {
        checkOnce();
      }

      function schedulePoll() {
        if (settled) return;
        pollTimer = setTimer(function () {
          if (!checkOnce() && !settled) {
            schedulePoll();
          }
        }, pollMs);
      }

      if (winObj && typeof winObj.addEventListener === "function") {
        winObj.addEventListener("pywebviewready", onReady);
      }

      deadlineTimer = setTimer(function () {
        if (!checkOnce()) {
          finish(null, new Error("pywebview bridge readiness timed out after " + readyTimeoutMs + "ms"));
        }
      }, readyTimeoutMs);

      schedulePoll();
    });
  }

  function _callWithTimeout(promiseFactory, timeoutMs, setTimer, clearTimer) {
    return new Promise(function (resolve, reject) {
      var done = false;
      var timer = setTimer(function () {
        if (done) return;
        done = true;
        reject(new Error("Bridge call timed out after " + timeoutMs + "ms"));
      }, timeoutMs);

      try {
        Promise.resolve(promiseFactory()).then(
          function (val) {
            if (done) return;
            done = true;
            clearTimer(timer);
            resolve(val);
          },
          function (err) {
            if (done) return;
            done = true;
            clearTimer(timer);
            reject(err instanceof Error ? err : new Error(String(err)));
          }
        );
      } catch (syncErr) {
        if (done) return;
        done = true;
        clearTimer(timer);
        reject(syncErr instanceof Error ? syncErr : new Error(String(syncErr)));
      }
    });
  }

  function safeBridgeCallWithOptions(method, args, opts) {
    var o = opts || {};
    var callArgs = Array.isArray(args) ? args : [];
    var maxRetries = o.retries != null ? Math.max(1, Number(o.retries)) : DEFAULT_MAX_RETRIES;
    var callTimeoutMs = o.callTimeoutMs != null ? Number(o.callTimeoutMs) : DEFAULT_CALL_TIMEOUT_MS;
    var setTimer = o.setTimeoutFn || setTimeout;
    var clearTimer = o.clearTimeoutFn || clearTimeout;
    var getApi = typeof o.getApi === "function" ? o.getApi : _defaultGetApi;
    var onToast = typeof o.onToast === "function" ? o.onToast : showToast;

    return waitForBridge(o).then(function (apiObj) {
      if (!apiObj || typeof apiObj[method] !== "function") {
        var missingErr = new Error("Bridge method not available: " + method);
        missingErr.bridgeMethod = method;
        logFrontError("bridge:" + method, missingErr.message, "", getApi);
        if (!o.silent) {
          onToast(_tr("bridge.error_toast", "Action failed: " + missingErr.message, { message: missingErr.message }), "error");
        }
        return Promise.reject(missingErr);
      }

      var attempt = 0;
      function runAttempt() {
        attempt += 1;
        return _callWithTimeout(
          function () { return apiObj[method].apply(apiObj, callArgs); },
          callTimeoutMs,
          setTimer,
          clearTimer
        ).catch(function (err) {
          if (attempt < maxRetries) {
            return new Promise(function (res) {
              setTimer(function () { res(runAttempt()); }, Math.min(200 * attempt, 600));
            });
          }
          err.bridgeMethod = method;
          err.attempts = attempt;
          logFrontError("bridge:" + method, err.message, err.stack || "", getApi);
          if (!o.silent) {
            onToast(_tr("bridge.error_toast", "Action failed: " + err.message, { message: err.message }), "error");
          }
          throw err;
        });
      }

      return runAttempt();
    }).catch(function (err) {
      if (!err.attempts) {
        logFrontError("bridge:" + method, err.message, err.stack || "", getApi);
        if (!o.silent) {
          onToast(_tr("bridge.error_toast", "Action failed: " + err.message, { message: err.message }), "error");
        }
      }
      throw err;
    });
  }

  function safeBridgeCall(method) {
    var args = Array.prototype.slice.call(arguments, 1);
    return safeBridgeCallWithOptions(method, args, {});
  }

  function safeBridgeJson(method) {
    var args = Array.prototype.slice.call(arguments, 1);
    return safeBridgeCallWithOptions(method, args, {}).then(function (raw) {
      if (raw == null || raw === "") return null;
      if (typeof raw === "string") {
        try {
          return JSON.parse(raw);
        } catch (parseErr) {
          logFrontError("json:" + method, "Invalid JSON from " + method + ": " + parseErr.message, "");
          throw parseErr;
        }
      }
      return raw;
    });
  }

  function renderSkeleton(container, count) {
    if (!container) return;
    var n = Math.max(1, Number(count || 3));
    var html = '<div class="skeleton-wrap" aria-busy="true">';
    for (var i = 0; i < n; i++) {
      html += '<div class="skeleton-card"><div class="skeleton-line w-40"></div><div class="skeleton-line w-85"></div><div class="skeleton-line w-65"></div></div>';
    }
    html += "</div>";
    container.innerHTML = html;
  }

  function renderErrorCard(container, message, onRetry) {
    if (!container) return;
    container.innerHTML = "";
    var card = document.createElement("div");
    card.className = "card error-card";
    var title = document.createElement("div");
    title.className = "error-card-title";
    title.textContent = _tr("bridge.failed", "Desktop bridge call failed");
    var body = document.createElement("div");
    body.className = "muted";
    body.textContent = String(message || "");
    card.appendChild(title);
    card.appendChild(body);
    if (typeof onRetry === "function") {
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn primary";
      btn.textContent = _tr("bridge.retry", "Retry");
      btn.addEventListener("click", onRetry);
      card.appendChild(btn);
    }
    container.appendChild(card);
  }

  function installGlobalErrorHooks() {
    if (_hooksInstalled || typeof window === "undefined") return;
    _hooksInstalled = true;
    window.addEventListener("error", function (ev) {
      var msg = (ev && ev.message) || "Uncaught window error";
      var stk = (ev && ev.error && ev.error.stack) || ((ev && ev.filename) ? (ev.filename + ":" + ev.lineno) : "");
      logFrontError("window.onerror", msg, stk);
    });
    window.addEventListener("unhandledrejection", function (ev) {
      var reason = ev ? ev.reason : "Unhandled promise rejection";
      var msg = reason && reason.message ? reason.message : String(reason);
      var stk = reason && reason.stack ? reason.stack : "";
      logFrontError("unhandledrejection", msg, stk);
    });
  }

  if (typeof window !== "undefined") {
    installGlobalErrorHooks();
  }

  return {
    DEFAULT_POLL_MS: DEFAULT_POLL_MS,
    DEFAULT_READY_TIMEOUT_MS: DEFAULT_READY_TIMEOUT_MS,
    DEFAULT_CALL_TIMEOUT_MS: DEFAULT_CALL_TIMEOUT_MS,
    DEFAULT_MAX_RETRIES: DEFAULT_MAX_RETRIES,
    waitForBridge: waitForBridge,
    safeBridgeCall: safeBridgeCall,
    safeBridgeCallWithOptions: safeBridgeCallWithOptions,
    safeBridgeJson: safeBridgeJson,
    logFrontError: logFrontError,
    showToast: showToast,
    setToastHandler: setToastHandler,
    renderSkeleton: renderSkeleton,
    renderErrorCard: renderErrorCard,
    installGlobalErrorHooks: installGlobalErrorHooks,
  };
});
