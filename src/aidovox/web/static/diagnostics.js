"use strict";
// Diagnostics: is the assistant quick enough, and what takes the time. All values are seconds.
window.Diagnostics = (() => {
  const SHOWN = 20;
  const TARGETS = { pause: 1500, stt: 500, llm: 900, tts: 500 };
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
  const STAGES = ["stt", "llm", "tts"];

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
  function state(key, ms) {
    if (ms <= TARGETS[key]) return ["ok", key === "pause" ? tr("цель до ", "target up to ") + seconds(TARGETS.pause) : tr("в норме", "normal")];
    return ms <= TARGETS[key] * 2 ? ["warn", tr("медленнее нормы", "slower than normal")] : ["bad", tr("слишком долго", "too long")];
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
  const isLong = (ms) => ms > TARGETS.pause;

  function tile(key, ms) {
    const box = el("div", null, "card stat"), [tone, label] = state(key, ms), name = el("span", NAMES[key](), "muted");
    if (key !== "pause") name.prepend(el("i", null, "seg-" + key));
    box.append(name, el("strong", seconds(ms)), el("span", label, "badge " + tone));
    return box;
  }
  function summary(times) {
    const slowest = STAGES.reduce((a, b) => (mean(times, a) >= mean(times, b) ? a : b));
    const long = times.filter((item) => isLong(item.pause)).length;
    const parts = [
      tr("Больше всего времени занимает ", "Most of the time goes to ") +
        { stt: tr("распознавание", "recognition"), llm: tr("модель", "the model"), tts: tr("голос", "the voice") }[slowest] +
        `: ${seconds(mean(times, slowest))} ` + tr("из ", "of ") + seconds(mean(times, "pause")) + ".",
    ];
    parts.push(long ? tr("Долгих пауз: ", "Long pauses: ") + long + tr(" из ", " of ") + times.length + "." : tr("Долгих пауз не было.", "No long pauses."));
    return parts.join(" ");
  }
  function draw(turns) {
    const shown = turns.slice(0, SHOWN), tiles = $("diagnostics-tiles"), card = $("diagnostics-turns");
    $("diagnostics-note").textContent = shown.length ? tr("Среднее по последним репликам: ", "Average of the latest replies: ") + shown.length : "";
    tiles.replaceChildren(); card.replaceChildren(el("h2", tr("Из чего складывается пауза", "What the pause is made of")));
    if (!shown.length) {
      card.append(el("p", tr("Измерений пока нет. Они появятся после первого звонка.", "No measurements yet. They appear after the first call."), "muted"));
      return;
    }
    const times = shown.map(split), scale = Math.max(...times.map((item) => item.pause));
    for (const key of ["pause", ...STAGES]) tiles.append(tile(key, mean(times, key)));
    card.append(el("p", summary(times), "muted"), legend());
    let session = null, list;
    shown.forEach((turn, index) => {
      if (turn.session !== session) {
        session = turn.session;
        list = el("div");
        card.append(el("p", tr("Звонок · ", "Call · ") + moment(turn), "turn-call"), list);
      }
      const row = el("button", null, "turn"), pause = times[index].pause;
      row.type = "button";
      row.title = STAGES.map((key) => `${NAMES[key]()}: ${seconds(times[index][key])}`).join(" · ");
      row.append(el("span", "№ " + turn.turn), track(times[index], scale), el("strong", seconds(pause), isLong(pause) ? "long" : ""));
      row.onclick = () => window.Workspace.openTurn(turn.session, turn.turn);
      list.append(row);
    });
  }
  function drawTroubles(counts, history) {
    const since = Date.now() / 1000 - 7 * 86400;
    const broken = history.filter((call) => call.created_at >= since && ["dropped", "service_failure"].includes(call.outcome?.outcome)).length;
    const box = $("diagnostics-troubles");
    box.replaceChildren(el("h2", tr("Сбои за неделю", "Troubles this week")));
    for (const [name, count, help] of [
      [tr("Повторы запросов", "Repeated requests"), counts.repeats, tr("Распознавание, модель или голос ответили не с первого раза.", "Recognition, the model or the voice did not answer at once.")],
      [tr("Реплики с долгой паузой", "Replies after a long pause"), counts.long_pauses, tr("Дольше ", "Longer than ") + seconds(TARGETS.pause) + "."],
      [tr("Оборванные звонки", "Broken calls"), broken, tr("Связь пропала или отказал сервис.", "The line dropped or a service failed.")],
    ]) {
      const row = el("div", null, "trouble");
      row.title = help;
      row.append(el("span", name), el("strong", count, count ? "long" : ""));
      box.append(row);
    }
  }
  let drawn = "";
  async function load() {
    loadReadiness().catch(() => {});
    Promise.all([api("/api/calls/runtime/troubles"), api("/api/calls/runtime/history")])
      .then(([counts, history]) => drawTroubles(counts, history))
      .catch(() => {});
    const { turns } = await api("/api/calls/runtime/metrics");
    const key = JSON.stringify([language, turns.length, turns[0]?.timestamp]);
    if (key === drawn && $("diagnostics-turns").children.length) return;
    drawn = key;
    draw(turns);
  }
  setInterval(() => {
    if (csrf && !document.hidden && !$("status-panel").hidden) load().catch(() => {});
  }, 10000);
  return { load, draw, drawTroubles, split, seconds, state, track, legend, moment, isLong, NAMES, STAGES };
})();
