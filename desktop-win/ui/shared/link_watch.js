/* PhantomShade v0.9.0 — #22 cross-device link status watcher
 *
 * One lightweight poller for the whole SPA shell:
 *   - calls `get_link_status` (not the heavy `get_shell_state`)
 *   - broadcasts `phantom:link-status` so any page can repaint
 *   - raises the connect / disconnect toast (respects link.connectionFeedback)
 *
 * Lives outside app.js on purpose: the SPA shell must stay timer-free
 * (see docs/WEBVIEW_THROTTLE_SPEC.md + Test78 visibility guard). The poll chain is a
 * recursive `setTimeout` (not `setInterval`) and skips work while the window is hidden.
 *
 * @visibility-exempt: shell-level single poll chain guarded by document.hidden below.
 */
(function (root) {
  "use strict";

  var POLL_MS = 6000;

  var timer = null;
  var stopped = false;
  var status = null;
  var lastAuthCount = null;
  var translate = function (key, fallback, vars) {
    var str = fallback != null ? fallback : key;
    if (vars && typeof str === "string") {
      Object.keys(vars).forEach(function (k) {
        str = str.replace(new RegExp("\\{" + k + "\\}", "g"), String(vars[k]));
      });
    }
    return str;
  };
  var feedbackEnabled = function () { return true; };

  function emit(payload) {
    status = payload;
    if (typeof root.document === "undefined" || typeof root.CustomEvent !== "function") return;
    try {
      root.document.dispatchEvent(new root.CustomEvent("phantom:link-status", { detail: payload }));
    } catch (_) {}
  }

  function showToast(message, level) {
    var bridgeObj = root.PhantomBridge;
    if (!bridgeObj || typeof bridgeObj.showToast !== "function") return;
    try {
      bridgeObj.showToast(message, level || "info");
    } catch (_) {}
  }

  function poll() {
    var bridgeObj = root.PhantomBridge;
    if (!bridgeObj || typeof bridgeObj.safeBridgeJson !== "function") return;
    var pending;
    try {
      pending = bridgeObj.safeBridgeJson("get_link_status");
    } catch (_) {
      return;
    }
    if (!pending || typeof pending.then !== "function") return;
    pending.then(function (res) {
      if (!res) return;
      emit(res);
      var count = Number(res.authenticatedCount || res.onlineCount || 0);
      if (lastAuthCount !== null && count !== lastAuthCount && feedbackEnabled()) {
        var devices = Array.isArray(res.devices) ? res.devices : [];
        var name = "Android";
        devices.forEach(function (d) {
          if (d && d.online) name = d.name || d.deviceId || name;
        });
        if (count > lastAuthCount) {
          showToast(translate("link.toast.connected", "Phone connected: {name}", { name: name }), "success");
        } else {
          var reason = "";
          devices.forEach(function (d) {
            if (d && d.lastDisconnectedAt && d.lastDisconnectReason) reason = String(d.lastDisconnectReason);
          });
          showToast(
            translate("link.toast.disconnected", "Phone disconnected: {name} ({reason})", {
              name: name,
              reason: reason || translate("link.status.reason_network", "network interrupted / timeout"),
            }),
            "warning"
          );
        }
      }
      lastAuthCount = count;
    }).catch(function () {});
  }

  function tick() {
    if (!stopped && typeof root.document !== "undefined" && root.document.hidden) {
      schedule();
      return;
    }
    poll();
    schedule();
  }

  function schedule() {
    if (stopped || typeof root.setTimeout !== "function") return;
    if (timer && typeof root.clearTimeout === "function") root.clearTimeout(timer);
    timer = root.setTimeout(tick, POLL_MS);
  }

  function start(options) {
    var opts = options || {};
    if (typeof opts.translate === "function") translate = opts.translate;
    if (typeof opts.feedbackEnabled === "function") feedbackEnabled = opts.feedbackEnabled;
    stopped = false;
    poll();
    schedule();
    if (typeof root.document !== "undefined" && root.document.addEventListener) {
      root.document.addEventListener("visibilitychange", function () {
        if (!root.document.hidden) poll();
      });
    }
  }

  function stop() {
    stopped = true;
    if (timer && typeof root.clearTimeout === "function") {
      root.clearTimeout(timer);
    }
    timer = null;
  }

  function getStatus() {
    return status;
  }

  root.PhantomLinkWatch = {
    start: start,
    stop: stop,
    getStatus: getStatus,
    poll: poll,
  };
})(typeof window !== "undefined" ? window : globalThis);
