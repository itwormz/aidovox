"use strict";
// Settings → About: version, licence and the product's ground rules.
window.About = (() => {
  const REPOSITORY = "https://github.com/itwormz/aidovox";
  const tr = (ru, en) => (language === "ru" ? ru : en);
  const el = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text != null) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  const row = (label, value) => {
    const line = el("div", null, "kv");
    line.append(el("span", label, "muted"), value instanceof Node ? value : el("span", value));
    return line;
  };
  const link = (href, text) => {
    const anchor = el("a", text);
    anchor.href = href;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    return anchor;
  };

  // The author on hold: a phone at the ear and hold music in the air.
  function onHold() {
    const box = el("div", null, "about-hold");
    box.setAttribute("aria-hidden", "true");
    box.innerHTML = `<svg viewBox="0 0 96 80" width="96" height="80" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="34" cy="17" r="9"/><path d="M34 26v24M34 50l-9 24M34 50l9 24M34 34 21 46"/>
      <path d="M34 34l14-3-2-10"/><path class="phone" d="M45 9q5 8 0 16" stroke-width="6"/>
      <g class="notes"><path d="M60 27V15l9-2v12"/><circle cx="57.5" cy="27" r="2.5"/><circle cx="66.5" cy="25" r="2.5"/></g>
      <g class="notes late"><path d="M82 21V8l5 3"/><circle cx="79.5" cy="21" r="2.5"/></g>
    </svg>`;
    return box;
  }

  // The card logo also opens the line-tone check; its script loads only when needed.
  let presses = 0, lastPress = 0, tones = null;
  const loadTones = () =>
    (tones ||= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/assets/line-tones.js";
      script.onload = resolve;
      script.onerror = () => {
        tones = null;
        reject(new Error("line tones unavailable"));
      };
      document.head.append(script);
    }));
  function press(version) {
    const now = performance.now();
    presses = now - lastPress > 1200 ? 1 : presses + 1;
    lastPress = now;
    if (presses === 3) loadTones().catch(() => {});
    if (presses < 7) return;
    presses = 0;
    loadTones()
      .then(() => window.LineTones.open(version, language))
      .catch(() => {});
  }

  async function render(panel) {
    let info = {};
    try {
      info = await api("/capabilities");
    } catch {
      info = {};
    }
    const hero = el("div", null, "card about-hero");
    const logo = el("img");
    logo.src = "/assets/aidovox.svg";
    logo.alt = "";
    logo.width = logo.height = 56;
    logo.draggable = false;
    logo.className = "about-logo";
    logo.addEventListener("mousedown", (e) => e.preventDefault());
    logo.addEventListener("click", () => press(info.version));
    const text = el("div");
    const title = el("div", null, "about-title");
    title.append(el("strong", "AidoVox"), el("span", info.version || "—", "badge"));
    text.append(
      title,
      el(
        "p",
        tr(
          "Голосовой помощник для исходящих звонков, который работает на вашем компьютере или сервере.",
          "A voice assistant for outgoing calls that runs on your own computer or server.",
        ),
        "muted",
      ),
    );
    hero.append(logo, text);

    const facts = el("div", null, "card");
    facts.append(
      row(tr("Профиль установки", "Deployment profile"), info.deployment_profile || "—"),
      row(tr("Лицензия", "License"), link(REPOSITORY + "/blob/main/LICENSE", "Apache-2.0")),
      row(tr("Исходный код", "Source code"), link(REPOSITORY, "github.com/itwormz/aidovox")),
      row(tr("Сообщить о проблеме", "Report an issue"), link(REPOSITORY + "/issues", tr("Задачи на GitHub", "GitHub issues"))),
    );

    const rules = el("div", null, "card");
    const list = el("ul", null, "about-rules");
    for (const [ru, en] of [
      ["Данные, записи и ключи остаются на вашем сервере.", "Data, recordings and keys stay on your server."],
      ["Звонок начинается только после вашего подтверждения.", "A call starts only after you confirm it."],
      [
        "Помощник сообщает собеседнику только те сведения, которые вы разрешили.",
        "The assistant shares only the details you allowed.",
      ],
    ])
      list.append(el("li", tr(ru, en)));
    rules.append(el("h3", tr("Правила работы", "Ground rules")), list);

    const support = el("div", null, "card about-support"), words = el("div", null, "about-words"), ways = el("div", null, "about-ways");
    const way = (href, icon, text) => {
      const anchor = link(href, "");
      anchor.append(window.Workspace.ui.icon(icon), el("span", text));
      return anchor;
    };
    words.append(
      el("h3", tr("Поддержать автора", "Support the author")),
      el(
        "p",
        tr(
          "Ваш донат очень важен для нас. Автор остаётся на линии.",
          "Your donation is important to us. The author is holding the line.",
        ),
        "muted",
      ),
    );
    ways.append(
      way("https://github.com/sponsors/itwormz", "card", tr("Картой", "By card")),
      way("https://nowpayments.io/donation/itworm", "bitcoin", tr("Криптовалютой", "With crypto")),
    );
    support.append(onHold(), words, ways);

    panel.replaceChildren(el("h1", tr("О программе", "About")), hero, facts, rules, support);
  }

  return { render };
})();
