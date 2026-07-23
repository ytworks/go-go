"""連続攻防セッションの進行管理。

練習中(play_move / get_state)は評価情報を返さない。
評価(目数損・最善手・ownership)は DB に記録し、振り返り API でのみ公開する。
"""
import json
import random
import sqlite3
import threading

from app import db
from app.constants import BOARD_SIZE
from app.katago.protocol import Analysis, KatagoError
from app.problems.extractor import stones_at
from app.sessions.judge import point_loss, verdict_for_loss
from app.sgf.board import gtp_from_rc, moves_from_sgf, rc_from_gtp

MAX_PLIES = 24
MAX_BRANCH_PLIES = 32  # 検討モードの分岐で受け付ける最大手数
MIN_PLIES_FOR_SETTLE = 10  # これ未満の手数では決着判定しない(練習量の確保)
SETTLED_THRESHOLD = 0.1
DEFAULT_RANDOMNESS = 0.3  # 応手候補として許容する最善からの目数差
REPLY_LOCAL_TOLERANCE = 1.0  # 出題領域内の応手を優先する際に許容する目数損

PROBLEM_PUBLIC_KEYS = ("id", "sgf", "to_play", "region", "region_coords",
                       "theme", "difficulty")


def _other(color: str) -> str:
    return "w" if color == "b" else "b"


def _region_cells(region_coords: str) -> list[int]:
    """KataGo の ownership 配列(左上 A19 起点の row-major)のインデックス列。

    アプリ内の row は 0 = 盤の下端なので、配列行へは上下を反転して変換する。
    """
    c0, r0, c1, r1 = (int(x) for x in region_coords.split(","))
    return [(BOARD_SIZE - 1 - row) * BOARD_SIZE + col
            for row in range(r0, r1 + 1)
            for col in range(c0, c1 + 1)]


def _ownership_settled(prev: tuple | None, cur: tuple | None,
                       region_coords: str) -> bool:
    if prev is None or cur is None:
        return False
    cells = _region_cells(region_coords)
    diff = sum(abs(cur[i] - prev[i]) for i in cells) / len(cells)
    return diff < SETTLED_THRESHOLD


def _snapshot_dict(analysis: Analysis) -> dict:
    return {
        "score_lead": analysis.score_lead,
        "winrate": analysis.winrate,
        "candidates": [
            {"move": c.move, "score_lead": c.score_lead, "winrate": c.winrate,
             "visits": c.visits, "pv": list(c.pv)}
            for c in analysis.candidates[:5]
        ],
        "ownership": list(analysis.ownership) if analysis.ownership else None,
    }


def _snapshot(analysis: Analysis) -> str:
    return json.dumps(_snapshot_dict(analysis))


def _stones_payload(moves: list[tuple[str, str]]) -> list[dict]:
    return [{"vertex": gtp_from_rc(row, col), "color": color}
            for (row, col), color in sorted(stones_at(moves).items())]


class PracticeService:
    def __init__(self, conn: sqlite3.Connection, engine, *,
                 visits: int = 50,
                 randomness: float = DEFAULT_RANDOMNESS,
                 rng: random.Random | None = None) -> None:
        self._conn = conn
        self._engine = engine
        self._visits = visits
        self._randomness = randomness
        self._rng = rng if rng is not None else random.Random()
        self._move_lock = threading.Lock()  # 二重クリック等の並行着手を直列化

    def start(self, problem_id: int) -> dict:
        problem = db.get_problem(self._conn, problem_id)
        if problem is None:
            raise KeyError(f"problem {problem_id} not found")
        session_id = db.insert_session(self._conn, problem_id)
        return {"session_id": session_id,
                "problem": {k: problem[k] for k in PROBLEM_PUBLIC_KEYS}}

    def get_state(self, session_id: int) -> dict:
        """リロード・直接遷移からの復元用。評価情報は含めない。"""
        session, problem, session_moves = self._load_state(session_id)
        moves = self._current_moves(problem, session_moves)
        finished = session["finished_at"] is not None
        result = ({"total_loss": session["total_loss"],
                   "verdict": session["verdict"]} if finished else None)
        return {
            "session_id": session_id,
            "problem": {k: problem[k] for k in PROBLEM_PUBLIC_KEYS},
            "stones": _stones_payload(moves),
            "moves": [{"move_number": m["move_number"], "move": m["move"],
                       "player": m["player"]} for m in session_moves],
            "finished": finished,
            "result": result,
        }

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
        if vertex == "pass":
            return
        row_col = rc_from_gtp(vertex)  # 形式不正はここで ValueError
        if row_col in stones_at(moves):
            raise ValueError(f"{vertex} には既に石があります")

    def _prev_snapshot(self, problem: dict,
                       session_moves: list[dict]) -> dict:
        if session_moves:
            return json.loads(session_moves[-1]["analysis_json"])
        return json.loads(problem["analysis_json"])

    def play_move(self, session_id: int, vertex: str) -> dict:
        with self._move_lock:
            return self._play_move_locked(session_id, vertex)

    def _play_move_locked(self, session_id: int, vertex: str) -> dict:
        session, problem, session_moves = self._load_state(session_id)
        if session["finished_at"] is not None:
            raise ValueError("このセッションは終了しています")
        moves = self._current_moves(problem, session_moves)
        self._validate_vertex(moves, vertex)
        user_color = (problem["to_play"] if len(session_moves) % 2 == 0
                      else _other(problem["to_play"]))
        prev = self._prev_snapshot(problem, session_moves)

        moves_after_user = moves + [(user_color, vertex)]
        try:
            after_user = self._engine.analyze(moves_after_user,
                                              max_visits=self._visits,
                                              include_ownership=True)
        except KatagoError as exc:
            if "illegal" in str(exc).lower():
                raise ValueError(
                    f"{vertex} は打てない手です(自殺手・コウなど)") from exc
            raise  # エンジン障害は着手禁止と区別して 502 で返す
        user_loss = point_loss(prev["score_lead"], after_user.score_lead,
                               user_color)
        move_number = len(session_moves) + 1
        db.insert_move(self._conn, session_id, move_number=move_number,
                       move=vertex, player="user", point_loss=user_loss,
                       analysis_json=_snapshot(after_user))

        engine_move, last_analysis, moves_after_engine = self._engine_reply(
            session_id, moves_after_user, after_user, move_number,
            problem["region_coords"])

        finished, result = self._maybe_finish(
            session_id, prev, last_analysis, problem["region_coords"],
            move_number + 1)
        return {
            "engine_move": engine_move,
            "stones": _stones_payload(moves_after_engine),
            "finished": finished,
            "result": result,
        }

    def _pick_engine_move(self, after_user: Analysis, engine_color: str,
                          region_coords: str) -> str:
        """応手を選ぶ。

        問題の意図(その隅/辺の攻防)に付き合うため、許容損
        (REPLY_LOCAL_TOLERANCE)以内の出題領域内の手を優先する。
        領域内に妥当な手が無ければ全局最善に従う(手抜きが正しい局面)。
        いずれもプール内では最善±randomness からランダムに選ぶ。
        """
        best = after_user.candidates[0]

        def loss_of(c) -> float:
            return (best.score_lead - c.score_lead if engine_color == "b"
                    else c.score_lead - best.score_lead)

        rect = tuple(int(x) for x in region_coords.split(","))
        c0, r0, c1, r1 = rect

        def in_region(move: str) -> bool:
            if move == "pass":
                return False
            row, col = rc_from_gtp(move)
            return r0 <= row <= r1 and c0 <= col <= c1

        local = [c for c in after_user.candidates
                 if in_region(c.move)
                 and loss_of(c) <= REPLY_LOCAL_TOLERANCE + 1e-9]
        pool = local if local else list(after_user.candidates)
        floor = min(loss_of(c) for c in pool)
        eligible = [c.move for c in pool
                    if loss_of(c) <= floor + self._randomness + 1e-9]
        return self._rng.choice(eligible)

    def _engine_reply(self, session_id: int, moves: list,
                      after_user: Analysis, move_number: int,
                      region_coords: str):
        """応手を必ず 1 手記録する(候補なし・解析失敗でもパリティを守る)。"""
        engine_color = _other(moves[-1][0])
        if not after_user.candidates:
            engine_vertex = "pass"
            moves_after = moves + [(engine_color, engine_vertex)]
            db.insert_move(self._conn, session_id,
                           move_number=move_number + 1, move=engine_vertex,
                           player="engine", point_loss=0.0,
                           analysis_json=_snapshot(after_user))
            return engine_vertex, after_user, moves_after

        engine_vertex = self._pick_engine_move(after_user, engine_color,
                                               region_coords)
        moves_after = moves + [(engine_color, engine_vertex)]
        try:
            after_engine = self._engine.analyze(
                moves_after, max_visits=self._visits, include_ownership=True)
            engine_loss = point_loss(after_user.score_lead,
                                     after_engine.score_lead, engine_color)
            snapshot = _snapshot(after_engine)
            last = after_engine
        except KatagoError:
            # 応手後の解析に失敗しても応手自体は記録し、手番の整合を守る
            engine_loss = 0.0
            snapshot = _snapshot(after_user)
            last = after_user
        db.insert_move(self._conn, session_id, move_number=move_number + 1,
                       move=engine_vertex, player="engine",
                       point_loss=engine_loss, analysis_json=snapshot)
        return engine_vertex, last, moves_after

    def _total_user_loss(self, session_id: int) -> float:
        moves = db.list_session_moves(self._conn, session_id)
        return sum(m["point_loss"] for m in moves if m["player"] == "user")

    def _maybe_finish(self, session_id: int, prev: dict, last: Analysis,
                      region_coords: str, total_plies: int):
        prev_own = tuple(prev["ownership"]) if prev.get("ownership") else None
        settled = (total_plies >= MIN_PLIES_FOR_SETTLE and
                   _ownership_settled(prev_own, last.ownership,
                                      region_coords))
        if total_plies < MAX_PLIES and not settled:
            return False, None
        total_loss = self._total_user_loss(session_id)
        verdict = verdict_for_loss(total_loss)
        db.finish_session(self._conn, session_id, total_loss=total_loss,
                          verdict=verdict)
        return True, {"total_loss": total_loss, "verdict": verdict}

    def analyze_variation(self, session_id: int, base_index: int,
                          branch: list[str]) -> dict:
        """検討モードの分岐局面を解析する(状態は保存しない)。

        base_index: 土台にする本譜の手数(0〜総手数)。
        branch: 本譜の続きから交互の手番で打つ分岐の着手列。
        """
        with self._move_lock:
            _, problem, session_moves = self._load_state(session_id)
            if not 0 <= base_index <= len(session_moves):
                raise ValueError("base_index が範囲外です")
            if not 1 <= len(branch) <= MAX_BRANCH_PLIES:
                raise ValueError(
                    f"分岐は 1〜{MAX_BRANCH_PLIES} 手で指定してください")
            moves = self._current_moves(problem, session_moves[:base_index])
            color = (problem["to_play"] if base_index % 2 == 0
                     else _other(problem["to_play"]))
            for vertex in branch:
                self._validate_vertex(moves, vertex)
                moves.append((color, vertex))
                color = _other(color)
            try:
                analysis = self._engine.analyze(
                    moves, max_visits=self._visits, include_ownership=True)
            except KatagoError as exc:
                if "illegal" in str(exc).lower():
                    raise ValueError(
                        "打てない手が含まれています(自殺手・コウなど)"
                    ) from exc
                raise
            return _snapshot_dict(analysis)

    def finish(self, session_id: int) -> dict:
        """ユーザー主導の途中終了。既に終了済みなら保存済み結果を返す。"""
        with self._move_lock:
            session, _, _ = self._load_state(session_id)
            if session["finished_at"] is not None:
                return {"total_loss": session["total_loss"],
                        "verdict": session["verdict"]}
            total_loss = self._total_user_loss(session_id)
            verdict = verdict_for_loss(total_loss)
            db.finish_session(self._conn, session_id, total_loss=total_loss,
                              verdict=verdict)
            return {"total_loss": total_loss, "verdict": verdict}
