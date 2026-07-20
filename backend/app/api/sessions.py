"""セッション API。"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import db
from app.envelope import err, ok

router = APIRouter()


class StartRequest(BaseModel):
    problem_id: int


class MoveRequest(BaseModel):
    move: str


@router.post("/api/sessions")
def start_session(request: Request, body: StartRequest):
    try:
        return ok(request.app.state.service.start(body.problem_id))
    except KeyError:
        return JSONResponse(err("problem not found"), status_code=404)


@router.post("/api/sessions/{session_id}/moves")
def play_move(request: Request, session_id: int, body: MoveRequest):
    try:
        return ok(request.app.state.service.play_move(session_id, body.move))
    except KeyError:
        return JSONResponse(err("session not found"), status_code=404)
    except ValueError as exc:
        return JSONResponse(err(str(exc)), status_code=400)


@router.get("/api/sessions/{session_id}/review")
def review(request: Request, session_id: int):
    conn = request.app.state.conn
    session = db.get_session(conn, session_id)
    if session is None:
        return JSONResponse(err("session not found"), status_code=404)
    problem = db.get_problem(conn, session["problem_id"])
    moves = []
    for row in db.list_session_moves(conn, session_id):
        move = {k: v for k, v in row.items() if k != "analysis_json"}
        move["analysis"] = json.loads(row["analysis_json"])
        moves.append(move)
    problem_public = {k: v for k, v in problem.items()
                      if k not in ("analysis_json", "source_meta")}
    problem_public["analysis"] = json.loads(problem["analysis_json"])
    return ok({"session": session, "problem": problem_public, "moves": moves})
