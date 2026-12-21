"use strict";

// Live call audio for the operator: hear both sides, and during a takeover speak
// into the call through the microphone. Frames arrive as one byte of side
// (0 = the other side, 1 = our side) followed by 20 ms of 8 kHz PCM16.
const LiveAudio = (() => {
  const RATE = 8000;
  const LEAD = 0.12; // seconds of buffer before playback starts
  const MAX_LAG = 0.8; // never fall further behind the call than this
  const PAN = [-0.35, 0.35];
  let socket = null;
  let context = null;
  let panners = [];
  let playhead = [0, 0];
  let mic = null;
  let starting = null; // the microphone startup in progress, shared by every caller
  let owners = []; // waiting for the server to start the takeover on this connection
  const OWNER_WAIT_MS = 5000;
  let changed = () => {};

  function play(side, frame) {
    // While the operator talks, our side is their own voice: do not echo it back.
    if (side === 1 && mic) return;
    const view = new DataView(frame.buffer, frame.byteOffset, frame.byteLength);
    const samples = new Float32Array(frame.byteLength >> 1);
    for (let i = 0; i < samples.length; i++) samples[i] = view.getInt16(i * 2, true) / 32768;
    const buffer = context.createBuffer(1, samples.length, RATE);
    buffer.copyToChannel(samples, 0);
    const source = context.createBufferSource();
    source.buffer = buffer;
    source.connect(panners[side]);
    const now = context.currentTime;
    if (playhead[side] < now + 0.02 || playhead[side] > now + MAX_LAG) playhead[side] = now + LEAD;
    source.start(playhead[side]);
    playhead[side] += buffer.duration;
  }

  async function listen(key, onChange = () => {}) {
    stop();
    changed = onChange;
    context = new AudioContext();
    await context.resume();
    panners = PAN.map((pan) => {
      const node = new StereoPannerNode(context, { pan });
      node.connect(context.destination);
      return node;
    });
    playhead = [0, 0];
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const own = new WebSocket(`${scheme}://${location.host}/api/calls/runtime/${encodeURIComponent(key)}/live`);
    socket = own;
    own.binaryType = "arraybuffer";
    own.onmessage = ({ data }) => {
      if (data === "takeover:on") {
        owners.splice(0).forEach((waiter) => waiter.resolve());
        return;
      }
      if (data === "takeover:busy") {
        // Another operator is already speaking into this call.
        owners.splice(0).forEach((waiter) => waiter.reject(new Error("microphone_busy")));
        return;
      }
      if (!(data instanceof ArrayBuffer) || data.byteLength < 3) return;
      const bytes = new Uint8Array(data);
      play(bytes[0] ? 1 : 0, bytes.subarray(1));
    };
    own.onclose = () => {
      // A socket replaced by a newer listen() must not stop its successor.
      if (socket === own) stop();
      owners.filter((waiter) => waiter.own === own).forEach((waiter) => waiter.reject(new Error("not_listening")));
    };
    changed();
  }

  // Average the microphone down to 8 kHz; a box filter keeps speech clear enough.
  function resampler(rate) {
    const step = rate / RATE;
    let sum = 0;
    let count = 0;
    let due = step;
    return (input) => {
      const out = [];
      for (const value of input) {
        sum += value;
        count += 1;
        if (count >= due) {
          out.push(sum / count);
          due += step - count;
          sum = 0;
          count = 0;
        }
      }
      const pcm = new Int16Array(out.length);
      out.forEach((value, i) => (pcm[i] = Math.max(-1, Math.min(1, value)) * 32767));
      return pcm;
    };
  }

  function release(capture) {
    capture.stream?.getTracks().forEach((track) => track.stop());
    capture.source?.disconnect();
    capture.node?.disconnect();
    capture.sink?.disconnect();
  }

  const cancelled = () => Object.assign(new Error("cancelled"), { name: "AbortError" });

  // `attempt.parts` holds what is acquired so far, so a hand-back can release it at once.
  async function capture(own, audio, attempt) {
    const parts = attempt.parts;
    const check = () => {
      if (attempt.cancelled) throw cancelled(); // handed back while starting
      if (socket !== own) throw new Error("not_listening"); // stopped while starting
    };
    try {
      parts.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      check();
      await audio.audioWorklet.addModule("/assets/mic-capture.js");
      check();
      parts.source = audio.createMediaStreamSource(parts.stream);
      parts.node = new AudioWorkletNode(audio, "mic-capture");
      const convert = resampler(audio.sampleRate);
      parts.node.port.onmessage = ({ data }) => {
        if (own.readyState === WebSocket.OPEN) own.send(convert(data).buffer);
      };
      // A silent output keeps the capture node running in every browser.
      parts.sink = new GainNode(audio, { gain: 0 });
      parts.source.connect(parts.node).connect(parts.sink).connect(audio.destination);
      return parts;
    } catch (error) {
      release(parts); // never leave a microphone open after a failed start
      throw error;
    }
  }

  // The takeover starts on this live connection once the microphone runs: the server
  // makes it the owner and confirms with "takeover:on", or says another operator holds
  // the call. A connection that fails first never starts a takeover.
  function confirmOwner(own) {
    return new Promise((resolve, reject) => {
      const done = (settle) => (value) => {
        clearTimeout(timer);
        owners = owners.filter((item) => item !== waiter);
        settle(value);
      };
      const waiter = { own, resolve: done(resolve), reject: done(reject) };
      const timer = setTimeout(() => waiter.reject(new Error("not_listening")), OWNER_WAIT_MS);
      owners.push(waiter);
    });
  }

  // A socket still connecting sends the message once it opens. The returned function
  // withdraws a message still waiting and tells whether it was sent.
  function announce(text, own = socket) {
    if (own?.readyState === WebSocket.OPEN) {
      own.send(text);
      return () => true;
    }
    if (own?.readyState !== WebSocket.CONNECTING) return () => false;
    let sent = false;
    const send = () => {
      sent = true;
      own.send(text);
    };
    own.addEventListener("open", send, { once: true });
    return () => {
      own.removeEventListener("open", send);
      return sent;
    };
  }

  async function talk(on) {
    if (!on) {
      if (starting) {
        // Release a microphone granted meanwhile now, even while the module still loads.
        starting.cancelled = true;
        release(starting.parts);
        starting = null;
      }
      if (mic) {
        release(mic);
        mic = null;
      }
      announce("takeover:off"); // same channel as takeover:on, so it never overtakes it
      changed();
      return;
    }
    if (mic) return; // one microphone at a time
    if (starting) return starting.promise;
    if (!socket || !context) throw new Error("not_listening");
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("microphone_unavailable");
    const attempt = { promise: null, parts: {}, cancelled: false, withdraw: null };
    const own = socket;
    attempt.promise = capture(own, context, attempt)
      .then(async (parts) => {
        if (starting !== attempt) throw cancelled(); // handed back while it started
        const owned = confirmOwner(own);
        attempt.withdraw = announce("takeover:on", own); // only a running microphone asks to take over
        await owned;
        if (starting !== attempt) throw cancelled();
        mic = parts;
        changed();
      })
      .catch((error) => {
        release(attempt.parts); // no takeover or no microphone: nothing stays open
        // Not confirmed in time: never let the request start a takeover without a
        // microphone later. A hand-back has already sent its own "takeover:off".
        if (!attempt.cancelled && attempt.withdraw?.()) announce("takeover:off", own);
        throw error;
      })
      .finally(() => {
        if (starting === attempt) starting = null;
      });
    starting = attempt;
    return attempt.promise;
  }

  function stop() {
    const open = socket;
    socket = null;
    if (mic || starting) talk(false);
    open?.close();
    context?.close();
    context = null;
    if (open) changed();
  }

  return {
    listen,
    talk,
    stop,
    get key() {
      return socket ? new URL(socket.url).pathname.split("/").at(-2) : null;
    },
    get listening() {
      return !!socket;
    },
    get talking() {
      return !!mic;
    },
  };
})();
