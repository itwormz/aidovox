"use strict";
// Personal data is person-first: choose a person, then their data or scenario sets.
// Values live only in the selected detail/draft, never in catalog, routes or storage.
const Library = (() => {
  let kind = "fields", view = "person", personId = null, tab = "fields";
  let selected = null, draft = null, editing = false, changed = false;
  let epoch = 0, revealEpoch = 0, busy = false, revealed = null, usage = null, deleting = false, conflict = null;
  let filters = {}, memberUsage = {}, filtersOpen = false, detailOpen = false;
  let typeDraft = null, typeEditing = false, typeDeleting = null;
  let detail, list, statusLine, grid;
  const types = ["first_name", "last_name", "preferred_name", "phone", "email", "address", "document_type", "document_number", "date_of_birth", "account_identifier", "custom_text"];
  const fieldTypes = () => (catalog && Array.isArray(catalog.field_types) && catalog.field_types.length) ? catalog.field_types : types;
  const catalogHasValues = () => Array.isArray(catalog?.fields) && catalog.fields.every(field => Object.prototype.hasOwnProperty.call(field, "value"));
  const fieldTypeObjects = () => (Array.isArray(catalog?.field_types) ? catalog.field_types.filter(item => typeof item === "object") : []);
  const typeKey = item => (typeof item === "string" ? item : item.key);
  const typeLabel = item => (typeof item === "string" ? text(item) : (language === "ru" ? item.label_ru : item.label_en));
  const validatorOf = key => { const found = fieldTypeObjects().find(item => item.key === key); return found ? found.validator : key; };
  const categories = [
    ["category_basic", ["first_name", "last_name", "preferred_name", "date_of_birth"]],
    ["category_contacts", ["phone", "email", "address"]],
    ["category_ids", ["document_type", "document_number", "account_identifier"]],
    ["category_other", ["custom_text"]],
  ];
  const words = {
    accountChanged:["В другой вкладке открыт другой аккаунт. Черновик не отправлен. Отмените изменения и войдите в исходный аккаунт.", "Another account is signed in. Draft was not submitted. Cancel changes and sign in to the original account."],
    deletedRecord:["Запись удалена. После проверки метаданных черновик можно сохранить как новую запись; значение нужно ввести заново.", "Record was deleted. After reviewing metadata, save the draft as a new record; enter its value again."],
    version:["Версия", "Version"], expires_at:["Срок актуальности", "Expiry"], confirmed_at:["Подтверждено человеком", "Human confirmation"],
    confirmed_by:["Кем подтверждено", "Confirmed by"], unknownActor:["Автор не указан", "Author not recorded"],
    "display_name":["Как назвать человека", "What to call this person"],
    "member-search":["Поиск полей в наборе", "Search fields in this set"],
    "first_name":["Имя", "First name"], "last_name":["Фамилия", "Last name"], "preferred_name":["Предпочитаемое имя", "Preferred name"],
    "phone":["Телефон", "Phone"], "email":["Email", "Email"], "address":["Адрес", "Address"],
    "document_type":["Тип документа", "Document type"], "document_number":["Номер документа", "Document number"],
    "date_of_birth":["Дата рождения", "Date of birth"], "account_identifier":["Клиентский идентификатор", "Account identifier"], "custom_text":["Произвольный текст", "Custom text"],

    title:["Персональные данные", "Personal data"],
    subtitle:["Сохраните сведения о себе или другом человеке. Что можно сообщать собеседнику, вы выбираете в каждом сценарии.", "Store details about yourself or another person. What may be disclosed to the callee is chosen in each scenario."],
    whoseData:["Чьи данные", "Whose data"], myData:["Мои данные", "My data"], addPerson:["Добавить человека", "Add person"],
    renamePerson:["Изменить название", "Rename"], deletePerson:["Удалить человека", "Delete person"],
    tabFields:["Данные", "Data"], tabSets:["Наборы для сценариев", "Scenario data sets"], allData:["Все данные", "All data"], backToPerson:["К данным человека", "Back to person's data"],
    addField:["Добавить поле", "Add field"], createSet:["Создать набор", "Create set"], add:["Добавить", "Add"], edit:["Редактировать", "Edit"],
    save:["Сохранить поле", "Save field"], another:["Сохранить и добавить ещё", "Save and add another"], cancel:["Отмена", "Cancel"],
    saveSet:["Сохранить набор", "Save set"], label:["Метка", "Label"], name:["Название набора", "Set name"], person:["Человек", "Person"], type:["Тип поля", "Field type"], value:["Значение", "Value"],
    valueLabel_first_name:["Имя", "First name"], valueLabel_phone:["Номер телефона", "Phone number"], valueLabel_email:["Email", "Email"], valueLabel_default:["Значение", "Value"],
    reveal:["Показать", "Show"], hide:["Скрыть", "Hide"], search:["Найти поле…", "Find a field…"],
    filters:["Фильтры", "Filters"], clear:["Сбросить фильтры", "Clear filters"], all:["Все", "All"],
    confirmed:["Проверено вами", "Verified by you"], confirmedOther:["Проверено пользователем", "Verified by user"], review_due:["Нужно проверить", "Needs review"], expired:["Срок истёк", "Expired"],
    status:["Статус", "Status"], membership:["Наборы", "Sets"], in_group:["В наборе", "In a set"], ungrouped:["Без набора", "No set"],
    expiry:["Срок актуальности (необязательно)", "Expiry date (optional)"], confirmation:["Актуальность проверена человеком", "Human has checked this value"],
    confirm:["Подтвердить актуальность", "Confirm current value"], confirmationHelp:["Вы подтверждаете, что данные верны. Разрешение сообщать их собеседнику настраивается в сценарии.", "You confirm these details are correct. Permission to disclose them is configured in a scenario."],
    statusHelp:["Новое значение помечается «Нужно проверить». Перед использованием в сценарии подтвердите его актуальность здесь.", "New values start as 'Needs review'. Confirm the value here before a scenario uses it."],
    advanced:["Дополнительные настройки", "Advanced settings"], setsHint:["Наборы можно создать позже.", "Sets can be created later."],
    immutable:["Человека и тип сохранённого поля изменить нельзя. Создайте новое поле, если они неверны.", "A saved field's person and type cannot be changed. Create a new field to correct them."],
    immutableGroup:["Человек сохранённого набора не меняется.", "A saved set's person cannot be changed."],
    replace:["Введите новое значение, только если хотите заменить текущее.", "Enter a new value only if you want to replace the current one."],
    description:["Описание", "Description"], tags:["Поисковые метки (через запятую)", "Search tags (comma separated)"],
    emptyField:["Добавьте первое поле — например, имя или телефон.", "Add the first field — for example, a name or a phone."],
    emptyPeople:["Пока нет людей. Добавьте первого человека.", "No people yet. Add the first person."],
    backToList:["К списку людей", "Back to people"], addValue:["Добавить значение", "Add value"], editValue:["Изменить значение", "Edit value"], deleteValue:["Удалить значение", "Delete value"], emptyValues:["Пока нет значений. Добавьте первое.", "No values yet. Add the first one."],    emptySet:["Наборы помогают выбирать несколько полей сразу. Их можно создать позже.", "Sets help you pick several fields at once. You can create them later."],
    emptySetFields:["0 полей · Добавьте поля, чтобы использовать набор в сценарии.", "0 fields · Add fields to use this set in a scenario."],
    noSetFields:["Сначала добавьте данные этого человека.", "Add this person's data first."],
    noMatches:["Нет полей по вашему запросу.", "No fields match your query."], choose:["", ""],
    noGroups:["Наборов пока нет.", "No sets yet."],
    loading:["Загрузка…", "Loading…"], retry:["Повторить", "Retry"], error:["Не удалось выполнить действие. Черновик сохранён.", "Action failed. Your draft is preserved."],
    conflict:["Запись изменена в другой вкладке. Сравните изменения.", "The record changed in another tab. Compare changes."],
    rebase:["Применить черновик к показанной версии", "Apply draft to the displayed version"], current:["Текущая версия на сервере", "Current server version"],
    used:["Используется в сценариях", "Used in scenarios"], groupsAffected:["Затронутые наборы", "Affected sets"], stale:["Перед следующим запуском зависимые сценарии нужно будет проверить заново. Активный прогон использует неизменяемый снимок.", "Dependent scenarios must be re-validated before the next launch. An active run keeps its immutable snapshot."],
    delete:["Удалить", "Delete"], deleteConfirm:["Подтверждаю удаление", "Confirm deletion"],
    deleteHelp:["Удаление набора сохраняет его поля; удаление поля затрагивает наборы и сценарии; удаление человека удаляет его поля и наборы.", "Deleting a set keeps its fields; deleting a field affects sets and scenarios; deleting a person removes their fields and sets."],
    deleteField:["Удалить поле", "Delete field"], deleteSet:["Удалить набор", "Delete set"],
    back:["К данным", "Back to data"], duplicate:["Дублировать", "Duplicate"], createGroup:["Создать набор с этим полем", "Create a set with this field"], viewFields:["Открыть данные человека", "View this person's data"],
    owner:["Мои данные", "My data"], ownerKind:["Владелец учёта", "Account owner"], represented:["Другой человек", "Another person"], values:["Полей", "Fields"], sets:["Наборов", "Sets"],
    saved:["Поле сохранено", "Field saved"], savedSet:["Набор сохранён", "Set saved"], savedPerson:["Человек добавлен", "Person added"],
    saving:["Сохраняем…", "Saving…"], deletedRefresh:["Запись удалена. Не удалось обновить каталог — повторите загрузку.", "Record deleted. Catalog refresh failed — retry loading."],
    savedRefresh:["Запись сохранена, но каталог не загрузился. Повторите загрузку.", "Record saved, but catalog refresh failed. Retry loading."],
    session:["Войдите снова, чтобы сохранить изменения. Черновик остаётся здесь.", "Sign in again to save changes. Your draft stays here."],
    renameHint:["Название помогает вам различать людей. Имя для разговора добавляется отдельно.", "The name helps you tell people apart. The name used in conversation is added separately."],
    groupHelp:["Соберите несколько полей, чтобы выбирать их вместе в сценарии. Например, имя и телефон для записи. Набор не разрешает раскрывать данные.", "Collect several fields to pick them together in a scenario. For example, a name and a phone for a call. A set does not grant disclosure."],
    category_basic:["Основные сведения", "Basic details"], category_contacts:["Контакты", "Contacts"], category_ids:["Документы и идентификаторы", "Documents & identifiers"], category_other:["Другое", "Other"],
    unsaved:["Есть несохранённые изменения. Сначала сохраните их.", "You have unsaved changes. Save them first."],
    noOwner:["Профиль владельца недоступен.", "Owner profile is unavailable."],
    missingData:["отсутствует", "missing"], valueRequired:["Укажите значение.", "Enter a value."],
    showInput:["Показать ввод", "Show input"], hideInput:["Скрыть ввод", "Hide input"],
    confirmDeletePerson:["Удалить человека", "Delete person"],
    fieldTypes:["Типы полей", "Field types"], addFieldType:["Добавить тип", "Add type"], editFieldType:["Изменить тип", "Edit type"], deleteFieldType:["Удалить тип", "Delete type"],
    typeKey:["Ключ (латиницей)", "Key (latin)"], typeLabelRu:["Название (рус.)", "Label (Russian)"], typeLabelEn:["Название (англ.)", "Label (English)"],
    category:["Категория", "Category"], validator:["Проверка значения", "Value check"], builtinType:["Встроенный тип", "Built-in type"],
    validator_text:["Без проверки", "No check"], validator_phone:["Телефон (E.164)", "Phone (E.164)"], validator_email:["Email", "Email"], validator_date:["Дата (ISO)", "Date (ISO)"],
    typeHelp:["Типы задают, как проверяется значение поля. Встроенные типы можно переименовать, но не удалить.", "Types define how a field value is checked. Built-in types can be renamed but not deleted."],
    savedType:["Тип сохранён", "Type saved"], deletedType:["Тип удалён", "Type deleted"], emptyTypes:["Нет типов полей.", "No field types."],
  };
  const text = key => words[key.replace(/^filter-/, "")]?.[language === "ru" ? 0 : 1] || key.replaceAll("_", " ");
  const el = (tag, content, id) => { const node = document.createElement(tag); if (content !== undefined) node.textContent = content; if (id) node.id = id; return node; };
  const button = (parent, key, id, action) => { const node = el("button", text(key), id); node.type = "button"; node.onclick = action; node.disabled = busy; parent.append(node); return node; };
  const personName = id => { const person = catalog?.people.find(p => p.id === id); return person ? (person.kind === "owner" ? text("myData") : person.display_name) : "—"; };
  const ownerId = () => catalog?.people.find(p => p.kind === "owner")?.id || catalog?.people[0]?.id || null;
  const groupsFor = item => catalog.groups.filter(g => g.field_ids.includes(item.id));
  const fieldStatus = item => item.expires_at && new Date(item.expires_at).getTime() <= Date.now() ? "expired" : item.confirmed_at ? "confirmed" : "review_due";
  const statusText = item => fieldStatus(item) === "confirmed" ? (item.confirmed_by && item.confirmed_by !== currentUsername ? text("confirmedOther") : text("confirmed")) : text(fieldStatus(item));
  const say = key => { if (statusLine) statusLine.textContent = text(key); };
  const hasChanges = () => busy || changed;
  const personFields = id => catalog.fields.filter(f => f.person_id === id);
  const personGroups = id => catalog.groups.filter(g => g.person_id === id);
  const categoryOf = item => categories.find(([, list]) => list.includes(item.field_type))?.[0] || "category_other";
  async function request(path, body, method) {
    try { return await api(path, body, method); }
    catch (error) {
      if (![401,403].includes(error.status)) throw error;
      revealed=null; revealEpoch++;
      await refreshSession();
      return api(path,body,method);
    }
  }
  function reset() {
    epoch++; kind = null; view = "person"; personId = null; tab = "fields";
    selected = draft = usage = revealed = conflict = null; editing = changed = busy = deleting = false;
    filters = {search:"",type:"",status:"",membership:""}; memberUsage = {}; filtersOpen = false; detailOpen = false;
    $("library-panel").replaceChildren();
  }
  function hideValue() { revealEpoch++; revealed = null; if (kind) drawDetail(); }
  function mutate() { editVersion++; changed = true; deleting = false; revealed = null; }
  function input(parent, key, value, oninput, options = {}) {
    const label = el("label"), node = el(options.tag || "input", undefined, `library-${key}`);
    label.append(el("span", text(key)), node); parent.append(label);
    if (node.tagName === "INPUT") node.type = options.type || "text";
    node.value = value ?? ""; node.disabled = busy || !!options.disabled;
    node.autocomplete = "off"; node.spellcheck = false;
    if (options.choices) { for (const [value, label] of options.choices) { const o = el("option", label); o.value = value; node.append(o); } node.value = value ?? ""; }
    node.oninput = () => { if (busy) return; oninput(node.value); };
    if (options.tag === "select") node.onchange = node.oninput;
    return node;
  }
  function check(parent, labelText, id, checked, onchange, disabled = false) {
    const label = el("label"), node = el("input", undefined, id); label.className = "check";
    node.type = "checkbox"; node.checked = checked; node.disabled = busy || disabled;
    node.onchange = () => { if (!busy) return onchange(node.checked); };
    label.append(node, el("span", labelText)); parent.append(label); return node;
  }
  function line(parent, key, value) { parent.append(el("p", `${text(key)}: ${value ?? "—"}`)); }
  function hashFor() { return view === "people" ? "people" : view === "all" ? "fields" : kind; }
  async function open(next, person = "") {
    if (hasChanges()) { note("unsaved"); return; }
    reset(); kind = next; view = next === "people" ? "people" : "person"; personId = next === "people" ? null : (person || ownerId());
    show("library-panel");
    if (window.history) window.history.replaceState(null, "", `#library-${hashFor()}`);
    draw();
    if (!catalog || !catalogHasValues()) await refresh();
  }
  async function openAll() {
    if (hasChanges()) { note("unsaved"); return; }
    reset(); kind = "fields"; view = "all"; personId = null;
    show("library-panel");
    if (window.history) window.history.replaceState(null, "", "#library-fields");
    draw(); if (!catalog) await refresh();
  }
  function selectPerson(id) {
    if (hasChanges()) { note("unsaved"); return; }
    personId = id; selected = draft = usage = revealed = conflict = null; editing = deleting = false; epoch++; draw();
  }
  function setTab(next) {
    if (hasChanges()) { note("unsaved"); return; }
    kind = next; selected = draft = usage = revealed = conflict = null; editing = deleting = false; epoch++; draw();
  }
  async function refresh() {
    if (busy || changed) { note("unsaved"); return; }
    const version = epoch; say("loading");
    try {
      const next = await request("/api/identity-catalog?include_values=1");
      if (version !== epoch) return; if (hasChanges()) { note("unsaved"); return; }
      catalog = next; epoch++;
      if (!personId && view === "person") personId = ownerId();
      revealed=null; usage=null; selected=selected ? catalog[kind].find(item=>item.id===selected.id) || null : null; draft=null; editing=false; draw(); if(selected) await loadUsage();
    } catch (error) { if (version === epoch) say(error.status === 401 ? "session" : "error"); }
  }
  function draw() {
    if (!kind) return;
    const panel = $("library-panel"); panel.replaceChildren();
    if (view !== "values" && view !== "types") {
      panel.append(el("h1", text("title")));
      const subtitle = el("p", text("subtitle")); subtitle.className = "muted"; panel.append(subtitle);
    }
    statusLine = el("p", "", "library-status"); statusLine.setAttribute("role", "status"); panel.append(statusLine);
    if (view === "people" && catalog) { drawPeople(panel); return; }
    if (view === "values" && catalog) { drawPersonValues(panel); return; }
    if (view === "types" && catalog) { drawTypes(panel); return; }
    if (catalog && view !== "people") { drawPersonBar(panel); drawTabs(panel); }
    drawToolbar(panel);
    if (!catalog) { say("loading"); return; }
    const showDetail = Boolean(selected || draft);
    grid = el("div"); grid.className = "library-grid" + (showDetail ? "" : " single");
    list = el("div", undefined, "library-list"); detail = el("section", undefined, "library-detail"); detail.setAttribute("aria-label", text("edit"));
    grid.append(list, detail); panel.append(grid);
    panel.className = "library-panel" + (detailOpen ? " detail-open" : "");
    drawList(); drawDetail();
  }
  function drawPersonBar(panel) {
    const bar = el("div"); bar.className = "library-personbar"; panel.append(bar);
    const label = el("label"); label.append(el("span", text("whoseData")));
    const select = el("select", undefined, "library-person"); select.disabled = busy;
    for (const person of catalog.people) { const option = el("option", person.kind === "owner" ? text("myData") : person.display_name); option.value = person.id; select.append(option); }
    select.value = personId || ownerId() || ""; select.onchange = () => selectPerson(select.value);
    label.append(select); bar.append(label);
    if (view === "person") {
      const add = button(bar, "addPerson", "library-add-person", () => createPerson());
      add.disabled = busy;
    }
    const all = button(bar, "allData", "library-all", () => openAll()); all.className = "link";
    all.disabled = busy;
    const person = catalog.people.find(p => p.id === personId);
    if (person && person.kind !== "owner") {
      const rename = button(bar, "renamePerson", "library-rename-person", () => startEdit());
      rename.disabled = busy;
      const del = button(bar, "deletePerson", "library-delete-person", () => previewDelete());
      del.className = "danger"; del.disabled = busy;
    }
  }
  function drawTabs(panel) {
    const tabs = el("nav"); tabs.className = "library-tabs"; tabs.setAttribute("aria-label", text("title")); panel.append(tabs);
    for (const [key, keyText] of [["fields", "tabFields"], ["groups", "tabSets"]]) {
      const b = el("button", text(keyText), `library-tab-${key}`); b.type = "button";
      b.setAttribute("aria-current", key === kind ? "page" : "false"); b.disabled = busy;
      b.onclick = () => setTab(key); tabs.append(b);
    }
  }
  function drawToolbar(panel) {
    const toolbar = el("div"); toolbar.className = "library-toolbar"; panel.append(toolbar);
    if (catalog) {
      const search = input(toolbar, "search", filters.search, value => { filters.search = value; drawList(); });
      search.placeholder = text("search");
    }
    const active = (filters.search ? 1 : 0) + ["type", "status", "membership"].filter(key => filters[key]).length;
    if (catalog) {
      const toggle = button(toolbar, "filters", "library-filters-toggle", () => { filtersOpen = !filtersOpen; draw(); });
      toggle.textContent = `${text("filters")} (${active})`;
    }
    const primary = button(toolbar, kind === "fields" ? "addField" : "createSet", "library-add", () => create());
    primary.className = "primary"; primary.disabled = busy || !catalog;
    const clear = button(toolbar, "clear", "library-clear-filters", () => { filters = {search:"",person:"",type:"",status:"",membership:""}; draw(); });
    clear.className = "link";
    const retry = button(toolbar, "retry", "library-refresh", refresh); retry.className = "link";
    if (catalog && filtersOpen) {
      const filtersPanel = el("div"); filtersPanel.className = "library-filters"; panel.append(filtersPanel);
      const options = entries => [["", text("all")], ...entries];
      if (kind === "fields") {
        for (const [key, choices] of [["type", types], ["status", ["confirmed", "review_due", "expired"]], ["membership", ["in_group", "ungrouped"]]])
          input(filtersPanel, `filter-${key}`, filters[key], value => { filters[key] = value; drawList(); }, {tag:"select", choices:options(choices.map(v => [v, text(v)]))});
      }
      if (view === "all") input(filtersPanel, "filter-person", filters.person, value => { filters.person = value; drawList(); }, {tag:"select", choices:options(catalog.people.map(p => [p.id, p.kind === "owner" ? text("myData") : p.display_name]))});
    }
  }
  function personCard(person) {
    const card = el("div"); card.className = "person-card" + (person.kind === "owner" ? " owner" : ""); card.id = `library-row-${person.id}`;
    const head = el("div"); head.className = "person-card-head"; card.append(head);
    const avatar = el("span", (person.kind === "owner" ? text("myData") : (person.display_name || "?")).slice(0, 1).toUpperCase());
    avatar.className = "person-avatar"; head.append(avatar);
    const info = el("div"); info.className = "person-card-info";
    info.append(el("strong", person.kind === "owner" ? text("myData") : person.display_name));
    info.append(el("small", person.kind === "owner" ? text("ownerKind") : text("represented")));
    head.append(info);
    const stats = el("div"); stats.className = "person-stats";
    const stat = (count, label) => { const cell = el("span"); cell.append(el("b", String(count)), el("small", label)); return cell; };
    stats.append(stat(personFields(person.id).length, text("values")), stat(personGroups(person.id).length, text("sets")));
    card.append(stats);
    const actions = el("div"); actions.className = "person-actions"; card.append(actions);
    const edit = el("button", text("edit"), `library-edit-person-${person.id}`); edit.type = "button"; edit.className = "ghost"; edit.disabled = busy;
    edit.onclick = () => openPerson(person); actions.append(edit);
    if (person.kind !== "owner") {
      const del = el("button", text("delete"), `library-delete-person-${person.id}`); del.type = "button"; del.className = "ghost-danger"; del.disabled = busy;
      del.onclick = () => previewDeletePerson(person); actions.append(del);
    }
    return card;
  }
  function modalDialog(title, bodyNodes, actionNodes) {
    const backdrop = el("div"); backdrop.className = "modal-backdrop";
    const dialog = el("div"); dialog.className = "modal"; dialog.setAttribute("role", "dialog"); dialog.setAttribute("aria-modal", "true");
    dialog.append(el("h2", title));
    for (const node of bodyNodes) dialog.append(node);
    const actions = el("div"); actions.className = "actions";
    for (const node of actionNodes) actions.append(node);
    dialog.append(actions); backdrop.append(dialog);
    return { backdrop, dialog, actions };
  }
  function renderPersonModal(panel) {
    const body = el("div"); body.className = "modal-body";
    const { backdrop, dialog, actions } = modalDialog(text(selected ? "renamePerson" : "addPerson"), [body], []);
    input(body, "display_name", draft.display_name, v => { draft.display_name=v; mutate(); });
    body.append(el("small", text("renameHint")));
    const cancel = el("button", text("cancel"), "library-cancel"); cancel.type = "button";
    cancel.onclick = () => { if (busy) return; editing=changed=false; draft=null; selected=null; draw(); };
    const saveBtn = el("button", text("save"), "library-save"); saveBtn.type = "button"; saveBtn.className = "primary"; saveBtn.disabled = busy; saveBtn.onclick = () => save();
    actions.append(cancel, saveBtn); panel.append(backdrop);
    const field = dialog.querySelector("input"); if (field && field.focus) field.focus();
  }
  function renderValueModal(panel) {
    const body = el("div"); body.className = "modal-body";
    const { backdrop, dialog, actions } = modalDialog(text(selected ? "editValue" : "addValue"), [body], []);
    const valueInput = el("input", undefined, "library-value"); valueInput.value = draft.value ?? ""; valueInput.autocomplete = "off"; valueInput.spellcheck = false;
    const labelInput = el("input", undefined, "library-label"); labelInput.value = draft.label ?? "";
    const syncValue = () => {
      const validator = validatorOf(draft.field_type);
      valueInput.type = validator === "date" ? "date" : "text";
      valueInput.placeholder = validator === "phone" ? "+<код страны><номер>, без пробелов" : "";
      valueInput.inputMode = validator === "phone" ? "tel" : validator === "email" ? "email" : "";
    };
    const typeSelect = el("select", undefined, "library-type");
    for (const type of fieldTypes()) { const option = el("option", typeLabel(type)); option.value = typeKey(type); typeSelect.append(option); }
    typeSelect.value = draft.field_type; typeSelect.disabled = !!selected;
    typeSelect.onchange = () => {
      const previous = draft.field_type; draft.field_type = typeSelect.value;
      draft.label = suggestLabel(typeSelect.value, draft.label, previous);
      labelInput.value = draft.label;
      draft.value = ""; valueInput.value = ""; syncValue(); mutate();
    };
    const typeField = el("label"); typeField.append(el("span", text("type")), typeSelect); body.append(typeField);
    labelInput.oninput = () => { draft.label = labelInput.value; mutate(); };
    const labelLabel = el("label"); labelLabel.append(el("span", text("label")), labelInput); body.append(labelLabel);
    valueInput.oninput = () => { draft.value = valueInput.value; mutate(); };
    const valueLabel = el("label"); valueLabel.append(el("span", text("value")), valueInput); body.append(valueLabel);
    syncValue();
    const expiryInput = el("input", undefined, "library-expiry"); expiryInput.type = "date"; expiryInput.value = draft.expires_at?.slice(0,10) ?? "";
    expiryInput.oninput = () => { draft.expires_at = expiryInput.value ? `${expiryInput.value}T00:00:00Z` : null; mutate(); };
    const expiryLabel = el("label"); expiryLabel.append(el("span", text("expiry")), expiryInput); body.append(expiryLabel);
    const cancel = el("button", text("cancel"), "library-cancel"); cancel.type = "button";
    cancel.onclick = () => { if (busy) return; editing=changed=false; draft=null; selected=null; draw(); };
    const saveBtn = el("button", text("save"), "library-save"); saveBtn.type = "button"; saveBtn.className = "primary"; saveBtn.disabled = busy; saveBtn.onclick = () => save();
    actions.append(cancel, saveBtn); panel.append(backdrop);
    if (valueInput.focus) valueInput.focus();
  }
  function renderDeleteModal(panel) {
    const isValue = Boolean(selected?.field_type);
    const target = isValue ? (selected.label || text(selected.field_type)) : personName(selected.id);
    const summary = el("p", `${text("values")}: ${usage.fields?.length || 0} · ${text("sets")}: ${usage.groups?.length || 0} · ${text("used")}: ${usage.tasks?.length || 0}`);
    const { backdrop, actions } = modalDialog(`${text(isValue ? "deleteValue" : "deletePerson")}: ${target}`, [el("p", text("deleteHelp")), summary], []);
    const cancel = el("button", text("cancel"), "library-delete-back"); cancel.type = "button"; cancel.onclick = () => { if (busy) return; deleting=false; draw(); };
    const confirm = el("button", text("deleteConfirm"), "library-delete-confirm"); confirm.type = "button"; confirm.className = "danger"; confirm.disabled = busy; confirm.onclick = () => remove();
    actions.append(cancel, confirm); panel.append(backdrop);
  }
  function drawPeople(panel) {
    const bar = el("div"); bar.className = "actions"; panel.append(bar);
    const add = button(bar, "addPerson", "library-add-person", () => createPerson()); add.className = "primary"; add.disabled = busy;
    const types = button(bar, "fieldTypes", "library-open-types", () => openTypes()); types.className = "link"; types.disabled = busy;
    const grid = el("div"); grid.className = "people-grid"; grid.id = "library-list"; panel.append(grid);
    if (!catalog.people.length) { const empty = el("p", text("emptyPeople")); empty.className = "muted"; grid.append(empty); }
    for (const person of catalog.people) grid.append(personCard(person));
    if (editing && draft && draft.field_type === undefined) renderPersonModal(panel);
    if (deleting && selected && usage) renderDeleteModal(panel);
  }
  function valueCard(value) {
    const card = el("div"); card.className = "value-card"; card.id = `library-row-${value.id}`;
    const info = el("div"); info.className = "value-card-info";
    info.append(el("strong", value.label || text(value.field_type)));
    const meta = el("div"); meta.className = "value-meta";
    meta.append(el("span", text(value.field_type)));
    if (fieldStatus(value) === "expired") { const status = el("span", text("expired")); status.className = "status expired"; meta.append(status); }
    info.append(meta);
    const display = el("div", value.value ?? ""); display.className = "value-text"; info.append(display);
    card.append(info);
    const actions = el("div"); actions.className = "value-actions";
    const edit = el("button", text("edit"), `library-edit-value-${value.id}`); edit.type = "button"; edit.className = "ghost"; edit.disabled = busy; edit.onclick = () => editValue(value); actions.append(edit);
    const del = el("button", text("delete"), `library-delete-value-${value.id}`); del.type = "button"; del.className = "ghost-danger"; del.disabled = busy; del.onclick = () => previewDeleteValue(value); actions.append(del);
    card.append(actions);
    return card;
  }
  function drawPersonValues(panel) {
    const person = catalog.people.find(p => p.id === personId);
    const header = el("div"); header.className = "person-header"; panel.append(header);
    const back = el("button", "← " + text("backToList"), "library-back-list"); back.type = "button"; back.className = "link"; back.disabled = busy; back.onclick = () => open("people"); header.append(back);
    const title = el("h2", person ? (person.kind === "owner" ? text("myData") : person.display_name) : ""); title.className = "person-title"; header.append(title);
    const actions = el("div"); actions.className = "person-header-actions"; header.append(actions);
    if (person && person.kind !== "owner") { const rename = button(actions, "renamePerson", "library-rename-person", () => startRenamePerson(person)); rename.className = "ghost"; }
    const types = button(actions, "fieldTypes", "library-open-types", () => openTypes()); types.className = "ghost"; types.disabled = busy;
    const add = button(actions, "addValue", "library-add-value", () => createValue()); add.className = "primary"; add.disabled = busy;
    const grid = el("div"); grid.className = "value-grid"; grid.id = "library-list"; panel.append(grid);
    const values = personFields(personId);
    if (!values.length) { const empty = el("p", text("emptyValues")); empty.className = "muted"; grid.append(empty); }
    for (const value of values) grid.append(valueCard(value));
    if (editing && draft && draft.field_type === undefined) renderPersonModal(panel);
    else if (editing && draft) renderValueModal(panel);
    if (deleting && selected && usage) renderDeleteModal(panel);
  }
  async function openPerson(person) {
    if (hasChanges()) { note("unsaved"); return; }
    reset(); kind = "fields"; view = "values"; personId = person.id;
    show("library-panel");
    if (window.history) window.history.replaceState(null, "", "#library-people");
    draw();
    if (!catalog || !catalogHasValues()) await refresh();
  }
  async function openTypes() {
    if (hasChanges()) { note("unsaved"); return; }
    reset(); kind = "fields"; view = "types"; personId = null;
    show("library-panel");
    if (window.history) window.history.replaceState(null, "", "#library-people");
    draw();
    if (!catalog || !catalogHasValues()) await refresh();
  }
  function typeCard(item) {
    const card = el("div"); card.className = "value-card"; card.id = `library-type-${item.key}`;
    const info = el("div"); info.className = "value-card-info";
    info.append(el("strong", typeLabel(item)));
    const meta = el("div"); meta.className = "value-meta";
    meta.append(el("span", text(`category_${item.category}`)));
    meta.append(el("span", text(`validator_${item.validator}`)));
    if (item.builtin) meta.append(el("span", text("builtinType")));
    info.append(meta);
    info.append(el("div", item.key, "value-text"));
    card.append(info);
    const actions = el("div"); actions.className = "value-actions";
    const edit = el("button", text("edit"), `library-edit-type-${item.key}`); edit.type = "button"; edit.className = "ghost"; edit.disabled = busy; edit.onclick = () => editType(item); actions.append(edit);
    if (!item.builtin) {
      const del = el("button", text("delete"), `library-delete-type-${item.key}`); del.type = "button"; del.className = "ghost-danger"; del.disabled = busy; del.onclick = () => previewDeleteType(item); actions.append(del);
    }
    card.append(actions);
    return card;
  }
  function drawTypes(panel) {
    const header = el("div"); header.className = "person-header"; panel.append(header);
    const back = el("button", "← " + text("backToList"), "library-back-list"); back.type = "button"; back.className = "link"; back.disabled = busy; back.onclick = () => open("people"); header.append(back);
    const title = el("h2", text("fieldTypes")); title.className = "person-title"; header.append(title);
    const actions = el("div"); actions.className = "person-header-actions"; header.append(actions);
    const add = button(actions, "addFieldType", "library-add-type", () => createType()); add.className = "primary"; add.disabled = busy;
    panel.append(el("p", text("typeHelp")));
    const grid = el("div"); grid.className = "value-grid"; grid.id = "library-list"; panel.append(grid);
    const items = fieldTypeObjects();
    if (!items.length) { const empty = el("p", text("emptyTypes")); empty.className = "muted"; grid.append(empty); }
    for (const item of items) grid.append(typeCard(item));
    if (typeEditing && typeDraft) renderTypeModal(panel);
    if (typeDeleting) renderDeleteTypeModal(panel);
  }
  function renderTypeModal(panel) {
    const editing = Boolean(typeDraft.key && fieldTypeObjects().some(item => item.key === typeDraft.key));
    const body = el("div"); body.className = "modal-body";
    const { backdrop, dialog, actions } = modalDialog(text(editing ? "editFieldType" : "addFieldType"), [body], []);
    if (editing) { const key = input(body, "type_key", typeDraft.key, () => {}); key.disabled = true; }
    else input(body, "type_key", typeDraft.key, value => { typeDraft.key = value.trim(); });
    input(body, "type_label_ru", typeDraft.label_ru, value => { typeDraft.label_ru = value; });
    input(body, "type_label_en", typeDraft.label_en, value => { typeDraft.label_en = value; });
    if (!editing) {
      input(body, "category", typeDraft.category, value => { typeDraft.category = value; }, {tag:"select", choices:[["basic","category_basic"],["contacts","category_contacts"],["ids","category_ids"],["other","category_other"]].map(([value,key])=>[value,text(key)])});
      input(body, "validator", typeDraft.validator, value => { typeDraft.validator = value; }, {tag:"select", choices:["text","phone","email","date"].map(value=>[value,text(`validator_${value}`)])});
    }
    const cancel = el("button", text("cancel"), "library-cancel"); cancel.type = "button";
    cancel.onclick = () => { if (busy) return; typeEditing = false; typeDraft = null; draw(); };
    const saveBtn = el("button", text("save"), "library-save-type"); saveBtn.type = "button"; saveBtn.className = "primary"; saveBtn.disabled = busy; saveBtn.onclick = () => saveType();
    actions.append(cancel, saveBtn); panel.append(backdrop);
    const field = dialog.querySelector("input"); if (field && field.focus) field.focus();
  }
  function renderDeleteTypeModal(panel) {
    const { backdrop, actions } = modalDialog(`${text("deleteFieldType")}: ${typeLabel(typeDeleting)}`, [el("p", text("typeHelp"))], []);
    const cancel = el("button", text("cancel"), "library-cancel"); cancel.type = "button";
    cancel.onclick = () => { if (busy) return; typeDeleting = null; draw(); };
    const confirm = el("button", text("deleteConfirm"), "library-delete-type-confirm"); confirm.type = "button"; confirm.className = "danger"; confirm.disabled = busy; confirm.onclick = () => removeType();
    actions.append(cancel, confirm); panel.append(backdrop);
  }
  function createType() {
    if (hasChanges()) { note("unsaved"); return; }
    typeEditing = true; typeDraft = {key:"", label_ru:"", label_en:"", category:"other", validator:"text"}; draw();
  }
  function editType(item) {
    if (hasChanges()) { note("unsaved"); return; }
    typeEditing = true; typeDraft = {...item}; draw();
  }
  function previewDeleteType(item) { typeDeleting = item; draw(); }
  async function saveType() {
    if (busy) return;
    if (!typeDraft.key || !typeDraft.label_ru.trim() || !typeDraft.label_en.trim()) { say("valueRequired"); return; }
    const version = epoch;
    busy = true; draw();
    try {
      const editing = fieldTypeObjects().some(item => item.key === typeDraft.key);
      const path = `/api/library/field-types${editing ? "/" + typeDraft.key : ""}`;
      const body = editing ? {label_ru:typeDraft.label_ru, label_en:typeDraft.label_en} : typeDraft;
      await request(path, body, editing ? "PUT" : "POST");
      if (version !== epoch) return;
      typeEditing = false; typeDraft = null; busy = false;
      catalog = null; catalog = await request("/api/identity-catalog?include_values=1");
      draw(); say("savedType");
    } catch (error) { if (version === epoch) { busy = false; draw(); say(error.status === 401 ? "session" : error.status === 409 ? "conflict" : "error"); } }
  }
  async function removeType() {
    if (busy || !typeDeleting) return;
    const version = epoch;
    busy = true; draw();
    try {
      await request(`/api/library/field-types/${typeDeleting.key}`, {}, "DELETE");
      if (version !== epoch) return;
      typeDeleting = null; busy = false;
      catalog = null; catalog = await request("/api/identity-catalog?include_values=1");
      draw(); say("deletedType");
    } catch (error) { if (version === epoch) { busy = false; draw(); say(error.status === 401 ? "session" : error.status === 409 ? "conflict" : "error"); } }
  }
  function startRenamePerson(person) {
    if (busy || hasChanges()) { note("unsaved"); return; }
    editVersion++; epoch++; selected = person; draft = {display_name: person.display_name}; editing = true; changed = true; draw();
  }
  function createValue() {
    if (!catalog || hasChanges()) { note("unsaved"); return; }
    editVersion++; epoch++; selected = null; usage = null; conflict = null; revealed = null; deleting = false;
    draft = {person_id: personId, field_type: "first_name", label: text("first_name"), value: "", expires_at: null, memberships: {}, confirmationTouched: false};
    editing = true; changed = true; draw();
  }
  function editValue(value) {
    if (busy || hasChanges()) { note("unsaved"); return; }
    editVersion++; epoch++; selected = value; usage = null; conflict = null; revealed = null; deleting = false;
    draft = JSON.parse(JSON.stringify(value));
    draft.originalValue = draft.value ?? "";
    draft.confirmed = !!draft.confirmed_at;
    draft.memberships = Object.fromEntries(catalog.groups.filter(g => g.person_id === value.person_id).map(g => [g.id, {version: g.version, included: g.field_ids.includes(value.id)}]));
    editing = true; changed = true; draw();
  }
  async function previewDeletePerson(person) {
    if (busy) return;
    epoch++; selected = person; usage = null; deleting = false; draw();
    await loadUsage();
    if (!usage || selected?.id !== person.id) return;
    deleting = true; draw();
  }
  async function previewDeleteValue(value) {
    if (busy) return;
    epoch++; selected = value; usage = null; deleting = false; draw();
    await loadUsage();
    if (!usage || selected?.id !== value.id) return;
    deleting = true; draw();
  }
  function drawList() {
    if (!list || !catalog) return;
    list.replaceChildren();
    if (view === "person" && !personId) { list.append(el("p", text("noOwner"))); return; }
    const inView = item => view === "person" ? item.person_id === personId : true;
    const viewRecords = catalog[kind].filter(inView);
    const records = catalog[kind].filter(item => {
      const groups = kind === "fields" ? groupsFor(item) : [];
      const haystack = [item.label, item.name, item.display_name, item.field_type, text(item.field_type || ""), personName(item.person_id), ...(item.search_tags || []), ...groups.flatMap(g => [g.name, ...(g.search_tags || [])])].join(" ").toLowerCase();
      return inView(item) && haystack.includes((filters.search || "").toLowerCase())
        && (!filters.person || item.person_id === filters.person)
        && (!filters.type || item.field_type === filters.type) && (!filters.status || fieldStatus(item) === filters.status)
        && (!filters.membership || (filters.membership === "in_group" ? groups.length > 0 : groups.length === 0));
    });
    if (!records.length) {
      const empty = el("p", text(viewRecords.length ? "noMatches" : (kind === "fields" ? "emptyField" : "emptySet")));
      empty.className = "muted"; list.append(empty);
      if (!viewRecords.length || filters.search) {
        const action = button(list, kind === "fields" ? "addField" : "createSet", "library-empty-action", () => create());
        action.className = "link";
      }
      return;
    }
    if (kind === "fields" && view === "person") {
      for (const [categoryKey, typeList] of categories) {
        const items = records.filter(item => typeList.includes(item.field_type));
        if (!items.length) continue;
        list.append(el("h3", text(categoryKey), `library-category-${categoryKey}`));
        for (const item of items) list.append(fieldRow(item));
      }
    } else {
      for (const item of records) list.append(kind === "fields" ? fieldRow(item) : kind === "groups" ? groupRow(item) : null);
    }
  }
  function fieldRow(item) {
    const row = el("button", undefined, `library-row-${item.id}`); row.type = "button"; row.className = "library-row";
    row.setAttribute("aria-pressed", selected?.id === item.id ? "true" : "false");
    row.onclick = () => select(item.id);
    row.append(el("strong", item.label || text(item.field_type)));
    row.append(el("span", statusText(item)));
    row.append(el("span", view === "all" ? personName(item.person_id) : text(item.field_type)));
    row.append(el("span", groupsFor(item).map(g => g.name).join(" · ") || text("ungrouped")));
    return row;
  }
  function groupRow(item) {
    const row = el("button", undefined, `library-row-${item.id}`); row.type = "button"; row.className = "library-row";
    row.setAttribute("aria-pressed", selected?.id === item.id ? "true" : "false");
    row.onclick = () => select(item.id);
    row.append(el("strong", item.name));
    const fields = item.field_ids.map(id => catalog.fields.find(f => f.id === id)).filter(Boolean);
    const review = fields.filter(f => fieldStatus(f) !== "confirmed").length;
    row.append(el("span", `${text("values")}: ${item.field_ids.length}${review ? ` · ${text("review_due")} ${review}` : ""}`));
    row.append(el("span", item.description || ""));
    return row;
  }
  async function select(id) {
    if (hasChanges()) { note("unsaved"); return; }
    epoch++; revealed = null; usage = null; conflict = null; deleting = false; memberUsage = {};
    selected = catalog[kind].find(item => item.id === id); editing = false; draft = null; detailOpen = true;
    draw(); openDetail(); await loadUsage();
  }
  function openDetail() { detailOpen = true; const panel = $("library-panel"); if (panel) panel.className = "library-panel detail-open"; const node = detail?.querySelector("input,select,textarea,button"); if (node) { if (node.focus) node.focus(); if (node.scrollIntoView) node.scrollIntoView({ block: "start" }); } }
  function closeDetail() { if (hasChanges()) { note("unsaved"); return; } detailOpen = false; selected = null; draft = null; editing = false; revealed = null; usage = null; deleting = false; epoch++; draw(); if (list?.scrollIntoView) list.scrollIntoView({ block: "start" }); }
  async function loadUsage() {
    if (!selected) return;
    const version = epoch;
    try { const next = await request(`/api/library/${kind}/${selected.id}/usage`); if (version !== epoch) return; usage = next; drawUsage(); }
    catch (error) {
      if (version !== epoch) return;
      say(error.status === 401 ? "session" : "error");
      if (error.status === 404 && editing) { try { await loadConflict(); } catch { /* Usage retry preserves the draft. */ } }
    }
  }
  function startEdit() {
    if (busy) return;
    epoch++;
    draft = JSON.parse(JSON.stringify(selected || {}));
    delete draft.value;
    if (kind === "fields") { draft.confirmed = !!draft.confirmed_at; draft.memberships = Object.fromEntries(catalog.groups.filter(g => g.person_id === draft.person_id).map(g => [g.id,{version:g.version,included:g.field_ids.includes(draft.id)}])); }
    editing = true; revealed = null; drawDetail(); if (!usage) loadUsage();
  }
  function create(preset = {}) {
    if (!catalog || hasChanges()) { note("unsaved"); return; }
    editVersion++; epoch++; selected = null; usage = null; conflict = null; revealed = null; deleting = false; memberUsage = {};
    const owner = personId || ownerId();
    if (kind === "fields" && !personFields(owner).length && !preset.field_type) {
      // keep default field_type; the person may still be empty.
    }
    draft = {person_id: owner, field_type:"first_name", label:text("first_name"), value:"", name:"", display_name:"", confirmed:false, memberships:{}, field_ids:[], search_tags:[], ...preset};
    editing = true; changed = true; detailOpen = true; draw(); openDetail();
  }
  function createPerson() {
    if (!catalog || hasChanges()) { note("unsaved"); return; }
    editVersion++; epoch++; kind = "people"; view = "people"; selected = null; usage = null; conflict = null; revealed = null; deleting = false;
    draft = {display_name:""}; editing = true; changed = true; draw();
    const field = $("library-display_name"); if (field && field.focus) field.focus();
  }
  function suggestLabel(type, currentLabel, previousType) {
    if (currentLabel && currentLabel !== typeLabel(previousType)) return currentLabel;
    return typeLabel(type);
  }
  function drawDetail() {
    if (!detail || !catalog) return;
    detail.replaceChildren();
    if (!selected && !draft) return;
    const item = editing ? draft : selected;
    if (view === "person" || view === "all") {
      const back = button(detail, "back", "library-back", () => closeDetail()); back.className = "link library-back";
    }
    detail.append(el("h2", item.label || item.name || item.display_name || text(kind === "people" ? "addPerson" : kind === "groups" ? "createSet" : "addField")));
    if (editing) {
      if (kind === "people") {
        input(detail, "display_name", item.display_name, v => { draft.display_name=v; mutate(); });
        detail.append(el("small", text("renameHint")));
      } else {
        const person = catalog.people.find(p => p.id === item.person_id);
        const ownerText = person ? (person.kind === "owner" ? text("myData") : person.display_name) : "—";
        const personLine = el("p", `${text("whoseData")}: ${ownerText}`); personLine.className = "muted"; detail.append(personLine);
        if (kind === "fields") {
          if (selected) detail.append(el("p", text("immutable")));
          const typeSelect = input(detail, "type", item.field_type, v => { const previous = draft.field_type; draft.field_type=v; draft.label = suggestLabel(v, draft.label, previous); draft.value=""; mutate(); drawDetail(); }, {tag:"select", disabled:!!selected, choices:types.map(v => [v,text(v)])});
          const labelKey = "label"; input(detail, labelKey, item.label, v => { draft.label=v; mutate(); });
          const valueKey = `valueLabel_${["first_name","phone","email"].includes(item.field_type) ? item.field_type : "default"}`;
          const valueLabel = el("label"); const valueSpan = el("span", text(valueKey)); const value = el("input", undefined, "library-value");
          value.type = item.field_type === "date_of_birth" ? "date" : "password"; value.value = item.value ?? ""; value.maxLength = 8000; value.autocomplete = "off"; value.spellcheck = false;
          if (item.field_type === "phone") { value.inputMode="tel"; value.placeholder="+ · country code · number"; }
          if (item.field_type === "email") value.inputMode="email";
          value.oninput = () => { draft.value=value.value || undefined; draft.confirmed=false; draft.confirmationTouched=true; mutate(); const c=detail.querySelectorAll("*").find(e=>e.id==="library-confirmed"); if(c) c.checked=false; };
          const toggle = el("button", text("showInput"), "library-value-toggle"); toggle.type = "button";
          toggle.onclick = () => { const hidden = value.type === "password"; value.type = hidden ? "text" : "password"; toggle.textContent = text(hidden ? "hideInput" : "showInput"); };
          valueLabel.append(valueSpan, value, toggle); detail.append(valueLabel);
          if (selected) detail.append(el("small", text("replace")));
          const advanced = el("details"); advanced.className = "library-advanced"; advanced.append(el("summary", text("advanced")));
          input(advanced, "expiry", item.expires_at?.slice(0,10), v => { draft.expires_at=v ? `${v}T00:00:00Z` : null; mutate(); }, {type:"date"});
          const groupOptions = personGroups(item.person_id);
          const members = el("fieldset"); members.append(el("legend", text("membership"))); advanced.append(members);
          if (!groupOptions.length) { const hint = el("p", text("setsHint")); hint.className = "muted"; members.append(hint); }
          for (const group of groupOptions) {
            if (!draft.memberships[group.id]) draft.memberships[group.id] = {version:group.version,included:false};
            check(members, group.name, `library-member-${group.id}`, draft.memberships[group.id].included, v => { draft.memberships[group.id].included=v; mutate(); return loadMemberUsage(group.id); });
          }
          detail.append(advanced);
        } else {
          if (selected) detail.append(el("p", text("immutableGroup")));
          input(detail, "name", item.name, v => { draft.name=v; mutate(); });
          input(detail, "description", item.description, v => { draft.description=v; mutate(); }, {tag:"textarea"});
          const search = input(detail, "member-search", "", () => drawMembers());
          const members = el("fieldset"); members.append(el("legend", text("membership"))); detail.append(members);
          const drawMembers = () => {
            members.replaceChildren(el("legend", text("membership")));
            const matches = personFields(item.person_id).filter(f => `${f.label} ${f.field_type}`.toLowerCase().includes(search.value.toLowerCase()));
            if (!matches.length) { const hint = el("p", text(personFields(item.person_id).length ? "noMatches" : "noSetFields")); hint.className = "muted"; members.append(hint); }
            for (const field of matches)
              check(members, `${field.label} · ${text(fieldStatus(field))}`, `library-member-${field.id}`, draft.field_ids.includes(field.id), v => { draft.field_ids = draft.field_ids.filter(id => id !== field.id); if(v) draft.field_ids.push(field.id); mutate(); });
          }; drawMembers();
          for (const id of draft.field_ids.filter(id => !catalog.fields.some(f => f.id === id))) check(members, `${item.missing_fields?.[id] || id} · ${text("missingData")}`, `library-member-${id}`, true, () => { draft.field_ids=draft.field_ids.filter(fid=>fid!==id); mutate(); drawDetail(); });
          input(detail, "tags", (item.search_tags || []).join(", "), v => { draft.search_tags=v.split(",").map(s=>s.trim()).filter(Boolean); mutate(); });
        }
      }
      const actions = el("div"); actions.className = "actions"; detail.append(actions);
      button(actions, kind === "groups" ? "saveSet" : "save", "library-save", () => save());
      if (!selected && kind === "fields") button(actions, "another", "library-save-another", () => save(true));
      button(actions, "cancel", "library-cancel", () => { if(busy) return; if (kind === "people" && view === "people") { editing=changed=false; draft=null; } else { changed=editing=false; draft=null; } conflict=null; revealed=null; memberUsage={}; detailOpen = false; draw(); });
      if (kind !== "fields") { const help = el("p", text("groupHelp")); help.className = "muted"; detail.append(help); }
    } else {
      if (kind === "fields") {
        line(detail, "whoseData", personName(item.person_id)); line(detail, "type", text(item.field_type)); line(detail, "status", statusText(item));
        line(detail, "confirmation", item.confirmed_at); line(detail, "confirmed_by", item.confirmed_at ? item.confirmed_by || text("unknownActor") : "—"); line(detail, "expiry", item.expires_at);
        line(detail, "membership", groupsFor(item).map(g=>g.name).join(" · ") || text("ungrouped"));
        detail.append(el("p", revealed ?? "••••••••", "library-revealed"));
        button(detail, revealed === null ? "reveal" : "hide", "library-reveal", reveal);
        detail.append(el("small", text("confirmationHelp")));
        button(detail, "confirm", "library-confirm", () => { startEdit(); draft.confirmed=true; draft.confirmationTouched=true; changed=true; drawDetail(); });
        button(detail, "createGroup", "library-create-group", async () => { const preset={person_id:item.person_id,field_ids:[item.id]}; await open("groups", item.person_id); create(preset); });
      } else if (kind === "groups") {
        line(detail, "whoseData", personName(item.person_id)); line(detail, "description", item.description); line(detail, "tags", (item.search_tags || []).join(", "));
        for (const id of item.field_ids) { const field=catalog.fields.find(f=>f.id===id); detail.append(el("p", field ? `${field.label} · ${text(fieldStatus(field))}` : `${item.missing_fields?.[id] || id} · ${text("missingData")}`)); }
        if (!item.field_ids.length) detail.append(el("p", text("emptySetFields")));
        button(detail, "duplicate", "library-duplicate", () => create({person_id:item.person_id,name:item.name + " (copy)",description:item.description,search_tags:[...(item.search_tags || [])],field_ids:[...item.field_ids]}));
      } else {
        line(detail, "type", item.kind === "owner" ? text("owner") : text("represented"));
        line(detail, "values", personFields(item.id).length);
        line(detail, "sets", personGroups(item.id).map(g=>g.name).join(" · "));
        button(detail, "viewFields", "library-person-fields", () => open("fields", item.id));
      }
      button(detail, "edit", "library-edit", startEdit);
      if (kind !== "people" || item.kind !== "owner") { const del = button(detail, "delete", "library-delete", previewDelete); del.className = "danger"; }
    }
    detail.append(el("div", undefined, "library-usage")); drawUsage();
    if (conflict) {
      detail.append(el("p", text("conflict")));
      const current = conflict.item || {};
      if (!conflict.item && selected) detail.append(el("p",text("deletedRecord")));
      detail.append(el("h3", text("current")));
      line(detail, "version", current.version);
      for (const key of ["label", "name", "display_name", "description", "expires_at", "confirmed_at", "confirmed_by"])
        if (current[key] !== undefined) line(detail, key, current[key]);
      if (kind === "groups") {
        line(detail, "tags", (current.search_tags || []).join(", "));
        line(detail, "fields", (current.field_ids || []).map(id=>conflict.catalog.fields.find(f=>f.id===id)?.label || text("missingData")).join(" · "));
      }
      if (kind === "fields") line(detail, "membership", conflict.catalog.groups.filter(g=>g.field_ids.includes(selected?.id)).map(g=>g.name).join(" · ") || text("ungrouped"));
      button(detail, "rebase", "library-rebase", () => {
        selected=conflict.item; catalog=conflict.catalog; memberUsage={};
        if(kind === "fields") {
          draft.memberships=Object.fromEntries(catalog.groups.filter(g=>g.person_id===draft.person_id).map(g=>[g.id,{version:g.version,included:draft.memberships[g.id]?.included ?? g.field_ids.includes(selected?.id)}]));
          draft.confirmed=false; draft.confirmationTouched=true;
        }
        if(kind === "groups") draft.field_ids=draft.field_ids.filter(id=>catalog.fields.some(f=>f.id===id && f.person_id===draft.person_id));
        conflict=null; usage=null; changed=true; draw(); loadUsage();
        if(kind === "fields") for(const [id,m] of Object.entries(draft.memberships)) if(m.included) loadMemberUsage(id);
      });
    }
    if (deleting && usage) {
      detail.append(el("p", text("deleteHelp")));
      line(detail, "values", usage.fields?.length || 0);
      const confirm = button(detail, "deleteConfirm", "library-delete-confirm", remove); confirm.className="danger";
      button(detail, "back", "library-delete-back", () => { deleting=false; drawDetail(); });
    }
  }
  async function loadMemberUsage(id) {
    const version=epoch;
    memberUsage[id]=null; drawUsage();
    try { const result=await request(`/api/library/groups/${id}/usage`); if(version!==epoch) return; memberUsage[id]=result; drawUsage(); }
    catch(error) {
      if(version!==epoch) return;
      say(error.status===401 ? "session" : "error");
      if(error.status===404) { try { await loadConflict(); } catch { /* Retry remains available. */ } }
      drawUsage();
    }
  }
  async function loadConflict() {
    const version=epoch, currentKind=kind;
    const latest=await request("/api/identity-catalog?include_values=1");
    if(version!==epoch || !editing || !draft) return;
    const item=selected && latest[currentKind].find(v=>v.id===selected.id);
    conflict={item:item || null,catalog:latest}; drawDetail();
  }
  function drawUsage() {
    const panel=detail?.querySelectorAll("*");
    const parent=panel && Array.from(panel).find(e=>e.id==="library-usage");
    if(!parent) return;
    parent.replaceChildren();
    if(selected && !usage) { for(const node of panel) if(["library-save","library-save-another"].includes(node.id)) node.disabled=true; parent.append(el("p",text("loading"))); button(parent,"retry","library-usage-retry",loadUsage); return; }
    for (const id of ["library-save", "library-save-another"]) {
      const saveButton=Array.from(panel).find(e=>e.id===id);
      if(saveButton) saveButton.disabled=busy || (selected && !usage) || Object.values(memberUsage).some(v=>v===null);
    }
    for(const [id,result] of Object.entries(memberUsage)) if(result===null) {
      line(parent,"membership",catalog.groups.find(g=>g.id===id)?.name || text("missingData"));
      button(parent,"retry",`library-usage-retry-${id}`,()=>loadMemberUsage(id));
    }
    const tasks=new Map((usage?.tasks || []).map(t=>[t.id,t]));
    for(const result of Object.values(memberUsage)) for(const task of result?.tasks || []) tasks.set(task.id,task);
    line(parent,"used",tasks.size);
    for(const task of tasks.values()) parent.append(el("p",`${task.title} · ${task.revision}`));
    line(parent,"groupsAffected",`${usage?.groups.length || 0} · ${(usage?.groups || []).map(g=>g.name).join(" · ")}`);
    parent.append(el("p",text("stale")));
  }
  async function reveal() {
    if(revealed !== null) { epoch++; revealed=null; drawDetail(); return; }
    const version=epoch, revealVersion=++revealEpoch;
    try {
      const result=await request(`/api/library/fields/${selected.id}/reveal`,{});
      if(version!==epoch || revealVersion!==revealEpoch || editing || !kind) return;
      if(result.version !== selected.version) { say("conflict"); return; }
      revealed=result.value; drawDetail();
    } catch(error) { if(version===epoch) { revealed=null; drawDetail(); say(error.status===401 ? "session":"error"); } }
  }
  function invalidate() {
    editVersion++; snapshot=null; startKey=null; validated=false; $("confirm-check").checked=false; updateButtons();
  }
  async function save(another = false) {
    if(busy) return;
    if ((selected && view !== "values" && !usage) || Object.values(memberUsage).some(v=>v===null)) { say("loading"); return; }
    const version=epoch, person=draft.person_id, savedKind=kind;
    const valueChanged = selected ? Boolean(draft.value) && draft.value !== (draft.originalValue ?? "") : Boolean(draft.value);
    if (kind === "fields" && !selected && !draft.value) { say("valueRequired"); return; }
    const fieldsPayload = {label:draft.label,expires_at:draft.expires_at || null,memberships:draft.memberships,confirmed:true,...(!selected ? {person_id:person,field_type:draft.field_type} : {}),...(valueChanged ? {value:draft.value} : {})};
    const payload = kind === "people" ? {display_name:draft.display_name} : kind === "groups" ? {person_id:person,name:draft.name,description:draft.description || null,search_tags:draft.search_tags,field_ids:draft.field_ids} : fieldsPayload;
    if(selected) payload.expected_version=selected.version;
    busy=true; revealed=null; say("saving"); drawDetail(); updateButtons();
    let saved;
    try {
      saved=await request(`/api/library/${kind}${selected ? "/"+selected.id : ""}`,payload,selected ? "PUT":"POST");
      if(version!==epoch) return;
      invalidate(); changed=false; editing=false; draft=null; selected=null; usage=null;
      catalog=null; catalog=await request("/api/identity-catalog?include_values=1");
      if(version!==epoch) return;
      busy=false;
      draw();
      if (savedKind === "people") { /* stay on the people list */ }
      else if (view === "values") { /* stay on the person's values list */ }
      else if (another) create({person_id:person});
      else await select(saved.id);
      say(savedKind === "people" ? "savedPerson" : savedKind === "groups" ? "savedSet" : "saved");
    } catch(error) {
      if(version!==epoch) return;
      if(saved) { busy=false; draw(); say("savedRefresh"); }
      else {
        if([409,404].includes(error.status)) { try { await loadConflict(); if(version!==epoch) return; } catch { /* Draft stays intact even when metadata reload fails. */ } }
        busy=false; drawDetail(); say(error.message==="accountChanged" ? "accountChanged" : error.status===401 ? "session" : error.status===409 ? "conflict":"error");
      }
    } finally { if(version===epoch) busy=false; updateButtons(); }
  }
  async function previewDelete() {
    if(busy) return;
    const version=++epoch;
    revealed=null; usage=null; drawDetail(); await loadUsage(); if(version!==epoch || !usage) return; if(usage.version!==selected.version) { say("conflict"); return; } deleting=true; drawDetail();
  }
  async function remove() {
    if(busy || !usage || !deleting) return;
    const version=epoch; busy=true; drawDetail(); updateButtons();
    try {
      await request(`/api/library/${kind}/${selected.id}`,{expected_version:usage.version,confirmation_token:usage.confirmation_token},"DELETE");
      if(version!==epoch) return;
      invalidate(); selected=draft=usage=null; deleting=changed=editing=false;
      catalog=null; catalog=await request("/api/identity-catalog?include_values=1");
      if(version!==epoch) return; busy=false; draw();
    } catch(error) { if(version===epoch) { busy=false; deleting=false; if(!catalog) { draw(); say("deletedRefresh"); } else { drawDetail(); say(error.status===409 ? "conflict":error.status===401 ? "session":"error"); } } }
    finally { if(version===epoch) busy=false; updateButtons(); }
  }
  return {open, openAll, select, selectPerson, setTab, closeDetail, hasChanges, reset, hideValue, translate:draw, isBusy:()=>busy, expire:()=>{ hideValue(); say("session"); }};
})();
