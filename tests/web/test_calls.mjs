import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const read = (name) => readFileSync(new URL("../../src/aidovox/web/static/" + name, import.meta.url), "utf8");
const DAY = 86400000;
const now = new Date(2026, 0, 14, 12).getTime(); // a Wednesday, local time

function calls(more = {}) {
  const context = {
    language: "en",
    administrator: true,
    t: (key) => key,
    outcomeText: (code) => code,
    retryText: (advice) => `${advice.reason} · now · left 1`,
    OUTCOME_TONES: {},
    ...more,
  };
  context.window = context;
  context.Workspace = { ui: { tr: (ru, en) => (context.language === "ru" ? ru : en) } };
  vm.runInNewContext(read("calls.js"), context);
  return context.Calls;
}
const plain = (value) => JSON.parse(JSON.stringify(value));

test("days close to today have names, others a date", () => {
  const { day } = calls();
  assert.equal(day(now, now), "Today");
  assert.equal(day(now - 13 * 3600000, now), "Yesterday");
  assert.equal(day(now + DAY, now), "Tomorrow");
  assert.match(day(now - 4 * DAY, now), /10 January$/);
  assert.match(day(now - 30 * DAY, now), /2025$/);
});

test("only the latest call of a scenario may need attention, and only for a week", () => {
  const { attention } = calls();
  const call = (key, task_id, outcome, days, more = {}) => ({
    key, task_id, recipient: key, at: now - days * DAY, outcome: { outcome }, ...more,
  });
  const found = attention(
    [
      call("clinic", "t1", "callback_promised", 0, { outcome: { outcome: "callback_promised", result: { deadline: "4 pm" } } }),
      call("clinic before", "t1", "service_failure", 1),
      call("shop", "t2", "resolved", 1),
      call("shop before", "t2", "callback_promised", 2),
      call("courier", "t3", "dropped", 2, { retry: { reason: "dropped" } }),
      call("old", "t4", "callback_promised", 8),
      { key: "s", simulation: "completed", at: now },
    ],
    { can_call: true },
    now,
  );
  assert.deepEqual(plain(found.map(({ title, text }) => [title, text])), [
    ["clinic: callback_promised", "4 pm"],
    ["courier: dropped", "now · left 1"],
  ]);
  assert.equal(attention([], { can_call: false }, now).length, 1);
  const [offline] = attention([], { can_call: false, components: [{ component: "llm", state: "browser_offline" }] }, now);
  assert.match(offline.text, /computer with the models is not connected/);
  assert.equal(calls({ administrator: false }).attention([], { can_call: false }, now).length, 0);
});

test("upcoming leaves out scenarios that were already called", () => {
  const { upcoming } = calls();
  const later = new Date(now + DAY).toISOString();
  const tasks = [
    { id: "ready", confirmed: 1 },
    { id: "done", confirmed: 1 },
    { id: "dated", scheduled: later },
    { id: "again", scheduled: later, confirmed: 1 },
    { id: "draft" },
  ];
  const found = upcoming(tasks, [{ task_id: "done" }, { task_id: "again" }, { task_id: "ready", simulation: "completed" }], now);
  assert.deepEqual(plain(found.map((task) => task.id)), ["dated", "again", "ready"]);
});

test("a call that loads after the operator went elsewhere does not take the screen", async () => {
  const shown = [];
  let finish;
  const saved = [{ key: "k", created_at: now / 1000, transcript_id: "s", outcome: {} }];
  const page = calls({
    currentAccount: "a",
    show: (view) => shown.push(view),
    api: (path) => (path === "/api/simulations" ? Promise.resolve([]) : path.endsWith("/history") ? Promise.resolve(saved) : new Promise((resolve) => { finish = resolve; })),
  });
  const opening = page.open("k");
  for (let i = 0; i < 20 && !finish; i++) await new Promise((resolve) => setImmediate(resolve));
  page.leave();
  finish([]);
  assert.equal(await opening, true);
  assert.deepEqual(shown, []);
});

// A page made of plain objects: enough for the list and the call next to it.
function desk(more = {}) {
  const every = (root) => [root, ...root.children.flatMap(every)];
  const fits = (item, selector) => selector === "[aria-current]" ? "aria-current" in item.attributes : item.className.split(" ").includes(selector.slice(1));
  const element = (tag, text = null, className = "") => {
    const item = {
      tag, className, children: [], attributes: {}, dataset: {}, style: {}, hidden: false, value: "", scrollTop: 0, offsetTop: 0, clientHeight: 0, own: text,
      get textContent() { return (this.own ?? "") + this.children.map((x) => x.textContent).join(""); },
      set textContent(value) { this.own = value; this.children = []; },
      get firstChild() { return this.children[0]; },
      get lastChild() { return this.children.at(-1); },
      get lastElementChild() { return this.children.at(-1); },
      append(...items) { for (const x of items) { const child = typeof x === "string" ? element("text", x) : x; child.parent = this; this.children.push(child); } },
      prepend(...items) { this.children.unshift(...items); },
      replaceChildren(...items) { this.children = []; this.append(...items); },
      replaceWith(other) { other.parent = this.parent; this.parent.children = this.parent.children.map((x) => (x === this ? other : x)); },
      querySelector(selector) { return every(this).slice(1).find((x) => fits(x, selector)); },
      querySelectorAll(selector) { return every(this).slice(1).filter((x) => fits(x, selector)); },
      contains(other) { return every(this).includes(other); },
      setAttribute(name, value) { this.attributes[name] = value; },
      focus() { context.document.activeElement = this; },
    };
    item.classList = { add: (name) => { item.className += " " + name; }, contains: (name) => item.className.split(" ").includes(name) };
    return item;
  };
  const panels = {}, shown = [], waiting = [];
  const $ = (id) => (panels[id] ??= element("section"));
  const context = {
    language: "en", administrator: true, currentAccount: "a", editVersion: 0, $, shown,
    t: (key) => key, outcomeText: (code) => code, retryText: () => "", OUTCOME_TONES: { resolved: "ok", refused: "bad" },
    resultFacts: () => [], chatView: () => element("div"), askConfirm: async () => true, setTimeout: () => 0,
    document: { body: element("body") },
    show: (id) => { context.Calls.leave(); shown.push(id); for (const name of ["history-panel", "record-panel"]) $(name).hidden = name !== id; },
    ...more,
  };
  context.document.activeElement = context.document.body;
  const button = (text, action, className = "") => Object.assign(element("button", text, className), { onclick: action });
  const group = (...items) => { const box = element("div"); box.append(...items); return box; };
  context.window = context;
  context.Models = { checks: () => [] };
  context.Workspace = { ui: {
    tr: (ru, en) => (context.language === "ru" ? ru : en), node: element, button, icon: () => element("svg"),
    panel: (title, ...items) => group(element("h2", title), ...items), info: (text) => element("p", text), row: group, fmt: String, langs: {},
  } };
  $("history-panel"); $("record-panel").hidden = true;
  const answers = {
    "/api/simulations": () => [{ id: "sim", title: "Trial", state: "completed", started_at: 1 }],
    "/history": () => ["a", "b", "c"].map((key, i) => ({ key, title: "Call " + key, created_at: 100 - i, transcript_id: "t-" + key, outcome: { outcome: key === "c" ? "refused" : "resolved" } })),
  };
  context.api = (path, body, method) => {
    if (method) return Promise.resolve({ title: body?.title });
    const at = Object.keys(answers).find((end) => path.endsWith(end));
    if (at) return Promise.resolve(answers[at]());
    return new Promise((resolve) => waiting.push({ path, answer: () => resolve([]) }));
  };
  vm.runInNewContext(read("calls.js"), context);
  const settle = async () => { for (let i = 0; i < 20; i++) await new Promise((resolve) => setImmediate(resolve)); };
  const answer = async (part) => { await settle(); for (const x of waiting.filter((x) => x.path.includes(part))) x.answer(); await settle(); };
  const rows = () => $("record-panel").querySelectorAll(".side-call");
  const rowOf = (key) => rows().find((x) => x.title === "Call " + key || x.title === key);
  const openNow = async (key) => { const done = context.Calls.open(key); await answer("t-" + key); await done; };
  return { context, $, shown, answer, settle, rows, rowOf, openNow, answers };
}

test("choosing another call keeps the list next to it, and the last choice wins", async () => {
  const { context, $, rows, rowOf, openNow, answer } = desk();
  await openNow("a");
  const side = $("record-panel").querySelector(".calls-side");
  assert.equal(rows().length, 4);
  assert.equal(rowOf("a").attributes["aria-current"], "true");
  side.children[1].scrollTop = 50;
  rowOf("b").onclick(); rowOf("c").onclick();
  await answer("t-c"); await answer("t-b");
  assert.equal(context.Calls.current, "c");
  assert.equal($("record-panel").querySelector(".calls-side"), side);
  assert.equal(side.children[1].scrollTop, 50);
  assert.equal(context.document.activeElement, rowOf("c"));
  assert.equal(rowOf("c").onclick(), undefined, "the open call is not loaded again");
});

test("a deletion or a slow simulation does not take the place of a call chosen after it", async () => {
  let late;
  const { context, $, rowOf, openNow, answer, settle } = desk({ openCall: (id, wanted) => new Promise((resolve) => { late = () => resolve(wanted()); }) });
  await openNow("a");
  const simulation = rowOf("Trial").onclick();
  rowOf("b").onclick();
  await answer("t-b");
  late();
  assert.equal(await simulation, false);
  assert.equal(context.Calls.current, "b");
  const remove = $("record-panel").querySelectorAll(".danger-link")[0];
  let confirm;
  context.askConfirm = () => new Promise((resolve) => { confirm = resolve; });
  const removing = remove.onclick();
  confirm(true);
  rowOf("c").onclick();
  await answer("t-c");
  await removing; await settle();
  assert.equal(context.Calls.current, "c");
});

test("a language switch redraws the list and keeps the call on its way; typing in the search keeps the keyboard", async () => {
  const { context, $, rowOf, openNow, answer } = desk();
  await openNow("a");
  const [find, list] = $("record-panel").querySelector(".calls-side").children;
  assert.equal(find.placeholder, "Search calls");
  rowOf("b").onclick();
  context.language = "ru";
  context.Calls.redraw();
  find.focus();
  await answer("t-b");
  assert.equal(context.Calls.current, "b");
  assert.equal(find.placeholder, "Поиск звонков");
  assert.equal(context.document.activeElement, find);
  list.scrollTop = 90;
  find.value = "call c"; find.oninput();
  assert.equal(list.scrollTop, 0);
  assert.equal($("record-panel").querySelectorAll(".side-call").length, 1);
});

test("a language switch keeps a simulation or the history that is on its way", async () => {
  const asked = [];
  const { context, shown, rowOf, openNow, settle } = desk({ openCall: (id, wanted) => new Promise((resolve) => asked.push(() => resolve(wanted()))) });
  await openNow("a");
  const first = rowOf("Trial").onclick();
  const second = context.Calls.redraw();
  asked.forEach((answer) => answer());
  assert.deepEqual([await first, await second], [false, true]);
  const history = context.Calls.history();
  const again = context.Calls.redraw();
  await Promise.all([history, again]); await settle();
  assert.equal(shown.at(-1), "history-panel");
});

test("a deletion that ends late updates the same call and the history", async () => {
  const { context, $, answers, openNow, answer, settle } = desk();
  await openNow("a");
  let deleted;
  const usual = context.api;
  context.api = (path, body, method) => (method === "DELETE" ? new Promise((resolve) => { deleted = resolve; }) : usual(path, body, method));
  const calls = answers["/history"]();
  const removing = $("record-panel").querySelector(".danger-link").onclick();
  await settle();
  const again = context.Calls.redraw();
  await answer("t-a"); await again;
  answers["/history"] = () => calls.map((x) => (x.key === "a" ? { ...x, transcript_id: null } : x));
  deleted();
  await removing;
  assert.equal($("record-panel").querySelector(".danger-link"), undefined);

  await openNow("b");
  const other = $("record-panel").querySelector(".danger-link").onclick();
  await settle();
  await context.Calls.history();
  answers["/history"] = () => calls.filter((x) => x.key !== "b");
  deleted();
  await other;
  assert.ok($("history").querySelectorAll(".call-open").length === 3 && !$("history").textContent.includes("Call b"));
});
