"use strict";
// Settings → Storage → Backup: download a password-sealed copy, restore one after a restart.
window.Backup = (() => {
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const el = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  const field = (parent, labelText, type = "password") => {
    const label = el("label", null, type === "file" ? "wide" : null), input = el("input");
    input.type = type;
    if (type === "password") Object.assign(input, { minLength: 8, required: true, autocomplete: "new-password" });
    label.append(el("span", labelText), input);
    parent.append(label);
    return input;
  };
  const status = () => {
    const line = el("p", null, "muted");
    line.setAttribute("role", "status");
    return line;
  };
  const when = (iso) => (iso ? new Date(iso).toLocaleString(language === "ru" ? "ru-RU" : "en-US") : "—");
  const problem = (status) =>
    ({
      403: tr("Сессия устарела, войдите снова.", "Session expired, sign in again."),
      409: tr("Сейчас идёт звонок. Повторите после него.", "A call is in progress. Try again after it."),
      413: tr("Файл слишком большой.", "The file is too large."),
      422: tr("Неверный пароль или файл повреждён.", "Wrong password or damaged file."),
    })[status] || tr("Не получилось. Повторите позже.", "That did not work. Try again later.");

  async function send(path, { method = "POST", body, headers = {} } = {}) {
    const response = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: { "X-CSRF-Token": csrf, ...headers },
      body,
    });
    if (!response.ok) {
      const error = new Error(problem(response.status));
      error.status = response.status;
      throw error;
    }
    return response;
  }
  function save(blob, name) {
    const anchor = el("a");
    anchor.href = URL.createObjectURL(blob);
    anchor.download = name;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(anchor.href), 10_000);
  }
  // The app stops and its restart policy starts it again; reload once it answers.
  async function waitForRestart(line) {
    const live = () => fetch("/health/live", { cache: "no-store" }).then((r) => r.ok, () => false);
    const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    line.textContent = tr("Перезапуск…", "Restarting…");
    const started = Date.now();
    while (Date.now() - started < 10_000 && (await live())) await pause(500);
    while (Date.now() - started < 180_000) {
      if (await live()) return location.reload();
      await pause(1000);
    }
    line.textContent = tr(
      "Приложение не поднялось само. Запустите его снова — копия применится при старте.",
      "The app did not come back by itself. Start it again; the backup is applied at startup.",
    );
  }

  function downloadForm() {
    const form = el("form", null, "section-fields");
    const password = field(form, tr("Пароль копии", "Backup password"));
    const repeat = field(form, tr("Повторите пароль", "Repeat password"));
    const button = el("button", tr("Скачать копию", "Download backup"), "primary");
    const state = status();
    const actions = el("div", null, "actions full");
    actions.append(button);
    form.append(state, actions);
    form.onsubmit = async (event) => {
      event.preventDefault();
      if (password.value !== repeat.value) {
        state.textContent = tr("Пароли не совпадают.", "The passwords differ.");
        return;
      }
      button.disabled = true;
      state.textContent = tr("Собираю копию…", "Preparing the backup…");
      try {
        const response = await send("/api/backup", {
          body: JSON.stringify({ password: password.value }),
          headers: { "Content-Type": "application/json" },
        });
        const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "")?.[1];
        save(await response.blob(), name || "aidovox-backup.avbk");
        password.value = repeat.value = "";
        state.textContent = tr(
          "Готово. Храните файл и пароль отдельно: без пароля копию не открыть.",
          "Done. Keep the file and the password apart: the backup cannot be opened without it.",
        );
      } catch (error) {
        state.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    };
    return form;
  }

  function restoreForm(redraw) {
    const form = el("form", null, "section-fields");
    const file = field(form, tr("Файл копии (.avbk)", "Backup file (.avbk)"), "file");
    file.accept = ".avbk,application/octet-stream";
    file.required = true;
    const password = field(form, tr("Пароль копии", "Backup password"));
    password.autocomplete = "off";
    const button = el("button", tr("Проверить и подготовить", "Check and prepare"));
    const state = status();
    const actions = el("div", null, "actions full");
    actions.append(button);
    form.append(state, actions);
    form.onsubmit = async (event) => {
      event.preventDefault();
      const chosen = file.files?.[0];
      if (!chosen) return;
      button.disabled = true;
      state.textContent = tr("Проверяю копию…", "Checking the backup…");
      try {
        await send("/api/backup/restore", {
          body: chosen,
          headers: {
            "Content-Type": "application/octet-stream",
            "X-Backup-Password": encodeURIComponent(password.value),
          },
        });
        password.value = "";
        state.textContent = "";
        await redraw();
      } catch (error) {
        state.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    };
    return form;
  }

  function pendingBlock(pending, redraw) {
    const box = el("div", null, "notice");
    box.append(
      el(
        "p",
        tr(
          `Копия от ${when(pending.created_at)} (версия ${pending.app_version || "—"}) проверена и ждёт применения. ` +
            "При перезапуске текущие данные заменятся ею; прежние сохранятся в папке restore-previous.",
          `The backup from ${when(pending.created_at)} (version ${pending.app_version || "—"}) is checked and waiting. ` +
            "On restart it replaces the current data; the previous data is kept in restore-previous.",
        ),
      ),
    );
    const actions = el("div", null, "actions");
    const apply = el("button", tr("Перезапустить и восстановить", "Restart and restore"), "danger");
    const cancel = el("button", tr("Отменить", "Cancel"));
    actions.append(apply, cancel);
    const state = status();
    box.append(actions, state);
    apply.onclick = async () => {
      const sure = await askConfirm(
        tr(
          "Приложение перезапустится и заменит все данные копией: сценарии, людей, ключи, записи и учётные записи. Войти нужно будет с данными из копии.",
          "The app restarts and replaces all data with the backup: scenarios, people, keys, recordings and accounts. Sign in with the credentials from the backup afterwards.",
        ),
        { title: tr("Восстановить копию?", "Restore the backup?"), ok: tr("Восстановить", "Restore"), danger: true },
      );
      if (!sure) return;
      apply.disabled = cancel.disabled = true;
      try {
        await send("/api/backup/restore/apply");
        await waitForRestart(state);
      } catch (error) {
        state.textContent = error.message;
        apply.disabled = cancel.disabled = false;
      }
    };
    cancel.onclick = async () => {
      cancel.disabled = true;
      try {
        await send("/api/backup/restore", { method: "DELETE" });
        await redraw();
      } catch (error) {
        state.textContent = error.message;
        cancel.disabled = false;
      }
    };
    return box;
  }

  function card() {
    const box = el("section", null, "card pane");
    const intro = [
      el("h3", tr("Резервная копия", "Backup")),
      el(
        "p",
        tr(
          "Один зашифрованный файл со всеми данными: сценарии, люди, ключи, настройки, записи и расшифровки. Для автоматизации есть команды aidovox backup и aidovox restore.",
          "One encrypted file with all data: scenarios, people, keys, settings, recordings and transcripts. For automation use the aidovox backup and aidovox restore commands.",
        ),
        "muted",
      ),
      el("h4", tr("Скачать", "Download")),
      downloadForm(),
      el("h4", tr("Восстановить", "Restore")),
    ];
    const redraw = async () => {
      let pending = null;
      try {
        pending = (await api("/api/backup/restore")).pending;
      } catch {
        pending = null;
      }
      box.replaceChildren(...intro, pending ? pendingBlock(pending, redraw) : restoreForm(redraw));
    };
    box.append(...intro);
    redraw();
    return box;
  }

  return { card };
})();
