# Xtnsion MVP

This repo now has a FastAPI backend and a dedicated React + Vite + TypeScript frontend.

## Backend (FastAPI)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
. .venv/bin/activate

pip install -r requirements.txt

# Optional: restrict which frontends may call the API
export FRONTEND_ORIGINS=http://localhost:5173

# Required for OpenAI features
export OPENAI_API_KEY=sk-...

# Optional: tune model randomness
export LLM_NLU_TEMPERATURE=0.0
export LLM_RESPONSE_TEMPERATURE=0.65

uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

## Frontend (React + Vite + TypeScript)

```bash
cd frontend
npm install

# Tell Vite where the FastAPI backend lives
echo VITE_API_BASE_URL=http://localhost:8000 > .env.local

npm run dev
```

Run both servers during development (FastAPI on http://localhost:8000, Vite on http://localhost:5173). The frontend consumes the backend `/chat` and `/diag` endpoints. For production, run `npm run build` and serve `frontend/dist` via any static host or behind FastAPI with `StaticFiles`.
