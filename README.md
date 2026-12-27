# Krishna's AI
Upload CSV files, check data quality, chart the data and ask questions in plain English.

Stack: FastAPI, DuckDB, Chart.js, Claude API.

## Run
    python3 -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env             # Windows: copy .env.example .env  (then add your API key)
    uvicorn main:app
Open http://127.0.0.1:8000

## API
- POST /api/upload: load a CSV
- GET /api/summary: counts, schema, preview, history
- GET /api/chart?group=&metric=: top 10 totals
- POST /api/ask: question to SQL to result

Single-user demo. Before putting it online, set APP_PASSWORD. All users share one dataset.
