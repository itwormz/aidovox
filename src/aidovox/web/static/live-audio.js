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
    socket = new WebSocket(`${scheme}://${location.host}/api/calls/runtime/${encodeURIComponent(key)}/live`);
    socket.binaryType = "arraybuffer";
    socket.onmessage = ({ data }) => {
      if (!(data instanceof ArrayBuffer) || data.byteLength < 3) return;
      const bytes = new Uint8Array(data);
      play(bytes[0] ? 1 : 0, bytes.subarray(1));
    };
    socket.onclose = () => {
      if (socket) stop();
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

  async function talk(on) {
    if (!on) {
      if (mic) {
        mic.stream.getTracks().forEach((track) => track.stop());
        mic.source.disconnect();
        mic.node.disconnect();
        mic = null;
      }
      changed();
      return;
    }
    if (!socket || !context) throw new Error("not_listening");
    if (!navigator.mediaDevices?.getUserMedia) throw new Error("microphone_unavailable");
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    await context.audioWorklet.addModule("/assets/mic-capture.js");
    const source = context.createMediaStreamSource(stream);
    const node = new AudioWorkletNode(context, "mic-capture");
    const convert = resampler(context.sampleRate);
    node.port.onmessage = ({ data }) => {
      if (socket?.readyState === WebSocket.OPEN) socket.send(convert(data).buffer);
    };
    // A silent output keeps the capture node running in every browser.
    const sink = new GainNode(context, { gain: 0 });
    source.connect(node).connect(sink).connect(context.destination);
    mic = { stream, source, node };
    changed();
  }

  function stop() {
    const open = socket;
    socket = null;
    if (mic) talk(false);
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
