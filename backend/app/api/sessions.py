"""セッション API。"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import db
from app.envelope import err, ok
from app.katago.protocol import KatagoError

router = APIRouter()


class StartRequest(BaseModel):
    problem_id: int


class MoveRequest(BaseModel):
    move: str


class AnalyzeRequest(BaseModel):
    base_index: int
    branch: list[str]


@router.post("/api/sessions")
def start_session(request: Request, body: StartRequest):
    try:
        return ok(request.app.state.service.start(body.problem_id))
    except KeyError:
        return JSONResponse(err("問題が見つかりません"), status_code=404)


@router.get("/api/sessions")
def list_sessions(request: Request) -> dict:
    """セッション履歴(新しい順)。過去の感想戦への導線に使う。"""
    return ok(db.list_sessions(request.app.state.conn))


@router.get("/api/sessions/{session_id}")
def get_session_state(request: Request, session_id: int):
    try:
        return ok(request.app.state.service.get_state(session_id))
    except KeyError:
        return JSONResponse(err("セッションが見つかりません"), status_code=404)


@router.post("/api/sessions/{session_id}/finish")
def finish_session(request: Request, session_id: int):
    try:
        return ok(request.app.state.service.finish(session_id))
    except KeyError:
        return JSONResponse(err("セッションが見つかりません"), status_code=404)


@router.post("/api/sessions/{session_id}/moves")
def play_move(request: Request, session_id: int, body: MoveRequest):
    try:
        return ok(request.app.state.service.play_move(session_id, body.move))
    except KeyError:
        return JSONResponse(err("セッションが見つかりません"), status_code=404)
    except ValueError as exc:
        return JSONResponse(err(str(exc)), status_code=400)
    except KatagoError:
        return JSONResponse(
            err("KataGo エンジンでエラーが発生しました。もう一度お試しください"),
            status_code=502)


@router.post("/api/sessions/{session_id}/analyze")
def analyze_variation(request: Request, session_id: int,
                      body: AnalyzeRequest):
    """検討モードの分岐局面を解析して候補手を返す(保存しない)。"""
    try:
        return ok(request.app.state.service.analyze_variation(
            session_id, body.base_index, body.branch))
    except KeyError:
        return JSONResponse(err("セッションが見つかりません"),
                            status_code=404)
    except ValueError as exc:
        return JSONResponse(err(str(exc)), status_code=400)
    except KatagoError:
        return JSONResponse(
            err("KataGo エンジンでエラーが発生しました。もう一度お試しください"),
            status_code=502)


@router.get("/api/sessions/{session_id}/review")
def review(request: Request, session_id: int):
    conn = request.app.state.conn
    session = db.get_session(conn, session_id)
    if session is None:
        return JSONResponse(err("セッションが見つかりません"), status_code=404)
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
