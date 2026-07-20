import json

from app import db
from app.katago.protocol import Analysis, MoveCandidate
from app.sessions.service import MAX_PLIES, PracticeService
from app.sgf.board import sgf_from_moves

FLAT_OWNERSHIP = tuple([0.0] * 361)


def make_analysis(score_lead: float, best: str,
                  ownership=FLAT_OWNERSHIP) -> Analysis:
    return Analysis(
        score_lead=score_lead, winrate=0.5,
        candidates=(MoveCandidate(best, score_lead, 0.5, 50, (best,)),),
        ownership=ownership,
    )


class ScriptedEngine:
    """analyze 呼び出しごとに用意した Analysis を順番に返す。"""

    def __init__(self, script: list[Analysis]):
        self.script = list(script)
        self.calls: list[list] = []

    def analyze(self, moves, *, max_visits, include_ownership=False):
        self.calls.append(list(moves))
        return self.script.pop(0)


def make_problem(conn) -> int:
    sgf = sgf_from_moves([("b", "Q16"), ("w", "D4")])
    return db.insert_problem(
        conn, sgf=sgf, region="corner", region_coords="0,0,8,8", to_play="b",
        theme="attack", difficulty=2.0,
        analysis_json=json.dumps({"score_lead": 2.0, "winrate": 0.6,
                                  "candidates": []}),
        source_meta="{}")


def test_start_creates_session_with_problem_payload():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, ScriptedEngine([]))
    started = service.start(pid)
    assert started["problem"]["id"] == pid
    assert db.get_session(conn, started["session_id"]) is not None


def test_play_move_records_loss_and_engine_reply():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # ユーザー着手後: 黒視点 1.2(事前 2.0 から 0.8 目損)→ エンジン D5 応手後 1.1
    engine = ScriptedEngine([make_analysis(1.2, "D5"),
                             make_analysis(1.1, "C3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    assert abs(result["user_move"]["point_loss"] - 0.8) < 1e-6
    assert result["user_move"]["verdict"] == "best"
    assert result["engine_move"] == "D5"
    assert result["finished"] is False
    moves = db.list_session_moves(conn, sid)
    assert [(m["player"], m["move"]) for m in moves] == [
        ("user", "C3"), ("engine", "D5")]


def test_play_move_rejects_occupied_vertex():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, ScriptedEngine([]))
    sid = service.start(pid)["session_id"]
    try:
        service.play_move(sid, "Q16")  # 問題手順で既に占有
        assert False, "should raise"
    except ValueError:
        pass


def test_session_finishes_at_max_plies_with_verdict():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # 各 play_move で解析 2 回(ユーザー後+エンジン後)。損は毎回 0。
    # ownership を解析ごとに単調変化させ「決着」判定による早期終了を防ぐ
    script = [make_analysis(2.0, f"A{i + 1}", ownership=tuple([float(i)] * 361))
              for i in range(MAX_PLIES)]
    service = PracticeService(conn, ScriptedEngine(script))
    sid = service.start(pid)["session_id"]
    cells = ["C3", "C4", "C5", "C6", "C7", "C8", "E3", "E4"]
    last = None
    for vertex in cells[:MAX_PLIES // 2]:
        last = service.play_move(sid, vertex)
    assert last["finished"] is True
    assert last["result"]["verdict"] == "best"
    assert db.get_session(conn, sid)["finished_at"] is not None
