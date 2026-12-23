import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/diagnostics.js", import.meta.url), "utf8");

function diagnostics(language = "en") {
  const context = { language, setInterval() {}, alertText: (code) => code };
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

test("the pause is what the other side hears, and the stages add up to it", () => {
  const { split, isLong } = diagnostics();
  const heard = split(turn({ vad_silence_target_ms: 600 }));
  assert.deepEqual(plain(heard), { pause: 1900, wait: 600, stt: 300, llm: 700, tts: 300 });
  assert.equal(isLong(heard.pause), false);
  // A phrase cut at its longest length did not end with silence.
  assert.equal(split(turn({ vad_silence_target_ms: 600, silence_ms: 0 })).pause, 1300);
  // Recognition that finished during the silence can outlast the rest of the pause.
  assert.deepEqual(plain(split(turn({ segment_to_first_pcm_ms: 200 }))), { pause: 200, wait: 0, stt: 200, llm: 0, tts: 0 });
});

test("problems are told in words, the serious first, with every place", () => {
  const list = [
    { kind: "slow", turn: 2, stage: "llm" }, { kind: "slow", turn: 5, stage: "llm" }, { kind: "slow", turn: 6, stage: "tts" },
    { kind: "unheard", turn: 3 }, { kind: "retry" }, { kind: "unknown to this page", turn: 1 },
  ];
  assert.deepEqual(plain(diagnostics().grouped(list)), [
    { kind: "unheard", text: "Did not hear the other side", count: 1, turns: [3] },
    { kind: "slow", text: "Was slow to reply, waiting for the model", count: 3, turns: [2, 5, 6] },
    { kind: "retry", text: "Repeated requests", count: 1, turns: [] },
  ]);
});

test("a tile says whether the time is normal", () => {
  const { state } = diagnostics();
  assert.deepEqual(plain(state("pause", 2000)), ["ok", "normal"]);
  assert.equal(state("llm", 1000)[0], "warn");
  assert.equal(state("llm", 4000)[0], "bad");
});

test("events are counted by day, today last", () => {
  const now = new Date(2026, 0, 14, 12).getTime(), hour = 3600;
  const at = [now / 1000 - hour, now / 1000 - 24 * hour, now / 1000 - 25 * hour, now / 1000 - 9 * 24 * hour];
  assert.deepEqual(plain(diagnostics().byDay(at, now)), [0, 0, 0, 0, 0, 2, 1]);
});

test("the week lists the problems that occurred and always the usual three", () => {
  const now = 1e12, at = (days) => now / 1000 - days * 86400;
  const calls = [["a", "resolved", 1], ["b", "dropped", 2], ["old", "dropped", 8]].map(([key, outcome, days]) => ({ key, created_at: at(days), outcome: { outcome } }));
  const found = { a: [{ kind: "slow" }, { kind: "slow" }], b: [{ kind: "slow" }, { kind: "unheard" }], old: [{ kind: "reask" }] };
  assert.deepEqual(plain(diagnostics().week(calls, found, now)), [
    { kind: "slow", times: [at(1), at(1), at(2)] },
    { kind: "unheard", times: [at(2)] },
    { kind: "broken", times: [at(2)] },
    { kind: "retry", times: [] },
  ]);
});

test("the week starts with its first day, so the figures and the bars agree", () => {
  const now = new Date(2026, 0, 14, 12).getTime(), at = (day, hour) => new Date(2026, 0, day, hour).getTime() / 1000;
  const calls = [at(8, 1), at(7, 13)].map((created_at, key) => ({ key, created_at, outcome: { outcome: "dropped" } }));
  const { week, byDay } = diagnostics();
  const [broken] = week(calls, {}, now);
  assert.deepEqual(plain(broken), { kind: "broken", times: [at(8, 1)] });
  assert.deepEqual(plain(byDay(broken.times, now)), [1, 0, 0, 0, 0, 0, 0]);
});

function monitor() {
  const context = { language: "en", setInterval() {}, document: {} };
  context.window = context;
  vm.runInNewContext(source, context);
  vm.runInNewContext(readFileSync(new URL("../../src/aidovox/web/static/live-monitor.js", import.meta.url), "utf8"), context);
  return context.LiveMonitor;
}

test("the volume keeps the loudest sample of each side for a minute", () => {
  const { hear, heard } = monitor();
  const frame = (level) => {
    const data = new Uint8Array(321);
    data[0] = 1;
    new DataView(data.buffer).setInt16(1, level, true);
    return data.buffer;
  };
  hear(frame(16384), 1000);
  hear(frame(100), 1050);
  assert.equal(heard[0].size, 0);
  assert.deepEqual(plain([...heard[1]]), [[10, 0.5]]);
  for (let slot = 0; slot < 700; slot++) hear(frame(5), 2000 + slot * 100);
  assert.equal(heard[1].size, 600);
});
