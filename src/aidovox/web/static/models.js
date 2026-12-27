"use strict";
// Settings → Models: one card per model, and what the decision model found in a finished call.
window.Models = (() => {
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const el = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  const router = (model, voice) => ["OpenRouter", "https://openrouter.ai/api/v1", model, false, voice];
  const other = [() => tr("Другой сервер", "Another server"), "", ""];
  const speech = [() => tr("Сервер на этом компьютере, через вкладку", "A server on this computer, through the tab"), "http://127.0.0.1:8000/v1", "", true];
  // What we recommend, with the rough price in dollars of a five-minute call, measured in
  // December 2026; Flash-Lite at its price from January 2027.
  const ADVISED = {
    stt: { model: "inworld/inworld-stt-1.5", name: "Inworld STT 1.5", price: 0.01 },
    llm: { model: "anthropic/claude-haiku-5.5", name: "Claude Haiku 5.5", price: 0.01 },
  };
  const SPEECH = [
    { model: "google/gemini-3.8-flash-lite-tts", name: "Gemini 3.8 Flash-Lite", price: 0.04, wait: 0.5, voices: { female: "Kore", male: "Charon" }, label: () => tr("Дешевле", "Cheaper") },
    { model: "elevenlabs/eleven-flash-v2.5", name: "Eleven Flash v2.5", price: 0.08, wait: 0.3, voices: { female: "sarah", male: "george" }, label: () => tr("Быстрее", "Faster") },
  ];
  // Name, address, model, through the tab, voice. Any other server with the same API works too.
  const KINDS = {
    stt: {
      icon: ["mic", "accent"],
      title: () => tr("Распознавание речи", "Speech recognition"),
      about: () => tr("Превращает слова собеседника в текст.", "Turns what the other side says into text."),
      services: [router(ADVISED.stt.model), speech, other],
    },
    llm: {
      icon: ["cpu", "violet"],
      title: () => tr("Диалог", "Dialogue"),
      about: () => tr("Решает, что ответить.", "Decides what to answer."),
      services: [
        router(ADVISED.llm.model),
        [() => tr("Ollama на этом компьютере, через вкладку", "Ollama on this computer, through the tab"), "http://127.0.0.1:11434/v1", "", true],
        [() => tr("LM Studio на этом компьютере, через вкладку", "LM Studio on this computer, through the tab"), "http://127.0.0.1:1234/v1", "", true],
        other,
      ],
    },
    tts: {
      icon: ["message", "teal"],
      title: () => tr("Синтез речи", "Speech synthesis"),
      about: () => tr("Озвучивает ответы.", "Speaks the answers."),
      services: [router(SPEECH[0].model, SPEECH[0].voices.male), speech, other],
    },
    decision: {
      icon: ["list-checks", "warn"],
      title: () => tr("Решения (decision-модель)", "Decisions (decision model)"),
      about: () => tr(
        "После звонка проверяет, достигнута ли цель. Без неё это решает модель диалога.",
        "Checks after a call whether the goal was met. Without it the dialogue model decides.",
      ),
      services: [
        ["TypeSafe · Jev", "https://api.typesafe.ai/v1", "jev-1.14.0"],
        ["OpenRouter · Jev", "https://openrouter.ai/api/v1", "jev-latest"],
        [() => tr("Ollama на этом компьютере, через вкладку", "Ollama on this computer, through the tab"), "http://127.0.0.1:11434/v1", "nimble", true],
        [() => tr("Ollama рядом с AidoVox", "Ollama next to AidoVox"), "http://127.0.0.1:11434/v1", "nimble"],
        other,
      ],
    },
  };
  const HINTS = {
    auth: () => tr("Сервис не принял ключ.", "The service rejected the key."),
    tab_connect: () => window.Bridge.help(),
    tab_browser: () => window.Bridge.offline(),
    connect: () => tr("Сервер не отвечает по этому адресу.", "No answer at this address."),
    container: () => tr(
      "Сервер не отвечает. Модель на вашем компьютере подключайте через вкладку. Если она рядом с AidoVox в Docker, укажите host.docker.internal вместо 127.0.0.1, а Ollama запустите с OLLAMA_HOST=0.0.0.0.",
      "No answer. Connect a model on your own computer through the tab. If it runs next to AidoVox in Docker, use host.docker.internal instead of 127.0.0.1 and start Ollama with OLLAMA_HOST=0.0.0.0.",
    ),
    model: () => tr("У сервера нет такой модели.", "The server has no such model."),
    timeout: () => tr("Модель не ответила вовремя.", "The model did not answer in time."),
    protocol: () =>
      tr("Сервер не ответил на пробный вопрос: проверьте адрес, модель и голос.", "The server did not answer a test question: check the address, the model and the voice."),
  };
  const loopback = (address) => /^http:\/\/(localhost|127(\.\d+){3}|\[::1\])(:|\/|$)/i.test(address);
  const origin = (address) => { try { return new URL(address).origin; } catch { return null; } };
  const plain = (address) => (address || "").trim().replace(/\/+$/, "");
  const place = (services, address, tab) => services.findIndex(([, url, , through]) => url === address && Boolean(through) === Boolean(tab));

  function badge(profile) {
    if (profile.placeholder) return [t("modelPlaceholder"), "warn"];
    if (profile.state === "active") return [tr("Включена", "On"), "ok"];
    if (profile.state === "failed") return [tr("Ошибка", "Failed"), "bad"];
    if (["tested", "saved_untested"].includes(profile.state)) return [tr("Выключена", "Off"), ""];
    return profile.component === "decision" ? [tr("По желанию", "Optional"), ""] : [tr("Не подключена", "Not connected"), ""];
  }

  // Synthetic models and those the app once ran itself have nothing to fill the form with.
  const usable = profile => profile.placeholder || !profile.base_url ? {} : profile;

  // The voices of a known model by gender; the names of other models are typed.
  const voicesOf = (catalog, model) => Object.entries(catalog).find(([start]) => model.startsWith(start))?.[1];
  const genderOf = (voices, name) => ["female", "male"].find(gender => voices?.[gender].includes(name));

  let playing = null; // the sample that sounds now, of any card
  const silence = () => { playing?.close(); playing = null; };

  function card(profile, catalog = {}) {
    const kind = KINDS[profile.component], optional = profile.component === "decision";
    const [first] = kind.services;
    let saved = usable(profile);
    const box = el("details", null, "card model-card decision-card");
    const head = el("summary", null, "model-head");
    const title = el("h3", kind.title());
    if (window.Calls) title.prepend(window.Calls.mark(...kind.icon));
    const state = el("span");
    const mark = (current) => {
      const [text, tone] = badge(current);
      state.textContent = text;
      state.className = ("badge " + tone).trim();
    };
    mark(profile);
    head.append(state, title, el("p", kind.about(), "muted"));
    const current = () => {
      const known = place(kind.services, saved.base_url || first[1], saved.via_browser);
      return kind.services[known < 0 ? kind.services.length - 1 : known];
    };
    const nameOf = ([name]) => typeof name === "function" ? name() : name;
    const line = el("span", null, "muted"), open = el("span", null, "model-open");
    const spokenBy = () => {
      const gender = saved.voice && genderOf(voicesOf(catalog, saved.model_id), saved.voice);
      return gender ? `${saved.voice}, ${gender === "female" ? tr("женский", "female") : tr("мужской", "male")}` : saved.voice;
    };
    const describe = () => {
      const chosen = current();
      line.hidden = !saved.model_id;
      line.textContent = saved.model_id ? [saved.model_id, spokenBy(), chosen[1] ? nameOf(chosen) : saved.base_url].filter(Boolean).join(" · ") : "";
      open.textContent = saved.model_id ? t("modelEdit") : tr("Подключить", "Connect");
    };
    describe();
    head.append(line, open);

    const body = el("div", null, "model-body");
    const field = (label, control) => {
      const row = el("label");
      row.append(el("span", label), control);
      body.append(row);
      control.row = row;
      return control;
    };
    const service = el("select");
    for (const [index, item] of kind.services.entries()) {
      const option = el("option", nameOf(item));
      option.value = String(index);
      service.append(option);
    }
    service.value = String(kind.services.indexOf(current()));
    field(tr("Сервис", "Service"), service);
    const address = field(tr("Адрес", "Address"), el("input"));
    const model = field(tr("Модель", "Model"), el("input"));
    const offered = el("datalist");
    offered.id = "models-" + profile.component;
    model.setAttribute("list", offered.id);
    body.append(offered);
    const voice = el("input");
    const picker = el("select"), listen = el("button", tr("Прослушать", "Listen"), "btn-compact");
    const speaks = profile.component === "tts";
    listen.type = "button";
    const genders = el("div", null, "segmented"), self = el("p", null, "muted");
    const choices = [["female", tr("Женский", "Female")], ["male", tr("Мужской", "Male")]].map(([value, label]) => {
      const button = el("button", label);
      button.type = "button";
      button.onclick = () => {
        if (genderOf(listed, voice.value) === value) return; // keep the name chosen in it
        gender = value;
        voice.value = listed[value][0];
        offerVoices();
      };
      genders.append(button);
      return [value, button];
    });
    if (speaks) {
      genders.setAttribute("role", "group");
      genders.setAttribute("aria-label", tr("Голос помощника", "Voice of the assistant"));
      body.append(genders);
      field(tr("Голос", "Voice"), picker);
      field(tr("Имя голоса", "Voice name"), voice);
      body.append(listen, self);
    }
    // The voices of the model, the gender chosen last, and whether the voice is one of a list.
    let listed, gender, known = false;
    // The typed name stays the only value: the list and the switch write to it.
    const offerVoices = () => {
      if (!speaks) return;
      const voices = voicesOf(catalog, model.value.trim());
      const has = () => Object.values(voices || {}).flat().includes(voice.value);
      // Another model has other names: keep at least the gender of the voice.
      // An ID typed by hand passes through unknown ones, so the gender outlives them.
      if (voices && voices !== listed && known && !has()) voice.value = voices[gender || "female"][0];
      listed = voices;
      const spoken = genderOf(voices, voice.value);
      if (spoken) gender = spoken;
      if (voices) known = has();
      picker.replaceChildren();
      for (const name of [...voices?.[gender] || [], ...voices?.neutral || []]) {
        const neutral = voices.neutral?.includes(name) ? tr(" (нейтральный)", " (neutral)") : "";
        const option = el("option", name[0].toUpperCase() + name.slice(1) + neutral);
        option.value = name;
        picker.append(option);
      }
      const other = el("option", tr("Другой голос…", "Another voice…"));
      other.value = "";
      picker.append(other);
      genders.hidden = picker.row.hidden = !voices;
      picker.value = has() ? voice.value : "";
      voice.row.hidden = has();
      for (const [value, button] of choices) {
        button.className = value === spoken ? "active" : "";
        button.setAttribute("aria-pressed", String(value === spoken));
      }
      self.textContent = spoken === "female" ? tr("О себе помощник скажет «я поняла».", "Speaks of itself as a woman in languages that show it.")
        : spoken === "male" ? tr("О себе помощник скажет «я понял».", "Speaks of itself as a man in languages that show it.")
        : tr("Пол голоса не указан: род для себя модель выберет сама.", "The voice has no known gender: the model chooses how to speak of itself.");
    };
    picker.onchange = () => {
      voice.value = picker.value;
      offerVoices();
    };
    // A listed name may be typed too; any other is the user's own, so another model keeps it.
    voice.onchange = () => { known = false; offerVoices(); };
    const tab = el("input"), tabLine = el("label", null, "check-line");
    tab.type = "checkbox";
    tab.checked = Boolean(saved.via_browser);
    tabLine.append(tab, el("span", tr("Модель на этом компьютере, через вкладку", "The model is on this computer, through the tab")));
    const token = field(tr("Ключ", "Key"), el("input"));
    body.append(tabLine);
    token.type = "password";
    token.autocomplete = "off";
    address.value = saved.base_url || first[1];
    model.value = saved.model_id || first[2];
    voice.value = (saved.model_id ? saved.voice : first[4]) || "";
    address.placeholder = "http://127.0.0.1:8000/v1";
    // The page can only reach these addresses; others go from the server.
    const throughTab = () => tab.checked && window.Bridge.own(address.value.trim());
    const adapt = () => {
      tabLine.hidden = !window.Bridge.own(address.value.trim());
      const kept = saved.credential_configured && origin(address.value) === origin(saved.base_url) && throughTab() === Boolean(saved.via_browser);
      // A sample uses the saved key, so only for the service it belongs to.
      listen.disabled = !saved.model_id || plain(address.value) !== plain(saved.base_url) || throughTab() !== Boolean(saved.via_browser);
      listen.title = listen.disabled ? tr("Сначала проверьте и включите модель этого сервиса", "First check and turn on a model of this service") : tr("Короткая фраза; облачный сервис может взять плату", "One short phrase, which a cloud service may bill");
      token.placeholder = kept ? tr("Ключ сохранён", "Key saved") : loopback(address.value.trim()) ? tr("Обычно не нужен", "Usually not needed") : "";
    };
    // Asks a server on this computer what it has, so nobody types model names by hand.
    let search = 0;
    const suggest = async () => {
      const turn = ++search;
      offered.replaceChildren();
      result.textContent = "";
      if (optional || !throughTab()) return;
      try {
        const names = await window.Bridge.models(address.value.trim());
        if (turn !== search) return;
        for (const name of names) {
          const option = el("option");
          option.value = name;
          offered.append(option);
        }
        if (!model.value && names.length === 1) model.value = names[0];
      } catch {
        if (turn === search) result.textContent = window.Bridge.help();
      }
    };
    service.onchange = () => {
      const [, url, name, through, speaker] = kind.services[Number(service.value)];
      address.value = url; model.value = name; tab.checked = Boolean(through); voice.value = speaker || "";
      adapt();
      offerVoices();
      suggest();
    };
    model.oninput = offerVoices;
    address.oninput = adapt;
    address.onchange = suggest;
    tab.onchange = () => { adapt(); suggest(); };
    adapt();
    offerVoices();
    body.append(el("p", optional
      ? tr(
          "Подойдёт любая decision-модель с API /v1/systemone, в том числе локальная. Внешний сервис получает цель и текст разговора.",
          "Any decision model with the /v1/systemone API works, local ones included. An external service receives the goal and the conversation.",
        )
      : tr(
          "Подойдёт любой сервер с OpenAI API. Проверка отправляет короткий запрос, облачный сервис может взять за него плату.",
          "Any server with the OpenAI API works. The check sends one short request, which a cloud service may bill.",
        ), "muted"));

    // Only this card is redrawn: the others may hold a key that is being typed.
    const redraw = next => {
      box.replaceWith(card(next, catalog));
      if (!optional && connected(next)) banner?.remove();
    };
    const result = el("p");
    result.setAttribute("role", "status");
    listen.onclick = () => run(async () => {
      if (!voice.value.trim()) { voice.focus(); return; }
      silence();
      const context = playing = new AudioContext(); // allowed only right after the click
      try {
        const { audio_base64 } = await api("/api/voice/voices/sample", { model_id: model.value.trim(), voice: voice.value.trim(), language });
        const sound = await context.decodeAudioData(Uint8Array.from(atob(audio_base64), char => char.charCodeAt(0)).buffer);
        if (playing !== context) return;
        if (!box.clientWidth) { silence(); return; } // the user left the screen meanwhile
        const player = context.createBufferSource();
        player.buffer = sound;
        player.connect(context.destination);
        player.onended = () => { if (playing === context) silence(); };
        player.start();
      } catch (error) {
        if (playing === context) silence();
        throw error;
      }
    }, listen).then(adapt); // the address may have changed while the button was busy
    // Saving and turning off never overlap, or a late save would turn the model on again.
    const alone = (button, other, action) => run(async () => {
      other.disabled = true;
      try { await action(); } finally { other.disabled = false; }
    }, button);
    const on = el("button", saved.active ? tr("Сохранить", "Save") : tr("Проверить и включить", "Check and turn on"), "primary");
    on.onclick = () => alone(on, off, async () => {
      const url = address.value.trim(), path = "/api/voice/profiles/" + profile.component;
      const payload = {
        source_kind: loopback(url) ? "local_endpoint" : "external_endpoint",
        adapter: optional ? "systemone" : "openai_compatible", model_id: model.value.trim(), base_url: url, via_browser: throughTab(), timeout_seconds: (origin(url) === origin(saved.base_url) && saved.timeout_seconds) || (optional ? 10 : 60), headers: {},
      };
      if (voice.value.trim()) payload.voice = voice.value.trim();
      if (token.value.trim()) payload.token = token.value.trim();
      result.textContent = tr("Проверяем…", "Checking…");
      let stored = false;
      // Saving turns the model off until it passes the check again.
      const stopped = () => {
        mark({ state: "failed" });
        off.hidden = true;
        on.textContent = tr("Проверить и включить", "Check and turn on");
      };
      try {
        saved = usable(await api(path, payload, "PUT"));
        stored = true;
        token.value = "";
        describe();
        adapt();
        const { health } = await api(path + "/test", {});
        if (!health.ok) {
          stopped();
          const code = payload.via_browser && ["connect", "browser"].includes(health.code) ? "tab_" + health.code
            : health.code === "connect" && loopback(url) ? "container" : health.code;
          result.textContent = (HINTS[code]?.() || t("voiceHealth_" + code)) + " " + tr("Модель выключена.", "The model is off.");
          return;
        }
        redraw(await api(path + "/activate", {}));
      } catch (error) {
        if (stored) stopped();
        result.textContent = "";
        throw error;
      }
    });
    const actions = el("div", null, "actions");
    actions.append(on);
    const off = el("button", tr("Выключить", "Turn off"));
    off.hidden = !profile.active || !optional; // the others are replaced, not turned off
    off.onclick = () => alone(off, on, async () => {
      redraw(await api("/api/voice/profiles/decision/deactivate", {}));
    });
    actions.append(off);
    body.append(actions, result);
    box.append(head, body);
    return box;
  }

  const connected = profile => Boolean(profile.active && usable(profile).model_id);

  let banner = null;
  // Shown while no model is connected: leads to the setup with one key.
  function start(profiles, open) {
    if (profiles.some(profile => profile.component !== "decision" && connected(profile))) return null;
    const box = banner = el("div", null, "card quick-start");
    const go = el("button", tr("Быстрая настройка", "Quick setup"), "primary");
    go.type = "button";
    go.onclick = () => run(open, go);
    box.append(
      el("h3", tr("Модели ещё не подключены", "No models are connected yet")),
      el("p", tr("Один ключ OpenRouter включит рекомендуемые модели. Свои и локальные подключаются в карточках ниже.", "One OpenRouter key turns on the recommended models. Connect your own and local ones in the cards below."), "muted"),
      go,
    );
    return box;
  }

  // The recommended set over the inputs of the quick setup, which stay the only values.
  function advice(fields, catalog = {}) {
    const box = el("div", null, "model-advice");
    const line = (title, ...cells) => {
      const item = el("div", null, "model-advice-row");
      item.append(el("strong", title), ...cells);
      box.append(item);
    };
    const money = price => "~$" + price.toFixed(2).replace(".", tr(",", "."));
    const choice = (label, items) => {
      const group = el("div", null, "segmented");
      group.setAttribute("role", "group");
      group.setAttribute("aria-label", label);
      for (const [text, active, choose] of items) {
        const button = el("button", text, active ? "active" : "");
        button.type = "button";
        button.setAttribute("aria-pressed", String(active));
        button.onclick = () => { if (!active) { choose(); draw(); } };
        group.append(button);
      }
      return group;
    };
    let spoken = "male", known = false;
    function draw(typing = false) {
      if (typing) known = false; // a name the user typed, whatever the model is
      box.replaceChildren();
      const value = key => fields[key].value.trim();
      const speech = SPEECH.find(item => item.model === value("tts")), voices = voicesOf(catalog, value("tts"));
      const listed = name => Object.values(voices).flat().includes(name);
      // The voice of another model does not fit this one; a name the user typed is kept.
      if (voices && !typing && !listed(value("voice")) && (known || !value("voice"))) fields.voice.value = speech?.voices[spoken] || voices[spoken][0];
      const found = { stt: ADVISED.stt.model === value("stt") && ADVISED.stt, llm: ADVISED.llm.model === value("llm") && ADVISED.llm, tts: speech };
      const price = key => el("span", found[key] ? money(found[key].price) : "", "muted");
      const gender = genderOf(voices, value("voice"));
      spoken = gender || spoken;
      if (voices) known = listed(value("voice"));
      line(KINDS.stt.title(), el("span", found.stt?.name || value("stt")), price("stt"));
      line(KINDS.llm.title(), el("span", found.llm?.name || value("llm")), price("llm"));
      const engine = el("div");
      engine.append(
        choice(KINDS.tts.title(), SPEECH.map(item => [item.label(), item === speech, () => {
          fields.tts.value = item.model;
          fields.voice.value = item.voices[spoken];
        }])),
        el("small", speech ? speech.name + tr(", первое слово через ~", ", first word in ~") + String(speech.wait).replace(".", tr(",", ".")) + tr(" с", " s") : value("tts"), "muted"),
      );
      line(KINDS.tts.title(), engine, price("tts"));
      const speaker = el("span", value("voice"), "muted");
      line(tr("Голос", "Voice"), voices
        ? choice(tr("Голос помощника", "Voice of the assistant"), [["female", tr("Женский", "Female")], ["male", tr("Мужской", "Male")]].map(([key, text]) => [text, key === gender, () => {
            fields.voice.value = speech?.voices[key] || voices[key][0];
          }]))
        : el("span"), speaker);
      if (Object.values(found).every(Boolean))
        line(tr("Итого", "Total"), el("span", tr("за разговор на 5 минут, без телефонной связи; цены OpenRouter могут измениться", "for a five-minute call without telephony; OpenRouter prices may change"), "muted"), el("strong", money(found.stt.price + found.llm.price + found.tts.price)));
    }
    for (const field of Object.values(fields)) field.oninput = () => draw(field === fields.voice);
    draw();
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

  return { ADVISED, SPEECH, advice, card, checks, start };
})();
