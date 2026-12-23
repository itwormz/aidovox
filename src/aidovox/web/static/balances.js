"use strict";
// Settings → Balances: what is left on the accounts that calls are paid from.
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

  const GLYPHS = { telephony: "phone", stt: "mic", llm: "cpu", tts: "message" };
  const TONES = { telephony: "teal", stt: "accent", llm: "violet", tts: "teal" };
  const icon = (name) => window.Workspace?.ui?.icon(name) || "";

  function settings(source, redraw) {
    const box = el("div", null, "balance-settings");
    const state = el("p", null, "field-error");
    state.setAttribute("role", "status");
    const save = (label, action, cls = "btn-compact") => {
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
    const part = () => {
      const section = el("section");
      box.append(section);
      return section;
    };
    const path = "/api/balances/" + encodeURIComponent(source.id);
    const number = (input) => (input.value.trim() === "" ? null : Number(input.value));

    if (source.can_set_virtual) {
      const section = part();
      const current = source.amounts.find((a) => a.kind === "virtual");
      const virtual = field(
        section,
        tr("Мой баланс, $", "My balance, $"),
        "number",
        current?.total,
        tr(
          "Впишите сумму, которая есть сейчас. Дальше вычитаем всё, что потратит этот ключ.",
          "Enter what you have now. Everything this key spends is counted down from it.",
        ),
      );
      section.append(
        save(tr("Начать отсчёт", "Start counting"), () => {
          const value = number(virtual);
          if (!(value > 0)) throw new Error("invalid");
          return api(path, { virtual_amount: value }, "PUT");
        }),
      );
      if (current || source.virtual_outdated)
        section.append(" ", save(tr("Убрать", "Remove"), () => api(path, { virtual_amount: null }, "PUT")));
    }
    if (source.amounts.length || source.can_set_virtual) {
      const section = part();
      const threshold = field(
        section,
        tr("Порог предупреждения", "Low-balance warning"),
        "number",
        source.threshold,
      );
      section.append(
        save(tr("Сохранить порог", "Save threshold"), () => api(path, { threshold: number(threshold) }, "PUT")),
      );
    }
    if (source.can_add_management_key) {
      const section = part();
      const keyPath = "/api/balances/openrouter.ai/management-key";
      if (source.management_key)
        section.append(
          el("p", tr("Ключ управления сохранён.", "The management key is saved."), "muted"),
          save(tr("Удалить ключ управления", "Delete management key"), () => api(keyPath, {}, "DELETE")),
        );
      else {
        const token = field(
          section,
          tr("Ключ управления (необязательно)", "Management key (optional)"),
          "password",
          "",
          tr(
            "Показывает остаток всего счёта. У такого ключа больше прав, чем у обычного: он управляет другими ключами. Хранится только на вашем сервере.",
            "Shows what is left on the whole account. It has more rights than an ordinary key: it manages other keys. It is kept only on your server.",
          ),
        );
        section.append(
          save(tr("Сохранить ключ", "Save key"), () => api(keyPath, { token: token.value.trim() }, "PUT")),
        );
      }
    }
    box.append(state);
    return box;
  }

  function line(source, redraw) {
    const box = el("div", null, "balance" + (source.low ? " low" : ""));
    const main = source.components[0];
    const tile = el("span", null, "tile tone-" + (source.low ? "warn" : TONES[main] || "accent"));
    tile.append(icon(GLYPHS[main] || "dollar"));

    const name = el("div", null, "balance-name");
    const title = el("div", null, "agent-name");
    title.append(el("strong", source.title));
    if (source.low) title.append(el("span", tr("Мало средств", "Running low"), "badge warn"));
    name.append(title, el("small", source.components.map(component).join(", "), "muted"));

    const spent = source.spending;
    const usage = el("div", null, "balance-spent muted");
    if (spent && spent.day != null && spent.month != null)
      usage.append(
        el("span", tr("Сегодня ", "Today ") + amount(spent.day, source.unit)),
        el("span", tr("За месяц ", "This month ") + amount(spent.month, source.unit)),
      );

    const sum = el("div", null, "balance-sum");
    const [first, ...others] = source.amounts;
    if (first) {
      sum.append(el("strong", amount(first.remaining, source.unit)));
      if (first.total > 0) {
        const meter = el("div", null, "meter"), fill = el("i");
        fill.style.width = Math.min(100, Math.max(0, (first.remaining / first.total) * 100)) + "%";
        meter.append(fill);
        sum.append(meter);
      }
      sum.append(
        el("small", (first.total != null ? tr("из ", "of ") + amount(first.total, source.unit) + " · " : "") + kind(first.kind), "muted"),
      );
      for (const a of others) sum.append(el("small", amount(a.remaining, source.unit) + " · " + kind(a.kind), "muted"));
    } else if (spent)
      sum.append(el("strong", amount(spent.total, source.unit)), el("small", tr("потрачено этим ключом", "spent by this key"), "muted"));

    const actions = el("div", null, "balance-actions");
    if (source.billing_url) {
      const link = el("a", null, "icon-button");
      Object.assign(link, { href: source.billing_url, target: "_blank", rel: "noopener noreferrer" });
      link.title = tr("Кабинет провайдера", "Provider's billing page");
      link.setAttribute("aria-label", link.title + ": " + source.title);
      link.append(icon("external"));
      actions.append(link);
    }
    box.append(tile, name, usage, sum, actions);
    const note = source.problem
      ? problem(source.problem)
      : source.virtual_outdated && tr("Ключ заменён: задайте «Мой баланс» заново.", "The key was replaced: set “My balance” again.");
    if (note) box.append(el("small", note, "balance-note"));
    if (source.amounts.length || source.can_set_virtual || source.can_add_management_key) {
      const form = settings(source, redraw);
      form.hidden = true;
      const toggle = el("button", null, "icon-button");
      toggle.type = "button";
      toggle.title = tr("Настроить", "Set up");
      toggle.setAttribute("aria-label", toggle.title + ": " + source.title);
      toggle.setAttribute("aria-expanded", "false");
      toggle.append(icon("settings"));
      toggle.onclick = () => {
        form.hidden = !form.hidden;
        toggle.setAttribute("aria-expanded", String(!form.hidden));
      };
      actions.append(toggle);
      box.append(form);
    }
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
    const list = el("div", null, "card balance-list");
    list.append(...balances.map((source) => line(source, redraw)));
    target.replaceChildren(list);
  }

  // Works with any answer on the screen: figures, no connections, or an error.
  function bindRefresh(target) {
    const refresh = document.getElementById?.("balances-refresh");
    if (!refresh) return;
    refresh.onclick = async () => {
      const asked = session;
      refresh.disabled = true;
      try {
        const { balances } = await api("/api/balances?refresh=true");
        if (asked === session) draw(target, balances);
      } catch {
        // what is on the screen stays
      } finally {
        refresh.disabled = false;
      }
    };
  }

  async function render(target) {
    const asked = session;
    bindRefresh(target);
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
