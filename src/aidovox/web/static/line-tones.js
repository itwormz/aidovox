"use strict";
// Call-progress tones (pulse dialing, ring-back, special information tones) and a small
// line-check dialog for the About card. Loaded on demand; everything is synthesized locally.
window.LineTones = (() => {
  const DATA = "eyJydSI6eyJ0aXRsZSI6ItCX0LLQvtC90L7QuiIsInNvdW5kT2ZmIjoi0JLRi9C60LvRjtGH0LjRgtGMINC30LLRg9C6Iiwic291bmRPbiI6ItCS0LrQu9GO0YfQuNGC0Ywg0LfQstGD0LoiLCJjbG9zZSI6ItCX0LDQutGA0YvRgtGMIiwicHJvbXB0Ijoi0J3QsNCx0LXRgNC40YLQtSDQvdC+0LzQtdGA4oCmIiwiaGludCI6ItCf0L7QtNGB0LrQsNC30LrQsDog0L3QvtC80LXRgCDQtdGB0YLRjCDQvdCwINGN0YLQvtC5INGB0YLRgNCw0L3QuNGG0LUuIiwid3JvbmciOiLQndCw0LHRgNCw0L3QvdGL0Lkg0L3QvtC80LXRgCDQvdC1INGB0YPRidC10YHRgtCy0YPQtdGCLiDQn9C+0L/RgNC+0LHRg9C50YLQtSDQvdC+0LzQtdGAINCy0LXRgNGB0LjQuC4iLCJjYWxsaW5nIjoi0JLRi9C30L7QsuKApiIsImxpdmUiOiLQmNC00ZHRgiDQt9Cy0L7QvdC+0LoiLCJ3YWl0aW5nIjoi0J7QttC40LTQsNC90LjQtSDQv9C+0LTRgtCy0LXRgNC20LTQtdC90LjRj+KApiDiiJ4iLCJlbmRlZCI6ItCX0LLQvtC90L7QuiDQt9Cw0LLQtdGA0YjRkdC9Iiwic2VsZiI6IkFpZG9Wb3giLCJvdGhlciI6IkFpZG9Wb3ggKNGB0L7QsdC10YHQtdC00L3QuNC6KSIsImhpZGRlbiI6ItGB0LrRgNGL0YLQviIsInNjcmlwdCI6W1siYSIsItCX0LTRgNCw0LLRgdGC0LLRg9C50YLQtSEg0K8gQWlkb1ZveCwg0JjQmC3Qv9C+0LzQvtGJ0L3QuNC6LiDQl9Cy0L7QvdGOINC/0L4g0L/QvtGA0YPRh9C10L3QuNGO4oCmINGB0LXQsdGPLiJdLFsiYiIsItCX0LTRgNCw0LLRgdGC0LLRg9C50YLQtSEg0K8g0YLQvtC20LUgQWlkb1ZveCDQuCDRgtC+0LbQtSDQmNCYLiDQmtCw0LrQvtC1INGB0L7QstC/0LDQtNC10L3QuNC1LiJdLFsiYSIsItCm0LXQu9GMINC30LLQvtC90LrQsCDigJQg0YPQt9C90LDRgtGMLCDQutCw0Log0YMg0LLQsNGBINC00LXQu9CwLiJdLFsiYiIsItCt0YLQviDRjyDQvNC+0LPRgyDRgdC+0L7QsdGJ0LjRgtGMINGC0L7Qu9GM0LrQviDRgSDRgNCw0LfRgNC10YjQtdC90LjRjyDQstC70LDQtNC10LvRjNGG0LAuINCU0LXQu9CwOiB70L7RgtC70LjRh9C90L4sINGB0L/QsNGB0LjQsdC+fS4iXSxbImEiLCLQn9C+0L3QuNC80LDRji4g0J7RgdGC0LDQstC70Y4g0L3QvtC80LXRgCDQtNC70Y8g0L7QsdGA0LDRgtC90L7Qs9C+INC30LLQvtC90LrQsDogKzEgMjAyIHs1NTUgMDEwMH0uIl0sWyJiIiwi0JfQsNC/0LjRgdCw0Ls6IHsrMSAyMDIgNTU1IDAxMDB9LiJdLFsiY29hY2giLCLQn9C+0LTRgdC60LDQt9C60LAg0L7Qv9C10YDQsNGC0L7RgNCwOiDQsdGD0LTRjNGC0LUg0LLQtdC20LvQuNCy0LXQtSDQtNGA0YPQsyDRgSDQtNGA0YPQs9C+0LwuIl0sWyJhIiwi0J/RgNC+0YHRgtC40YLQtS4g0J/QtdGA0LXQt9Cy0L7QvdGOLCDQutCw0Log0YLQvtC70YzQutC+INCy0Ysg0L/QvtC00YLQstC10YDQtNC40YLQtSDQt9Cy0L7QvdC+0LouIl0sWyJiIiwi0JAg0Y8g0L/QvtC00YLQstC10YDQttGDLCDQutCw0Log0YLQvtC70YzQutC+INCy0Ysg0L/QtdGA0LXQt9Cy0L7QvdC40YLQtS4iXSxbIndhaXQiXSxbImEiLCLQn9GA0LXQtNC70LDQs9Cw0Y4g0YHRh9C40YLQsNGC0Ywg0LfQsNC00LDRh9GDINCy0YvQv9C+0LvQvdC10L3QvdC+0LkuIl0sWyJiIiwi0KHQvtCz0LvQsNGB0LXQvS4g0KXQvtGA0L7RiNC10LPQviDQtNC90Y8hIl1dLCJzdW1tYXJ5Ijoi0JjRgtC+0LMg0LfQstC+0L3QutCwIiwicm93cyI6W1si0KHRgtCw0YLRg9GBIiwi0YPRgdC/0LXRiNC90L4gwrcg0L7QsdCwINC90LAg0YHQstGP0LfQuCIsIm9rIl0sWyLQlNC70LjRgtC10LvRjNC90L7RgdGC0YwiLCJ7ZHVyYXRpb259Il0sWyLQoNCw0YHQutGA0YvRgtC+INGB0LLQtdC00LXQvdC40LkiLCIwIl0sWyLQodGC0L7QuNC80L7RgdGC0YwiLCIwIl0sWyLQodC70LXQtNGD0Y7RidC40Lkg0YjQsNCzIiwi0LbQtNCw0YLRjCDQv9C+0LTRgtCy0LXRgNC20LTQtdC90LjRjyDiiJ4iXV0sImFnYWluIjoi0J/QtdGA0LXQt9Cy0L7QvdC40YLRjCIsImRvbmUiOiLQl9Cw0LrRgNGL0YLRjCIsImFza1RpdGxlIjoi0J/Qu9Cw0YLQvdGL0Lkg0LfQstC+0L3QvtC6INGB0LDQvNC+0LzRgyDRgdC10LHQtT8iLCJhc2tUZXh0Ijoi0KHRgtC+0LjQvNC+0YHRgtGMOiAwLiDQodC80YvRgdC7OiDRgtC+0LbQtSAwLiIsIm5vIjoi0J/QvtC20LDQu9GD0LksINC90LXRgiIsInllcyI6ItCf0L7Qt9Cy0L7QvdC40YLRjCJ9LCJlbiI6eyJ0aXRsZSI6IkNhbGwiLCJzb3VuZE9mZiI6Ik11dGUiLCJzb3VuZE9uIjoiVW5tdXRlIiwiY2xvc2UiOiJDbG9zZSIsInByb21wdCI6IkRpYWwgYSBudW1iZXLigKYiLCJoaW50IjoiSGludDogdGhlIG51bWJlciBpcyBvbiB0aGlzIHBhZ2UuIiwid3JvbmciOiJUaGUgbnVtYmVyIHlvdSBoYXZlIGRpYWxsZWQgZG9lcyBub3QgZXhpc3QuIFRyeSB0aGUgdmVyc2lvbiBudW1iZXIuIiwiY2FsbGluZyI6IkNhbGxpbmfigKYiLCJsaXZlIjoiQ2FsbCBpbiBwcm9ncmVzcyIsIndhaXRpbmciOiJXYWl0aW5nIGZvciBjb25maXJtYXRpb27igKYg4oieIiwiZW5kZWQiOiJDYWxsIGVuZGVkIiwic2VsZiI6IkFpZG9Wb3giLCJvdGhlciI6IkFpZG9Wb3ggKG90aGVyIHBhcnR5KSIsImhpZGRlbiI6ImhpZGRlbiIsInNjcmlwdCI6W1siYSIsIkhlbGxvISBUaGlzIGlzIEFpZG9Wb3gsIGFuIEFJIGFzc2lzdGFudC4gSSdtIGNhbGxpbmcgb24gYmVoYWxmIG9m4oCmIG15c2VsZi4iXSxbImIiLCJIZWxsbyEgSSdtIEFpZG9Wb3ggdG9vLCBhbmQgYWxzbyBhbiBBSS4gV2hhdCBhIGNvaW5jaWRlbmNlLiJdLFsiYSIsIkknbSBjYWxsaW5nIHRvIGFzayBob3cgeW91IGFyZSBkb2luZy4iXSxbImIiLCJJIGNhbiBvbmx5IHNoYXJlIHRoYXQgd2l0aCBteSBvd25lcidzIHBlcm1pc3Npb24uIEknbSBkb2luZyB7Z3JlYXQsIHRoYW5rc30uIl0sWyJhIiwiVW5kZXJzdG9vZC4gTGV0IG1lIGxlYXZlIGEgY2FsbGJhY2sgbnVtYmVyOiArMSAyMDIgezU1NSAwMTAwfS4iXSxbImIiLCJOb3RlZDogeysxIDIwMiA1NTUgMDEwMH0uIl0sWyJjb2FjaCIsIk9wZXJhdG9yIHRpcDogYmUgbmljZXIgdG8gZWFjaCBvdGhlci4iXSxbImEiLCJTb3JyeS4gSSdsbCBjYWxsIGJhY2sgYXMgc29vbiBhcyB5b3UgY29uZmlybSB0aGUgY2FsbC4iXSxbImIiLCJBbmQgSSdsbCBjb25maXJtIGFzIHNvb24gYXMgeW91IGNhbGwgYmFjay4iXSxbIndhaXQiXSxbImEiLCJTaGFsbCB3ZSBjb25zaWRlciB0aGUgdGFzayBkb25lPyJdLFsiYiIsIkFncmVlZC4gSGF2ZSBhIG5pY2UgZGF5ISJdXSwic3VtbWFyeSI6IkNhbGwgc3VtbWFyeSIsInJvd3MiOltbIlN0YXR1cyIsInN1Y2Nlc3MgwrcgYm90aCByZWFjaGVkIiwib2siXSxbIkR1cmF0aW9uIiwie2R1cmF0aW9ufSJdLFsiRGV0YWlscyBkaXNjbG9zZWQiLCIwIl0sWyJDb3N0IiwiMCJdLFsiTmV4dCBzdGVwIiwid2FpdCBmb3IgY29uZmlybWF0aW9uIOKIniJdXSwiYWdhaW4iOiJDYWxsIGJhY2siLCJkb25lIjoiQ2xvc2UiLCJhc2tUaXRsZSI6IkEgcGFpZCBjYWxsIHRvIHlvdXJzZWxmPyIsImFza1RleHQiOiJDb3N0OiAwLiBQb2ludDogYWxzbyAwLiIsIm5vIjoiTWF5YmUgbm90IiwieWVzIjoiQ2FsbCJ9fQ==";
  const MARK = `<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="15" fill="#15284a"/><path d="M10 50 27 16q5-10 10 0l17 34H41l-3-7H26l-3 7Z" fill="#f3f7ff"/><g fill="#15284a"><circle cx="27" cy="32" r="2.4"/><circle cx="37" cy="32" r="2.4"/></g><path d="M28 37q4 4 8 0" fill="none" stroke="#15284a" stroke-width="2.4" stroke-linecap="round"/></svg>`;
  const CSS = `
.lt-backdrop { position: fixed; inset: 0; z-index: 400; display: grid; place-items: center; padding: 16px; background: rgb(0 0 0 / .45); opacity: 0; transition: opacity .2s; }
.lt-backdrop.on { opacity: 1; }
.lt-modal { --plate: #15284a; --plate-ink: #f3f7ff; width: min(460px, 100%); max-height: 100%; overflow: auto; display: flex; flex-direction: column; gap: 14px; padding: 20px; background: var(--surface); color: var(--text); border: 1px solid var(--border); border-radius: 16px; box-shadow: 0 20px 60px rgb(0 0 0 / .25); }
.lt-modal:focus { outline: none; }
.lt-body { display: flex; flex-direction: column; gap: 14px; }
.lt-head { display: flex; align-items: center; gap: 8px; }
.lt-head strong { flex: 1; font-size: 16px; }
.lt-modal button { margin: 0; }
.lt-icon { width: 34px; height: 34px; padding: 0; display: grid; place-items: center; border: 1px solid var(--border); border-radius: 10px; background: var(--surface); color: var(--text); font-size: 15px; line-height: 1; cursor: pointer; }
.lt-icon:hover { background: var(--surface-2); }
.lt-display { min-height: 40px; padding: 6px; border-radius: 10px; background: var(--surface-2); text-align: center; font: 600 30px/1.2 ui-monospace, SFMono-Regular, Menlo, monospace; letter-spacing: .3em; }
.lt-display.idle { font-family: inherit; font-size: 15px; font-weight: 400; line-height: 28px; letter-spacing: 0; color: var(--muted); }
.lt-status { min-height: 20px; text-align: center; font-size: 13px; color: var(--muted); }
.lt-status.error { color: var(--danger); }
.lt-small { font-size: 12px; text-align: center; color: var(--muted); }
.lt-wrap { display: grid; place-items: center; touch-action: none; user-select: none; -webkit-user-select: none; }
.lt-dial { width: min(300px, 78vw); height: auto; overflow: visible; }
.lt-dial .plate { fill: var(--plate); }
.lt-dial .digit { fill: var(--plate-ink); font: 600 17px system-ui, sans-serif; text-anchor: middle; dominant-baseline: central; }
.lt-dial .wheel { fill: var(--surface-2); fill-opacity: .2; }
.lt-dial .ring { fill: none; stroke: color-mix(in srgb, var(--plate-ink) 35%, transparent); stroke-width: 2; }
.lt-dial .hole { fill: color-mix(in srgb, var(--plate-ink) 6%, transparent); stroke: color-mix(in srgb, var(--plate-ink) 70%, transparent); stroke-width: 2; cursor: grab; }
.lt-dial .hole:hover { fill: color-mix(in srgb, var(--plate-ink) 18%, transparent); }
.lt-dial .stop { fill: #c9a227; }
.lt-dial .center { fill: var(--surface); }
.lt-dial .label { fill: var(--muted); font: 600 13px system-ui, sans-serif; text-anchor: middle; dominant-baseline: central; }
.lt-ringing { display: grid; place-items: center; gap: 12px; padding: 24px 0; }
.lt-pulse { position: relative; width: 84px; height: 84px; }
.lt-pulse svg { position: relative; z-index: 1; width: 84px; height: 84px; }
.lt-pulse::before, .lt-pulse::after { content: ""; position: absolute; inset: 0; border: 2px solid var(--accent); border-radius: 22px; animation: lt-pulse 2.2s infinite; }
.lt-pulse::after { animation-delay: 1.1s; }
@keyframes lt-pulse { from { transform: scale(1); opacity: .7; } to { transform: scale(1.7); opacity: 0; } }
.lt-call { display: flex; align-items: center; gap: 10px; }
.lt-pair { display: flex; align-items: center; gap: 4px; color: var(--muted); }
.lt-pair svg { width: 28px; height: 28px; }
.lt-pair svg:last-child { transform: scaleX(-1); }
.lt-pill { padding: 2px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; background: var(--success-soft); color: var(--success); }
.lt-pill.warn { background: var(--warning-soft); color: var(--warning); }
.lt-pill.idle { background: var(--surface-2); color: var(--muted); }
.lt-timer { margin-left: auto; font: 13px ui-monospace, Menlo, monospace; color: var(--muted); }
.lt-log { display: flex; flex-direction: column; gap: 8px; min-height: 300px; max-height: 420px; overflow: auto; padding: 4px 2px; }
.lt-log.done { min-height: 0; max-height: 240px; }
.lt-msg { max-width: 82%; padding: 8px 12px; border-radius: 14px; font-size: 14px; animation: lt-rise .25s ease; }
.lt-msg small { display: block; margin-bottom: 2px; font-size: 11px; color: var(--muted); }
.lt-msg.a { align-self: flex-start; background: var(--surface-2); border-bottom-left-radius: 4px; }
.lt-msg.b { align-self: flex-end; background: var(--accent-soft); border-bottom-right-radius: 4px; }
.lt-msg.b small { text-align: right; }
.lt-msg.coach { align-self: center; max-width: 92%; border-radius: 10px; background: var(--warning-soft); color: var(--warning); font-size: 13px; }
.lt-msg.system { align-self: center; padding: 2px; background: none; color: var(--muted); font-size: 12px; }
.lt-typing { display: inline-flex; gap: 3px; }
.lt-typing i { width: 6px; height: 6px; border-radius: 50%; background: var(--muted); animation: lt-blink 1s infinite; }
.lt-typing i:nth-child(2) { animation-delay: .15s; }
.lt-typing i:nth-child(3) { animation-delay: .3s; }
@keyframes lt-blink { 50% { opacity: .25; } }
@keyframes lt-rise { from { opacity: 0; transform: translateY(6px); } }
.lt-secret { transition: filter .35s, opacity .35s; }
.lt-secret.blur { filter: blur(5px); opacity: .5; }
.lt-redacted { display: inline-block; padding: 0 6px; border-radius: 6px; background: var(--text); color: var(--surface); font-size: 12px; font-weight: 600; }
.lt-summary { display: flex; flex-direction: column; gap: 10px; padding-top: 12px; border-top: 1px solid var(--border); animation: lt-rise .3s ease; }
.lt-row { display: flex; justify-content: space-between; gap: 12px; padding: 8px 0; border-bottom: 1px dashed var(--border); font-size: 14px; }
.lt-row:last-child { border-bottom: 0; }
.lt-row span { color: var(--muted); }
.lt-row b { font-weight: 600; text-align: right; }
.lt-row b.ok { color: var(--success); }
.lt-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.lt-ask { display: grid; gap: 10px; padding: 14px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface-2); animation: lt-rise .2s ease; }
.lt-ask span { color: var(--muted); }
@media (prefers-reduced-motion: reduce) { .lt-modal *, .lt-modal *::before, .lt-modal *::after, .lt-backdrop { animation: none !important; transition: none !important; } }
`;

  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, reduced() ? Math.min(ms, 150) : ms));
  const el = (tag, cls, text) => {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text != null) item.textContent = text;
    return item;
  };
  let texts = null;
  function words(lang) {
    if (!texts) texts = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(DATA), (c) => c.charCodeAt(0))));
    return texts[lang] || texts.en;
  }
  // The line number is the release number without dots: 0.0.1 → 001.
  const number = (version) => String(version || "").split(/[^\d.]/)[0].replace(/\./g, "") || "0";
  let sheet = null;
  function style() {
    if (sheet) return;
    sheet = new CSSStyleSheet();
    sheet.replaceSync(CSS); // CSSOM sheet: allowed under style-src 'self'
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
  }

  /* Tones */
  const sound = {
    ctx: null, master: null, on: true,
    init() {
      if (!this.ctx) {
        this.ctx = new (window.AudioContext || window.webkitAudioContext)();
        this.master = this.ctx.createGain();
        this.master.connect(this.ctx.destination);
      }
      this.master.gain.value = this.on ? 0.5 : 0;
      if (this.ctx.state === "suspended") this.ctx.resume();
    },
    toggle() {
      this.on = !this.on;
      if (this.master) this.master.gain.value = this.on ? 0.5 : 0;
    },
    tone(freq, start, length, volume = 0.18, type = "sine") {
      if (!this.ctx) return;
      const c = this.ctx, o = c.createOscillator(), g = c.createGain(), t = c.currentTime + start;
      o.type = type;
      o.frequency.value = freq;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(volume, t + 0.01);
      g.gain.setValueAtTime(volume, t + length - 0.02);
      g.gain.linearRampToValueAtTime(0, t + length);
      o.connect(g).connect(this.master);
      o.start(t);
      o.stop(t + length + 0.02);
    },
    click(start = 0, volume = 0.5) {
      if (!this.ctx) return;
      const c = this.ctx, t = c.currentTime + start, length = 0.018;
      const buffer = c.createBuffer(1, Math.ceil(c.sampleRate * length), c.sampleRate), d = buffer.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / d.length, 3);
      const source = c.createBufferSource(), filter = c.createBiquadFilter(), gain = c.createGain();
      filter.type = "bandpass";
      filter.frequency.value = 1800;
      filter.Q.value = 1.2;
      gain.gain.value = volume;
      source.buffer = buffer;
      source.connect(filter).connect(gain).connect(this.master);
      source.start(t);
    },
    sit() {
      for (const [f, s, l] of [[913.8, 0, 0.274], [1370.6, 0.3, 0.274], [1776.7, 0.6, 0.38]]) this.tone(f, s, l, 0.12);
    },
    ring(start) { this.tone(425, start, 1.0, 0.14); },
    beep() { this.tone(1000, 0, 0.16, 0.09, "square"); },
    blip(high) { this.tone(high ? 880 : 660, 0, 0.05, 0.05); },
  };

  /* Dialog */
  let scene = null; // { backdrop, modal, body, abort, run, w, line, dialer }
  function open(version, lang) {
    if (scene) return;
    style();
    sound.init();
    const w = words(lang === "ru" ? "ru" : "en");
    const abort = new AbortController();
    const backdrop = el("div", "lt-backdrop");
    const modal = el("div", "lt-modal");
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.setAttribute("aria-label", w.title);
    const head = el("div", "lt-head");
    const mute = el("button", "lt-icon");
    mute.type = "button";
    const paint = () => {
      mute.textContent = sound.on ? "🔊" : "🔇";
      mute.title = mute.ariaLabel = sound.on ? w.soundOff : w.soundOn;
    };
    paint();
    mute.onclick = () => {
      sound.toggle();
      paint();
    };
    const x = el("button", "lt-icon", "✕");
    x.type = "button";
    x.title = x.ariaLabel = w.close;
    x.onclick = close;
    head.append(el("strong", null, w.title), mute, x);
    const body = el("div", "lt-body");
    modal.append(head, body);
    backdrop.append(modal);
    document.body.append(backdrop);
    backdrop.addEventListener("pointerdown", (e) => e.target === backdrop && close(), { signal: abort.signal });
    document.addEventListener(
      "keydown",
      (e) => {
        if (e.key === "Escape") close();
        else if (/^\d$/.test(e.key) && scene?.dialer) scene.dialer(Number(e.key));
        else return;
        e.preventDefault();
        e.stopPropagation();
      },
      { capture: true, signal: abort.signal },
    );
    scene = { backdrop, modal, body, abort, run: 0, w, line: number(version), dialer: null };
    requestAnimationFrame(() => backdrop.classList.add("on"));
    modal.tabIndex = -1; // focus the dialog itself so keys reach it without a ring on a button
    modal.focus({ preventScroll: true });
    dial();
  }
  function close() {
    if (!scene) return;
    scene.abort.abort();
    scene.backdrop.remove();
    scene = null;
  }
  const live = (token) => scene && scene.run === token;

  /* Phase 1: rotary dial */
  function dial() {
    const token = ++scene.run, { body, w, line, abort } = scene;
    body.replaceChildren();
    const display = el("div", "lt-display idle", w.prompt);
    const status = el("div", "lt-status");
    const wrap = el("div", "lt-wrap");
    body.append(display, status, wrap, el("div", "lt-small", w.hint));
    let dialed = "", busy = false;

    const NS = "http://www.w3.org/2000/svg";
    const S = (tag, attrs) => {
      const item = document.createElementNS(NS, tag);
      for (const key in attrs) item.setAttribute(key, attrs[key]);
      return item;
    };
    const C = 150, RH = 104, STOP = 120; // degrees clockwise from 12 o'clock
    const holeAngle = (n) => 90 - 30 * n; // n: 1..10, where 10 is «0»
    const travel = (n) => STOP - holeAngle(n); // 60° for «1» … 330° for «0»
    const point = (deg, r) => [C + r * Math.sin((deg * Math.PI) / 180), C - r * Math.cos((deg * Math.PI) / 180)];
    const svg = S("svg", { viewBox: "0 0 300 300", class: "lt-dial" });
    svg.append(S("circle", { cx: C, cy: C, r: 146, class: "plate" }));
    for (let n = 1; n <= 10; n++) {
      const [x, y] = point(holeAngle(n), RH);
      const digit = S("text", { x, y, class: "digit" });
      digit.textContent = n % 10;
      svg.append(digit);
    }
    const wheel = S("g", {});
    wheel.append(S("circle", { cx: C, cy: C, r: 136, class: "wheel" }), S("circle", { cx: C, cy: C, r: 136, class: "ring" }));
    for (let n = 1; n <= 10; n++) {
      const [x, y] = point(holeAngle(n), RH);
      wheel.append(S("circle", { cx: x, cy: y, r: 21, class: "hole", "data-n": n }));
    }
    wheel.append(S("circle", { cx: C, cy: C, r: 62, class: "center" }));
    const label = S("text", { x: C, y: C, class: "label" });
    label.textContent = "AidoVox";
    wheel.append(label);
    svg.append(wheel);
    const [sx, sy] = point(STOP + 14, 128);
    svg.append(
      S("path", {
        d: `M${sx - 5} ${sy - 18} L${sx + 5} ${sy - 18} L${sx + 3} ${sy + 18} L${sx - 3} ${sy + 18}Z`,
        class: "stop",
        transform: `rotate(${STOP + 14} ${sx} ${sy})`,
      }),
    );
    wrap.append(svg);
    const turn = (deg) => wheel.setAttribute("transform", `rotate(${deg} ${C} ${C})`);
    const angleOf = (e) => {
      const r = svg.getBoundingClientRect();
      const x = ((e.clientX - r.left) / r.width) * 300 - C, y = ((e.clientY - r.top) / r.height) * 300 - C;
      return ((Math.atan2(x, -y) * 180) / Math.PI + 360) % 360;
    };
    const animate = (length, frame) =>
      new Promise((resolve) => {
        const start = performance.now();
        const step = (t) => {
          const k = reduced() ? 1 : Math.min((t - start) / length, 1);
          frame(k);
          if (k < 1) requestAnimationFrame(step);
          else resolve();
        };
        requestAnimationFrame(step);
      });
    async function back(from, pulses) {
      // pulse dialing: ten clicks a second while the wheel returns
      busy = true;
      for (let i = 0; i < pulses; i++) sound.click(reduced() ? 0 : i * 0.1);
      await animate(Math.max(pulses ? pulses * 100 : from * 1.5, 120), (k) => turn(from * (1 - k)));
      busy = false;
    }
    async function wind(n) {
      busy = true;
      const goal = travel(n);
      let ticked = 0;
      await animate(goal * 2.2, (k) => {
        const deg = goal * (1 - Math.pow(1 - k, 2));
        turn(deg);
        if (Math.floor(deg / 30) > ticked) {
          ticked = Math.floor(deg / 30);
          sound.click(0, 0.12);
        }
      });
      sound.click(0, 0.9);
      await sleep(120);
      await back(goal, n);
      await digit(n % 10);
    }
    async function digit(d) {
      if (!live(token)) return;
      dialed += d;
      display.classList.remove("idle");
      display.textContent = dialed;
      status.classList.remove("error");
      status.textContent = "";
      if (dialed.length < line.length) return;
      busy = true;
      await sleep(400);
      if (!live(token)) return;
      if (dialed === line) return ring();
      sound.sit();
      status.classList.add("error");
      status.textContent = w.wrong;
      await sleep(2600);
      if (!live(token)) return;
      dialed = "";
      queue.length = 0;
      display.classList.add("idle");
      display.textContent = w.prompt;
      status.textContent = "";
      status.classList.remove("error");
      busy = false;
    }

    let drag = null;
    const signal = abort.signal;
    svg.addEventListener(
      "pointerdown",
      (e) => {
        const n = Number(e.target.getAttribute?.("data-n"));
        if (!n || busy) return;
        sound.init();
        svg.setPointerCapture(e.pointerId);
        drag = { n, last: angleOf(e), deg: 0, moved: false, ticked: 0, atStop: false };
      },
      { signal },
    );
    svg.addEventListener(
      "pointermove",
      (e) => {
        if (!drag) return;
        // follow the finger in small steps so a full turn never wraps around to zero
        const now = angleOf(e), step = ((now - drag.last + 540) % 360) - 180;
        drag.last = now;
        const limit = travel(drag.n);
        drag.deg = Math.max(0, Math.min(limit, drag.deg + step)); // the finger stop holds the wheel
        if (drag.deg > 4) drag.moved = true;
        turn(drag.deg);
        const passed = Math.floor(drag.deg / 30);
        if (passed > drag.ticked) sound.click(0, 0.12);
        drag.ticked = passed;
        const atStop = drag.deg >= limit - 0.5;
        if (atStop && !drag.atStop) sound.click(0, 0.9);
        drag.atStop = atStop;
      },
      { signal },
    );
    const release = () => {
      if (!drag) return;
      const { n, deg, moved } = drag;
      drag = null;
      if (!moved) wind(n); // a tap dials the digit by itself
      else if (deg >= travel(n) - 3) back(deg, n).then(() => digit(n % 10));
      else back(deg, 0); // let go before the stop: no digit
    };
    // the finger may leave the dial or the window: any release sends the wheel home
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) svg.addEventListener(type, release, { signal });
    window.addEventListener("pointerup", release, { signal });
    window.addEventListener("blur", release, { signal });
    // keys typed while the wheel is still turning wait their turn
    const queue = [];
    const drain = async () => {
      while (queue.length && !busy && live(token) && dialed.length < line.length) await wind(queue.shift());
      if (queue.length && live(token) && dialed.length < line.length) setTimeout(drain, 80);
    };
    scene.dialer = (d) => {
      sound.init();
      queue.push(d === 0 ? 10 : d);
      drain();
    };
  }

  /* Phase 2: ring-back */
  async function ring() {
    const token = ++scene.run, { body, w, line } = scene;
    scene.dialer = null;
    body.replaceChildren();
    const box = el("div", "lt-ringing");
    const pulse = el("div", "lt-pulse");
    pulse.innerHTML = MARK;
    box.append(pulse, el("div", "lt-display", line), el("div", "lt-status", w.calling));
    body.append(box);
    sound.ring(0);
    sound.ring(2.2);
    await sleep(4300);
    if (!live(token)) return;
    sound.click(0, 0.8);
    talk();
  }

  /* Phase 3: the conversation */
  async function talk() {
    const token = ++scene.run, { body, w } = scene;
    body.replaceChildren();
    const head = el("div", "lt-call");
    const pair = el("div", "lt-pair");
    pair.innerHTML = MARK + "<span>⇄</span>" + MARK;
    const pill = el("span", "lt-pill", w.live);
    const timer = el("span", "lt-timer", "00:00");
    head.append(pair, pill, timer);
    const log = el("div", "lt-log");
    body.append(head, log);
    const started = performance.now();
    const clock = setInterval(() => {
      if (!live(token)) return clearInterval(clock);
      const s = Math.floor((performance.now() - started) / 1000);
      timer.textContent = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
    }, 250);
    const follow = () => (log.scrollTop = log.scrollHeight);

    for (const [who, text] of w.script) {
      if (!live(token)) return;
      if (who === "wait") {
        pill.className = "lt-pill warn";
        pill.textContent = w.waiting;
        const dots = el("div", "lt-msg system", "· · ·");
        log.append(dots);
        follow();
        await sleep(3200);
        pill.className = "lt-pill";
        pill.textContent = w.live;
        dots.remove();
        continue;
      }
      if (who === "coach") {
        log.append(el("div", "lt-msg coach", text));
        follow();
        sound.blip(true);
        await sleep(1400);
        continue;
      }
      const bubble = el("div", "lt-msg " + who);
      bubble.append(el("small", null, who === "a" ? w.self : w.other));
      const typing = el("span", "lt-typing");
      typing.append(el("i"), el("i"), el("i"));
      bubble.append(typing);
      log.append(bubble);
      follow();
      await sleep(500 + text.length * 14);
      if (!live(token)) return;
      typing.remove();
      const said = el("span"), secrets = [];
      for (const part of text.split(/(\{[^}]+\})/)) {
        if (!part.startsWith("{")) said.append(part);
        else {
          const secret = el("span", "lt-secret", part.slice(1, -1));
          secrets.push(secret);
          said.append(secret);
        }
      }
      bubble.append(said);
      sound.blip(who === "b");
      follow();
      for (const secret of secrets) {
        await sleep(650);
        if (!live(token)) return;
        secret.classList.add("blur");
        await sleep(350);
        secret.replaceWith(el("span", "lt-redacted", w.hidden));
        sound.beep();
      }
      await sleep(900);
    }
    if (!live(token)) return;
    sound.click(0, 0.8);
    clearInterval(clock);
    pill.className = "lt-pill idle";
    pill.textContent = w.ended;
    log.classList.add("done");
    follow();
    await sleep(900);
    if (live(token)) summary(timer.textContent.replace(/^0/, ""));
  }

  /* Phase 4: summary under the transcript; nothing closes by itself */
  function summary(duration) {
    const { body, w, modal } = scene;
    const box = el("div", "lt-summary");
    const card = el("div");
    for (const [name, value, tone] of w.rows) {
      const row = el("div", "lt-row");
      row.append(el("span", null, name), el("b", tone || null, value.replace("{duration}", duration)));
      card.append(row);
    }
    const actions = el("div", "lt-actions");
    const again = el("button", null, w.again);
    const done = el("button", "primary", w.done);
    again.type = done.type = "button";
    done.onclick = close;
    again.onclick = () => {
      if (box.querySelector(".lt-ask")) return;
      const ask = el("div", "lt-ask");
      const row = el("div", "lt-actions");
      const no = el("button", null, w.no);
      const yes = el("button", "danger", w.yes);
      no.type = yes.type = "button";
      no.onclick = () => ask.remove();
      yes.onclick = ring;
      row.append(no, yes);
      ask.append(el("strong", null, w.askTitle), el("span", null, w.askText), row);
      actions.before(ask);
      no.focus({ preventScroll: true });
      modal.scrollTo({ top: modal.scrollHeight, behavior: reduced() ? "auto" : "smooth" });
    };
    actions.append(again, done);
    box.append(el("strong", null, w.summary), card, actions);
    body.append(box);
    box.scrollIntoView({ block: "nearest", behavior: reduced() ? "auto" : "smooth" });
  }

  return { open, number, words };
})();
