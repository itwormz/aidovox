import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/diagnostics.js", import.meta.url), "utf8");

function diagnostics(language = "en") {
  const context = { language, setInterval() {} };
  context.window = context;
  vm.runInNewContext(source, context);
  return context.Diagnostics;
}
const turn = (more) => ({ segment_to_first_pcm_ms: 1300, stt_ms: 300, llm_ms: 700, tts_buffer_ms: 120, ...more });
const plain = (value) => JSON.parse(JSON.stringify(value));

test("times are seconds with one decimal place", () => {
  assert.equal(diagnostics("ru").seconds(1340), "1,3 с");
  assert.equal(diagnostics("en").seconds(1000), "1.0 s");
});

test("the stages add up to the pause", () => {
  const { split } = diagnostics();
  assert.deepEqual(plain(split(turn())), { pause: 1300, stt: 300, llm: 700, tts: 300 });
  // Recognition that finished during the silence can outlast the pause itself.
  assert.deepEqual(plain(split(turn({ segment_to_first_pcm_ms: 200 }))), { pause: 200, stt: 200, llm: 0, tts: 0 });
});

test("a tile says whether the time is normal", () => {
  const { state } = diagnostics();
  assert.deepEqual(plain(state("pause", 1300)), ["ok", "target up to 1.5 s"]);
  assert.equal(state("llm", 1000)[0], "warn");
  assert.equal(state("llm", 4000)[0], "bad");
});
