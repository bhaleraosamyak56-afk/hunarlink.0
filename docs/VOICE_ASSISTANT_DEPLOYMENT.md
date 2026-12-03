# HunarSathi voice in the HunarLink backend

The real-time voice gateway is integrated into HunarLink's existing FastAPI application. Its REST and WebSocket routes live under `/api/v1/voice`; they use the same backend process and port as marketplace APIs. The React voice widget is in `app/src/voice-assistant`.

## Local development

1. Install/update backend dependencies from the HunarLink `backend` folder:

   ```powershell
   python -m pip install -r requirements.txt
   ```

2. Put provider secrets in `backend/.env` only (never in `app/.env.local` or any `VITE_*` variable):

   ```env
   SARVAM_API_KEY=your_sarvam_key
   GEMINI_API_KEY=your_gemini_key
   ENABLE_REGIONAL_TTS_FALLBACK=true
   ```

   Optional local regional model files belong under `backend/models/tts/`. The Dogri MMS model has its own license and attribution requirements; deploy it only within the scope of your permission.

3. Start the single HunarLink backend from `backend`:

   ```powershell
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
   ```

   Use your selected available port. Both marketplace and voice routes are served by this process. Check `/api/v1/voice/health` and `/api/v1/voice/languages` on that host.

4. In another terminal start the React site from `app`:

   ```powershell
   npm run dev
   ```

   If the backend is on 8001, set `VITE_API_PROXY_TARGET=http://127.0.0.1:8001` in `app/.env.local` and restart Vite. The voice REST and WebSocket endpoints are proxied through this same backend target; the browser never calls localhost as a separate backend.

## Production

Deploy HunarLink's single FastAPI backend on a persistent service and place the React site behind a same-origin reverse proxy, or configure the public voice REST and WSS URLs at frontend build time. If using a same-origin proxy, forward `/api/v1/voice/ws` with WebSocket Upgrade headers as well as the normal `/api` HTTP routes. Add the production site origin to backend CORS settings. Store Sarvam/Gemini secrets only in the backend secret manager or server-side environment.

## Latency expectations

Zero latency cannot be guaranteed: microphone capture, speech recognition, network transport, LLM generation, and TTS each take time. This client streams audio and the backend warms models in the background, but performance depends on provider response time, host region and available CPU. Keep the service warm, place it near the audience, and measure end-to-end first-audio latency before the demo.
