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
