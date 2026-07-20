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
from app.sgf.board import moves_from_sgf, sgf_from_moves

logger = logging.getLogger(__name__)

_SINGLE_CANDIDATE_DIFFICULTY = 5.0


@dataclass(frozen=True)
class Candidate:
    moves: tuple[tuple[str, str], ...]
    window: FightWindow
    key: str
    to_play: str
    source_meta: str


def collect_candidates(games: list[dict]) -> list[Candidate]:
    candidates: list[Candidate] = []
    for game in games:
        try:
            moves = moves_from_sgf(game["sgf"])
        except ValueError as exc:
            logger.warning("skip game %s: %s", game.get("external_id"), exc)
            continue
        for window in find_fight_windows(moves):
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


def difficulty_from(analysis: Analysis) -> float:
    if len(analysis.candidates) < 2:
        return _SINGLE_CANDIDATE_DIFFICULTY
    return analysis.candidates[0].score_lead - analysis.candidates[1].score_lead


def _analysis_to_json(analysis: Analysis) -> str:
    return json.dumps({
        "score_lead": analysis.score_lead,
        "winrate": analysis.winrate,
        "candidates": [
            {"move": c.move, "score_lead": c.score_lead,
             "winrate": c.winrate, "visits": c.visits, "pv": list(c.pv)}
            for c in analysis.candidates
        ],
    })


def generate_problems(conn: sqlite3.Connection, engine, *, max_problems: int,
                      visits: int = 100, min_frequency: int = 2) -> int:
    games = db.list_source_games(conn)
    candidates = collect_candidates(games)
    picked = select_frequent(candidates, max_problems=max_problems,
                             min_frequency=min_frequency)
    stored = 0
    for candidate in picked:
        moves = list(candidate.moves)
        to_play = candidate.to_play
        analysis = engine.analyze(moves, max_visits=visits)
        region = candidate.window.region
        theme = infer_theme(stones_at(moves), region, to_play)
        db.insert_problem(
            conn, sgf=sgf_from_moves(moves), region=region.kind,
            region_coords=",".join(map(str, region.rect)), to_play=to_play,
            theme=theme, difficulty=difficulty_from(analysis),
            analysis_json=_analysis_to_json(analysis),
            source_meta=candidate.source_meta,
        )
        stored += 1
    return stored
