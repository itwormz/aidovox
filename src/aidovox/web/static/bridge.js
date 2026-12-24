"use strict";
// Models on the operator's own computer: this tab carries the server's requests to them.
window.Bridge = (() => {
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const KEY = "aidovox-bridge", BUSY = 4009;
  const SERVERS = [["Ollama", "http://127.0.0.1:11434/v1"], ["LM Studio", "http://127.0.0.1:1234/v1"]];
  // off · insecure · waiting (another tab of this browser) · busy (another computer) · connecting · on
  let state = "off", socket = null, stop = null, usedAt = 0;
  const active = new Map(), watchers = new Set();

  const wanted = () => localStorage.getItem(KEY) === "on";
  function become(next) {
    state = next;
    for (const watcher of watchers) if (!watcher(next)) watchers.delete(watcher);
  }
  // Only plain HTTP on this very computer.
  function own(address) {
    try {
      const { protocol, hostname, username } = new URL(address);
      return protocol === "http:" && ["localhost", "127.0.0.1"].includes(hostname) && !username;
    } catch { return false; }
  }
  // The server names a port and a path; none of its values can change the computer.
  function here({ host, port, path, query }) {
    const target = new URL(host === "localhost" ? "http://localhost/" : "http://127.0.0.1/");
    target.port = port; target.pathname = path; target.search = query || "";
    return target.href;
  }
  const options = { credentials: "omit", redirect: "error", cache: "no-store", referrerPolicy: "no-referrer" };

  async function carry(line, { id, method, headers, body, ...place }) {
    const control = new AbortController();
    active.set(id, control); usedAt = Date.now();
    const say = value => { if (line.readyState === 1) line.send(value); };
    try {
      const response = await fetch(here(place), {
        ...options, method, headers, signal: control.signal,
        ...(body ? { body: Uint8Array.from(atob(body), char => char.charCodeAt(0)) } : {}),
      });
      say(JSON.stringify({ id, status: response.status, type: response.headers.get("content-type") || "" }));
      const reader = response.body?.getReader();
      for (let part = await reader?.read(); part && !part.done; part = await reader.read()) {
        const frame = new Uint8Array(4 + part.value.length);
        new DataView(frame.buffer).setUint32(0, id);
        frame.set(part.value, 4);
        say(frame);
      }
      say(JSON.stringify({ id, end: true }));
    } catch {
      if (!control.signal.aborted) say(JSON.stringify({ id, error: true }));
    } finally { active.delete(id); usedAt = Date.now(); }
  }

  function connect() {
    return new Promise(resolve => {
      const line = socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/bridge`);
      line.onmessage = ({ data }) => {
        const message = JSON.parse(data);
        if (message.ready) become("on");
        else if (message.cancel) active.get(message.id)?.abort();
        else carry(line, message);
      };
      line.onclose = ({ code }) => {
        for (const control of active.values()) control.abort();
        if (socket === line) socket = null;
        resolve(code);
      };
    });
  }

  // Runs until `signal`; the lock keeps one tab per browser and stops Chrome from freezing it.
  async function hold(signal) {
    let pause = 500;
    while (!signal.aborted) {
      become("connecting");
      const started = Date.now(), code = await connect();
      if (signal.aborted) return;
      become(code === BUSY ? "busy" : "connecting");
      pause = Date.now() - started > 5000 ? 500 : Math.min(pause * 2, 15000);
      await new Promise(resolve => { setTimeout(resolve, pause); signal.addEventListener("abort", resolve, { once: true }); });
    }
  }
  // Resolves once the connection is settled, or in a second: Home then knows the state.
  function start() {
    if (stop || !wanted()) return undefined;
    if (!navigator.locks || !window.isSecureContext) { become("insecure"); return undefined; }
    const control = stop = new AbortController();
    become("waiting");
    navigator.locks.request(KEY, { signal: control.signal }, () => hold(control.signal)).catch(() => {});
    return new Promise(resolve => {
      const settled = next => { if (["on", "busy", "off"].includes(next)) resolve(); return !["on", "busy", "off"].includes(next); };
      watchers.add(settled);
      setTimeout(() => { watchers.delete(settled); resolve(); }, 1200);
    });
  }
  // On sign-out the choice stays, so the next sign-in connects again.
  function leave() {
    stop?.abort(); stop = null;
    socket?.close();
    become("off");
  }
  function choose(on) {
    localStorage.setItem(KEY, on ? "on" : "off");
    if (on) start(); else leave();
  }
  // Another tab turned it on or off for this browser.
  window.addEventListener("storage", event => { if (event.key === KEY && csrf) { if (wanted()) start(); else leave(); } });
  window.addEventListener("beforeunload", event => {
    if (active.size || Date.now() - usedAt < 60000) { event.preventDefault(); event.returnValue = ""; }
  });

  const help = () => tr(
    `Модель не отвечает этой вкладке. Проверьте, что сервер запущен и пускает страницу: для Ollama запустите её с OLLAMA_ORIGINS=${location.origin}, в LM Studio включите CORS. Если браузер спросит о доступе к устройствам в сети, разрешите.`,
    `The model does not answer this tab. Check that its server runs and accepts this page: start Ollama with OLLAMA_ORIGINS=${location.origin}, or turn on CORS in LM Studio. If the browser asks about access to local devices, allow it.`,
  );
  const offline = () => tr("Сначала подключите этот компьютер в блоке выше и не закрывайте вкладку.", "First connect this computer in the block above and keep the tab open.");

  // Names of the models a server on this computer offers; throws if the page cannot reach it.
  async function models(address) {
    if (!own(address)) throw new Error("address");
    const response = await fetch(address.replace(/\/+$/, "") + "/models", options);
    if (!response.ok) return [];
    return ((await response.json())?.data || []).map(item => String(item.id));
  }

  const STATES = {
    off: () => [tr("Не подключён", "Not connected"), ""],
    connecting: () => [tr("Подключается…", "Connecting…"), "info"],
    on: () => [tr("Подключён", "Connected"), "ok"],
    waiting: () => [tr("Подключён в другой вкладке", "Connected in another tab"), "ok"],
    busy: () => [tr("Подключён другой компьютер", "Another computer is connected"), "warn"],
    insecure: () => [tr("Нужен HTTPS или localhost", "Needs HTTPS or localhost"), "bad"],
  };
  function card() {
    const box = document.createElement("div"); box.className = "card bridge-card";
    const words = document.createElement("div"), title = document.createElement("h3"), about = document.createElement("p");
    title.textContent = tr("Модели на этом компьютере", "Models on this computer");
    about.className = "muted";
    about.textContent = tr(
      "Для Ollama, LM Studio и других серверов рядом с вами. Запросы к ним идут через эту вкладку: не закрывайте её и не давайте компьютеру уснуть во время звонка.",
      "For Ollama, LM Studio and other servers next to you. Requests to them go through this tab: keep it open and the computer awake during a call.",
    );
    words.append(title, about);
    const badge = document.createElement("span"), button = document.createElement("button");
    badge.setAttribute("role", "status");
    const draw = () => {
      const [text, tone] = STATES[state]();
      badge.textContent = text; badge.className = ("badge " + tone).trim();
      button.textContent = wanted() ? tr("Отключить", "Disconnect") : tr("Подключить", "Connect");
    };
    button.onclick = () => { choose(!wanted()); draw(); };
    draw();
    let shown = false;
    watchers.add(() => { draw(); shown = shown || box.isConnected; return !shown || box.isConnected; });
    box.append(words, badge, button);
    return box;
  }

  return { start, leave, card, models, help, offline, own, SERVERS, get state() { return state; } };
})();
