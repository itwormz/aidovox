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
    { kind: "retry", text: "A service did not answer at once", count: 1, turns: [] },
  ]);
});

test("the week counts calls with a problem, not the problems", () => {
  const now = 1e12, call = (key, outcome, days = 1) => ({ key, created_at: now / 1000 - days * 86400, outcome: { outcome } });
  const calls = [call("a", "resolved"), call("b", "hung_up"), call("c", "resolved"), call("old", "resolved", 8)];
  const found = { a: [{ kind: "slow" }, { kind: "slow" }], b: [{ kind: "slow" }, { kind: "unheard" }], old: [{ kind: "reask" }] };
  const { recent, checked, reached, frequent } = diagnostics().week(calls, found, now);
  assert.deepEqual([recent.length, checked.length, reached], [3, 2, 2]);
  assert.deepEqual(plain(frequent), [{ kind: "slow", calls: 2 }, { kind: "unheard", calls: 1 }]);
});

function monitor() {
  const context = { language: "en", setInterval() {}, document: {} };
  context.window = context;
  vm.runInNewContext(source, context);
  vm.runInNewContext(readFileSync(new URL("../../src/aidovox/web/static/live-monitor.js", import.meta.url), "utf8"), context);
  return context.LiveMonitor;
}

test("the volume keeps the loudest sample of each side for a second", () => {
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
  for (let slot = 0; slot < 100; slot++) hear(frame(5), 2000 + slot * 100);
  assert.equal(heard[1].size, 10);
});

test("the speed of the replies is told in words", () => {
  const { verdict } = monitor();
  assert.equal(verdict([]), "");
  assert.equal(verdict([turn(), turn({ segment_to_first_pcm_ms: 2500 })]), "Replies on average after 1.9 s");
});

test("one sentence says what is happening now", () => {
  const { doing } = monitor();
  assert.equal(doing({ stage: "llm" }, 0, 0)[0], "busy");
  assert.equal(doing({ stage: "listening" }, 0.3, 0)[0], "them");
  assert.equal(doing({ stage: "playback" }, 0, 0.3)[1], "The assistant is speaking");
  assert.equal(doing({ stage: "playback", takeover: true }, 0, 0.3)[1], "You are speaking");
});
