"use strict";
// People and data: people on the left, everything about one of them on the right.
// Edits stay in a draft until the single Save button sends them together. Values live only
// in the open card, never in routes or storage.
const Library = (() => {
  const words = {
    title: ["Люди и данные", "People and data"],
    subtitle: ["Раздел или отдельное значение можно разрешить помощнику в каждом сценарии.", "Each scenario can allow the assistant a whole section or single values."],
    owner: ["Мои данные", "My data"], addPerson: ["Добавить человека", "Add person"], newPerson: ["Новый человек", "New person"],
    name: ["Как назвать человека", "What to call this person"], nameHint: ["Название нужно только вам. Имя для разговора добавьте как значение.", "The name is only for you. Add the name used in calls as a value."],
    deletePerson: ["Удалить человека", "Delete person"], deletePersonHelp: ["Вместе с человеком удалятся его значения и разделы.", "The person's values and sections are deleted too."],
    category_basic: ["Основное", "Basics"], category_contacts: ["Контакты", "Contacts"], category_ids: ["Документы и номера", "Documents and numbers"], category_other: ["Другое", "Other"],
    addValue: ["Добавить значение", "Add value"], label: ["Название", "Name"], value: ["Значение", "Value"], remove: ["Удалить", "Delete"],
    expiry: ["Действует до", "Valid until"], expired: ["Срок истёк", "Expired"], review: ["Нужно проверить", "Needs review"], correct: ["Всё верно", "It is correct"],
    noValues: ["Пока пусто", "Nothing here yet"],
    addSection: ["Добавить раздел", "Add section"], sectionName: ["Название раздела", "Section name"], removeSection: ["Удалить раздел", "Delete section"],
    move: ["Перетащите мышью или двигайте стрелками вверх и вниз", "Drag with the mouse or move with the up and down arrows"], moveValues: ["Значения перейдут в раздел «{to}». Сценарии, где разрешён этот раздел целиком, нужно будет проверить заново.", "Its values move to “{to}”. Scenarios that allow the whole section will need a new review."],
    alsoIn: ["Также входит:", "Also includes:"], missing: ["удалено", "deleted"],
    types: ["Виды значений", "Kinds of values"], typesHelp: ["Из этого списка выбирается новое значение. Встроенные виды можно переименовать, но не удалить.", "A new value is chosen from this list. Built-in kinds can be renamed but not deleted."],
    addType: ["Добавить вид", "Add a kind"], labelRu: ["По-русски", "In Russian"], labelEn: ["По-английски", "In English"], category: ["Раздел", "Section"], validator: ["Проверка", "Check"],
    validator_text: ["Любой текст", "Any text"], validator_phone: ["Телефон", "Phone"], validator_email: ["Почта", "Email"], validator_date: ["Дата", "Date"],
    changed: ["Есть несохранённые изменения", "You have unsaved changes"], save: ["Сохранить", "Save"], cancel: ["Отменить", "Discard"],
    saving: ["Сохраняем…", "Saving…"], saved: ["Сохранено", "Saved"], loading: ["Загрузка…", "Loading…"], retry: ["Повторить", "Retry"],
    error: ["Не удалось выполнить действие. Изменения остались на экране.", "The action failed. Your changes are still on the screen."],
    conflict: ["Данные изменились в другой вкладке. Отмените изменения, чтобы загрузить новые.", "The data changed in another tab. Discard your changes to load it."],
    session: ["Войдите снова, чтобы сохранить изменения. Они остаются на экране.", "Sign in again to save. Your changes stay on the screen."],
    accountChanged: ["В другой вкладке открыт другой аккаунт. Изменения не отправлены.", "Another account is signed in. Your changes were not sent."],
    savedRefresh: ["Сохранено, но список не обновился. Повторите загрузку.", "Saved, but the list was not refreshed. Load it again."],
    typeUsed: ["Этот вид уже используется, удалить его нельзя.", "This kind is in use and cannot be deleted."],
    wrong_text: ["Заполните название и значение", "Fill in the name and the value"], wrong_phone: ["Номер нужен полностью: + и код страны", "Use the full number: + and the country code"],
    wrong_email: ["Проверьте адрес почты", "Check the email address"], wrong_date: ["Укажите дату", "Enter a date"], wrong_label: ["Заполните название", "Fill in the name"],
    used: ["Значение используется в сценариях: ", "Scenarios use this value: "], usedHelp: ["После сохранения их нужно будет проверить заново.", "They will need a new review after you save."],
    discard: ["Изменения пропадут.", "Your changes will be lost."], discardTitle: ["Уйти без сохранения?", "Leave without saving?"], leave: ["Не сохранять", "Discard"],
  };
  const text = key => words[key]?.[language === "ru" ? 0 : 1] || key;
  const CATEGORIES = ["basic", "contacts", "ids", "other"];
  const TONES = ["accent", "violet", "teal", "warn"];
  let view = null, personId = null; // view: "person", "types" or null when closed
  let draft = null, original = "", wrong = {}, busy = false, stale = false, epoch = 0, counter = 0;
  let bar, statusLine;

  const el = (tag, content, cls) => { const node = document.createElement(tag); if (content !== undefined && content !== null) node.textContent = content; if (cls) node.className = cls; return node; };
  const button = (content, id, action, cls) => { const node = el("button", content, cls); node.type = "button"; if (id) node.id = id; node.disabled = busy; node.onclick = action; return node; };
  const iconButton = (name, label, id, action) => {
    const node = button(null, id, action, "icon-button"), icon = window.Workspace?.ui?.icon;
    if (icon) node.append(icon(name));
    node.setAttribute("aria-label", label); node.title = label;
    return node;
  };
  const people = () => catalog?.people || [];
  const owner = () => people().find(p => p.kind === "owner") || people()[0];
  const nameOf = person => person.kind === "owner" ? text("owner") : person.display_name;
  const typesOf = () => (catalog?.field_types || []).filter(item => typeof item === "object");
  const typeOf = key => typesOf().find(item => item.key === key) || { key, label_ru: key, label_en: key, category: "other", validator: "text" };
  const typeLabel = item => language === "ru" ? item.label_ru : item.label_en;
  const say = key => { if (statusLine) statusLine.textContent = key ? text(key) : ""; };

  // What Save would send: a draft that was typed back to its saved state is not a change.
  const plain = data => JSON.stringify(data, (key, value) => key === "open" ? undefined : value);
  const essence = () => plain(draft);
  const changed = () => Boolean(draft) && essence() !== original;
  // After a save the page may fail to load the new versions: it stays locked until a retry, but may be left.
  const locked = () => busy && !stale;
  const hasChanges = () => locked() || changed();

  async function request(path, body, method) {
    try { return await api(path, body, method); }
    catch (error) {
      if (![401, 403].includes(error.status)) throw error;
      await refreshSession();
      return api(path, body, method);
    }
  }
  function reset() {
    epoch++; view = null; personId = null; draft = null; original = ""; wrong = {}; busy = stale = false;
    $("library-panel").replaceChildren();
  }
  function startPerson(id) {
    epoch++; view = "person"; personId = id; wrong = {};
    const person = people().find(p => p.id === id);
    const groups = (catalog?.groups || []).filter(g => g.person_id === id).map(g => ({ key: g.id, id: g.id, name: g.name, also: g.field_ids.filter(x => !(g.missing_fields || {})[x]), missing: Object.entries(g.missing_fields || {}).map(([id, label]) => ({ id, label })) }));
    // A value in several sections is shown in the oldest one, whatever order they stand in.
    // Sections made in the same second are told apart by their ids.
    const born = key => `${(catalog?.groups || []).find(g => g.id === key)?.created_at || ""} ${key}`;
    const byAge = [...groups].sort((a, b) => born(a.key) < born(b.key) ? -1 : 1);
    // Its place comes from that section only; `arrange` then puts the sections in order.
    const places = new Map();
    for (const g of byAge) g.also.forEach((key, at) => { if (!places.has(key)) places.set(key, at); });
    const section = field => {
      const home = byAge.find(g => g.also.includes(field.id));
      if (home) { home.also = home.also.filter(x => x !== field.id); return home.key; }
      // A value outside every section gets one by its kind; it is stored with the next save.
      const name = sectionFor(field);
      let own = groups.find(g => g.name === name);
      if (!own) groups.push(own = { key: `new-${++counter}`, id: null, name, also: [], missing: [] });
      own.fresh = true;
      return own.key;
    };
    const known = (catalog?.fields || []).filter(f => f.person_id === id);
    const rank = f => places.get(f.id) ?? Infinity;
    const fields = [...known].sort((a, b) => (rank(a) === rank(b) ? 0 : rank(a) - rank(b)) || CATEGORIES.indexOf(typeOf(a.field_type).category) - CATEGORIES.indexOf(typeOf(b.field_type).category))
      .map(f => ({ key: f.id, id: f.id, section: section(f), type: f.field_type, label: f.label, value: f.value ?? "", expires: f.expires_at || null, reviewed: false }));
    if (!groups.length) groups.push({ key: `new-${++counter}`, id: null, name: text("category_basic"), also: [], missing: [] });
    draft = {
      name: person?.kind === "owner" ? "" : person?.display_name || "",
      fields, groups,
    };
    arrange();
    original = essence();
  }
  function startTypes() {
    epoch++; view = "types"; personId = null; wrong = {};
    draft = { types: typesOf().map(item => ({ ...item, saved: true })) };
    original = essence();
  }
  function restart() { if (view === "types") startTypes(); else startPerson(people().some(p => p.id === personId) ? personId : owner()?.id); }

  async function open() {
    if (hasChanges()) { note("unsaved"); return; }
    reset(); view = "person";
    show("library-panel");
    if (window.history) window.history.replaceState(null, "", "#library-people");
    draw(); await refresh();
  }
  async function refresh() {
    const version = epoch;
    try {
      const next = await request("/api/identity-catalog?include_values=1");
      if (version !== epoch) { if (view && !hasChanges()) await refresh(); return; } // another card was opened meanwhile
      if (hasChanges()) return;
      busy = stale = false; catalog = next; restart(); draw(); updateButtons();
    } catch (error) { if (version === epoch) { say(error.status === 401 ? "session" : "error"); showRetry(); } }
  }
  function showRetry() { const retry = button(text("retry"), "library-refresh", refresh, "text-action"); retry.disabled = false; statusLine?.append(" ", retry); }
  function translate() { draw(); if (stale) { say("savedRefresh"); showRetry(); } }
  async function leave(next) {
    if (busy) return;
    if (changed() && !(await askConfirm(text("discard"), { title: text("discardTitle"), ok: text("leave"), danger: true }))) return;
    next(); draw();
  }

  function draw() {
    if (!view) return;
    const panel = $("library-panel");
    const head = el("div", null, "spread");
    head.append(el("h1", text("title")), button(text("addPerson"), "library-add-person", () => leave(() => startPerson("new"))));
    statusLine = el("p", null, "muted"); statusLine.id = "library-status"; statusLine.setAttribute("role", "status");
    panel.replaceChildren(head, el("p", text("subtitle"), "muted"), statusLine);
    if (!draft) { say("loading"); return; }
    const grid = el("div", null, "people-layout"), list = el("div", null, "people-list"), body = el("div", null, "people-body");
    people().forEach((person, index) => list.append(personRow(person, index)));
    const kinds = button(text("types"), "library-open-types", () => leave(startTypes), "person-row person-types");
    if (view === "types") kinds.setAttribute("aria-current", "true");
    list.append(kinds);
    if (view === "types") drawTypes(body); else drawPerson(body);
    bar = el("div", null, "save-bar");
    bar.append(el("span", text("changed")), button(text("cancel"), "library-cancel", () => { if (busy) return; restart(); draw(); refresh(); }), button(text("save"), "library-save", save, "primary"));
    body.append(bar);
    grid.append(list, body); panel.append(grid);
    touch();
  }
  function touch() { if (bar) bar.hidden = !changed(); }
  function personRow(person, index) {
    const node = button(null, `library-person-${person.id}`, () => { if (person.id !== personId) leave(() => startPerson(person.id)); }, "person-row");
    if (person.id === personId) node.setAttribute("aria-current", "true");
    node.append(el("span", nameOf(person).slice(0, 1).toUpperCase(), `tile tone-${TONES[index % TONES.length]}`), el("strong", nameOf(person)), el("small", String((catalog.fields || []).filter(f => f.person_id === person.id).length)));
    return node;
  }
  function input(id, label, value, oninput, type = "text") {
    const node = el("input"); node.id = id; node.type = type; node.value = value ?? ""; node.disabled = busy;
    node.autocomplete = "off"; node.spellcheck = false; node.setAttribute("aria-label", label);
    node.oninput = () => { oninput(node.value); touch(); };
    return node;
  }

  function drawPerson(body) {
    const person = people().find(p => p.id === personId), card = el("div", null, "card pane");
    const head = el("div", null, "spread");
    head.append(el("h2", person ? nameOf(person) : text("newPerson")));
    if (person && person.kind !== "owner") head.append(iconButton("trash", text("deletePerson"), "library-delete-person", () => removePerson(person)));
    card.append(head);
    if (person?.kind !== "owner") {
      const label = el("label"); label.append(el("span", text("name")), input("library-name", text("name"), draft.name, v => { draft.name = v; }), el("small", text(wrong.name ? "wrong_label" : "nameHint"), wrong.name ? "field-error" : "muted"));
      card.append(label);
    }
    for (const group of draft.groups) card.append(sectionView(group));
    card.append(adder(button(null, "library-add-section", () => { const key = `new-${++counter}`; draft.groups.push({ key, id: null, name: "", also: [], missing: [] }); draw(); $(`library-section-${key}`).focus(); }), "addSection"));
    body.append(card);
  }
  // "+ Add …" stands where the new item will appear.
  function adder(node, key) {
    const icon = window.Workspace?.ui?.icon;
    node.className = "add-line";
    if (icon) node.append(icon("plus"));
    node.append(el("span", text(key)));
    return node;
  }
  function arrange() { draft.fields = draft.groups.flatMap(group => draft.fields.filter(item => item.section === group.key)); }
  // Puts a value into a section before another value, or at its end.
  function place(item, section, before) {
    const rest = draft.fields.filter(x => x !== item), at = before ? rest.indexOf(before) : rest.length;
    item.section = section; rest.splice(at, 0, item); draft.fields = rest;
    const group = draft.groups.find(g => g.key === section); group.also = group.also.filter(key => key !== item.key);
    arrange(); draw(); $(`library-drag-${item.key}`)?.focus();
  }
  function step(item, down) {
    const rows = draft.fields.filter(x => x.section === item.section), at = rows.indexOf(item);
    if (down ? at < rows.length - 1 : at > 0) { place(item, item.section, down ? rows[at + 2] : rows[at - 1]); return; }
    const next = draft.groups[draft.groups.findIndex(g => g.key === item.section) + (down ? 1 : -1)];
    if (next) place(item, next.key, down ? draft.fields.find(x => x.section === next.key) : null);
  }
  function placeSection(group, before) {
    const rest = draft.groups.filter(x => x !== group);
    rest.splice(before ? rest.indexOf(before) : rest.length, 0, group); draft.groups = rest;
    arrange(); draw(); $(`library-drag-section-${group.key}`)?.focus();
  }
  function stepSection(group, down) {
    const all = draft.groups, at = all.indexOf(group);
    if (down ? at < all.length - 1 : at > 0) placeSection(group, down ? all[at + 2] : all[at - 1]);
  }
  const boxesOf = () => [...$("library-panel").querySelectorAll(".data-section")];
  const below = (nodes, y) => nodes.find(node => { const place = node.getBoundingClientRect(); return y < place.top + place.height / 2; });
  // Where a value or a section would land: inside `box`, before `next` or, without one, before `end`.
  function valueSpot(y) {
    const boxes = boxesOf(), box = boxes.find(b => y < b.getBoundingClientRect().bottom) || boxes.at(-1);
    return { box, next: below([...box.querySelectorAll(".value-row")], y), end: box.querySelector(".section-also, .menu") };
  }
  function sectionSpot(y) {
    const boxes = boxesOf();
    return { box: boxes[0].parentNode, next: below(boxes, y), end: boxes.at(-1).nextSibling };
  }
  function drag(event, title, row, spot, drop) {
    if (busy || event.button) return;
    event.preventDefault();
    const version = epoch, line = el("div", null, "drop-line"), ghost = el("div", title, "drag-ghost");
    let x = event.clientX, y = event.clientY, frame = 0, target = null;
    const follow = () => {
      const edge = 90, over = y < edge ? y - edge : Math.max(0, y - (window.innerHeight - edge));
      if (over) window.scrollBy(0, over / 5);
      line.remove(); // it must not be taken for the end
      target = spot(y); target.box.insertBefore(line, target.next || target.end);
      ghost.style.transform = `translate(${x + 14}px, ${y - 14}px)`;
      frame = requestAnimationFrame(follow);
    };
    const move = e => { x = e.clientX; y = e.clientY; };
    const end = done => {
      cancelAnimationFrame(frame); line.remove(); ghost.remove(); row.classList.remove("dragging"); document.body.classList.remove("sorting");
      for (const [name, handler] of Object.entries(handlers)) document.removeEventListener(name, handler);
      if (done && target && version === epoch && !busy && target.next?.dataset.key !== row.dataset.key) drop(target);
    };
    const handlers = { pointermove: move, pointerup: () => end(true), pointercancel: () => end(false), keydown: e => { if (e.key === "Escape") end(false); } };
    for (const [name, handler] of Object.entries(handlers)) document.addEventListener(name, handler);
    row.classList.add("dragging"); document.body.classList.add("sorting"); document.body.append(ghost);
    follow();
  }
  function sectionView(group) {
    const box = el("div", null, "data-section"); box.dataset.key = group.key;
    const head = el("div", null, "section-head");
    const name = input(`library-section-${group.key}`, text("sectionName"), group.name, v => { group.name = v; }); name.placeholder = text("sectionName");
    const add = el("details", null, "menu"), summary = adder(el("summary"), "addValue"), kinds = el("div", null, "menu-pop");
    summary.id = `library-add-value-${group.key}`; add.append(summary, kinds);
    for (const item of typesOf()) kinds.append(button(typeLabel(item), `library-add-${group.key}-${item.key}`, () => {
      const key = `new-${++counter}`;
      draft.fields.push({ key, id: null, section: group.key, type: item.key, label: typeLabel(item), value: "", expires: null, reviewed: false });
      draw(); $(`library-value-${key}`).focus();
    }));
    if (draft.groups.length > 1) {
      const grip = iconButton("grip", `${group.name}. ${text("move")}`, `library-drag-section-${group.key}`, null); grip.className += " grip"; grip.title = text("move");
      grip.onpointerdown = event => drag(event, group.name, box, sectionSpot, ({ next }) => placeSection(group, draft.groups.find(g => g.key === next?.dataset.key)));
      grip.onkeydown = event => { if (["ArrowUp", "ArrowDown"].includes(event.key)) { event.preventDefault(); stepSection(group, event.key === "ArrowDown"); } };
      head.append(grip);
    }
    head.append(name);
    if (draft.groups.length > 1) head.append(iconButton("trash", `${text("removeSection")}: ${group.name}`, `library-remove-section-${group.key}`, () => removeSection(group)));
    box.append(head);
    if (wrong[group.key]) box.append(el("small", text("wrong_label"), "field-error"));
    const rows = draft.fields.filter(item => item.section === group.key);
    for (const item of rows) box.append(valueRow(item));
    if (!rows.length && !group.also.length) box.append(el("p", text("noValues"), "muted section-empty"));
    if (group.also.length || group.missing.length) {
      const also = el("div", null, "section-also"); also.append(el("small", text("alsoIn")));
      for (const key of group.also) also.append(button(`${draft.fields.find(f => f.key === key)?.label} ×`, `library-also-${group.key}-${key}`, () => { group.also = group.also.filter(x => x !== key); draw(); }, "chip"));
      for (const gone of group.missing) also.append(button(`${gone.label} · ${text("missing")} ×`, null, () => { group.missing = group.missing.filter(x => x !== gone); draw(); }, "chip danger-link"));
      box.append(also);
    }
    box.append(add);
    return box;
  }
  async function removeSection(group) {
    if (busy) return;
    const to = draft.groups.find(g => g !== group), rows = draft.fields.filter(item => item.section === group.key), version = epoch;
    if (rows.length && !(await askConfirm(text("moveValues").replace("{to}", to.name), { title: `${text("removeSection")}: ${group.name}?`, ok: text("removeSection"), danger: true }))) return;
    if (version !== epoch) return;
    for (const item of rows) { item.section = to.key; to.also = to.also.filter(key => key !== item.key); }
    draft.groups = draft.groups.filter(g => g !== group);
    draw();
  }
  function valueRow(item) {
    const saved = catalog.fields.find(f => f.id === item.id), validator = typeOf(item.type).validator, row = el("div", null, "value-row");
    const label = input(`library-label-${item.key}`, text("label"), item.label, v => { item.label = v; }); label.className = "value-label";
    const value = input(`library-value-${item.key}`, item.label || text("value"), item.value, v => { item.value = v; }, validator === "date" ? "date" : "text");
    if (validator === "phone") value.inputMode = "tel";
    if (validator === "email") value.inputMode = "email";
    const grip = iconButton("grip", `${item.label}. ${text("move")}`, `library-drag-${item.key}`, null); grip.className += " grip"; grip.title = text("move");
    grip.onpointerdown = event => drag(event, item.label, row, valueSpot, ({ box, next }) => place(item, box.dataset.key, draft.fields.find(f => f.key === next?.dataset.key)));
    grip.onkeydown = event => { if (["ArrowUp", "ArrowDown"].includes(event.key)) { event.preventDefault(); step(item, event.key === "ArrowDown"); } };
    const tools = el("div", null, "row-tools"), showExpiry = item.expires || item.open; row.dataset.key = item.key;
    if (!showExpiry) tools.append(iconButton("clock", `${text("expiry")}: ${item.label}`, `library-expiry-toggle-${item.key}`, () => { item.open = true; draw(); $(`library-expiry-${item.key}`)?.focus(); }));
    tools.append(iconButton("trash", `${text("remove")}: ${item.label}`, `library-remove-${item.key}`, () => removeValue(item)));
    row.append(grip, label, value, tools);
    const extra = el("div", null, "value-extra");
    if (wrong[item.key]) { value.setAttribute("aria-invalid", "true"); extra.append(el("small", text(`wrong_${wrong[item.key]}`), "field-error")); }
    if (showExpiry) {
      const box = el("label"); box.append(el("span", text("expiry")), input(`library-expiry-${item.key}`, text("expiry"), item.expires?.slice(0, 10), v => { item.expires = v ? `${v}T00:00:00Z` : null; }, "date"));
      extra.append(box);
    }
    if (saved?.expires_at && Date.parse(saved.expires_at) <= Date.now()) extra.append(el("span", text("expired"), "badge bad"));
    else if (saved && !saved.confirmed_at && !item.reviewed) extra.append(el("span", text("review"), "badge warn"), button(text("correct"), `library-confirm-${item.key}`, () => { item.reviewed = true; draw(); }, "text-action"));
    if (extra.children.length) row.append(extra);
    return row;
  }
  function drawTypes(body) {
    const card = el("div", null, "card pane"), head = el("div", null, "spread");
    head.append(el("h2", text("types")), button(text("addType"), "library-add-type", () => { const key = `kind_${Date.now().toString(36)}`; draft.types.push({ key, label_ru: "", label_en: "", category: "other", validator: "text", builtin: false, saved: false }); draw(); $(`library-ru-${key}`).focus(); }));
    card.append(head, el("p", text("typesHelp"), "muted"));
    for (const item of draft.types) {
      const row = el("div", null, "type-row");
      const names = [["labelRu", input(`library-ru-${item.key}`, text("labelRu"), item.label_ru, v => { item.label_ru = v; })], ["labelEn", input(`library-en-${item.key}`, text("labelEn"), item.label_en, v => { item.label_en = v; })]];
      row.append(...names.map(([key, control]) => item.saved ? control : field(key, control)));
      if (item.saved) row.append(el("small", [text(`category_${item.category}`), text(`validator_${item.validator}`)].join(" · "), "muted type-info"));
      else row.append(field("category", choice(CATEGORIES, "category_", item.category, v => { item.category = v; })), field("validator", choice(["text", "phone", "email", "date"], "validator_", item.validator, v => { item.validator = v; })));
      row.append(item.builtin ? el("span") : iconButton("trash", `${text("remove")}: ${typeLabel(item)}`, `library-remove-type-${item.key}`, () => { draft.types = draft.types.filter(x => x !== item); draw(); }));
      if (wrong[item.key]) row.append(el("small", text(wrong[item.key]), "field-error"));
      card.append(row);
    }
    body.append(card);
  }
  const field = (key, control) => { const label = el("label"); label.append(el("span", text(key)), control); return label; };
  function choice(values, prefix, value, onchange) {
    const select = el("select"); select.disabled = busy;
    for (const key of values) { const option = el("option", text(prefix + key)); option.value = key; select.append(option); }
    select.value = value; select.onchange = () => { onchange(select.value); touch(); };
    return select;
  }

  async function removeValue(item) {
    if (busy) return;
    if (item.id) {
      const version = epoch;
      let usage;
      try { usage = await request(`/api/library/fields/${item.id}/usage`); }
      catch (error) { if (version === epoch) say(error.status === 401 ? "session" : "error"); return; }
      if (version !== epoch) return;
      if (usage.tasks?.length && !(await askConfirm(`${text("used")}${usage.tasks.map(task => task.title).join(", ")}. ${text("usedHelp")}`, { title: `${text("remove")}: ${item.label}?`, ok: text("remove"), danger: true }))) return;
      if (version !== epoch) return;
    }
    draft.fields = draft.fields.filter(x => x !== item);
    for (const group of draft.groups) group.also = group.also.filter(key => key !== item.key);
    draw();
  }
  async function removePerson(person) {
    if (busy) return;
    const version = epoch;
    try {
      const usage = await request(`/api/library/people/${person.id}/usage`);
      const tasks = usage.tasks?.length ? ` ${text("used")}${usage.tasks.map(task => task.title).join(", ")}.` : "";
      if (version !== epoch || !(await askConfirm(text("deletePersonHelp") + tasks, { title: `${text("deletePerson")}: ${nameOf(person)}?`, ok: text("remove"), danger: true })) || version !== epoch) return;
      setBusy(true);
      await request(`/api/library/people/${person.id}`, { expected_version: usage.version, confirmation_token: usage.confirmation_token }, "DELETE");
      if (version !== epoch) return;
      invalidate(); draft = null; personId = null;
      await reload(version, "saved");
    } catch (error) { failed(version, error); }
  }

  const tidy = item => typeOf(item.type).validator === "phone" ? item.value.replace(/[\s()-]/g, "") : item.value.trim();
  function check(item) {
    const value = tidy(item), validator = typeOf(item.type).validator;
    if (!item.label.trim() || !value) return validator === "date" && item.label.trim() ? "date" : "text";
    if (validator === "phone" && !/^\+[1-9]\d{7,14}$/.test(value)) return "phone";
    if (validator === "email" && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) return "email";
    return "";
  }
  // Only the rows that differ from the saved card.
  function cardPayload() {
    const before = JSON.parse(original), content = item => plain({ ...item, section: 0 });
    const same = item => content(before.fields.find(x => x.id === item.id) || {}) === content(item);
    const members = (data, group) => [...data.fields.filter(item => item.section === group.key).map(item => item.key), ...group.also];
    const kept = group => { const old = before.groups.find(x => x.key === group.key); return group.id && !group.fresh && old.name === group.name && plain([members(before, old), old.missing]) === plain([members(draft, group), group.missing]); };
    const version = (list, id) => list.find(x => x.id === id)?.version;
    const removed = (list, now, all) => list.filter(x => x.id && !now.some(y => y.id === x.id)).map(x => ({ id: x.id, version: version(all, x.id) }));
    const person = people().find(p => p.id === personId);
    // The server puts new sections last by itself: an order is sent only if the user changed it.
    const keysOf = list => list.map(item => item.id || item.key), order = keysOf(draft.groups);
    const stayed = keysOf(before.groups.filter(x => x.id && draft.groups.some(y => y.id === x.id))), added = order.filter(key => !stayed.includes(key));
    const moved = plain(order) !== plain([...stayed, ...added]);
    return {
      expected_version: person.version,
      display_name: person.kind === "owner" ? person.display_name : draft.name.trim(),
      fields: draft.fields.filter(item => !item.id || !same(item)).map(item => ({ key: item.key, label: item.label.trim(), value: tidy(item), expires_at: item.expires, ...(item.id ? { id: item.id, version: version(catalog.fields, item.id) } : { field_type: item.type }) })),
      groups: draft.groups.filter(item => !kept(item)).map(item => ({ name: item.name.trim(), fields: members(draft, item), missing: item.missing.map(gone => gone.id), ...(item.id ? { id: item.id, version: version(catalog.groups, item.id) } : { key: item.key }) })),
      ...(moved ? { group_order: order } : {}),
      removed_fields: removed(before.fields, draft.fields, catalog.fields),
      removed_groups: removed(before.groups, draft.groups, catalog.groups),
    };
  }
  async function save() {
    if (busy || !changed()) return;
    wrong = {};
    if (view === "types") { for (const item of draft.types) if (!item.label_ru.trim() || !item.label_en.trim()) wrong[item.key] = "wrong_label"; }
    else {
      const before = JSON.parse(original);
      if (people().find(p => p.id === personId)?.kind !== "owner" && !draft.name.trim()) wrong.name = "label";
      for (const item of draft.fields) { const problem = plain(before.fields.find(x => x.id === item.id)) !== plain(item) && check(item); if (problem) wrong[item.key] = problem; }
      for (const group of draft.groups) if (!group.name.trim()) wrong[group.key] = "label";
    }
    if (Object.keys(wrong).length) { draw(); document.querySelector?.("#library-panel [aria-invalid], #library-panel .field-error")?.scrollIntoView({ block: "center" }); return; }
    const version = epoch;
    setBusy(true); say("saving");
    try {
      if (view === "types") await saveTypes();
      else {
        if (personId === "new") {
          const person = await request("/api/library/people", { display_name: draft.name.trim() });
          if (version !== epoch) return;
          catalog.people.push(person); personId = person.id; // a retry continues with this person
        }
        await request(`/api/library/people/${personId}/card`, cardPayload(), "PUT");
      }
      if (version !== epoch) return;
      invalidate(); original = essence();
      await reload(version, "saved");
    } catch (error) { failed(version, error); }
  }
  async function saveTypes() {
    const version = epoch;
    let before = JSON.parse(original).types;
    // What the server took is saved, even if a later request fails.
    const stored = next => { before = next; original = plain({ types: before }); };
    for (const item of before.filter(x => !draft.types.some(y => y.key === x.key))) {
      try { await request(`/api/library/field-types/${item.key}`, {}, "DELETE"); }
      catch (error) { if (error.status !== 409) throw error; draft.types.splice(before.indexOf(item), 0, item); wrong[item.key] = "typeUsed"; throw error; }
      if (version !== epoch) return;
      stored(before.filter(x => x !== item));
    }
    for (const item of draft.types) {
      const { key, label_ru, label_en, category, validator } = item, old = before.find(x => x.key === key);
      if (!old) { await request("/api/library/field-types", { key, label_ru, label_en, category, validator }); item.saved = true; }
      else if (old.label_ru !== label_ru || old.label_en !== label_en) await request(`/api/library/field-types/${key}`, { label_ru, label_en }, "PUT");
      else continue;
      if (version !== epoch) return;
      stored(old ? before.map(x => x === old ? { ...item } : x) : [...before, { ...item }]);
    }
  }
  async function reload(version, message) {
    try {
      const next = await request("/api/identity-catalog?include_values=1");
      if (version !== epoch) return;
      busy = false; catalog = next; restart(); draw(); say(message);
    } catch { if (version === epoch) { stale = true; draw(); say("savedRefresh"); showRetry(); } }
    updateButtons();
  }
  function failed(version, error) {
    if (version !== epoch) return;
    busy = false;
    if (error.fields) wrong = error.fields;
    draw(); updateButtons();
    say(error.fields || wrong[Object.keys(wrong)[0]] === "typeUsed" ? "" : error.message === "accountChanged" ? "accountChanged" : error.status === 401 ? "session" : [404, 409].includes(error.status) ? "conflict" : "error");
  }
  function setBusy(value) { busy = value; draw(); updateButtons(); }
  function invalidate() { editVersion++; snapshot = null; startKey = null; validated = false; $("confirm-check").checked = false; }
  // The default section of a value that was not put into one.
  const sectionFor = field => { const { category } = typeOf(field.field_type); return text(`category_${CATEGORIES.includes(category) ? category : "other"}`); };
  return { open, hasChanges, sectionFor, reset, translate, isBusy: locked, expire: () => say("session") };
})();
