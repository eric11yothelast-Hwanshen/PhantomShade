/* PhantomShade UI page-registry harness (v0.9.0, issue #17)
 *
 * Loads ui/app.html's script list (plus any scripts the pages inject at load
 * time) inside a minimal fake DOM, then reports what got registered.
 *
 * Usage:  node desktop-win/tests/ui_page_registry_harness.js [--json]
 * Output: single line JSON  { "pages": [...], "errors": [...], "consoleErrors": [...] }
 */
"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");

const uiDir = path.join(__dirname, "..", "ui");
const htmlPath = path.join(uiDir, "app.html");

function readScriptSrcs() {
  const html = fs.readFileSync(htmlPath, "utf8");
  const re = /<script[^>]+src="([^"]+)"/g;
  const out = [];
  let m;
  while ((m = re.exec(html))) out.push(m[1]);
  return out;
}

const errors = [];
const consoleErrors = [];
const loaded = new Set();

function makeDom() {
  const loadedSrcs = new Set();

  const head = {
    appendChild(el) {
      if (el && el.tagName === "script" && el.src) {
        loadScript(el.src);
        if (typeof el.onload === "function") el.onload();
      }
      return el;
    },
    removeChild(el) {
      return el;
    },
  };

  const doc = {
    readyState: "loading",
    head,
    body: { appendChild(el) { return el; } },
    documentElement: { style: { setProperty() {} } },
    createElement(tag) {
      return {
        tagName: String(tag).toLowerCase(),
        src: "",
        id: "",
        textContent: "",
        style: {},
        classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
        setAttribute() {},
        removeAttribute() {},
        getAttribute() { return null; },
        appendChild() {},
        addEventListener() {},
      };
    },
    getElementById() {
      return null;
    },
    querySelector(sel) {
      const m = /src\$="([^"]+)"/.exec(String(sel));
      if (m) return loadedSrcs.has(m[1]) ? { src: m[1], addEventListener() {} } : null;
      return null;
    },
    querySelectorAll() {
      return [];
    },
    addEventListener() {},
  };

  function loadScript(src) {
    if (loadedSrcs.has(src)) return;
    loadedSrcs.add(src);
    loaded.add(src);
    const file = path.join(uiDir, src);
    if (!fs.existsSync(file)) {
      errors.push("missing script: " + src);
      return;
    }
    try {
      vm.runInContext(fs.readFileSync(file, "utf8"), sandbox, { filename: src });
    } catch (e) {
      errors.push(src + ": " + e.message);
    }
  }

  const win = {
    document: doc,
    location: { href: "file:///app.html", hash: "", search: "", replace() {}, assign() {} },
    name: "",
    addEventListener() {},
    removeEventListener() {},
    setTimeout(fn) { return 0; },
    clearTimeout() {},
    console: {
      log() {},
      warn() {},
      error(...args) { consoleErrors.push(args.join(" ")); },
    },
    navigator: { language: "zh-TW" },
  };
  win.window = win;

  return { win, loadScript };
}

const { win, loadScript } = makeDom();
const sandbox = vm.createContext(win);

for (const src of readScriptSrcs()) loadScript(src);

const app = win.PhantomApp;
const pages = app && typeof app.listPages === "function" ? app.listPages().map((p) => p.id) : [];
const navigateResult = app && typeof app.navigate === "function" ? app.navigate("__definitely_not_a_page__") : null;

process.stdout.write(
  JSON.stringify({
    pages,
    errors,
    consoleErrors,
    alias: Boolean(app && app.app === app),
    legacySettingsPath: Boolean(app && app.app && typeof app.app.registerPage === "function"),
    navigateUnknownReturns: navigateResult,
    scripts: Array.from(loaded).sort(),
  }) + "\n"
);
