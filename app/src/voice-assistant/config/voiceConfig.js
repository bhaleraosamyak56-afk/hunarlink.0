/**
 * Same-origin by default so local development and hosted deployments use the
 * voice API behind their configured reverse proxy. Override only with a
 * public API URL; never put provider API keys in VITE_ variables.
 */
const env = import.meta.env || {};
const browserWsUrl = typeof window !== 'undefined'
  ? `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/api/v1/voice/ws`
  : 'ws://localhost:8000/api/v1/voice/ws';
const browserApiUrl = typeof window !== 'undefined' ? `${window.location.origin}/api/v1/voice` : 'http://localhost:8000/api/v1/voice';

export const DEFAULT_VOICE_CONFIG = {
  wsUrl: env.VITE_HUNARLINK_VOICE_WS_URL || (typeof window !== 'undefined' && window.HUNARLINK_VOICE_WS_URL) || browserWsUrl,
  restBaseUrl: env.VITE_HUNARLINK_VOICE_API_BASE || (typeof window !== 'undefined' && window.HUNARLINK_VOICE_API_BASE) || browserApiUrl,
  targetSampleRate: 16000,
  chunkDurationMs: 80,
  binaryFraming: 'hlva_v1',
  ttsCodec: 'linear16',
  ttsSampleRate: 22050,
  reconnectMaxAttempts: 5,
  reconnectBaseDelayMs: 800,
  reconnectMaxDelayMs: 12000,
  bargeInRmsThreshold: 0.065,
  bargeInConsecutiveFrames: 3
};
