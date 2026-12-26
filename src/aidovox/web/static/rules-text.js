"use strict";
// The assistant's rules as one Markdown text and back. A text has no ids, so a rule keeps its
// own by name: a shipped rule goes on following the interface language and new releases.
//
//   ## Group
//   > What belongs here
//
//   - [x] Rule
//     When: the situation; without this line the rule always applies
//     Do: what to do
//         further lines of the same text
window.RulesText = (() => {
  const LABELS = { ru: ["Когда", "Делать"], en: ["When", "Do"] };
  const HEADING = /^##\s*(?!#)(.*)$/s, RULE = /^[-*]\s*\[\s*([xXхХ]?)\s*\]\s*(.*)$/s;
  const WHEN = /^(?:Когда|When)\s*:\s*(.*)$/is, DO = /^(?:Делать|Что делать|Do|What to do)\s*:\s*(.*)$/is;
  const NEXT = "    "; // starts a further line of a rule's text, taken literally
  const MAX = { group: 80, hint: 160, title: 120, when: 300, text: 13000, groups: 40, rules: 300, all: 60000 };
  const WORDS = ["title", "when", "text"];
  const key = text => text.trim().replace(/\s+/g, " ").toLowerCase();
  const line = text => text.trim().replace(/\s*\n\s*/g, " ");

  function write({ groups, items }, language) {
    const [when, what] = LABELS[language];
    const rule = r => [
      `- [${r.on ? "x" : " "}] ${line(r.title)}`,
      ...(r.when.trim() ? [`  ${when}: ${line(r.when)}`] : []),
      `  ${what}: ${r.text.trim().split("\n").map((part, i) => (i && part.trim() ? NEXT + part : part.trim() && part)).join("\n")}`,
    ].join("\n");
    return groups.map(group => [
      `## ${line(group.title)}${group.hint.trim() ? `\n> ${line(group.hint)}` : ""}`,
      ...items.filter(r => r.group === group.id).map(rule),
    ].join("\n\n")).join("\n\n") + "\n";
  }

  // → { groups: [{ title, hint, rules: [{ title, when, text, on }] }], errors: [{ line, text }] }
  function read(source, tr) {
    const groups = [], errors = [];
    let group = null, rule = null, field = "", blank = 0;
    const wrong = (at, text) => errors.push({ line: at, text });
    const long = (at, name, value, limit) => { if (value.length > limit) wrong(at, `${name}: ${tr("не больше", "at most")} ${limit} ${tr("символов", "characters")}`); };
    const close = () => {
      if (!rule) return;
      const { at, ...made } = rule;
      made.text = made.text.trim();
      if (!made.title) wrong(at, tr("у правила нет названия", "the rule has no name"));
      else if (!made.text) wrong(at, tr(`у правила «${made.title}» нет текста после «Делать:»`, `the rule “${made.title}” has no text after “Do:”`));
      long(at, tr("название правила", "rule name"), made.title, MAX.title);
      long(at, tr("«Когда»", "“When”"), made.when, MAX.when);
      long(at, tr("«Делать»", "“Do”"), made.text, MAX.text);
      group.rules.push(made);
      rule = null; field = ""; blank = 0;
    };
    const more = text => { rule.text += "\n".repeat(blank + 1) + text; blank = 0; };
    source.replace(/^\uFEFF/, "").split(/\r\n|\r|\n/).forEach((raw, index) => {
      const at = index + 1, text = raw.trim();
      let found;
      if (!text) { blank += 1; return; }
      if (field === "text" && /^(?: {4}|\t)/.test(raw)) { more(raw.replace(/^(?: {4}|\t)/, "")); return; }
      if ((found = text.match(HEADING))) {
        close();
        group = { title: found[1].trim(), hint: "", rules: [] };
        groups.push(group);
        if (!group.title) wrong(at, tr("у группы нет названия", "the group has no name"));
        long(at, tr("название группы", "group name"), group.title, MAX.group);
      } else if ((found = text.match(RULE))) {
        close();
        if (!group) { wrong(at, tr("перед правилом нужна группа: «## Название»", "a rule needs a group above it: “## Name”")); groups.push(group = { title: "", hint: "", rules: [] }); }
        rule = { at, title: found[2].trim(), when: "", text: "", on: Boolean(found[1]) };
      } else if (rule && field !== "text" && (found = raw.trimStart().match(DO))) { rule.text = found[1]; field = "text"; }
      else if (rule && !field && (found = text.match(WHEN))) { rule.when = found[1]; field = "when"; }
      else if (group && !rule && !group.rules.length && text.startsWith(">")) {
        group.hint = [group.hint, text.slice(1).trim()].filter(Boolean).join(" ");
        long(at, tr("подпись группы", "group note"), group.hint, MAX.hint);
      } else if ((!group && /^#\s/.test(text)) || /^```/.test(text)) { /* a title or a code fence around the whole text */ }
      else if (!rule || !field || /^(?:#|>|[-*]\s)/.test(text) || DO.test(text) || WHEN.test(text)) wrong(at, tr("непонятная строка. Правило начинается с «- [x] Название», продолжение текста — с четырёх пробелов", "this line is unclear. A rule starts with “- [x] Name”, a further line of its text with four spaces"));
      else if (field === "when") rule.when = `${rule.when} ${text}`.trim();
      else more(text);
      blank = 0;
    });
    close();
    // Before the names are matched: that takes too long for a text with thousands of rules.
    const extra = [[groups.length, MAX.groups, "групп", "groups"], [groups.reduce((sum, g) => sum + g.rules.length, 0), MAX.rules, "правил", "rules"]].find(([count, most]) => count > most);
    if (extra) return { groups: [], errors: [{ line: 1, text: tr(`${extra[2]} больше ${extra[1]}`, `more than ${extra[1]} ${extra[3]}`) }] };
    return { groups, errors: errors.sort((a, b) => a.line - b.line) };
  }

  // What the server refuses. It counts the whole set, with the shipped rules a text left out.
  function tooMuch({ groups, items }, tr) {
    const about = tr("вместе с выключенными стандартными", "counting the shipped ones that are off");
    if (groups.length > MAX.groups) return tr(`групп больше ${MAX.groups}, ${about}`, `more than ${MAX.groups} groups, ${about}`);
    if (items.length > MAX.rules) return tr(`правил больше ${MAX.rules}, ${about}`, `more than ${MAX.rules} rules, ${about}`);
    if (items.reduce((size, r) => size + r.when.length + r.text.length, 0) > MAX.all) return tr(`правила длиннее ${MAX.all} символов, ${about}`, `the rules are longer than ${MAX.all} characters, ${about}`);
    return "";
  }

  // Which of the present entries each one in the text is. Every present entry is used once.
  function pair(entries, present, tests) {
    const pairs = new Map(), free = new Set(present);
    for (const test of tests) for (const entry of entries) {
      if (pairs.has(entry)) continue;
      const found = [...free].find(old => test(entry, old));
      if (found) { pairs.set(entry, found); free.delete(found); }
    }
    return { pairs, free };
  }
  // Markdown keeps neither spaces in a blank line nor those around a text.
  const tidy = text => text.trim().replace(/^[^\S\n]+$/gm, "");
  const sameWords = (rule, old) => tidy(rule.text) === tidy(old.text) && line(rule.when) === line(old.when);
  // `shipped` holds the shipped rules in every language, the interface language first.
  function match(parsed, rules, shipped, whole) {
    const named = (list, entry, old) => shipped.some(set => set[list].some(s => s.id === old.id && key(s.title) === key(entry.title)));
    const texts = parsed.flatMap(group => group.rules);
    const from = new Map(parsed.flatMap(group => group.rules.map(rule => [rule, group])));
    const titleOf = new Map(rules.groups.map(group => [group.id, key(group.title)]));
    const ruleMatch = pair(texts, rules.items, [
      (rule, old) => key(rule.title) === key(old.title) && sameWords(rule, old),
      (rule, old) => key(rule.title) === key(old.title) && titleOf.get(old.group) === key(from.get(rule).title),
      (rule, old) => key(rule.title) === key(old.title),
      (rule, old) => named("items", rule, old),
      (rule, old) => whole && sameWords(rule, old), // only its name was changed
    ]);
    const groupMatch = pair(parsed, rules.groups, [
      (group, old) => key(group.title) === key(old.title),
      (group, old) => named("groups", group, old),
      // In the whole set a group with another name and the same first rule was renamed.
      (group, old) => whole && group.rules.length > 0 && ruleMatch.pairs.get(group.rules[0])?.group === old.id,
    ]);
    return { ruleMatch, groupMatch };
  }
  // A shipped wording in the other language becomes the one in the interface language.
  function words(entry, id, list, names, shipped) {
    const own = shipped[0][list].find(s => s.id === id), result = {};
    for (const name of names) result[name] = own && shipped.some(set => set[list].find(s => s.id === id)?.[name] === entry[name]) ? own[name] : entry[name];
    return result;
  }
  function ruleWords(rule, was, id, shipped) {
    const said = words(rule, id, "items", WORDS, shipped);
    return was && sameWords(said, was) ? { ...said, when: was.when, text: was.text } : said;
  }
  const differs = (rule, old) => !rule.on || WORDS.some(name => rule[name] !== old[name]);

  // The text is the whole set: a shipped rule missing from it is turned off, an own one is gone.
  // `kept` names the required rules the text tried to change.
  function apply(parsed, rules, { shipped, required, isOwn, newId }) {
    const { ruleMatch, groupMatch } = match(parsed, rules, shipped, true), groups = [], items = [], kept = [];
    for (const group of parsed) {
      const old = groupMatch.pairs.get(group), id = old?.id ?? newId();
      groups.push({ ...old, id, ...words(group, id, "groups", ["title", "hint"], shipped) });
      for (const rule of group.rules) {
        const was = ruleMatch.pairs.get(rule), made = { ...was, id: was?.id ?? newId(), group: id };
        const said = ruleWords(rule, was, made.id, shipped);
        if (!required.includes(made.id)) Object.assign(made, said, { on: rule.on });
        else if (differs({ ...said, on: rule.on }, was)) kept.push(was.title);
        items.push(made);
      }
    }
    let before = null;
    for (const old of rules.items) {
      if (ruleMatch.free.has(old)) {
        if (isOwn(old)) continue;
        if (!groups.some(group => group.id === old.group)) groups.push({ ...rules.groups.find(group => group.id === old.group) });
        const stays = required.includes(old.id);
        if (stays) kept.push(old.title);
        items.splice(items.findIndex(rule => rule.id === before) + 1 || items.length, 0, { ...old, on: stays });
      }
      before = old.id;
    }
    return { rules: { groups, items }, kept };
  }

  // Rules from a file next to the present ones: the same name updates, a new one is added.
  function merge(parsed, rules, { shipped, required, newId }) {
    const { ruleMatch, groupMatch } = match(parsed, rules, shipped, false);
    const groups = [...rules.groups], items = rules.items.map(rule => ({ ...rule })), kept = [];
    for (const group of parsed) {
      let home = groupMatch.pairs.get(group)?.id;
      for (const rule of group.rules) {
        const was = ruleMatch.pairs.get(rule);
        if (was) {
          const said = ruleWords(rule, was, was.id, shipped);
          if (!required.includes(was.id)) Object.assign(items.find(r => r.id === was.id), said, { on: rule.on });
          else if (differs({ ...said, on: rule.on }, was)) kept.push(was.title);
          continue;
        }
        if (!home) { home = newId(); groups.push({ id: home, title: group.title, hint: group.hint }); }
        items.push({ id: newId(), group: home, title: rule.title, when: rule.when, text: rule.text, on: rule.on });
      }
    }
    return { rules: { groups, items }, kept };
  }
  return { write, read, apply, merge, tooMuch };
})();
