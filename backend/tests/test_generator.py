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
    assert problems[0]["difficulty"] == 2.5  # 2.0 - (-0.5)


def test_infer_theme_attack_when_opponent_stones_dominate():
    from app.problems.extractor import REGIONS
    region = next(r for r in REGIONS if r.name == "corner_ll")
    stones = {(2, 2): "w", (3, 3): "w", (5, 5): "b"}
    assert generator.infer_theme(stones, region, to_play="b") == "attack"
    assert generator.infer_theme(stones, region, to_play="w") == "defense"
