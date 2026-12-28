import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/controls.js", import.meta.url), "utf8");

// Just enough of a page for windows, menus and messages.
function page() {
  const listeners = {}, timers = new Map(), observers = [], told = new Set();
  // As in a browser, observers hear about several changes at once, after the code that made them.
  const settle = () => { const list = [...told]; told.clear(); for (const tell of list) tell(); };
  let active = null, timer = 0;
  class Node {
    constructor(tag) { Object.assign(this, { tag, children: [], parentElement: null, dataset: {}, style: {}, attributes: {}, handlers: {}, text: "", className: "", open: false, shown: false, returnValue: "" }); }
    get classList() { return { add: (name) => { this.className += ` ${name}`; } }; }
    get textContent() { return this.text + this.children.map((child) => child.textContent).join(""); }
    set textContent(value) { this.children = []; this.text = value; for (const [target, tell] of observers) if (target === this) told.add(tell); }
    get isConnected() { return this === body || Boolean(this.parentElement?.isConnected); }
    get offsetHeight() { return 100; }
    getBoundingClientRect() { return { left: 10, right: 60, top: 10, bottom: 40, width: 50 }; }
    setAttribute(name, value) { this.attributes[name] = value; }
    removeAttribute(name) { delete this.attributes[name]; }
    append(...items) { for (const item of items) { item.remove(); item.parentElement = this; this.children.push(item); } }
    remove() { this.shown = false; if (this.parentElement) this.parentElement.children = this.parentElement.children.filter((child) => child !== this); this.parentElement = null; }
    contains(other) { return other === this || this.children.some((child) => child.contains(other)); }
    all() { return this.children.flatMap((child) => [child, ...child.all()]); }
    matches(selector) {
      if (selector === ":popover-open") return this.shown;
      if (selector === "dialog[open]") return this.tag === "dialog" && this.open;
      if (selector === "details.menu[open]") return this.matches("details.menu") && this.open;
      if (selector.startsWith("button:not")) return this.tag === "button";
      const [tag, name] = selector.split(".");
      return (!tag || tag === this.tag) && (!name || this.className.split(" ").includes(name));
    }
    closest(selector) { for (let item = this; item; item = item.parentElement) if (item.matches(selector)) return item; return null; }
    querySelectorAll(selector) { return this.all().filter((item) => item.matches(selector)); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
    addEventListener(name, handler) { this.handlers[name] = handler; }
    showPopover() { assert.ok(this.isConnected && !this.shown); this.shown = true; }
    hidePopover() { this.shown = false; }
    showModal() { this.open = true; }
    close(value = "") { this.open = false; this.returnValue = value; this.handlers.close(); }
    focus() { active = this; send("focusin", { target: this }); }
  }
  const send = (name, event) => { for (const handler of listeners[name] || []) handler({ preventDefault() {}, stopPropagation() {}, ...event }); };
  const body = new Node("body"), message = new Node("p");
  body.append(message);
  const document = {
    body, documentElement: Object.assign(new Node("html"), { lang: "en" }), readyState: "complete",
    get activeElement() { return active; },
    getElementById: () => message, createElement: (tag) => new Node(tag), createElementNS: (_, tag) => new Node(tag),
    querySelectorAll: (selector) => body.querySelectorAll(selector),
    addEventListener: (name, handler) => (listeners[name] ||= []).push(handler),
  };
  const window = {};
  const context = vm.createContext({
    window, document, Element: Node, HTMLSelectElement: class {}, HTMLOptionElement: class {}, HTMLFormElement: class {},
    MutationObserver: class { constructor(tell) { this.tell = tell; } observe(target) { if (target === message) observers.push([target, this.tell]); } },
    innerHeight: 800, addEventListener() {}, setTimeout: (run) => { timers.set(++timer, run); return timer; }, clearTimeout: (id) => timers.delete(id),
  });
  vm.runInContext(source.replace("    enhance(document.body);", ""), context);
  const press = (key) => send("keydown", { key, target: active });
  const menu = () => {
    const details = new Node("details"), summary = new Node("summary"), pop = new Node("div"), items = [new Node("button"), new Node("button")];
    details.className = "menu"; pop.className = "menu-pop";
    pop.append(...items); details.append(summary, pop); body.append(details);
    return { details, summary, pop, items, toggle: () => { details.open = true; send("toggle", { target: details }); } };
  };
  return { body, message, window, press, menu, Node, send, get active() { return active; }, toast: () => { settle(); return body.querySelector(".toast"); },
    say: (text, done) => { if (done) message.dataset.done = text; message.textContent = text; },
    wait: () => { settle(); for (const run of timers.values()) run(); timers.clear(); } };
}

test("a question starts on Cancel, and only its own button agrees", async () => {
  const ui = page(), from = new ui.Node("button");
  ui.body.append(from);
  for (const [answer, expected] of [[(dialog) => dialog.close(), false], [(dialog, [cancel]) => cancel.onclick(), false], [(dialog, [, ok]) => ok.onclick(), true]]) {
    from.focus();
    const asked = ui.window.askConfirm("Delete?", { ok: "Delete", danger: true });
    const dialog = ui.body.querySelector("dialog"), buttons = dialog.querySelectorAll("button:not");
    assert.equal(ui.active, buttons[0]);
    assert.equal(ui.active.textContent, "Cancel");
    answer(dialog, buttons);
    assert.equal(await asked, expected);
    assert.equal(ui.active, from);
    assert.equal(ui.body.querySelector("dialog"), null);
  }
});

test("success leaves by itself, an error after it stays until it is closed", () => {
  const ui = page();
  ui.say("Saved", true);
  assert.ok(ui.toast().shown);
  ui.wait();
  assert.equal(ui.toast().shown, false);
  ui.say("Saved", true);
  ui.say("Error");
  ui.wait();
  assert.ok(ui.toast().shown);
  assert.equal(ui.toast().querySelector("p").textContent, "Error");
  ui.toast().querySelectorAll("button:not").at(-1).onclick();
  assert.equal(ui.toast().shown, false);
  assert.equal(ui.message.textContent, "");
});

test("a message speaks inside an open window and outlives it", () => {
  const ui = page();
  void ui.window.askConfirm("Delete?");
  ui.say("The assistant needs you");
  const dialog = ui.body.querySelector("dialog"), text = ui.toast().querySelector("p");
  assert.ok(dialog.contains(ui.toast()));
  assert.equal(text.attributes.role, "alert");
  dialog.close();
  assert.equal(ui.toast().parentElement, ui.body);
  assert.ok(ui.toast().shown);
});

test("a menu closes with Escape and when the focus leaves it, and lets the keys go", () => {
  const ui = page(), { details, summary, pop, items, toggle } = ui.menu(), field = new ui.Node("textarea");
  ui.body.append(field);
  summary.focus(); toggle();
  assert.ok(pop.shown);
  ui.press("ArrowDown");
  assert.equal(ui.active, items[0]);
  ui.press("Escape");
  assert.deepEqual([pop.shown, details.open, ui.active], [false, false, summary]);
  toggle(); field.focus();
  assert.deepEqual([pop.shown, details.open], [false, false]);
  ui.press("ArrowDown");
  assert.equal(ui.active, field);
  // The part of the page with an open menu was drawn anew.
  toggle(); details.remove(); field.focus(); ui.press("ArrowDown");
  assert.equal(ui.active, field);
});

test("a message about a call leads to it, the next one does not", () => {
  const ui = page();
  let opened = 0;
  ui.message.open = () => { opened += 1; };
  ui.say("The assistant needs you");
  const [open] = ui.toast().querySelectorAll("button:not");
  assert.equal(open.hidden, false);
  open.onclick();
  assert.deepEqual([opened, ui.toast().shown], [1, false]);
  ui.say("Error");
  ui.toast();
  assert.equal(open.hidden, true);
});
