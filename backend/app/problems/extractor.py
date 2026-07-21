"""実戦棋譜から隅・辺の戦闘局面を抽出する。"""
from dataclasses import dataclass

from sgfmill import boards

from app.constants import BOARD_SIZE
from app.sgf.board import rc_from_gtp

FIGHT_WINDOW = 8         # この連続手数の窓で判定
FIGHT_MIN_IN_REGION = 6  # 窓内でこの手数以上が同一領域なら「戦い」
MIN_MOVE_INDEX = 20      # 序盤の定石進行は出題対象外
MAX_MOVE_INDEX = 150     # 中盤まで(抽出範囲を広めに取る)


@dataclass(frozen=True)
class Region:
    name: str
    kind: str  # "corner" | "side"
    rect: tuple[int, int, int, int]  # (c0, r0, c1, r1) inclusive

    def contains(self, row: int, col: int) -> bool:
        c0, r0, c1, r1 = self.rect
        return r0 <= row <= r1 and c0 <= col <= c1


REGIONS: tuple[Region, ...] = (
    Region("corner_ll", "corner", (0, 0, 8, 8)),
    Region("corner_lr", "corner", (10, 0, 18, 8)),
    Region("corner_ul", "corner", (0, 10, 8, 18)),
    Region("corner_ur", "corner", (10, 10, 18, 18)),
    Region("side_bottom", "side", (6, 0, 12, 5)),
    Region("side_top", "side", (6, 13, 12, 18)),
    Region("side_left", "side", (0, 6, 5, 12)),
    Region("side_right", "side", (13, 6, 18, 12)),
)


@dataclass(frozen=True)
class FightWindow:
    start_index: int
    region: Region


def _region_hit(moves: list[tuple[str, str]], start: int) -> Region | None:
    window = moves[start:start + FIGHT_WINDOW]
    if len(window) < FIGHT_WINDOW:
        return None
    for region in REGIONS:
        count = 0
        for _, vertex in window:
            if vertex == "pass":
                continue
            if region.contains(*rc_from_gtp(vertex)):
                count += 1
        if count >= FIGHT_MIN_IN_REGION:
            return region
    return None


def find_fight_windows(moves: list[tuple[str, str]], *,
                       min_move: int = MIN_MOVE_INDEX,
                       max_move: int = MAX_MOVE_INDEX) -> list[FightWindow]:
    """戦いの窓を検出する。min_move/max_move で対象手数範囲を上書きできる
    (序盤=定石直後プロファイル等)。"""
    windows: list[FightWindow] = []
    index = min_move
    last = min(len(moves), max_move) - FIGHT_WINDOW
    while index <= last:
        region = _region_hit(moves, index)
        if region is None:
            index += 1
            continue
        windows.append(FightWindow(start_index=index, region=region))
        index += FIGHT_WINDOW
    return windows


def stones_at(moves: list[tuple[str, str]]) -> dict[tuple[int, int], str]:
    board = boards.Board(BOARD_SIZE)
    for color, vertex in moves:
        if vertex == "pass":
            continue
        row, col = rc_from_gtp(vertex)
        board.play(row, col, color)
    stones: dict[tuple[int, int], str] = {}
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            color = board.get(row, col)
            if color is not None:
                stones[(row, col)] = color
    return stones
