# 🍑 Krishna's AI
**Data pipeline and intelligence dashboard: from raw CSV to answers.**

## ✨ Features
- 📥 **Data ingestion:** upload a CSV by clicking or drag and drop
- 🧹 **Automatic cleaning:** removes exact duplicate rows and skips unreadable rows
- 🗑️ **Column removal:** delete the columns you don't need
- 🩹 **Missing values:** fill chosen columns with median or mean (text becomes "Unknown")
- 📊 **Dashboard:** key numbers, bar chart and data completeness chart
- 🤖 **AI analytics:** ask in plain English; Claude writes the SQL (API key needed)
- 📋 **Pipeline monitor:** history of loads and cleaning steps
- 💾 **Export:** download the clean CSV

## 🛠️ Tech stack
- **Backend:** Python, FastAPI
- **Database:** DuckDB
- **Frontend:** HTML, CSS, JavaScript, Chart.js
- **AI:** Claude API

## 🔄 How it works
Upload ➜ Clean ➜ Analyse ➜ Ask AI ➜ Download

## 🚀 Run locally
**Mac or Linux:** `sh start.sh`

**Windows:** double-click `start.bat`

Then open http://127.0.0.1:8000

For AI questions, copy `.env.example` to `.env` and add your `ANTHROPIC_API_KEY`.

## 🔐 Security
- AI queries are limited to a single read-only SELECT
- Optional password with `APP_PASSWORD`
- Never commit your `.env` file

## ⚠️ Limitations
- Single-user demo: everyone shares one dataset
- CSV-style files only
- Filled values are estimates
- 
## API
- POST /api/upload: load a CSV
- GET /api/summary: counts, schema, preview, history
- GET /api/chart?group=&metric=: top 10 totals
- POST /api/ask: question to SQL to result

Single-user demo. Before putting it online, set APP_PASSWORD. All users share one dataset.

## 👤 Author
**Krishna Garg**
