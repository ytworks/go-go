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


def test_play_move_returns_no_evaluation_but_records_loss_in_db():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # ユーザー着手後: 黒視点 1.2(事前 2.0 から 0.8 目損)→ エンジン D5 応手後 1.1
    engine = ScriptedEngine([make_analysis(1.2, "D5"),
                             make_analysis(1.1, "C3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    # 練習中は評価を返さない(振り返りモードでのみ表示する要件)
    assert "user_move" not in result
    assert "score_lead" not in result
    assert result["engine_move"] == "D5"
    assert result["finished"] is False
    vertices = {s["vertex"] for s in result["stones"]}
    assert {"Q16", "D4", "C3", "D5"} <= vertices
    moves = db.list_session_moves(conn, sid)
    assert [(m["player"], m["move"]) for m in moves] == [
        ("user", "C3"), ("engine", "D5")]
    # 目数損は DB には記録される(振り返りで使う)
    assert abs(moves[0]["point_loss"] - 0.8) < 1e-6


def test_play_move_stones_reflect_captures():
    conn = db.get_conn(":memory:")
    # 白 A1 は黒 B1 + 黒 A2 で取られる形。ユーザー(黒)が A2 を打つ
    sgf = sgf_from_moves([("w", "A1"), ("b", "B1")])
    pid = db.insert_problem(
        conn, sgf=sgf, region="corner", region_coords="0,0,8,8", to_play="b",
        theme="attack", difficulty=1.0,
        analysis_json=json.dumps({"score_lead": 0.0, "winrate": 0.5,
                                  "candidates": []}),
        source_meta="{}")
    engine = ScriptedEngine([make_analysis(0.5, "D5"),
                             make_analysis(0.4, "C3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "A2")
    vertices = {s["vertex"] for s in result["stones"]}
    assert "A1" not in vertices  # 取られた白石は盤面から消える
    assert {"B1", "A2", "D5"} <= vertices


def test_play_move_maps_katago_error_to_value_error():
    from app.katago.protocol import KatagoError

    class IllegalEngine:
        def analyze(self, moves, *, max_visits, include_ownership=False):
            raise KatagoError("illegal move")

    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, IllegalEngine())
    sid = service.start(pid)["session_id"]
    try:
        service.play_move(sid, "A1")  # 空点だが KataGo が illegal と判定する想定
        assert False, "should raise ValueError"
    except ValueError:
        pass
    assert db.list_session_moves(conn, sid) == []  # 不正手は記録されない


def test_get_state_restores_board_and_history():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    engine = ScriptedEngine([make_analysis(1.2, "D5"),
                             make_analysis(1.1, "C3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    service.play_move(sid, "C3")
    state = service.get_state(sid)
    assert state["session_id"] == sid
    assert state["problem"]["id"] == pid
    assert state["finished"] is False
    assert [(m["player"], m["move"]) for m in state["moves"]] == [
        ("user", "C3"), ("engine", "D5")]
    assert {"Q16", "D4", "C3", "D5"} <= {s["vertex"] for s in state["stones"]}
    # 練習中の状態には評価情報を含めない
    assert all("point_loss" not in m for m in state["moves"])
    try:
        service.get_state(9999)
        assert False, "should raise KeyError"
    except KeyError:
        pass


def test_ownership_settlement_watches_the_correct_region_after_min_plies():
    # KataGo の ownership は左上(T19側)起点の row-major。
    # corner_ll(GTP rows 0-8)= 配列の下側 10 行に対応する。
    # また、最低手数(MIN_PLIES_FOR_SETTLE)未満では決着判定しない。
    from app.sessions.service import MIN_PLIES_FOR_SETTLE
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)  # region_coords 0,0,8,8 (corner_ll)

    def ownership_with(region_value: float, outside_value: float):
        cells = []
        for arr_row in range(19):
            gtp_row = 18 - arr_row
            for col in range(19):
                inside = gtp_row <= 8 and col <= 8
                cells.append(region_value if inside else outside_value)
        return tuple(cells)

    # 領域内は常に安定、領域外だけ毎回変化する ownership 列
    script = []
    for i in range(MIN_PLIES_FOR_SETTLE + 2):
        script.append(make_analysis(
            2.0, f"A{i + 1}",
            ownership=ownership_with(1.0, 1.0 if i % 2 else -1.0)))
    service = PracticeService(conn, ScriptedEngine(script))
    sid = service.start(pid)["session_id"]
    user_moves = ["C3", "C5", "E3", "E5", "G3", "G5", "H3", "H5"]
    finished_at_ply = None
    for i, vertex in enumerate(user_moves):
        result = service.play_move(sid, vertex)
        if result["finished"]:
            finished_at_ply = (i + 1) * 2
            break
    # 最低手数未満(2〜4手など)では終わらず、最低手数到達後に決着する
    assert finished_at_ply is not None
    assert finished_at_ply >= MIN_PLIES_FOR_SETTLE


def test_engine_with_no_candidates_records_pass_to_keep_parity():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    no_candidates = Analysis(score_lead=1.0, winrate=0.5, candidates=(),
                             ownership=FLAT_OWNERSHIP)
    engine = ScriptedEngine([no_candidates,
                             make_analysis(1.0, "D5"),
                             make_analysis(1.0, "C5")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    assert result["engine_move"] == "pass"
    moves = db.list_session_moves(conn, sid)
    assert [(m["player"], m["move"]) for m in moves] == [
        ("user", "C3"), ("engine", "pass")]
    # 次のユーザー着手も黒番のまま(パリティ維持)
    service.play_move(sid, "C4")
    assert engine.calls[-2][-1] == ("b", "C4")


def test_user_can_pass():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    engine = ScriptedEngine([make_analysis(1.5, "D5"),
                             make_analysis(1.4, "C3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "pass")
    assert result["engine_move"] == "D5"
    moves = db.list_session_moves(conn, sid)
    assert moves[0]["move"] == "pass"


def test_non_illegal_katago_error_propagates_as_engine_failure():
    from app.katago.protocol import KatagoError

    class BrokenEngine:
        def analyze(self, moves, *, max_visits, include_ownership=False):
            raise KatagoError("neural net evaluation failed")

    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, BrokenEngine())
    sid = service.start(pid)["session_id"]
    try:
        service.play_move(sid, "C3")
        assert False, "should raise KatagoError"
    except KatagoError:
        pass
    assert db.list_session_moves(conn, sid) == []


def test_engine_reply_analysis_failure_still_records_engine_move():
    from app.katago.protocol import KatagoError

    class FlakyEngine:
        """1回目(ユーザー後)は成功、2回目(応手後)は失敗する。"""

        def __init__(self):
            self.calls = 0

        def analyze(self, moves, *, max_visits, include_ownership=False):
            self.calls += 1
            if self.calls == 2:
                raise KatagoError("transient failure")
            return make_analysis(1.0, "D5")

    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, FlakyEngine())
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    assert result["engine_move"] == "D5"
    moves = db.list_session_moves(conn, sid)
    # 応手も記録されておりパリティが壊れない
    assert [(m["player"], m["move"]) for m in moves] == [
        ("user", "C3"), ("engine", "D5")]


def test_engine_reply_prefers_moves_inside_problem_region():
    # 全局最善が領域外(T19)でも、許容損以内の領域内候補(C4)で応じる
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)  # region 0,0,8,8 / to_play b → 応手は白
    candidates = (
        MoveCandidate("T19", 1.0, 0.55, 50, ("T19",)),  # 全局最善(領域外)
        MoveCandidate("C4", 1.6, 0.54, 30, ("C4",)),    # 領域内 0.6 目損
        MoveCandidate("A19", 1.7, 0.53, 10, ("A19",)),  # 領域外
    )
    analysis = Analysis(score_lead=1.0, winrate=0.55, candidates=candidates,
                        ownership=FLAT_OWNERSHIP)
    engine = ScriptedEngine([analysis, make_analysis(1.6, "C5")])
    service = PracticeService(conn, engine, randomness=0.0)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    assert result["engine_move"] == "C4"


def test_engine_reply_falls_back_to_global_best_when_local_too_costly():
    # 領域内候補の損が大きすぎる場合は全局最善で応じる(無理な付き合いはしない)
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    candidates = (
        MoveCandidate("T19", 1.0, 0.55, 50, ("T19",)),  # 全局最善(領域外)
        MoveCandidate("C4", 4.5, 0.4, 5, ("C4",)),      # 領域内だが 3.5 目損
    )
    analysis = Analysis(score_lead=1.0, winrate=0.55, candidates=candidates,
                        ownership=FLAT_OWNERSHIP)
    engine = ScriptedEngine([analysis, make_analysis(1.0, "C5")])
    service = PracticeService(conn, engine, randomness=0.0)
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    assert result["engine_move"] == "T19"


def test_engine_reply_randomness_picks_within_threshold():
    class PickLast:
        def choice(self, seq):
            return seq[-1]

    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # 応手側は白番: 白にとって悪い手ほど黒視点 scoreLead が大きい
    candidates = (
        MoveCandidate("D5", 1.0, 0.55, 50, ("D5",)),   # 最善
        MoveCandidate("E5", 1.2, 0.54, 30, ("E5",)),   # 0.2 目損 → 許容内
        MoveCandidate("F5", 4.0, 0.4, 5, ("F5",)),     # 3.0 目損 → 対象外
    )
    analysis = Analysis(score_lead=1.0, winrate=0.55, candidates=candidates,
                        ownership=FLAT_OWNERSHIP)
    engine = ScriptedEngine([analysis, make_analysis(0.8, "C4")])
    service = PracticeService(conn, engine, randomness=0.5, rng=PickLast())
    sid = service.start(pid)["session_id"]
    result = service.play_move(sid, "C3")
    # 閾値内の候補 {D5, E5} から選ばれる(PickLast なので E5)
    assert result["engine_move"] == "E5"


def test_finish_early_computes_result_and_blocks_further_moves():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    engine = ScriptedEngine([make_analysis(1.2, "D5"),
                             make_analysis(1.1, "C3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    service.play_move(sid, "C3")
    result = service.finish(sid)
    assert result["verdict"] == "best"  # 損 0.8 目 < 1.0
    assert db.get_session(conn, sid)["finished_at"] is not None
    # 二重 finish は保存済み結果を返す
    assert service.finish(sid) == result
    try:
        service.play_move(sid, "C4")
        assert False, "should raise ValueError"
    except ValueError:
        pass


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


def test_analyze_variation_returns_snapshot_with_candidates():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    engine = ScriptedEngine([make_analysis(1.5, "D5")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    result = service.analyze_variation(sid, 0, ["C3"])
    assert result["score_lead"] == 1.5
    assert result["candidates"][0]["move"] == "D5"
    assert result["ownership"] is not None
    # 分岐手は本譜の続きの手番(黒)で積まれる
    assert engine.calls[0][-1] == ("b", "C3")


def test_analyze_variation_alternates_branch_colors():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    engine = ScriptedEngine([make_analysis(1.0, "F3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    service.analyze_variation(sid, 0, ["C3", "D5"])
    assert engine.calls[0][-2:] == [("b", "C3"), ("w", "D5")]


def test_analyze_variation_builds_on_base_index():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # play_move で本譜 2 手(ユーザー C3 + エンジン応手 D5)を作る
    engine = ScriptedEngine([make_analysis(1.2, "D5"),
                             make_analysis(1.1, "C4"),
                             make_analysis(1.0, "F3")])
    service = PracticeService(conn, engine)
    sid = service.start(pid)["session_id"]
    service.play_move(sid, "C3")
    service.analyze_variation(sid, 1, ["E4"])
    # 土台 = SGF 2 手 + 本譜 1 手(黒 C3)、分岐は白番から
    assert engine.calls[-1][-2:] == [("b", "C3"), ("w", "E4")]


def test_analyze_variation_rejects_bad_input():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    service = PracticeService(conn, ScriptedEngine([]))
    sid = service.start(pid)["session_id"]
    for base_index, branch in [
        (5, ["C3"]),          # base_index 範囲外
        (0, []),              # 空の分岐
        (0, ["Q16"]),         # 既に石がある
        (0, ["C3"] * 33),     # 手数超過(同一点は重複だが先に長さで弾く)
    ]:
        try:
            service.analyze_variation(sid, base_index, branch)
            assert False, f"should raise for {base_index}, {branch}"
        except ValueError:
            pass


def test_analyze_variation_unknown_session():
    conn = db.get_conn(":memory:")
    service = PracticeService(conn, ScriptedEngine([]))
    try:
        service.analyze_variation(999, 0, ["C3"])
        assert False, "should raise KeyError"
    except KeyError:
        pass


def test_session_finishes_at_max_plies_with_verdict():
    conn = db.get_conn(":memory:")
    pid = make_problem(conn)
    # 各 play_move で解析 2 回(ユーザー後+エンジン後)。損は毎回 0。
    # ownership を解析ごとに単調変化させ「決着」判定による早期終了を防ぐ
    engine_vertices = [f"{col}{row}" for row in (1, 2)
                       for col in "ABCDEFGHJKLMNOPQRST"]
    script = [make_analysis(2.0, engine_vertices[i],
                            ownership=tuple([float(i)] * 361))
              for i in range(MAX_PLIES)]
    service = PracticeService(conn, ScriptedEngine(script))
    sid = service.start(pid)["session_id"]
    cells = ["C3", "C4", "C5", "C6", "C7", "C8", "E3", "E4",
             "E5", "E6", "E7", "E8", "G3", "G4", "G5", "G6"]
    last = None
    for vertex in cells[:MAX_PLIES // 2]:
        last = service.play_move(sid, vertex)
    assert last["finished"] is True
    assert last["result"]["verdict"] == "best"
    assert db.get_session(conn, sid)["finished_at"] is not None
