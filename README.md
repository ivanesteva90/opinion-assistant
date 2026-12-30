# PointWise - Opinion Assistant (React + FastAPI)

Web app for generating and analyzing medical-legal text with:
- VA DBQ opinion generation
- AI humanizer
- AI detector (score, sentence by sentence, "inconclusive" under 80 words)

## Stack

- Frontend: React + Vite + TypeScript + Tailwind
- Backend: FastAPI (Python)
- Auth: token sessions (SQLite)

## Project Structure

- `src/`: React frontend
- `backend/`: FastAPI backend
  - `main.py`: API entrypoint
  - `auth.py`: auth, sessions, bootstrap admin user
  - `logic.py`: legal-standard routing for DBQ
  - `detection/`: AI detector (style signals, writing patterns, optional local language model); `detector.py` is its entry point
  - `core/`: humanizer (diagnose, rewrite by blocks, verify) and its fact checks
  - `config/prompts.py`: every humanizer prompt and preset, editable
- `eval/`: datasets, training and evaluation. Results in `eval/report.md`

## Environment Variables

Backend:
- `OPENAI_API_KEY` (required)
- `CORS_ORIGINS` (optional, comma-separated; default `*`)
- `DEFAULT_ADMIN_USERNAME` (optional, default `ivanesteva90`)
- `DEFAULT_ADMIN_PASSWORD` (no default: the user is created only if it is set)
- `DEFAULT_ADMIN_EMAIL` (optional)
- `DEFAULT_ADMIN_PLAN` (optional, default `pro`)
- `SEED_USER_GISELLE_PASSWORD` (no default: the user is created only if it is set)
- `SEED_USER_LAURA_PASSWORD` (no default: the user is created only if it is set)
- `SEED_USER_GENERIC_PASSWORD` (no default: the user is created only if it is set)
- `ALLOW_REGISTRATION` (optional; set `1` to let anyone create an account through `/api/auth/register`, closed by default)
- `AUTH_DB_PATH` (optional, default `backend/auth.db`)
- `DETECTOR_LM` (optional, default `1`; set `0` to run the detector without the local language model)
- `DETECTOR_MODEL_DIR` (optional, default `backend/models/smollm-135m`)
- `DETECTOR_LM_THREADS` (optional, default `2`)
- `HUMANIZER_MODEL` (optional, default `gpt-6.2-sol`; `gpt-6.3-astra` rewrites further and costs about 4 times more)
- `HUMANIZER_CHECK_MODEL` (optional, default `gpt-4.1-mini`)

Frontend:
- `VITE_API_BASE_URL` (optional, default `http://localhost:8000`)

## Local Run

1. Install frontend deps:
```bash
npm install
```

2. Install backend deps:
```bash
pip install -r backend/requirements.txt
python -m backend.detection.fetch_model   # 136 MB, optional: small gain
```

3. Start both services with one command:
```bash
npm run local:start
```

4. Open:
`http://127.0.0.1:5173`

5. Stop local services:
```bash
npm run local:stop
```

Manual mode (two terminals) is still available:
- Backend: `python3 -m uvicorn backend.main:app --reload --port 8000`
- Frontend: `npm run dev`

## Live Deployment (recommended)

- Frontend: Vercel/Netlify (build: `npm run build`, output: `dist`)
- Backend: Render/Railway (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`)
- Set `VITE_API_BASE_URL` to your backend URL.
- The language model needs about 1 GB of RAM. On a 512 MB plan skip `fetch_model`: the detector works without it (about 100 MB) and loses little accuracy.

## Notes

- The app now uses backend auth. The old hardcoded frontend credentials were removed.
- On startup, the backend creates the baseline users (admin, `giselle`, `laura`, `user`) whose password variable is set.
- API endpoints `/generate`, `/api/humanize`, and `/api/detect` require `Authorization: Bearer <token>`.
- `/api/humanize` streams one JSON object per line; `?stream=false` returns a single answer.

## Evaluation

```bash
venv/bin/python eval/test_api.py               # API and edge cases, no OpenAI calls
venv/bin/python eval/run_eval.py               # detector on eval/golden
venv/bin/python eval/run_eval.py --holdout     # detector on eval/holdout
venv/bin/python eval/train.py                  # retrain weights from eval/train
venv/bin/python eval/check_meaning_eval.py     # planted medical errors (uses OpenAI)
venv/bin/python eval/run_humanizer_eval.py     # humanizer on eval/golden (uses OpenAI)
venv/bin/python eval/generate_pending.py -h    # write the golden texts listed in ai_pending.jsonl
```

`eval/baseline/` holds the previous detector and humanizer, for comparison only.
