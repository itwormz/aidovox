"use strict";
// New call → pick a ready-made case → answer its questions → the draft opens in the editor.
// The server shapes the draft (tasks/cases.py); nothing is saved until the user saves it.
window.Cases = (() => {
  // `language` is workbench.js's top-level binding, shared by scripts but not on window.
  const tr = (ru, en) => (typeof language !== "undefined" && language === "ru" ? ru : en);
  const ICONS = {
    calendar: '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
    tag: '<path d="M12.586 2.586A2 2 0 0 0 11.172 2H4a2 2 0 0 0-2 2v7.172a2 2 0 0 0 .586 1.414l8.704 8.704a2.426 2.426 0 0 0 3.42 0l6.58-6.58a2.426 2.426 0 0 0 0-3.42z"/><circle cx="7.5" cy="7.5" r="1"/>',
    package:
      '<path d="M11 21.73a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73z"/><path d="M12 22V12"/><path d="m3.3 7 7.703 4.734a2 2 0 0 0 1.994 0L20.7 7"/><path d="m7.5 4.27 9 5.15"/>',
    truck:
      '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.624l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/>',
    wrench:
      '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
    "circle-x": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "trending-down": '<path d="M16 17h6v-6"/><path d="m22 17-8.5-8.5-5 5L2 7"/>',
    file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/>',
  };
  const ERRORS = {
    required: ["Нужен ответ", "An answer is needed"],
    invalid_phone: ["Начните с + и кода страны, дальше только цифры", "Start with + and the country code, then digits only"],
    invalid_choice: ["Выберите один из вариантов", "Pick one of the options"],
    too_long: ["Слишком длинный ответ", "The answer is too long"],
  };
  const errorText = (code) => tr(...(ERRORS[code] || ["Проверьте ответ", "Check the answer"]));

  // A question is required on its own or when another answer has the listed value.
  function isRequired(question, answers) {
    if (question.required) return true;
    const when = question.required_when;
    return Boolean(when) && Object.entries(when).every(([key, value]) => (Array.isArray(value) ? value : [value]).includes(answers[key]));
  }
  // Raw form values → API answers: trimmed, unanswered questions left out.
  function collect(questions, values) {
    const answers = {};
    for (const question of questions) {
      const value = values[question.key];
      if (typeof value !== "string" || !value.trim()) continue;
      answers[question.key] = question.kind === "lines" ? value : value.trim();
    }
    return answers;
  }
  function missing(questions, answers) {
    const errors = {};
    for (const question of questions) if (isRequired(question, answers) && !(question.key in answers)) errors[question.key] = "required";
    return errors;
  }

  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  function icon(name) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    for (const [key, value] of Object.entries({
      viewBox: "0 0 24 24", width: "22", height: "22", "aria-hidden": "true", fill: "none",
      stroke: "currentColor", "stroke-width": "1.8", "stroke-linecap": "round", "stroke-linejoin": "round",
    }))
      svg.setAttribute(key, value);
    svg.innerHTML = ICONS[name] || ICONS.file;
    return svg;
  }
  function card(iconName, title, summary, onclick) {
    const button = el("button", null, "case-card");
    button.type = "button";
    button.append(icon(iconName), el("strong", title), el("span", summary, "muted"));
    button.onclick = onclick;
    return button;
  }

  // options: {cases, blank(), back(), draft(caseId, answers, {button, showErrors})}.
  // draft reports the server's per-question errors through showErrors.
  function render(panel, options) {
    const head = el("div", null, "page-head");
    head.append(
      el("h1", tr("Новый звонок", "New call")),
      el("p", tr(
        "Выберите, зачем звоним: мастер задаст нужные вопросы и соберёт черновик сценария. Перед звонком его можно проверить и поправить.",
        "Pick why we are calling: the wizard asks what it needs and builds a draft scenario. You can review and edit it before the call.",
      ), "muted"),
    );
    const grid = el("div", null, "case-grid");
    for (const item of options.cases) grid.append(card(item.icon, item.title, item.summary, () => ask(panel, item, options)));
    grid.append(card("file", tr("С чистого листа", "From scratch"), tr("Пустой сценарий без подсказок.", "An empty scenario with no prompts."), options.blank));
    const actions = el("div", null, "actions");
    const back = el("button", tr("Назад", "Back"));
    back.type = "button";
    back.onclick = options.back;
    actions.append(back);
    panel.replaceChildren(head, grid, actions);
  }

  function control(question) {
    if (question.kind === "choice") {
      const group = el("div", null, "case-options");
      group.setAttribute("role", "radiogroup");
      for (const option of question.options) {
        const label = el("label", null, "case-option");
        const input = el("input");
        input.type = "radio";
        input.name = "case-" + question.key;
        input.value = option.value;
        label.append(input, el("span", option.label));
        group.append(label);
      }
      return group;
    }
    const input = el(question.kind === "lines" ? "textarea" : "input");
    if (question.kind === "lines") input.rows = 3;
    else input.type = question.kind === "phone" ? "tel" : "text";
    if (question.kind === "phone") input.autocomplete = "off";
    input.name = "case-" + question.key;
    input.maxLength = question.kind === "lines" ? 4000 : 300;
    return input;
  }
  function read(form, questions) {
    const values = {};
    for (const question of questions) {
      if (question.kind === "choice") values[question.key] = form.querySelector(`input[name="case-${question.key}"]:checked`)?.value || "";
      else values[question.key] = form.querySelector(`[name="case-${question.key}"]`)?.value || "";
    }
    return values;
  }

  function ask(panel, item, options) {
    const head = el("div", null, "page-head");
    head.append(el("h1", item.title), el("p", item.summary, "muted"));
    const form = el("form", null, "card case-form");
    form.noValidate = true;
    const rows = new Map();
    for (const question of item.questions) {
      const row = el("div", null, "case-question");
      const id = "case-q-" + question.key;
      const label = el(question.kind === "choice" ? "p" : "label", null, "case-ask");
      label.id = id + "-label";
      label.append(el("span", question.ask), el("span", "\u00a0*", "case-required"));
      const input = control(question);
      if (question.kind === "choice") input.setAttribute("aria-labelledby", label.id);
      else {
        input.id = id;
        label.htmlFor = id;
      }
      row.append(label, input);
      if (question.hint) row.append(el("p", question.hint, "muted case-hint"));
      const error = el("p", null, "case-error");
      error.hidden = true;
      row.append(error);
      rows.set(question.key, { row, error, input });
      form.append(row);
    }
    const mark = () => {
      const answers = collect(item.questions, read(form, item.questions));
      for (const question of item.questions) rows.get(question.key).row.classList.toggle("required", isRequired(question, answers));
    };
    const showErrors = (errors) => {
      let first = null;
      for (const [key, { row, error }] of rows) {
        const code = errors[key];
        error.hidden = !code;
        error.textContent = code ? errorText(code) : "";
        row.classList.toggle("invalid", Boolean(code));
        if (code && !first) first = row;
      }
      first?.querySelector("input,textarea")?.focus();
    };
    form.addEventListener("input", mark);
    form.addEventListener("change", mark);
    const submit = el("button", tr("Собрать черновик", "Build the draft"), "primary");
    submit.type = "submit";
    const other = el("button", tr("Другой кейс", "Another case"));
    other.type = "button";
    other.onclick = () => render(panel, options);
    const actions = el("div", null, "actions");
    actions.append(other, submit);
    form.append(
      actions,
      el("p", tr("Черновик откроется в редакторе. Ничего не сохраняется и никуда не звонит, пока вы его не проверите.",
        "The draft opens in the editor. Nothing is saved or dialled until you review it."), "muted"),
    );
    form.onsubmit = async (event) => {
      event.preventDefault();
      const answers = collect(item.questions, read(form, item.questions));
      const errors = missing(item.questions, answers);
      showErrors(errors);
      if (Object.keys(errors).length) return;
      // current(): false once the user moved to another case or left this form.
      await options.draft(item.id, answers, { button: submit, showErrors, current: () => form.isConnected });
    };
    panel.replaceChildren(head, form);
    mark();
    form.querySelector("input,textarea")?.focus();
  }

  return { render, isRequired, collect, missing, errorText };
})();
