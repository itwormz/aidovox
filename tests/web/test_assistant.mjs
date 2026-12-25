import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const read = (name) => readFileSync(new URL("../../src/aidovox/" + name, import.meta.url), "utf8");
const texts = JSON.parse(read("calls/prompts.json")), shippedGroups = JSON.parse(read("calls/rules.json"));

function element(tag) {
  const node = {
    tag, hidden: false, children: [], attributes: {}, dataset: {}, textContent: "", className: "", value: "", classList: { add() {}, remove() {} },
    append(...items) { for (const item of items) { item.parentNode = node; node.children.push(item); } },
    replaceChildren(...items) { node.children = []; node.append(...items); },
    setAttribute(name, value) { node.attributes[name] = value; },
    querySelectorAll(selector) {
      const wanted = selector.split(" ").at(-1), nodes = all(node).slice(1);
      if (wanted.startsWith(".")) return nodes.filter((item) => item.className.split(" ").includes(wanted.slice(1)));
      if (wanted.startsWith("[data-")) return nodes.filter((item) => wanted.slice(6, -1) in item.dataset);
      return nodes.filter((item) => item.tag === wanted);
    },
    querySelector(selector) { return node.querySelectorAll(selector)[0]; },
    focus() { node.focused = true; },
  };
  return node;
}
const all = (root) => [root, ...root.children.flatMap(all)];

async function page(saved = () => {}) {
  const words = (entry, ...names) => Object.fromEntries(names.map((name) => [name, entry[name].en]));
  const defaults = {
    ...texts, initial_language: null, text_language: "en",
    rules: {
      groups: shippedGroups.map((g) => ({ id: g.id, ...words(g, "title", "hint") })),
      items: shippedGroups.flatMap((g) => g.rules.map((r) => ({ id: r.id, group: g.id, ...words(r, "title", "when", "text"), on: true }))),
    },
  };
  const settings = structuredClone(defaults), sent = [], panel = element("section"), message = element("p"), notes = [];
  saved(settings);
  let gate = null;
  const context = vm.createContext({
    window: {}, language: "en", structuredClone, t: (key) => key, show() {}, note: (key) => notes.push(key), run: (action) => action(),
    $: (id) => ({ "assistant-panel": panel, message })[id] || all(panel).find((item) => item.id === id),
    pickerControl(parent, id, title, tag = "select") { const label = element("label"), control = element(tag); control.id = id; label.append(control); parent.append(label); return control; },
    pickerOption() {},
    api: async (path, body) => { await gate; if (body) sent.push(structuredClone(body)); return body || { settings: structuredClone(settings), defaults, required: ["private_data", "price_limit", "approval"] }; },
  });
  const node = (tag, text, cls) => Object.assign(element(tag), { textContent: text || "", className: cls || "" });
  context.window.Workspace = { ui: { node, icon: () => element("svg"), actions: (...items) => { const box = element("div"); box.append(...items); return box; } } };
  vm.runInContext(read("web/static/assistant.js"), context);
  const { Assistant } = context.window;
  await Assistant.open();
  const press = (label, root = panel) => { const found = all(root).find((item) => item.tag === "button" && String(item.attributes["aria-label"] || item.textContent || item.children.at(-1)?.textContent).startsWith(label)); assert.ok(found, label); return found.onclick(); };
  const group = (id) => all(panel).find((item) => item.dataset.group === id), rule = (id) => all(panel).find((item) => item.dataset.rule === id);
  const unfold = (id) => group(id).querySelector(".rule-open").onclick();
  const type = (id, value) => { const field = context.$(id); field.value = value; field.oninput(); };
  const order = (name) => all(panel).filter((item) => item.dataset[name]).map((item) => item.dataset[name]);
  const key = (root, name) => root.querySelector(".grip").onkeydown({ key: name, preventDefault() {} });
  return { hold: (promise) => { gate = promise; }, Assistant, panel, message, notes, sent, press, group, rule, unfold, type, order, key, $: context.$, saveBar: () => panel.children.at(-1) };
}

test("groups start folded and a required rule has no switch", async () => {
  const ui = await page();
  assert.equal(ui.order("group").length, 7);
  assert.deepEqual(ui.order("rule"), []);
  ui.unfold("safety");
  assert.equal(ui.order("rule")[0], "private_data");
  assert.equal(ui.rule("private_data").querySelector(".switch"), undefined);
  assert.ok(ui.rule("budget").querySelector(".switch"));
  assert.equal(ui.saveBar().hidden, true);
});

test("an own rule in a new group is saved with everything else in one request", async () => {
  const ui = await page();
  ui.press("Add group");
  const [title, hint] = ui.panel.querySelectorAll("input").slice(-2);
  title.value = "Delivery"; hint.value = "Couriers"; hint.oninput();
  ui.panel.querySelector("form").onsubmit({ preventDefault() {} });
  const made = ui.order("group").at(-1);
  ui.press("Add rule", ui.group(made));
  ui.type("rule-title", "Entrance");
  await ui.press("Save");
  assert.equal(ui.message.textContent, "A rule needs a name and a text.");
  assert.equal(ui.sent.length, 0);
  ui.type("rule-text", "Say the entrance.");
  assert.equal(ui.saveBar().hidden, false);
  await ui.press("Save");
  const { groups, items } = ui.sent[0].rules, rule = items.at(-1);
  assert.deepEqual([groups.at(-1).title, groups.at(-1).hint, rule.group, rule.text], ["Delivery", "Couriers", made, "Say the entrance."]);
  assert.ok(rule.id.startsWith("own-") && made.startsWith("own-"));
  assert.deepEqual(ui.notes, ["prefsSaved"]);
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("nothing is left of a rule or a group that was never filled in", async () => {
  const ui = await page();
  ui.press("Add rule");
  ui.press("Collapse");
  ui.press("Add group");
  ui.panel.querySelector("form").onkeydown({ key: "Escape" });
  assert.equal(ui.order("group").length, 7);
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("the arrows move a rule past its group and a group past its neighbour", async () => {
  const ui = await page();
  ui.unfold("safety");
  ui.key(ui.rule("keypad"), "ArrowDown");
  assert.equal(ui.group("money").querySelectorAll("[data-rule]")[0].dataset.rule, "keypad");
  ui.key(ui.rule("keypad"), "ArrowUp");
  assert.equal(ui.group("safety").querySelectorAll("[data-rule]").at(-1).dataset.rule, "keypad");
  ui.key(ui.group("safety"), "ArrowDown");
  assert.deepEqual(ui.order("group").slice(0, 2), ["money", "safety"]);
});

test("a changed rule is marked and gets the shipped text back", async () => {
  const ui = await page((settings) => { settings.rules.items.find((rule) => rule.id === "budget").text = "Say nothing."; });
  ui.press("Changed 1");
  assert.deepEqual(ui.order("rule"), ["budget"]);
  ui.rule("budget").querySelector(".rule-open").onclick();
  ui.press("Restore original text");
  assert.match(ui.$("rule-text").value, /best price/);
  assert.equal(ui.Assistant.hasChanges(), true);
});

test("search looks into the texts, and the preview leaves out what is off", async () => {
  const ui = await page();
  const search = ui.panel.querySelector("input");
  search.value = "BUDGET"; search.oninput();
  assert.deepEqual(ui.order("rule"), ["budget"]);
  const toggle = ui.rule("budget").querySelector(".switch");
  toggle.checked = false; toggle.onchange();
  const fold = ui.panel.querySelector("details");
  fold.open = true; fold.ontoggle();
  const text = ui.panel.querySelector("pre").textContent;
  assert.match(text, /^Safety:\n- They ask for personal data/);
  assert.doesNotMatch(text, /budget/);
});

test("service texts keep the fields a call needs", async () => {
  const ui = await page();
  ui.press("Service texts");
  ui.type("prompt-ivr", "Press the keys.");
  await ui.press("Save");
  assert.equal(ui.message.textContent, "Restore the required fields · dtmf, {attempts}, {departments}");
  assert.equal(ui.sent.length, 0);
  ui.press("Discard");
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("coming back to the screen keeps unsaved edits", async () => {
  const ui = await page();
  ui.press("Role and greetings");
  ui.type("prompt-base", "Be brief.");
  await ui.Assistant.open();
  assert.equal(ui.$("prompt-base").value, "Be brief.");
  ui.Assistant.reset();
  assert.equal(ui.Assistant.hasChanges(), false);
});

const nameGroup = (ui, value) => { const [title] = ui.panel.querySelector("form").querySelectorAll("input"); title.value = value; title.oninput(); };

test("a group name is saved without pressing Done, and its rules stay with it", async () => {
  const ui = await page();
  ui.press("Add group");
  nameGroup(ui, "Delivery");
  const made = ui.order("group").at(-1);
  ui.press("Add rule", ui.group(made));
  ui.type("rule-title", "Entrance"); ui.type("rule-text", "Say the entrance.");
  await ui.press("Save");
  assert.deepEqual([ui.sent[0].rules.groups.at(-1).title, ui.sent[0].rules.items.at(-1).group], ["Delivery", made]);
});

test("a group with rules but no name asks for one and loses nothing", async () => {
  const ui = await page();
  ui.press("Add group");
  const made = ui.order("group").at(-1);
  ui.press("Add rule", ui.group(made));
  ui.type("rule-title", "Entrance"); ui.type("rule-text", "Say the entrance.");
  ui.panel.querySelector("form").onkeydown({ key: "Escape" });
  await ui.press("Save");
  assert.equal(ui.message.textContent, "Name the group.");
  assert.equal(ui.sent.length, 0);
  nameGroup(ui, "Delivery");
  await ui.press("Save");
  assert.equal(ui.sent[0].rules.items.at(-1).group, made);
});

test("Escape brings the old group name back", async () => {
  const ui = await page();
  ui.press("Rename group: Safety");
  nameGroup(ui, "Danger");
  assert.equal(ui.saveBar().hidden, false);
  ui.panel.querySelector("form").onkeydown({ key: "Escape" });
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("the screen is locked until the answer replaces the draft", async () => {
  const ui = await page();
  ui.press("Role and greetings");
  ui.type("prompt-base", "Be brief.");
  let answer;
  ui.hold(new Promise((resolve) => { answer = resolve; }));
  const saving = ui.press("Save");
  assert.equal(ui.panel.inert, true);
  answer();
  await saving;
  assert.equal(ui.panel.inert, false);
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("a failed save unlocks the screen and keeps the edits", async () => {
  const ui = await page();
  ui.press("Role and greetings");
  ui.type("prompt-base", "Be brief.");
  ui.hold(Promise.reject(new Error("offline")));
  await assert.rejects(ui.press("Save"), /offline/);
  assert.equal(ui.panel.inert, false);
  assert.equal(ui.$("prompt-base").value, "Be brief.");
  assert.equal(ui.Assistant.hasChanges(), true);
});

test("a draft takes over what the setup wizard has saved", async () => {
  const ui = await page();
  ui.unfold("safety");
  const toggle = ui.rule("budget").querySelector(".switch");
  toggle.checked = false; toggle.onchange();
  ui.Assistant.adopt({ ...structuredClone(texts), initial_language: "ru", text_language: "en", base: "From the wizard.", rules: { groups: [], items: [] } });
  await ui.press("Save");
  assert.equal(ui.sent[0].base, "From the wizard.");
  assert.equal(ui.sent[0].initial_language, "ru");
  assert.equal(ui.sent[0].rules.items.find((rule) => rule.id === "budget").on, false);
});

test("a rule typed after a failed save is not lost", async () => {
  const ui = await page();
  ui.press("Role and greetings");
  ui.type("prompt-base", "Be brief.");
  ui.press("Rules");
  ui.press("Add rule");
  ui.hold(Promise.reject(new Error("offline")));
  await assert.rejects(ui.press("Save"), /offline/);
  assert.equal(ui.$("rule-title"), undefined); // the blank rule was dropped together with its fields
  ui.hold(null);
  ui.press("Add rule");
  ui.type("rule-title", "Entrance"); ui.type("rule-text", "Say the entrance.");
  await ui.press("Save");
  assert.equal(ui.sent.at(-1).rules.items.at(-1).title, "Entrance");
});
