import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const path = new URL("../../src/aidovox/web/static/line-tones.js", import.meta.url);
const context = vm.createContext({ window: {}, atob, TextDecoder, Uint8Array, JSON, String });
vm.runInContext(readFileSync(path, "utf8"), context);
const tones = context.window.LineTones;

test("line number follows the release number", () => {
  assert.equal(tones.number("0.0.1"), "001");
  assert.equal(tones.number("1.2.3"), "123");
  assert.equal(tones.number("0.0.0+source"), "000");
  assert.equal(tones.number(""), "0");
});

test("both interface languages carry the same dialog texts", () => {
  const ru = tones.words("ru"), en = tones.words("en");
  assert.deepEqual(Object.keys(ru).sort(), Object.keys(en).sort());
  assert.equal(ru.script.length, en.script.length);
  assert.deepEqual(ru.script.map(([who]) => who), en.script.map(([who]) => who));
  assert.equal(tones.words("de").title, en.title);
});
