"use strict";
// Upcoming calls → Balances: what is left on the accounts that calls are paid from.
window.Balances = (() => {
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const el = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  const locale = () => (language === "ru" ? "ru-RU" : "en-US");
  const amount = (value, unit) =>
    unit === "characters"
      ? Math.round(value).toLocaleString(locale()) + tr(" симв.", " chars")
      : value.toLocaleString(locale(), { style: "currency", currency: unit, maximumFractionDigits: 2 });
  const component = (name) =>
    ({
      telephony: tr("телефония", "telephony"),
      stt: tr("распознавание", "recognition"),
      llm: tr("модель", "model"),
      tts: tr("голос", "voice"),
    })[name] || name;
  const kind = (name) =>
    ({
      account: tr("на счёте", "on the account"),
      virtual: tr("мой баланс", "my balance"),
      key_limit: tr("лимит ключа", "key limit"),
    })[name];
  const problem = (name) =>
    ({
      auth: tr("Провайдер отклонил ключ.", "The provider rejected the key."),
      unreachable: tr("Не удалось получить баланс.", "Could not get the balance."),
      not_supported: tr("Провайдер не сообщает баланс.", "This provider does not report a balance."),
      management_key: tr("Ключ управления больше не действует.", "The management key no longer works."),
    })[name];
  const failure = (error) =>
    ({
      management_key_rejected: tr(
        "OpenRouter не принял этот ключ. Нужен именно ключ управления (management key).",
        "OpenRouter did not accept this key. It must be a management key.",
      ),
      provider_unreachable: tr("Провайдер не отвечает. Повторите позже.", "The provider does not answer. Try again later."),
    })[error.message] || tr("Не получилось сохранить.", "Could not save.");

  function describe(source) {
    const parts = source.amounts.map((a) => {
      const total = a.total != null ? tr(" из ", " of ") + amount(a.total, source.unit) : "";
      return amount(a.remaining, source.unit) + total + " · " + kind(a.kind);
    });
    if (!parts.length && source.spending)
      parts.push(tr("потрачено ", "spent ") + amount(source.spending.total, source.unit));
    return parts;
  }

  function field(form, label, type, value, hint) {
    const box = el("label");
    const input = el("input");
    input.type = type;
    if (type === "number") Object.assign(input, { min: "0", step: "any", inputMode: "decimal" });
    if (type === "password") input.autocomplete = "off";
    input.value = value ?? "";
    box.append(el("span", label), input);
    if (hint) box.append(el("small", hint, "muted"));
    form.append(box);
    return input;
  }

  function settings(source, redraw) {
    const details = el("details");
    details.append(el("summary", tr("Настроить", "Set up")));
    const state = el("p", null, "muted");
    state.setAttribute("role", "status");
    const save = (label, action, cls) => {
      const item = el("button", label, cls);
      item.type = "button";
      item.onclick = async () => {
        item.disabled = true;
        try {
          redraw(await action());
        } catch (error) {
          state.textContent = failure(error);
        } finally {
          item.disabled = false;
        }
      };
      return item;
    };
    const path = "/api/balances/" + encodeURIComponent(source.id);
    const number = (input) => (input.value.trim() === "" ? null : Number(input.value));

    if (source.amounts.length || source.can_set_virtual) {
      const threshold = field(
        details,
        tr("Предупреждать, когда останется меньше", "Warn when less than this is left"),
        "number",
        source.threshold,
      );
      details.append(
        save(tr("Сохранить порог", "Save threshold"), () => api(path, { threshold: number(threshold) }, "PUT")),
      );
    }
    if (source.can_set_virtual) {
      const current = source.amounts.find((a) => a.kind === "virtual");
      const virtual = field(
        details,
        tr("Мой баланс, $", "My balance, $"),
        "number",
        current?.total,
        tr(
          "Впишите сумму, которая есть сейчас. Дальше вычитаем всё, что потратит этот ключ.",
          "Enter what you have now. Everything this key spends is counted down from it.",
        ),
      );
      details.append(
        save(tr("Начать отсчёт", "Start counting"), () => {
          const value = number(virtual);
          if (!(value > 0)) throw new Error("invalid");
          return api(path, { virtual_amount: value }, "PUT");
        }),
      );
      if (current || source.virtual_outdated)
        details.append(save(tr("Убрать", "Remove"), () => api(path, { virtual_amount: null }, "PUT")));
    }
    if (source.can_add_management_key) {
      const keyPath = "/api/balances/openrouter.ai/management-key";
      if (source.management_key)
        details.append(
          el("p", tr("Ключ управления сохранён.", "The management key is saved."), "muted"),
          save(tr("Удалить ключ управления", "Delete management key"), () => api(keyPath, {}, "DELETE")),
        );
      else {
        const token = field(
          details,
          tr("Ключ управления (необязательно)", "Management key (optional)"),
          "password",
          "",
          tr(
            "Показывает остаток всего счёта. У такого ключа больше прав, чем у обычного: он управляет другими ключами. Хранится только на вашем сервере.",
            "Shows what is left on the whole account. It has more rights than an ordinary key: it manages other keys. It is kept only on your server.",
          ),
        );
        details.append(
          save(tr("Сохранить ключ", "Save key"), () => api(keyPath, { token: token.value.trim() }, "PUT")),
        );
      }
    }
    details.append(state);
    return details;
  }

  function line(source, redraw) {
    const box = el("div", null, "balance");
    const head = el("div", null, "spread");
    const name = el("div");
    name.append(el("strong", source.title), el("small", source.components.map(component).join(", "), "muted"));
    const values = el("div", null, "balance-values");
    for (const text of describe(source)) values.append(el("span", text));
    if (source.low) values.append(el("span", tr("Мало средств", "Running low"), "badge warn"));
    head.append(name, values);
    box.append(head);
    const spent = source.spending;
    if (spent && spent.day != null && spent.month != null)
      box.append(
        el(
          "small",
          tr("Расход ключа: сегодня ", "Spent by the key: today ") +
            amount(spent.day, source.unit) +
            tr(", за месяц ", ", this month ") +
            amount(spent.month, source.unit),
          "muted",
        ),
      );
    if (source.problem) box.append(el("p", problem(source.problem), "muted"));
    if (source.virtual_outdated)
      box.append(
        el(
          "p",
          tr("Ключ заменён: задайте «Мой баланс» заново.", "The key was replaced: set “My balance” again."),
          "muted",
        ),
      );
    if (source.billing_url) {
      const link = el("a", tr("Кабинет провайдера", "Provider's billing page"));
      Object.assign(link, { href: source.billing_url, target: "_blank", rel: "noopener noreferrer" });
      box.append(link);
    }
    if (source.amounts.length || source.can_set_virtual) box.append(settings(source, redraw));
    return box;
  }

  let session = 0; // a reply that arrives after signing out is not shown

  // Signing out: removes the figures and a key that was typed but not saved.
  function clear(target) {
    session += 1;
    target.hidden = true;
    target.replaceChildren();
  }

  function draw(target, balances) {
    target.hidden = false;
    if (!balances.length)
      return target.replaceChildren(
        el("p", tr("Платных подключений пока нет.", "There are no paid connections yet."), "muted"),
      );
    const drawn = session;
    const redraw = (reply) => {
      if (drawn === session) draw(target, reply.balances);
    };
    const head = el("div", null, "spread");
    const refresh = el("button", tr("Обновить", "Refresh"), "text-action");
    refresh.type = "button";
    refresh.onclick = async () => {
      refresh.disabled = true;
      try {
        redraw(await api("/api/balances?refresh=true"));
      } catch {
        refresh.disabled = false;
      }
    };
    head.append(el("h2", tr("Остатки", "What is left")), refresh);
    target.replaceChildren(head, ...balances.map((source) => line(source, redraw)));
  }

  async function render(target) {
    const asked = session;
    try {
      const { balances } = await api("/api/balances");
      if (asked === session) draw(target, balances);
    } catch {
      if (asked !== session) return;
      clear(target);
      target.hidden = false;
      target.append(el("p", tr("Не удалось получить балансы.", "Could not get the balances."), "muted"));
    }
  }

  // The home page: one figure per account that reports it.
  async function summary() {
    try {
      const { balances } = await api("/api/balances");
      return balances
        .filter((source) => source.amounts.length)
        .map((source) => {
          const lowest = source.amounts.reduce((a, b) => (b.remaining < a.remaining ? b : a));
          return { title: source.title, low: source.low, text: amount(lowest.remaining, source.unit) };
        });
    } catch {
      return [];
    }
  }

  // One line for the call confirmation; never delays the call for long.
  async function warning() {
    const timeout = new Promise((resolve) => setTimeout(resolve, 3000, null));
    const reply = await Promise.race([api("/api/balances").catch(() => null), timeout]);
    const low = (reply?.balances || []).filter((source) => source.low);
    if (!low.length) return "";
    return (
      tr("⚠ Мало средств: ", "⚠ Running low: ") +
      low.map((source) => source.title + " — " + describe(source).join("; ")).join(". ")
    );
  }

  return { render, clear, summary, warning, draw, describe };
})();
