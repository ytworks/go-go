"""SGF と GTP 座標のユーティリティ(sgfmill ラッパ)。"""
from sgfmill import sgf

from app.constants import BOARD_SIZE

GTP_COLS = "ABCDEFGHJKLMNOPQRST"


def gtp_from_rc(row: int, col: int) -> str:
    return f"{GTP_COLS[col]}{row + 1}"


def rc_from_gtp(vertex: str) -> tuple[int, int]:
    if not vertex or vertex.lower() == "pass":
        raise ValueError(f"not a board vertex: {vertex!r}")
    col = GTP_COLS.index(vertex[0].upper())
    row = int(vertex[1:]) - 1
    if not (0 <= row < BOARD_SIZE):
        raise ValueError(f"row out of range: {vertex!r}")
    return (row, col)


def moves_from_sgf(sgf_text: str) -> list[tuple[str, str]]:
    try:
        game = sgf.Sgf_game.from_string(sgf_text)
    except ValueError as exc:
        raise ValueError(f"invalid SGF: {exc}") from exc
    moves: list[tuple[str, str]] = []
    for node in game.get_main_sequence():
        color, point = node.get_move()
        if color is None:
            continue
        vertex = "pass" if point is None else gtp_from_rc(*point)
        moves.append((color, vertex))
    return moves


def sgf_from_moves(moves: list[tuple[str, str]]) -> str:
    game = sgf.Sgf_game(size=BOARD_SIZE)
    for color, vertex in moves:
        node = game.extend_main_sequence()
        point = None if vertex == "pass" else rc_from_gtp(vertex)
        node.set_move(color, point)
    # wrap=None: 途中改行を入れない(frontend の軽量パーサが行跨ぎに弱いため)
    return game.serialise(wrap=None).decode("utf-8")
