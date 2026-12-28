/* The kit of AidoVox: menus, lists, windows, messages and fields. Looks: kit.css, every state: tests/web/kit.html.
   Native <select>, file, date, time and audio elements stay in the DOM as the source of truth
   (value, events and existing code keep working); this module draws the visible control next to
   them and keeps both in sync. Form validation is shown inline instead of browser bubbles. */
(() => {
  const ru = () => (document.documentElement.lang || "ru").startsWith("ru");
  const say = (r, e) => (ru() ? r : e);
  const SVG = "http://www.w3.org/2000/svg";
  const PATHS = {
    chevron: "m6 9 6 6 6-6",
    calendar: "M8 2v4M16 2v4M3 10h18M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z",
    clock: "M12 6v6l4 2M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20z",
    play: "M7 4v16l13-8z",
    pause: "M7 4h3v16H7zM14 4h3v16h-3z",
    upload: "M12 3v12M7 8l5-5 5 5M5 21h14",
    left: "m15 18-6-6 6-6",
    right: "m9 18 6-6-6-6",
    close: "M18 6 6 18M6 6l12 12",
  };
  function icon(name) {
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.classList.add("ui-icon");
    const path = document.createElementNS(SVG, "path");
    path.setAttribute("d", PATHS[name]);
    svg.append(path);
    return svg;
  }
  const fire = (el) => {
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  };

  /* ---------- What opens next to its button: lists, calendars, menus ---------- */
  let popover = null;
  // Everything outside an open window is inactive, so what belongs to the window opens in it.
  const layer = (el) => el?.closest?.("dialog") || [...document.querySelectorAll("dialog[open]")].at(-1) || document.body;
  function closePopover(focusBack = false) {
    if (!popover) return;
    const { node, anchor, own, onClose } = popover;
    focusBack ||= node.contains(document.activeElement);
    popover = null;
    if (own) { node.remove(); anchor.setAttribute("aria-expanded", "false"); }
    else if (node.isConnected) node.hidePopover();
    onClose?.();
    if (focusBack) anchor.focus();
  }
  function placePopover() {
    if (!popover) return;
    const { node, anchor, own } = popover;
    const r = anchor.getBoundingClientRect();
    if (!anchor.isConnected || !r.width) return closePopover();
    const below = innerHeight - r.bottom, above = r.top;
    const width = document.documentElement.getBoundingClientRect().width; // without the room for a scrollbar
    node.style.left = node.style.top = "8px"; // measured with all the room it can have
    node.style.minWidth = Math.max(r.width, 180) + "px";
    node.style.maxHeight = Math.max(160, Math.min(320, Math.max(below, above) - 16)) + "px";
    // Rounded up: half a pixel less room would wrap a line and change the height.
    const height = node.offsetHeight, wide = Math.ceil(node.getBoundingClientRect().width);
    const left = !own && anchor.closest(".account, .spread") ? r.right - wide : r.left;
    node.style.left = Math.max(8, Math.min(left, width - wide - 8)) + "px";
    node.style.top = Math.max(8, below < height + 12 && above > below ? r.top - height - 6 : r.bottom + 6) + "px";
  }
  function openPopover(anchor, node, onClose) {
    closePopover();
    const own = !node.isConnected;
    node.classList.add("ui-popover");
    node.popover = "manual";
    if (own) { layer(anchor).append(node); anchor.setAttribute("aria-expanded", "true"); }
    node.showPopover();
    popover = { node, anchor, own, onClose };
    placePopover();
  }
  document.addEventListener("pointerdown", (e) => {
    if (popover && !popover.node.contains(e.target) && !popover.anchor.contains(e.target)) closePopover();
    // A menu opened a moment ago may not have told about it yet.
    for (const menu of document.querySelectorAll("details.menu[open]")) if (!menu.contains(e.target)) menu.open = false;
  }, true);
  addEventListener("resize", placePopover);
  addEventListener("scroll", (e) => { if (popover && !popover.node.contains(e.target)) placePopover(); }, true);

  /* A menu is <details class="menu"><summary>…</summary><div class="menu-pop" popover="manual">…</div></details>. */
  document.addEventListener("toggle", (e) => {
    const menu = e.target;
    if (!menu.matches("details.menu")) return;
    const node = menu.querySelector(".menu-pop");
    if (!menu.open) { if (popover?.node === node) closePopover(); }
    else if (popover?.node !== node) openPopover(menu.querySelector("summary"), node, () => { menu.open = false; });
  }, true);
  document.addEventListener("click", (e) => {
    if (popover && !popover.own && e.target.closest(".menu-pop button") && popover.node.contains(e.target)) closePopover();
  });
  // Leaving with Tab closes it too.
  document.addEventListener("focusin", (e) => {
    if (popover && !popover.node.contains(e.target) && !popover.anchor.contains(e.target)) closePopover();
  });
  // Escape closes only what is on top: the list first, then the window under it.
  document.addEventListener("keydown", (e) => {
    if (popover && !popover.anchor.isConnected) closePopover(); // its part of the page was drawn anew
    if (!popover) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); closePopover(true); }
    else if (!popover.own && ["ArrowDown", "ArrowUp"].includes(e.key)) {
      const items = [...popover.node.querySelectorAll("button:not([hidden], :disabled)")], at = items.indexOf(document.activeElement);
      e.preventDefault();
      items.at(e.key === "ArrowDown" ? (at + 1) % items.length : at < 0 ? -1 : at - 1)?.focus();
    }
  }, true);

  /* ---------- Window: the only way to ask before an action ---------- */
  window.askConfirm = (message, { title, ok, danger = false } = {}) => new Promise((resolve) => {
    // A menu closes when its item is chosen, so the focus returns to its button.
    const from = document.activeElement?.closest?.("details.menu")?.querySelector("summary") || document.activeElement;
    const make = (tag, text, cls = "") => Object.assign(document.createElement(tag), { textContent: text, className: cls });
    const dialog = make("dialog", "", "modal"), actions = make("div", "", "actions");
    const heading = make("h2", title || say("Подтвердите действие", "Please confirm")), body = make("p", message);
    const cancel = make("button", say("Отмена", "Cancel")), accept = make("button", ok || say("Подтвердить", "Confirm"), danger ? "danger" : "primary");
    cancel.type = accept.type = "button";
    dialog.setAttribute("role", "alertdialog");
    dialog.setAttribute("aria-label", heading.textContent);
    dialog.setAttribute("aria-description", message);
    actions.append(cancel, accept);
    dialog.append(heading, body, actions);
    cancel.onclick = () => dialog.close();
    accept.onclick = () => dialog.close("ok");
    dialog.addEventListener("close", () => {
      placeToast(dialog);
      dialog.remove();
      from?.focus?.();
      resolve(dialog.returnValue === "ok");
    }, { once: true });
    document.body.append(dialog);
    dialog.showModal();
    cancel.focus();
    dialog.scrollTop = 0; // a long text is read from its beginning
  });

  /* ---------- Message: #message holds the text for screen readers, this shows it ---------- */
  const toast = document.createElement("div"), toastText = document.createElement("p"), toastOpen = document.createElement("button"), toastClose = document.createElement("button");
  let toastTimer = 0;
  // Moves a shown message out of a window that is closing.
  function placeToast(closing) {
    if (!closing.contains(toast)) return;
    const shown = toast.matches(":popover-open");
    document.body.append(toast);
    if (shown) toast.showPopover();
  }
  function watchMessages(source) {
    const clear = () => { delete source.dataset.i18n; source.textContent = ""; };
    const later = () => { clearTimeout(toastTimer); if (toast.dataset.done) toastTimer = setTimeout(clear, 5000); };
    toast.className = "toast";
    toast.popover = "manual";
    toastOpen.type = toastClose.type = "button";
    toastOpen.className = "text-action";
    toastOpen.hidden = true;
    toastClose.append(icon("close"));
    toastClose.onclick = clear;
    toast.append(toastText, toastOpen, toastClose);
    toast.onpointerenter = () => clearTimeout(toastTimer);
    toast.onpointerleave = later;
    document.body.append(toast);
    const show = () => {
      const shown = toast.matches(":popover-open"), home = layer();
      clearTimeout(toastTimer);
      if (!source.textContent) {
        if (shown) toast.hidePopover();
        toastText.textContent = "";
        return;
      }
      // Two texts may come before this runs, so the mark names the text that may leave.
      toast.dataset.done = source.dataset.done === source.textContent ? "1" : "";
      const { open } = source; // where the message leads, if anywhere
      delete source.dataset.done; // the next text says for itself whether it may leave
      delete source.open;
      toastOpen.hidden = !open;
      toastOpen.textContent = say("Открыть", "Open");
      toastOpen.onclick = () => { clear(); open(); };
      toastClose.setAttribute("aria-label", say("Закрыть сообщение", "Close the message"));
      // While a window is open #message is silent, so the copy inside the window speaks.
      if (home === document.body) toastText.removeAttribute("role"); else toastText.setAttribute("role", "alert");
      if (toast.parentElement !== home) home.append(toast); // moving it closes it
      if (!toast.matches(":popover-open")) toast.showPopover();
      if (toastText.textContent !== source.textContent) toastText.textContent = source.textContent;
      later();
    };
    new MutationObserver(show).observe(source, { childList: true, characterData: true, subtree: true });
    show();
  }

  /* ---------- Select ---------- */
  const selects = new WeakMap();
  function refreshSelect(select) {
    const ui = selects.get(select);
    if (!ui) return;
    const option = select.options[select.selectedIndex];
    ui.label.textContent = option ? option.textContent : "";
    ui.label.classList.toggle("ui-placeholder", !option || option.value === "");
    ui.button.disabled = select.disabled;
    ui.button.hidden = select.hidden;
    ui.button.classList.toggle("ui-invalid", select.classList.contains("ui-invalid"));
  }
  let pending = new Set(), scheduled = false;
  function scheduleRefresh(select) {
    pending.add(select);
    if (scheduled) return;
    scheduled = true;
    queueMicrotask(() => {
      scheduled = false;
      const batch = pending;
      pending = new Set();
      batch.forEach(refreshSelect);
    });
  }
  function patchSetter(proto, prop, target) {
    const d = Object.getOwnPropertyDescriptor(proto, prop);
    if (!d?.set) return;
    Object.defineProperty(proto, prop, {
      ...d,
      set(value) {
        d.set.call(this, value);
        const select = target(this);
        if (select && selects.has(select)) scheduleRefresh(select);
      },
    });
  }
  patchSetter(HTMLSelectElement.prototype, "value", (s) => s);
  patchSetter(HTMLSelectElement.prototype, "selectedIndex", (s) => s);
  patchSetter(HTMLOptionElement.prototype, "selected", (o) => o.parentElement?.closest("select"));

  function openList(select) {
    const ui = selects.get(select);
    const list = document.createElement("div");
    list.className = "ui-listbox";
    list.setAttribute("role", "listbox");
    list.tabIndex = -1;
    const items = [...select.options].map((option, index) => {
      const item = document.createElement("div");
      item.className = "ui-option";
      item.setAttribute("role", "option");
      item.textContent = option.textContent || "\u00a0";
      item.setAttribute("aria-selected", String(index === select.selectedIndex));
      if (option.disabled) item.setAttribute("aria-disabled", "true");
      item.addEventListener("pointerdown", (e) => e.preventDefault());
      item.addEventListener("click", () => choose(index));
      list.append(item);
      return item;
    });
    let active = Math.max(0, select.selectedIndex);
    const mark = () => items.forEach((item, i) => item.classList.toggle("ui-active", i === active));
    function choose(index) {
      if (select.options[index]?.disabled) return;
      closePopover(true);
      if (index !== select.selectedIndex) {
        select.selectedIndex = index;
        fire(select);
      }
    }
    function move(step) {
      for (let i = active + step; i >= 0 && i < items.length; i += step)
        if (!select.options[i].disabled && !items[i].hidden) { active = i; break; }
      mark();
      items[active]?.scrollIntoView({ block: "nearest" });
    }
    // A select with data-search gets a filter; every typed word must match.
    const search = select.dataset.search && document.createElement("input");
    if (search) {
      const box = document.createElement("div"), none = document.createElement("div");
      box.className = "ui-search";
      none.className = "ui-option ui-placeholder";
      none.textContent = say("Ничего не найдено", "Nothing found");
      none.hidden = true;
      search.type = "search";
      search.placeholder = select.dataset.search;
      search.setAttribute("aria-label", select.dataset.search);
      box.append(search);
      list.prepend(box);
      list.append(none);
      search.addEventListener("input", () => {
        const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
        items.forEach((item) => (item.hidden = !words.every((word) => item.textContent.toLowerCase().includes(word))));
        active = items.findIndex((item) => !item.hidden);
        none.hidden = active >= 0;
        mark();
        placePopover();
      });
    }
    let typed = "", typedAt = 0;
    list.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (search && ["Home", "End"].includes(e.key)) return; // they move the text cursor
      else if (e.key === "Home") { e.preventDefault(); active = -1; move(1); }
      else if (e.key === "End") { e.preventDefault(); active = items.length; move(-1); }
      else if (e.key === "Enter" || (e.key === " " && !search)) { e.preventDefault(); if (active >= 0) choose(active); }
      else if (e.key === "Tab") { e.preventDefault(); closePopover(true); }
      else if (e.key.length === 1 && !search) {
        typed = (Date.now() - typedAt > 700 ? "" : typed) + e.key.toLowerCase();
        typedAt = Date.now();
        const hit = items.findIndex((item, i) => !select.options[i].disabled && item.textContent.toLowerCase().startsWith(typed));
        if (hit >= 0) { active = hit; mark(); items[hit].scrollIntoView({ block: "nearest" }); }
      }
    });
    mark();
    openPopover(ui.button, list);
    items[active]?.scrollIntoView({ block: "nearest" });
    (search || list).focus({ preventScroll: true });
  }
  function enhanceSelect(select) {
    if (selects.has(select) || select.multiple || select.size > 1) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ui-select";
    button.setAttribute("aria-haspopup", "listbox");
    button.setAttribute("aria-expanded", "false");
    if (select.id) button.dataset.for = select.id;
    const label = document.createElement("span");
    label.className = "ui-select-label";
    button.append(label, icon("chevron"));
    const aria = select.getAttribute("aria-label") || select.closest("label")?.querySelector("span")?.textContent;
    if (aria) button.setAttribute("aria-label", aria);
    select.classList.add("ui-native");
    select.tabIndex = -1;
    select.setAttribute("aria-hidden", "true");
    select.before(button);
    selects.set(select, { button, label });
    button.addEventListener("click", (e) => {
      e.preventDefault();
      if (popover?.anchor === button) closePopover();
      else openList(select);
    });
    button.addEventListener("keydown", (e) => {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); openList(select); }
    });
    select.addEventListener("focus", () => button.focus());
    select.addEventListener("change", () => refreshSelect(select));
    new MutationObserver(() => scheduleRefresh(select)).observe(select, {
      childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ["disabled", "hidden", "selected", "label", "class"],
    });
    refreshSelect(select);
  }

  /* ---------- File ---------- */
  function enhanceFile(input) {
    if (input.dataset.ui) return;
    input.dataset.ui = "file";
    const box = document.createElement("div");
    box.className = "ui-file";
    const pick = document.createElement("button");
    pick.type = "button";
    pick.append(icon("upload"), document.createTextNode(say("Выбрать файл", "Choose file")));
    const name = document.createElement("span");
    name.className = "ui-file-name";
    const sync = () => {
      const files = [...(input.files || [])];
      name.textContent = files.length ? files.map((f) => f.name).join(", ") : say("Файл не выбран", "No file chosen");
      name.classList.toggle("ui-placeholder", !files.length);
      pick.disabled = input.disabled;
    };
    pick.addEventListener("click", () => input.click());
    input.addEventListener("change", sync);
    input.classList.add("ui-native");
    input.tabIndex = -1;
    input.before(box);
    box.append(pick, name);
    new MutationObserver(sync).observe(input, { attributes: true, attributeFilter: ["disabled"] });
    sync();
  }

  /* ---------- Date ---------- */
  const pad = (n) => String(n).padStart(2, "0");
  const isoDate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  function pickerShell(input, kind) {
    input.dataset.ui = kind;
    const wrap = document.createElement("span");
    wrap.className = "ui-picker";
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "ui-picker-button";
    trigger.setAttribute("aria-label", kind === "date" ? say("Выбрать дату", "Choose date") : say("Выбрать время", "Choose time"));
    trigger.append(icon(kind === "date" ? "calendar" : "clock"));
    input.before(wrap);
    wrap.append(input, trigger);
    new MutationObserver(() => { trigger.disabled = input.disabled; }).observe(input, { attributes: true, attributeFilter: ["disabled"] });
    trigger.disabled = input.disabled;
    return trigger;
  }
  function enhanceDate(input) {
    if (input.dataset.ui) return;
    const value = input.value;
    input.type = "text";
    input.value = value;
    input.inputMode = "numeric";
    input.placeholder = say("ГГГГ-ММ-ДД", "YYYY-MM-DD");
    input.pattern = "\\d{4}-\\d{2}-\\d{2}";
    const trigger = pickerShell(input, "date");
    trigger.addEventListener("click", () => {
      if (popover?.anchor === trigger) return closePopover();
      const chosen = /^\d{4}-\d{2}-\d{2}$/.test(input.value) ? new Date(input.value + "T00:00") : null;
      let view = new Date((chosen || new Date()).getFullYear(), (chosen || new Date()).getMonth(), 1);
      const box = document.createElement("div");
      box.className = "ui-calendar";
      const locale = ru() ? "ru-RU" : "en-US";
      function draw() {
        box.replaceChildren();
        const head = document.createElement("div");
        head.className = "ui-calendar-head";
        const prev = document.createElement("button"), next = document.createElement("button");
        prev.type = next.type = "button";
        prev.append(icon("left"));
        next.append(icon("right"));
        prev.setAttribute("aria-label", say("Предыдущий месяц", "Previous month"));
        next.setAttribute("aria-label", say("Следующий месяц", "Next month"));
        prev.onclick = () => { view = new Date(view.getFullYear(), view.getMonth() - 1, 1); draw(); box.querySelectorAll("button")[0].focus(); };
        next.onclick = () => { view = new Date(view.getFullYear(), view.getMonth() + 1, 1); draw(); box.querySelectorAll("button")[1].focus(); };
        const title = document.createElement("strong");
        title.textContent = view.toLocaleDateString(locale, { month: "long", year: "numeric" });
        head.append(prev, title, next);
        const grid = document.createElement("div");
        grid.className = "ui-calendar-grid";
        const monday = new Date(2024, 0, 1);
        for (let i = 0; i < 7; i++) {
          const d = document.createElement("span");
          d.className = "ui-weekday";
          d.textContent = new Date(monday.getTime() + i * 86400000).toLocaleDateString(locale, { weekday: "short" });
          grid.append(d);
        }
        const offset = (view.getDay() + 6) % 7;
        for (let i = 0; i < offset; i++) grid.append(document.createElement("span"));
        const days = new Date(view.getFullYear(), view.getMonth() + 1, 0).getDate();
        const today = isoDate(new Date());
        for (let day = 1; day <= days; day++) {
          const date = isoDate(new Date(view.getFullYear(), view.getMonth(), day));
          const b = document.createElement("button");
          b.type = "button";
          b.textContent = day;
          if (date === input.value) b.setAttribute("aria-pressed", "true");
          if (date === today) b.classList.add("ui-today");
          if ((input.min && date < input.min) || (input.max && date > input.max)) b.disabled = true;
          b.onclick = () => { input.value = date; closePopover(true); fire(input); };
          grid.append(b);
        }
        box.append(head, grid);
      }
      draw();
      openPopover(trigger, box);
      // The calendar is the last thing on the page: Tab from its button would leave it.
      (box.querySelector('[aria-pressed="true"]') || box.querySelector(".ui-today:not(:disabled)") || box.querySelector("button")).focus({ preventScroll: true });
    });
  }

  /* ---------- Time ---------- */
  function enhanceTime(input) {
    if (input.dataset.ui) return;
    const value = input.value;
    input.type = "text";
    input.value = value;
    input.inputMode = "numeric";
    input.placeholder = say("ЧЧ:ММ", "HH:MM");
    input.pattern = "([01]\\d|2[0-3]):[0-5]\\d";
    const trigger = pickerShell(input, "time");
    trigger.addEventListener("click", () => {
      if (popover?.anchor === trigger) return closePopover();
      const list = document.createElement("div");
      list.className = "ui-listbox";
      list.setAttribute("role", "listbox");
      let current = null;
      const times = [];
      for (let m = 0; m < 24 * 60; m += 30) times.push(`${pad(Math.floor(m / 60))}:${pad(m % 60)}`);
      if (!times.includes("23:59")) times.push("23:59");
      for (const time of times) {
        const item = document.createElement("div");
        item.className = "ui-option";
        item.setAttribute("role", "option");
        item.textContent = time;
        item.setAttribute("aria-selected", String(time === input.value));
        if (time <= input.value) current = item;
        item.addEventListener("pointerdown", (e) => e.preventDefault());
        item.onclick = () => { input.value = time; closePopover(true); fire(input); };
        list.append(item);
      }
      openPopover(trigger, list);
      current?.scrollIntoView({ block: "center" });
    });
  }

  /* ---------- Audio ---------- */
  const clock = (s) => (Number.isFinite(s) ? `${Math.floor(s / 60)}:${pad(Math.floor(s % 60))}` : "0:00");
  function enhanceAudio(audio) {
    if (audio.dataset.ui) return;
    audio.dataset.ui = "audio";
    audio.controls = false;
    const bar = document.createElement("div");
    bar.className = "ui-audio";
    const play = document.createElement("button");
    play.type = "button";
    play.className = "ui-audio-play";
    const track = document.createElement("div");
    track.className = "ui-audio-track";
    track.setAttribute("role", "slider");
    track.tabIndex = 0;
    track.setAttribute("aria-label", say("Позиция воспроизведения", "Playback position"));
    const fill = document.createElement("span");
    track.append(fill);
    const time = document.createElement("span");
    time.className = "ui-audio-time";
    bar.append(play, track, time);
    audio.after(bar);
    const sync = () => {
      const playing = !audio.paused && !audio.ended;
      play.replaceChildren(icon(playing ? "pause" : "play"));
      play.setAttribute("aria-label", playing ? say("Пауза", "Pause") : say("Воспроизвести", "Play"));
      const ratio = audio.duration ? audio.currentTime / audio.duration : 0;
      fill.style.width = (ratio * 100).toFixed(2) + "%";
      track.setAttribute("aria-valuenow", String(Math.round(ratio * 100)));
      time.textContent = `${clock(audio.currentTime)} / ${clock(audio.duration)}`;
    };
    play.onclick = () => (audio.paused || audio.ended ? audio.play().catch(() => {}) : audio.pause());
    const seek = (clientX) => {
      const r = track.getBoundingClientRect();
      if (audio.duration) audio.currentTime = Math.max(0, Math.min(1, (clientX - r.left) / r.width)) * audio.duration;
    };
    track.addEventListener("pointerdown", (e) => {
      seek(e.clientX);
      const moveSeek = (ev) => seek(ev.clientX);
      track.setPointerCapture?.(e.pointerId);
      track.addEventListener("pointermove", moveSeek);
      track.addEventListener("pointerup", () => track.removeEventListener("pointermove", moveSeek), { once: true });
    });
    track.addEventListener("keydown", (e) => {
      if (!audio.duration) return;
      if (e.key === "ArrowRight") audio.currentTime = Math.min(audio.duration, audio.currentTime + 5);
      if (e.key === "ArrowLeft") audio.currentTime = Math.max(0, audio.currentTime - 5);
    });
    for (const ev of ["play", "pause", "ended", "timeupdate", "loadedmetadata", "durationchange", "emptied"])
      audio.addEventListener(ev, sync);
    sync();
  }

  /* ---------- Inline form validation (no browser bubbles) ---------- */
  function clearInvalid(el) {
    el.classList.remove("ui-invalid");
    el.removeAttribute("aria-invalid");
    const note = el.closest("label")?.querySelector(".ui-error") || el.parentElement?.querySelector(":scope > .ui-error");
    note?.remove();
    if (el.tagName === "SELECT") scheduleRefresh(el);
  }
  function showInvalid(el) {
    el.classList.add("ui-invalid");
    el.setAttribute("aria-invalid", "true");
    const host = el.closest("label") || el.parentElement;
    if (!host || host.querySelector(":scope > .ui-error")) return;
    const note = document.createElement("small");
    note.className = "ui-error";
    note.textContent = el.validity.valueMissing
      ? say("Заполните это поле.", "Fill in this field.")
      : el.validity.patternMismatch && el.placeholder
        ? say("Формат: ", "Format: ") + el.placeholder
        : el.validationMessage;
    host.append(note);
    if (el.tagName === "SELECT") scheduleRefresh(el);
  }
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement) || form.checkValidity()) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    const invalid = [...form.elements].filter((el) => el.willValidate && !el.checkValidity());
    invalid.forEach(showInvalid);
    const first = invalid[0];
    if (first) (selects.get(first)?.button || first).focus();
  }, true);
  document.addEventListener("input", (e) => {
    if (e.target.classList?.contains("ui-invalid") && e.target.checkValidity()) clearInvalid(e.target);
  }, true);
  document.addEventListener("change", (e) => {
    if (e.target.classList?.contains("ui-invalid") && e.target.checkValidity()) clearInvalid(e.target);
  }, true);

  /* ---------- Wiring ---------- */
  function enhance(root) {
    if (!(root instanceof Element)) return;
    const pick = (selector) => (root.matches(selector) ? [root] : []).concat([...root.querySelectorAll(selector)]);
    pick("select").forEach(enhanceSelect);
    pick('input[type="file"]').forEach(enhanceFile);
    pick('input[type="date"]').forEach(enhanceDate);
    pick('input[type="time"]').forEach(enhanceTime);
    pick("audio").forEach(enhanceAudio);
    pick("form").forEach((f) => { f.noValidate = true; });
  }
  function start() {
    const message = document.getElementById("message");
    if (message) watchMessages(message);
    enhance(document.body);
    new MutationObserver((records) => {
      for (const r of records) {
        if (r.type === "attributes") enhance(r.target);
        else r.addedNodes.forEach(enhance);
      }
    }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["type", "controls"] });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
  window.UiControls = { refresh: (el) => scheduleRefresh(el), close: closePopover };
})();
