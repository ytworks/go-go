import json

from app import db
from app.katago.protocol import Analysis, MoveCandidate
from app.problems import generator
from app.problems.extractor import MIN_MOVE_INDEX
from app.sgf.board import gtp_from_rc, sgf_from_moves


class StubEngine:
    def __init__(self):
        self.calls = 0

    def analyze(self, moves, *, max_visits, include_ownership=False):
        self.calls += 1
        return Analysis(
            score_lead=2.0, winrate=0.6,
            candidates=(
                MoveCandidate("C3", 2.0, 0.6, 50, ("C3", "D3")),
                MoveCandidate("D5", -0.5, 0.5, 20, ("D5",)),
            ),
            ownership=None,
        )


def fight_game(shift: int = 0) -> str:
    # 序盤は中央ブロックのユニーク座標 19 手 + 隅領域内の識別石 1 手。
    # shift は出題局面(prefix)自体を変え、局所パターンキーを変える
    center = [(6 + i // 7, 6 + i % 7) for i in range(MIN_MOVE_INDEX - 1)]
    opening = [gtp_from_rc(r, c) for r, c in center]
    opening.append(gtp_from_rc(0, shift))  # 左下隅領域内: A1 / B1 / …
    cells = [(2, 2), (2, 3), (3, 2), (3, 3), (4, 2), (2, 4), (4, 4), (5, 3)]
    fight = [gtp_from_rc(r, c + shift) for r, c in cells]
    vertices = opening + fight
    moves = [("b" if i % 2 == 0 else "w", v) for i, v in enumerate(vertices)]
    return sgf_from_moves(moves)


def test_select_frequent_prefers_frequent_then_fills_with_singles():
    games = [
        {"id": 1, "source": "ogs", "external_id": "1", "sgf": fight_game(0)},
        {"id": 2, "source": "ogs", "external_id": "2", "sgf": fight_game(0)},
        {"id": 3, "source": "ogs", "external_id": "3", "sgf": fight_game(1)},
    ]
    candidates = generator.collect_candidates(games)
    assert len(candidates) == 3
    picked = generator.select_frequent(candidates, max_problems=5,
                                       min_frequency=2)
    # 頻出形(shift=0, 2回出現)が先頭、単発(shift=1)は補充として採用
    assert len(picked) == 2
    assert picked[0].key != picked[1].key

    limited = generator.select_frequent(candidates, max_problems=1,
                                        min_frequency=2)
    assert len(limited) == 1  # 上限内では頻出形のみ


def test_collect_candidates_skips_broken_sgf():
    games = [{"id": 1, "source": "ogs", "external_id": "1", "sgf": "broken"}]
    assert generator.collect_candidates(games) == []


def test_generate_problems_analyzes_and_stores():
    conn = db.get_conn(":memory:")
    for ext_id in ["1", "2"]:
        db.insert_source_game(conn, source="ogs", external_id=ext_id,
                              sgf=fight_game(0))
    engine = StubEngine()
    stored = generator.generate_problems(conn, engine, max_problems=5)
    assert stored == 1
    problems = db.list_problems(conn)
    assert problems[0]["region"] == "corner"
    analysis = json.loads(problems[0]["analysis_json"])
    assert analysis["candidates"][0]["move"] == "C3"
    assert problems[0]["difficulty"] == 2.5  # 黒番: 2.0 - (-0.5)


def test_difficulty_is_positive_for_white_to_play():
    # scoreLead は常に黒視点。白番の最善は黒リードが最小の手
    analysis = Analysis(
        score_lead=1.0, winrate=0.5,
        candidates=(
            MoveCandidate("C3", 1.0, 0.5, 50, ("C3",)),   # 白の最善
            MoveCandidate("D5", 3.0, 0.6, 20, ("D5",)),   # 白には 2 目損
        ),
        ownership=None,
    )
    assert generator.difficulty_from(analysis, to_play="w") == 2.0
    # 黒番は従来通り
    analysis_b = Analysis(
        score_lead=1.0, winrate=0.5,
        candidates=(
            MoveCandidate("C3", 2.0, 0.6, 50, ("C3",)),
            MoveCandidate("D5", -0.5, 0.5, 20, ("D5",)),
        ),
        ownership=None,
    )
    assert generator.difficulty_from(analysis_b, to_play="b") == 2.5


def test_generate_problems_stores_ownership_for_settlement():
    conn = db.get_conn(":memory:")
    for ext_id in ["1", "2"]:
        db.insert_source_game(conn, source="ogs", external_id=ext_id,
                              sgf=fight_game(0))

    class OwnershipEngine:
        def analyze(self, moves, *, max_visits, include_ownership=False):
            assert include_ownership is True  # 決着判定の初期値に必要
            return Analysis(
                score_lead=1.0, winrate=0.5,
                candidates=(MoveCandidate("C3", 1.0, 0.5, 10, ("C3",)),),
                ownership=tuple([0.0] * 361))

    generator.generate_problems(conn, OwnershipEngine(), max_problems=1)
    stored = json.loads(db.list_problems(conn)[0]["analysis_json"])
    assert stored["ownership"] is not None


def test_collect_candidates_skips_handicap_games():
    # 置石(AB/AW)入りの棋譜は局面再現が欠損するため生成対象外
    handicap_sgf = "(;GM[1]FF[4]SZ[19]AB[pd][dp];W[cc];B[qq])"
    games = [{"id": 1, "source": "ogs", "external_id": "1",
              "sgf": handicap_sgf}]
    assert generator.collect_candidates(games) == []


def region_ll():
    from app.problems.extractor import REGIONS
    return next(r for r in REGIONS if r.name == "corner_ll")


def analysis_with(score_lead: float, best_move: str) -> Analysis:
    return Analysis(
        score_lead=score_lead, winrate=0.5,
        candidates=(MoveCandidate(best_move, score_lead, 0.5, 50, (best_move,)),
                    MoveCandidate("T19", score_lead - 1.0, 0.4, 10, ("T19",))),
        ownership=None)


DENSE_REGION_STONES = {(2, 2): "b", (2, 3): "w", (3, 2): "b", (3, 3): "w",
                       (4, 4): "b"}


def test_quality_filter_rejects_decided_games():
    # 大差の局面は問題として不適
    assert generator.passes_quality(analysis_with(20.0, "C3"), region_ll(),
                                    "b", DENSE_REGION_STONES) is False
    assert generator.passes_quality(analysis_with(3.0, "C3"), region_ll(),
                                    "b", DENSE_REGION_STONES) is True


def test_quality_filter_requires_best_move_in_region():
    # 最善手が出題領域の外なら「その隅の問題」ではない
    assert generator.passes_quality(analysis_with(1.0, "Q16"), region_ll(),
                                    "b", DENSE_REGION_STONES) is False
    assert generator.passes_quality(analysis_with(1.0, "C3"), region_ll(),
                                    "b", DENSE_REGION_STONES) is True


def test_quality_filter_requires_enough_stones_in_region():
    sparse = {(2, 2): "b", (15, 15): "w"}
    assert generator.passes_quality(analysis_with(1.0, "C3"), region_ll(),
                                    "b", sparse) is False


def test_generate_problems_does_not_duplicate_existing_problems():
    conn = db.get_conn(":memory:")
    for ext_id in ["1", "2"]:
        db.insert_source_game(conn, source="ogs", external_id=ext_id,
                              sgf=fight_game(0))
    engine = StubEngine()
    first = generator.generate_problems(conn, engine, max_problems=5)
    assert first == 1
    # 再実行しても同じ候補から重複生成しない
    second = generator.generate_problems(conn, engine, max_problems=5)
    assert second == 0
    assert len(db.list_problems(conn)) == 1


def test_generate_problems_skips_low_quality_positions():
    conn = db.get_conn(":memory:")
    for ext_id in ["1", "2"]:
        db.insert_source_game(conn, source="ogs", external_id=ext_id,
                              sgf=fight_game(0))

    class OffRegionEngine:
        """最善手が常に領域外 → 全滅するはず。"""

        def analyze(self, moves, *, max_visits, include_ownership=False):
            return analysis_with(1.0, "Q16")

    stored = generator.generate_problems(conn, OffRegionEngine(),
                                         max_problems=5)
    assert stored == 0


def test_collect_candidates_accepts_move_range_override():
    # fight_game は手数 20 から戦い。範囲外を指定すると候補ゼロになる
    games = [{"id": 1, "source": "ogs", "external_id": "1",
              "sgf": fight_game(0)}]
    default = generator.collect_candidates(games)
    assert [c.window.start_index for c in default] == [20]
    # 範囲を前に広げると、より早い手数の窓が見つかる(範囲指定が効いている)
    shifted = generator.collect_candidates(games, min_move=10, max_move=50)
    assert shifted[0].window.start_index < 20
    none = generator.collect_candidates(games, min_move=10, max_move=18)
    assert none == []


def test_generate_problems_enforces_min_difficulty():
    conn = db.get_conn(":memory:")
    for ext_id in ["1", "2"]:
        db.insert_source_game(conn, source="ogs", external_id=ext_id,
                              sgf=fight_game(0))
    # StubEngine の難易度は 2.5(黒番)。それを超える下限だと採用されない
    assert generator.generate_problems(conn, StubEngine(), max_problems=5,
                                       min_difficulty=3.0) == 0
    assert generator.generate_problems(conn, StubEngine(), max_problems=5,
                                       min_difficulty=2.0) == 1


def test_infer_theme_attack_when_opponent_stones_dominate():
    from app.problems.extractor import REGIONS
    region = next(r for r in REGIONS if r.name == "corner_ll")
    stones = {(2, 2): "w", (3, 3): "w", (5, 5): "b"}
    assert generator.infer_theme(stones, region, to_play="b") == "attack"
    assert generator.infer_theme(stones, region, to_play="w") == "defense"
