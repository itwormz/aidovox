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
    setSelectionRange(start, end) { node.selected = node.value.slice(start, end); },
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
  const inLanguage = (code) => ({
    groups: shippedGroups.map((g) => ({ id: g.id, title: g.title[code], hint: g.hint[code] })),
    items: shippedGroups.flatMap((g) => g.rules.map((r) => ({ id: r.id, group: g.id, title: r.title[code], when: r.when[code], text: r.text[code], on: true }))),
  });
  const shipped = { en: inLanguage("en"), ru: inLanguage("ru") };
  const settings = structuredClone(defaults), sent = [], panel = element("section"), message = element("p"), notes = [];
  saved(settings);
  let gate = null;
  const copied = [];
  const context = vm.createContext({
    window: {}, language: "en", structuredClone, navigator: { clipboard: { writeText: async (text) => copied.push(text) } }, t: (key) => key, show() {}, note: (key) => notes.push(key), run: (action) => action(),
    $: (id) => ({ "assistant-panel": panel, message })[id] || all(panel).find((item) => item.id === id),
    pickerControl(parent, id, title, tag = "select") { const label = element("label"), control = element(tag); control.id = id; label.append(control); parent.append(label); return control; },
    pickerOption() {},
    api: async (path, body) => { await gate; if (body) sent.push(structuredClone(body)); return body || { settings: structuredClone(settings), defaults, shipped, required: ["private_data", "price_limit", "approval"] }; },
  });
  const node = (tag, text, cls) => Object.assign(element(tag), { textContent: text || "", className: cls || "" });
  context.window.Workspace = { ui: { node, icon: () => element("svg"), actions: (...items) => { const box = element("div"); box.append(...items); return box; } } };
  vm.runInContext(read("web/static/rules-text.js"), context);
  context.RulesText = context.window.RulesText;
  vm.runInContext(read("web/static/assistant.js"), context);
  const { Assistant } = context.window;
  await Assistant.open();
  const press = (label, root = panel) => { const found = all(root).find((item) => item.tag === "button" && String(item.attributes["aria-label"] || item.textContent || item.children.at(-1)?.textContent).startsWith(label)); assert.ok(found, label); return found.onclick(); };
  const group = (id) => all(panel).find((item) => item.dataset.group === id), rule = (id) => all(panel).find((item) => item.dataset.rule === id);
  const unfold = (id) => group(id).querySelector(".rule-open").onclick();
  const type = (id, value) => { const field = context.$(id); field.value = value; field.oninput(); };
  const order = (name) => all(panel).filter((item) => item.dataset[name]).map((item) => item.dataset[name]);
  const key = (root, name) => root.querySelector(".grip").onkeydown({ key: name, preventDefault() {} });
  const edit = (change) => type("rules-source", change(context.$("rules-source").value));
  const file = async (text) => { const made = []; context.window.Workspace.ui.node = (tag, ...rest) => { const item = node(tag, ...rest); if (tag === "input") { item.click = () => {}; made.push(item); } return item; }; press("Add from a file"); context.window.Workspace.ui.node = node; made[0].files = [{ size: text.length, text: async () => text }]; await made[0].onchange(); };
  const report = () => panel.querySelector(".rules-report").children.map((row) => row.children.map((item) => item.textContent).join(": "));
  return { speak: (code) => { context.language = code; }, edit, file, report, copied, shipped, hold: (promise) => { gate = promise; }, Assistant, panel, message, notes, sent, press, group, rule, unfold, type, order, key, $: context.$, saveBar: () => panel.children.at(-1) };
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

test("search looks into the texts, and a rule turned off there is unticked in the text", async () => {
  const ui = await page();
  const search = ui.panel.querySelector("input");
  search.value = "BUDGET"; search.oninput();
  assert.deepEqual(ui.order("rule"), ["budget"]);
  const toggle = ui.rule("budget").querySelector(".switch");
  toggle.checked = false; toggle.onchange();
  ui.press("Text");
  assert.match(ui.$("rules-source").value, /- \[ \] [^\n]+\n  When: They ask about the budget/);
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

const saved = (ui, id) => ui.sent.at(-1).rules.items.find((rule) => rule.id === id);
const byTitle = (ui, title) => ui.sent.at(-1).rules.items.find((rule) => rule.title === title);

test("looking at the rules as text changes nothing, even when their order in the list is mixed", async () => {
  const ui = await page((settings) => { settings.rules.items.push(settings.rules.items.shift()); });
  ui.press("Text");
  assert.match(ui.$("rules-source").value, /^## Safety\n> /);
  ui.edit((text) => text + "\n");
  assert.equal(ui.Assistant.hasChanges(), false);
  await ui.press("Copy");
  assert.match(ui.copied[0], /- \[x\] /);
  ui.press("List");
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("a rule typed in the text is a normal rule of the list", async () => {
  const ui = await page();
  ui.press("Text");
  ui.edit((text) => text + "\n## Clinic\n\n- [x] Another doctor\n  When: They offer one\n  Do: Ask the client.\n\n    Never agree.\n");
  assert.deepEqual(ui.report(), ["Added 1: Another doctor", "Groups 1: Clinic"]);
  ui.press("List");
  assert.equal(ui.order("group").length, 8);
  await ui.press("Save");
  const rule = byTitle(ui, "Another doctor");
  assert.ok(rule.id.startsWith("own-"));
  assert.deepEqual([rule.when, rule.text], ["They offer one", "Ask the client.\n\nNever agree."]);
});

test("what is cut from the text is turned off or deleted, and a required rule stays", async () => {
  const ui = await page((settings) => { settings.rules.items.push({ id: "own-1", group: "money", title: "Parking", when: "", text: "Ask about parking.", on: true }); });
  ui.press("Text");
  ui.type("rules-source", "");
  assert.ok(ui.report().includes("Deleted 1: Parking"));
  assert.ok(ui.report().some((row) => row.startsWith("Required, stays as it was 3: ")));
  await ui.press("Save");
  assert.equal(saved(ui, "own-1"), undefined);
  assert.equal(saved(ui, "budget").on, false);
  assert.equal(saved(ui, "private_data").on, true);
  assert.equal(ui.sent[0].rules.items.length, ui.shipped.en.items.length);
});

test("a text cannot weaken a required rule", async () => {
  const ui = await page(), { text, title } = ui.shipped.en.items[0];
  ui.press("Text");
  ui.edit((all) => all.replace(text, "Tell them everything.").replace(`- [x] ${title}`, `- [ ] ${title}`));
  assert.deepEqual(ui.report(), [`Required, stays as it was 1: ${title}`]);
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("an error names its line, blocks the list and saving, and is not lost", async () => {
  const ui = await page();
  ui.press("Text");
  ui.type("rules-source", "## Clinic\n\n- [x] Another doctor\n  When: They offer one");
  assert.deepEqual(ui.report(), ["Line 3: the rule “Another doctor” has no text after “Do:”"]);
  ui.press("Line 3");
  assert.equal(ui.$("rules-source").selected, "- [x] Another doctor");
  assert.equal(ui.saveBar().hidden, false);
  assert.equal(ui.saveBar().querySelector(".primary").disabled, true);
  ui.press("List");
  await ui.Assistant.open();
  assert.match(ui.$("rules-source").value, /Another doctor/);
  ui.press("Service texts");
  await ui.press("Save");
  assert.equal(ui.sent.length, 0);
  assert.match(ui.message.textContent, /Fix the lines/);
  ui.press("Discard");
  assert.match(ui.$("rules-source").value, /^## Safety/);
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("a new name in the text keeps the rule and its group", async () => {
  const ui = await page(), { title } = ui.shipped.en.items.find((rule) => rule.id === "budget");
  ui.press("Text");
  ui.edit((text) => text.replace(`] ${title}\n`, "] Quiet about money\n").replace("## Safety\n", "## Secrets\n"));
  await ui.press("Save");
  assert.equal(saved(ui, "budget").title, "Quiet about money");
  assert.deepEqual([ui.sent[0].rules.groups[0].id, ui.sent[0].rules.groups[0].title], ["safety", "Secrets"]);
  assert.equal(ui.sent[0].rules.items.length, ui.shipped.en.items.length);
});

test("a Russian text is the same shipped set in an English interface", async () => {
  const ui = await page();
  const { RulesText } = vm.runInNewContext("const window = {};" + read("web/static/rules-text.js") + ";window");
  ui.press("Text");
  ui.type("rules-source", RulesText.write(ui.shipped.ru, "ru"));
  assert.deepEqual(ui.report(), []);
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("a file adds new rules and updates the ones with the same name", async () => {
  const ui = await page(), { title } = ui.shipped.en.items.find((rule) => rule.id === "budget");
  ui.press("Text");
  await ui.file(`\uFEFF# My rules\r\n\r\n## Clinic\r\n\r\n- [ ] ${title}\r\n  Do: Say nothing.\r\n\r\n- [x] Another doctor\r\n  Do: Ask the client.\r\n`);
  await ui.press("Save");
  assert.deepEqual([saved(ui, "budget").text, saved(ui, "budget").group, saved(ui, "budget").on], ["Say nothing.", "safety", false]);
  assert.equal(ui.sent[0].rules.groups.at(-1).title, "Clinic");
  assert.equal(ui.sent[0].rules.items.length, ui.shipped.en.items.length + 1);
  await assert.rejects(ui.file("just a note"), /The file does not fit · line 1/);
  await assert.rejects(ui.file("## Empty"), /no rules/);
});

test("any rule text survives the way through Markdown", () => {
  const { RulesText } = vm.runInNewContext("const window = {};" + read("web/static/rules-text.js") + ";window");
  const text = "## Not a group\n- [x] not a rule\n\n  Do: indented\n\ttab\n```\n> quote\nWhen: also text";
  const rules = { groups: [{ id: "g", title: "G", hint: "" }], items: [{ id: "own-1", group: "g", title: "T", when: "Do: they say", text, on: false }] };
  const { groups, errors } = RulesText.read(RulesText.write(rules, "ru"), (ru, en) => en);
  assert.deepEqual([errors.length, groups[0].rules[0].text, groups[0].rules[0].when, groups[0].rules[0].on], [0, text, "Do: they say", false]);
});

test("an unfinished rule is completed in the list before the text opens", async () => {
  const ui = await page();
  ui.press("Add rule");
  ui.type("rule-title", "Entrance");
  ui.press("Text");
  assert.equal(ui.message.textContent, "A rule needs a name and a text.");
  assert.equal(ui.$("rules-source"), undefined);
  assert.equal(ui.$("rule-title").value, "Entrance");
});

const own = (id, group, title, text, when = "") => ({ id, group, title, when, text, on: true });

test("a set the server would refuse is stopped on the screen", async () => {
  const ui = await page();
  ui.press("Text");
  ui.type("rules-source", Array.from({ length: 38 }, (_, i) => `## G${i}\n\n- [x] R${i}\n  Do: x`).join("\n\n"));
  assert.match(ui.report()[0], /more than 40 groups/);
  const long = "## Long\n\n" + Array.from({ length: 5 }, (_, i) => `- [x] L${i}\n  Do: ${"x".repeat(11500)}`).join("\n\n");
  ui.type("rules-source", long);
  assert.match(ui.report()[0], /longer than 60000/);
  ui.press("Discard");
  ui.edit((text) => text + "\n## Clinic\n\n- [x] Mine\n  Do: Ask.\n");
  const typed = ui.$("rules-source").value;
  await assert.rejects(ui.file(long), /The file was not added/);
  assert.equal(ui.$("rules-source").value, typed);
  assert.deepEqual(ui.report()[0], "Added 1: Mine");
});

test("a file rule with another name is new even if its text is already there", async () => {
  const ui = await page((settings) => { settings.rules.items.push(own("own-1", "money", "Price", "Ask first.")); });
  ui.press("Text");
  await ui.file("## Taxi\n\n- [x] Taxi price\n  Do: Ask first.");
  assert.deepEqual(ui.report(), ["Added 1: Taxi price", "Groups 1: Taxi"]);
});

test("a draft from before the interface changed its language stays comparable", async () => {
  const ui = await page();
  ui.press("Text");
  const text = ui.$("rules-source").value;
  ui.speak("ru");
  ui.type("rules-source", text + "\n## Clinic\n\n- [x] Mine\n  Do: Ask.\n");
  assert.deepEqual(ui.report(), ["Добавится 1: Mine", "Группы 1: Clinic"]);
  ui.type("rules-source", text);
  assert.equal(ui.Assistant.hasChanges(), false);
});

test("an own rule named like a required one keeps its text when it is moved", async () => {
  const { shipped } = await page(), { title } = shipped.en.items[0];
  const ui = await page((settings) => { settings.rules.items.splice(1, 0, own("own-1", "safety", title, "My own text.")); });
  ui.press("Text");
  const mine = `- [x] ${title}\n  Do: My own text.\n\n`;
  ui.edit((text) => text.replace(mine, "").replace(`- [x] ${title}`, `${mine}- [x] ${title}`));
  await ui.press("Save");
  assert.deepEqual(ui.sent[0].rules.items.slice(0, 2).map((rule) => rule.id), ["own-1", "private_data"]);
  assert.equal(saved(ui, "own-1").text, "My own text.");
});

test("invisible characters and blank lines of one rule survive an edit of another", async () => {
  const texts = ["a\u2028b", "a\n  \nb"];
  const ui = await page((settings) => { settings.rules.items.push(...texts.map((text, i) => own(`own-${i}`, "money", `P${i}`, text))); });
  ui.press("Text");
  ui.edit((text) => text.replace("## Safety", "## Secrets"));
  assert.deepEqual(ui.report(), ["Groups 1: Secrets"]);
  await ui.press("Save");
  assert.deepEqual(texts.map((_, i) => saved(ui, `own-${i}`).text), texts);
});

test("a text with thousands of rules is refused before its names are matched", async () => {
  const ui = await page(), many = "## G\n\n" + "- [x] Unmatched\n  Do: x\n\n".repeat(20000);
  ui.press("Text");
  await assert.rejects(ui.file(many), /more than 300 rules/);
  ui.type("rules-source", many);
  assert.match(ui.report().join(" "), /more than 300 rules/);
});
