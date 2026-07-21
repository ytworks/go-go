"""公開棋譜から問題を自動生成するパイプライン。"""
import json
import logging
import sqlite3
from collections import defaultdict
from dataclasses import dataclass

from app import db
from app.katago.protocol import Analysis
from app.problems.extractor import FightWindow, find_fight_windows, stones_at
from app.problems.pattern import pattern_key
from app.sgf.board import moves_from_sgf, rc_from_gtp, sgf_from_moves

logger = logging.getLogger(__name__)

_SINGLE_CANDIDATE_DIFFICULTY = 5.0
MAX_ABS_SCORE_LEAD = 12.0   # 大差の消化試合局面は出題しない
MIN_REGION_STONES = 4       # 領域内の石がこれ未満なら「戦い」と言えない


@dataclass(frozen=True)
class Candidate:
    moves: tuple[tuple[str, str], ...]
    window: FightWindow
    key: str
    to_play: str
    source_meta: str


def collect_candidates(games: list[dict], *, min_move: int | None = None,
                       max_move: int | None = None) -> list[Candidate]:
    window_range = {}
    if min_move is not None:
        window_range["min_move"] = min_move
    if max_move is not None:
        window_range["max_move"] = max_move
    candidates: list[Candidate] = []
    for game in games:
        sgf_text = game["sgf"]
        if "AB[" in sgf_text or "AW[" in sgf_text:
            # 置石(AB/AW)は moves_from_sgf で再現できず局面が欠損するため除外
            logger.info("skip handicap game %s", game.get("external_id"))
            continue
        try:
            moves = moves_from_sgf(sgf_text)
        except ValueError as exc:
            logger.warning("skip game %s: %s", game.get("external_id"), exc)
            continue
        for window in find_fight_windows(moves, **window_range):
            prefix = tuple(moves[:window.start_index])
            to_play = moves[window.start_index][0]
            key = pattern_key(stones_at(list(prefix)), window.region, to_play)
            meta = json.dumps({"source": game["source"],
                               "external_id": game["external_id"],
                               "move_number": window.start_index})
            candidates.append(Candidate(moves=prefix, window=window, key=key,
                                        to_play=to_play, source_meta=meta))
    return candidates


def select_frequent(candidates: list[Candidate], *, max_problems: int,
                    min_frequency: int = 2) -> list[Candidate]:
    """頻出形(min_frequency 回以上出現)を優先し、枠が余れば単発候補で補充。"""
    groups: dict[str, list[Candidate]] = defaultdict(list)
    for candidate in candidates:
        groups[candidate.key].append(candidate)
    ordered = sorted(groups.values(), key=len, reverse=True)
    frequent = [g[0] for g in ordered if len(g) >= min_frequency]
    singles = [g[0] for g in ordered if len(g) < min_frequency]
    return (frequent + singles)[:max_problems]


def infer_theme(stones: dict[tuple[int, int], str], region,
                to_play: str) -> str:
    own = opponent = 0
    for (row, col), color in stones.items():
        if not region.contains(row, col):
            continue
        if color == to_play:
            own += 1
        else:
            opponent += 1
    return "attack" if opponent > own else "defense"


def passes_quality(analysis: Analysis, region, to_play: str,
                   stones: dict[tuple[int, int], str]) -> bool:
    """問題としての質を満たすか。

    - 形勢が大差(消化試合)でない
    - 最善手が出題領域の中にある(その隅/辺が今の急所である)
    - 領域内に十分な数の石がある(実際に戦いが起きている)
    """
    if not analysis.candidates:
        return False
    if abs(analysis.score_lead) > MAX_ABS_SCORE_LEAD:
        return False
    best_move = analysis.candidates[0].move
    if best_move == "pass":
        return False
    if not region.contains(*rc_from_gtp(best_move)):
        return False
    in_region = sum(1 for (row, col) in stones
                    if region.contains(row, col))
    return in_region >= MIN_REGION_STONES


def difficulty_from(analysis: Analysis, *, to_play: str) -> float:
    """最善手と次善手の目数差(手番側から見た損失)。scoreLead は常に黒視点。"""
    if len(analysis.candidates) < 2:
        return _SINGLE_CANDIDATE_DIFFICULTY
    best = analysis.candidates[0].score_lead
    second = analysis.candidates[1].score_lead
    return best - second if to_play == "b" else second - best


def _analysis_to_json(analysis: Analysis) -> str:
    return json.dumps({
        "score_lead": analysis.score_lead,
        "winrate": analysis.winrate,
        "candidates": [
            {"move": c.move, "score_lead": c.score_lead,
             "winrate": c.winrate, "visits": c.visits, "pv": list(c.pv)}
            for c in analysis.candidates
        ],
        "ownership": (list(analysis.ownership)
                      if analysis.ownership else None),
    })


def generate_problems(conn: sqlite3.Connection, engine, *, max_problems: int,
                      visits: int = 100, min_frequency: int = 2,
                      min_move: int | None = None,
                      max_move: int | None = None,
                      min_difficulty: float = 0.0) -> int:
    games = db.list_source_games(conn)
    candidates = collect_candidates(games, min_move=min_move,
                                    max_move=max_move)
    # 頻出優先の順序で全候補を走査し、品質を満たすものだけ採用する
    ordered = select_frequent(candidates, max_problems=len(candidates),
                              min_frequency=min_frequency)
    existing = {p["source_meta"] for p in db.list_problems(conn)}
    stored = 0
    for candidate in ordered:
        if stored >= max_problems:
            break
        if candidate.source_meta in existing:
            continue  # 生成済みの局面は再採用しない
        moves = list(candidate.moves)
        to_play = candidate.to_play
        stones = stones_at(moves)
        region = candidate.window.region
        # ownership は決着判定の初期値として必要
        analysis = engine.analyze(moves, max_visits=visits,
                                  include_ownership=True)
        if not passes_quality(analysis, region, to_play, stones):
            logger.info("skip low-quality candidate %s", candidate.source_meta)
            continue
        difficulty = max(difficulty_from(analysis, to_play=to_play), 0.0)
        if difficulty < min_difficulty:
            logger.info("skip below min_difficulty candidate %s",
                        candidate.source_meta)
            continue
        theme = infer_theme(stones, region, to_play)
        db.insert_problem(
            conn, sgf=sgf_from_moves(moves), region=region.kind,
            region_coords=",".join(map(str, region.rect)), to_play=to_play,
            theme=theme,
            difficulty=difficulty,
            analysis_json=_analysis_to_json(analysis),
            source_meta=candidate.source_meta,
        )
        stored += 1
    return stored
