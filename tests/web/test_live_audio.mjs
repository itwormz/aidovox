import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../../src/aidovox/web/static/live-audio.js", import.meta.url), "utf8");

// Just enough of the browser audio stack to drive LiveAudio.
function browser({ failModule = false, holdModule = false, connecting = false, ackOwner = true, ownerWait = null } = {}) {
  const sockets = [];
  const tracks = [];
  const pending = [];
  class Node {
    connect(next) {
      return next ?? this;
    }
    disconnect() {}
  }
  class WebSocket {
    static CONNECTING = 0;
    static OPEN = 1;
    constructor(url) {
      this.url = url;
      this.readyState = connecting ? 0 : 1;
      this.sent = [];
      this.listeners = [];
      sockets.push(this);
    }
    addEventListener(type, listener) {
      if (type === "open") this.listeners.push(listener);
    }
    removeEventListener(type, listener) {
      this.listeners = this.listeners.filter((item) => item !== listener);
    }
    open() {
      this.readyState = 1;
      this.listeners.splice(0).forEach((listener) => listener());
    }
    send(data) {
      this.sent.push(data);
      // The server confirms the microphone owner.
      if (data === "takeover:on" && ackOwner) queueMicrotask(() => this.onmessage({ data: ackOwner === "busy" ? "takeover:busy" : "takeover:on" }));
    }
    close() {
      this.readyState = 3;
    }
  }
  class AudioContext {
    sampleRate = 48000;
    destination = new Node();
    audioWorklet = {
      addModule: async () => {
        if (failModule) throw new Error("module");
        if (holdModule) await new Promise(() => {}); // a module load that never finishes
      },
    };
    async resume() {}
    close() {}
    createMediaStreamSource() {
      return new Node();
    }
  }
  const context = vm.createContext({
    WebSocket,
    AudioContext,
    StereoPannerNode: Node,
    GainNode: Node,
    AudioWorkletNode: class extends Node {
      port = {};
    },
    location: { protocol: "http:", host: "example.test" },
    // `ownerWait` shortens the wait for the server to confirm the takeover.
    setTimeout: ownerWait === null ? setTimeout : (fn) => setTimeout(fn, ownerWait),
    clearTimeout,
    queueMicrotask,
    URL,
    navigator: {
      mediaDevices: {
        getUserMedia: () =>
          new Promise((resolve) => {
            const track = { stopped: false, stop() { this.stopped = true; } };
            tracks.push(track);
            pending.push(() => resolve({ getTracks: () => [track] }));
          }),
      },
    },
  });
  vm.runInContext(`${source}\n;globalThis.LiveAudio = LiveAudio;`, context);
  const grant = async () => {
    while (!pending.length) await new Promise((resolve) => setImmediate(resolve));
    pending.shift()();
    await new Promise((resolve) => setImmediate(resolve));
  };
  return { audio: context.LiveAudio, sockets, tracks, grant };
}

test("two takeover clicks share one microphone", async () => {
  const { audio, tracks, grant } = browser();
  await audio.listen("call-1");
  const first = audio.talk(true);
  const second = audio.talk(true);
  await grant();
  await Promise.all([first, second]);
  assert.equal(tracks.length, 1);
  assert.equal(audio.talking, true);
  await audio.talk(false);
  assert.equal(tracks[0].stopped, true);
});

test("a microphone granted after hand-back is released at once", async () => {
  const { audio, tracks, grant } = browser();
  await audio.listen("call-1");
  const starting = assert.rejects(audio.talk(true), { name: "AbortError" });
  await audio.talk(false);
  await grant();
  await starting;
  assert.equal(tracks[0].stopped, true);
  assert.equal(audio.talking, false);
});

test("hand-back releases the microphone while the capture module still loads", async () => {
  const { audio, tracks, grant } = browser({ holdModule: true });
  await audio.listen("call-1");
  audio.talk(true).catch(() => {});
  await grant(); // the stream is granted; the module load hangs
  assert.equal(tracks[0].stopped, false);
  await audio.talk(false);
  assert.equal(tracks[0].stopped, true);
});

test("the takeover starts and ends on the page's own live connection", async () => {
  const { audio, sockets, grant } = browser();
  await audio.listen("call-1");
  const starting = audio.talk(true);
  await grant();
  await starting;
  await audio.talk(false);
  assert.deepEqual(sockets[0].sent.filter((item) => typeof item === "string"), ["takeover:on", "takeover:off"]);
});

test("a failed microphone start stops the acquired tracks", async () => {
  const { audio, tracks, grant } = browser({ failModule: true });
  await audio.listen("call-1");
  const failed = assert.rejects(audio.talk(true), /module/);
  await grant();
  await failed;
  assert.equal(tracks[0].stopped, true);
  assert.equal(audio.talking, false);
});

test("a replaced socket closing late does not stop the new one", async () => {
  const { audio, sockets } = browser();
  await audio.listen("call-1");
  await audio.listen("call-1");
  sockets[0].onclose();
  assert.equal(audio.listening, true);
  assert.equal(audio.key, "call-1");
});

test("a microphone started before the socket opens is announced once it does", async () => {
  const { audio, sockets, grant } = browser({ connecting: true });
  await audio.listen("call-1");
  const starting = audio.talk(true);
  await grant();
  assert.deepEqual(sockets[0].sent, []);
  assert.equal(audio.talking, false); // still waiting for the server to confirm the owner
  sockets[0].open();
  await starting;
  assert.deepEqual(sockets[0].sent, ["takeover:on"]);
  assert.equal(audio.talking, true);
});

test("a socket that fails before opening never confirms a takeover", async () => {
  const { audio, sockets, tracks, grant } = browser({ connecting: true, ackOwner: false });
  await audio.listen("call-1");
  const starting = assert.rejects(audio.talk(true), /not_listening/);
  await grant();
  sockets[0].onclose(); // the connection fails before it opens
  await starting;
  assert.equal(tracks[0].stopped, true);
  assert.equal(audio.talking, false);
});

test("another operator's takeover makes the start fail and release the microphone", async () => {
  const { audio, tracks, grant } = browser({ ackOwner: "busy" });
  await audio.listen("call-1");
  const starting = assert.rejects(audio.talk(true), /microphone_busy/);
  await grant();
  await starting;
  assert.equal(tracks[0].stopped, true);
  assert.equal(audio.talking, false);
});

test("a failed microphone never asks to take over", async () => {
  const { audio, sockets, grant } = browser({ failModule: true });
  await audio.listen("call-1");
  const failed = assert.rejects(audio.talk(true), /module/);
  await grant();
  await failed;
  assert.equal(sockets[0].sent.includes("takeover:on"), false);
});

test("a socket that opens after the owner wait never starts a takeover", async () => {
  const { audio, sockets, tracks, grant } = browser({ connecting: true, ownerWait: 0 });
  await audio.listen("call-1");
  const starting = assert.rejects(audio.talk(true), /not_listening/);
  await grant();
  await starting; // the wait ran out while the socket was still connecting
  assert.equal(tracks[0].stopped, true);
  sockets[0].open();
  assert.deepEqual(sockets[0].sent, []);
  assert.equal(audio.talking, false);
});

test("an unconfirmed takeover request is handed back after the owner wait", async () => {
  const { audio, sockets, tracks, grant } = browser({ ackOwner: false, ownerWait: 0 });
  await audio.listen("call-1");
  const starting = assert.rejects(audio.talk(true), /not_listening/);
  await grant();
  await starting;
  assert.equal(tracks[0].stopped, true);
  assert.deepEqual(sockets[0].sent, ["takeover:on", "takeover:off"]);
  assert.equal(audio.talking, false);
});
