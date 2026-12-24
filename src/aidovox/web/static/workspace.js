"use strict";
window.Workspace = (() => {
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const words = {
    homeTitle: ["Главная", "Home"],
    callsHome: ["Звонки", "Calls"],
    call_not_found: ["Этого звонка больше нет. Обновите историю.", "This call no longer exists. Refresh the history."],
    // What the built-in cases report; other fields show their own name.
    result_appointment_at: ["Когда", "When"],
    result_available: ["Есть в наличии", "Available"],
    result_available_from: ["Появится", "Available from"],
    result_booking_required: ["Нужна запись", "Booking required"],
    result_bring: ["Взять с собой", "Bring"],
    result_cancellation_confirmed: ["Отключение подтверждено", "Cancellation confirmed"],
    result_commitment_months: ["Обязательство, мес.", "Commitment, months"],
    result_compensation: ["Компенсация", "Compensation"],
    result_conditions: ["Условия", "Conditions"],
    result_confirmation_number: ["Номер подтверждения", "Confirmation number"],
    result_effective_at: ["Действует с", "Effective from"],
    result_eta: ["Когда ждать", "Expected"],
    result_final_charges: ["Последний платёж", "Final charges"],
    result_location: ["Где", "Where"],
    result_new_price: ["Новая цена", "New price"],
    result_offered_times: ["Предложенное время", "Offered times"],
    result_pickup_point: ["Пункт выдачи", "Pickup point"],
    result_price: ["Цена", "Price"],
    result_recommendations: ["Советы", "Advice"],
    result_refund_due: ["К возврату", "Refund due"],
    result_resolve_by: ["Решат до", "Resolved by"],
    result_retention_offers: ["Предложили, чтобы остаться", "Offers to stay"],
    result_starts_at: ["Начало", "Starts"],
    result_status: ["Статус", "Status"],
    result_stored_until: ["Хранят до", "Stored until"],
    result_their_contact_for_questions: ["Контакт для вопросов", "Contact for questions"],
    result_ticket_number: ["Номер заявки", "Ticket number"],
    result_visit_at: ["Визит", "Visit"],
    result_visit_times: ["Время визита", "Visit times"],
    lineScenario: ["Сценарий на линии", "Scenario on the line"],
    lineScenarioHelp: [
      "По этому сценарию помощник поведёт следующий разговор. Кнопка «Позвонить» выбирает его сама, здесь его можно сменить для проверки линии.",
      "The assistant follows this scenario in the next conversation. “Call now” selects it for you; change it here only to test the line.",
    ],
    newCall: ["Новый звонок", "New call"],
    newScenario: ["Новый сценарий", "New scenario"],
    invalid_case_answers: ["Проверьте ответы в отмеченных полях", "Check the answers in the marked fields"],
    case_not_found: ["Такого кейса нет — обновите страницу", "This case no longer exists: reload the page"],
    importScenario: ["Импорт сценария", "Import scenario"],
    more: ["Ещё", "More"],
    refresh: ["Обновить", "Refresh"],
    exportScenario: ["Экспорт в YAML", "Export as YAML"],
    drafts: ["Черновики", "Drafts"],
    upcoming: ["Предстоящие", "Upcoming"],
    callHistory: ["История", "History"],
    diagnostics: ["Диагностика", "Diagnostics"],
    preferences: ["Настройки", "Settings"],
    about: ["О программе", "About"],
    peopleNav: ["Люди и данные", "People and data"],
    debug: ["Журнал реплик", "Reply log"],
    freeze: ["Стоп-кадр", "Freeze view"],
    follow: ["К последней реплике", "Follow latest"],
    recorded: ["Запись звонка", "Call recording"],
    demoTitle: ["Учебный пример", "Sample task"],
    copyTask: ["Создать копию", "Create copy"],
    wizard: ["Быстрая настройка", "Quick setup"],
    dialNow: ["Позвонить", "Call now"],
    syntheticOnly: [
      "Проверьте адресата, доступ к данным и полномочия помощника.",
      "Review the recipient, disclosure rules and assistant permissions.",
    ],
    confirmText: [
      "Я проверил эту версию сценария и разрешённые действия.",
      "I reviewed this version and the permitted actions.",
    ],
    outside_schedule: [
      "Сейчас звонить нельзя. Проверьте срок действия, дни и время в сценарии.",
      "Outside the calling window. Check the dates, days and times.",
    ],
    attempt_blocked: [
      "Проверьте сценарий и завершите активный прогон.",
      "Check the scenario and end any active simulation.",
    ],
    already_dialed: [
      "По этой проверке уже звонили. Для нового звонка проверьте сценарий ещё раз.",
      "Already dialed. Review the scenario again to place another call.",
    ],
    invalid_line: [
      "Проверьте SIP-идентификатор и исходящий номер линии.",
      "Check the SIP endpoint name and caller ID.",
    ],
    models_not_ready: [
      "Настройте модели и голос в быстрой настройке.",
      "Set up models and voice in Quick setup.",
    ],
    sip_not_ready: [
      "Нет регистрации выбранной линии. Проверьте телефонию.",
      "Selected SIP line is not registered. Check Telephony.",
    ],
    cancel_pending: [
      "Отмена ещё не подтверждена. Проверьте статус набора.",
      "Cancellation not yet confirmed. Check the dial status.",
    ],
    telnyx_unreachable: [
      "Telnyx недоступен. Проверьте соединение.",
      "Telnyx unavailable. Check your connection.",
    ],
    useScenario: ["Применить для телефонии", "Apply to telephony"],
    storage: ["Хранение", "Storage"],
    account: ["Аккаунт", "Account"],
    roleAdministrator: ["администратор", "administrator"],
    roleUser: ["пользователь", "user"],
    quickSettings: ["Быстрые настройки", "Quick settings"],
    allSettings: ["Все настройки", "All settings"],
    groupAssistant: ["Разговор", "Conversation"],
    groupConnections: ["Подключения", "Connections"],
    groupData: ["Данные", "Data"],
    groupSystem: ["Система", "System"],
    balancesTitle: ["Балансы", "Balances"],
    balancesHelp: [
      "Остатки на счетах, с которых оплачиваются звонки.",
      "What is left on the accounts that calls are paid from.",
    ],
    assistant: ["Помощник", "Assistant"],
    agents: ["Агенты (MCP)", "Agents (MCP)"],
    copied: ["Скопировано", "Copied"],
    line_unavailable: [
      "Линия недоступна. Проверьте номер и пароль SIP.",
      "Check the number and SIP password.",
    ],
    runtime_disabled: ["Голосовой сервер выключен.", "Voice server is disabled."],
    model_check_running: ["Идёт проверка модели. Повторите через несколько секунд.", "A model is being checked. Try again in a few seconds."],
    browser_endpoint_must_be_loopback_http: ["Для модели на этом компьютере нужен адрес вида http://127.0.0.1:11434/v1.", "A model on this computer needs an address like http://127.0.0.1:11434/v1."],
    source_browser: ["Этот компьютер, через вкладку", "This computer, through the tab"],
    voiceHealth_browser: ["Компьютер с моделью не подключён", "The computer with the model is not connected"],
    readinessState_browser_offline: ["компьютер не подключён", "computer not connected"],
    call_active: ["Идёт разговор. Повторите после завершения.", "Wait until the call ends."],
    conversationPolicyWarning: [
      "Приветствие произносится дословно. Оставьте его пустым для общего приветствия на начальном языке.",
      "The opening is spoken verbatim. Leave it empty for the default greeting.",
    ],
    runtimeWarning: [
      "Текстовый прогон не набирает номер. Применение сценария подключает его к голосовому серверу. «Позвонить» запускает реальный вызов после подтверждения.",
      "Simulation does not dial. Applying a scenario prepares the voice server. Call now places a real call after confirmation.",
    ],
    retentionDefaultsHelp: [
      "Правила для новых звонков задаются в настройках хранения.",
      "Defaults for future calls are set under Storage.",
    ],
  };
  for (const [k, [ru, en]] of Object.entries(words)) {
    messages.ru[k] = ru;
    messages.en[k] = en;
  }
  const root = "/api/calls/runtime",
    storagePath = "/api/artifacts/preferences";
  const node = (tag, text, cls) => {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  };
  const button = (text, action, cls) => {
    const n = node("button", text, cls);
    n.type = "button";
    n.onclick = () => run(action, n);
    return n;
  };
  const panel = (title, ...children) => {
    const n = node("div", null, "card pane");
    n.append(node("h2", title), ...children);
    return n;
  };
  const info = (text) => node("p", text, "muted");
  const details = (title, ...items) => {
    const n = node("details");
    n.append(node("summary", title), ...items);
    return n;
  };
  const row = (...items) => {
    const n = node("div", null, "spread");
    n.append(...items);
    return n;
  };
  // The buttons under a form: on the right, the main one last (see ui-guidelines.md).
  const actions = (...items) => {
    const n = node("div", null, "actions");
    n.append(...items);
    return n;
  };
  const langs = { ru: "Русский", en: "English", es: "Español", uk: "Українська" };
  let savedTasks = [],
    settingsFrom = "",
    phoneLines = [],
    prefs,
    assistant,
    tab = "upcoming",
    active = [],
    watchKey = "",
    frozen = false,
    selected = "",
    viewId = "",
    loading = false;
  const fmt = (seconds) =>
    [Math.floor(seconds / 60), seconds % 60].map((x) => String(x).padStart(2, "0")).join(":");
  const options = (control, items, value) => {
    for (const [v, label] of items) pickerOption(control, v, label);
    control.value = value;
  };
  const wizard = createSetup({ tr, node, button, row, info, panel, options, langs, home, create, lines });
  let dialingId = "";
  function reset() {
    dialingId = "";
    $("dial-strip").hidden = true;
    $("dial-strip").replaceChildren();
    $("setup-panel").replaceChildren();
    delete $("live-policy").dataset.key;
    lastCalls = [];
    lastTurns = [];
    pinned = [];
    savedTasks = [];
    phoneLines = [];
    prefs = assistant = null;
    active = [];
    watchKey = selected = viewId = "";
    frozen = false;
    for (const id of [
      "live-strip",
      "queue",
      "storage-panel",
      "assistant-panel",
      "live-header",
      "live-policy",
      "live-text",
      "traces",
      "phone-lines",
      "session-selector",
      "telephony-supervision",
      "telephony-integrations",
      "models-components",
      "voices-list",
      "diagnostics-call",
      "diagnostics-tiles",
      "live-monitor",
      "diagnostics-delays",
      "diagnostics-troubles",
      "diagnostics-calls",
      "diagnostics-links",
      "readiness",
    ])
      $(id).replaceChildren();
    window.Balances.clear($("balances"));
    window.Calls.reset();
    window.Diagnostics.reset();
    $("live-tip").value = "";
    $("live-strip").hidden = true;
  }
  function translate() {
    $("find-call").placeholder = tr("Поиск звонков", "Search calls");
    $("find-call").setAttribute("aria-label", $("find-call").placeholder);
    if (!csrf) return;
    if (viewId === "home-panel") run(home);
    else if (viewId === "history-panel") window.Calls.drawHistory();
    else if (viewId === "record-panel") run(() => window.Calls.open(window.Calls.current));
    else if (viewId === "assistant-panel" && !assistant?.edited()) run(prompts);
  }
  // The assistant's instructions are written in the interface language.
  async function promptLanguage() {
    // Another browser may have changed it, so the server decides whether there is anything to do.
    if (administrator) await api(root + "/prompts/language", { language }, "PUT");
  }
  function view(id, from = "") {
    $("live-tip").value = viewId === id ? $("live-tip").value : "";
    if (viewId === "setup-panel" && id !== "setup-panel") $("setup-panel").replaceChildren();
    viewId = id;
    if (id !== "monitor-panel") pinned = [];
    for (const name of ["home", "queue", "record", "live", "storage", "assistant", "agents", "about", "monitor", "setup", "case", "balances"])
      $(name + "-panel").hidden = id !== name + "-panel";
    const settings = [
      "setup-panel",
      "models-panel",
      "voices-panel",
      "telephony-panel",
      "assistant-panel",
      "agents-panel",
      "storage-panel",
      "about-panel",
      "balances-panel",
    ].includes(id);
    if (settings && $("rail-settings").hidden) settingsFrom = from;
    $("rail-settings").hidden = !settings;
    $("rail-main").hidden = settings;
    $("calls-heading").hidden = !["queue-panel", "history-panel"].includes(id);
    const section = settings
      ? id === "setup-panel"
        ? "wizard"
        : id.replace("-panel", "")
      : ["task-list", "editor"].includes(id)
        ? "tasks"
        : id === "library-panel"
          ? "library"
          : ["status-panel", "monitor-panel"].includes(id)
            ? "status"
            : id === "home-panel"
              ? "home"
              : "history";
    for (const n of document.querySelectorAll("#rail [data-route],#call-tabs button")) {
      const current = n.closest("#rail")
        ? section
        : id === "history-panel"
          ? "history"
          : tab;
      if (n.dataset.route === current) {
        n.setAttribute("aria-current", "page");
        // Narrow screens scroll the menu sideways; keep the open item in sight.
        if (n.offsetParent) n.scrollIntoView({ block: "nearest", inline: "nearest" });
      } else n.removeAttribute("aria-current");
    }
    if (id !== "record-panel") $("record-panel").replaceChildren(); // stops the recording
    $("find-call").value = "";
    $("live-strip").hidden = true;
    if (id === "editor") {
      $("copy-task").hidden = $("export-task").hidden = !task?.id;
      if (!task?.id) $("task-title").textContent = task.title;
    }
    if (id === "monitor-panel") {
      frozen = false;
      selected = "";
      $("freeze").textContent = t("freeze");
      refreshCallMetrics();
    }
    if (active.length) drawLive();
    window.scrollTo(0, 0);
  }
  function search() {
    if (viewId === "history-panel") return window.Calls.drawHistory();
    for (const n of $("queue").children)
      n.hidden = !n.textContent.toLowerCase().includes($("find-call").value.trim().toLowerCase());
  }
  $("find-call").oninput = search;
  function home() { return window.Calls.home(); }
  async function queue(which = "upcoming") {
    const [tasksList] = await Promise.all([api("/api/tasks"), lines()]);
    savedTasks = tasksList;
    tab = which;
    const list = $("queue");
    list.replaceChildren();
    const upcoming = tasksList
      .filter((d) => d.confirmed || Date.parse(d.scheduled) > Date.now())
      .sort((a, b) => (Date.parse(a.scheduled) || Infinity) - (Date.parse(b.scheduled) || Infinity));
    let rows = which === "drafts" ? tasksList.filter((d) => !upcoming.includes(d)) : upcoming;
    for (const d of rows) {
      const n = button(
        "",
        async () => {
          task = await api("/api/tasks/" + d.id);
          editTask();
        },
        "queue-row",
      );
      const name = node("div");
      name.append(node("strong", d.title), node("small", d.recipient));
      const when = d.scheduled ? new Date(d.scheduled).toLocaleString(language) : tr("Без даты", "No date");
      n.append(
        icon("phone-outgoing"),
        name,
        node("span", when, "muted"),
        node(
          "span",
          d.confirmed ? tr("Подтверждён", "Confirmed") : tr("Черновик", "Draft"),
          d.confirmed ? "badge info" : "badge",
        ),
        icon("chevron-right"),
      );
      list.append(n);
    }
    if (!rows.length) {
      const empty = panel(
        which === "drafts"
          ? tr("Нет черновиков", "No drafts")
          : tr("Пока нет предстоящих звонков", "No upcoming calls"),
        info(
          tr(
            "Начните с нового звонка или выберите сохранённый сценарий.",
            "Create a call or choose a saved scenario.",
          ),
        ),
        button(t("tasks"), loadTasks),
      );
      list.append(empty);
    }
    if (which === "upcoming" && tasksList.length > upcoming.length)
      list.append(
        button(
          tr("Черновики", "Drafts") + " · " + (tasksList.length - upcoming.length),
          () => queue("drafts"),
          "text-action",
        ),
      );
    show("queue-panel");
  }
  $("connection").ontoggle = () => {
    if ($("connection").open) run(renderSupervision);
  };
  // Settings replace the menu; the way back is the screen they were opened from.
  $("settings-back").onclick = () =>
    run(async () => {
      if (!(await restoreRoute(settingsFrom))) await home();
    }, $("settings-back"));
  async function route(name) {
    if (name === "settings") name = administrator ? "assistant" : "telephony";
    if (name === "wizard") await wizard();
    else if (name === "home") await home();
    else if (name === "upcoming" || name === "drafts") await queue(name);
    else if (name === "monitor") show("monitor-panel");
    else if (name === "storage") await storage();
    else if (name === "assistant") await prompts();
    else if (name === "agents") await agents();
    else if (name === "balances") {
      show("balances-panel");
      await window.Balances.render($("balances"));
    } else if (name === "about") {
      await window.About.render($("about-panel"));
      show("about-panel");
    }
    else return false;
    return true;
  }
  async function create(copy = false) {
    if (dirty || Library.hasChanges()) {
      note("unsaved");
      return;
    }
    if (copy) {
      const d = structuredClone(task.document);
      d.metadata.title += " · " + tr("Копия", "Copy");
      return openDraft(d);
    }
    const from = viewId;
    const [template, cases] = await Promise.all([
      api("/api/tasks/template"),
      api("/api/cases?locale=" + encodeURIComponent(language)),
    ]);
    const blank = () => blankDraft(structuredClone(template));
    window.Cases.render($("case-panel"), {
      cases,
      blank: () => openDraft(blank()),
      back: () => run(() => (from === "task-list" ? loadTasks() : home())),
      draft: (id, answers, { button, showErrors, current }) =>
        run(async () => {
          // A late answer must not replace a draft the user has moved on to.
          const stale = () => !current() || viewId !== "case-panel";
          try {
            const shaped = await api(`/api/cases/${encodeURIComponent(id)}/draft`, {
              document: blank(),
              answers,
              locale: language,
            });
            if (!stale()) openDraft(shaped.document);
          } catch (error) {
            if (stale()) return;
            if (error.fields) showErrors(error.fields);
            throw error;
          }
        }, button),
    });
    show("case-panel");
  }
  // An empty scenario for this installation: its owner, line, time zone and languages.
  function blankDraft(d) {
    d.metadata.title = t("newCall");
    d.metadata.tags = [];
    d.target.organization = "";
    d.target.phone_number = "";
    d.participants.caller.person_profile_id =
      catalog.people.find((p) => p.kind === "owner")?.id || catalog.people[0]?.id;
    d.objective = {
      primary: "",
      success_criteria: [tr("Получен ответ на вопрос", "Question answered")],
      acceptable_outcomes: [tr("Уточнён следующий шаг", "Next step agreed")],
    };
    d.authority.allowed_actions = ["request_information"];
    d.authority.requires_approval = ["make_commitment"];
    d.identity.ai_disclosure.text = null;
    d.context = { facts: {}, assumptions: [], unknowns: [], private_notes: "", shareable_notes: "" };
    d.disclosure = { fields: [], groups: [] };
    d.verification.fields = [];
    Object.assign(d.schedule, {
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "Etc/UTC",
      expires_at: new Date(Date.now() + 7 * 86400 * 1000).toISOString(),
    });
    Object.assign(d.schedule.allowed_window, {
      days: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
      start_local: "00:00",
      end_local: "23:59",
    });
    d.conversation.language.primary_locale = assistant?.settings.initial_language || language;
    d.conversation.language.allowed_fallback_locales = Object.keys(langs).filter(
      (k) => k !== d.conversation.language.primary_locale,
    );
    Object.assign(d.conversation, { opening: "", strategy: [], required_questions: [] });
    d.conversation.ivr.preferred_departments = [];
    d.conversation.retry.enabled = false;
    d.runtime.telephony_profile = phoneLines.find((l) => l.default)?.id || "default";
    for (const money of [d.safety.max_call_cost, d.safety.max_task_total_cost, d.authority.monetary_limit])
      Object.assign(money, { amount: 0, currency: "XXX" });
    d.safety.max_call_duration_seconds = 1800;
    d.written_followup = { mode: "disabled", channels: [], request: [], capture_promised_timeframe: false };
    d.output = { summary_language: language, fields: { status: "string" } };
    return d;
  }
  function openDraft(d) {
    task = { document: d, id: null, revision: 0, title: d.metadata.title };
    $("scenario-form").replaceChildren();
    editTask();
    invalidateDraft();
  }
  $("new-call").onclick = $("home-new-call").onclick = $("new-scenario").onclick = () => run(() => create());
  $("copy-task").onclick = () => run(() => create(true));
  // Scenario files carry no people's data and no ids from this installation (see tasks/transfer.py).
  $("export-task").onclick = () =>
    run(async () => {
      if (dirty) return note("unsaved");
      const response = await fetch(`/api/tasks/${encodeURIComponent(task.id)}/export`, { credentials: "same-origin" });
      if (!response.ok) throw Object.assign(new Error(`HTTP ${response.status}`), { status: response.status });
      const anchor = document.createElement("a");
      anchor.href = URL.createObjectURL(await response.blob());
      anchor.download = (task.title || "scenario").replace(/[\\/:*?"<>|]+/g, " ").trim() + ".yaml";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(anchor.href), 10_000);
    }, $("export-task"));
  $("import-task").onclick = () => {
    if (dirty || Library.hasChanges()) return note("unsaved");
    const picker = document.createElement("input");
    picker.type = "file";
    picker.accept = ".yaml,.yml,application/yaml,text/yaml";
    picker.onchange = () =>
      run(async () => {
        const file = picker.files?.[0];
        if (!file) return;
        try {
          task = await api("/api/tasks/import", { yaml: await file.text() });
        } catch (error) {
          if (error.status !== 422) throw error;
          const details = (error.issues || []).slice(0, 3).map((i) => `${i.path}: ${i.message}`);
          throw new Error(
            tr("Файл не подходит как сценарий", "The file is not a usable scenario") +
              (details.length ? ` (${details.join("; ")})` : ""),
          );
        }
        editTask();
      }, $("import-task"));
    picker.click();
  };
  function lineName(l) {
    return l ? l.name + " · " + l.caller_id : tr("По умолчанию", "Default");
  }
  async function lines() {
    $("connection").hidden = !administrator;
    for (const n of document.querySelectorAll('[data-admin],[data-route="monitor"]'))
      n.hidden = !administrator;
    if (!administrator) return;
    [phoneLines, prefs, assistant] = await Promise.all([
      api("/api/telephony/lines"),
      api(storagePath),
      api(root + "/prompts"),
    ]);
    const box = $("phone-lines");
    box.replaceChildren();
    for (const l of phoneLines) {
      const label = node("div");
      label.append(
        node("strong", lineName(l)),
        node(
          "small",
          [l.host, l.active ? tr("Активна", "Active") : "", l.default ? tr("По умолчанию", "Default") : ""]
            .filter(Boolean)
            .join(" · "),
        ),
      );
      const use = button(tr("Сделать основной", "Use as default"), async () => {
        await api("/api/telephony/lines/" + l.id + "/default", {});
        await loadTelephony();
      });
      use.disabled = !l.configured || (l.default && l.active);
      box.append(row(label, use));
    }
  }
  function ruleText(rule) {
    if (!rule || rule.policy === "discard_after_call") return tr("Не сохранять", "Discard");
    return rule.policy === "duration"
      ? rule.days
        ? rule.days + tr(" дн.", " days")
        : rule.ttl
      : tr("До удаления вручную", "Until deleted");
  }
  async function storage() {
    const values = await api(storagePath),
      form = node("form", null, "card pane");
    form.append(
      info(
        tr(
          "Применяется к будущим звонкам без собственных правил. Сроки уже сохранённых файлов не меняются.",
          "Applies to future calls without overrides. Existing files retain their expiry.",
        ),
      ),
    );
    const grid = node("div", null, "section-fields");
    form.append(grid);
    for (const key of ["audio", "transcript"]) {
      const r = values[key],
        name = key === "audio" ? tr("Записи звонков", "Recordings") : tr("Расшифровки", "Transcripts");
      const select = pickerControl(grid, key + "-policy", name);
      options(
        select,
        [
          ["duration", tr("Удалять через", "Delete after")],
          ["until_deleted", tr("До удаления вручную", "Until deleted")],
          ["discard_after_call", tr("Не сохранять", "Discard")],
        ],
        r.policy,
      );
      const days = pickerControl(grid, key + "-days", tr("Количество дней", "Days"), "input");
      Object.assign(days, { type: "number", min: "1", max: "3650", required: true, value: r.days });
      select.onchange = () => {
        r.policy = select.value;
        days.parentElement.hidden = days.disabled = r.policy !== "duration";
      };
      select.onchange();
      days.oninput = () => {
        if (days.validity.valid) r.days = Number(days.value);
      };
    }
    form.append(
      info(
        tr(
          "Аудио содержит голоса обоих участников без маскирования. Для записи подтвердите согласие при выборе сценария. В тексте скрываются номера и почта.",
          "Audio contains both voices without masking. Confirm consent when applying a scenario. Phone numbers and emails are masked in text.",
        ),
      ),
    );
    const save = node("button", t("save"), "primary");
    form.append(actions(save));
    form.onsubmit = (e) => {
      e.preventDefault();
      run(async () => {
        prefs = await api(storagePath, values, "PUT");
        note("prefsSaved");
      }, save);
    };
    $("storage-panel").replaceChildren(node("h1", t("storage")), form, window.Backup.card());
    show("storage-panel");
  }
  async function prompts() {
    assistant = await api(root + "/prompts");
    if (assistant.settings.text_language !== language)
      assistant = await api(root + "/prompts/language", { language }, "PUT");
    const form = node("form", null, "pane card"),
      values = structuredClone(assistant.settings);
    assistant.edited = () => JSON.stringify(values) !== JSON.stringify(assistant.settings);
    const top = node("div", null, "section-fields");
    form.append(top);
    const initial = pickerControl(
      top,
      "default-language",
      tr("Начальный язык новых звонков", "Initial language for new calls"),
    );
    options(
      initial,
      [["", tr("Язык интерфейса", "Interface language")], ...Object.entries(langs)],
      values.initial_language || "",
    );
    initial.onchange = () => (values.initial_language = initial.value || null);
    function area(parent, key, title, src = values) {
      const el = pickerControl(
        parent,
        "prompt-" + (src === values.farewells ? "bye-" : "") + key,
        title,
        "textarea",
      );
      el.rows = Math.min(18, Math.max(2, Math.ceil(src[key].length / 75), src[key].split("\n").length));
      el.value = src[key];
      el.required = true;
      el.oninput = () => (src[key] = el.value);
    }
    area(
      top,
      "base",
      tr("Базовый промпт · роль, задачи и стиль", "Base prompt · role, objectives and style"),
    );
    form.append(
      node("h2", tr("Как представиться", "How to introduce yourself")),
      info(
        tr(
          "Первая фраза звучит дословно, если сценарий не задаёт свою.",
          "Spoken verbatim unless the scenario overrides it.",
        ),
      ),
    );
    const greetings = node("div", null, "section-fields");
    form.append(greetings);
    for (const [code, label] of Object.entries(langs)) {
      area(greetings, code, label, values.greetings);
      greetings.lastElementChild.classList.add("half");
    }
    const extra = details(
      tr("Шаблоны и протокол ответа", "Templates and response format"),
      info(
        tr(
          "Сохраните переменные в фигурных скобках и поля text, end_call и dtmf. Строки с пустыми переменными пропускаются.",
          "Keep the placeholders and the text, end_call and dtmf fields. Lines with empty placeholders are omitted.",
        ),
      ),
    );
    for (const [key, ru, en] of [
      ["scenario", "Инструкции сценария", "Scenario instructions"],
      ["turn", "Формат и завершение", "Format and ending"],
      ["ivr", "Голосовое меню и кнопки", "Phone menus and keypad"],
      ["hold", "Кто на линии и ожидание", "Who answered and holds"],
      ["outcome", "Исход и итог звонка", "Call outcome and result"],
      ["survey", "Опрос о качестве: отказаться", "Satisfaction survey: decline"],
      ["survey_rate", "Опрос о качестве: оценить", "Satisfaction survey: rate"],
      ["playbook", "Типовые ситуации", "Common situations"],
      ["language", "Язык ответа", "Response language"],
      ["coach", "Подсказка оператора", "Operator note"],
      ["translate", "Перевод для оператора", "Operator translation"],
      ["fallback", "Без сценария", "Without scenario"],
      ["loopback", "Проверка голоса", "Voice test"],
    ])
      area(extra, key, tr(ru, en));
    for (const [code, label] of Object.entries(langs))
      area(
        extra,
        code,
        tr("Прощание при запрете смены языка · ", "Language mismatch closing · ") + label,
        values.farewells,
      );
    const save = node("button", t("save"), "primary");
    form.append(
      extra,
      info(
        tr(
          "После изменения инструкций нужно повторно проверить сценарии. Текущий разговор сохраняет прежние инструкции.",
          "Changes require new preflight reviews. Ongoing calls keep their current instructions.",
        ),
      ),
      actions(
        save,
        button(tr("Вернуть исходный текст", "Restore original text"), () => {
          for (const [k, v] of Object.entries(assistant.defaults)) {
            if (k === "text_language") continue;
            if (k === "initial_language") {
              initial.value = v || "";
              initial.onchange();
              continue;
            }
            for (const [key, text] of ["greetings", "farewells"].includes(k) ? Object.entries(v) : [[k, v]]) {
              const el = $("prompt-" + (k === "farewells" ? "bye-" : "") + key);
              el.value = text;
              el.oninput();
            }
          }
        }),
      ),
    );
    form.onsubmit = (e) => {
      e.preventDefault();
      run(async () => {
        const expected = assistant.defaults.scenario.match(/\{[a-z_]+\}/g);
        const missing = expected.filter((key) => !values.scenario.includes(key));
        for (const [key, required] of [
          ["turn", ["text", "end_call"]],
          ["ivr", ["dtmf", "{attempts}", "{departments}"]],
          ["hold", ['"line"', '"hold"']],
          ["outcome", ['"outcome"', "{fields}"]],
          ["survey", ['"survey"']],
          ["survey_rate", ['"survey"']],
          ["playbook", ['"alert"']],
          ["language", ["{language}"]],
          ["coach", ["{note}"]],
          ["translate", ["{language}"]],
        ])
          for (const keyName of required) if (!values[key].includes(keyName)) missing.push(keyName);
        if (missing.length) {
          extra.open = true;
          $("message").textContent =
            tr("Восстановите обязательные поля · ", "Restore the required fields · ") + missing.join(", ");
          return;
        }
        const switched = values.text_language !== language; // the form was kept for its unsaved edits
        values.text_language = language;
        assistant.settings = await api(root + "/prompts", values, "PUT");
        if (switched) await prompts();
        else assistant.edited = () => JSON.stringify(values) !== JSON.stringify(assistant.settings);
        note("prefsSaved");
      }, save);
    };
    $("assistant-panel").replaceChildren(node("h1", t("assistant")), form);
    show("assistant-panel");
  }
  function hidden(path, d) {
    const mode = d.conversation.language.when_other_language;
    return (
      (path === "schedule.not_before" && !d.schedule.not_before) ||
      path === "conversation.language.primary_locale" ||
      path === "conversation.language.allowed_fallback_locales" ||
      (path.startsWith("conversation.retry.") &&
        !path.endsWith("enabled") &&
        !d.conversation.retry.enabled) ||
      (path.startsWith("written_followup.") &&
        !path.endsWith(".mode") &&
        d.written_followup.mode === "disabled") ||
      path.startsWith("retention.explicit.audio.") ||
      (path.endsWith("transcript.content") &&
        d.retention.explicit.transcript.policy === "discard_after_call") ||
      (path.startsWith("human_control.ephemeral_input.") &&
        !path.endsWith("allow_one_time_code") &&
        !d.human_control.ephemeral_input.allow_one_time_code) ||
      (path === "identity.ai_disclosure.text" && d.identity.ai_disclosure.mode === "none") ||
      (path === "identity.representation_disclosure.text" &&
        d.identity.representation_disclosure.mode === "not_applicable") ||
      (path === "conversation.language.require_ready_voice_reference" &&
        !["manual", "ask_and_switch"].includes(mode))
    );
  }
  function preview(parent) {
    if (!administrator) return;
    const pre = node("pre");
    const fold = details(
      tr("Итоговый промпт и приветствие", "Effective prompt and opening"),
      pre,
      info(
        tr(
          "К системному сообщению добавляются последние 20 сообщений диалога и подсказки оператора. Сервер выбирает язык, проверяет лимит времени и маскирует точные совпадения запрещённых значений. Перефразирование моделью возможно.",
          "The server adds the last 20 messages and coaching notes, selects language, enforces the time limit and masks exact blocked values. The model may paraphrase.",
        ),
      ),
    );
    fold.className = "prompt-preview";
    fold.ontoggle = () => {
      if (fold.open)
        run(async () => {
          const draft = documentDraft();
          const data = await api(root + "/prompt-preview", draft);
          if (!fold.open || !fold.isConnected) return;
          pre.textContent = data.opening + "\n\n" + data.prompt;
        });
    };
    parent.append(fold);
  }
  function editor(section, parent, d) {
    if (section === "target") {
      if (!task.id && savedTasks.length) {
        const from = pickerControl(parent, "template-source", tr("Взять за основу", "Use a saved scenario"));
        options(
          from,
          [["", tr("Выбрать сценарий…", "Choose scenario…")], ...savedTasks.map((x) => [x.id, x.title])],
          "",
        );
        from.onchange = () =>
          run(async () => {
            if (!from.value) return;
            if (
              JSON.stringify(documentDraft()) !== JSON.stringify(task.document) &&
              !(await askConfirm(tr("Текущие изменения будут заменены данными выбранного сценария.", "Current changes will be replaced by the selected scenario."), { title: tr("Заменить черновик?", "Replace the draft?"), ok: tr("Заменить", "Replace") }))
            ) {
              from.value = "";
              return;
            }
            const version = editVersion;
            const source = await api("/api/tasks/" + from.value);
            if (version !== editVersion) return;
            const draft = source.document;
            draft.schedule.not_before = null;
            draft.schedule.expires_at = new Date(Date.now() + 7 * 86400 * 1000).toISOString();
            draft.metadata.title += " · " + tr("Копия", "Copy");
            task = { id: null, title: draft.metadata.title, revision: 0, document: draft };
            editTask();
            invalidateDraft();
          });
      }
      const picker = pickerControl(parent, "line-choice", tr("Откуда звоним", "Outgoing number"));
      const value = d.runtime.telephony_profile;
      options(
        picker,
        [
          [
            "default",
            tr("По умолчанию", "Default") + " · " + (phoneLines.find((l) => l.default)?.caller_id || "—"),
          ],
          ...phoneLines.map((l) => [l.id, lineName(l)]),
        ],
        value,
      );
      if (!picker.value) {
        pickerOption(picker, value, tr("Недоступная линия", "Unavailable line"));
        picker.value = value;
      }
      picker.onchange = () => applyDraft(update("runtime", "telephony_profile", picker.value));
      if (!phoneLines.length)
        parent.append(
          info(
            tr(
              "Добавьте номер в разделе «Настройки → Телефония».",
              "Add a number under Settings → Telephony.",
            ),
          ),
        );
    }
    if (section === "data")
      parent.append(
        info(
          tr(
            "Обе заметки отправляются модели. Не вводите секреты. Разрешения на персональные данные задаются отдельно.",
            "Both notes go to the model. Omit secrets. Personal data permissions are separate.",
          ),
        ),
      );
    if (section === "conversation") {
      const l = d.conversation.language;
      const primary = pickerControl(parent, "primary-language", tr("Начальный язык", "Initial language"));
      options(primary, Object.entries(langs), l.primary_locale);
      if (!primary.value) {
        pickerOption(primary, l.primary_locale, l.primary_locale);
        primary.value = l.primary_locale;
      }
      primary.onchange = () => {
        const doc = documentDraft();
        doc.conversation.language.primary_locale = primary.value;
        applyDraft(doc);
      };
      if (["ask_and_switch", "manual"].includes(l.when_other_language)) {
        const box = node("div", null, "check-row");
        box.append(info(tr("Разрешить переход на", "Allow switching to")));
        for (const [code, name] of Object.entries(langs)) {
          if (code === l.primary_locale) continue;
          const label = node("label", null, "check"),
            input = node("input");
          input.type = "checkbox";
          input.checked = l.allowed_fallback_locales.includes(code);
          input.onchange = () => {
            const doc = documentDraft(),
              current = doc.conversation.language;
            current.allowed_fallback_locales = input.checked
              ? [...current.allowed_fallback_locales, code]
              : current.allowed_fallback_locales.filter((k) => k !== code);
            applyDraft(doc);
          };
          label.append(input, name);
          box.append(label);
        }
        parent.append(box);
      }
      parent.append(
        info(
          tr("Общее приветствие · ", "Default opening · ") +
            (assistant?.settings.greetings[l.primary_locale.split("-")[0]] || "—"),
        ),
      );
    }
    if (section === "schedule") {
      const timing = pickerControl(parent, "timing", tr("Когда звонить", "Timing"));
      options(
        timing,
        [
          ["now", tr("Без отложенного старта", "No delay")],
          ["later", tr("Не раньше указанной даты", "Not before a date")],
        ],
        d.schedule.not_before ? "later" : "now",
      );
      timing.onchange = () =>
        applyDraft(
          update(
            "schedule",
            "not_before",
            timing.value === "now" ? null : new Date(Date.now() + 3600000).toISOString(),
          ),
        );
    }
    if (section === "result") {
      if (d.retention.explicit) {
        const audio = d.retention.explicit.audio;
        const policy = pickerControl(parent, "record-policy", tr("Запись звонка", "Call recording"));
        options(
          policy,
          [
            ["discard_after_call", tr("Не записывать", "Do not record")],
            ["duration", tr("Хранить указанный срок", "Keep for a duration")],
            ["until_deleted", tr("До удаления вручную", "Until deleted")],
          ],
          audio.capture ? audio.policy : "discard_after_call",
        );
        policy.onchange = () => {
          const doc = documentDraft(),
            a = doc.retention.explicit.audio;
          a.policy = policy.value;
          a.capture = a.policy !== "discard_after_call";
          a.ttl = a.policy === "duration" ? "P7D" : null;
          a.consent_policy = a.capture ? "confirmed_before_call" : null;
          applyDraft(doc);
        };
        if (audio.capture && audio.policy === "duration") {
          const ttl = pickerControl(
            parent,
            "record-ttl",
            tr("Срок записи (ISO 8601, например P7D)", "Recording TTL (ISO 8601, e.g. P7D)"),
            "input",
          );
          ttl.value = audio.ttl || "";
          ttl.onchange = () => {
            const doc = documentDraft();
            doc.retention.explicit.audio.ttl = ttl.value;
            applyDraft(doc);
          };
        }
      } else if (prefs) parent.append(info(t("recorded") + " · " + ruleText(prefs.audio)));
    }
    if (section === "target") preview(parent);
  }
  function update(group, key, value) {
    const d = documentDraft();
    d[group][key] = value;
    return d;
  }
  function review(parent, d) {
    const l = d.conversation.language;
    summaryLine(
      parent,
      tr("Исходящая линия", "Outgoing line"),
      lineName(
        phoneLines.find(
          (x) =>
            x.id === d.runtime.telephony_profile || (d.runtime.telephony_profile === "default" && x.default),
        ),
      ),
    );
    summaryLine(
      parent,
      tr("Начальный язык", "Initial language"),
      langs[l.primary_locale] || l.primary_locale,
    );
    const mode = TaskEditor.fields(d).find((x) => x.path === "conversation.language.when_other_language");
    summaryLine(
      parent,
      mode[language],
      mode.options.find((o) => o[0] === l.when_other_language)?.[language === "ru" ? 1 : 2],
    );
    for (const k of ["private_notes", "shareable_notes"])
      if (d.context[k])
        summaryLine(
          parent,
          k === "private_notes" ? tr("Только учитывать", "Private notes") : tr("Можно сообщить", "Shareable"),
          d.context[k],
        );
    if (!d.retention.explicit && prefs) {
      summaryLine(parent, t("recorded"), ruleText(prefs.audio));
      summaryLine(parent, tr("Расшифровка", "Transcript"), ruleText(prefs.transcript));
    }
    preview(parent);
  }
  async function applyScenario(id, doc) {
    const defaults = await api(storagePath);
    const a = doc?.retention?.explicit?.audio || defaults.audio;
    const record = a.capture !== false && a.policy !== "discard_after_call";
    if (
      record &&
      !(await askConfirm(
        tr(
          "Запись обоих участников включена. Подтверждаете, что согласие на запись получено? Срок хранения — ",
          "Both voices will be recorded. Confirm recording consent was obtained. Retention — ",
        ) + ruleText(a),
        { title: tr("Согласие на запись", "Recording consent"), ok: tr("Согласие получено", "Consent obtained") },
      ))
    )
      return;
    if (doc && snapshot?.id === id) await api("/api/preflights/" + id + "/confirm", {});
    await api(root + "/snapshot", { snapshot_id: id, recording_consent: record }, "PUT");
    note("applied");
    return true;
  }
  $("use-scenario").onclick = () => run(() => applyScenario(snapshot.id, task.document), $("use-scenario"));
  $("dial-now").onclick = () =>
    run(async () => {
      const id = snapshot.id,
        doc = task.document;
      await lines();
      const line = phoneLines.find(
        (x) =>
          doc.runtime.telephony_profile === x.id ||
          (doc.runtime.telephony_profile === "default" && x.default),
      );
      if (!line?.configured) throw new Error("line_unavailable");
      const number = doc.target.phone_number;
      const message = [
        doc.target.organization + " · " + number,
        tr("Откуда · ", "From · ") + lineName(line),
        tr("До ", "Up to ") +
          Math.round(doc.safety.max_call_duration_seconds / 6) / 10 +
          tr(
            " мин. Тарифы и денежные ограничения задаёт провайдер.",
            " min. Provider rates and spending limits apply.",
          ),
        await window.Balances.warning(),
      ]
        .filter(Boolean)
        .join("\n");
      if (snapshot?.id !== id || dirty) return;
      if (!(await askConfirm(message, { title: tr("Совершить платный звонок?", "Place a billable call?"), ok: tr("Позвонить", "Call") })))
        return;
      if (snapshot?.id !== id || dirty) return;
      if (!(await applyScenario(id, doc))) return;
      $("message").textContent = tr("Проверяем регистрацию линии…", "Checking SIP registration…");
      const reply = await api(root + "/dial", {
        snapshot_id: id,
        line_id: line.id,
        destination: number,
        confirm_paid_call: true,
      });
      dialingId = reply.id;
      clearMessage();
      drawDial(reply);
      await home();
    }, $("dial-now"));
  let lastDial = null;
  function drawDial(dial) {
    const box = $("dial-strip");
    if (!dial) return;
    if (dial.state === "dialing") {
      if (box.dataset.key !== dial.id || box.hidden) {
        dialingId = dial.id;
        box.dataset.key = dial.id;
        box.hidden = false;
        box.replaceChildren(
          row(
            node("strong", tr("Набираем номер…", "Dialing…")),
            button(
              tr("Отменить вызов", "Cancel call"),
              () => api(root + "/dial/" + dial.id + "/cancel", {}),
              "danger",
            ),
          ),
        );
      }
      return;
    }
    if (dialingId !== dial.id) return;
    box.hidden = true;
    if (dial.state === "connected" && !active.some((c) => c.key === dial.id)) return;
    dialingId = "";
    if (dial.state === "connected" && viewId === "home-panel") liveView(dial.id);
    else if (["failed", "cancelled", "finished"].includes(dial.state)) {
      box.hidden = false;
      const label =
        dial.state === "failed"
          ? tr(
              "Соединение не установлено. Проверьте линию и номер.",
              "No connection. Check the line and number.",
            )
          : dial.state === "cancelled"
            ? tr("Вызов отменён", "Call cancelled")
            : tr("Звонок завершён", "Call ended") +
              (dial.outcome ? " · " + outcomeText(dial.outcome) : "");
      box.replaceChildren(
        row(
          node("strong", label),
          button(tr("Закрыть", "Dismiss"), () => (box.hidden = true)),
        ),
      );
      if (dial.retry) box.append(retryView(dial.retry));
    }
  }
  async function selectSnapshot(id) {
    const selectedId = id || (await api(root + "/snapshots")).snapshots[0]?.id;
    const doc = selectedId ? (await api("/api/preflights/" + selectedId)).task.document : null;
    await applyScenario(id, doc);
  }
  async function control(c, action, text = "") {
    await api(root + "/" + encodeURIComponent(c.key) + "/control", { action, text });
    await poll();
  }
  function liveView(key) {
    if (dirty || Library.hasChanges()) {
      note("unsaved");
      return;
    }
    watchKey = key;
    // Asked on a click, so the browser shows the prompt; alerts use it in background tabs.
    if (window.Notification?.permission === "default") Notification.requestPermission().catch(() => {});
    $("live-tip").value = "";
    show("live-panel");
    drawLive();
  }
  function stateText(c) {
    const alert = openAlert(c);
    return (
      (alert ? "⚠ " + alertText(alert.code) + " · " : "") +
      (c.paused
        ? tr("На паузе", "Paused")
        : c.greeting_pending
          ? tr("Слушаем, кто ответил", "Listening to who answered")
          : c.line === "ivr"
            ? tr("Проходим голосовое меню", "In a phone menu")
            : c.line === "hold"
              ? (c.hold_alert ? "⚠ " : "") + tr("Ждём на линии ", "On hold ") + fmt(c.hold_seconds)
              : c.line === "survey"
                ? tr("Опрос о качестве", "Satisfaction survey")
                : tr("Идёт разговор", "On a call")) +
      (c.outcome ? " · " + outcomeText(c.outcome) : "") +
      " · " +
      fmt(c.elapsed) +
      (c.recording ? tr(" · Идёт запись", " · Recording") : "")
    );
  }
  function callActions(c) {
    const actions = node("div", null, "actions");
    const mine = LiveAudio.listening && LiveAudio.key === c.key;
    const [hear, speak, ...others] = [
      button(mine ? tr("Не слушать", "Stop listening") : tr("Слушать", "Listen"), () =>
        mine ? stopListening(c) : LiveAudio.listen(c.key, drawLive),
      ),
      button(
        c.takeover ? tr("Вернуть боту", "Hand back to the assistant") : tr("Говорить самому", "Speak yourself"),
        () => (c.takeover ? handBack(c) : takeOver(c)),
        c.takeover ? "primary" : "",
      ),
      button(t(c.paused ? "supervisionResume" : "supervisionPause"), () =>
        control(c, c.paused ? "resume" : "pause"),
      ),
      button(t("supervisionStop"), () => control(c, "stop"), "danger"),
    ];
    hear.prepend(icon("headphones"));
    if (!c.takeover) speak.prepend(icon("mic"));
    actions.append(hear, speak, ...others);
    return actions;
  }
  // What the buttons and the alert depend on.
  const callSignature = (c) =>
    [c.key, c.paused, c.recording, c.takeover, LiveAudio.listening, LiveAudio.talking, language, openAlert(c)?.seq].join();
  function drawLive() {
    if (viewId === "status-panel") {
      // While an earlier call is chosen, the strip leads to the one in progress.
      const past = window.LiveMonitor.draw(active, lastDial);
      if (!past || !active.length) {
        $("live-strip").hidden = true;
        return;
      }
    }
    const c = active.find((x) => x.key === watchKey) || active[0];
    const live = viewId === "live-panel";
    $("live-strip").hidden = true;
    if (!c) {
      $("live-strip").replaceChildren();
      if (live && !$("live-header").querySelector("p")) {
        $("live-header").replaceChildren(
          info(
            tr("Звонок завершён", "Call ended") +
              (lastDial?.outcome ? " · " + outcomeText(lastDial.outcome) : ""),
          ),
          button(t("callHistory"), loadHistory),
        );
        if (lastDial?.retry) $("live-header").append(retryView(lastDial.retry));
        $("live-policy").replaceChildren();
        delete $("live-policy").dataset.key;
        $("send-tip").disabled = true;
      }
      return;
    }
    const alert = openAlert(c);
    const state = stateText(c);
    const heading = c.title || tr("Телефонный звонок", "Phone call");
    if (!live) {
      $("live-strip").hidden = false;
      const strip = $("live-strip");
      if (strip.dataset.key !== c.key || !strip.firstChild) {
        strip.dataset.key = c.key;
        const open = button("", () => (viewId === "status-panel" ? window.Diagnostics.choose("") : liveView(c.key)), "return-live");
        open.append(node("span", null, "dot"), node("span"), node("strong"));
        strip.replaceChildren(open);
      }
      const [, text, action] = strip.firstChild.children;
      text.textContent = state + " · " + heading;
      action.textContent = t("open");
      return;
    }
    const current = $("live-header");
    const signature = callSignature(c);
    if (current.firstChild?.dataset.signature === signature)
      current.firstChild.querySelector("strong").textContent = "●  " + state;
    else {
      const hero = node("div", null, "live-hero");
      hero.dataset.signature = signature;
      const actions = callActions(c);
      hero.append(
        graphic.cloneNode(true),
        node("strong", "●  " + state),
        node("h2", heading),
        node("div", c.target || c.key.slice(0, 8)),
      );
      if (alert) hero.append(alertBox(c, alert));
      hero.append(actions);
      current.replaceChildren(hero);
    }
    $("send-tip").disabled = false;
    const text = $("live-text");
    // The translations themselves are part of the marker: a new target language replaces
    // them without changing how many there are.
    const translated = [c.greeting_translation, ...c.messages.map((m) => m.translation)].map((text) => text || "").join("\u0001");
    const marker = [c.key, c.messages.length, c.translation, c.partial, language, translated].join("\u0002");
    if (text.dataset.marker !== marker || !text.children.length) {
      text.dataset.marker = marker;
      const previous = text.querySelector(".chat");
      const atEnd = !previous || previous.scrollHeight - previous.scrollTop - previous.clientHeight < 40;
      const turns = c.greeting
        ? [{ role: "agent", text: c.greeting, translation: c.greeting_translation }, ...c.messages]
        : c.messages;
      const chat = chatView(turns, { translation: c.translation, partial: c.partial });
      text.replaceChildren(node("h2", tr("Разговор", "Conversation")), chat);
      chat.scrollTop = atEnd ? chat.scrollHeight : previous.scrollTop;
    }
    const policy = $("live-policy");
    if (policy.dataset.key !== c.key || policy.dataset.lang !== c.language) {
      policy.dataset.key = c.key;
      policy.dataset.lang = c.language;
      policy.replaceChildren();
      if (c.languages.length <= 1)
        policy.append(info(tr("Язык ответа · ", "Reply language · ") + (c.language || "—")));
      else {
        const select = pickerControl(policy, "live-language", tr("Язык ответа", "Response language"));
        options(
          select,
          c.languages.map((k) => [k, k]),
          c.language,
        );
        select.onchange = () => run(() => control(c, "language", select.value));
      }
    }
    drawTranslation(c);
    drawKeypad(c);
    const value = [c.prompt, ...(c.notes || [])].join("\n\n");
    if (policy.querySelector("pre")?.textContent === value) return;
    const previouslyOpen = policy.querySelector("details")?.open;
    policy.querySelector("details")?.remove();
    const pop = details(
      tr("Текущий промпт", "Current prompt"),
      node("pre", [c.prompt, ...(c.notes || [])].join("\n\n")),
    );
    pop.open = previouslyOpen;
    policy.append(pop);
  }
  const translationAsked = new Set();
  function drawTranslation(c) {
    const box = $("live-translate");
    box.hidden = !c.translation_available;
    if (!c.translation_available) return;
    const wanted = localStorage.getItem("aidovox_translation") || "";
    if (wanted && !c.translation && !translationAsked.has(c.key)) {
      translationAsked.add(c.key);
      run(() => control(c, "translate", wanted));
    }
    const signature = [c.key, c.translation, c.live_text, language].join();
    if (box.dataset.signature === signature) return;
    box.dataset.signature = signature;
    box.replaceChildren();
    box.append(
      button(
        c.live_text ? tr("Выключить текст по ходу речи", "Turn off text while speaking") : tr("Текст по ходу речи", "Text while speaking"),
        () => control(c, "live_text", c.live_text ? "off" : "on"),
      ),
    );
    const select = pickerControl(box, "live-translation", tr("Перевод для вас", "Translation for you"));
    options(select, [["", tr("Выключен", "Off")], ...Object.entries(langs)], c.translation);
    select.onchange = () =>
      run(() => {
        localStorage.setItem("aidovox_translation", select.value);
        return control(c, "translate", select.value);
      });
    box.append(
      info(
        tr(
          "Видите только вы. Перевод и текст по ходу речи — отдельные платные запросы к моделям.",
          "Only you see it. Translation and text while speaking are separate billable model requests.",
        ),
      ),
    );
  }
  // The assistant's latest request to step in, until the operator takes over or dismisses it.
  const dismissedAlerts = new Map();
  function openAlert(c) {
    const alert = c.alert;
    if (!alert || c.takeover || dismissedAlerts.get(c.key) >= alert.seq) return null;
    return alert;
  }
  function alertBox(c, alert) {
    const box = node("div", null, "live-alert");
    box.setAttribute("role", "alert");
    box.append(node("strong", "⚠ " + alertText(alert.code)));
    if (alert.note) box.append(node("p", alert.note));
    const actions = node("div", null, "actions");
    actions.append(
      button(tr("Говорить самому", "Speak yourself"), () => takeOver(c), "primary"),
      button(tr("Понятно", "Got it"), () => {
        dismissedAlerts.set(c.key, alert.seq);
        drawLive();
      }),
    );
    box.append(actions);
    return box;
  }
  // New alerts: a message, two short tones and, in a background tab, a system notification.
  const announcedAlerts = new Map();
  let baseTitle = "";
  function announce(c) {
    const alert = c.alert;
    if (!alert || announcedAlerts.get(c.key) >= alert.seq) return;
    announcedAlerts.set(c.key, alert.seq);
    if (c.takeover) return;
    const text = "⚠ " + alertText(alert.code);
    $("message").textContent = text + (c.title ? " · " + c.title : "");
    try {
      const audio = new AudioContext();
      for (const start of [0, 0.25]) {
        const tone = audio.createOscillator(), gain = audio.createGain();
        tone.frequency.value = 880;
        gain.gain.value = 0.08;
        tone.connect(gain).connect(audio.destination);
        tone.start(audio.currentTime + start);
        tone.stop(audio.currentTime + start + 0.15);
      }
      setTimeout(() => audio.close(), 1000);
    } catch {
      // Sound is a courtesy; the message and banner remain.
    }
    if (!document.hidden) return;
    baseTitle ||= document.title;
    document.title = text;
    if (window.Notification?.permission === "granted")
      new Notification("AidoVox", { body: text + (alert.note ? "\n" + alert.note : ""), tag: "aidovox-" + c.key });
  }
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && baseTitle) {
      document.title = baseTitle;
      baseTitle = "";
    }
  });
  async function takeOver(c) {
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      $("message").textContent = tr(
        "Микрофон доступен только по HTTPS или на localhost.",
        "The microphone needs HTTPS or localhost.",
      );
      return;
    }
    if (!(LiveAudio.listening && LiveAudio.key === c.key)) await LiveAudio.listen(c.key, drawLive);
    try {
      await LiveAudio.talk(true);
    } catch (error) {
      if (error.name === "AbortError") return; // handed back before the microphone started
      if (error.message === "not_listening") throw new Error("microphone_not_connected");
      if (error.message === "microphone_busy") throw error;
      throw new Error(["NotAllowedError", "SecurityError"].includes(error.name) ? "microphone_denied" : "microphone_unavailable");
    }
    // The takeover itself started on the live connection once the microphone ran.
    drawLive();
  }
  async function handBack(c) {
    await LiveAudio.talk(false);
    await control(c, "takeover", "off");
  }
  async function stopListening(c) {
    if (c.takeover) await handBack(c);
    LiveAudio.stop();
  }
  function drawKeypad(c) {
    const pad = $("live-keypad");
    pad.hidden = !c.keypad;
    const signature = [c.key, c.keypad, language].join();
    if (pad.dataset.signature === signature) return;
    pad.dataset.signature = signature;
    const keys = node("div", null, "keypad");
    for (const key of "123456789*0#") {
      const press = button(key, () => control(c, "dtmf", key));
      press.setAttribute("aria-label", t("keypad") + " " + key);
      keys.append(press);
    }
    pad.replaceChildren(node("label", t("keypad")), keys);
  }
  $("send-tip").onclick = () =>
    run(async () => {
      const txt = $("live-tip");
      if (!txt.value.trim()) return;
      const c = active.find((v) => v.key === watchKey) || active[0];
      if (c) await control(c, "coach", txt.value);
      txt.value = "";
    });
  const holdAlerted = new Set();
  async function poll() {
    // A background tab keeps polling during a call so alerts can still reach the operator.
    if (loading || !csrf || (document.hidden && !active.length && !dialingId) || !administrator) return;
    loading = true;
    try {
      const data = await api(root);
      active = data.calls;
      for (const c of active)
        if (c.hold_alert && !holdAlerted.has(c.key)) {
          holdAlerted.add(c.key);
          note("holdAlert");
        }
      for (const c of active) announce(c);
      lastDial = data.dial || lastDial;
      drawDial(data.dial);
      drawLive();
    } catch (error) {
      if (error.message !== "stale_session" && active.length) note("lost");
    } finally {
      loading = false;
    }
  }
  setInterval(poll, 1000);
  let lastCalls = [],
    lastTurns = [],
    pinned = []; // the replies of a finished call opened from its figures
  function trace(calls, turns) {
    lastCalls = calls;
    lastTurns = turns;
    if (pinned.length) turns = [...turns.filter((r) => r.session !== pinned[0].session), ...pinned];
    const select = $("session-selector"),
      ids = [...new Set([...calls.map((c) => c.key), ...turns.map((r) => r.session)])];
    const key = ids.includes(watchKey) ? watchKey : ids[0];
    const newest = (id) => turns.find((r) => r.session === id);
    if ([...select.options].map((o) => o.value).join() !== ids.join()) {
      select.replaceChildren();
      options(
        select,
        ids.map((id) => [
          id,
          (calls.find((c) => c.key === id)?.title || tr("Звонок", "Call")) +
            (newest(id) ? " · " + window.Diagnostics.moment(newest(id)) : ""),
        ]),
        key,
      );
    }
    select.value = key || "";
    select.onchange = () => {
      watchKey = select.value;
      selected = "";
      trace(calls, turns);
    };
    const list = turns.filter((r) => r.session === key),
      r = list.find((x) => x.turn === selected) || list[0],
      grid = $("traces");
    const signature = JSON.stringify([
      language,
      key,
      selected,
      list.length,
      list[0]?.timestamp,
      active.find((c) => c.key === key)?.messages?.length,
      active.find((c) => c.key === key)?.last_request?.turn,
    ]);
    if (grid.dataset.signature === signature && grid.children.length) return;
    grid.dataset.signature = signature;
    grid.replaceChildren();
    if (!r) {
      grid.append(info(t("callMetricsEmpty")));
      return;
    }
    const { split, seconds, track, legend, isLong, NAMES, STAGES } = window.Diagnostics;
    const times = split(r),
      scale = Math.max(...list.map((x) => split(x).pause)),
      main = panel(tr("Реплика № ", "Reply #") + r.turn);
    const total = node("strong", seconds(times.pause), isLong(times.pause) ? "long" : "");
    main.querySelector("h2")?.append(" · ", total);
    for (const stage of STAGES) {
      const line = node("div", null, "stage"),
        label = node("div", NAMES[stage]()),
        only = { ...Object.fromEntries(STAGES.map((name) => [name, 0])), [stage]: times[stage] };
      if (r.profiles?.[stage]?.model) label.append(node("small", r.profiles[stage].model));
      line.append(label, track(only, times.pause), node("strong", seconds(times[stage])));
      main.append(line);
    }
    main.append(
      info(
        tr(
          "Время от последнего слова собеседника до первого звука ответа. Передача по сети не входит.",
          "Time from the other side's last word to the first sound of the reply, without network delivery.",
        ),
      ),
    );
    const history = panel(tr("Реплики звонка", "Replies in this call"), legend()),
      buttons = node("div", null, "turns");
    list.forEach((x) => {
      const b = button(
        "",
        () => {
          watchKey = key;
          selected = x === list[0] ? "" : x.turn; // the latest one keeps following the call
          trace(calls, turns);
        },
        x === r ? "turn chosen" : "turn",
      );
      b.append(
        node("span", "№ " + x.turn),
        track(split(x), scale),
        node("strong", seconds(split(x).pause), isLong(split(x).pause) ? "long" : ""),
      );
      buttons.append(b);
    });
    history.append(buttons);
    grid.append(history, main);
    const match = active.find((c) => c.key === key)?.messages;
    const audio = panel(tr("Звук", "Audio"));
    for (const [name, value] of [
      [tr("Фраза собеседника", "The other side's phrase"), seconds(r.utterance_audio_ms)],
      [tr("Ответ помощника", "The assistant's reply"), seconds(r.reply_audio_ms)],
      [tr("Тишина, после которой фраза закончена", "Silence that ends a phrase"), seconds(r.vad_silence_target_ms)],
      [tr("Порог громкости речи", "Speech loudness threshold"), r.vad_rms_threshold],
      [tr("Частота звука ответа", "Reply sample rate"), r.output_rate_hz / 1000 + tr(" кГц", " kHz")],
    ])
      summaryLine(audio, name, value);
    const transcript = panel(
      tr("Речь и ответ", "Speech and response"),
      info(new Date(r.timestamp * 1000).toLocaleString(language)),
    );
    if (match) {
      for (const line of match.filter((m) => m.turn === r.turn)) summaryLine(transcript, speakerLabel(line), turnText(line));
    } else transcript.append(button(t("callHistory"), loadHistory));
    const last = active.find((c) => c.key === key)?.last_request;
    if (last?.turn === r.turn)
      transcript.append(
        details(
          tr("Последний запрос модели", "Last model request"),
          node("pre", JSON.stringify(last.messages, null, 2)),
        ),
      );
    grid.append(transcript, audio);
  }
  $("freeze").onclick = () => {
    frozen = !frozen;
    $("freeze").textContent = frozen ? t("supervisionResume") : t("freeze");
    if (!frozen) refreshCallMetrics();
  };
  async function openTurn(session, turn) {
    show("monitor-panel");
    watchKey = session;
    selected = turn;
    if (!active.some((call) => call.key === session)) {
      const found = await api(root + "/timings/" + encodeURIComponent(session));
      if (watchKey !== session || viewId !== "monitor-panel") return;
      pinned = found;
    }
    trace(lastCalls, lastTurns);
  }
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "19");
    svg.setAttribute("height", "19");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.innerHTML = icons[name];
    return svg;
  }
  const icons = {
    phone:
      '<path d="M13.832 16.568a1 1 0 0 0 1.213-.303l.355-.465A2 2 0 0 1 17 15h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2A18 18 0 0 1 2 4a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v3a2 2 0 0 1-.8 1.6l-.468.351a1 1 0 0 0-.292 1.233 14 14 0 0 0 6.392 6.384" />',
    files:
      '<path d="M15 2h-4a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V8" />\n  <path d="M16.706 2.706A2.4 2.4 0 0 0 15 2v5a1 1 0 0 0 1 1h5a2.4 2.4 0 0 0-.706-1.706z" />\n  <path d="M5 7a2 2 0 0 0-2 2v11a2 2 0 0 0 2 2h8a2 2 0 0 0 1.732-1" />',
    users:
      '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />\n  <path d="M16 3.128a4 4 0 0 1 0 7.744" />\n  <path d="M22 21v-2a4 4 0 0 0-3-3.87" />\n  <circle cx="9" cy="7" r="4" />',
    activity:
      '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2" />',
    settings:
      '<path d="M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915" />\n  <circle cx="12" cy="12" r="3" />',
    plus: '<path d="M5 12h14" />\n  <path d="M12 5v14" />',
    "phone-outgoing":
      '<path d="m16 8 6-6" />\n  <path d="M22 8V2h-6" />\n  <path d="M13.832 16.568a1 1 0 0 0 1.213-.303l.355-.465A2 2 0 0 1 17 15h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2A18 18 0 0 1 2 4a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v3a2 2 0 0 1-.8 1.6l-.468.351a1 1 0 0 0-.292 1.233 14 14 0 0 0 6.392 6.384" />',
    house: '<path d="M15 21v-8a1 1 0 0 0-1-1h-4a1 1 0 0 0-1 1v8" /><path d="M3 10a2 2 0 0 1 .709-1.528l7-6a2 2 0 0 1 2.582 0l7 6A2 2 0 0 1 21 10v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />',
    calendar: '<path d="M8 2v4M16 2v4M3 10h18" /><rect width="18" height="18" x="3" y="4" rx="2" />',
    tag: '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z" /><circle cx="7.5" cy="7.5" r=".5" fill="currentColor" />',
    package: '<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z" /><path d="M12 22V12M3.29 7 12 12l8.71-5M7.5 4.27l9 5.15" />',
    wrench: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94z" />',
    ban: '<circle cx="12" cy="12" r="10" /><path d="m4.9 4.9 14.2 14.2" />',
    redo: '<path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" /><path d="M21 3v5h-5" />',
    pencil: '<path d="M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z" /><path d="m15 5 4 4" />',
    "chevron-right": '<path d="m9 18 6-6-6-6" />',
    "chevron-left": '<path d="m15 18-6-6 6-6" />',
    cpu: '<rect width="16" height="16" x="4" y="4" rx="2" /><rect width="6" height="6" x="9" y="9" rx="1" /><path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2" />',
    dollar: '<circle cx="12" cy="12" r="10" /><path d="M16 8h-6a2 2 0 1 0 0 4h4a2 2 0 1 1 0 4H8" /><path d="M12 18V6" />',
    headphones: '<path d="M3 14h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a9 9 0 0 1 18 0v7a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3" />',
    mic: '<path d="M12 19v3" /><path d="M19 10v2a7 7 0 0 1-14 0v-2" /><rect x="9" y="2" width="6" height="13" rx="3" />',
    message: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />',
    database: '<ellipse cx="12" cy="5" rx="9" ry="3" /><path d="M3 5v14a9 3 0 0 0 18 0V5" /><path d="M3 12a9 3 0 0 0 18 0" />',
    "list-checks": '<path d="m3 17 2 2 4-4M3 7l2 2 4-4M13 6h8M13 12h8M13 18h8" />',
    plug: '<path d="M12 22v-5M9 8V2M15 8V2M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z" />',
    dots: '<circle cx="12" cy="5" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="12" cy="19" r="1" />',
    copy: '<rect width="14" height="14" x="8" y="8" rx="2" /><path d="M4 16a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2" />',
    external: '<path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />',
    grip: '<circle cx="9" cy="5" r="1" /><circle cx="9" cy="12" r="1" /><circle cx="9" cy="19" r="1" /><circle cx="15" cy="5" r="1" /><circle cx="15" cy="12" r="1" /><circle cx="15" cy="19" r="1" />',
    clock: '<circle cx="12" cy="12" r="10" /><path d="M12 6v6l4 2" />',
    trash: '<path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M10 11v6M14 11v6" />',
    info: '<circle cx="12" cy="12" r="10" /><path d="M12 16v-4M12 8h.01" />',
  };
  function wave() {
    const svg = icon("activity");
    svg.setAttribute("class", "wave");
    svg.setAttribute("viewBox", "0 0 600 240");
    svg.setAttribute("preserveAspectRatio", "none");
    let paths = "";
    for (let i = 0; i < 32; i++) {
      const u = i / 31,
        coords = [];
      for (let x = 0; x <= 600; x += 4) {
        const v = x / 600,
          a = 14 + 62 * Math.exp(-(((v - 0.63) / 0.255) ** 2)) + 31 * Math.exp(-(((v - 0.97) / 0.14) ** 2));
        const y =
          120 +
          a * (0.76 * Math.sin(13 * v + 2.55 * u - 0.2) + 0.32 * Math.sin(20 * v - 3 * u + 0.6)) +
          (u - 0.5) * 18;
        coords.push(x + "," + y.toFixed(1));
      }
      paths += `<polyline points="${coords.join(" ")}" stroke="url(#sound)" stroke-width=".95" opacity=".65"/>`;
    }
    svg.innerHTML =
      '<defs><linearGradient id="sound"><stop stop-color="#b6bcff" stop-opacity="0"/><stop offset=".35" stop-color="#a1a1ff"/><stop offset=".74" stop-color="#6df7ff"/><stop offset="1" stop-color="#cdceff"/></linearGradient></defs>' +
      paths;
    return svg;
  }
  const graphic = wave();
  document.querySelectorAll("[data-icon]").forEach((b) => b.prepend(icon(b.dataset.icon)));
  messages.ru.supervisionScenario = "Сценарий для телефонии";
  messages.ru.supervisionStop = "Завершить";
  messages.ru.prefsSaved = "Настройки сохранены.";
  messages.en.prefsSaved = "Settings saved.";
  messages.ru.applied = "Сценарий выбран. Номер не набран.";
  messages.en.applied = "Scenario selected. No number dialed.";
  messages.ru.audioError = "Не удалось воспроизвести запись. Обновите историю.";
  messages.en.audioError = "Playback failed. Refresh history.";
  // Agents (MCP): keys, connection snippets, command journal, and dial requests from agents.
  const AGENT_SCOPES = [
    ["tasks:read", "видеть сценарии, линии и список людей без их данных", "see scenarios, lines and the list of people without their data"],
    ["tasks:write", "готовить черновики сценариев", "prepare scenario drafts"],
    ["calls:start", "просить вас позвонить", "ask you to place a call"],
    ["calls:control", "подсказывать в разговоре и останавливать звонок", "coach during a call and stop it"],
    ["reports:read", "читать расшифровку и итог звонка", "read the transcript and the result"],
  ];
  // Names for the log; polling and claiming calls keep their technical names.
  const AGENT_TOOLS = {
    get_call_brief: ["Прочитал инструкцию", "Read the brief"],
    get_readiness: ["Проверил готовность к звонкам", "Checked readiness for calls"],
    list_phone_lines: ["Посмотрел линии", "Looked at the lines"],
    list_people_and_data: ["Посмотрел список людей", "Looked at the list of people"],
    list_call_tasks: ["Посмотрел сценарии", "Looked at the scenarios"],
    get_call_task: ["Открыл сценарий", "Opened a scenario"],
    list_call_cases: ["Посмотрел типовые звонки", "Looked at the call types"],
    draft_call_from_case: ["Подготовил сценарий", "Prepared a scenario"],
    draft_call_task: ["Подготовил сценарий", "Prepared a scenario"],
    create_call_task: ["Создал сценарий", "Created a scenario"],
    update_call_task: ["Изменил сценарий", "Changed a scenario"],
    validate_call_task: ["Проверил сценарий", "Checked a scenario"],
    get_preflight: ["Открыл проверку перед звонком", "Opened the review before a call"],
    request_dial: ["Попросил позвонить", "Asked to place a call"],
    get_dial_request: ["Узнал ответ на просьбу", "Checked the answer to the request"],
    start_call: ["Начал звонок", "Started a call"],
    get_call_status: ["Посмотрел ход звонка", "Checked the call"],
    coach_call: ["Подсказал в разговоре", "Coached the call"],
    hangup_call: ["Остановил звонок", "Stopped the call"],
    get_call_result: ["Прочитал итог звонка", "Read the call result"],
  };
  const MCP_PACKAGE = "git+https://github.com/itwormz/aidovox";
  function coreOrigin() {
    const loopback = /^(127\.|\[::1\]|localhost)/.test(location.hostname);
    return loopback ? location.origin.replace("localhost", "127.0.0.1") : "http://127.0.0.1:" + (location.port || "4185");
  }
  function snippet(text) {
    const copy = keyAction("copy", tr("Копировать", "Copy"), async () => {
      await navigator.clipboard.writeText(text);
      note("copied");
    });
    const box = node("div", null, "snippet-box");
    box.append(node("pre", text, "snippet"), copy);
    return box;
  }
  function step(number, title, ...content) {
    const body = node("div"), box = node("div", null, "connect-step");
    body.append(node("strong", title), ...content);
    box.append(node("span", number, "tile tone-accent"), body);
    return box;
  }
  function connectionSteps(token) {
    const url = coreOrigin(),
      keyFile = "~/.config/aidovox/mcp.key",
      place = node("div"),
      chips = node("div", null, "chips");
    const clients = {
      "Claude Code": `claude mcp add aidovox \\\n  -e AIDOVOX_MCP_CORE_URL=${url} \\\n  -e AIDOVOX_MCP_KEY_FILE=${keyFile} \\\n  -- uvx --from ${MCP_PACKAGE} aidovox-mcp`,
      Codex: `[mcp_servers.aidovox]\ncommand = "uvx"\nargs = ["--from", "${MCP_PACKAGE}", "aidovox-mcp"]\nenv = { AIDOVOX_MCP_CORE_URL = "${url}", AIDOVOX_MCP_KEY_FILE = "${keyFile}" }`,
    };
    const choose = (name) => {
      for (const chip of chips.children) chip.setAttribute("aria-pressed", String(chip.textContent === name));
      place.replaceChildren(
        info(name === "Codex" ? tr("Добавьте в файл ~/.codex/config.toml:", "Add to ~/.codex/config.toml:") : tr("Выполните в терминале:", "Run in a terminal:")),
        snippet(clients[name]),
      );
    };
    for (const name of Object.keys(clients)) chips.append(button(name, () => choose(name), "chip"));
    choose("Claude Code");
    return [
      step(
        "1",
        tr("Сохраните ключ на компьютере с агентом", "Save the key on the agent's computer"),
        info(tr("Команда положит ключ в файл, который видите только вы.", "The command puts the key in a file only you can read.")),
        snippet(`mkdir -p ~/.config/aidovox && (umask 077; printf '%s' '${token || tr("<ваш ключ>", "<your key>")}' > ${keyFile})`),
      ),
      step("2", tr("Добавьте AidoVox в агента", "Add AidoVox to the agent"), chips, place),
      step("3", tr("Попросите агента подготовить звонок", "Ask the agent to prepare a call"), info(tr("Запрос появится здесь, и вы решите, звонить ли.", "The request appears here, and you decide whether to call."))),
    ];
  }
  const when = (value) => (value ? new Date(typeof value === "number" ? value * 1000 : value).toLocaleString(language, { dateStyle: "medium", timeStyle: "short" }) : "—");
  const DAY = 86400000;
  function keyState(key) {
    if (key.revoked_at) return ["revoked", tr("Отозван", "Revoked"), "idle"];
    const left = key.expires_at ? Date.parse(key.expires_at) - Date.now() : Infinity;
    if (left <= 0) return ["expired", tr("Истёк", "Expired"), "idle"];
    if (left < 7 * DAY) return ["soon", tr("Скоро истечёт", "Expires soon"), "warn"];
    return ["active", tr("Активен", "Active"), "ok"];
  }
  function keyDays(key) {
    if (!key.expires_at) return null;
    return Math.max(1, Math.round((Date.parse(key.expires_at) - Date.parse(key.created_at)) / DAY));
  }
  const day = (value) => new Date(value).toLocaleDateString(language, { day: "numeric", month: "long", year: "numeric" });
  function keyRow(key, ...actions) {
    const [state, label, tone] = keyState(key);
    const working = ["active", "soon"].includes(state);
    const tile = node("span", null, "tile tone-" + (state === "soon" ? "warn" : "violet"));
    tile.append(icon("plug"));
    const head = node("div", null, "agent-name"), text = node("div"), line = node("div", null, "agent-row");
    head.append(node("strong", key.name), node("span", label, "badge " + (working ? tone : "")));
    const known = AGENT_SCOPES.filter(([scope]) => key.scopes.includes(scope));
    const rights = known.length === AGENT_SCOPES.length ? tr("Все права", "All rights") : tr("Может ", "May ") + known.map(([, ru, en]) => tr(ru, en)).join(", ");
    const facts = [
      key.last_used_at ? tr("Последний раз ", "Last used ") + day(key.last_used_at) : tr("Ещё не использовался", "Not used yet"),
      key.revoked_at ? tr("отозван ", "revoked ") + day(key.revoked_at) : key.expires_at ? tr("действует до ", "valid until ") + day(key.expires_at) : tr("без срока", "no expiry"),
    ];
    text.append(head, node("p", facts.join(" · "), "muted"));
    if (working) text.append(node("p", rights, "muted"));
    line.append(tile, text, ...actions);
    return line;
  }
  function keyAction(name, label, action) {
    const item = button("", action, "icon-button");
    item.replaceChildren(icon(name));
    item.setAttribute("aria-label", label);
    item.title = label;
    return item;
  }
  async function agents(created, showForm = false) {
    const [keys, journal] = await Promise.all([api("/auth/admin/api-keys"), api("/api/agents/commands")]);
    const usable = keys.filter((k) => ["active", "soon"].includes(keyState(k)[0]));
    const stale = keys.filter((k) => !usable.includes(k));
    const createButton = button(tr("Создать ключ", "Create key"), () => {
      form.hidden = false;
      createButton.hidden = true;
      name.focus();
    }, "primary");
    const header = node("div", null, "spread");
    header.append(node("h1", t("agents")), createButton);
    const intro = node(
      "p",
      tr(
        "Claude Code, Codex или другой агент может подготовить звонок за вас. Набрать номер без вашего согласия он не сможет.",
        "Claude Code, Codex or another agent can prepare a call for you. It cannot dial without your consent.",
      ),
      "muted",
    );
    const parts = [header, intro];
    if (created) {
      parts.push(
        panel(
          tr("Ключ создан · ", "Key created · ") + created.name,
          node(
            "p",
            tr(
              "Ключ показывается один раз. Скопируйте его сейчас.",
              "The key is shown once. Copy it now.",
            ),
            "notice",
          ),
          snippet(created.token),
          ...connectionSteps(created.token),
        ),
      );
    }
    const form = node("form", null, "card pane");
    form.hidden = !showForm && usable.length > 0;
    form.append(node("h2", tr("Новый ключ", "New key")));
    const grid = node("div", null, "section-fields");
    const name = pickerControl(grid, "agent-key-name", tr("Название", "Name"), "input");
    name.value = "Claude Code";
    name.required = true;
    const expiry = pickerControl(grid, "agent-key-expiry", tr("Срок действия", "Expires"));
    options(
      expiry,
      [
        ["30", tr("30 дней", "30 days")],
        ["90", tr("90 дней", "90 days")],
        ["365", tr("1 год", "1 year")],
        ["", tr("Бессрочно", "Never")],
      ],
      "90",
    );
    const scopes = node("div", null, "scope-list");
    scopes.append(node("strong", tr("Что можно агенту", "What the agent may do")));
    for (const [scope, ru, en] of AGENT_SCOPES) {
      const label = node("label", null, "check"),
        input = node("input");
      input.type = "checkbox";
      input.value = scope;
      input.checked = true;
      const words = tr(ru, en);
      label.append(input, words[0].toUpperCase() + words.slice(1));
      scopes.append(label);
    }
    const save = node("button", tr("Создать ключ", "Create key"), "primary");
    const buttons = actions(save);
    if (usable.length)
      buttons.prepend(
        button(tr("Отмена", "Cancel"), () => {
          form.hidden = true;
          createButton.hidden = false;
        }),
      );
    createButton.hidden = !form.hidden;
    form.append(grid, scopes, buttons);
    form.onsubmit = (e) => {
      e.preventDefault();
      run(async () => {
        const chosen = [...scopes.querySelectorAll("input:checked")].map((x) => x.value);
        if (!chosen.length) throw new Error("invalid_request");
        const payload = { name: name.value.trim(), scopes: chosen };
        if (expiry.value) payload.expires_in_days = Number(expiry.value);
        await agents(await api("/auth/admin/api-keys", payload));
      }, save);
    };
    parts.push(form);
    const list = panel(tr("Ключи", "Keys"));
    if (!usable.length) list.append(info(tr("Ключей пока нет. Создайте первый, чтобы подключить агента.", "No keys yet. Create one to connect an agent.")));
    for (const key of usable)
      list.append(
        keyRow(
          key,
          keyAction("redo", tr("Заменить ключ: ", "Replace key: ") + key.name, async () => {
            const ask = tr("Для «", "A new key for “") + key.name + tr("» будет выпущен новый ключ. Старый сразу перестанет работать, его нужно заменить у агента.", "” will be issued. The old one stops working at once; replace it in the agent.");
            if (!(await askConfirm(ask, { title: tr("Заменить ключ?", "Replace key?"), ok: tr("Заменить", "Replace") }))) return;
            const payload = { name: key.name, scopes: key.scopes };
            const days = keyDays(key);
            if (days) payload.expires_in_days = days;
            const fresh = await api("/auth/admin/api-keys", payload);
            await api("/auth/admin/api-keys/" + key.id, null, "DELETE");
            await agents(fresh);
          }),
          keyAction("trash", tr("Отозвать ключ: ", "Revoke key: ") + key.name, async () => {
            const ask = tr("Агент с ключом «", "The agent using “") + key.name + tr("» сразу потеряет доступ.", "” loses access immediately.");
            if (!(await askConfirm(ask, { title: tr("Отозвать ключ?", "Revoke key?"), ok: tr("Отозвать", "Revoke"), danger: true }))) return;
            await api("/auth/admin/api-keys/" + key.id, null, "DELETE");
            await agents();
          }),
        ),
      );
    if (stale.length) {
      const old = details(tr("Отозванные и истёкшие: ", "Revoked and expired: ") + stale.length, ...stale.map((key) => keyRow(key)));
      old.classList.add("more");
      list.append(old);
    }
    parts.push(list);
    if (!created) {
      const how = details(tr("Как подключить агента", "How to connect an agent"), ...connectionSteps());
      how.className = "card pane";
      how.open = !usable.length;
      parts.push(how);
    }
    if (journal.commands.length) {
      const log = panel(tr("Что делали агенты", "What agents did"));
      for (const c of journal.commands) {
        const line = node("div", null, "log-row"), text = node("div", null, "call-name");
        text.append(node("span", AGENT_TOOLS[c.tool] ? tr(...AGENT_TOOLS[c.tool]) : c.tool), node("small", c.key_name || "—"));
        line.append(text, node("span", when(c.created_at), "call-time"), node("span", c.outcome === "ok" ? tr("Готово", "Done") : tr("Отказ", "Refused"), "badge " + (c.outcome === "ok" ? "ok" : "warn")));
        line.title = c.outcome;
        log.append(line);
      }
      parts.push(log);
    }
    $("agents-panel").replaceChildren(...parts);
    show("agents-panel");
  }
  let agentPoll = 0;
  async function agentRequests(force = false) {
    if (!administrator || !csrf || document.hidden) return;
    if (!force && agentPoll++ % 5) return;
    const box = $("agent-requests");
    const { requests } = await api("/api/agents/dial-requests");
    box.hidden = !requests.length;
    box.replaceChildren(
      ...requests.map((r) => {
        const card = node("div", null, "card agent-request");
        const text = node("div");
        text.append(
          node("strong", tr("Агент просит позвонить", "Agent asks to place a call") + (r.agent ? " · " + r.agent : "")),
          node("small", [r.title, r.organization, r.phone_number].filter(Boolean).join(" · ")),
        );
        if (r.reason) text.append(node("small", r.reason));
        card.append(
          text,
          row(
            button(tr("Проверить и позвонить", "Review and call"), () => {
              location.hash = "#preflight-" + r.snapshot_id;
            }, "primary"),
            button(tr("Отклонить", "Reject"), async () => {
              await api("/api/agents/dial-requests/" + r.request_id + "/reject", {});
              await agentRequests(true);
            }),
          ),
        );
        return card;
      }),
    );
  }
  setInterval(() => agentRequests().catch(() => {}), 1000);
  translate();
  document.querySelectorAll("[data-i18n]").forEach((e) => (e.textContent = t(e.dataset.i18n)));
  function routeName(id) {
    if (id === "home-panel" || id === "live-panel") return "home";
    if (id === "queue-panel") return tab;
    if (id === "setup-panel") return "wizard";
    if (["storage-panel", "assistant-panel", "agents-panel", "about-panel", "monitor-panel", "balances-panel"].includes(id)) return id.replace("-panel", "");
    return null;
  }
  return {
    ui: { tr, node, button, icon, panel, info, row, actions, fmt, langs },
    home,
    queue,
    wizard,
    routeName,
    view,
    reset,
    route,
    lines,
    editor,
    hidden,
    review,
    trace,
    translate,
    promptLanguage,
    openTurn,
    live: {
      draw: drawLive,
      state: stateText,
      actions: callActions,
      signature: callSignature,
      alert: (c) => openAlert(c) && alertBox(c, openAlert(c)),
      control,
      open: liveView,
    },
    selectSnapshot,
    get frozen() {
      return frozen;
    },
  };
})();

/* 

ISC License
Copyright (c) 2026 Lucide Icons and Contributors

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

---

The following Lucide icons are derived from the Feather project:

airplay, alert-circle, alert-octagon, alert-triangle, aperture, arrow-down-circle, arrow-down-left, arrow-down-right, arrow-down, arrow-left-circle, arrow-left, arrow-right-circle, arrow-right, arrow-up-circle, arrow-up-left, arrow-up-right, arrow-up, at-sign, calendar, cast, check, chevron-down, chevron-left, chevron-right, chevron-up, chevrons-down, chevrons-left, chevrons-right, chevrons-up, circle, clipboard, clock, code, columns, command, compass, corner-down-left, corner-down-right, corner-left-down, corner-left-up, corner-right-down, corner-right-up, corner-up-left, corner-up-right, crosshair, database, divide-circle, divide-square, dollar-sign, download, external-link, feather, frown, hash, headphones, help-circle, info, italic, key, layout, life-buoy, link-2, link, loader, lock, log-in, log-out, maximize, meh, minimize, minimize-2, minus-circle, minus-square, minus, monitor, moon, more-horizontal, more-vertical, move, music, navigation-2, navigation, octagon, pause-circle, percent, plus-circle, plus-square, plus, power, radio, rss, search, server, share, shopping-bag, sidebar, smartphone, smile, square, table-2, tablet, target, terminal, trash-2, trash, triangle, tv, type, upload, x-circle, x-octagon, x-square, x, zoom-in, zoom-out

The MIT License (MIT) (for the icons listed above)

Copyright (c) 2013-present Cole Bemis

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
  */
