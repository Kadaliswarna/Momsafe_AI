# MomSafe AI – Maternal Healthcare Platform

MomSafe AI is a maternal-health support platform for pregnancy and postpartum care. It includes patient, doctor and admin workspaces; medical report analysis; multilingual AI Q&A; doctor appointment workflows; nutrition and exercise guidance; wearable-data ingestion; pregnancy tracking; symptom screening; and postpartum check-ins.

> **Clinical safety:** This is a prototype / decision-support application, not a medical device or a replacement for a clinician. Clinical rules and recommendations must be reviewed and validated by qualified maternal-health professionals before real-world use. Emergency symptoms require urgent in-person care; do not wait for an app response.

## Project layout

- `backend/` – FastAPI API, SQLAlchemy models, routers, AI and clinical-rule modules.
- `frontend/` – lightweight browser frontend source, styles and Vite configuration.
- `backend/.env.example` – safe environment-variable template.

The uploaded archive did not contain the original React source tree; the frontend in this working copy has therefore been reconstructed as a maintainable, dependency-light JavaScript frontend using the existing API routes. The existing backend modules have been preserved.

## 1. Backend setup (Windows PowerShell)

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` before running. Set a strong unique `JWT_SECRET`, a private `ADMIN_PASSWORD`, the database URL and (optionally) `GEMINI_API_KEY`. Never commit `.env` or share it in a ZIP.

For PostgreSQL, start the bundled database service from the project root:

```powershell
docker compose -f backend/docker-compose.yml up -d
```

Then run the API from the `backend` directory:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: `http://127.0.0.1:8000/docs`  
Health check: `http://127.0.0.1:8000/api/health`

## 2. Seed sample accounts (optional)

In a second terminal, from `backend` with the virtual environment active:

```powershell
python -m app.seed
```

This creates a demo admin and clearly labelled demo patient / doctor accounts. Demo credentials are defined in `app/seed.py`; change them before any public deployment. Do not use sample accounts or sample data for real patient records.

## 3. Frontend setup

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal (normally `http://localhost:5173`). In local development (`npm run dev`), the frontend falls back to `http://localhost:8000` if `VITE_API_BASE_URL` is not set.

### Deploying the frontend on Netlify

`netlify.toml` is configured at the project root with:
- **Base directory:** `frontend`
- **Build command:** `npm run build`
- **Publish directory:** `dist`
- **Node.js version:** `20` (also pinned in `frontend/.nvmrc`)
- **SPA fallback:** `/* -> /index.html (200)` in `netlify.toml` and `frontend/public/_redirects`

Set the following environment variable in Netlify (**Site configuration → Environment variables**):
- `VITE_API_BASE_URL` = your deployed FastAPI backend URL (e.g., `https://momsafe-api.example.com`, without a trailing slash)

On your deployed backend, include your Netlify site origin in `CORS_ORIGINS` (e.g., `https://your-site.netlify.app`) or set `CORS_ORIGIN_REGEX` (e.g., `https://.*\.netlify\.app`) for preview URLs.

### Deploying the frontend on Vercel

Both `frontend/vercel.json` (recommended when Vercel **Root Directory** is set to `frontend`) and root `vercel.json` are included with Vite build settings and SPA fallback rewrites (`/(.*) -> /index.html`).

Recommended Vercel Project Settings:
- **Framework Preset:** `Vite`
- **Root Directory:** `frontend`
- **Install Command:** `npm install`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`
- **Environment Variable:** `VITE_API_BASE_URL` = your deployed FastAPI backend URL (no trailing slash)

### Deploying the backend (FastAPI + PostgreSQL)

Vercel's static frontend deployment does not host the long-running FastAPI backend. Deploy `backend/` to Render (via `render.yaml`), Railway (`backend/Procfile`), or any Docker host (`backend/Dockerfile`) with a managed PostgreSQL database (`DATABASE_URL`). Set `ENVIRONMENT=production`, a unique `JWT_SECRET`, private `ADMIN_EMAIL` / `ADMIN_PASSWORD`, `GEMINI_API_KEY`, and `CORS_ORIGINS` (your Vercel domain) / `CORS_ORIGIN_REGEX` (`https://.*\.vercel\.app`).

## 4. AI configuration

Set `GEMINI_API_KEY` only in `backend/.env`. It must never be placed in frontend source code. Without a configured key, AI-dependent operations will return a clear service-unavailable response; non-AI API modules can still be explored.

## 5. Wearable integration

The API supports explicit consent, wearable connection records, secure companion-token/JWT ingestion, metric aggregation and a clearly labelled demo-sync endpoint. A real wearable connection still requires a native Android Health Connect or iOS HealthKit companion app (or a provider OAuth integration). The browser website alone cannot read all smartwatch data directly. Demo metrics must remain labelled as demo data and must not be represented as actual patient measurements.

## 6. Security checklist before deployment

- Use HTTPS and a production-grade secret manager.
- Replace default admin credentials and rotate any keys that may have been shared.
- Restrict CORS to the deployed frontend origin.
- Use a managed database with backups and access controls.
- Add malware scanning and private object storage for uploaded medical documents.
- Review retention, consent, audit logging and applicable privacy / health-data requirements.
- Obtain clinician validation for every clinical threshold, warning rule and health recommendation.
- Do not use real patient information in demo environments.

## Verification performed on this source package

- Frontend JavaScript syntax check: passed.
- Backend Python bytecode compilation: passed.
- Full runtime/API integration tests: not completed in this environment. Install `backend/requirements.txt`, configure a database and AI credentials, then run the backend tests with `pytest` from `backend`.
