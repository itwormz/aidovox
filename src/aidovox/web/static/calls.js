"use strict";
// Home, the call history and the page of one saved call.
window.Calls = (() => {
  const { tr, node, button, icon, panel, info, row, fmt, langs } = window.Workspace.ui;
  const root = "/api/calls/runtime";
  const DAY = 86400000;
  // Case id → icon, colour and short name.
  const KINDS = {
    appointment: ["calendar", "accent", "Запись", "Appointment"],
    price_check: ["tag", "teal", "Цена", "Price check"],
    consultation: ["message", "violet", "Консультация", "Advice"],
    order_status: ["package", "warn", "Заказ", "Order"],
    parcel_tracking: ["package", "warn", "Посылка", "Parcel"],
    tech_support: ["wrench", "violet", "Поддержка", "Support"],
    cancel_service: ["ban", "bad", "Отключение услуги", "Cancellation"],
    lower_bill: ["dollar", "teal", "Снижение счёта", "Lower bill"],
  };
  // The same language names the voice server reports.
  const NAMES = { ru: "Russian", en: "English", es: "Spanish", uk: "Ukrainian" };
  let items = [],
    current = null,
    onWay = null, // what is loading for this screen: { key, again }; a language switch asks for it again
    filter = "all",
    wanted = "", // what is searched for, in the history and in the list next to a call
    ticket = 0;

  const locale = () => (language === "ru" ? "ru-RU" : "en-GB");
  const time = (at) => new Date(at).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
  const midnight = (at) => new Date(at).setHours(0, 0, 0, 0);
  function day(at, now = Date.now()) {
    const days = Math.round((midnight(at) - midnight(now)) / DAY);
    if (days === 0) return tr("Сегодня", "Today");
    if (days === -1) return tr("Вчера", "Yesterday");
    if (days === 1) return tr("Завтра", "Tomorrow");
    const year = new Date(at).getFullYear() === new Date(now).getFullYear() ? undefined : "numeric";
    return new Date(at).toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "long", year });
  }
  const seconds = (ms) => (ms / 1000).toLocaleString(locale(), { maximumFractionDigits: 1 }) + tr(" с", " s");
  const lasted = (s) => (s < 60 ? s + tr(" с", " s") : Math.round(s / 60) + tr(" мин", " min"));
  function tile(kind) {
    const [name, tone] = KINDS[kind] || ["phone", "accent"];
    return mark(name, tone);
  }
  function mark(name, tone) {
    const box = node("span", null, "tile tone-" + tone);
    box.append(icon(name));
    return box;
  }
  const kindName = (kind) => KINDS[kind]?.[language === "ru" ? 2 : 3];
  const titleOf = (item) => item.title || tr("Звонок без сценария", "Call without a scenario");
  // "who · scenario"; a renamed call keeps showing the scenario it came from.
  function about(item) {
    const scenario = item.scenario && item.scenario !== item.title ? item.scenario : kindName(item.case);
    return [item.recipient, scenario].filter(Boolean).join(" · ");
  }
  function outcomeBadge(item) {
    if (item.simulation) return node("span", tr("Симуляция", "Simulation") + " · " + t(item.simulation), "badge");
    const code = item.outcome?.outcome;
    return code ? node("span", outcomeText(code), ("badge " + (OUTCOME_TONES[code] || "")).trim()) : null;
  }

  async function load() {
    const [simulations, calls] = await Promise.all([
      api("/api/simulations"),
      administrator ? api(root + "/history") : [],
    ]);
    items = [
      ...simulations.map((s) => ({ ...s, key: s.id, at: s.started_at * 1000, simulation: s.state })),
      ...calls.map((c) => ({ ...c, at: c.created_at * 1000 })),
    ].sort((a, b) => b.at - a.at);
    return items;
  }
  // The last choice wins: the given check tells whether nothing else was chosen while this one loads.
  async function choose(key, again, work) {
    const mine = ++ticket,
      from = screens,
      account = currentAccount;
    onWay = { key, again };
    try {
      return await work(() => mine === ticket && from === screens && account === currentAccount);
    } finally {
      if (mine === ticket) onWay = null;
    }
  }
  function openItem(item, beside = false) {
    if (!item.simulation) return open(item.key, beside);
    return choose(item.key, () => openItem(item, beside), (wanted) => openCall(item.id, wanted));
  }

  // History ------------------------------------------------------------------
  function matches(item, words) {
    const tone = OUTCOME_TONES[item.outcome?.outcome];
    if (filter === "solved" && tone !== "ok") return false;
    if (filter === "open" && (!tone || tone === "ok")) return false;
    return !words || [titleOf(item), about(item), item.phone].join(" ").toLowerCase().includes(words);
  }
  function callRow(item) {
    const line = node("div", null, "call-row");
    const main = button("", () => openItem(item), "call-open");
    const name = node("span", null, "call-name");
    name.append(node("strong", titleOf(item)), node("small", about(item)));
    main.append(tile(item.case), name);
    const badge = outcomeBadge(item);
    if (badge) main.append(badge);
    const length = item.outcome?.seconds;
    main.append(node("span", length ? lasted(length) : "", "call-length"), node("span", time(item.at), "call-time"));
    line.append(main);
    if (!item.simulation) {
      const pencil = renameButton(() => line.replaceChildren(renameForm(item, drawHistory)));
      line.append(pencil);
    }
    return line;
  }
  function renameButton(action) {
    const pencil = button("", action, "icon-button");
    pencil.append(icon("pencil"));
    pencil.setAttribute("aria-label", tr("Переименовать", "Rename"));
    pencil.title = tr("Переименовать", "Rename");
    return pencil;
  }
  function renameForm(item, done) {
    const form = node("form", null, "rename");
    const input = node("input");
    input.value = titleOf(item);
    input.maxLength = 200;
    input.setAttribute("aria-label", tr("Название звонка", "Call name"));
    const save = node("button", tr("Сохранить", "Save"), "primary");
    form.append(input, button(tr("Отмена", "Cancel"), done), save);
    form.onsubmit = (event) => {
      event.preventDefault();
      run(async () => {
        const { title } = await api(`${root}/history/${encodeURIComponent(item.key)}/title`, { title: input.value }, "PUT");
        // The list may have been loaded anew since this call was drawn.
        for (const x of [item, ...items.filter((other) => other.key === item.key)]) x.title = title || item.scenario;
        done();
      }, save);
    };
    form.onkeydown = (event) => {
      if (event.key === "Escape") done();
    };
    setTimeout(() => input.select());
    return form;
  }
  // The filters and the calls by day, both for the history and for the list next to a call.
  function fill(list, draw, rowOf) {
    const chips = node("div", null, "chips");
    for (const [name, text] of [
      ["all", tr("Все", "All")],
      ["solved", tr("Решено", "Resolved")],
      ["open", tr("Не решено", "Not resolved")],
    ]) {
      const chip = button(
        text,
        () => {
          filter = name;
          draw();
        },
        "chip",
      );
      chip.setAttribute("aria-pressed", String(filter === name));
      chips.append(chip);
    }
    list.replaceChildren(chips);
    const words = wanted.trim().toLowerCase();
    let title = "",
      box;
    for (const item of items.filter((x) => matches(x, words))) {
      if (day(item.at) !== title) {
        title = day(item.at);
        box = node("div", null, "call-list");
        list.append(node("h2", title, "day"), box);
      }
      box.append(rowOf(item));
    }
    if (!box) list.append(info(items.length ? tr("Ничего не найдено.", "Nothing found.") : t("noRuns")));
  }
  function drawHistory() {
    wanted = $("find-call").value;
    fill($("history"), drawHistory, callRow);
  }
  // Next to an open call: two lines a call, the open one marked.
  function sideRow(item) {
    const line = button("", () => {
      if (item.key !== current || onWay) return openItem(item, true);
    }, "side-call");
    const code = item.outcome?.outcome;
    const result = item.simulation ? tr("Симуляция", "Simulation") : code ? outcomeText(code) : "";
    const lineOf = (...parts) => {
      const box = node("span", null, "side-line");
      box.append(...parts);
      return box;
    };
    line.title = titleOf(item);
    line.append(
      lineOf(node("strong", titleOf(item)), node("span", time(item.at), "call-time")),
      lineOf(node("small", item.recipient || ""), node("small", result, "side-result tone-" + ((!item.simulation && OUTCOME_TONES[code]) || "none"))),
    );
    if (item.key === current) line.setAttribute("aria-current", "true");
    return line;
  }
  // at: "same" keeps the place in the list, "chosen" also puts the keyboard on the open call, "top" shows the first found, "open" the open call.
  function drawSide(side, at = "same") {
    const [find, list] = side.children;
    side.setAttribute("aria-label", t("callsHome"));
    find.placeholder = tr("Поиск звонков", "Search calls");
    find.setAttribute("aria-label", find.placeholder);
    const place = list.scrollTop,
      focused = document.activeElement,
      inside = list.contains(focused),
      chip = inside && focused.classList.contains("chip") && focused.textContent;
    fill(list, () => drawSide(side, "top"), sideRow);
    const open = list.querySelector("[aria-current]");
    list.scrollTop = ["same", "chosen"].includes(at) ? place : at === "open" && open ? open.offsetTop - list.clientHeight / 2 : 0;
    // The list is drawn anew; the keyboard stays where it was. A row is disabled while its call loads and loses the focus.
    if (!chip && (inside || (at === "chosen" && focused === document.body))) open?.focus({ preventScroll: true });
    else if (chip) [...list.querySelectorAll(".chip")].find((x) => x.textContent === chip)?.focus();
  }
  function sideList() {
    const side = node("aside", null, "calls-side");
    const find = node("input");
    find.type = "search";
    find.value = wanted;
    find.oninput = () => {
      wanted = find.value;
      drawSide(side, "top");
    };
    side.append(find, node("div", null, "side-list"));
    return side;
  }
  const history = () => choose(null, history, async (still) => {
    const version = editVersion;
    await load();
    if (!still() || version !== editVersion) return;
    const words = $("record-panel").hidden ? "" : wanted; // back from a call: the same list
    show("history-panel");
    $("find-call").value = words;
    drawHistory();
  });

  // One call -----------------------------------------------------------------
  function facts(pairs) {
    const list = node("dl", null, "facts");
    for (const [name, value] of pairs)
      if (value != null && value !== "") list.append(node("dt", name), node("dd", value));
    return list;
  }
  function audioPanel(item) {
    const file = item.audio;
    const src = root + "/audio/" + encodeURIComponent(file.id);
    const player = node("audio");
    player.controls = true;
    player.preload = "metadata";
    player.src = src;
    player.onerror = () => {
      if (player.isConnected) note("audioError");
    };
    const download = node("a", tr("Скачать", "Download"), "text-action");
    download.href = src + "?download=true";
    download.download = "aidovox-" + file.id + ".wav";
    const remove = removal(
      file.id,
      tr("Удалить запись", "Delete recording"),
      tr("Удалить аудиозапись без возможности восстановления?", "Permanently delete this recording?"),
      () => player.pause(),
    );
    return panel(tr("Запись", "Recording"), player, row(download, remove));
  }
  function removal(id, text, question, before) {
    return button(
      text,
      async () => {
        const mine = ++ticket, // a call that is still loading does not take the place of the one in question
          from = screens,
          key = current;
        onWay = null;
        if (!(await askConfirm(question, { ok: tr("Удалить", "Delete"), danger: true }))) return;
        before?.();
        await api("/api/artifacts/" + encodeURIComponent(id), undefined, "DELETE");
        await load();
        if (mine !== ticket || from !== screens) {
          // Something was chosen meanwhile. It stays, but does not show what is gone.
          const split = $("record-panel").querySelector(".call-split");
          if (!$("history-panel").hidden) drawHistory();
          else if (split && current === key && (!onWay || onWay.key === key)) await (items.some((item) => item.key === key) ? open(key, true) : history());
          else if (split) drawSide(split.firstChild);
          return;
        }
        if (items.some((item) => item.key === current)) await open(current);
        else await history();
      },
      "text-action danger-link",
    );
  }
  function talkPanel(item, saved) {
    let turns = saved,
      shown = turns.some((turn) => turn.translation);
    const box = panel(tr("Разговор", "Conversation"));
    const body = node("div");
    const toggle = button("", async () => {
      if (!turns.some((turn) => turn.translation)) {
        turns = await api(`${root}/history/${encodeURIComponent(item.transcript_id)}/translation`, { language });
        shown = true;
      } else shown = !shown;
      draw();
    }, "chip");
    function draw() {
      const ready = turns.some((turn) => turn.translation);
      toggle.textContent = ready
        ? tr("Перевод на русский", "English translation")
        : tr("Перевести на русский", "Translate into English");
      toggle.title = ready ? "" : tr("Платный запрос к модели", "Billable model request");
      toggle.setAttribute("aria-pressed", String(ready && shown));
      body.replaceChildren(chatView(turns, { translation: shown ? language : "" }));
    }
    draw();
    const head = row(box.firstChild);
    if (turns.some((turn) => turn.text) && item.outcome?.language !== NAMES[language]) head.append(toggle);
    box.replaceChildren(
      head,
      body,
      removal(item.transcript_id, t("deleteTranscript"), t("confirmDeleteTranscript")),
    );
    return box;
  }
  let screens = 0; // a call that loads after the operator went elsewhere does not take the screen
  function leave() {
    screens += 1;
  }
  const open = (key, beside = false) => choose(key, () => open(key, beside), (still) => draw(key, beside, still));
  // After a language switch: the call that is open, or what is on its way.
  const redraw = () => (onWay ? onWay.again() : open(current, true));
  async function draw(key, beside, still) {
    await load();
    const item = items.find((x) => x.key === key && !x.simulation);
    if (!item) return false;
    const turns = item.transcript_id
      ? await api(`${root}/history/${encodeURIComponent(item.transcript_id)}?language=${language}`)
      : null;
    if (!still()) return true;
    current = key;
    // Opened from the history or from the list next to a call, the list stays as it is.
    const kept = $("record-panel").querySelector(".call-split");
    if (!kept && $("history-panel").hidden) {
      wanted = "";
      filter = "all";
    }
    const side = kept?.firstChild || sideList();
    show("record-panel");
    const back = button("", history, "text-action back");
    back.append(icon("chevron-left"), tr("Все звонки", "All calls"));
    const head = node("div", null, "call-head");
    const drawHead = () => {
      const name = node("div", null, "call-title");
      const heading = node("div", null, "call-heading");
      heading.append(node("h1", titleOf(item)), renameButton(() => name.replaceChildren(renameForm(item, () => { drawHead(); drawSide(side); }))));
      const length = item.outcome?.seconds;
      name.append(
        heading,
        info([about(item), day(item.at) + ", " + time(item.at), length && fmt(length)].filter(Boolean).join(" · ")),
      );
      head.replaceChildren(tile(item.case), name);
      const badge = outcomeBadge(item);
      if (badge) head.append(badge);
      if (item.task_id && item.scenario) head.append(button(tr("Позвонить ещё раз", "Call again"), () => again(item.task_id), "primary"));
    };
    drawHead();
    const more = node("div", null, "call-side");
    if (item.outcome) {
      const result = panel(tr("Итог", "Result"), facts(resultFacts(item.outcome)), ...window.Models.checks(item.outcome));
      result.classList.add("call-outcome");
      more.append(result);
    }
    if (item.audio) more.append(audioPanel(item));
    const scenario =
      item.task_id && item.scenario
        ? [
            button(
              tr("Открыть сценарий", "Open the scenario"),
              async () => {
                task = await api("/api/tasks/" + encodeURIComponent(item.task_id));
                editTask();
              },
              "text-action",
            ),
          ]
        : [];
    const spoken = Object.keys(NAMES).find((code) => NAMES[code] === item.outcome?.language);
    more.append(
      panel(
        tr("О звонке", "About the call"),
        facts([
          [tr("Номер", "Number"), item.phone],
          [tr("Язык", "Language"), langs[spoken] || item.outcome?.language],
          [tr("Средняя пауза", "Average pause"), item.outcome?.pause_ms && seconds(item.outcome.pause_ms)],
          [
            tr("Хранится до", "Kept until"),
            item.expires_at && new Date(item.expires_at * 1000).toLocaleDateString(locale()),
          ],
        ]),
        ...scenario,
      ),
    );
    const grid = node("div", null, "call-grid-page");
    grid.append(
      turns ? talkPanel(item, turns) : panel(tr("Разговор", "Conversation"), info(tr("Расшифровка не сохранена.", "No transcript was kept."))),
      more,
    );
    const top = [back, head];
    if (item.retry) top.push(info(retryText(item.retry)));
    const page = node("div", null, "call-page");
    page.append(...top, grid);
    if (kept) kept.lastChild.replaceWith(page);
    else {
      const split = node("div", null, "call-split");
      split.append(side, page);
      $("record-panel").replaceChildren(split);
    }
    drawSide(side, kept && beside ? "chosen" : "open");
    return true;
  }
  // A repeat opens a new review; the user still places the call.
  async function again(taskId) {
    const result = await api(`/api/tasks/${encodeURIComponent(taskId)}/preflight`, {});
    await openPreflight(result.snapshot.id);
  }

  // Home ---------------------------------------------------------------------
  function attention(calls, report, now = Date.now()) {
    const list = [];
    const offline = report?.components?.some((item) => item.state === "browser_offline");
    if (administrator && offline)
      list.push({
        icon: "cpu",
        tone: "warn",
        title: tr("Звонить пока нельзя", "Calls are not ready yet"),
        text: tr("Компьютер с моделями не подключён", "The computer with the models is not connected"),
        label: tr("Подключить", "Connect"),
        action: () => loadModels(),
      });
    else if (administrator && report && !report.can_call)
      list.push({
        icon: "list-checks",
        tone: "warn",
        title: tr("Звонить пока нельзя", "Calls are not ready yet"),
        text: tr("Закончите настройку моделей, голоса и линии", "Finish setting up the models, the voice and the line"),
        label: t("configure"),
        action: () => window.Workspace.wizard(),
      });
    const seen = new Set();
    for (const item of calls) {
      if (item.simulation || now - item.at > 7 * DAY) continue;
      const about = item.task_id || item.key;
      if (seen.has(about)) continue; // only the latest call of a scenario
      seen.add(about);
      const code = item.outcome?.outcome;
      const who = item.recipient || titleOf(item);
      if (item.retry)
        list.push({
          icon: "redo",
          tone: "bad",
          title: `${who}: ${outcomeText(item.retry.reason)}`,
          text: retryText(item.retry).split(" · ").slice(1).join(" · "),
          label: tr("Повторить", "Call again"),
          action: () => again(item.task_id),
        });
      else if (["callback_promised", "service_failure"].includes(code))
        list.push({
          icon: "phone",
          tone: code === "service_failure" ? "bad" : "warn",
          title: `${who}: ${outcomeText(code)}`,
          text: item.outcome.result?.deadline || `${day(item.at)}, ${time(item.at)}`,
          label: t("open"),
          action: () => open(item.key),
        });
    }
    return list;
  }
  function attentionRow(entry) {
    const line = node("div", null, "home-row");
    const name = node("span", null, "call-name");
    name.append(node("strong", entry.title), node("small", entry.text));
    line.append(mark(entry.icon, entry.tone), name, button(entry.label, entry.action));
    return line;
  }
  function homeRow(item, text, end, action) {
    const line = button("", action, "home-row");
    const name = node("span", null, "call-name");
    name.append(node("strong", titleOf(item)), node("small", text));
    line.append(tile(item.case), name);
    if (end) line.append(end);
    return line;
  }
  function homeList(title, all, rows, empty) {
    const box = panel(title, ...(rows.length ? rows : [info(empty)]));
    box.prepend(row(box.firstChild, button(tr("Все", "All"), all, "text-action")));
    return box;
  }
  // Confirmed or dated scenarios that have not been called since.
  function upcoming(tasks, calls, now = Date.now()) {
    const called = new Set(calls.filter((c) => !c.simulation).map((c) => c.task_id));
    const later = (task) => Date.parse(task.scheduled) > now;
    return tasks
      .filter((task) => later(task) || (task.confirmed && !called.has(task.id)))
      .sort((a, b) => (Date.parse(a.scheduled) || Infinity) - (Date.parse(b.scheduled) || Infinity));
  }
  function state(text, tone, action) {
    const item = button("", action, "home-state");
    if (tone) item.append(node("span", null, "dot tone-" + tone));
    item.append(text);
    return item;
  }
  async function home() {
    const mine = ++ticket,
      account = currentAccount;
    onWay = { key: null, again: home };
    const [tasks, calls, report] = await Promise.all([
      api("/api/tasks"),
      load(),
      api("/api/readiness").catch(() => null),
      window.Workspace.lines(),
    ]).finally(() => {
      if (mine === ticket) onWay = null;
    });
    if (mine !== ticket || account !== currentAccount) return;
    const box = $("home");
    const wanted = attention(calls, report);
    const urgent = panel(tr("Требует внимания", "Needs attention"));
    const drawUrgent = () => {
      urgent.hidden = !wanted.length;
      urgent.replaceChildren(urgent.firstChild, ...wanted.slice(0, 5).map(attentionRow));
    };
    drawUrgent();
    const planned = upcoming(tasks, calls)
      .slice(0, 4)
      .map((item) =>
        homeRow(
          item,
          item.recipient || t("taskNoTarget"),
          node("span", item.scheduled ? `${day(Date.parse(item.scheduled))}, ${time(item.scheduled)}` : tr("Готов", "Ready"), "call-time"),
          async () => {
            task = await api("/api/tasks/" + item.id);
            editTask();
          },
        ),
      );
    const recent = calls
      .slice(0, 4)
      .map((item) =>
        homeRow(item, [item.recipient, day(item.at)].filter(Boolean).join(" · "), outcomeBadge(item), () => openItem(item)),
      );
    const columns = node("div", null, "home-columns");
    columns.append(
      homeList(
        tr("Ближайшие", "Upcoming"),
        () => window.Workspace.queue("upcoming"),
        planned,
        tr("Нет запланированных звонков.", "No planned calls."),
      ),
      homeList(tr("Последние", "Recent"), history, recent, t("noRuns")),
    );
    const strip = node("div", null, "card home-states");
    const part = (name) => report?.components?.find((c) => c.component === name)?.state;
    const good = (value) => ["ready", "active"].includes(value);
    if (report) {
      const line = good(part("telephony"));
      strip.append(
        state(line ? tr("Телефония на связи", "Telephony is connected") : tr("Телефония не готова", "Telephony is not ready"), line ? "ok" : "warn", loadTelephony),
      );
      const models = ["stt", "llm", "tts"].every((name) => good(part(name)));
      strip.append(state(models ? tr("Модели готовы", "Models are ready") : tr("Модели не настроены", "Models are not set up"), models ? "ok" : "warn", loadModels));
    }
    const paused = calls.find((item) => item.outcome?.pause_ms);
    if (paused) {
      const item = state(tr("Пауза перед ответом ", "Pause before a reply "), "", loadStatus);
      item.append(node("strong", seconds(paused.outcome.pause_ms)));
      strip.append(item);
    }
    const date = new Date().toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" });
    $("home-date").textContent = date.charAt(0).toUpperCase() + date.slice(1);
    box.replaceChildren(urgent, columns, strip);
    show("home-panel");
    if (!administrator) return;
    // Providers may answer slowly; the page does not wait for them.
    const balances = await window.Balances.summary();
    if (mine !== ticket || !strip.isConnected) return;
    const toBalances = () => window.Workspace.route("balances");
    for (const source of balances) {
      const item = state(source.title + " ", source.low ? "warn" : "", toBalances);
      item.append(node("strong", source.text));
      strip.append(item);
      if (source.low)
        wanted.push({
          icon: "dollar",
          tone: "warn",
          title: `${source.title}: ${tr("мало средств", "running low")}`,
          text: tr("Осталось ", "Left: ") + source.text,
          label: t("balancesTitle"),
          action: toBalances,
        });
    }
    drawUrgent();
  }
  function reset() {
    ticket += 1;
    items = [];
    current = onWay = null;
    filter = "all";
    wanted = "";
    for (const id of ["home", "history", "record-panel"]) $(id).replaceChildren();
  }
  return {
    home,
    history,
    open,
    redraw,
    leave,
    reset,
    drawHistory,
    attention,
    upcoming,
    day,
    time,
    tile,
    mark,
    get current() {
      return current;
    },
  };
})();
