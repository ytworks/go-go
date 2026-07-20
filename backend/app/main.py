import os
import shlex
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import db
from app.api import problems, sessions, stats
from app.envelope import ok
from app.katago.engine import KatagoEngine
from app.problems.seed import import_problems
from app.sessions.service import PracticeService

DEFAULT_KATAGO_CMD = ("katago analysis -config /app/katago/analysis.cfg"
                      " -model /app/katago/model.bin.gz")


@asynccontextmanager
async def lifespan(app: FastAPI):
    db_path = os.environ.get("DB_PATH", "./data/gogo.db")
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    conn = db.get_conn(db_path)
    # 初回起動時: 同梱の問題データセットを取り込む(既にデータがあれば no-op)
    import_problems(conn, os.environ.get(
        "SEED_PATH", "/app/data/problems_seed.json.gz"))
    engine = KatagoEngine.from_command(
        shlex.split(os.environ.get("KATAGO_CMD", DEFAULT_KATAGO_CMD)))
    visits = int(os.environ.get("KATAGO_VISITS", "50"))
    app.state.conn = conn
    app.state.engine = engine
    app.state.service = PracticeService(conn, engine, visits=visits)
    app.state.generation = {"running": False, "stored": None, "error": None}
    yield
    engine.close()
    conn.close()


app = FastAPI(title="go-go", lifespan=lifespan)
app.include_router(problems.router)
app.include_router(sessions.router)
app.include_router(stats.router)


@app.get("/api/health")
def health() -> dict:
    return ok({"status": "ok"})
