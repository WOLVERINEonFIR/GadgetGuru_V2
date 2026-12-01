# GadgetGuru V2

AI-powered phone recommendation engine. Enter a budget and intent to receive a specification-based phone shortlist, with Gemini ranking when available.

## Stack

- **Backend:** FastAPI + PostgreSQL (Supabase) + pgvector-ready
- **Frontend:** React + Vite + Tailwind
- **LLM:** Google Gemini 3.5 Flash-Lite (intent-aware ranking)
- **Data:** Phone specifications and listed prices stored in the application database

## How it works

1. User picks intent (gaming / camera / battery / balanced / media / design), price range, optional free text
2. SQL pre-filters phones by price range
3. Python heuristic scorer ranks the shortlist by intent
4. Shortlisted phones become compact specification cards
5. Gemini can rank the shortlist and return concise reasons

## Architecture

\\\
User → React → POST /recommend
                    ↓
              SQL price and brand filter
                    ↓
              Heuristic scorer (intent-weighted)
                    ↓
              Shortlist → render_llm_card() (pruned)
                    ↓
              Gemini ranking → JSON
                    ↓
              React renders cards with reasons
\\\

## Local setup

### Backend

\\\ash
cd backend
python -m venv .venv
.venv\\Scripts\\activate    # Windows
pip install -r requirements.txt
cp ../.env.example .env    # fill in DATABASE_URL + GEMINI_API_KEY
python -m uvicorn main:app --reload --port 8000
\\\

### Frontend

\\\ash
cd gadgetguru-frontend
npm install
npm run dev
\\\

Frontend at http://localhost:5173, backend at http://localhost:8000.
API docs at http://localhost:8000/docs.

## Design tradeoffs

- **JSONB over full normalization:** phone specs are read-whole, write-once. 22 normalized tables would mean 22 joins for a detail page. JSONB + promoted filter columns (generated) gives the best of both.
- **Heuristic shortlist before LLM:** the Python scorer narrows candidates before compact specification cards are sent to Gemini.
- **Intent-aware weights, not one global score:** "camera phone" and "gaming phone" should not produce the same ranking. The scorer weights 5 sub-scores differently per intent.
- **pgvector is wired but unused:** pros/cons embeddings are Phase 2. The schema and pipeline hooks are in place.

## Roadmap

- [x] Postgres schema, ingest 600 phones
- [x] FastAPI /recommend endpoint
- [x] Gemini intent-aware ranking
- [x] Stretch-phone suggestions (+5% budget)
- [ ] Pros/cons scraper + pgvector semantic rerank (Phase 2)
- [ ] Search / catalog page
- [ ] Compare page (3 phones side-by-side)
- [ ] Analytics dashboard (Recharts)
