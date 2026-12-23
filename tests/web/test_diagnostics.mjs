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
  assert.deepEqual(plain(state("pause", 1300)), ["ok", "normal"]);
  assert.equal(state("llm", 1000)[0], "warn");
  assert.equal(state("llm", 4000)[0], "bad");
});

test("events are counted by day, today last", () => {
  const now = new Date(2026, 0, 14, 12).getTime(), hour = 3600;
  const at = [now / 1000 - hour, now / 1000 - 24 * hour, now / 1000 - 25 * hour, now / 1000 - 9 * 24 * hour];
  assert.deepEqual(plain(diagnostics().byDay(at, now)), [0, 0, 0, 0, 0, 2, 1]);
});

test("the sound chart keeps the loudest sample of each side for a minute", () => {
  const context = { language: "en", setInterval() {}, document: {} };
  context.window = context;
  vm.runInNewContext(readFileSync(new URL("../../src/aidovox/web/static/live-monitor.js", import.meta.url), "utf8"), context);
  const frame = (side, level) => {
    const data = new Uint8Array(321);
    data[0] = side;
    new DataView(data.buffer).setInt16(1, level, true);
    return data.buffer;
  };
  context.LiveMonitor.hear(frame(1, 16384), 1000);
  context.LiveMonitor.hear(frame(1, 100), 1050);
  const [them, us] = context.LiveMonitor.heard;
  assert.equal(them.size, 0);
  assert.deepEqual(plain([...us]), [[10, 0.5]]);
  for (let slot = 0; slot < 2000; slot++) context.LiveMonitor.hear(frame(1, 5), slot * 100);
  assert.ok(us.size <= 1201);
});

test("a finished call is laid out from its reply timings", () => {
  const context = { language: "en", setInterval() {}, document: {} };
  context.window = context;
  const read = (name) => readFileSync(new URL("../../src/aidovox/web/static/" + name, import.meta.url), "utf8");
  vm.runInNewContext(read("live-monitor.js"), context);
  vm.runInNewContext(read("diagnostics.js"), context);
  const { length, spans } = context.LiveMonitor.timeline([
    turn({ first_pcm_at: 100, utterance_audio_ms: 2000, reply_audio_ms: 3000, vad_silence_target_ms: 600 }),
  ]);
  assert.equal(length, 6900);
  assert.deepEqual(plain(spans.map(({ kind, start, end }) => [kind, start, end])), [
    ["them", 0, 2000], ["stt", 2600, 2900], ["llm", 2900, 3600], ["tts", 3600, 3900], ["us", 3900, 6900],
  ]);
  assert.equal(context.LiveMonitor.timeline([]).length, 0);
});
