"use strict";
// Diagnostics: what went wrong in a call, in words, and what goes wrong most often.
window.Diagnostics = (() => {
  const AVERAGED = 20, COLUMNS = 40, KEPT = 300, DAY = 86400000;
  const TARGETS = { pause: 2000, stt: 500, llm: 900, tts: 500 }; // the pause as in telephony/issues.py
  const STAGES = ["wait", "stt", "llm", "tts"];
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const el = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  const NAMES = {
    pause: () => tr("Пауза перед ответом", "Pause before a reply"),
    wait: () => tr("Тишина после фразы", "Silence after the phrase"),
    stt: () => tr("Распознавание", "Recognition"),
    llm: () => tr("Модель", "Model"),
    tts: () => tr("Голос", "Voice"),
  };
  let chosen = "", chosenTurns = [];
  let turns = [], history = [], issues = {}, only = "", report = null;

  function seconds(ms) {
    const value = Math.round(ms / 100) / 10;
    return value.toLocaleString(language === "ru" ? "ru-RU" : "en-GB", { minimumFractionDigits: 1 }) + tr(" с", " s");
  }
  // The stages add up to the pause the other side hears: the silence that ended their phrase,
  // recognition, the model, and the voice, which takes what is left until the first sound.
  function split(turn) {
    const wait = turn.silence_ms ?? turn.vad_silence_target_ms ?? 0, work = turn.segment_to_first_pcm_ms;
    const stt = Math.min(turn.stt_ms, work), llm = Math.min(turn.llm_ms, work - stt);
    return { pause: wait + work, wait, stt, llm, tts: work - stt - llm };
  }
  const mean = (items, key) => items.reduce((sum, item) => sum + item[key], 0) / items.length;
  const isLong = (ms) => ms > TARGETS.pause;
  function state(key, ms) {
    if (ms <= TARGETS[key]) return ["ok", tr("в норме", "normal")];
    return ms <= TARGETS[key] * 2 ? ["warn", tr("медленно", "slow")] : ["bad", tr("слишком долго", "too long")];
  }
  function track(times, scale) {
    const bar = el("span", null, "track");
    for (const key of STAGES) {
      const part = el("i", null, "seg seg-" + key);
      part.style.width = (100 * times[key]) / Math.max(1, scale) + "%";
      bar.append(part);
    }
    return bar;
  }
  function legend() {
    const box = el("p", null, "seg-legend");
    for (const key of STAGES) {
      const item = el("span", NAMES[key]());
      item.prepend(el("i", null, "seg-" + key));
      box.append(item);
    }
    return box;
  }
  function moment(turn) {
    const { day, time } = window.Calls, at = turn.timestamp * 1000;
    return day(at).toLowerCase() + ", " + time(at);
  }

  // The charts cover the chosen call, or the latest replies of all calls.
  const shownTurns = () => (chosen ? chosenTurns : turns);
  function sparkline(values, key) {
    const make = (tag, attributes) => {
      const item = document.createElementNS("http://www.w3.org/2000/svg", tag);
      for (const [name, value] of Object.entries(attributes)) item.setAttribute(name, value);
      return item;
    };
    const top = Math.max(TARGETS[key] * 1.1, ...values), y = (value) => 38 - (value / top) * 36;
    const svg = make("svg", { viewBox: "0 0 100 40", preserveAspectRatio: "none", class: "spark", "aria-hidden": "true" });
    svg.append(make("line", { x1: 0, x2: 100, y1: y(TARGETS[key]), y2: y(TARGETS[key]), class: "spark-target" }));
    if (values.length > 1) {
      const points = values.map((value, index) => `${(100 * index) / (values.length - 1)},${y(value)}`).join(" ");
      svg.append(make("polyline", { points, class: "spark-line line-" + key }));
    }
    return svg;
  }
  function drawTiles() {
    const times = (chosen ? shownTurns() : turns.slice(0, AVERAGED)).map(split);
    $("diagnostics-tiles").replaceChildren(...["pause", "stt", "llm", "tts"].map((key) => {
      const box = el("div", null, "card stat"), line = el("div", null, "stat-line");
      box.append(el("span", NAMES[key](), "muted"), line);
      line.append(el("strong", times.length ? seconds(mean(times, key)) : "—"));
      if (times.length) {
        const [tone, label] = state(key, mean(times, key));
        line.append(el("span", label, "badge " + tone));
      }
      box.append(sparkline(times.map((item) => item[key]).reverse(), key));
      box.append(el("small", times.length ? tr("последняя ", "last ") + seconds(times[0][key]) + tr(" · цель до ", " · target up to ") + seconds(TARGETS[key]) : tr("цель до ", "target up to ") + seconds(TARGETS[key]), "muted"));
      return box;
    }));
  }

  function tooltip(turn, times) {
    const box = el("span", null, "tip");
    box.append(el("b", seconds(times.pause)), el("span", tr("Реплика № ", "Reply #") + turn.turn + " · " + moment(turn), "muted"));
    for (const key of STAGES) {
      const line = el("span", null, "tip-line"), name = el("span", NAMES[key]());
      name.prepend(el("i", null, "seg-" + key));
      line.append(name, el("b", seconds(times[key])));
      box.append(line);
    }
    return box;
  }
  function drawDelays() {
    const shown = shownTurns().slice(0, chosen ? 120 : COLUMNS).reverse(), times = shown.map(split);
    const card = $("diagnostics-delays"), head = el("div", null, "dash-head"), plot = el("div", null, "plot"), columns = el("div", null, "columns");
    const top = Math.max(2000, Math.ceil(Math.max(0, ...times.map((item) => item.pause)) / 1000) * 1000);
    head.append(el("h2", tr("Задержка каждой реплики", "Delay of each reply")), legend());
    const every = top > 6000 ? 2000 : 1000;
    for (let at = 0; at <= top; at += every) {
      const line = el("span", seconds(at), "grid-line");
      line.style.bottom = (100 * at) / top + "%";
      plot.append(line);
    }
    const target = el("span", tr("цель ", "target ") + seconds(TARGETS.pause), "target-line");
    target.style.bottom = (100 * TARGETS.pause) / top + "%";
    plot.append(target, columns);
    shown.forEach((turn, index) => {
      const column = el("button", null, "column"), stack = el("span", null, "stack");
      column.type = "button";
      if (index && shown[index - 1].session !== turn.session) column.classList.add("first");
      if (index > shown.length / 2) column.classList.add("late");
      column.setAttribute("aria-label", `${tr("Реплика № ", "Reply #")}${turn.turn}, ${moment(turn)}: ${seconds(times[index].pause)}`);
      stack.style.height = (100 * times[index].pause) / top + "%";
      for (const key of [...STAGES].reverse()) {
        const part = el("i", null, "seg-" + key);
        part.style.flexGrow = times[index][key];
        stack.append(part);
      }
      column.append(stack, tooltip(turn, times[index]));
      column.onclick = () => run(() => window.Workspace.openTurn(turn.session, turn.turn));
      columns.append(column);
    });
    if (!shown.length) plot.append(el("p", chosen ? tr("Задержки этого звонка не сохранились", "The delays of this call were not saved") : tr("Задержки появятся с первой репликой помощника", "Delays appear with the assistant's first reply"), "plot-empty"));
    const axis = el("div", null, "plot-axis");
    if (shown.length) axis.append(el("span", moment(shown[0])), el("span", tr("новые справа · нажмите столбец, чтобы открыть реплику", "newest on the right · press a column to open the reply")), el("span", moment(shown.at(-1))));
    card.replaceChildren(head, plot, axis);
  }

  // How many events fell on each of the last seven days, today last.
  function byDay(times, now = Date.now()) {
    const today = new Date(now).setHours(0, 0, 0, 0), days = Array(7).fill(0);
    for (const at of times) {
      const back = Math.round((today - new Date(at * 1000).setHours(0, 0, 0, 0)) / DAY);
      if (back >= 0 && back < 7) days[6 - back] += 1;
    }
    return days;
  }
  // The first of the seven days byDay counts, from its midnight.
  function weekStart(now = Date.now()) {
    const day = new Date(now);
    day.setHours(0, 0, 0, 0);
    return day.setDate(day.getDate() - 6);
  }
  // Kinds from the server, the most serious first, in plain words.
  const KINDS = {
    service: () => tr("Сбой голоса или модели", "The voice or the model failed"),
    question: () => tr("Не знал, что ответить", "Did not know what to answer"),
    code: () => alertText("code"),
    holder: () => alertText("holder"),
    ai_refused: () => alertText("ai_refused"),
    unheard: () => tr("Не расслышал собеседника", "Did not hear the other side"),
    reask: () => tr("Собеседник переспрашивал", "The other side asked again"),
    repeated: () => tr("Повторял одно и то же", "Said the same thing again"),
    hurried: () => tr("Поторопился: собеседник ещё говорил", "Too early: the other side was still speaking"),
    slow: () => tr("Долго отвечал", "Was slow to reply"),
    retry: () => tr("Повторы запросов", "Repeated requests"),
    hint: () => tr("Понадобилась ваша подсказка", "Needed your hint"),
    takeover: () => tr("Вы говорили сами", "You spoke yourself"),
  };
  const WAITED = { stt: () => tr("ждал распознавание", "waiting for recognition"), llm: () => tr("ждал модель", "waiting for the model"), tts: () => tr("ждал голос", "waiting for the voice") };
  function plural(count, one, few, many) {
    const tens = count % 100, units = count % 10;
    if (units === 1 && tens !== 11) return one;
    return units > 1 && units < 5 && (tens < 12 || tens > 14) ? few : many;
  }
  const times = (count) => count + " " + (language === "ru" ? plural(count, "раз", "раза", "раз") : count === 1 ? "time" : "times");
  // One line per kind: [{ kind, text, turns, count }].
  function grouped(list) {
    return Object.keys(KINDS).flatMap((kind) => {
      const found = list.filter((issue) => issue.kind === kind);
      if (!found.length) return [];
      const stages = Object.keys(WAITED).map((stage) => [stage, found.filter((issue) => issue.stage === stage).length]).sort((a, b) => b[1] - a[1]);
      const cause = kind === "slow" && stages[0][1] ? ", " + WAITED[stages[0][0]]() : "";
      return [{ kind, text: KINDS[kind]() + cause, count: found.length, turns: found.map((issue) => issue.turn).filter((turn) => turn !== undefined) }];
    });
  }
  // The issues of one call; every press shows the next place in the conversation.
  function issueList(list, open) {
    const box = el("div", null, "issues"), rows = grouped(list);
    if (!rows.length) { box.append(el("p", tr("Проблем не замечено", "No problems noticed"), "issues-none")); return box; }
    for (const { kind, text, count, turns: places } of rows) {
      const row = el(places.length ? "button" : "div", null, "issue");
      row.dataset.kind = kind;
      row.append(el("span", text), el("strong", times(count)));
      if (places.length) {
        let next = 0;
        row.type = "button";
        row.title = tr("Показать в разговоре", "Show in the conversation");
        row.onclick = () => open(kind, places[next++ % places.length]);
      }
      box.append(row);
    }
    return box;
  }

  const newestFirst = () => history.slice().sort((a, b) => b.created_at - a.created_at);
  const isBroken = (call) => ["dropped", "service_failure"].includes(call.outcome?.outcome);
  // Problems of the last seven days: when each kind occurred. The usual three are always listed.
  function week(calls, found, now = Date.now()) {
    const recent = calls.filter((call) => call.created_at * 1000 >= weekStart(now));
    const rows = Object.keys(KINDS).map((kind) => ({ kind, times: recent.flatMap((call) => (found[call.key] || []).filter((issue) => issue.kind === kind).map(() => call.created_at)) }));
    rows.push({ kind: "broken", times: recent.filter(isBroken).map((call) => call.created_at) });
    return rows.filter((row) => row.times.length || ["slow", "retry", "broken"].includes(row.kind)).sort((a, b) => b.times.length - a.times.length);
  }
  const has = (call, kind) => (kind === "broken" ? isBroken(call) : issues[call.key]?.some((issue) => issue.kind === kind));
  const kindName = (kind) => (kind === "broken" ? tr("Звонок оборвался", "The call broke off") : KINDS[kind]());
  function drawTroubles() {
    const card = $("diagnostics-troubles"), names = el("div", null, "trouble trouble-days"), days = el("span", null, "days");
    card.replaceChildren(el("h2", tr("Проблемы за неделю", "Problems this week")));
    const rows = week(history, issues), checked = history.some((call) => issues[call.key]);
    if (!rows.some((row) => row.times.length)) {
      card.append(el("p", checked ? tr("Проблем не замечено", "No problems noticed") : tr("Подсчёт начнётся со следующего звонка", "Counting starts with the next call"), checked ? "issues-none" : "muted"));
      return;
    }
    for (const { kind, times: at } of rows) {
      const row = el("button", null, "trouble"), bars = el("span", null, "days"), counts = byDay(at), top = Math.max(1, ...counts);
      row.type = "button";
      row.disabled = !at.length;
      row.title = tr("Показать только такие звонки", "Show only these calls");
      row.setAttribute("aria-pressed", String(only === kind));
      row.onclick = () => { only = only === kind ? "" : kind; drawTroubles(); drawCalls(); };
      for (const count of counts) {
        const bar = el("i", null, count ? "" : "none");
        bar.style.height = count ? Math.max(14, (100 * count) / top) + "%" : "2px";
        bars.append(bar);
      }
      row.append(el("span", kindName(kind)), bars, el("strong", at.length, at.length ? "long" : ""));
      card.append(row);
    }
    for (let back = 6; back >= 0; back--) days.append(el("span", new Date(Date.now() - back * DAY).toLocaleDateString(language === "ru" ? "ru-RU" : "en-GB", { weekday: "short" })));
    names.append(el("span"), days, el("span"));
    card.append(names);
  }
  function drawCalls() {
    const card = $("diagnostics-calls"), fresh = (call) => call.created_at * 1000 >= weekStart();
    const rows = only ? newestFirst().filter((call) => fresh(call) && has(call, only)) : newestFirst().slice(0, 6);
    const head = el("div", null, "dash-head");
    head.append(el("h2", only ? kindName(only) : tr("Последние звонки", "Latest calls")));
    if (only) {
      const all = el("button", tr("Все звонки", "All calls"));
      all.type = "button";
      all.onclick = () => { only = ""; drawTroubles(); drawCalls(); };
      head.append(all);
    }
    card.replaceChildren(head);
    if (!rows.length) card.append(el("p", t("noRuns"), "muted"));
    const top = Math.max(TARGETS.pause, ...rows.map((call) => call.outcome?.pause_ms || 0));
    for (const call of rows) {
      const row = el("button", null, "call-line"), text = el("span"), bar = el("span", null, "track"), pause = call.outcome?.pause_ms || 0, fill = el("i", null, isLong(pause) ? "seg fill-long" : "seg fill-ok");
      const found = issues[call.key], count = found && grouped(found).length, code = call.outcome?.outcome;
      row.type = "button";
      text.append(el("b", call.title || tr("Звонок без сценария", "Call without a scenario")), el("small", moment({ timestamp: call.created_at }), "muted"));
      fill.style.width = (100 * pause) / top + "%";
      bar.append(fill);
      const amount = !found ? tr("не проверялся", "not checked") : count ? count + " " + (language === "ru" ? plural(count, "проблема", "проблемы", "проблем") : count === 1 ? "problem" : "problems") : tr("без проблем", "no problems");
      row.append(text, el("span", code ? outcomeText(code) : "", ("badge " + (OUTCOME_TONES[code] || "")).trim()), el("span", amount, count ? "call-issues long" : "call-issues muted"), bar, el("strong", pause ? seconds(pause) : "—", isLong(pause) ? "long" : ""));
      row.title = tr("Показать этот звонок", "Show this call");
      if (call.key === chosen) row.setAttribute("aria-current", "true");
      row.onclick = () => run(() => choose(call.key), row);
      card.append(row);
    }
  }
  function drawLinks() {
    if (!report) return;
    const card = $("diagnostics-links"), good = (value) => ["ready", "active"].includes(value);
    card.replaceChildren(el("h2", tr("Подключения", "Connections")));
    for (const [component, name, route] of [["telephony", tr("Телефонная линия", "Phone line"), "telephony"], ["stt", NAMES.stt(), "models"], ["llm", NAMES.llm(), "models"], ["tts", NAMES.tts(), "models"]]) {
      const value = report.components.find((item) => item.component === component)?.state || "unknown";
      const row = el("button", null, "link-line"), text = el("span");
      row.type = "button";
      text.append(el("b", name));
      row.append(el("span", null, "dot tone-" + (good(value) ? "ok" : "warn")), text, el("span", t("readinessState_" + value), "muted"));
      row.onclick = () => run(() => openRoute(route), row);
      card.append(row);
    }
  }

  function draw() {
    drawTiles(); drawDelays(); drawTroubles(); drawCalls(); drawLinks();
  }
  let calling = false, busy = false, drawn = "", rest = 0, saving = false;
  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const data = await api("/api/calls/runtime/metrics?since=" + (turns[0]?.timestamp || 0));
      if (calling && !data.calls.length) { rest = Date.now() - 12000; saving = true; } // the finished call is saved in a moment
      calling = data.calls.length > 0;
      turns = [...data.turns, ...turns].slice(0, KEPT);
      const key = JSON.stringify([language, turns.length, turns[0]?.timestamp]);
      if (key !== drawn) { drawn = key; drawChoice(); draw(); }
      const live = data.calls.find((call) => call.key === window.LiveMonitor.key);
      if (live) {
        window.LiveMonitor.stage(live.stage);
        window.LiveMonitor.figures(turns);
      }
    } finally { busy = false; }
  }
  async function loadRest() {
    rest = Date.now();
    [issues, history, report] = await Promise.all([api("/api/calls/runtime/issues"), api("/api/calls/runtime/history"), loadReadiness()]);
    saving = false;
    drawChoice(); drawTroubles(); drawCalls(); drawLinks();
    window.Workspace.live.draw();
  }
  // The chosen or the newest saved call with its issues and reply timings, oldest first.
  function latest() {
    const call = chosen ? history.find((item) => item.key === chosen) : newestFirst()[0];
    const own = chosen ? chosenTurns : turns.filter((turn) => turn.session === call?.key);
    return { call, issues: issues[call?.key], saving: (saving || calling) && !chosen, turns: own.slice().reverse() };
  }
  async function choose(key) {
    const found = key ? await api("/api/calls/runtime/timings/" + encodeURIComponent(key)) : [];
    chosen = key; chosenTurns = found;
    drawChoice(); draw();
    window.Workspace.live.draw();
    if (key) $("live-monitor").scrollIntoView?.({ block: "nearest" });
  }
  function drawChoice() {
    const select = $("diagnostics-call"), rows = newestFirst(), name = (call) => [call.title || tr("Без сценария", "No scenario"), call.recipient, moment({ timestamp: call.created_at })].filter(Boolean).join(" · ");
    if (chosen && !history.some((call) => call.key === chosen)) { chosen = ""; chosenTurns = []; drawTiles(); drawDelays(); } // deleted
    const options = [["", tr("Текущий или последний звонок", "Current or latest call")], ...rows.map((call) => [call.key, name(call)])];
    select.dataset.search = tr("Найти звонок: название, кому, дата", "Find a call: name, recipient, date");
    const signature = JSON.stringify(options);
    if (select.dataset.signature !== signature) {
      select.dataset.signature = signature;
      select.replaceChildren(...options.map(([value, text]) => { const option = el("option", text); option.value = value; return option; }));
    }
    select.setAttribute("aria-label", tr("Звонок", "Call"));
    select.value = chosen;
    select.onchange = () => run(() => choose(select.value), select);
  }
  async function load() {
    await Promise.all([refresh(), loadRest()]);
  }
  function reset() {
    turns = []; history = []; chosen = ""; chosenTurns = []; report = null; delete $("diagnostics-call").dataset.signature; drawn = ""; saving = false; issues = {}; only = "";
    window.LiveMonitor.disconnect();
  }
  let ticks = 0;
  setInterval(() => {
    if (!csrf || document.hidden || $("status-panel").hidden) return;
    if (calling || ++ticks % 4 === 0) refresh().catch(() => {});
    if (Date.now() - rest > 15000) loadRest().catch(() => {});
  }, 500);
  return { load, reset, latest, choose, get chosen() { return chosen; }, split, seconds, state, byDay, track, legend, moment, isLong, issueList, grouped, week, NAMES, STAGES };
})();
