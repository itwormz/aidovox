import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/models.js", import.meta.url), "utf8");

function element(tag) {
  return {
    tag, isConnected: true, hidden: false, children: [], attributes: {}, textContent: "", className: "", value: "",
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    prepend(...items) { this.children.unshift(...items); },
    setAttribute(name, value) { this.attributes[name] = value; },
  };
}
const all = (root, tag) => [root, ...root.children.flatMap((item) => all(item, null))].filter((item) => !tag || item.tag === tag);

function page(health = { ok: true }, names = []) {
  const sent = [], reloads = [], panel = { hidden: false };
  const context = vm.createContext({
    document: { createElement: element }, language: "en", URL, window: { Bridge: { own: (address) => address.startsWith("http://127.0.0.1"), models: async () => names, help: () => "", offline: () => "" } }, $: () => panel, t: (key) => key,
    run: (action) => action(), loadModels: async () => reloads.push(1),
    api: async (path, body, method = "POST") => { sent.push([method, path, body]); return { health }; },
  });
  vm.runInContext(source, context);
  return { ...context.window.Models, sent, reloads, panel };
}
const empty = { component: "decision", state: "draft", active: false, model_id: "", base_url: null };

function form(card) {
  const [service] = all(card, "select"), [address, model, token] = all(card, "input");
  return { card, service, address, model, token, buttons: all(card, "button") };
}

test("a local model is saved, checked and turned on without a key", async () => {
  const { card, sent, reloads } = page();
  const { service, buttons } = form(card(empty));
  service.value = "3";
  service.onchange();
  assert.equal(buttons[1].hidden, true);
  await buttons[0].onclick();
  assert.deepEqual(sent.map(([method, path]) => method + " " + path.split("/").pop()), ["PUT decision", "POST test", "POST activate"]);
  const { source_kind, base_url, model_id, token } = sent[0][2];
  assert.deepEqual([source_kind, base_url, model_id, token], ["local_endpoint", "http://127.0.0.1:11434/v1", "nimble", undefined]);
  assert.equal(reloads.length, 1);
});

test("a model on this computer goes through the tab, and only while its address is local", async () => {
  const { card, sent } = page();
  const { service, address, buttons } = form(card(empty));
  service.value = "2";
  service.onchange();
  await buttons[0].onclick();
  assert.deepEqual([sent[0][2].source_kind, sent[0][2].via_browser], ["local_endpoint", true]);
  // Typing another address by hand does not lose the choice.
  address.value = "http://127";
  address.oninput();
  address.value = "http://127.0.0.1:1234/v1";
  address.oninput();
  await buttons[0].onclick();
  assert.equal(sent[3][2].via_browser, true);
  address.value = "https://decisions.example/v1";
  address.oninput();
  await buttons[0].onclick();
  assert.deepEqual([sent[6][2].source_kind, sent[6][2].via_browser], ["external_endpoint", false]);
});

test("a model that fails its check stays off and says why", async () => {
  const { card, sent } = page({ ok: false, code: "auth" });
  const box = card(empty), { token, buttons } = form(box);
  token.value = "synthetic-key";
  await buttons[0].onclick();
  assert.equal(sent.length, 2);
  assert.equal(sent[0][2].token, "synthetic-key");
  assert.equal(token.value, "");
  assert.ok(all(box).some((item) => item.textContent === "The service rejected the key. The model is off."));
});

test("an active model can be turned off and keeps an unknown address", async () => {
  const { card, sent } = page();
  const { service, address, buttons } = form(card({ component: "decision", state: "active", active: true, model_id: "own", base_url: "http://192.0.2.1/v1" }));
  assert.equal(service.value, "4");
  assert.equal(address.value, "http://192.0.2.1/v1");
  await buttons[1].onclick();
  assert.equal(sent[0][1], "/api/voice/profiles/decision/deactivate");
});

test("saving and turning off cannot overlap", async () => {
  const { card } = page();
  const { buttons: [on, off] } = form(card({ component: "decision", state: "active", active: true, model_id: "own", base_url: "http://192.0.2.1/v1" }));
  const saving = on.onclick();
  assert.equal(off.disabled, true);
  await saving;
  assert.equal(off.disabled, false);
  const stopping = off.onclick();
  assert.equal(on.disabled, true);
  await stopping;
  assert.equal(on.disabled, false);
});

const fresh = (component) => ({ component, state: "missing", active: false, model_id: null, base_url: null });

test("speech, dialogue and synthesis are set up in the same card", async () => {
  const { card, sent } = page({ ok: true }, ["chat-small"]);
  const cloud = form(card(fresh("tts")));
  const [address, model, voice, token] = all(cloud.card, "input");
  assert.deepEqual([address.value, model.value, voice.value], ["https://openrouter.ai/api/v1", "elevenlabs/eleven-flash-v2.5", "george"]);
  token.value = "synthetic-key";
  await cloud.buttons[0].onclick();
  assert.equal(sent[0][1], "/api/voice/profiles/tts");
  const { adapter, source_kind, voice: speaker } = sent[0][2];
  assert.deepEqual([adapter, source_kind, speaker], ["openai_compatible", "external_endpoint", "george"]);
  assert.equal(cloud.buttons[1].hidden, true);

  // A local server names its only model itself.
  const local = form(card(fresh("llm")));
  local.service.value = "1";
  local.service.onchange();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual([local.address.value, local.model.value], ["http://127.0.0.1:11434/v1", "chat-small"]);
});

test("an active conversation model is replaced, not turned off, and keeps its own timeout", async () => {
  const { card, sent } = page();
  const { buttons } = form(card({ component: "llm", state: "active", active: true, model_id: "own", base_url: "https://models.example/v1", timeout_seconds: 25 }));
  assert.equal(buttons[1].hidden, true);
  await buttons[0].onclick();
  assert.equal(sent[0][2].timeout_seconds, 25);
});

test("the call page shows each criterion, a failed check or nothing", () => {
  const { checks } = page();
  const [, list] = checks({ criteria: [{ text: "Price", met: true }, { text: "Visit", met: false }, { text: "Name", met: null }] });
  assert.deepEqual(list.children.map((line) => line.children[0].attributes["aria-label"]), ["met", "not met", "unclear"]);
  assert.match(checks({ goal_check: "failed" })[0].textContent, /did not answer/);
  assert.equal(checks({ outcome: "resolved" }).length, 0);
  assert.equal(checks(null).length, 0);
});

test("a failed save shows that a working model is now off", async () => {
  const { card, reloads } = page({ ok: false, code: "connect" });
  const box = card({ component: "decision", state: "active", active: true, model_id: "nimble", base_url: "http://127.0.0.1:11434/v1" });
  const { buttons } = form(box);
  await buttons[0].onclick();
  assert.equal(buttons[1].hidden, true);
  assert.equal(all(box).some((item) => item.textContent === "On"), false);
  assert.ok(all(box).some((item) => /host\.docker\.internal/.test(item.textContent)));
  assert.equal(reloads.length, 0);
});

test("a late check does not reopen the models screen", async () => {
  const { card, panel, reloads } = page();
  const { buttons } = form(card(empty));
  panel.hidden = true;
  await buttons[0].onclick();
  assert.equal(reloads.length, 0);
});
