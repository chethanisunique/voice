# VoiceCloser 🎙

> AI voice sales bot — real spoken conversations with customers about your SaaS product.

**One service, one URL.** FastAPI backend + React frontend, Gemini LLM + TTS, Supabase or local SQLite.

---

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- Node 20+
- A Gemini API key (free tier works) — [get one here](https://aistudio.google.com/app/apikey)

### 1. Backend

```bash
cd backend
python -m venv venv
# Windows:
.\venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt

# Copy and fill in env vars
cp .env.example .env
# At minimum set: GEMINI_API_KEY

python main.py
# Backend runs on http://localhost:8000
# Swagger UI: http://localhost:8000/api/docs
```

### 2. Frontend (dev server with hot reload)

```bash
cd frontend
npm install
npm run dev
# Open http://localhost:5173
```

> In dev mode, Vite proxies `/api/*` to `http://localhost:8000`.

### 3. Run the smoke test

```bash
cd backend
# With server already running:
python test_smoke.py
```

---

## Environment Variables

All vars are defined in [`backend/.env.example`](backend/.env.example).

| Variable | Required | Default | Description |
|---|---|---|---|
| `GEMINI_API_KEY` | ✅ | — | Google AI Studio API key |
| `GEMINI_MODEL` | | `gemini-2.0-flash` | LLM model name |
| `GEMINI_TTS_MODEL` | | `gemini-2.5-flash-preview-tts` | TTS model name |
| `TTS_PROVIDER` | | `gemini` | `gemini` or `edge` |
| `SUPABASE_URL` | | — | Supabase project URL (omit for SQLite) |
| `SUPABASE_SERVICE_KEY` | | — | Supabase service role key |
| `SUPABASE_BUCKET` | | `recordings` | Storage bucket name |
| `LOCAL_DB_PATH` | | `voicecloser.db` | SQLite file path (dev only) |
| `LOCAL_RECORDINGS_DIR` | | `./recordings` | Recordings folder (dev only) |
| `N8N_WEBHOOK_URL` | | — | Optional n8n webhook after call ends |
| `HOST` | | `0.0.0.0` | Uvicorn bind host |
| `PORT` | | `8000` | Uvicorn bind port |
| `FRONTEND_DIST` | | `../frontend/dist` | Path to built frontend (relative to main.py) |
| `CORS_ORIGINS` | | `http://localhost:5173,...` | Comma-separated allowed origins |

---

## Production Build (single URL)

```bash
# Build frontend
cd frontend && npm run build

# Run backend (serves /frontend/dist as static files)
cd ../backend
FRONTEND_DIST=../frontend/dist python main.py
```

---

## Docker

```bash
# Build
docker build -t voicecloser .

# Run (minimum)
docker run -p 8000:8000 \
  -e GEMINI_API_KEY=your_key_here \
  voicecloser

# Run with Supabase
docker run -p 8000:8000 \
  -e GEMINI_API_KEY=your_key \
  -e SUPABASE_URL=https://xxx.supabase.co \
  -e SUPABASE_SERVICE_KEY=your_service_key \
  voicecloser
```

Open **http://localhost:8000** — the same URL serves both the API and the React app.

---

## Deploy to Render (free tier)

1. Push this repo to GitHub.
2. Go to [render.com](https://render.com) → **New Web Service** → Connect repo.
3. Set **Root Directory** to `.` (repo root).
4. Set **Build Command**:
   ```
   cd frontend && npm ci && npm run build && cd ../backend && pip install -r requirements.txt
   ```
5. Set **Start Command**:
   ```
   cd backend && FRONTEND_DIST=/opt/render/project/src/frontend/dist uvicorn main:app --host 0.0.0.0 --port $PORT
   ```
6. Add **Environment Variables** (at minimum `GEMINI_API_KEY`).
7. Deploy → your app is live at `https://your-service.onrender.com`.

## Deploy to Railway

1. Push repo to GitHub.
2. New Railway project → Deploy from GitHub.
3. Railway auto-detects the `Dockerfile` — it will use that.
4. Set env vars in the Railway dashboard.
5. Railway gives you a public URL automatically.

---

## Architecture

```
voicecloser/
├── backend/
│   ├── main.py              # FastAPI app, static file serving
│   ├── config.py            # All env vars via pydantic-settings
│   ├── product.py           # FlowDesk product definition (swap to change product)
│   ├── models.py            # Pydantic request/response models
│   ├── schema.sql           # Supabase SQL schema
│   ├── requirements.txt
│   ├── .env.example
│   ├── test_smoke.py        # Phase 1 smoke test
│   ├── routes/
│   │   └── calls.py         # All call endpoints
│   └── services/
│       ├── llm.py           # Gemini LLM (greeting, turn, summary)
│       ├── tts.py           # TTS abstraction (Gemini + edge-tts fallback)
│       └── storage.py       # Supabase or SQLite storage
└── frontend/
    └── src/
        ├── lib/api.ts        # Typed API client
        ├── hooks/
        │   ├── useCall.ts    # Full call state machine
        │   └── useRecorder.ts # Audio mixing + recording
        ├── components/
        │   ├── Navbar.tsx
        │   ├── VoiceOrb.tsx  # Animated canvas waveform
        │   ├── StatusBadge.tsx
        │   └── CallDrawer.tsx
        └── pages/
            ├── LiveCallPage.tsx
            └── HistoryPage.tsx
```

---

## Swapping the Product

Edit [`backend/product.py`](backend/product.py) — change `PRODUCT` dict with your:
- `name`, `tagline`, `description`
- `features[]` — key selling points
- `pricing[]` — plan names and prices  
- `objections{}` — common objections + good responses
- `demo_offer`, `trial_offer`

The sales agent (Aria) will automatically use the new product data. No other changes needed.

---

## Languages Supported

| Code | Language | TTS (Gemini) | TTS (edge) | Speech Recognition |
|---|---|---|---|---|
| `en` | English | Aoede | en-IN-NeerjaNeural | en-IN |
| `hi` | Hindi | Leda | hi-IN-SwaraNeural | hi-IN |
| `te` | Telugu | Puck | te-IN-ShrutiNeural | te-IN |

Add more by editing `GEMINI_VOICES` and `EDGE_VOICES` in `services/tts.py`.

---

## API Reference

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Health check |
| GET | `/api/product` | Product info |
| POST | `/api/calls/start` | Start a call, get greeting audio |
| POST | `/api/calls/{id}/turn` | Send customer speech, get bot reply |
| POST | `/api/calls/{id}/end` | Upload recording, get AI summary |
| GET | `/api/calls` | List all calls |
| GET | `/api/calls/{id}` | Full call detail + transcript |
| GET | `/api/recordings/{filename}` | Serve local recording file |

Interactive docs: **http://localhost:8000/api/docs**
