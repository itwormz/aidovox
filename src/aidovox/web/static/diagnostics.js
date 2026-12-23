"use strict";
// The diagnostics dashboard: the call in progress, how long replies take and what failed.
window.Diagnostics = (() => {
  const AVERAGED = 20, COLUMNS = 40, KEPT = 300, DAY = 86400000;
  const TARGETS = { pause: 1500, stt: 500, llm: 900, tts: 500 };
  const STAGES = ["stt", "llm", "tts"];
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const el = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  const NAMES = {
    pause: () => tr("Пауза перед ответом", "Pause before a reply"),
    stt: () => tr("Распознавание", "Recognition"),
    llm: () => tr("Модель", "Model"),
    tts: () => tr("Голос", "Voice"),
  };
  let chosen = "", chosenTurns = [];
  let turns = [], history = [], events = { repeats: [], long_pauses: [] }, report = null;

  function seconds(ms) {
    const value = Math.round(ms / 100) / 10;
    return value.toLocaleString(language === "ru" ? "ru-RU" : "en-GB", { minimumFractionDigits: 1 }) + tr(" с", " s");
  }
  // The stages add up to the pause: the voice takes whatever is left until the first sound.
  function split(turn) {
    const pause = turn.segment_to_first_pcm_ms, stt = Math.min(turn.stt_ms, pause), llm = Math.min(turn.llm_ms, pause - stt);
    return { pause, stt, llm, tts: pause - stt - llm };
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
    $("diagnostics-tiles").replaceChildren(...["pause", ...STAGES].map((key) => {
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
      column.onclick = () => window.Workspace.openTurn(turn.session, turn.turn);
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
  // The server counts finished calls; the replies of a call in progress are added here.
  const latePauses = () => [...new Set([...events.long_pauses, ...turns.filter((turn) => isLong(split(turn).pause) && turn.timestamp * 1000 > Date.now() - 7 * DAY).map((turn) => turn.timestamp)])];
  const isBroken = (call) => ["dropped", "service_failure"].includes(call.outcome?.outcome);
  function drawTroubles() {
    const card = $("diagnostics-troubles"), names = el("div", null, "trouble trouble-days"), days = el("span", null, "days");
    card.replaceChildren(el("h2", tr("Сбои за неделю", "Troubles this week")));
    for (const [name, times, help] of [
      [tr("Долгие паузы", "Long pauses"), latePauses(), tr("Помощник ответил позже ", "The assistant replied later than ") + seconds(TARGETS.pause)],
      [tr("Повторы запросов", "Repeated requests"), events.repeats, tr("Распознавание, модель или голос ответили не с первого раза", "Recognition, the model or the voice did not answer at once")],
      [tr("Оборванные звонки", "Broken calls"), history.filter(isBroken).map((call) => call.created_at), tr("Связь пропала или отказал сервис", "The line dropped or a service failed")],
    ]) {
      const row = el("div", null, "trouble"), text = el("span"), bars = el("span", null, "days"), counts = byDay(times), top = Math.max(1, ...counts);
      const total = counts.reduce((sum, value) => sum + value, 0);
      text.append(name);
      row.title = help;
      counts.forEach((count) => {
        const bar = el("i", null, count ? "" : "none");
        bar.style.height = count ? Math.max(14, (100 * count) / top) + "%" : "2px";
        bar.title = String(count);
        bars.append(bar);
      });
      row.append(text, bars, el("strong", total, total ? "long" : ""));
      card.append(row);
    }
    for (let back = 6; back >= 0; back--) days.append(el("span", new Date(Date.now() - back * DAY).toLocaleDateString(language === "ru" ? "ru-RU" : "en-GB", { weekday: "short" })));
    names.append(el("span"), days, el("span"));
    card.append(names);
  }

  function drawCalls() {
    const card = $("diagnostics-calls"), rows = history.slice().sort((a, b) => b.created_at - a.created_at).slice(0, 6);
    card.replaceChildren(el("h2", tr("Последние звонки", "Latest calls")));
    if (!rows.length) card.append(el("p", t("noRuns"), "muted"));
    const items = rows.map((call) => {
      const own = turns.filter((turn) => turn.session === call.key).map((turn) => split(turn).pause);
      return { call, pause: call.outcome?.pause_ms || (own.length ? own.reduce((sum, value) => sum + value, 0) / own.length : 0) };
    });
    const top = Math.max(TARGETS.pause, ...items.map((item) => item.pause));
    for (const { call, pause } of items) {
      const row = el("button", null, "call-line"), text = el("span"), bar = el("span", null, "track"), fill = el("i", null, isLong(pause) ? "seg fill-long" : "seg fill-ok");
      row.type = "button";
      text.append(el("b", call.title || tr("Звонок без сценария", "Call without a scenario")), el("small", moment({ timestamp: call.created_at }), "muted"));
      fill.style.width = (100 * pause) / top + "%";
      bar.append(fill);
      row.append(text, bar, el("strong", pause ? seconds(pause) : "—", isLong(pause) ? "long" : ""));
      row.title = tr("Показать статистику звонка", "Show this call's figures");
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
      const row = el("button", null, "link-line"), text = el("span"), model = turns[0]?.profiles?.[component]?.model;
      row.type = "button";
      text.append(el("b", name));
      if (model) text.append(el("small", model, "muted"));
      row.append(el("span", null, "dot tone-" + (good(value) ? "ok" : "warn")), text, el("span", t("readinessState_" + value), "muted"));
      row.onclick = () => run(() => openRoute(route), row);
      card.append(row);
    }
  }

  function draw() {
    drawTiles(); drawDelays(); drawTroubles(); drawCalls(); drawLinks();
  }
  let offset = 0, calling = false, busy = false, drawn = "", rest = 0, saving = false;
  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const data = await api("/api/calls/runtime/metrics?since=" + (turns[0]?.timestamp || 0));
      offset = Date.now() - data.now * 1000;
      if (calling && !data.calls.length) { rest = Date.now() - 12000; saving = true; } // the finished call is saved in a moment
      calling = data.calls.length > 0;
      turns = [...data.turns, ...turns].slice(0, KEPT);
      const key = JSON.stringify([language, turns.length, turns[0]?.timestamp]);
      if (key !== drawn || !$("diagnostics-tiles").children.length) { drawn = key; draw(); }
      const live = data.calls.find((call) => call.key === window.LiveMonitor.key);
      if (live) {
        window.LiveMonitor.stage(live.stage);
        window.LiveMonitor.figures(turns);
        window.LiveMonitor.pauses(turns, live.key, offset);
      }
    } finally { busy = false; }
  }
  async function loadRest() {
    rest = Date.now();
    [events, history, report] = await Promise.all([api("/api/calls/runtime/troubles"), api("/api/calls/runtime/history"), loadReadiness()]);
    saving = false;
    drawChoice(); drawTroubles(); drawCalls(); drawLinks();
    window.Workspace.live.draw();
  }
  const newestFirst = () => history.slice().sort((a, b) => b.created_at - a.created_at);
  // The chosen or the newest saved call with its reply timings, oldest first.
  function latest() {
    const call = chosen ? history.find((item) => item.key === chosen) : newestFirst()[0];
    const own = chosen ? chosenTurns : turns.filter((turn) => turn.session === call?.key);
    return { call, saving: (saving || calling) && !chosen, turns: own.slice().reverse() };
  }
  async function choose(key) {
    const found = key ? await api("/api/calls/runtime/timings/" + encodeURIComponent(key)) : [];
    chosen = key; chosenTurns = found;
    drawChoice(); draw();
    window.Workspace.live.draw();
    if (key) $("live-monitor").scrollIntoView?.({ block: "nearest" });
  }
  function drawChoice() {
    const select = $("diagnostics-call"), rows = newestFirst().slice(0, 50);
    if (chosen && !history.some((call) => call.key === chosen)) { chosen = ""; chosenTurns = []; } // deleted
    const options = [["", tr("Все звонки", "All calls")], ...rows.map((call) => [call.key, (call.title || tr("Без сценария", "No scenario")) + " · " + moment({ timestamp: call.created_at })])];
    if (chosen && !rows.some((call) => call.key === chosen)) { const call = history.find((item) => item.key === chosen); options.push([chosen, (call.title || "") + " · " + moment({ timestamp: call.created_at })]); }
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
    turns = []; history = []; chosen = ""; chosenTurns = []; report = null; delete $("diagnostics-call").dataset.signature; drawn = ""; saving = false; events = { repeats: [], long_pauses: [] };
    window.LiveMonitor.disconnect();
  }
  let ticks = 0;
  setInterval(() => {
    if (!csrf || document.hidden || $("status-panel").hidden) return;
    if (calling || ++ticks % 4 === 0) refresh().catch(() => {});
    if (Date.now() - rest > 15000) loadRest().catch(() => {});
  }, 500);
  return { load, reset, latest, choose, get chosen() { return chosen; }, split, seconds, state, track, legend, moment, isLong, byDay, NAMES, STAGES };
})();
