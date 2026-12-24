"use strict";
// Settings → Models: the optional decision model, and what it found in a finished call.
window.Decision = (() => {
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const el = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  // They all speak the same /v1/systemone format, so any other server with it works too.
  const SERVICES = [
    ["TypeSafe · Jev", "https://api.typesafe.ai/v1", "jev-1.14.0"],
    ["OpenRouter · Jev", "https://openrouter.ai/api/v1", "jev-latest"],
    [() => tr("Ollama на этом компьютере, через вкладку", "Ollama on this computer, through the tab"), "http://127.0.0.1:11434/v1", "nimble", true],
    [() => tr("Ollama рядом с AidoVox", "Ollama next to AidoVox"), "http://127.0.0.1:11434/v1", "nimble"],
    [() => tr("Другой сервер", "Another server"), "", ""],
  ];
  const HINTS = {
    auth: () => tr("Сервис не принял ключ.", "The service rejected the key."),
    tab_connect: () => window.Bridge.help(),
    tab_browser: () => window.Bridge.offline(),
    connect: () => tr("Сервер не отвечает по этому адресу.", "No answer at this address."),
    container: () => tr(
      "Сервер не отвечает. Если AidoVox запущен в Docker, укажите host.docker.internal вместо 127.0.0.1 и запустите Ollama с OLLAMA_HOST=0.0.0.0.",
      "No answer. If AidoVox runs in Docker, use host.docker.internal instead of 127.0.0.1 and start Ollama with OLLAMA_HOST=0.0.0.0.",
    ),
    protocol: () =>
      tr("Сервер не ответил на пробный вопрос: проверьте адрес и модель.", "The server did not answer a test question: check the address and the model."),
  };
  const loopback = (address) => /^http:\/\/(localhost|127(\.\d+){3}|\[::1\])(:|\/|$)/i.test(address);
  const place = (address, tab) => SERVICES.findIndex(([, url, , through]) => url === address && Boolean(through) === Boolean(tab));

  function badge(profile) {
    if (profile.state === "active") return [tr("Включена", "On"), "ok"];
    if (profile.state === "failed") return [tr("Ошибка", "Failed"), "bad"];
    return profile.state === "tested" ? [tr("Выключена", "Off"), ""] : [tr("По желанию", "Optional"), ""];
  }

  function card(profile) {
    const box = el("details", null, "card model-card decision-card");
    const head = el("summary", null, "model-head");
    const title = el("h3", tr("Решения (decision-модель)", "Decisions (decision model)"));
    if (window.Calls) title.prepend(window.Calls.mark("list-checks", "warn"));
    const state = el("span");
    const mark = (current) => {
      const [text, tone] = badge(current);
      state.textContent = text;
      state.className = ("badge " + tone).trim();
    };
    mark(profile);
    const about = el("p", tr(
      "После звонка проверяет, достигнута ли цель. Без неё это решает модель диалога.",
      "Checks after a call whether the goal was met. Without it the dialogue model decides.",
    ), "muted");
    head.append(state, title, about);
    if (profile.model_id) head.append(el("span", profile.model_id, "muted"));
    head.append(el("span", profile.model_id ? t("modelEdit") : tr("Подключить", "Connect"), "model-open"));

    const body = el("div", null, "model-body");
    const field = (label, control) => {
      const line = el("label");
      line.append(el("span", label), control);
      body.append(line);
      return control;
    };
    const service = el("select");
    for (const [index, [name]] of SERVICES.entries()) {
      const option = el("option", typeof name === "function" ? name() : name);
      option.value = String(index);
      service.append(option);
    }
    const known = place(profile.base_url || SERVICES[0][1], profile.via_browser);
    service.value = String(known < 0 ? SERVICES.length - 1 : known);
    field(tr("Сервис", "Service"), service);
    const address = field(tr("Адрес", "Address"), el("input"));
    const model = field(tr("Модель", "Model"), el("input"));
    const tab = el("input"), tabLine = el("label", null, "check-line");
    tab.type = "checkbox";
    tab.checked = Boolean(profile.via_browser);
    tabLine.append(tab, el("span", tr("Модель на этом компьютере, через вкладку", "The model is on this computer, through the tab")));
    const token = field(tr("Ключ", "Key"), el("input"));
    body.append(tabLine);
    token.type = "password";
    token.autocomplete = "off";
    address.value = profile.base_url || SERVICES[0][1];
    model.value = profile.model_id || SERVICES[0][2];
    address.placeholder = "http://127.0.0.1:8000/v1";
    const adapt = () => {
      const local = loopback(address.value.trim());
      tabLine.hidden = !local;
      if (!local) tab.checked = false;
      const saved = profile.credential_configured && address.value.trim() === profile.base_url && tab.checked === Boolean(profile.via_browser);
      token.placeholder = saved ? tr("Ключ сохранён", "Key saved") : loopback(address.value.trim()) ? tr("Обычно не нужен", "Usually not needed") : "";
    };
    service.onchange = () => {
      const [, url, name, through] = SERVICES[Number(service.value)];
      address.value = url; model.value = name; tab.checked = Boolean(through);
      adapt();
    };
    address.oninput = tab.onchange = adapt;
    adapt();
    body.append(el("p", tr(
      "Подойдёт любая decision-модель с API /v1/systemone, в том числе локальная. Внешний сервис получает цель и текст разговора.",
      "Any decision model with the /v1/systemone API works, local ones included. An external service receives the goal and the conversation.",
    ), "muted"));

    // Another screen may be open by the time the check ends.
    const reload = async () => { if (box.isConnected && !$("models-panel").hidden) await loadModels(); };
    const result = el("p");
    result.setAttribute("role", "status");
    // Saving and turning off never overlap, or a late save would turn the model on again.
    const alone = (button, other, action) => run(async () => {
      other.disabled = true;
      try { await action(); } finally { other.disabled = false; }
    }, button);
    const on = el("button", profile.active ? tr("Сохранить", "Save") : tr("Проверить и включить", "Check and turn on"), "primary");
    on.onclick = () => alone(on, off, async () => {
      const url = address.value.trim(), path = "/api/voice/profiles/decision";
      const payload = {
        source_kind: loopback(url) ? "local_endpoint" : "external_endpoint",
        adapter: "systemone", model_id: model.value.trim(), base_url: url, via_browser: tab.checked, timeout_seconds: 10, headers: {},
      };
      if (token.value.trim()) payload.token = token.value.trim();
      result.textContent = tr("Проверяем…", "Checking…");
      let saved = false;
      // Saving turns the model off until it passes the check again.
      const stopped = () => {
        mark({ state: "failed" });
        off.hidden = true;
        on.textContent = tr("Проверить и включить", "Check and turn on");
      };
      try {
        await api(path, payload, "PUT");
        saved = true;
        token.value = "";
        const { health } = await api(path + "/test", {});
        if (!health.ok) {
          stopped();
          const code = payload.via_browser && ["connect", "browser"].includes(health.code) ? "tab_" + health.code
            : health.code === "connect" && loopback(url) ? "container" : health.code;
          result.textContent = (HINTS[code]?.() || t("voiceHealth_" + code)) + " " + tr("Модель выключена.", "The model is off.");
          return;
        }
        await api(path + "/activate", {});
      } catch (error) {
        if (saved) stopped();
        result.textContent = "";
        throw error;
      }
      await reload();
    });
    const actions = el("div", null, "actions");
    actions.append(on);
    const off = el("button", tr("Выключить", "Turn off"));
    off.hidden = !profile.active;
    off.onclick = () => alone(off, on, async () => {
      await api("/api/voice/profiles/decision/deactivate", {});
      await reload();
    });
    actions.append(off);
    body.append(actions, result);
    box.append(head, body);
    return box;
  }

  // The success criteria of a call with what the model found, or nothing to show.
  function checks(summary) {
    if (summary?.goal_check === "failed")
      return [el("p", tr("Decision-модель не ответила, исход указала модель диалога.", "The decision model did not answer; the dialogue model gave the outcome."), "muted")];
    if (!summary?.criteria?.length) return [];
    const list = el("ul", null, "criteria");
    for (const { text, met } of summary.criteria) {
      const [sign, tone, meaning] = met === true ? ["✓", "ok", tr("выполнено", "met")] : met === false ? ["✗", "bad", tr("не выполнено", "not met")] : ["?", "warn", tr("неясно", "unclear")];
      const mark = el("span", sign, "tone-" + tone), line = el("li");
      mark.title = meaning;
      mark.setAttribute("aria-label", meaning);
      mark.setAttribute("role", "img");
      line.append(mark, el("span", text));
      list.append(line);
    }
    return [el("h3", tr("Признаки успеха", "Success criteria")), list];
  }

  return { card, checks };
})();
