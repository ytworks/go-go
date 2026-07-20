"""連続攻防セッションの進行管理。"""
import json
import sqlite3

from app import db
from app.constants import BOARD_SIZE
from app.katago.protocol import Analysis
from app.problems.extractor import stones_at
from app.sessions.judge import point_loss, verdict_for_loss
from app.sgf.board import moves_from_sgf, rc_from_gtp

MAX_PLIES = 16
SETTLED_THRESHOLD = 0.1


def _other(color: str) -> str:
    return "w" if color == "b" else "b"


def _region_cells(region_coords: str) -> list[int]:
    c0, r0, c1, r1 = (int(x) for x in region_coords.split(","))
    return [row * BOARD_SIZE + col for row in range(r0, r1 + 1)
            for col in range(c0, c1 + 1)]


def _ownership_settled(prev: tuple | None, cur: tuple | None,
                       region_coords: str) -> bool:
    if prev is None or cur is None:
        return False
    cells = _region_cells(region_coords)
    diff = sum(abs(cur[i] - prev[i]) for i in cells) / len(cells)
    return diff < SETTLED_THRESHOLD


def _snapshot(analysis: Analysis) -> str:
    return json.dumps({
        "score_lead": analysis.score_lead,
        "winrate": analysis.winrate,
        "candidates": [
            {"move": c.move, "score_lead": c.score_lead, "winrate": c.winrate,
             "visits": c.visits, "pv": list(c.pv)}
            for c in analysis.candidates[:5]
        ],
        "ownership": list(analysis.ownership) if analysis.ownership else None,
    })


class PracticeService:
    def __init__(self, conn: sqlite3.Connection, engine, *,
                 visits: int = 50) -> None:
        self._conn = conn
        self._engine = engine
        self._visits = visits

    def start(self, problem_id: int) -> dict:
        problem = db.get_problem(self._conn, problem_id)
        if problem is None:
            raise KeyError(f"problem {problem_id} not found")
        session_id = db.insert_session(self._conn, problem_id)
        keys = ("id", "sgf", "to_play", "region", "region_coords", "theme",
                "difficulty")
        return {"session_id": session_id,
                "problem": {k: problem[k] for k in keys}}

    def _load_state(self, session_id: int) -> tuple[dict, dict, list[dict]]:
        session = db.get_session(self._conn, session_id)
        if session is None:
            raise KeyError(f"session {session_id} not found")
        problem = db.get_problem(self._conn, session["problem_id"])
        session_moves = db.list_session_moves(self._conn, session_id)
        return session, problem, session_moves

    def _current_moves(self, problem: dict,
                       session_moves: list[dict]) -> list[tuple[str, str]]:
        moves = moves_from_sgf(problem["sgf"])
        color = problem["to_play"]
        for row in session_moves:
            moves.append((color, row["move"]))
            color = _other(color)
        return moves

    def _validate_vertex(self, moves: list[tuple[str, str]],
                         vertex: str) -> None:
        row_col = rc_from_gtp(vertex)  # 形式不正はここで ValueError
        if row_col in stones_at(moves):
            raise ValueError(f"vertex {vertex} is occupied")

    def _prev_snapshot(self, problem: dict,
                       session_moves: list[dict]) -> dict:
        if session_moves:
            return json.loads(session_moves[-1]["analysis_json"])
        return json.loads(problem["analysis_json"])

    def play_move(self, session_id: int, vertex: str) -> dict:
        session, problem, session_moves = self._load_state(session_id)
        if session["finished_at"] is not None:
            raise ValueError("session already finished")
        moves = self._current_moves(problem, session_moves)
        self._validate_vertex(moves, vertex)
        user_color = (problem["to_play"] if len(session_moves) % 2 == 0
                      else _other(problem["to_play"]))
        prev = self._prev_snapshot(problem, session_moves)

        moves_after_user = moves + [(user_color, vertex)]
        after_user = self._engine.analyze(moves_after_user,
                                          max_visits=self._visits,
                                          include_ownership=True)
        user_loss = point_loss(prev["score_lead"], after_user.score_lead,
                               user_color)
        move_number = len(session_moves) + 1
        db.insert_move(self._conn, session_id, move_number=move_number,
                       move=vertex, player="user", point_loss=user_loss,
                       analysis_json=_snapshot(after_user))

        engine_move, after_engine = self._engine_reply(
            session_id, moves_after_user, after_user, move_number)

        finished, result = self._maybe_finish(
            session_id, prev, after_engine or after_user,
            problem["region_coords"],
            move_number + (1 if engine_move else 0))
        return {
            "user_move": {"move": vertex, "point_loss": user_loss,
                          "verdict": verdict_for_loss(user_loss)},
            "engine_move": engine_move,
            "score_lead": (after_engine or after_user).score_lead,
            "finished": finished,
            "result": result,
        }

    def _engine_reply(self, session_id: int, moves: list,
                      after_user: Analysis, move_number: int):
        if not after_user.candidates:
            return None, None
        engine_vertex = after_user.candidates[0].move
        engine_color = _other(moves[-1][0])
        after_engine = self._engine.analyze(
            moves + [(engine_color, engine_vertex)],
            max_visits=self._visits, include_ownership=True)
        engine_loss = point_loss(after_user.score_lead,
                                 after_engine.score_lead, engine_color)
        db.insert_move(self._conn, session_id, move_number=move_number + 1,
                       move=engine_vertex, player="engine",
                       point_loss=engine_loss,
                       analysis_json=_snapshot(after_engine))
        return engine_vertex, after_engine

    def _maybe_finish(self, session_id: int, prev: dict, last: Analysis,
                      region_coords: str, total_plies: int):
        prev_own = tuple(prev["ownership"]) if prev.get("ownership") else None
        settled = _ownership_settled(prev_own, last.ownership, region_coords)
        if total_plies < MAX_PLIES and not settled:
            return False, None
        moves = db.list_session_moves(self._conn, session_id)
        total_loss = sum(m["point_loss"] for m in moves
                         if m["player"] == "user")
        verdict = verdict_for_loss(total_loss)
        db.finish_session(self._conn, session_id, total_loss=total_loss,
                          verdict=verdict)
        return True, {"total_loss": total_loss, "verdict": verdict}
