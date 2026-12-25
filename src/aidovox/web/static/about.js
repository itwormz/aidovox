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

    const support = el("div", null, "card about-support"), words = el("div"), ways = el("div", null, "about-ways");
    words.append(
      el("h3", tr("Поддержать разработку", "Support development")),
      el(
        "p",
        tr(
          "AidoVox бесплатный. Если он вам помог, буду благодарен за донат на развитие.",
          "AidoVox is free. If it helped you, I would appreciate a donation to support its development.",
        ),
        "muted",
      ),
    );
    ways.append(
      link("https://github.com/sponsors/itwormz", "GitHub Sponsors"),
      link("https://nowpayments.io/donation/itworm", tr("Криптовалютой", "Crypto")),
    );
    support.append(words, ways);

    panel.replaceChildren(el("h1", tr("О программе", "About")), hero, facts, rules, support);
  }

  return { render };
})();
