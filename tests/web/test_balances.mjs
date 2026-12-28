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

const page = { activeElement: null };
function element(tag) {
  return {
    tag, hidden: false, children: [], attributes: {}, textContent: "", className: "", style: {}, typed: "",
    get value() { return this.typed; },
    set value(value) { this.typed = String(value); },
    // As in a browser, moving an element drops the focus inside it.
    append(...items) {
      if (items.some((item) => item.children && item.contains(page.activeElement))) page.activeElement = null;
      this.children.push(...items);
    },
    replaceChildren(...items) { this.children = items; },
    contains(item) { return all(this).includes(item); },
    setAttribute(name, value) { this.attributes[name] = value; },
    focus() { page.activeElement = this; },
  };
}
const all = (root, tag) => [root, ...(root.children || []).flatMap((item) => all(item))].filter((item) => !tag || item.tag === tag);
const account = {
  id: "openrouter.ai", title: "OpenRouter", unit: "USD", components: ["llm"], threshold: 1, spending: { total: 2 },
  amounts: [{ kind: "virtual", remaining: 5, total: 8 }], can_set_virtual: true, can_add_management_key: true,
};

function screen(sources, answer = () => sources) {
  const sent = [], card = element("div"), refresh = {};
  const context = vm.createContext({
    document: Object.assign(page, { activeElement: null, getElementById: () => refresh, createElement: element }), language: "en", window: {}, setTimeout: () => 0,
    api: async (path, body, method) => {
      if (method) sent.push([method, path, body]);
      return { balances: await answer(path, body, method) };
    },
  });
  vm.runInContext(source, context);
  const { Balances } = context.window;
  Balances.draw(card, sources);
  const row = (index = 0) => {
    const box = all(card, "div").filter((item) => /^balance( low)?$/.test(item.className))[index];
    const form = all(box, "div").find((item) => item.className === "balance-settings");
    const button = (text) => all(form, "button").find((item) => item.textContent === text);
    return { form, gear: all(box, "button").find((item) => item.className === "icon-button"), inputs: all(form, "input"), save: button("Save"), discard: button("Discard"), text: all(form).map((item) => item.textContent).join(" ") };
  };
  const type = (input, value) => { input.value = value; input.oninput(); };
  return { Balances, card, refresh, sent, row, type };
}

test("one button saves every change of an account in one request and the form stays open", async () => {
  const { Balances, sent, row, type } = screen([account]);
  assert.equal(row().form.hidden, true);
  row().gear.onclick();
  assert.equal(row().save.disabled, true);
  const [virtual, threshold, key] = row().inputs;
  type(virtual, "8");
  type(threshold, "2");
  type(key, "synthetic-manager");
  assert.equal(Balances.hasChanges(), true);
  await row().save.onclick();
  assert.equal(JSON.stringify(sent), JSON.stringify([["PUT", "/api/balances/openrouter.ai", { virtual_amount: 8, threshold: 2, management_key: "synthetic-manager" }]]));
  assert.equal(row().form.hidden, false);
  assert.match(row().text, /Saved/);
  assert.equal(Balances.hasChanges(), false);
});

test("changing the threshold does not start the balance again", async () => {
  const { sent, row, type } = screen([account]);
  type(row().inputs[1], "3");
  await row().save.onclick();
  assert.equal(JSON.stringify(sent[0][2]), '{"threshold":3}');
});

test("a refused key keeps what was typed and names the field", async () => {
  const { row, type } = screen([account], () => { throw new Error("management_key_rejected"); });
  const [virtual, , key] = row().inputs;
  type(virtual, "0");
  type(key, "ordinary-key");
  await row().save.onclick();
  assert.match(row().text, /above 0, up to 1,000,000/);
  type(virtual, "9");
  await row().save.onclick();
  assert.match(row().text, /must be a management key/);
  assert.equal(row().inputs[0].value, "9");
  assert.equal(row().save.disabled, false);
});

test("saving or refreshing one account keeps what is typed for another", async () => {
  const { refresh, card, Balances, row, type } = screen([account, { ...account, id: "openrouter.ai:stt" }]);
  await Balances.render(card);
  type(row(1).inputs[0], "7");
  type(row(0).inputs[1], "2");
  await row(0).save.onclick();
  await refresh.onclick();
  assert.equal(row(1).inputs[0].value, "7");
  row(1).discard.onclick();
  assert.equal(row(1).inputs[0].value, "5");
});

test("figures asked for before a save do not replace its answer", async () => {
  let late;
  const { card, Balances, row, type } = screen([account], (_path, _body, method) =>
    method ? [{ ...account, threshold: 2 }] : new Promise((resolve) => { late = resolve; }));
  const loading = Balances.render(card);
  type(row().inputs[1], "2");
  await row().save.onclick();
  late([account]);
  await loading;
  assert.equal(row().inputs[1].value, "2");
});

test("a saved key and the balance of a replaced key are removed only by their ticks", async () => {
  const { sent, row, type } = screen([{ ...account, amounts: [], virtual_outdated: true, management_key: true }]);
  assert.equal(row().save.disabled, true);
  type(row().inputs.find((item) => item.value === "1"), "3");
  await row().save.onclick();
  assert.equal(JSON.stringify(sent[0][2]), '{"threshold":3}');
  for (const check of row().inputs.filter((item) => item.type === "checkbox")) {
    check.checked = true;
    check.onchange();
  }
  await row().save.onclick();
  assert.equal(JSON.stringify(sent[1][2]), '{"virtual_amount":null,"management_key":null}');
});

test("a chosen removal is not undone by new figures", async () => {
  let reply = [{ ...account, amounts: [], virtual_outdated: true }];
  const { Balances, card, sent, row } = screen(reply, () => reply);
  const check = row().inputs.find((item) => item.type === "checkbox");
  check.checked = true;
  check.onchange();
  reply = [account];
  await Balances.render(card);
  await row().save.onclick();
  assert.equal(JSON.stringify(sent.at(-1)[2]), '{"virtual_amount":null}');
});

test("what is typed outlives a provider failure and a failed load", async () => {
  const telnyx = { ...account, id: "telnyx", can_set_virtual: false, can_add_management_key: false };
  let answer = [{ ...telnyx, amounts: [] }];
  const { refresh, card, Balances, row, type } = screen([telnyx], () => {
    if (answer instanceof Error) throw answer;
    return answer;
  });
  await Balances.render(card);
  Balances.draw(card, [telnyx]);
  type(row().inputs[0], "4");
  await refresh.onclick();
  assert.equal(row().inputs[0].value, "4");
  answer = new Error("offline");
  await Balances.render(card);
  assert.equal(row().inputs[0].value, "4");
  assert.match(all(card).map((item) => item.textContent).join(" "), /Could not get the balances/);
});

test("an untouched field of a kept form takes the new figure", () => {
  const { card, Balances, row, type } = screen([account]);
  type(row().inputs[1], "2");
  Balances.draw(card, [{ ...account, amounts: [{ kind: "virtual", remaining: 3, total: 8 }] }]);
  assert.deepEqual(row().inputs.slice(0, 2).map((item) => item.value), ["3", "2"]);
});

test("saves go one after another and none is sent after signing out", async () => {
  const waiting = [];
  const second = { ...account, id: "openrouter.ai:stt" };
  const { Balances, card, sent, row, type } = screen([account, second], () => new Promise((resolve) => waiting.push(resolve)));
  type(row(0).inputs[1], "3");
  type(row(1).inputs[1], "4");
  const saves = [row(0).save.onclick(), row(1).save.onclick()];
  await new Promise(setImmediate);
  assert.equal(sent.length, 1);
  assert.equal(row(1).inputs[1].disabled, true);
  Balances.clear(card);
  waiting[0]([account, second]);
  await Promise.all(saves);
  assert.equal(sent.length, 1);
  assert.equal(card.children.length, 0);
});

test("a finished save leaves the focus where the user is typing", async () => {
  const { row, type } = screen([account, { ...account, id: "openrouter.ai:stt" }]);
  type(row(0).inputs[1], "2");
  const saving = row(0).save.onclick();
  const field = row(1).inputs[0];
  field.focus();
  type(field, "7");
  await saving;
  assert.equal(page.activeElement, field);
});
