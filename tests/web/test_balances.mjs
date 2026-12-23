import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/balances.js", import.meta.url), "utf8");

function balances(reply, refresh = null) {
  const context = vm.createContext({
    document: { getElementById: () => refresh, createElement: () => ({ append() {}, replaceChildren() {}, setAttribute() {} }) },
    language: "en", window: {}, setTimeout: () => 0,
    api: (path) => {
      const found = typeof reply === "function" ? reply(path) : reply;
      return found instanceof Error ? Promise.reject(found) : Promise.resolve({ balances: found });
    },
  });
  vm.runInContext(source, context);
  return context.window.Balances;
}
const router = {
  title: "OpenRouter", unit: "USD", low: true, spending: { total: 2 },
  amounts: [{ kind: "virtual", remaining: 0.5, total: 8 }],
};

test("the call confirmation names only accounts that run low", async () => {
  const text = await balances([router, { ...router, title: "Telnyx", low: false }]).warning();
  assert.equal(text, "⚠ Running low: OpenRouter — $0.50 of $8.00 · my balance");
});

test("no warning when nothing is low or balances are unavailable", async () => {
  assert.equal(await balances([{ ...router, low: false }]).warning(), "");
  assert.equal(await balances(new Error("forbidden")).warning(), "");
});

test("an account without a balance shows what was spent", () => {
  assert.equal(balances([]).describe({ ...router, amounts: [] }).join(), "spent $2.00");
});

test("signing out removes the card, also when a reply arrives later", async () => {
  const { render, clear } = balances([router]);
  const card = { hidden: false, items: ["typed key"], replaceChildren(...items) { this.items = items; } };
  const late = render(card);
  clear(card);
  await late;
  assert.equal(card.hidden, true);
  assert.equal(card.items.length, 0);
});

test("the figures can be asked for again after an error", async () => {
  const refresh = {}, asked = [];
  const { render } = balances((path) => { asked.push(path); return asked.length === 1 ? new Error("offline") : []; }, refresh);
  const card = { hidden: true, items: [], replaceChildren(...items) { this.items = items; }, append(item) { this.items.push(item); } };
  await render(card);
  assert.equal(card.items[0].textContent, "Could not get the balances.");
  await refresh.onclick();
  assert.deepEqual(asked, ["/api/balances", "/api/balances?refresh=true"]);
  assert.equal(card.items[0].textContent, "There are no paid connections yet.");
  assert.equal(refresh.disabled, false);
});
