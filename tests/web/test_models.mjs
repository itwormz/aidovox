import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/models.js", import.meta.url), "utf8");

function element(tag) {
  return {
    tag, isConnected: true, clientWidth: 1, hidden: false, children: [], attributes: {}, textContent: "", className: "", value: "",
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    prepend(...items) { this.children.unshift(...items); },
    setAttribute(name, value) { this.attributes[name] = value; },
    replaceWith(item) { this.replacement = item; },
  };
}
const all = (root, tag) => [root, ...root.children.flatMap((item) => all(item, null))].filter((item) => !tag || item.tag === tag);

function page(health = { ok: true }, names = [], extra = {}) {
  const sent = [];
  const context = vm.createContext({
    document: { createElement: element }, language: "en", URL, window: { Bridge: { own: (address) => address.startsWith("http://127.0.0.1"), models: async () => names, help: () => "", offline: () => "" } }, t: (key) => key,
    run: (action) => action(),
    api: async (path, body, method = "POST") => { 
      sent.push([method, path, body]);
      if (path.endsWith("/test")) return { health };
      const component = path.split("/")[4], active = path.endsWith("/activate");
      const last = sent.findLast(([verb]) => verb === "PUT")?.[2] || {};
      return { ...last, component, active, state: active ? "active" : "saved_untested", credential_configured: Boolean(last.token) };
    },
    ...extra,
  });
  vm.runInContext(source, context);
  return { ...context.window.Models, sent };
}
const empty = { component: "decision", state: "draft", active: false, model_id: "", base_url: null };

// `buttons`: turn on, turn off. On the page the main one stands last.
function form(card) {
  const [service] = all(card, "select"), [address, model, token] = all(card, "input");
  return { card, service, address, model, token, buttons: all(card, "button").filter((button) => !["Listen", "Female", "Male"].includes(button.textContent)).reverse() };
}

test("a local model is saved, checked and turned on without a key", async () => {
  const { card, sent } = page();
  const { card: box, service, buttons } = form(card(empty));
  service.value = "3";
  service.onchange();
  assert.equal(buttons[1].hidden, true);
  await buttons[0].onclick();
  assert.deepEqual(sent.map(([method, path]) => method + " " + path.split("/").pop()), ["PUT decision", "POST test", "POST activate"]);
  const { source_kind, base_url, model_id, token } = sent[0][2];
  assert.deepEqual([source_kind, base_url, model_id, token], ["local_endpoint", "http://127.0.0.1:11434/v1", "nimble", undefined]);
  assert.ok(all(box.replacement).some((item) => item.textContent === "On"));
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

test("only the addresses the tab can reach go through it", async () => {
  const { card, sent } = page();
  const { service, address, buttons } = form(card(empty));
  service.value = "2";
  service.onchange();
  address.value = "http://[::1]:11434/v1";
  address.oninput();
  await buttons[0].onclick();
  assert.deepEqual([sent[0][2].source_kind, sent[0][2].via_browser], ["local_endpoint", false]);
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
  assert.deepEqual([address.value, model.value, voice.value], ["https://openrouter.ai/api/v1", "google/gemini-3.8-flash-lite-tts", "Charon"]);
  token.value = "synthetic-key";
  await cloud.buttons[0].onclick();
  assert.equal(sent[0][1], "/api/voice/profiles/tts");
  const { adapter, source_kind, voice: speaker } = sent[0][2];
  assert.deepEqual([adapter, source_kind, speaker], ["openai_compatible", "external_endpoint", "Charon"]);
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
  const { card } = page({ ok: false, code: "connect" });
  const box = card({ component: "decision", state: "active", active: true, model_id: "nimble", base_url: "http://127.0.0.1:11434/v1" });
  const { buttons } = form(box);
  await buttons[0].onclick();
  assert.equal(buttons[1].hidden, true);
  assert.equal(all(box).some((item) => item.textContent === "On"), false);
  assert.ok(all(box).some((item) => /host\.docker\.internal/.test(item.textContent)));
  assert.equal(box.replacement, undefined);
});

test("the form follows what a failed save stored", async () => {
  const { card } = page({ ok: false, code: "connect" });
  const box = card({ component: "llm", state: "active", active: true, model_id: "cloud", base_url: "https://openrouter.ai/api/v1", credential_configured: true, timeout_seconds: 5 });
  const { service, model, token, buttons } = form(box);
  assert.equal(token.placeholder, "Key saved");
  service.value = "1";
  service.onchange();
  model.value = "small";
  await buttons[0].onclick();
  // The key went away with the old service, and the heading names the new model.
  service.value = "0";
  service.onchange();
  assert.equal(token.placeholder, "");
  assert.ok(all(box).some((item) => /^small · Ollama/.test(item.textContent)));
});

test("another server gets the default time to answer", async () => {
  const { card, sent } = page();
  const { service, buttons } = form(card({ component: "llm", state: "active", active: true, model_id: "cloud", base_url: "https://openrouter.ai/api/v1", timeout_seconds: 5 }));
  service.value = "1";
  service.onchange();
  await buttons[0].onclick();
  assert.equal(sent[0][2].timeout_seconds, 60);
});

const catalog = {
  "elevenlabs/": { female: ["sarah"], male: ["george", "will"], neutral: ["river"] },
  "google/gemini-": { female: ["Kore"], male: ["Charon"] },
};
const speech = { component: "tts", state: "active", active: true, model_id: "google/gemini-3.8-flash-lite-tts", voice: "Charon", base_url: "https://openrouter.ai/api/v1", credential_configured: true };

test("known voices are chosen from a list by gender, others are typed", async () => {
  const { card, sent } = page();
  const box = card(speech, catalog), [, picker] = all(box, "select"), [, , voice] = all(box, "input");
  const [female, male] = ["Female", "Male"].map((label) => all(box, "button").find((button) => button.textContent === label));
  const offered = () => all(picker, "option").map((option) => option.value);
  assert.deepEqual([picker.value, voice.row.hidden, offered(), male.attributes["aria-pressed"]], ["Charon", true, ["Charon", ""], "true"]);
  assert.ok(all(box).some((item) => /Charon, male/.test(item.textContent)));
  female.onclick();
  assert.deepEqual([picker.value, offered(), female.attributes["aria-pressed"], male.attributes["aria-pressed"]], ["Kore", ["Kore", ""], "true", "false"]);
  assert.ok(all(box).some((item) => /as a woman/.test(item.textContent)));
  await form(box).buttons.find((button) => button.textContent === "Save").onclick();
  assert.equal(sent[0][2].voice, "Kore");
  picker.value = "";
  picker.onchange();
  assert.deepEqual([voice.value, voice.row.hidden, female.attributes["aria-pressed"]], ["", false, "false"]);
});

test("a neutral voice has no gender and stays in the list of either", () => {
  const { card } = page();
  const box = card({ ...speech, model_id: "elevenlabs/eleven-v4", voice: "river" }, catalog), [, picker] = all(box, "select"), [, model, voice] = all(box, "input");
  const pressed = () => all(box, "button").filter((button) => button.attributes["aria-pressed"] === "true").length;
  assert.deepEqual([picker.value, pressed()], ["river", 0]);
  all(box, "button").find((button) => button.textContent === "Male").onclick();
  assert.deepEqual(all(picker, "option").map((option) => option.value), ["george", "will", "river", ""]);
  picker.value = "river";
  picker.onchange();
  assert.deepEqual([picker.value, pressed()], ["river", 0]);
  model.value = "google/gemini-9";
  model.oninput();
  assert.equal(voice.value, "Charon");
});

test("another model keeps the gender of the voice, an unknown one its name", () => {
  const { card } = page();
  const box = card(speech, catalog), [, picker] = all(box, "select"), [, model, voice] = all(box, "input");
  model.value = "elevenlabs/eleven-v4";
  model.oninput();
  assert.deepEqual([voice.value, picker.value], ["george", "george"]);
  model.value = "own-speech";
  model.oninput();
  assert.deepEqual([voice.value, voice.row.hidden, picker.row.hidden], ["george", false, true]);
});

test("a typed voice name is kept, and a listed one is recognized", () => {
  const { card } = page();
  const box = card({ ...speech, model_id: "elevenlabs/eleven-v4", voice: "will" }, catalog), [, picker] = all(box, "select"), [, model, voice] = all(box, "input");
  all(box, "button").find((button) => button.textContent === "Male").onclick();
  assert.equal(voice.value, "will");
  picker.value = "";
  picker.onchange();
  voice.value = "sarah";
  voice.onchange();
  assert.deepEqual([picker.value, voice.row.hidden], ["sarah", true]);
  picker.value = "";
  picker.onchange();
  voice.value = "my-clone";
  voice.onchange();
  for (const id of ["", "google/gemini-9"]) { model.value = id; model.oninput(); }
  assert.equal(voice.value, "my-clone");
  // The same when the name is typed while the model is an unknown one.
  all(box, "button").find((button) => button.textContent === "Male").onclick();
  model.value = "own-speech";
  model.oninput();
  voice.value = "my-clone";
  voice.onchange();
  model.value = "elevenlabs/eleven-v4";
  model.oninput();
  assert.deepEqual([voice.value, voice.row.hidden], ["my-clone", false]);
});

test("a model ID typed by hand keeps the gender too", () => {
  const { card } = page();
  const box = card(speech, catalog), [, , voice] = all(box, "input"), [, model] = all(box, "input");
  model.value = "elevenlabs/eleven-v4";
  model.oninput();
  const id = "google/gemini-3.8-flash-lite-tts";
  for (let end = 0; end <= id.length; end++) { model.value = id.slice(0, end); model.oninput(); }
  assert.equal(voice.value, "Charon");
});

test("samples never overlap, and one that comes late stays silent", async () => {
  const sounds = [], replies = [];
  class AudioContext {
    constructor() { this.log = []; sounds.push(this.log); }
    close() { this.log.push("close"); }
    async decodeAudioData() { return {}; }
    createBufferSource() { return { connect() {}, start: () => this.log.push("start") }; }
  }
  const { card } = page(undefined, undefined, { AudioContext, atob, Uint8Array, api: () => new Promise((done) => { replies.push(() => done({ audio_base64: "" })); }) });
  const box = card(speech, catalog), [address] = all(box, "input");
  const listen = all(box, "button").find((button) => button.textContent === "Listen");
  const first = listen.onclick();
  replies[0]();
  await first;
  const second = listen.onclick();
  assert.deepEqual(sounds, [["start", "close"], []]);
  box.clientWidth = 0;
  address.value = "https://other.example/v1";
  replies[1]();
  await second;
  assert.deepEqual(sounds[1], ["close"]);
  assert.equal(listen.disabled, true);
});

test("a sample needs the saved key of the same service", () => {
  const { card } = page();
  const box = card(speech, catalog), [address] = all(box, "input");
  const listen = all(box, "button").find((button) => button.textContent === "Listen");
  assert.equal(listen.disabled, false);
  for (const [url, off] of [["https://openrouter.ai/other/v1", true], ["https://openrouter.ai/api/v1/", false], ["https://other.example/v1", true]]) {
    address.value = url;
    address.oninput();
    assert.equal(listen.disabled, off, url);
  }
  const missing = all(card(fresh("tts"), catalog), "button").find((button) => button.textContent === "Listen");
  assert.equal(missing.disabled, true);
});

test("a model the app once ran itself does not fill the form", () => {
  const { card } = page();
  const box = card({ component: "tts", state: "failed", active: false, model_id: "old/model", voice: "/srv/demo/reference.wav", base_url: null });
  const [address, model, voice] = all(box, "input");
  assert.deepEqual([address.value, model.value, voice.value], ["https://openrouter.ai/api/v1", "google/gemini-3.8-flash-lite-tts", "Charon"]);
  assert.ok(all(box).some((item) => item.textContent === "Failed"));
  assert.equal(all(box).some((item) => /old\/model/.test(item.textContent)), false);
});

test("an active synthetic model is not shown as on", () => {
  const { card } = page();
  const box = card({ component: "llm", state: "active", active: true, placeholder: true, model_id: "fake", base_url: null });
  assert.equal(all(box).some((item) => item.textContent === "On"), false);
  assert.equal(form(box).buttons[0].textContent, "Check and turn on");
});

test("the quick setup is offered until a model is connected", () => {
  const { start } = page();
  const none = ["stt", "llm", "tts"].map(fresh);
  assert.ok(start(none, () => {}));
  assert.ok(start([...none, { ...speech, component: "decision" }], () => {}));
  assert.ok(start([{ ...speech, placeholder: true }], () => {}));
  assert.equal(start([...none, speech], () => {}), null);
});

test("the offer of the quick setup goes away with the first connected model", async () => {
  const { start, card } = page();
  const banner = start([fresh("llm")], () => {});
  let gone = false;
  banner.remove = () => { gone = true; };
  await form(card(fresh("llm"))).buttons[0].onclick();
  assert.equal(gone, true);
});

test("a missing voice is chosen for the speech model", () => {
  const { advice, ADVISED, SPEECH } = page();
  const fields = Object.fromEntries(Object.entries({ stt: ADVISED.stt.model, llm: ADVISED.llm.model, tts: SPEECH[1].model, voice: "" }).map(([key, value]) => [key, { value }]));
  advice(fields, catalog);
  assert.equal(fields.voice.value, "george");
});

test("the recommended set writes to the fields of the quick setup and adds up the price", () => {
  const { advice, ADVISED, SPEECH } = page();
  const fields = Object.fromEntries(Object.entries({ stt: ADVISED.stt.model, llm: ADVISED.llm.model, tts: SPEECH[0].model, voice: "Charon" }).map(([key, value]) => [key, { value }]));
  const box = advice(fields, catalog);
  const press = (label) => all(box, "button").find((button) => button.textContent === label).onclick();
  const shows = (text) => all(box).some((item) => item.textContent === text);
  assert.ok(shows("~$0.06"));
  press("Female");
  assert.equal(fields.voice.value, "Kore");
  press("Faster");
  assert.deepEqual([fields.tts.value, fields.voice.value], ["elevenlabs/eleven-flash-v2.5", "sarah"]);
  assert.ok(shows("~$0.10"));
  fields.tts.value = "google/gemini-9";
  fields.tts.oninput();
  assert.equal(fields.voice.value, "Kore");
  fields.voice.value = "";
  fields.voice.oninput();
  assert.equal(fields.voice.value, "");
  fields.voice.value = "my-clone";
  fields.voice.oninput();
  fields.tts.value = "elevenlabs/eleven-v4";
  fields.tts.oninput();
  assert.equal(fields.voice.value, "my-clone");
  fields.voice.value = "sarah";
  fields.voice.oninput();
  fields.tts.value = "own-speech";
  fields.tts.oninput();
  fields.voice.value = "my-clone";
  fields.voice.oninput();
  fields.tts.value = "google/gemini-9";
  fields.tts.oninput();
  assert.equal(fields.voice.value, "my-clone");
  // A model of the user's own has no known price, so there is no total.
  fields.llm.value = "own/model";
  fields.llm.oninput();
  assert.ok(shows("own/model"));
  assert.equal(shows("Total"), false);
});
