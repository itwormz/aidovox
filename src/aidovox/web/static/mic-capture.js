"use strict";

// Collects microphone samples into ~40 ms batches for LiveAudio.
class MicCapture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.batch = new Float32Array(2048);
    this.size = 0;
  }

  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel) {
      for (const value of channel) {
        this.batch[this.size++] = value;
        if (this.size === this.batch.length) {
          this.port.postMessage(this.batch.slice());
          this.size = 0;
        }
      }
    }
    return true;
  }
}

registerProcessor("mic-capture", MicCapture);
