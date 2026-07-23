"""統計 API。"""
from fastapi import APIRouter, Request

from app import db
from app.envelope import ok

router = APIRouter()


@router.get("/api/stats")
def stats(request: Request) -> dict:
    return ok(db.stats_by_theme(request.app.state.conn))


@router.get("/api/stats/timeseries")
def stats_timeseries(request: Request) -> dict:
    return ok(db.stats_timeseries(request.app.state.conn))
