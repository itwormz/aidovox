import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const path = new URL("../../src/aidovox/web/static/cases.js", import.meta.url);
const context = vm.createContext({ window: {}, language: "ru" });
vm.runInContext(readFileSync(path, "utf8"), context);
const cases = context.window.Cases;

const QUESTIONS = [
  { key: "organization", kind: "text", required: true },
  { key: "want", kind: "choice", required: true, options: [{ value: "status" }, { value: "reschedule" }] },
  { key: "windows", kind: "text", required: false, required_when: { want: "reschedule" } },
  { key: "details", kind: "lines", required: false },
];

test("answers are trimmed and unanswered questions are left out", () => {
  const answers = cases.collect(QUESTIONS, {
    organization: "  Example Shop ",
    want: "status",
    windows: "   ",
    details: "First\n\nSecond\n",
    unknown: "ignored",
  });
  assert.deepEqual({ ...answers }, { organization: "Example Shop", want: "status", details: "First\n\nSecond\n" });
});

test("a question becomes required when another answer asks for it", () => {
  const windows = QUESTIONS[2];
  assert.equal(cases.isRequired(windows, { want: "status" }), false);
  assert.equal(cases.isRequired(windows, { want: "reschedule" }), true);
  assert.equal(cases.isRequired(QUESTIONS[0], {}), true);
  assert.deepEqual({ ...cases.missing(QUESTIONS, { want: "reschedule" }) }, { organization: "required", windows: "required" });
  assert.deepEqual({ ...cases.missing(QUESTIONS, { organization: "E", want: "status" }) }, {});
});

test("error codes read in the interface language", () => {
  context.language = "en";
  assert.equal(cases.errorText("required"), "An answer is needed");
  assert.equal(cases.errorText("something_new"), "Check the answer");
  context.language = "ru";
  assert.equal(cases.errorText("invalid_phone"), "Начните с + и кода страны, дальше только цифры");
});
