#!/bin/sh
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt || exit 1
(sleep 4; open http://127.0.0.1:8000 2>/dev/null || xdg-open http://127.0.0.1:8000) &
uvicorn main:app
