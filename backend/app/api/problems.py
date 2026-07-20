"""問題 API。"""
import json
import random
import threading

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import db
from app.envelope import err, ok
from app.problems.generator import generate_problems
from app.sgf.fetcher import fetch_and_store

router = APIRouter()

OGS_BASE_URL = "https://online-go.com"


def _public_problem(row: dict) -> dict:
    slim = {k: v for k, v in row.items()
            if k not in ("analysis_json", "source_meta")}
    slim["analysis"] = json.loads(row["analysis_json"])
    slim["source"] = json.loads(row["source_meta"])
    return slim


@router.get("/api/problems")
def list_problems(request: Request, theme: str | None = None,
                  region: str | None = None, band: str | None = None,
                  limit: int = 24, offset: int = 0) -> dict:
    conn = request.app.state.conn
    limit = max(1, min(limit, 100))
    rows = db.list_problems(conn, theme=theme, region=region, band=band,
                            limit=limit, offset=max(offset, 0))
    total = db.count_problems(conn, theme=theme, region=region, band=band)
    return ok({"items": [_public_problem(r) for r in rows],
               "total": total, "limit": limit, "offset": offset})


@router.get("/api/problems/generate/status")
def generate_status(request: Request) -> dict:
    return ok(dict(request.app.state.generation))


@router.get("/api/problems/random")
def random_problem(request: Request, exclude: int | None = None):
    """ランダム出題(連続モード用)。exclude は直前の問題の除外に使う。"""
    rows = db.list_problems(request.app.state.conn)
    if not rows:
        return JSONResponse(err("問題がありません"), status_code=404)
    pool = [r for r in rows if r["id"] != exclude] or rows
    return ok(_public_problem(random.choice(pool)))


@router.get("/api/problems/{problem_id}")
def get_problem(request: Request, problem_id: int):
    row = db.get_problem(request.app.state.conn, problem_id)
    if row is None:
        return JSONResponse(err("問題が見つかりません"), status_code=404)
    return ok(_public_problem(row))


class GenerateRequest(BaseModel):
    fetch_limit: int = Field(default=20, ge=1, le=200)
    max_problems: int = Field(default=10, ge=1, le=100)


def _run_generation(state, req: GenerateRequest) -> None:
    try:
        with httpx.Client(base_url=OGS_BASE_URL, timeout=30.0) as client:
            fetch_and_store(state.conn, client, limit=req.fetch_limit)
        stored = generate_problems(state.conn, state.engine,
                                   max_problems=req.max_problems)
        state.generation.update(running=False, stored=stored, error=None)
    except Exception as exc:  # バッチはどんな失敗でも状態に記録して終了
        state.generation.update(running=False, stored=None, error=str(exc))


@router.post("/api/problems/generate")
def trigger_generate(request: Request, body: GenerateRequest):
    state = request.app.state
    if state.generation["running"]:
        return JSONResponse(err("問題生成は既に実行中です"),
                            status_code=409)
    state.generation.update(running=True, stored=None, error=None)
    thread = threading.Thread(target=_run_generation, args=(state, body),
                              daemon=True)
    thread.start()
    return ok({"status": "started"})
