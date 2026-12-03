/**
 * Real-time browser audio capture, resampling, PCM Int16 encoding, and HLVA binary framing.
 *
 * Matches backend `audio_capture_protocol.py`:
 *   16-byte little-endian header ("HLVA", version=1, codec=1(pcm_s16le), flags=0, seq, sample_rate)
 *   followed by mono signed 16-bit little-endian PCM payload.
 */

export const HLVA_MAGIC = [0x48, 0x4c, 0x56, 0x41]; // "HLVA"
export const HLVA_HEADER_SIZE = 16;
export const HLVA_VERSION = 1;
export const HLVA_CODEC_PCM_S16LE = 1;

/**
 * Linearly resample mono Float32 samples from `srcRate` (e.g. 48000 Hz) to `dstRate` (16000 Hz).
 */
export function resampleFloat32(samples, srcRate, dstRate) {
  if (!samples || samples.length === 0) {
    return new Float32Array(0);
  }
  if (srcRate === dstRate) {
    return samples instanceof Float32Array ? samples : new Float32Array(samples);
  }
  const ratio = srcRate / dstRate;
  const outLength = Math.max(1, Math.round(samples.length / ratio));
  const out = new Float32Array(outLength);

  if (samples.length === 1) {
    out.fill(samples[0]);
    return out;
  }

  const step = (samples.length - 1) / Math.max(1, outLength - 1);
  for (let i = 0; i < outLength; i++) {
    const pos = i * step;
    const i0 = Math.floor(pos);
    const i1 = Math.min(i0 + 1, samples.length - 1);
    const frac = pos - i0;
    out[i] = samples[i0] * (1 - frac) + samples[i1] * frac;
  }
  return out;
}

/**
 * Convert Float32 [-1.0, 1.0] samples to signed 16-bit little-endian PCM bytes (`Uint8Array`).
 */
export function float32ToPcm16Bytes(floatSamples) {
  const buffer = new ArrayBuffer(floatSamples.length * 2);
  const view = new DataView(buffer);
  for (let i = 0; i < floatSamples.length; i++) {
    const clamped = Math.max(-1, Math.min(1, floatSamples[i]));
    const int16 = clamped < 0 ? Math.round(clamped * 0x8000) : Math.round(clamped * 0x7fff);
    view.setInt16(i * 2, int16, true);
  }
  return new Uint8Array(buffer);
}

/**
 * Compute normalized RMS amplitude [0.0, 1.0] for Float32 audio frames.
 */
export function computeFloat32Rms(samples) {
  if (!samples || samples.length === 0) return 0;
  let sumSq = 0;
  for (let i = 0; i < samples.length; i++) {
    const v = samples[i];
    sumSq += v * v;
  }
  return Math.sqrt(sumSq / samples.length);
}

/**
 * Pack PCM16 bytes with the 16-byte `hlva_v1` header into an `ArrayBuffer`.
 */
export function packHlvaBinaryFrame(pcmBytes, { seq = 0, sampleRate = 16000, flags = 0 } = {}) {
  const payload = pcmBytes instanceof Uint8Array ? pcmBytes : new Uint8Array(pcmBytes);
  const frame = new ArrayBuffer(HLVA_HEADER_SIZE + payload.byteLength);
  const view = new DataView(frame);

  for (let i = 0; i < 4; i++) {
    view.setUint8(i, HLVA_MAGIC[i]);
  }
  view.setUint8(4, HLVA_VERSION);
  view.setUint8(5, HLVA_CODEC_PCM_S16LE);
  view.setUint16(6, flags & 0xffff, true);
  view.setUint32(8, seq >>> 0, true);
  view.setUint32(12, sampleRate >>> 0, true);

  new Uint8Array(frame, HLVA_HEADER_SIZE).set(payload);
  return frame;
}

/**
 * Decode base64 audio string into an `ArrayBuffer`.
 */
export function base64ToArrayBuffer(b64) {
  if (typeof atob === "function") {
    const binary = atob(b64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    return bytes.buffer;
  }
  return Uint8Array.from(Buffer.from(b64, "base64")).buffer;
}

/**
 * Stitch an incoming raw PCM16 chunk with any dangling odd trailing byte from the prior chunk.
 */
export function alignPcm16Chunk(rawBuffer, pendingByte = null) {
  let incoming = rawBuffer instanceof Uint8Array ? rawBuffer : new Uint8Array(rawBuffer || 0);
  if (pendingByte !== null && pendingByte !== undefined) {
    const combined = new Uint8Array(1 + incoming.length);
    combined[0] = pendingByte & 0xff;
    combined.set(incoming, 1);
    incoming = combined;
  }
  let nextPendingByte = null;
  if (incoming.length % 2 === 1) {
    nextPendingByte = incoming[incoming.length - 1];
    incoming = incoming.subarray(0, incoming.length - 1);
  }
  return { alignedBytes: incoming, nextPendingByte };
}

/**
 * Decode even-length little-endian signed Int16 PCM bytes into Float32 [-1.0, 1.0) samples.
 */
export function pcm16BytesToFloat32(alignedBytes) {
  const samples = Math.floor((alignedBytes?.length || 0) / 2);
  const floatOut = new Float32Array(samples);
  if (samples === 0) return floatOut;
  const view = new DataView(alignedBytes.buffer, alignedBytes.byteOffset, samples * 2);
  for (let i = 0; i < samples; i++) {
    floatOut[i] = view.getInt16(i * 2, true) / 32768.0;
  }
  return floatOut;
}
