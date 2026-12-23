import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/balances.js", import.meta.url), "utf8");

function balances(reply) {
  const context = vm.createContext({
    language: "en", window: {}, setTimeout: () => 0,
    api: () => (reply instanceof Error ? Promise.reject(reply) : Promise.resolve({ balances: reply })),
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
