import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (name) => readFileSync(new URL("../../src/aidovox/web/static/" + name, import.meta.url), "utf8");
const page = read("index.html");
const scripts = read("workbench.js") + read("workspace.js");
const values = (text, attribute) => [...text.matchAll(new RegExp(` ${attribute}="([^"]+)"`, "g"))].map((m) => m[1]);
const menu = page.slice(page.indexOf('id="rail-settings"'), page.indexOf("</nav>", page.indexOf('id="rail-settings"')));

test("ids on the page are unique", () => {
  const ids = values(page, "id");
  assert.deepEqual(ids.filter((id, index) => ids.indexOf(id) !== index), []);
});

test("every label of the page has a text in both languages", () => {
  for (const key of new Set(values(page, "data-i18n"))) {
    const pair = new RegExp(`\\b${key}: \\[`).test(scripts);
    const separate = [...scripts.matchAll(new RegExp(`\\b${key}: "`, "g"))].length;
    assert.ok(pair || separate >= 2, key);
  }
});

test("every menu icon exists", () => {
  for (const name of new Set(values(page, "data-icon")))
    assert.match(scripts, new RegExp(`\\n    "?${name}"?:\\s+'<`), name);
});

test("every settings page has its section and menu entry", () => {
  const routes = values(menu, "data-route");
  assert.equal(new Set(routes).size, routes.length);
  for (const route of routes)
    assert.ok(page.includes(`<section id="${route === "wizard" ? "setup" : route}-panel"`), route);
});

test("the main button is the last one of its row, also for the keyboard", () => {
  const rows = [...page.matchAll(/<div class="actions">([\s\S]*?)<\/div>/g)].map((m) => [...m[1].matchAll(/<button[^>]*>/g)].map(([tag]) => tag.includes('class="primary"')));
  assert.ok(rows.length > 4);
  for (const row of rows) assert.ok(!row.join().includes("true,false"), row.join());
});
