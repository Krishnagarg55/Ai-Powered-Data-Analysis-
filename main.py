"""Krishna's AI: CSV ingestion, analytics and AI query API."""
import base64, json, os, secrets, shutil, tempfile, threading, time
from pathlib import Path
import duckdb
from starlette.background import BackgroundTask
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

load_dotenv()
ROOT = Path(__file__).parent
DB = str(ROOT / "warehouse.duckdb")
LOCK = threading.Lock()
app = FastAPI(title="Krishna's AI")

@app.middleware("http")
async def require_password(request, call_next):
    """If APP_PASSWORD is set, ask for it (any username)."""
    password = os.getenv("APP_PASSWORD")
    if password:
        try:
            given = base64.b64decode(request.headers["authorization"][6:]).decode().split(":", 1)[1]
        except Exception:
            given = ""
        if not secrets.compare_digest(given.encode(), password.encode()):
            return Response(status_code=401, headers={"WWW-Authenticate": "Basic"})
    return await call_next(request)

with duckdb.connect(DB) as c:
    c.execute("CREATE TABLE IF NOT EXISTS logs(file VARCHAR, time TIMESTAMP, read_rows BIGINT, rows BIGINT, seconds DOUBLE, status VARCHAR, note VARCHAR)")

def query(sql, params=None):
    """Read-only query with no access to other files or the network."""
    with LOCK, duckdb.connect(DB, read_only=True, config={"enable_external_access": False}) as c:
        cur = c.execute(sql, params)
        return [d[0] for d in cur.description], cur.fetchall()

def columns():
    return query("SELECT column_name, data_type FROM information_schema.columns WHERE table_name='data' ORDER BY ordinal_position")[1]

def quote(name):
    return '"' + name.replace('"', '""') + '"'

@app.get("/")
def home():
    return FileResponse(ROOT / "static" / "index.html")

@app.post("/api/upload")
def upload(file: UploadFile = File(...)):
    start = time.time()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
        shutil.copyfileobj(file.file, tmp, 1 << 20)
    error, read, kept = None, 0, 0
    try:
        with LOCK, duckdb.connect(DB) as c:
            try:
                c.execute("CREATE TEMP TABLE raw AS SELECT * FROM read_csv(?, header=true, null_padding=true, ignore_errors=true, parallel=false, nullstr=['', 'NULL', 'null', 'NA', 'N/A', 'n/a', 'NaN', 'nan', '?', '-'])", [tmp.name])
                read = c.execute("SELECT count(*) FROM raw").fetchone()[0]
                c.execute("CREATE OR REPLACE TABLE data AS SELECT DISTINCT * FROM raw")
                kept = c.execute("SELECT count(*) FROM data").fetchone()[0]
            except duckdb.Error as e:
                error = str(e).split("\n")[0]
            c.execute("INSERT INTO logs VALUES (?, now(), ?, ?, ?, ?, ?)", [file.filename, read, kept, round(time.time() - start, 2),
                      "Failed" if error else "Success", error or f"{read - kept} duplicate rows removed"])
    finally:
        os.unlink(tmp.name)
    if error:
        raise HTTPException(400, error)
    return {"rows": kept}

@app.get("/api/summary")
def summary():
    cols = columns()
    _, logs = query("SELECT file, strftime(time, '%d %b %H:%M'), read_rows, rows, seconds, status, note FROM logs ORDER BY time DESC LIMIT 50")
    schema, preview, total = [], [], 0
    if cols:
        counts = query("SELECT count(*), " + ",".join(f"count({quote(n)})" for n, _ in cols) + " FROM data")[1][0]
        total = counts[0]
        schema = [{"name": n, "type": t, "missing": total - counts[i + 1]} for i, (n, t) in enumerate(cols)]
        preview = query("SELECT * FROM data LIMIT 8")[1]
    return {"rows": total, "schema": schema, "preview": preview, "logs": logs}

class Cleaning(BaseModel):
    drop: list[str] = []
    fill: list[str] = []
    method: str = "median"

@app.post("/api/clean")
def clean(job: Cleaning):
    """Drop columns, or fill gaps in chosen columns (numbers: median or mean, text: 'Unknown')."""
    keep = [(n, t) for n, t in columns() if n not in job.drop]
    if not keep:
        raise HTTPException(400, "Keep at least one column")
    func = "avg" if job.method == "mean" else "median"
    start = time.time()
    with LOCK, duckdb.connect(DB) as c:
        exprs = []
        for name, kind in keep:
            col = quote(name)
            number = kind in ("BIGINT", "DOUBLE")
            value = col
            if kind == "VARCHAR":
                good, total = c.execute(f"SELECT count(TRY_CAST({col} AS DOUBLE)), count({col}) FROM data").fetchone()
                if total and good / total >= 0.9:  # mostly numbers: the rest are invalid
                    number, value = True, f"TRY_CAST({col} AS DOUBLE)"
            expr = value
            if name not in job.fill:
                expr = col
            elif number:
                fill = c.execute(f"SELECT {func}({value}) FROM data").fetchone()[0]
                if fill is not None:
                    fill = round(fill) if kind == "BIGINT" else float(fill)
                    expr = f"coalesce({value}, {fill})"
            elif kind == "VARCHAR":
                expr = f"coalesce({col}, 'Unknown')"
            exprs.append(f"{expr} AS {col}")
        c.execute(f"CREATE OR REPLACE TABLE data AS SELECT {', '.join(exprs)} FROM data")
        rows = c.execute("SELECT count(*) FROM data").fetchone()[0]
        c.execute("INSERT INTO logs VALUES ('Cleaning', now(), ?, ?, ?, 'Success', ?)",
                  [rows, rows, round(time.time() - start, 2), f"{len(job.drop)} columns removed" if job.drop else f"Filled with {func}: {', '.join(job.fill)}"])
    return {"rows": rows}

@app.get("/api/download")
def download():
    if not columns():
        raise HTTPException(400, "Upload a CSV file first")
    fd, path = tempfile.mkstemp(suffix=".csv")
    os.close(fd)
    with LOCK, duckdb.connect(DB) as c:
        c.execute("COPY data TO '" + path.replace("'", "''") + "' (FORMAT CSV, HEADER)")
    return FileResponse(path, filename="clean_data.csv", media_type="text/csv", background=BackgroundTask(os.unlink, path))

@app.get("/api/chart")
def chart(group: str, metric: str = ""):
    names = [n for n, _ in columns()]
    if group not in names or (metric and metric not in names):
        raise HTTPException(400, "Unknown column")
    value = f"sum(TRY_CAST({quote(metric)} AS DOUBLE))" if metric else "count(*)"
    return query(f"SELECT CAST({quote(group)} AS VARCHAR), {value} FROM data GROUP BY 1 ORDER BY 2 DESC NULLS LAST LIMIT 10")[1]

class Question(BaseModel):
    question: str

@app.post("/api/ask")
def ask(q: Question):
    cols = columns()
    if not cols:
        raise HTTPException(400, "Upload a CSV file first")
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise HTTPException(400, "Add ANTHROPIC_API_KEY to the .env file to use the AI agent")
    try:
        from anthropic import Anthropic
        msg = Anthropic().messages.create(
            model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-6"), max_tokens=2000,
            system="Write one DuckDB SELECT query for table data. Reply with SQL only, no markdown.",
            messages=[{"role": "user", "content": f"Columns: {json.dumps(cols)}\nQuestion: {q.question}"}])
        sql = "".join(b.text for b in msg.content if b.type == "text").strip().strip("`").removeprefix("sql").strip()
        statements = duckdb.extract_statements(sql)
        if len(statements) != 1 or statements[0].type != duckdb.StatementType.SELECT:
            raise ValueError("Only a single SELECT query is allowed")
        names, rows = query(f"SELECT * FROM ({sql.rstrip(';')}\n) LIMIT 100")
    except Exception as e:
        raise HTTPException(400, f"Could not answer: {e}")
    return {"sql": sql, "columns": names, "rows": rows}
