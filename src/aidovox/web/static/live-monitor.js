"use strict";
// The call in progress on the diagnostics dashboard: who speaks now, what the assistant is
// doing, the conversation, and the controls to listen, speak or stop.
window.LiveMonitor = (() => {
  const STEP = 100, WINDOW = 60000, KEPT = WINDOW / STEP; // the loudest sample of each 100 ms, for a minute
  const STEPS = [["listening"], ["stt"], ["llm"], ["tts", "playback"]];
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const ui = () => window.Workspace.ui;
  let chosen = "", socket = null, socketKey = "", retryAt = 0;
  let sound = [new Map(), new Map()]; // the other side, our side: time slot -> loudness 0..1
  let parts = null;

  function loudness(bytes) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    let peak = 0;
    for (let i = 0; i + 1 < bytes.byteLength; i += 8) peak = Math.max(peak, Math.abs(view.getInt16(i, true)));
    return peak / 32768;
  }
  function hear(data, now = Date.now()) {
    const bytes = new Uint8Array(data), side = sound[bytes[0] ? 1 : 0], slot = Math.floor(now / STEP);
    side.set(slot, Math.max(side.get(slot) || 0, loudness(bytes.subarray(1))));
    for (const old of side.keys()) if (old <= slot - KEPT) side.delete(old);
  }
  // Only measures how loud each side is; hearing it is the Listen button's job.
  function connect(key) {
    if (socketKey === key && (socket || Date.now() < retryAt)) return;
    disconnect();
    socketKey = key;
    const own = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/calls/runtime/${encodeURIComponent(key)}/live`);
    socket = own;
    own.binaryType = "arraybuffer";
    own.onmessage = ({ data }) => data instanceof ArrayBuffer && data.byteLength > 2 && hear(data);
    own.onclose = () => {
      if (socket === own) { socket = null; retryAt = Date.now() + 3000; }
    };
  }
  function disconnect() {
    const own = socket;
    socket = null; socketKey = ""; retryAt = 0;
    sound = [new Map(), new Map()];
    own?.close();
  }

  // The last minute of sound: the other side above, the assistant below.
  function paint() {
    const canvas = parts?.canvas;
    if (!canvas?.isConnected || document.hidden || !canvas.clientWidth) return;
    const ratio = window.devicePixelRatio || 1, width = canvas.clientWidth, height = canvas.clientHeight;
    if (canvas.width !== Math.round(width * ratio)) { canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio); }
    const pen = canvas.getContext("2d"), css = getComputedStyle(canvas);
    // The canvas takes no light-dark() pair, so let the page work out the colour.
    const color = (name) => { canvas.style.color = `var(${name})`; return css.color; };
    pen.setTransform(ratio, 0, 0, ratio, 0, 0);
    pen.clearRect(0, 0, width, height);
    const now = Date.now(), x = (at) => width - ((now - at) / WINDOW) * width;
    const lane = (height - 34) / 2, middle = [lane / 2, lane + 16 + lane / 2];
    pen.fillStyle = color("--border");
    for (const y of middle) pen.fillRect(0, y, width, 1);
    for (let back = 10; back < 60; back += 10) pen.fillRect(x(now - back * 1000), 0, 1, height - 16);
    const bar = Math.max(1.5, (width * STEP) / WINDOW - 1);
    sound.forEach((side, index) => {
      pen.fillStyle = color(index ? "--accent" : "--success");
      for (const [slot, value] of side) {
        const left = x(slot * STEP), tall = Math.max(1, Math.min(1, value * 1.6) * lane);
        if (left > -bar && value > 0.004) pen.fillRect(left, middle[index] - tall / 2, bar, tall);
      }
    });
    pen.fillStyle = color("--muted");
    pen.font = "11px " + css.fontFamily;
    pen.textBaseline = "bottom";
    for (let back = 10; back < 60; back += 10) { pen.textAlign = "center"; pen.fillText("−" + back + tr(" с", " s"), x(now - back * 1000), height); }
    pen.textAlign = "right"; pen.fillText(tr("сейчас", "now"), width, height);
  }

  function stepper() {
    const { node } = ui(), box = node("ol", null, "live-steps");
    for (const label of [tr("Слушает", "Listens"), tr("Распознаёт", "Recognises"), tr("Думает", "Thinks"), tr("Говорит", "Speaks")]) box.append(node("li", label));
    return box;
  }
  function stage(name) {
    if (!parts) return;
    [...parts.steps.children].forEach((item, index) => {
      if (STEPS[index].includes(name)) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    });
  }
  function numbers(items) {
    const { node } = ui(), box = node("div", null, "live-figures"), { seconds, isLong } = window.Diagnostics;
    for (const [name, value] of items) {
      const item = node("div");
      item.append(node("span", name, "muted"), typeof value === "string" ? node("strong", value) : node("strong", value ? seconds(value) : "—", isLong(value) ? "long" : ""));
      box.append(item);
    }
    return box;
  }
  const mean = (values) => values.reduce((sum, value) => sum + value, 0) / values.length;
  // Scrolls the conversation to the place of an issue and marks it for a moment.
  function reveal(chat, kind, turn) {
    const own = ["slow", "repeated", "question", "code", "holder", "ai_refused", "service"].includes(kind);
    const places = [...chat.querySelectorAll("[data-turn]")], here = places.filter((item) => Number(item.dataset.turn) === turn);
    const bubble = here.find((item) => item.classList.contains("us") === own) || here[0] || places.find((item) => Number(item.dataset.turn) > turn) || places.at(-1);
    if (!bubble) return;
    const log = bubble.closest(".chat");
    log.scrollTop += bubble.getBoundingClientRect().top - log.getBoundingClientRect().top - log.clientHeight / 3;
    chat.querySelector(".revealed")?.classList.remove("revealed");
    void bubble.offsetWidth; // restarts the animation when the same place is shown again
    bubble.classList.add("revealed");
  }
  const delays = (turns) => new Map(turns.map((turn) => [turn.turn, window.Diagnostics.split(turn).pause]));
  function figures(turns) {
    if (!parts) return;
    parts.turns = turns.filter((turn) => turn.session === parts.key);
    const own = parts.turns.map((turn) => window.Diagnostics.split(turn).pause);
    parts.figures.replaceChildren(numbers([[tr("Последняя пауза", "Last pause"), own[0]], [tr("Средняя", "Average"), own.length && mean(own)], [tr("Самая долгая", "Longest"), own.length && Math.max(...own)]]));
    talk(parts.call);
  }

  function build(call) {
    const { node, button } = ui(), box = $("live-monitor"), live = window.Workspace.live;
    const card = node("div", null, "card live-card"), head = node("div", null, "live-head"), title = node("div");
    const state = node("span", null, "live-state"), name = node("h2"), who = node("span", null, "muted");
    title.append(state, name, who);
    const actions = node("div"), alert = node("div"), left = node("div", null, "live-left"), right = node("div", null, "live-right");
    head.append(title, actions);
    const steps = stepper(), lanes = node("div", null, "live-lanes"), canvas = node("canvas"), figures = node("div"), problems = node("div");
    lanes.append(node("span", tr("Собеседник", "Other side")), canvas, node("span", tr("Помощник", "Assistant")));
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", tr("Кто говорил в последнюю минуту", "Who was speaking in the last minute"));
    figures.append(numbers([[tr("Последняя пауза", "Last pause")], [tr("Средняя", "Average")], [tr("Самая долгая", "Longest")]]));
    left.append(steps, lanes, figures, node("h3", tr("Проблемы", "Problems")), problems);
    const chat = node("div", null, "live-chat"), tip = node("form", null, "live-tip"), input = node("input");
    input.placeholder = tr("Подсказать помощнику…", "Give the assistant a hint…");
    input.setAttribute("aria-label", tr("Подсказка помощнику", "Hint for the assistant"));
    const send = button(tr("Отправить", "Send"), () => {});
    send.type = "submit"; send.onclick = null;
    tip.append(input, send);
    tip.onsubmit = (event) => {
      event.preventDefault();
      if (!input.value.trim()) return;
      run(async () => { await live.control(parts.call, "coach", input.value); input.value = ""; }, send);
    };
    right.append(chat, tip);
    const body = node("div", null, "live-body");
    body.append(left, right);
    const others = node("div", null, "chips");
    card.append(others, head, alert, body);
    box.replaceChildren(card);
    parts = { key: call.key, language, call, state, name, who, actions, alert, steps, canvas, figures, problems, chat, others, card, turns: [] };
  }
  const transcripts = new Map();
  function last(call, turns, issues) {
    const { node, button, fmt } = ui(), { split, moment, issueList } = window.Diagnostics;
    const card = node("div", null, "card"), head = node("div", null, "live-head"), title = node("div"), actions = node("div", null, "actions");
    const code = call.outcome?.outcome, line = node("div", null, "last-title");
    line.append(node("h2", call.title || tr("Звонок без сценария", "Call without a scenario")));
    if (code) line.append(node("span", outcomeText(code), ("badge " + (OUTCOME_TONES[code] || "")).trim()));
    title.append(node("span", (window.Diagnostics.chosen ? tr("Звонок · ", "Call · ") : tr("Последний звонок · ", "Latest call · ")) + moment({ timestamp: call.created_at }), "muted"), line);
    if (call.recipient) title.append(node("span", call.recipient, "muted"));
    actions.append(
      button(tr("Открыть звонок", "Open the call"), () => window.Calls.open(call.key)),
      button(tr("Новый звонок", "New call"), () => window.Workspace.route("wizard"), "primary"),
    );
    head.append(title, actions);
    const pauses = turns.map((turn) => split(turn).pause), average = pauses.length ? mean(pauses) : call.outcome?.pause_ms;
    const body = node("div", null, "live-body"), left = node("div", null, "live-left"), chat = node("div", null, "live-chat");
    left.append(
      numbers([[tr("Длительность", "Length"), call.outcome?.seconds ? fmt(call.outcome.seconds) : "—"], [tr("Средняя пауза", "Average pause"), average], [tr("Самая долгая", "Longest"), pauses.length && Math.max(...pauses)]]),
      node("h3", tr("Проблемы", "Problems")),
    );
    left.append(issues ? issueList(issues, (kind, turn) => reveal(chat, kind, turn)) : node("p", tr("Проблемы этого звонка неизвестны: он был раньше, чем появилась проверка.", "The problems of this call are unknown: it was made before the check existed."), "muted"));
    const list = node("dl", null, "last-facts");
    for (const [name, value] of call.outcome ? resultFacts({ ...call.outcome, alerts: (call.outcome.alerts || []).filter((code) => code === "price") }) : []) list.append(node("dt", name), node("dd", value));
    if (list.children.length) left.append(list);
    body.append(left, chat);
    card.append(head, body);
    const say = (text) => chat.replaceChildren(node("p", text, "muted"));
    if (!call.transcript_id) say(tr("Текст разговора не сохранён.", "The conversation was not saved."));
    else {
      const id = call.transcript_id;
      if (!transcripts.has(id)) {
        transcripts.clear();
        transcripts.set(id, api("/api/calls/runtime/history/" + encodeURIComponent(id)));
      }
      transcripts.get(id).then((lines) => chat.replaceChildren(chatView(lines, { delays: delays(turns) })), () => {
        transcripts.delete(id);
        say(tr("Не удалось загрузить разговор.", "Could not load the conversation."));
      });
    }
    return card;
  }
  function idle(dial) {
    const { node, button } = ui(), box = $("live-monitor"), dialing = dial?.state === "dialing";
    const { call, issues, turns, saving } = window.Diagnostics.latest();
    const signature = JSON.stringify(["idle", language, dialing, saving, call?.key, call?.title, call?.transcript_id, call?.outcome?.outcome, turns.length, issues]);
    parts = null;
    if (box.dataset.idle === signature && box.children.length) return;
    box.dataset.idle = signature;
    if (call && !dialing && !saving) { box.replaceChildren(last(call, turns, issues)); return; }
    const card = node("div", null, "card live-idle"), text = node("div");
    text.append(
      node("strong", dialing ? tr("Набираем номер…", "Dialing…") : saving ? tr("Звонок завершён, собираем итоги…", "The call has ended, collecting the results…") : tr("Звонков ещё не было", "No calls yet")),
      node("span", tr("Во время звонка здесь видно, кто говорит и что делает помощник. Можно слушать, подсказывать и говорить самому.", "During a call you see who is speaking and what the assistant is doing. You can listen, give hints or speak yourself."), "muted"),
    );
    card.append(node("span", null, "dot" + (dialing ? " tone-ok" : "")), text);
    if (!dialing && !saving) card.append(button(tr("Новый звонок", "New call"), () => window.Workspace.route("wizard"), "primary"));
    box.replaceChildren(card);
  }
  function draw(calls, dial) {
    const call = calls.find((item) => item.key === chosen) || calls[0];
    const past = Boolean(window.Diagnostics.chosen);
    if (!call || past) { disconnect(); idle(past ? null : dial); return past; }
    const { node, button } = ui(), live = window.Workspace.live;
    connect(call.key);
    if (parts?.key !== call.key || parts.language !== language || !parts.card.isConnected) build(call);
    parts.call = call;
    delete $("live-monitor").dataset.idle;
    parts.state.textContent = live.state(call);
    parts.name.textContent = call.title || tr("Телефонный звонок", "Phone call");
    parts.who.textContent = call.target || "";
    const several = calls.length > 1 ? calls.map((item) => item.key + item.title).join() + call.key : "";
    if (parts.several !== several) {
      parts.several = several;
      parts.others.replaceChildren(...(several ? calls : []).map((item) => {
        const chip = button(item.title || item.key.slice(0, 8), () => { chosen = item.key; draw(calls, dial); }, "chip");
        chip.setAttribute("aria-pressed", String(item === call));
        return chip;
      }));
    }
    const signature = live.signature(call);
    if (parts.signature !== signature) {
      parts.signature = signature;
      const actions = live.actions(call), alert = live.alert(call);
      actions.append(button(tr("Весь экран звонка", "Full call screen"), () => live.open(call.key)));
      parts.actions.replaceChildren(actions);
      parts.alert.replaceChildren(...(alert ? [alert] : []));
    }
    const found = JSON.stringify(call.issues);
    if (parts.found !== found) {
      parts.found = found;
      parts.problems.replaceChildren(window.Diagnostics.issueList(call.issues, (kind, turn) => reveal(parts.chat, kind, turn)));
    }
    talk(call);
  }
  function talk(call) {
    const { node } = ui();
    const lines = call.greeting ? [{ role: "agent", text: call.greeting, translation: call.greeting_translation }, ...call.messages] : call.messages;
    const marker = JSON.stringify([call.partial, call.translation, parts.turns.length, lines.map((line) => [line.text, line.translation])]);
    if (parts.marker === marker) return;
    parts.marker = marker;
    const chat = chatView(lines, { translation: call.translation, partial: call.partial, delays: delays(parts.turns) });
    parts.chat.replaceChildren(lines.length || call.partial ? chat : node("p", tr("Разговор ещё не начался.", "Nobody has spoken yet."), "muted"));
    chat.scrollTop = chat.scrollHeight;
  }
  setInterval(() => {
    if ($("status-panel").hidden) { if (socket) disconnect(); return; }
    paint();
  }, STEP);
  return { draw, stage, figures, hear, disconnect, get key() { return parts?.key; }, get heard() { return sound; } };
})();
