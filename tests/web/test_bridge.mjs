import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/bridge.js", import.meta.url), "utf8");
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise(resolve => setImmediate(resolve)); };

function page({ secure = true, on = "on", reply } = {}) {
  const store = { "aidovox-bridge": on }, sockets = [], requests = [], locks = [], timers = [], listeners = {};
  class Socket {
    constructor(url) { Object.assign(this, { url, readyState: 1, sent: [] }); sockets.push(this); }
    send(data) { this.sent.push(typeof data === "string" ? JSON.parse(data) : data); }
    close(code = 1000) { if (this.readyState !== 3) { this.readyState = 3; this.onclose({ code }); } }
    hear(message) { this.onmessage({ data: JSON.stringify(message) }); }
  }
  const window = { isSecureContext: secure, addEventListener: (name, act) => { listeners[name] = act; } };
  const context = vm.createContext({
    window, language: "en", csrf: "token", URL, AbortController, Uint8Array, DataView, atob, console, Date, Promise,
    WebSocket: Socket, location: { protocol: "https:", host: "aidovox.example", origin: "https://aidovox.example" },
    localStorage: { getItem: key => store[key], setItem: (key, value) => { store[key] = value; } },
    navigator: { locks: { request: async (_name, { signal }, act) => { locks.push(signal); return act(); } } },
    setTimeout: (act, delay) => { if (delay !== 1200) timers.push([act, delay]); },
    fetch: async (url, options) => { requests.push([url, options]); return (reply || (() => new Response("hello", { status: 200, headers: { "content-type": "text/plain" } })))(url, options); },
  });
  vm.runInContext(source, context);
  return { bridge: window.Bridge, sockets, requests, locks, timers, listeners, store };
}

test("the tab carries a request to this computer and sends the answer back", async () => {
  const { bridge, sockets, requests } = page();
  bridge.start();
  await settle();
  assert.equal(sockets[0].url, "wss://aidovox.example/api/bridge");
  sockets[0].hear({ ready: true });
  assert.equal(bridge.state, "on");
  sockets[0].hear({ id: 7, method: "POST", host: "127.0.0.1", port: 11434, path: "/v1/chat/completions", query: "a=1", headers: { accept: "*/*" }, body: Buffer.from("héllo").toString("base64") });
  await settle();
  const [url, options] = requests[0];
  assert.equal(url, "http://127.0.0.1:11434/v1/chat/completions?a=1");
  assert.equal(options.credentials, "omit");
  assert.equal(Buffer.from(options.body).toString(), "héllo");
  const [head, chunk, end] = sockets[0].sent;
  assert.deepEqual(head, { id: 7, status: 200, type: "text/plain" });
  assert.deepEqual(Array.from(chunk.slice(0, 4)), [0, 0, 0, 7]);
  assert.equal(Buffer.from(chunk.slice(4)).toString(), "hello");
  assert.deepEqual(end, { id: 7, end: true });
});

test("the server cannot send the tab anywhere but to this computer", async () => {
  const { bridge, sockets, requests } = page();
  bridge.start();
  await settle();
  const hostile = [
    { host: "192.0.2.1", port: 80, path: "/x" },
    { host: "localhost", port: "@192.0.2.1", path: "/x" },
    { host: "127.0.0.1", port: 80, path: "//192.0.2.1/x" },
    { host: "127.0.0.1", port: 80, path: "@192.0.2.1/x" },
    { host: "127.0.0.1", port: 80, path: "http://192.0.2.1/x", query: "@192.0.2.1" },
  ];
  hostile.forEach((place, id) => sockets[0].hear({ id, method: "GET", headers: {}, ...place }));
  await settle();
  assert.equal(requests.length, hostile.length);
  for (const [url] of requests) assert.match(url, /^http:\/\/(localhost|127\.0\.0\.1)\//);
});

test("a cancelled request is stopped and stays silent", async () => {
  let stopped = false;
  const { bridge, sockets } = page({ reply: (_url, { signal }) => new Promise((_resolve, reject) => signal.addEventListener("abort", () => { stopped = true; reject(new Error("aborted")); })) });
  bridge.start();
  await settle();
  sockets[0].hear({ id: 1, method: "GET", host: "localhost", port: 1, path: "/x", headers: {} });
  sockets[0].hear({ id: 1, cancel: true });
  await settle();
  assert.equal(stopped, true);
  assert.deepEqual(sockets[0].sent, []);
});

test("a lost connection is opened again, a sign-out ends it and keeps the choice", async () => {
  const { bridge, sockets, timers, store, locks } = page();
  bridge.start();
  await settle();
  sockets[0].close(1006);
  await settle();
  timers.shift()[0]();
  await settle();
  assert.equal(sockets.length, 2);
  bridge.leave();
  await settle();
  assert.equal(sockets[1].readyState, 3);
  assert.equal(locks[0].aborted, true);
  assert.deepEqual([bridge.state, sockets.length, timers.length], ["off", 2, 0]);
  assert.equal(store["aidovox-bridge"], "on");
  bridge.start();
  await settle();
  assert.equal(sockets.length, 3);
});

test("another computer is named, and an insecure page explains itself", async () => {
  const { bridge, sockets } = page();
  bridge.start();
  await settle();
  sockets[0].close(4009);
  await settle();
  assert.equal(bridge.state, "busy");
  const plain = page({ secure: false });
  plain.bridge.start();
  assert.equal(plain.bridge.state, "insecure");
  const off = page({ on: "off" });
  off.bridge.start();
  assert.equal(off.bridge.state, "off");
});
