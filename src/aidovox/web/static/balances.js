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
    const error = el("small", null, "field-error");
    error.setAttribute("role", "alert");
    box.append(error);
    form.append(box);
    let initial = input.value;
    const changed = () => Boolean(input.validity?.badInput) || input.value.trim() !== initial;
    // New figures replace the old ones only where nothing is typed.
    const refresh = (fresh) => {
      if (changed()) return;
      input.value = fresh ?? "";
      initial = input.value;
    };
    return { box, input, error, changed, refresh };
  }

  const GLYPHS = { telephony: "phone", stt: "mic", llm: "cpu", tts: "message" };
  const TONES = { telephony: "teal", stt: "accent", llm: "violet", tts: "teal" };
  const icon = (name) => window.Workspace?.ui?.icon(name) || "";

  // One form for the account: every change in it is saved by one button and one request.
  function settings(source, redraw, saved) {
    const box = el("div", null, "balance-settings");
    const fields = el("div", null, "section-fields");
    const state = el("span", saved ? tr("Сохранено", "Saved") : "", "muted");
    state.setAttribute("role", "status");
    const button = (label, action, cls) => {
      const item = el("button", label, cls);
      item.type = "button";
      item.onclick = action;
      return item;
    };
    const list = []; // { name, input, error, changed(), refresh(), value(), removal? }
    const add = (name, item, value) => list.push(Object.assign(item, { name, value }));
    const number = (input) => () => (input.value.trim() === "" ? null : Number(input.value));

    // A tick that removes what is saved; until then an empty field changes nothing.
    const removal = (item, label) => {
      const line = el("label", null, "check wide");
      const check = el("input");
      check.type = "checkbox";
      const typed = item.changed;
      item.changed = () => Boolean(check.checked) || typed();
      item.removal = check;
      const { refresh, value } = item;
      item.refresh = (fresh) => { if (!check.checked) refresh(fresh); };
      item.value = () => (check.checked ? null : value());
      check.onchange = () => {
        item.input.disabled = check.checked;
        if (check.checked) item.input.value = "";
        item.error.textContent = "";
        touch();
      };
      line.append(check, el("span", label));
      fields.append(line);
    };
    const counted = ({ amounts }) => {
      const current = amounts.find((a) => a.kind === "virtual");
      return current && Math.max(0, Math.round(current.remaining * 100) / 100);
    };

    if (source.can_set_virtual) {
      const item = field(
        fields,
        tr("Мой баланс, $", "My balance, $"),
        "number",
        counted(source),
        tr(
          "Сколько на счёте сейчас. Дальше вычитаем расходы этого ключа. Пусто — не считать.",
          "What you have now. What this key spends is counted down from it. Empty: do not count.",
        ),
      );
      add("virtual_amount", item, number(item.input));
      if (source.virtual_outdated) removal(item, tr("Удалить прежний «Мой баланс»", "Delete the previous “My balance”"));
    }
    if (source.amounts.length || source.can_set_virtual) {
      const item = field(
        fields,
        tr("Порог предупреждения", "Low-balance warning"),
        "number",
        source.threshold,
        tr("Предупредим, когда останется столько или меньше.", "Warns when this much or less is left."),
      );
      add("threshold", item, number(item.input));
    }
    if (source.can_add_management_key) {
      const item = field(
        fields,
        tr("Ключ управления (необязательно)", "Management key (optional)"),
        "password",
        "",
        tr(
          "Показывает остаток всего счёта. У такого ключа больше прав, чем у обычного: он управляет другими ключами. Хранится только на вашем сервере.",
          "Shows what is left on the whole account. It has more rights than an ordinary key: it manages other keys. It is kept only on your server.",
        ),
      );
      item.box.className = "wide";
      add("management_key", item, () => item.input.value.trim() || null);
      if (source.management_key) {
        item.input.placeholder = tr("Сохранён. Новый ключ заменит его", "Saved. A new key replaces it");
        removal(item, tr("Удалить сохранённый ключ управления", "Delete the saved management key"));
      }
    }

    let busy = false;
    const dirty = () => list.some((item) => item.changed());
    const save = button(tr("Сохранить", "Save"), submit, "primary");
    const discard = button(tr("Отменить", "Discard"), () => redraw(null, source));
    function touch() {
      const changed = dirty();
      save.disabled = discard.disabled = !changed;
      state.textContent = changed ? tr("Есть несохранённые изменения", "Unsaved changes") : "";
    }
    function lock(on) {
      busy = on;
      for (const { input, removal: check } of list) {
        input.disabled = on || Boolean(check?.checked);
        if (check) check.disabled = on;
      }
      save.disabled = discard.disabled = on || !dirty();
    }
    async function submit() {
      const changes = {};
      let wrong = null;
      for (const item of list) {
        item.error.textContent = "";
        if (!item.changed()) continue;
        const value = (changes[item.name] = item.value());
        const least = item.name === "virtual_amount" ? 0.000001 : 0;
        // A half-typed number reads as an empty field, so ask the browser too.
        const bad =
          item.input.validity?.badInput ||
          (typeof value === "number" && !(value >= least && value <= 1_000_000)) ||
          (typeof value === "string" && value.length < 8);
        if (!bad) continue;
        item.error.textContent = typeof value === "string"
          ? tr("Ключ слишком короткий.", "The key is too short.")
          : least
          ? tr("Введите сумму больше 0, до 1 000 000.", "Enter an amount above 0, up to 1,000,000.")
          : tr("Введите число от 0 до 1 000 000.", "Enter a number from 0 to 1,000,000.");
        wrong ||= item;
      }
      if (wrong) return wrong.input.focus();
      lock(true);
      try {
        const reply = await inTurn(() => api("/api/balances/" + encodeURIComponent(source.id), changes, "PUT"));
        if (reply) redraw(reply.balances, source);
      } catch (error) {
        lock(false);
        const about = list.find((item) => item.name === "management_key" && error.message === "management_key_rejected");
        if (about) about.error.textContent = failure(error);
        state.textContent = about ? tr("Не сохранено", "Not saved") : failure(error);
      }
    }
    for (const item of list) {
      item.input.oninput = () => {
        item.error.textContent = "";
        touch();
      };
    }
    const actions = el("div", null, "actions");
    actions.append(state, discard, save);
    box.append(fields, actions);
    save.disabled = discard.disabled = true;
    const refresh = (fresh) => {
      for (const item of list) {
        if (item.name === "threshold") item.refresh(fresh.threshold);
        if (item.name === "virtual_amount" && counted(fresh) != null) item.refresh(counted(fresh));
      }
    };
    return { box, dirty, kept: () => busy || dirty(), refresh };
  }

  function line(source, form) {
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
    if (form) {
      const toggle = el("button", null, "icon-button");
      toggle.type = "button";
      toggle.title = tr("Настроить", "Set up");
      toggle.setAttribute("aria-label", toggle.title + ": " + source.title);
      const show = (open) => {
        form.open = open;
        form.box.hidden = !open;
        toggle.setAttribute("aria-expanded", String(open));
      };
      toggle.append(icon("settings"));
      toggle.onclick = () => show(!form.open);
      show(form.open);
      form.toggle = toggle;
      actions.append(toggle);
      box.append(form.box);
    }
    return box;
  }

  let session = 0; // a reply that arrives after signing out is not shown
  let forms = new Map(); // by account: what is open and typed outlives a redraw
  let shown = [];
  let saves = 0; // figures asked for before a save are older than its answer
  // Saves go one after another: each answer lists every account, so a late one would show old figures.
  let queue = Promise.resolve();
  function inTurn(send) {
    const asked = session;
    const turn = queue.then(() => (asked === session ? send() : null));
    queue = turn.catch(() => null);
    return turn;
  }
  const hasChanges = () => [...forms.values()].some((form) => form.dirty());

  // Signing out: removes the figures and a key that was typed but not saved.
  function clear(target) {
    session += 1;
    forms = new Map();
    shown = [];
    target.hidden = true;
    target.replaceChildren();
  }

  function draw(target, balances, done = null) {
    target.hidden = false;
    shown = balances;
    const before = forms;
    const active = document.activeElement; // before the forms move to their new rows
    forms = new Map();
    if (!balances.length)
      return target.replaceChildren(
        el("p", tr("Платных подключений пока нет.", "There are no paid connections yet."), "muted"),
      );
    const drawn = session;
    // After saving (new figures) or discarding (none) only this account's form starts afresh.
    const redraw = (reply, { id }) => {
      if (drawn !== session) return;
      if (reply) saves += 1;
      const active = document.activeElement;
      const own = !active || active === document.body || Boolean(forms.get(id)?.box.contains?.(active));
      forms.delete(id);
      draw(target, reply || shown, { id, saved: Boolean(reply) });
      if (own) forms.get(id)?.toggle.focus({ preventScroll: true });
    };
    const formOf = (source) => {
      const old = before.get(source.id);
      if (old?.kept()) {
        old.refresh(source);
        forms.set(source.id, old);
        return old;
      }
      if (!source.amounts.length && !source.can_set_virtual && !source.can_add_management_key) return null;
      const current = done?.id === source.id;
      const form = { ...settings(source, redraw, current && done.saved), open: current || Boolean(old?.open) };
      forms.set(source.id, form);
      return form;
    };
    const list = el("div", null, "card balance-list");
    list.append(...balances.map((source) => line(source, formOf(source))));
    target.replaceChildren(list);
    // Moving a form in the page drops the focus: give it back to the field being typed in.
    if ([...forms.values()].some((form) => form.box.contains?.(active))) active.focus({ preventScroll: true });
  }

  // Works with any answer on the screen: figures, no connections, or an error.
  function bindRefresh(target) {
    const refresh = document.getElementById?.("balances-refresh");
    if (!refresh) return;
    refresh.onclick = async () => {
      const asked = session, before = saves;
      refresh.disabled = true;
      try {
        const { balances } = await api("/api/balances?refresh=true");
        if (asked === session && before === saves) draw(target, balances);
      } catch {
        // what is on the screen stays
      } finally {
        refresh.disabled = false;
      }
    };
  }

  async function render(target) {
    const asked = session, before = saves;
    bindRefresh(target);
    try {
      const { balances } = await api("/api/balances");
      if (asked === session && before === saves) draw(target, balances);
    } catch {
      if (asked !== session || before !== saves) return;
      // What is typed stays, with the figures known before.
      if ([...forms.values()].some((form) => form.kept())) draw(target, shown);
      else {
        forms = new Map();
        shown = [];
        target.hidden = false;
        target.replaceChildren();
      }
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

  return { render, clear, hasChanges, summary, warning, draw, describe };
})();
