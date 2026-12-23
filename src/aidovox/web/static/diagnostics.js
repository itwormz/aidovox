"use strict";
// Diagnostics: what went wrong in a call, in words, and what goes wrong most often.
window.Diagnostics = (() => {
  const KEPT = 300, WEEK = 7 * 86400000, SLOW = 2000; // the same limit as in telephony/issues.py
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
  // The stages add up to the pause the other side hears: the silence that ends their phrase,
  // recognition, the model, and the voice, which takes what is left until the first sound.
  function split(turn) {
    const wait = turn.vad_silence_target_ms || 0, work = turn.segment_to_first_pcm_ms;
    const stt = Math.min(turn.stt_ms, work), llm = Math.min(turn.llm_ms, work - stt);
    return { pause: wait + work, wait, stt, llm, tts: work - stt - llm };
  }
  const isLong = (ms) => ms > SLOW;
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
    retry: () => tr("Сервис ответил не с первого раза", "A service did not answer at once"),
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
  // Calls of the last seven days: how many reached the goal and in how many each problem occurred.
  function week(calls, found, now = Date.now()) {
    const recent = calls.filter((call) => call.created_at * 1000 > now - WEEK), checked = recent.filter((call) => found[call.key]);
    const kinds = Object.keys(KINDS).map((kind) => ({ kind, calls: checked.filter((call) => found[call.key].some((issue) => issue.kind === kind)).length }));
    return {
      recent, checked,
      reached: recent.filter((call) => call.outcome?.outcome === "resolved").length,
      frequent: kinds.filter((item) => item.calls).sort((a, b) => b.calls - a.calls),
    };
  }
  function drawWeek() {
    const card = $("diagnostics-week"), { recent, checked, reached, frequent } = week(history, issues);
    if (only && !frequent.some((item) => item.kind === only)) only = "";
    const head = el("div", null, "dash-head"), body = el("div", null, "week-body"), left = el("div"), right = el("div");
    head.append(el("h2", tr("Звонки за неделю", "Calls this week")));
    if (recent.length) head.append(el("span", tr("Решено: ", "Resolved: ") + reached + tr(" из ", " of ") + recent.length, "week-goal"));
    card.replaceChildren(head);
    if (!recent.length) { card.append(el("p", tr("За последние семь дней звонков не было.", "There were no calls in the last seven days."), "muted")); return; }
    left.append(el("h3", tr("Что мешало", "What got in the way")));
    for (const { kind, calls } of frequent) {
      const row = el("button", null, "issue"), bar = el("span", null, "track"), fill = el("i", null, "seg");
      row.type = "button";
      fill.style.width = (100 * calls) / checked.length + "%";
      bar.append(fill);
      row.append(el("span", KINDS[kind]()), el("strong", tr("в ", "in ") + calls + tr(" из ", " of ") + checked.length), bar);
      row.title = tr("Показать только такие звонки", "Show only these calls");
      row.setAttribute("aria-pressed", String(only === kind));
      row.onclick = () => { only = only === kind ? "" : kind; drawWeek(); };
      left.append(row);
    }
    if (!frequent.length) left.append(el("p", checked.length ? tr("Проблем не замечено", "No problems noticed") : tr("Появится после первого нового звонка", "Appears after the next call"), checked.length ? "issues-none" : "muted"));
    right.append(el("h3", only ? KINDS[only]() : tr("Звонки", "Calls")));
    const rows = newestFirst().filter((call) => recent.includes(call) && (!only || issues[call.key]?.some((issue) => issue.kind === only)));
    for (const call of rows) {
      const row = el("button", null, "call-line"), text = el("span"), found = issues[call.key], count = found && grouped(found).length, code = call.outcome?.outcome;
      row.type = "button";
      text.append(el("b", call.title || tr("Звонок без сценария", "Call without a scenario")), el("small", moment({ timestamp: call.created_at }), "muted"));
      const amount = !found ? tr("не проверялся", "not checked") : count ? count + " " + (language === "ru" ? plural(count, "проблема", "проблемы", "проблем") : count === 1 ? "problem" : "problems") : tr("без проблем", "no problems");
      row.append(text, el("span", code ? outcomeText(code) : "", ("badge " + (OUTCOME_TONES[code] || "")).trim()), el("span", amount, count ? "long" : "muted"));
      if (call.key === chosen) row.setAttribute("aria-current", "true");
      row.onclick = () => run(() => choose(call.key), row);
      right.append(row);
    }
    body.append(left, right);
    card.append(body);
  }
  function drawLinks() {
    if (!report) return;
    const card = $("diagnostics-links"), good = (value) => ["ready", "active"].includes(value);
    card.replaceChildren();
    for (const [component, name, route] of [["telephony", tr("Телефонная линия", "Phone line"), "telephony"], ["stt", NAMES.stt(), "models"], ["llm", NAMES.llm(), "models"], ["tts", NAMES.tts(), "models"]]) {
      const value = report.components.find((item) => item.component === component)?.state || "unknown";
      const row = el("button", null, "link-line"), text = el("span");
      row.type = "button";
      text.append(el("b", name), el("small", t("readinessState_" + value), "muted"));
      row.append(el("span", null, "dot tone-" + (good(value) ? "ok" : "warn")), text);
      row.onclick = () => run(() => openRoute(route), row);
      card.append(row);
    }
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
      if (drawn !== language) { drawn = language; drawChoice(); drawWeek(); drawLinks(); }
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
    drawChoice(); drawWeek(); drawLinks();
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
    drawChoice(); drawWeek();
    window.Workspace.live.draw();
    if (key) $("live-monitor").scrollIntoView?.({ block: "nearest" });
  }
  function drawChoice() {
    const select = $("diagnostics-call"), rows = newestFirst().slice(0, 50);
    if (chosen && !history.some((call) => call.key === chosen)) { chosen = ""; chosenTurns = []; } // deleted
    const options = [["", tr("Текущий или последний звонок", "Current or latest call")], ...rows.map((call) => [call.key, (call.title || tr("Без сценария", "No scenario")) + " · " + moment({ timestamp: call.created_at })])];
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
    turns = []; history = []; chosen = ""; chosenTurns = []; report = null; delete $("diagnostics-call").dataset.signature; drawn = ""; saving = false; issues = {}; only = "";
    window.LiveMonitor.disconnect();
  }
  let ticks = 0;
  setInterval(() => {
    if (!csrf || document.hidden || $("status-panel").hidden) return;
    if (calling || ++ticks % 4 === 0) refresh().catch(() => {});
    if (Date.now() - rest > 15000) loadRest().catch(() => {});
  }, 500);
  return { load, reset, latest, choose, get chosen() { return chosen; }, split, seconds, track, legend, moment, isLong, issueList, grouped, week, NAMES, STAGES };
})();
