from app.problems.extractor import (FIGHT_WINDOW, MIN_MOVE_INDEX, REGIONS,
                                    find_fight_windows, stones_at)
from app.sgf.board import gtp_from_rc


def alternating(vertices: list[str]) -> list[tuple[str, str]]:
    return [("b" if i % 2 == 0 else "w", v) for i, v in enumerate(vertices)]


def scattered_opening(n: int) -> list[str]:
    # どの領域にも属さない中央部を巡回して n 手生成(テスト用に領域外である事だけが重要)
    center = [(9, 9), (9, 10), (10, 9), (10, 10)]
    return [gtp_from_rc(*center[i % 4]) for i in range(n)]


def corner_fight(n: int) -> list[str]:
    # 左下隅 9x9 内の n 手
    cells = [(2, 2), (2, 3), (3, 2), (3, 3), (4, 2), (2, 4), (4, 4), (5, 3),
             (5, 5), (6, 2), (6, 4), (2, 6), (4, 6), (6, 6), (7, 3), (3, 7)]
    return [gtp_from_rc(*cells[i % len(cells)]) for i in range(n)]


def test_find_fight_windows_respects_move_range_override():
    # 序盤プロファイル: 手数 12〜50 の範囲だけを対象にできる
    moves = alternating(scattered_opening(12) + corner_fight(8) +
                        scattered_opening(20))
    default_windows = find_fight_windows(moves)
    assert default_windows == []  # 既定では手数 20 未満は対象外
    opening_windows = find_fight_windows(moves, min_move=12, max_move=50)
    assert len(opening_windows) == 1
    assert opening_windows[0].start_index == 12
    # max_move より後の戦いは対象外
    late = alternating(scattered_opening(60) + corner_fight(8))
    assert find_fight_windows(late, min_move=12, max_move=50) == []


def test_find_fight_windows_detects_corner_fight():
    moves = alternating(scattered_opening(MIN_MOVE_INDEX) + corner_fight(8))
    windows = find_fight_windows(moves)
    assert len(windows) == 1
    assert windows[0].start_index == MIN_MOVE_INDEX
    assert windows[0].region.name == "corner_ll"


def test_find_fight_windows_ignores_scattered_play():
    moves = alternating(scattered_opening(40))
    assert find_fight_windows(moves) == []


def test_find_fight_windows_skips_overlapping_hits():
    moves = alternating(scattered_opening(MIN_MOVE_INDEX) + corner_fight(16))
    windows = find_fight_windows(moves)
    starts = [w.start_index for w in windows]
    assert starts == [MIN_MOVE_INDEX, MIN_MOVE_INDEX + FIGHT_WINDOW]


def test_stones_at_replays_captures():
    # 白一子 (0,1) を黒が (0,0),(1,1),(0,2) で囲んで取る
    moves = [("w", gtp_from_rc(0, 1)), ("b", gtp_from_rc(0, 0)),
             ("w", gtp_from_rc(9, 9)), ("b", gtp_from_rc(1, 1)),
             ("w", gtp_from_rc(9, 10)), ("b", gtp_from_rc(0, 2))]
    stones = stones_at(moves)
    assert (0, 1) not in stones  # 取られている
    assert stones[(0, 0)] == "b"
