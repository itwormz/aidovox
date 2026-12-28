import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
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

const styles = [...page.matchAll(/href="\/assets\/([\w-]+\.css)"/g)].map((m) => m[1]);
const bare = (name) => read(name).replace(/\/\*[\s\S]*?\*\//g, "");

test("tokens get their values in one file, once, and every used one exists", () => {
  assert.equal(styles[0], "tokens.css");
  const names = [...bare("tokens.css").matchAll(/^\s*(--[\w-]+):/gm)].map((m) => m[1]);
  assert.deepEqual(names.filter((name, index) => names.indexOf(name) !== index), []);
  for (const file of styles.slice(1)) {
    const css = bare(file);
    const local = [...css.matchAll(/(--[\w-]+)\s*:/g)].map((m) => m[1]);
    assert.deepEqual(local.filter((name) => names.includes(name)), [], file);
    assert.deepEqual(css.match(/#[\da-f]{3,8}\b(?=[^{}]*[;}])|\b(?:rgb|hsl)a?\(/gi) ?? [], [], file);
    assert.deepEqual(css.match(/(?:color|background|border|fill|stroke)[\w-]*\s*:[^;{}]*\b(?:white|black|red|green|blue|gr[ae]y)\b/gi) ?? [], [], file);
    for (const [, name] of css.matchAll(/var\((--[\w-]+)\)/g))
      assert.ok(names.includes(name) || local.includes(name) || scripts.includes(name), `${file} ${name}`);
  }
});

test("the font files are part of the app", () => {
  const files = [...read("tokens.css").matchAll(/url\("([^"]+)"\)/g)].map((m) => m[1]);
  assert.equal(files.length, 4);
  for (const file of files) assert.equal(readFileSync(new URL("../../src/aidovox/web/static/" + file, import.meta.url)).toString("latin1", 0, 4), "wOF2");
});

const rules = () => styles.flatMap((file) => [...bare(file).matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => [selector.trim(), body]));

test("the logo and the focus ring are light on the dark menu", () => {
  const logo = rules().filter(([selector, body]) => /#rail[^,]*\.wordmark/.test(selector) && /(^|[\s;])color:/.test(body));
  assert.ok(logo.length);
  for (const [selector, body] of logo) assert.match(body, /color: var\(--side-strong\)/, selector);
  assert.ok(rules().some(([selector, body]) => selector === "#rail :focus-visible" && body.includes("outline-color: var(--side-strong)")));
});

test("scripts do not read a token as text: a canvas cannot draw a light-dark() pair", () => {
  for (const file of readdirSync(new URL("../../src/aidovox/web/static/", import.meta.url)).filter((name) => name.endsWith(".js")))
    assert.doesNotMatch(read(file), /getPropertyValue\(/, file);
});

test("windows, menus and messages use the browser's top layer, not a z-index", () => {
  assert.doesNotMatch(bare("kit.css"), /z-index/);
  for (const [selector, body] of rules())
    if (/\.modal|\.menu|\.ui-popover|\.toast|\.drag-ghost/.test(selector)) assert.doesNotMatch(body, /z-index/, selector);
  const menus = [...page.matchAll(/<div class="menu-pop"[^>]*>/g)].map(([tag]) => tag);
  assert.ok(menus.length > 3);
  for (const tag of menus) assert.match(tag, /popover="manual"/);
  assert.equal(readdirSync(new URL("../../src/aidovox/web/static/", import.meta.url)).includes("kit.html"), false);
});

test("the kit page loads the same styles in the same order as the app", () => {
  const kit = readFileSync(new URL("kit.html", import.meta.url), "utf8");
  assert.deepEqual([...kit.matchAll(/static\/([\w-]+\.css)"/g)].map((m) => m[1]), styles);
});

test("a message that leaves by itself has a text", () => {
  const list = read("workbench.js").match(/const DONE = new Set\(\[([^\]]+)\]\)/)[1];
  for (const [, key] of list.matchAll(/"(\w+)"/g)) assert.match(scripts, new RegExp(`\\b${key}(:| =) ["\\[]`), key);
});

test("buttons, fields and marks get their looks in the kit only", () => {
  const mark = "\\.(?:primary|danger|recording|chip|badge|pill|icon-button|text-action|segmented|switch|ui-[\\w-]+)";
  const element = new RegExp(`^(?:#workspace )?(?:(?:button|input|select|textarea)(?:\\[type="[\\w-]+"\\])?|(?:button|input)?${mark}(?:\\.\\w+)?)(?::[\\w-]+)?$`);
  assert.ok(["button", "#workspace .chip", "input.switch", ".badge.ok", "button:hover"].every((selector) => element.test(selector)));
  for (const file of styles.filter((name) => name !== "kit.css"))
    for (const [, selectors] of bare(file).matchAll(/([^{}]+)\{/g))
      for (const selector of selectors.split(",").map((part) => part.trim()))
        assert.ok(!element.test(selector), `${file}: ${selector}`);
});

test("what stands outside the page keeps its looks, and a recording button stays red under the pointer", () => {
  const kit = Object.fromEntries(rules());
  assert.match(kit[".toast .text-action"], /background: none; color: var\(--accent\)/);
  assert.match(kit[".badge"], /border: 0/);
  assert.match(kit["button:is(.recording, .recording:hover)"], /background: var\(--danger\)/);
});

test("a phone has five tabs, and More leads to everything else of the side menu", () => {
  const main = page.slice(page.indexOf('id="rail-main"'), page.indexOf('id="rail-settings"'));
  const buttons = [...main.matchAll(/<button[^>]*>/g)].map(([tag]) => ({ route: values(tag, "data-route")[0], wide: tag.includes("wide-only") }));
  assert.deepEqual(buttons.filter((b) => !b.wide).map((b) => b.route), ["home", "history", "tasks", "library", "more"]);
  assert.deepEqual(buttons.filter((b) => b.wide).map((b) => b.route), ["status", "settings"]);
  assert.match(scripts, /'#rail-main \[data-route="status"\], #rail-settings > :not\(#settings-back\)'/);
});

test("what stays at the bottom of a narrow screen stands above the tabs", () => {
  for (const selector of ["#workspace #editor > .actions:has(#save)", ".save-bar", ".controls > .actions"])
    assert.ok(rules().some(([name, body]) => name === selector && /bottom: calc\(var\(--bar\)/.test(body)), selector);
});

test("More and its back link keep working while a page loads, after a language switch and on a wide screen", () => {
  assert.match(scripts, /copy\.disabled = false/);
  assert.match(scripts, /back\.dataset\.i18n = underMore \? "more" : "homeTitle"/);
  assert.match(scripts, /settingsFrom = from === "#more" \? "" : from/);
  assert.match(scripts, /name === "more" && [^\n]*offsetWidth\) name = "home"/);
});
