"use strict";
// People and data: people on the left, everything about one of them on the right.
// Edits stay in a draft until the single Save button sends them together. Values live only
// in the open card, never in routes or storage.
const Library = (() => {
  const words = {
    title: ["Люди и данные", "People and data"],
    subtitle: ["Сведения о вас и о тех, за кого вы звоните. Что можно сообщать собеседнику, решает каждый сценарий.", "Details about you and the people you call for. Each scenario decides what may be told to the other side."],
    owner: ["Мои данные", "My data"], addPerson: ["Добавить человека", "Add person"], newPerson: ["Новый человек", "New person"],
    name: ["Как назвать человека", "What to call this person"], nameHint: ["Название нужно только вам. Имя для разговора добавьте как значение.", "The name is only for you. Add the name used in calls as a value."],
    deletePerson: ["Удалить человека", "Delete person"], deletePersonHelp: ["Вместе с человеком удалятся его значения и наборы.", "The person's values and sets are deleted too."],
    category_basic: ["Основное", "Basics"], category_contacts: ["Контакты", "Contacts"], category_ids: ["Документы и номера", "Documents and numbers"], category_other: ["Другое", "Other"],
    addValue: ["Добавить значение", "Add value"], label: ["Название", "Name"], value: ["Значение", "Value"], remove: ["Удалить", "Delete"],
    expiry: ["Действует до", "Valid until"], expired: ["Срок истёк", "Expired"], review: ["Нужно проверить", "Needs review"], correct: ["Всё верно", "It is correct"],
    noValues: ["Пока пусто. Добавьте первое значение, например имя или телефон.", "Nothing here yet. Add the first value, such as a name or a phone."],
    sets: ["Наборы", "Sets"], setsHelp: ["Набор помогает выбрать в сценарии сразу несколько значений. Нажмите на значение, чтобы включить его в набор.", "A set lets a scenario pick several values at once. Press a value to put it in the set."],
    addSet: ["Создать набор", "Create a set"], setName: ["Название набора", "Set name"], missing: ["удалено", "deleted"],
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
  let draft = null, original = "", wrong = {}, busy = false, epoch = 0, counter = 0;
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
  const hasChanges = () => busy || changed();

  async function request(path, body, method) {
    try { return await api(path, body, method); }
    catch (error) {
      if (![401, 403].includes(error.status)) throw error;
      await refreshSession();
      return api(path, body, method);
    }
  }
  function reset() {
    epoch++; view = null; personId = null; draft = null; original = ""; wrong = {}; busy = false;
    $("library-panel").replaceChildren();
  }
  function startPerson(id) {
    view = "person"; personId = id; wrong = {};
    const person = people().find(p => p.id === id);
    draft = {
      name: person?.kind === "owner" ? "" : person?.display_name || "",
      fields: (catalog?.fields || []).filter(f => f.person_id === id).map(f => ({ key: f.id, id: f.id, type: f.field_type, label: f.label, value: f.value ?? "", expires: f.expires_at || null, reviewed: false })),
      groups: (catalog?.groups || []).filter(g => g.person_id === id).map(g => ({ key: g.id, id: g.id, name: g.name, members: g.field_ids.filter(x => !(g.missing_fields || {})[x]), missing: Object.values(g.missing_fields || {}) })),
    };
    original = essence();
  }
  function startTypes() {
    view = "types"; personId = null; wrong = {};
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
      if (version !== epoch || hasChanges()) return;
      catalog = next; restart(); draw();
    } catch (error) { if (version === epoch) { say(error.status === 401 ? "session" : "error"); showRetry(); } }
  }
  function showRetry() { statusLine?.append(" ", button(text("retry"), "library-refresh", refresh, "text-action")); }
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
    if (person && person.kind !== "owner") head.append(button(text("deletePerson"), "library-delete-person", () => removePerson(person), "text-action danger-link"));
    card.append(head);
    if (person?.kind !== "owner") {
      const label = el("label"); label.append(el("span", text("name")), input("library-name", text("name"), draft.name, v => { draft.name = v; }), el("small", text(wrong.name ? "wrong_label" : "nameHint"), wrong.name ? "field-error" : "muted"));
      card.append(label);
    }
    if (!draft.fields.length) card.append(el("p", text("noValues"), "muted"));
    for (const category of CATEGORIES) {
      const items = draft.fields.filter(item => (CATEGORIES.includes(typeOf(item.type).category) ? typeOf(item.type).category : "other") === category);
      if (!items.length) continue;
      const group = el("div", null, "value-list"); group.append(el("h3", text(`category_${category}`), "day"));
      for (const item of items) group.append(valueRow(item));
      card.append(group);
    }
    card.append(typeMenu());
    body.append(card, setsCard());
  }
  function typeMenu() {
    const menu = el("details", null, "menu add-value"), list = el("div", null, "menu-pop");
    const summary = el("summary", text("addValue")); summary.id = "library-add-value"; menu.append(summary, list);
    for (const item of typesOf()) list.append(button(typeLabel(item), `library-add-${item.key}`, () => {
      const key = `new-${++counter}`;
      draft.fields.push({ key, id: null, type: item.key, label: typeLabel(item), value: "", expires: null, reviewed: false });
      draw(); $(`library-value-${key}`).focus();
    }));
    return menu;
  }
  function valueRow(item) {
    const saved = catalog.fields.find(f => f.id === item.id), validator = typeOf(item.type).validator, row = el("div", null, "value-row");
    const label = input(`library-label-${item.key}`, text("label"), item.label, v => { item.label = v; }); label.className = "value-label";
    const value = input(`library-value-${item.key}`, item.label || text("value"), item.value, v => { item.value = v; }, validator === "date" ? "date" : "text");
    if (validator === "phone") value.inputMode = "tel";
    if (validator === "email") value.inputMode = "email";
    const showExpiry = item.expires || item.open;
    row.append(label, value,
      iconButton("clock", text("expiry"), `library-expiry-toggle-${item.key}`, () => { item.open = !item.open; draw(); $(`library-expiry-${item.key}`)?.focus(); }),
      iconButton("trash", `${text("remove")}: ${item.label}`, `library-remove-${item.key}`, () => removeValue(item)));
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
  function setsCard() {
    const card = el("div", null, "card pane"), head = el("div", null, "spread");
    head.append(el("h2", text("sets")), button(text("addSet"), "library-add-set", () => { const key = `new-${++counter}`; draft.groups.push({ key, id: null, name: "", members: [], missing: [] }); draw(); $(`library-set-${key}`).focus(); }));
    card.append(head, el("p", text("setsHelp"), "muted"));
    for (const group of draft.groups) {
      const box = el("div", null, "set-row"), line = el("div", null, "set-head"), chips = el("div", null, "chips");
      line.append(input(`library-set-${group.key}`, text("setName"), group.name, v => { group.name = v; }), iconButton("trash", `${text("remove")}: ${group.name}`, `library-remove-set-${group.key}`, () => { draft.groups = draft.groups.filter(g => g !== group); draw(); }));
      line.children[0].placeholder = text("setName");
      for (const item of draft.fields) {
        const included = group.members.includes(item.key);
        const chip = button(item.label || text("value"), `library-member-${group.key}-${item.key}`, () => { group.members = included ? group.members.filter(key => key !== item.key) : [...group.members, item.key]; draw(); $(chip.id).focus(); }, "chip");
        chip.setAttribute("aria-pressed", String(included)); chips.append(chip);
      }
      for (const label of group.missing) chips.append(button(`${label} · ${text("missing")} ×`, null, () => { group.missing = group.missing.filter(x => x !== label); draw(); }, "chip danger-link"));
      box.append(line, chips);
      if (wrong[group.key]) box.append(el("small", text("wrong_label"), "field-error"));
      card.append(box);
    }
    return card;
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
    for (const group of draft.groups) group.members = group.members.filter(key => key !== item.key);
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
      invalidate(); busy = false; draft = null; personId = null;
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
    const before = JSON.parse(original), same = (list, item) => plain(list.find(x => x.id === item.id)) === plain(item);
    const version = (list, id) => list.find(x => x.id === id)?.version;
    const removed = (list, now, all) => list.filter(x => x.id && !now.some(y => y.id === x.id)).map(x => ({ id: x.id, version: version(all, x.id) }));
    const person = people().find(p => p.id === personId);
    return {
      expected_version: person.version,
      display_name: person.kind === "owner" ? person.display_name : draft.name.trim(),
      fields: draft.fields.filter(item => !item.id || !same(before.fields, item)).map(item => ({ key: item.key, label: item.label.trim(), value: tidy(item), expires_at: item.expires, ...(item.id ? { id: item.id, version: version(catalog.fields, item.id) } : { field_type: item.type }) })),
      groups: draft.groups.filter(item => !item.id || !same(before.groups, item)).map(item => ({ name: item.name.trim(), fields: item.members, ...(item.id ? { id: item.id, version: version(catalog.groups, item.id) } : {}) })),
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
      invalidate(); busy = false; original = essence();
      await reload(version, "saved");
    } catch (error) { failed(version, error); }
  }
  async function saveTypes() {
    const before = JSON.parse(original).types;
    for (const item of before.filter(x => !draft.types.some(y => y.key === x.key))) {
      try { await request(`/api/library/field-types/${item.key}`, {}, "DELETE"); }
      catch (error) { if (error.status !== 409) throw error; draft.types.splice(before.indexOf(item), 0, item); wrong[item.key] = "typeUsed"; throw error; }
    }
    for (const item of draft.types) {
      const { key, label_ru, label_en, category, validator } = item, old = before.find(x => x.key === key);
      if (!old) { await request("/api/library/field-types", { key, label_ru, label_en, category, validator }); item.saved = true; }
      else if (old.label_ru !== label_ru || old.label_en !== label_en) await request(`/api/library/field-types/${key}`, { label_ru, label_en }, "PUT");
    }
  }
  async function reload(version, message) {
    try {
      const next = await request("/api/identity-catalog?include_values=1");
      if (version !== epoch) return;
      catalog = next; restart(); draw(); say(message);
    } catch { if (version === epoch) { draw(); say("savedRefresh"); showRetry(); } }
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
  return { open, hasChanges, reset, translate: draw, isBusy: () => busy, expire: () => say("session") };
})();
