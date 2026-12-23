"use strict";
// The call in progress on the diagnostics dashboard: who speaks now, what the assistant is
// doing, the conversation, and the controls to listen, speak or stop.
window.LiveMonitor = (() => {
  const STEP = 100, KEPT = 10; // the loudest sample of each 100 ms, for one second
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const ui = () => window.Workspace.ui;
  let chosen = "", socket = null, socketKey = "", retryAt = 0;
  let sound = [new Map(), new Map()]; // the other side, our side: time slot -> loudness 0..1
  let parts = null, busySince = 0;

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

  // How loud a side is right now: the peak of the last 0.4 s.
  function level(side, now = Date.now()) {
    let peak = 0;
    for (const [slot, value] of sound[side]) if (slot > now / STEP - 5) peak = Math.max(peak, value);
    return peak;
  }
  // What is happening this moment, in one sentence.
  function doing(call, them, us) {
    if (us > 0.01) return ["us", call.takeover ? tr("Говорите вы", "You are speaking") : tr("Говорит помощник", "The assistant is speaking")];
    if (them > 0.01) return ["them", tr("Говорит собеседник", "The other side is speaking")];
    if (call.stage === "stt") return ["busy", tr("Помощник разбирает услышанное", "The assistant is working out what was said")];
    if (call.stage === "llm") return ["busy", tr("Помощник думает над ответом", "The assistant is thinking of a reply")];
    if (call.stage === "tts") return ["busy", tr("Помощник готовит голос", "The assistant is preparing the voice")];
    return ["quiet", tr("Тишина, помощник слушает", "Silence, the assistant is listening")];
  }
  function paint() {
    if (!parts || document.hidden) return;
    const levels = [level(0), level(1)], [kind, text] = doing(parts.call, ...levels);
    busySince = kind === "busy" ? busySince || Date.now() : 0;
    const waiting = busySince ? Date.now() - busySince : 0;
    parts.now.className = "live-now now-" + kind;
    parts.now.textContent = text + (waiting > 300 ? " · " + window.Diagnostics.seconds(waiting) : "");
    parts.meters.forEach((bar, side) => (bar.style.width = Math.min(100, levels[side] * 160) + "%"));
  }
  function stage(name) {
    if (parts) parts.call = { ...parts.call, stage: name };
  }
  // How fast the assistant replies, as the other side hears it.
  function verdict(turns) {
    const { split, seconds } = window.Diagnostics, pauses = turns.map((turn) => split(turn).pause);
    if (!pauses.length) return "";
    return tr("Отвечает в среднем через ", "Replies on average after ") + seconds(pauses.reduce((sum, value) => sum + value, 0) / pauses.length);
  }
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
    parts.verdict.textContent = verdict(parts.turns);
    talk(parts.call);
  }

  function build(call) {
    const { node, button } = ui(), box = $("live-monitor"), live = window.Workspace.live;
    const card = node("div", null, "card live-card"), head = node("div", null, "live-head"), title = node("div");
    const state = node("span", null, "live-state"), name = node("h2"), who = node("span", null, "muted");
    title.append(state, name, who);
    const actions = node("div"), alert = node("div"), left = node("div", null, "live-left"), right = node("div", null, "live-right");
    head.append(title, actions);
    const now = node("strong"), verdictLine = node("p", null, "muted"), problems = node("div"), meters = [];
    left.append(now);
    for (const [name, cls] of [[tr("Собеседник", "Other side"), "them"], [tr("Помощник", "Assistant"), "us"]]) {
      const row = node("div", null, "volume"), track = node("span", null, "track"), bar = node("i", null, "volume-" + cls);
      track.append(bar); row.append(node("span", name), track); meters.push(bar); left.append(row);
    }
    left.append(problems, verdictLine);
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
    parts = { key: call.key, language, call, state, name, who, actions, alert, now, meters, verdict: verdictLine, problems, chat, others, card, turns: [] };
  }
  const transcripts = new Map();
  function last(call, turns, issues) {
    const { node, button, fmt } = ui(), { seconds, split, moment, issueList } = window.Diagnostics;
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
    const pauses = turns.map((turn) => split(turn).pause), average = pauses.length ? pauses.reduce((sum, value) => sum + value, 0) / pauses.length : call.outcome?.pause_ms;
    const body = node("div", null, "live-body"), left = node("div", null, "live-left"), chat = node("div", null, "live-chat");
    left.append(issues ? issueList(issues, (kind, turn) => reveal(chat, kind, turn)) : node("p", tr("Проблемы этого звонка неизвестны: он был раньше, чем появилась проверка.", "The problems of this call are unknown: it was made before the check existed."), "muted"));
    const list = node("dl", null, "last-facts");
    for (const [name, value] of [
      ...(call.outcome ? resultFacts({ ...call.outcome, alerts: [] }) : []),
      [tr("Длительность", "Length"), call.outcome?.seconds && fmt(call.outcome.seconds)],
      [tr("Отвечал в среднем через", "Replied on average after"), average && seconds(average)],
    ]) if (value) list.append(node("dt", name), node("dd", value));
    left.append(list);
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
  return { draw, stage, figures, verdict, doing, hear, disconnect, get key() { return parts?.key; }, get heard() { return sound; } };
})();
