/* Same-origin AudioWorklet module. Kept as a static public asset so browsers
   and restrictive local CSPs do not have to import a blob: worklet module. */
class HunarLinkCaptureProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const opts = (options && options.processorOptions) || {};
    this.targetSampleRate = opts.targetSampleRate || 16000;
    this.chunkSamples = Math.max(320, Math.round((this.targetSampleRate * (opts.chunkDurationMs || 80)) / 1000));
    this.ring = [];
  }

  resample(input, srcRate, dstRate) {
    if (srcRate === dstRate) return input;
    const outLen = Math.max(1, Math.round((input.length * dstRate) / srcRate));
    const out = new Float32Array(outLen);
    if (input.length === 1) {
      out.fill(input[0]);
      return out;
    }
    const step = (input.length - 1) / Math.max(1, outLen - 1);
    for (let i = 0; i < outLen; i++) {
      const pos = i * step;
      const i0 = Math.floor(pos);
      const i1 = Math.min(i0 + 1, input.length - 1);
      const frac = pos - i0;
      out[i] = input[i0] * (1 - frac) + input[i1] * frac;
    }
    return out;
  }

  process(inputs) {
    const input = inputs && inputs[0] && inputs[0][0];
    if (!input || input.length === 0) return true;

    const resampled = this.resample(input, sampleRate, this.targetSampleRate);
    for (let i = 0; i < resampled.length; i++) this.ring.push(resampled[i]);

    while (this.ring.length >= this.chunkSamples) {
      const slice = new Float32Array(this.ring.splice(0, this.chunkSamples));
      let sumSq = 0;
      const pcm = new ArrayBuffer(slice.length * 2);
      const view = new DataView(pcm);
      for (let j = 0; j < slice.length; j++) {
        const s = Math.max(-1, Math.min(1, slice[j]));
        sumSq += s * s;
        view.setInt16(j * 2, s < 0 ? Math.round(s * 0x8000) : Math.round(s * 0x7fff), true);
      }
      this.port.postMessage({ pcmBuffer: pcm, rms: Math.sqrt(sumSq / slice.length) }, [pcm]);
    }
    return true;
  }
}

registerProcessor('hunarlink-capture-processor', HunarLinkCaptureProcessor);
