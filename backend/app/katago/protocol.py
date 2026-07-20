"""KataGo Analysis Engine の JSON プロトコル(純関数)。"""
from dataclasses import dataclass

from app.constants import BOARD_SIZE


class KatagoError(Exception):
    pass


@dataclass(frozen=True)
class MoveCandidate:
    move: str
    score_lead: float
    winrate: float
    visits: int
    pv: tuple[str, ...]


@dataclass(frozen=True)
class Analysis:
    score_lead: float
    winrate: float
    candidates: tuple[MoveCandidate, ...]
    ownership: tuple[float, ...] | None


def build_query(query_id: str, moves: list[tuple[str, str]], *,
                max_visits: int, include_ownership: bool = False,
                komi: float = 7.5) -> dict:
    return {
        "id": query_id,
        "moves": [[color.upper(), vertex] for color, vertex in moves],
        "initialStones": [],
        "rules": "japanese",
        "komi": komi,
        "boardXSize": BOARD_SIZE,
        "boardYSize": BOARD_SIZE,
        "maxVisits": max_visits,
        "includeOwnership": include_ownership,
    }


def parse_response(raw: dict) -> Analysis:
    if "error" in raw:
        raise KatagoError(str(raw["error"]))
    root = raw["rootInfo"]
    candidates = tuple(
        MoveCandidate(move=m["move"], score_lead=m["scoreLead"],
                      winrate=m["winrate"], visits=m["visits"],
                      pv=tuple(m.get("pv", [])))
        for m in raw.get("moveInfos", [])
    )
    ownership = raw.get("ownership")
    return Analysis(
        score_lead=root["scoreLead"], winrate=root["winrate"],
        candidates=candidates,
        ownership=tuple(ownership) if ownership is not None else None,
    )
