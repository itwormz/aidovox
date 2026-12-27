/* Guided setup uses the same account preferences and provider APIs as Settings. */
function createSetup({ tr, node, button, row, info, panel, options, langs, home, create, lines }) {
  const box = $("setup-panel");
  const input = (parent, id, name, value = "", type = "text") => {
    const field = pickerControl(parent, "setup-" + id, name, "input");
    field.type = type;
    field.autocomplete = "off";
    field.value = value;
    field.required = true;
    return field;
  };
  let version = 0;
  async function open(step = 0) {
    if (!administrator) return;
    const thisVersion = ++version;
    const steps = ["OpenRouter", "Telnyx", t("assistant"), tr("Проверка", "Review")];
    const nav = node("div", null, "setup-progress");
    for (const [i, title] of steps.entries()) {
      const b = button("", () => open(i));
      b.append(node("span", String(i + 1)), node("strong", title));
      if (i === step) b.setAttribute("aria-current", "step");
      nav.append(b);
    }
    const card = panel(steps[step]);
    const later = button(tr("Настроить позже", "Set up later"), () => home(), "text-action");
    const top = row(node("h1", t("wizard")), later);
    const frame = node("div", null, "setup-frame");
    frame.append(top, nav, card);
    box.replaceChildren(frame);
    show("setup-panel");
    const result = node("p", "", "setup-result");
    result.setAttribute("role", "status");
    const skip = button(tr("Пропустить", "Skip"), () => open(step + 1), "text-action");
    const next = () => {
      if (version === thisVersion && !box.hidden) return open(step + 1);
    };
    const request = async (fn) => {
      result.textContent = tr("Проверяем подключение…", "Checking connection…");
      try {
        await fn();
      } catch (e) {
        result.textContent = t(e.message);
        throw e;
      }
    };
    if (step === 0) {
      const [profiles, voices] = await Promise.all([api("/api/voice/profiles"), api("/api/voice/voices")]);
      const { ADVISED, SPEECH, advice } = window.Models;
      const current = Object.fromEntries(profiles.map((p) => [p.component, p]));
      const exists = profiles.some((p) => p.component !== "decision" && p.state !== "missing");
      card.append(
        info(
          tr(
            "Один ключ для распознавания речи, ответов и озвучивания. Используйте ключ для запросов к моделям.",
            "One inference key for transcription, replies and speech.",
          ),
        ),
      );
      if (exists)
        card.append(
          node(
            "p",
            tr(
              "После успешной проверки все три профиля будут заменены. Чтобы сохранить текущие, пропустите этот шаг.",
              "Successful checks replace all three profiles. Skip to keep your current profiles.",
            ),
            "notice",
          ),
        );
      const grid = node("div", null, "setup-grid"), more = node("details");
      more.append(node("summary", tr("Другие модели OpenRouter", "Other OpenRouter models")), grid);
      const fields = {};
      for (const [key, title, model] of [
        ["stt", tr("Распознавание · STT", "Transcription · STT"), ADVISED.stt.model],
        ["llm", tr("Ответы · LLM", "Responses · LLM"), ADVISED.llm.model],
        ["tts", tr("Синтез · TTS", "Speech · TTS"), SPEECH[0].model],
        ["voice", tr("Голос", "Voice"), ""],
      ]) {
        const source = current[key === "voice" ? "tts" : key];
        const value =
          source?.base_url === "https://openrouter.ai/api/v1" &&
          (key === "voice" ? source.voice : source.model_id);
        fields[key] = input(grid, key, title, value || model);
        fields[key].maxLength = key === "voice" ? 64 : 128;
      }
      card.append(advice(fields, voices), more);
      const token = input(card, "router", tr("Ключ OpenRouter", "OpenRouter API key"), "", "password");
      const check = button(
        tr("Проверить и активировать", "Check and activate"),
        async () => {
          for (const f of [token, ...Object.values(fields)])
            if (!f.value.trim()) {
              if (f !== token) more.open = true;
              f.focus();
              return;
            }
          if (
            !(await askConfirm(
              tr(
                "Отправить три тестовых запроса в OpenRouter? Провайдер может списать средства. Успешная проверка активирует выбранные модели.",
                "Send three potentially billable test requests to OpenRouter? All three models will be activated on success.",
              ),
              { title: tr("Платная проверка", "Billable check"), ok: tr("Проверить", "Check") },
            ))
          )
            return;
          await request(async () => {
            const values = Object.fromEntries(Object.entries(fields).map(([k, f]) => [k, f.value.trim()]));
            const data = await api("/api/voice/openrouter", {
              ...values,
              token: token.value.trim(),
              confirm_paid_tests: true,
            });
            token.value = "";
            if (!data.ok) {
              const hint = {
                auth: tr("Проверьте ключ и доступ к модели.", "Check the key and model access."),
                model: tr("Проверьте ID модели.", "Check the model ID."),
                protocol: tr("Проверьте баланс, модель и голос.", "Check balance, model and voice."),
              };
              result.textContent = data.component.toUpperCase() + " · " + (hint[data.error] || data.error);
              return;
            }
            await next();
          });
        },
        "primary",
      );
      card.append(result, row(skip, check));
    } else if (step === 1) {
      card.append(
        info(
          tr(
            "После проверки ключа выберите номер и активный исходящий профиль. Перед изменениями вы увидите план подключения SIP.",
            "Choose a caller ID and enabled outbound profile. Review the SIP plan before applying.",
          ),
        ),
      );
      const status = await api("/api/telephony/status");
      const token = input(card, "telnyx", "Telnyx API key", "", "password");
      if (status.telnyx.configured) {
        token.placeholder = tr("Ключ сохранён", "Key saved");
        token.required = false;
      }
      const reportBox = node("div"),
        planBox = node("div", null, "telnyx-plan");
      const check = button(
        tr("Проверить и выбрать номер", "Check and select number"),
        async () => {
          if (token.required && !token.value.trim()) {
            token.focus();
            return;
          }
          planBox.replaceChildren();
          reportBox.replaceChildren();
          await request(async () => {
            const path = "/api/telephony/telnyx";
            const data = token.value.trim()
              ? await api(path, { token: token.value.trim() }, "PUT")
              : await api(path);
            token.value = "";
            token.required = !data.configured;
            token.placeholder = tr("Ключ сохранён", "Key saved");
            result.textContent = "";
            for (const c of data.checks) {
              if (c.id === "connections" && c.status === "fail") continue;
              reportBox.append(
                node(
                  "p",
                  [c.label, c.detail, c.hint].filter(Boolean).join(" · "),
                  c.status === "ok" ? "muted" : "notice",
                ),
              );
            }
            if (data.checks.some((c) => c.id === "token" && c.status !== "ok")) return;
            const plan = await api(path + "/provision/preview", {});
            renderTelnyxPlan(planBox, plan, async () => {
              await lines();
              await next();
            });
          });
        },
        "primary",
      );
      card.append(row(skip, check), result, reportBox, planBox);
    } else if (step === 2) {
      const { settings } = await api("/api/calls/runtime/prompts");
      const lang = pickerControl(
        card,
        "setup-language",
        tr("Начальный язык новых звонков", "Initial language for new calls"),
      );
      options(lang, Object.entries(langs), settings.initial_language || language);
      const greeting = pickerControl(
        card,
        "setup-greeting",
        tr("Как представиться", "Opening line"),
        "textarea",
      );
      greeting.rows = 2;
      greeting.value = settings.greetings[lang.value];
      greeting.oninput = () => (settings.greetings[lang.value] = greeting.value);
      lang.onchange = () => (greeting.value = settings.greetings[lang.value]);
      const base = pickerControl(card, "setup-base", tr("Базовый промпт", "Base prompt"), "textarea");
      base.rows = 5;
      base.value = settings.base;
      card.append(
        info(
          tr(
            "Изменения потребуют повторной проверки сценариев. Все шаблоны доступны в настройках помощника.",
            "Changes require a new scenario review. All templates are available in Assistant settings.",
          ),
        ),
      );
      const save = button(
        tr("Сохранить и продолжить", "Save and continue"),
        async () => {
          if (!base.value.trim() || Object.values(settings.greetings).some((v) => !v.trim())) {
            result.textContent = tr("Заполните промпт и приветствия.", "Complete the prompt and greetings.");
            return;
          }
          settings.initial_language = lang.value;
          settings.base = base.value.trim();
          window.Assistant.adopt(await api("/api/calls/runtime/prompts", settings, "PUT"));
          await lines();
          await next();
        },
        "primary",
      );
      card.append(result, row(skip, save));
    } else {
      const data = await api("/api/readiness");
      const states = Object.fromEntries(data.components.map((c) => [c.component, c.state]));
      const checks = [
        ["STT", states.stt === "active", 0],
        ["LLM", states.llm === "active", 0],
        ["TTS", states.tts === "active", 0],
        [tr("Голос", "Voice"), states.voice === "ready", 0],
        [tr("Регистрация SIP", "SIP registration"), states.telephony === "ready", 1],
        ["AudioSocket", data.runtime_enabled, null],
      ];
      for (const [title, ok, where] of checks) {
        const offline = states[title.toLowerCase()] === "browser_offline";
        const issue = offline
          ? button(tr("Подключить компьютер", "Connect the computer"), () => loadModels(), "text-action")
          : where === null
            ? info(tr("Включите голосовой сервер", "Enable the voice server"))
            : button(
                where === 1 ? tr("Проверить линию", "Check line") : tr("Настроить", "Configure"),
                () => open(where),
                "text-action",
              );
        card.append(row(node("strong", title), ok ? node("span", tr("Готово", "Ready"), "badge ok") : issue));
      }
      const ready = data.can_call && data.runtime_enabled;
      card.append(
        info(
          ready
            ? tr(
                "Можно подготовить звонок. Номер будет набран только после подтверждения.",
                "Create a call and review it before dialing.",
              )
            : tr(
                "Регистрация линии может занять несколько секунд. Проверьте статус ещё раз.",
                "SIP registration may take a few seconds. Refresh the status.",
              ),
        ),
      );
      card.append(
        row(
          button(tr("Обновить статус", "Refresh"), () => open(3)),
          button(
            ready ? t("newCall") : tr("К звонкам", "Go to calls"),
            async () => {
              await home();
              if (ready) await create();
            },
            "primary",
          ),
        ),
      );
    }
  }
  return open;
}
