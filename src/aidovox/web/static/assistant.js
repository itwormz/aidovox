"use strict";
// Settings → Assistant: its role and greetings, the rules for common situations and the texts
// that hold the reply format. Edits stay in a draft until the single Save button sends them.
window.Assistant = (() => {
  const API = "/api/calls/runtime/prompts", OWN = "own-";
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const ui = () => window.Workspace.ui;
  const LANGUAGES = { ru: "Русский", en: "English", es: "Español", uk: "Українська" };
  const TABS = [["role", "Роль и приветствие", "Role and greetings"], ["rules", "Правила", "Rules"], ["service", "Служебные тексты", "Service texts"]];
  // Key, name and what the text must keep for the call to work.
  const SERVICE = [
    ["scenario", "Инструкции сценария", "Scenario instructions", []],
    ["turn", "Формат и завершение", "Format and ending", ["text", "end_call"]],
    ["ivr", "Голосовое меню и кнопки", "Phone menus and keypad", ["dtmf", "{attempts}", "{departments}"]],
    ["hold", "Кто на линии и ожидание", "Who answered and holds", ['"line"', '"hold"']],
    ["outcome", "Исход и итог звонка", "Call outcome and result", ['"outcome"', "{fields}"]],
    ["alert", "Когда звать оператора", "When to call the operator", ['"alert"']],
    ["survey", "Опрос о качестве: отказаться", "Satisfaction survey: decline", ['"survey"']],
    ["survey_rate", "Опрос о качестве: оценить", "Satisfaction survey: rate", ['"survey"']],
    ["language", "Язык ответа", "Response language", ["{language}"]],
    ["coach", "Подсказка оператора", "Operator note", ["{note}"]],
    ["translate", "Перевод для оператора", "Operator translation", ["{language}"]],
    ["fallback", "Без сценария", "Without scenario", []],
    ["loopback", "Проверка голоса", "Voice test", []],
  ];
  const FILTERS = [
    ["all", "Все", "All", () => true],
    ["own", "Мои", "Mine", rule => isOwn(rule)],
    ["changed", "Изменённые", "Changed", rule => isChanged(rule)],
    ["off", "Выключенные", "Turned off", rule => !rule.on],
  ];
  const WORDS = ["title", "when", "text"];
  let data = null, draft = null, tab = "rules", query = "", filter = "all", counter = 0;
  let openRule = "", renaming = null, busy = 0, expanded = new Set(), bar = null, list = null, preview = null;

  const el = (tag, text, cls) => ui().node(tag, text, cls);
  const button = (text, action, cls) => { const node = el("button", text, cls); node.type = "button"; node.onclick = action; return node; };
  const iconButton = (name, label, action, cls = "") => {
    const node = button(null, action, `icon-button ${cls}`.trim());
    node.append(ui().icon(name)); node.setAttribute("aria-label", label); node.title = label;
    return node;
  };
  const adder = (label, action) => { const node = button(null, action, "add-line"); node.append(ui().icon("plus"), el("span", label)); return node; };
  const hasChanges = () => Boolean(draft) && JSON.stringify(draft) !== JSON.stringify(data.settings);
  const touch = () => { if (bar) bar.hidden = !hasChanges(); };
  const shippedRule = rule => data.defaults.rules.items.find(r => r.id === rule.id);
  const isOwn = rule => rule.id.startsWith(OWN);
  const isChanged = rule => { const shipped = shippedRule(rule); return Boolean(shipped) && WORDS.some(name => rule[name].trim() !== shipped[name]); };
  const rulesOf = group => draft.rules.items.filter(rule => rule.group === group.id);
  const summary = rule => [rule.when, rule.text].filter(Boolean).join(" → ");
  const isEmpty = rule => isOwn(rule) && !WORDS.some(name => rule[name].trim());

  function reset() { data = draft = bar = list = preview = null; tab = "rules"; query = openRule = ""; renaming = null; filter = "all"; expanded = new Set(); }
  // The answer replaces the draft, so nothing can be edited until it is there.
  async function locked(work) {
    busy += 1; $("assistant-panel").inert = true;
    try { return await work(); } finally { busy -= 1; $("assistant-panel").inert = busy > 0; }
  }
  async function open() {
    if (!hasChanges()) await locked(async () => {
      const loaded = await api(API);
      data = loaded.settings.text_language === language ? loaded : await api(API + "/language", { language }, "PUT");
      draft = structuredClone(data.settings);
    });
    draw();
    show("assistant-panel");
    return data;
  }
  // The setup wizard has saved these texts; an unsaved draft must not bring the old ones back.
  function adopt(settings) {
    if (!draft) return;
    data.settings = settings;
    for (const key of ["base", "greetings", "initial_language"]) draft[key] = structuredClone(settings[key]);
  }

  function draw() {
    const head = el("div", null, "spread"), tabs = el("div", null, "tabs");
    head.append(el("h1", t("assistant")));
    if (tab === "rules") head.append(button(tr("Добавить правило", "Add rule"), () => addRule(draft.rules.groups[0]), "primary"));
    for (const [key, ru, en] of TABS) {
      const item = button(tr(ru, en), () => { tab = key; draw(); });
      if (key === tab) item.setAttribute("aria-current", "page");
      tabs.append(item);
    }
    const body = el("div", null, "assistant-body");
    ({ role: drawRole, rules: drawRules, service: drawService })[tab](body);
    bar = el("div", null, "save-bar");
    const saver = button(tr("Сохранить", "Save"), () => run(() => locked(save), saver), "primary");
    bar.append(el("span", tr("Есть несохранённые изменения. После сохранения сценарии нужно будет проверить заново.", "You have unsaved changes. Scenarios need a new check after saving.")), button(tr("Отменить", "Discard"), () => { draft = structuredClone(data.settings); renaming = null; draw(); }), saver);
    $("assistant-panel").replaceChildren(head, tabs, body, bar);
    touch();
  }

  function area(parent, key, title, target = draft) {
    const field = pickerControl(parent, "prompt-" + (target === draft.farewells ? "bye-" : "") + key, title, "textarea");
    field.rows = Math.min(18, Math.max(2, Math.ceil(target[key].length / 75), target[key].split("\n").length));
    field.value = target[key];
    field.oninput = () => { target[key] = field.value; touch(); };
    return field;
  }
  const original = keys => button(tr("Вернуть исходный текст", "Restore original text"), () => {
    for (const key of keys) draft[key] = structuredClone(data.defaults[key]);
    draw();
  });
  function drawRole(body) {
    const card = el("div", null, "pane card"), top = el("div", null, "section-fields"), greetings = el("div", null, "section-fields");
    const initial = pickerControl(top, "default-language", tr("Начальный язык новых звонков", "Initial language for new calls"));
    for (const [code, name] of [["", tr("Язык интерфейса", "Interface language")], ...Object.entries(LANGUAGES)]) pickerOption(initial, code, name);
    initial.value = draft.initial_language || "";
    initial.onchange = () => { draft.initial_language = initial.value || null; touch(); };
    area(top, "base", tr("Базовый промпт · роль, задачи и стиль", "Base prompt · role, objectives and style"));
    for (const [code, name] of Object.entries(LANGUAGES)) area(greetings, code, name, draft.greetings).parentNode.classList.add("half");
    card.append(top, el("h2", tr("Как представиться", "How to introduce yourself")),
      el("p", tr("Первая фраза звучит дословно, если сценарий не задаёт свою.", "Spoken verbatim unless the scenario overrides it."), "muted"),
      greetings, ui().actions(original(["base", "greetings"])));
    body.append(card);
  }
  function drawService(body) {
    const card = el("div", null, "pane card");
    card.append(el("p", tr("Здесь формат ответа модели. Сохраните переменные в фигурных скобках и поля в кавычках: без них звонок не работает. Строки с пустыми переменными пропускаются.", "The format of the model's reply. Keep the placeholders and the quoted fields: calls do not work without them. Lines with empty placeholders are omitted."), "muted"));
    for (const [key, ru, en] of SERVICE) area(card, key, tr(ru, en));
    for (const [code, name] of Object.entries(LANGUAGES)) area(card, code, tr("Прощание при запрете смены языка · ", "Language mismatch closing · ") + name, draft.farewells);
    card.append(ui().actions(original([...SERVICE.map(([key]) => key), "farewells"])));
    body.append(card);
  }

  function drawRules(body) {
    const tools = el("div", null, "rule-tools"), search = el("input"), chips = el("div", null, "chips");
    search.type = "search"; search.value = query;
    search.placeholder = tr("Найти: бюджет, почта, меню…", "Find: budget, email, menu…");
    search.setAttribute("aria-label", tr("Найти правило", "Find a rule"));
    search.oninput = () => { query = search.value; drawList(); };
    for (const [key, ru, en, test] of FILTERS) {
      const chip = button(`${tr(ru, en)} ${draft.rules.items.filter(test).length}`, () => { filter = key; draw(); }, "chip");
      chip.setAttribute("aria-pressed", String(filter === key));
      chips.append(chip);
    }
    tools.append(search, chips);
    list = el("div", null, "rule-list");
    const fold = el("details"), pre = el("pre");
    fold.append(el("summary", tr("Что получит модель", "What the model gets")), pre);
    preview = () => { if (fold.open) pre.textContent = asPrompt(); };
    fold.ontoggle = preview;
    body.append(el("p", tr("Правило состоит из ситуации и того, что делать. Порядок групп и правил такой же, как в инструкции для модели.", "A rule is a situation and what to do in it. The model gets the groups and rules in this order."), "muted"), tools, list, fold);
    drawList();
  }
  function asPrompt() {
    return draft.rules.groups.map(group => {
      const rules = rulesOf(group).filter(rule => rule.on && !isEmpty(rule));
      return rules.length ? [`${group.title}:`, ...rules.map(r => (r.when ? `- ${r.when}: ${r.text}` : `- ${r.text}`))].join("\n") : "";
    }).filter(Boolean).join("\n\n");
  }
  const sortable = () => !query.trim() && filter === "all";
  function drawList() {
    const words = query.trim().toLowerCase(), test = FILTERS.find(([key]) => key === filter)[3], nodes = [];
    const fits = rule => rule.id === openRule || (test(rule) && WORDS.some(name => rule[name].toLowerCase().includes(words)));
    if (sortable()) {
      const all = draft.rules.groups.every(group => expanded.has(group.id));
      nodes.push(button(all ? tr("Свернуть все", "Collapse all") : tr("Развернуть все", "Expand all"), () => { expanded = new Set(all ? [] : draft.rules.groups.map(g => g.id)); drawList(); }, "text-action rule-expand"));
    }
    for (const group of draft.rules.groups) {
      const rules = rulesOf(group).filter(fits);
      if (rules.length || sortable()) nodes.push(groupView(group, rules));
    }
    if (!nodes.length) nodes.push(el("p", tr("Ничего не нашлось.", "Nothing found."), "muted"));
    if (sortable()) nodes.push(adder(tr("Добавить группу", "Add group"), addGroup));
    list.replaceChildren(...nodes);
    preview?.();
    touch();
  }
  function grip(name, row, spot, drop, step) {
    const node = iconButton("grip", `${name}. ${tr("Перетащите или нажмите стрелку вверх или вниз", "Drag, or press the up or down arrow")}`, null, "grip");
    node.onpointerdown = event => window.dragRow(event, name, row, spot, drop);
    node.onkeydown = event => { if (["ArrowUp", "ArrowDown"].includes(event.key)) { event.preventDefault(); step(event.key === "ArrowDown"); } };
    return node;
  }
  function groupView(group, rules) {
    const box = el("div", null, "rule-group"), head = el("div", null, "rule-head"), isOpen = !sortable() || expanded.has(group.id);
    box.dataset.group = group.id;
    if (sortable()) head.append(grip(group.title, box, groupSpot, ({ next }) => placeGroup(group, next && draft.rules.groups.find(g => g.id === next.dataset.group)), down => stepGroup(group, down)));
    if (renaming?.group === group) head.append(renameForm(group));
    else {
      const toggle = button(null, () => { if (!expanded.delete(group.id)) expanded.add(group.id); drawList(); }, "rule-open"), name = el("span"), title = el("strong", group.title || tr("Группа без названия", "Unnamed group"));
      name.append(title, el("small", String(rules.length)));
      for (const [key, ru, en, test] of FILTERS.slice(1)) { const count = rules.filter(test).length; if (count) name.append(el("span", `${tr(ru, en).toLowerCase()} ${count}`, `pill ${TONES[key]}`)); }
      if (group.hint) name.append(el("small", group.hint, "rule-hint"));
      toggle.append(name, ui().icon("chevron-right"));
      toggle.setAttribute("aria-expanded", String(isOpen));
      toggle.disabled = !sortable();
      head.append(toggle, iconButton("pencil", tr("Переименовать группу: ", "Rename group: ") + group.title, () => rename(group)));
      if (!rulesOf(group).length && draft.rules.groups.length > 1) head.append(iconButton("trash", tr("Удалить пустую группу: ", "Delete empty group: ") + group.title, () => { draft.rules.groups = draft.rules.groups.filter(g => g !== group); drawList(); }));
    }
    box.append(head);
    if (isOpen) {
      const rows = el("div", null, "rule-items");
      rows.append(...rules.map(ruleView));
      if (sortable()) rows.append(adder(tr("Добавить правило", "Add rule"), () => addRule(group)));
      box.append(rows);
    }
    return box;
  }
  const TONES = { own: "info", changed: "warn", off: "idle" };
  function renameForm(group) {
    const form = el("form", null, "rename"), title = el("input"), hint = el("input");
    title.value = group.title; title.maxLength = 80; title.placeholder = tr("Название группы", "Group name"); title.setAttribute("aria-label", title.placeholder);
    hint.value = group.hint; hint.maxLength = 160; hint.placeholder = tr("Что сюда относится", "What belongs here"); hint.setAttribute("aria-label", hint.placeholder);
    title.oninput = hint.oninput = () => { group.title = title.value.trim(); group.hint = hint.value.trim(); touch(); };
    const done = keep => {
      if (!keep || !group.title) Object.assign(group, renaming.before);
      dropBlankGroups();
      if (group.title || !draft.rules.groups.includes(group)) renaming = null;
      drawList();
      if (renaming) focusName();
    };
    form.onsubmit = event => { event.preventDefault(); done(true); };
    form.onkeydown = event => { if (event.key === "Escape") done(false); };
    const ok = el("button", tr("Готово", "Done")); ok.type = "submit";
    form.append(title, hint, ok);
    return form;
  }
  const focusName = () => list.querySelector(".rename input").focus();
  function rename(group) { renaming = { group, before: { title: group.title, hint: group.hint } }; drawList(); focusName(); }
  // A group without a name stays only while it has rules.
  function dropBlankGroups() { draft.rules.groups = draft.rules.groups.filter(group => group.title || rulesOf(group).length); }
  function ruleView(rule) {
    const row = el("div", null, "rule-item" + (rule.on ? "" : " is-off")), line = el("div", null, "rule-line"), required = data.required.includes(rule.id);
    row.dataset.rule = rule.id;
    const toggle = button(null, () => { const was = openRule; closeRule(); openRule = was === rule.id ? "" : rule.id; drawList(); }, "rule-open"), name = el("span"), title = el("strong"), about = el("small", null, "rule-hint"), marks = el("span");
    const describe = () => {
      title.textContent = rule.title || tr("Новое правило", "New rule"); about.textContent = summary(rule);
      marks.replaceChildren(...(isOwn(rule) ? [el("span", tr("моё", "mine"), "pill info")] : isChanged(rule) ? [el("span", tr("изменено", "changed"), "pill warn")] : []));
      preview?.(); touch();
    };
    name.append(title, marks, about); toggle.append(name); toggle.setAttribute("aria-expanded", String(openRule === rule.id));
    if (sortable()) line.append(grip(rule.title || tr("Новое правило", "New rule"), row, ruleSpot, ({ box, next }) => placeRule(rule, box.closest("[data-group]").dataset.group, next && draft.rules.items.find(r => r.id === next.dataset.rule)), down => stepRule(rule, down)));
    line.append(toggle);
    if (required) { const lock = el("span", null, "rule-lock"); lock.append(ui().icon("lock")); lock.title = tr("Обязательное правило: его нельзя выключить или изменить", "A required rule: it cannot be turned off or changed"); lock.setAttribute("role", "img"); lock.setAttribute("aria-label", lock.title); line.append(lock); }
    else {
      const on = el("input", null, "switch"); on.type = "checkbox"; on.checked = rule.on; on.setAttribute("aria-label", rule.title || tr("Новое правило", "New rule"));
      on.onchange = () => { rule.on = on.checked; draw(); [...list.querySelectorAll("[data-rule]")].find(node => node.dataset.rule === rule.id)?.querySelector(".switch")?.focus(); };
      line.append(on);
    }
    row.append(line);
    if (openRule === rule.id) row.append(editorView(rule, required, describe));
    describe();
    return row;
  }
  function editorView(rule, required, describe) {
    const box = el("div", null, "rule-editor"), fields = el("div", null, "section-fields");
    const field = (key, label, tag, limit, placeholder = "") => {
      const node = pickerControl(fields, `rule-${key}`, label, tag);
      node.value = rule[key]; node.maxLength = limit; node.disabled = required; node.placeholder = placeholder;
      node.oninput = () => { rule[key] = node.value; describe(); };
      return node;
    };
    field("title", tr("Название", "Name"), "input", 120);
    const group = pickerControl(fields, "rule-group", tr("Группа", "Group"));
    for (const { id, title } of draft.rules.groups) pickerOption(group, id, title);
    group.value = rule.group;
    group.onchange = () => { expanded.add(group.value); placeRule(rule, group.value, null); };
    field("when", tr("Когда · пусто, если всегда", "When · empty if always"), "input", 300, tr("Спрашивают о бюджете", "They ask about the budget")).parentNode.classList.add("wide");
    field("text", tr("Что делать", "What to do"), "textarea", 13000).rows = Math.min(14, Math.max(3, Math.ceil(rule.text.length / 80)));
    const buttons = [];
    if (isOwn(rule)) buttons.push(button(tr("Удалить", "Delete"), () => { draft.rules.items = draft.rules.items.filter(r => r !== rule); openRule = ""; draw(); }, "danger"));
    else if (isChanged(rule)) buttons.push(button(tr("Вернуть исходный текст", "Restore original text"), () => { const shipped = shippedRule(rule); for (const name of WORDS) rule[name] = shipped[name]; draw(); }));
    buttons.push(button(tr("Свернуть", "Collapse"), () => { closeRule(); draw(); }));
    box.append(fields, ui().actions(...buttons));
    return box;
  }
  // A new rule nobody wrote anything into leaves no trace.
  function closeRule() { draft.rules.items = draft.rules.items.filter(rule => !isEmpty(rule)); openRule = ""; }
  const newId = () => `${OWN}${Date.now().toString(36)}-${++counter}`;
  function addRule(group) {
    closeRule();
    const rule = { id: newId(), group: group.id, title: "", when: "", text: "", on: true };
    draft.rules.items.push(rule);
    query = ""; filter = "all"; openRule = rule.id; expanded.add(group.id);
    draw(); $("rule-title").focus();
  }
  function addGroup() {
    const group = { id: newId(), title: "", hint: "" };
    draft.rules.groups.push(group); expanded.add(group.id); rename(group);
  }
  const below = (nodes, y) => nodes.find(node => { const place = node.getBoundingClientRect(); return y < place.top + place.height / 2; });
  const groupBoxes = () => [...list.querySelectorAll(".rule-group")];
  function groupSpot(y) { const boxes = groupBoxes(); return { box: list, next: below(boxes, y), end: boxes.at(-1).nextSibling }; }
  function ruleSpot(y) {
    const boxes = groupBoxes(), group = boxes.find(b => y < b.getBoundingClientRect().bottom) || boxes.at(-1), rows = group.querySelector(".rule-items");
    return rows ? { box: rows, next: below([...rows.querySelectorAll(".rule-item")], y), end: rows.querySelector(":scope > .add-line") } : { box: group };
  }
  const refocus = (name, value) => [...list.querySelectorAll(`[data-${name}]`)].find(node => node.dataset[name] === value)?.querySelector(".grip")?.focus();
  function placeGroup(group, before) {
    const rest = draft.rules.groups.filter(g => g !== group);
    rest.splice(before ? rest.indexOf(before) : rest.length, 0, group); draft.rules.groups = rest;
    drawList(); refocus("group", group.id);
  }
  function stepGroup(group, down) {
    const all = draft.rules.groups, at = all.indexOf(group);
    if (down ? at < all.length - 1 : at > 0) placeGroup(group, down ? all[at + 2] : all[at - 1]);
  }
  function placeRule(rule, group, before) {
    const rest = draft.rules.items.filter(r => r !== rule);
    expanded.add(group); rule.group = group; rest.splice(before ? rest.indexOf(before) : rest.length, 0, rule); draft.rules.items = rest;
    drawList(); refocus("rule", rule.id);
  }
  // Past the first or the last rule it goes on into the next group.
  function stepRule(rule, down) {
    const groups = draft.rules.groups, rows = rulesOf({ id: rule.group }), at = rows.indexOf(rule);
    if (down ? at < rows.length - 1 : at > 0) { placeRule(rule, rule.group, down ? rows[at + 2] : rows[at - 1]); return; }
    const next = groups[groups.findIndex(g => g.id === rule.group) + (down ? 1 : -1)];
    if (next) { expanded.add(next.id); placeRule(rule, next.id, down ? rulesOf(next)[0] : null); }
  }

  function problem() {
    const blank = [...["base", ...SERVICE.map(([key]) => key)].filter(key => !draft[key].trim()), ...["greetings", "farewells"].filter(key => Object.values(draft[key]).some(text => !text.trim()))];
    if (blank.length) { tab = blank.some(key => ["base", "greetings"].includes(key)) ? "role" : "service"; return tr("Заполните пустые тексты.", "Fill in the empty texts."); }
    const missing = data.defaults.scenario.match(/\{[a-z_]+\}/g).filter(mark => !draft.scenario.includes(mark));
    for (const [key, , , marks] of SERVICE) missing.push(...marks.filter(mark => !draft[key].includes(mark)));
    if (missing.length) { tab = "service"; return tr("Восстановите обязательные поля · ", "Restore the required fields · ") + missing.join(", "); }
    const unnamed = draft.rules.groups.find(group => !group.title);
    if (unnamed) { tab = "rules"; query = ""; filter = "all"; renaming = { group: unnamed, before: { title: "", hint: unnamed.hint } }; return tr("Назовите группу.", "Name the group."); }
    const unfinished = draft.rules.items.find(rule => !rule.title.trim() || !rule.text.trim());
    if (unfinished) { tab = "rules"; query = ""; filter = "all"; openRule = unfinished.id; expanded.add(unfinished.group); return tr("У правила должны быть название и текст.", "A rule needs a name and a text."); }
    return "";
  }
  async function save() {
    draft.rules.items = draft.rules.items.filter(rule => !isEmpty(rule));
    dropBlankGroups();
    const wrong = problem();
    if (wrong) { draw(); $("message").textContent = wrong; return; }
    const sent = draft;
    try { data.settings = await api(API, { ...sent, text_language: language }, "PUT"); }
    catch (error) { if (draft === sent) draw(); throw error; } // no fields of a dropped blank rule
    if (draft !== sent) return; // signed out meanwhile
    openRule = ""; renaming = null; draft = structuredClone(data.settings);
    if (data.defaults.text_language === language) draw(); else await open();
    note("prefsSaved");
  }
  return { open, adopt, hasChanges, reset };
})();
