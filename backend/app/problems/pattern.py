"""局所パターンの正規化ハッシュ。同型の隅/辺の形は同じキーになる。"""
from app.problems.extractor import Region


def _normalize(row: int, col: int, region: Region) -> tuple[int, int]:
    """(辺・隅からの距離1, 距離2) に変換して盤上の位置差を消す。"""
    c0, r0, c1, r1 = region.rect
    if region.name == "corner_ll":
        return (row - r0, col - c0)
    if region.name == "corner_lr":
        return (row - r0, c1 - col)
    if region.name == "corner_ul":
        return (r1 - row, col - c0)
    if region.name == "corner_ur":
        return (r1 - row, c1 - col)
    if region.name == "side_bottom":
        return (row - r0, col - c0)
    if region.name == "side_top":
        return (r1 - row, col - c0)
    if region.name == "side_left":
        return (col - c0, row - r0)
    return (c1 - col, row - r0)  # side_right


def _flip_color(color: str) -> str:
    return "w" if color == "b" else "b"


def pattern_key(stones: dict[tuple[int, int], str], region: Region,
                to_play: str) -> str:
    cells = []
    for (row, col), color in stones.items():
        if not region.contains(row, col):
            continue
        norm_color = color if to_play == "b" else _flip_color(color)
        cells.append((*_normalize(row, col, region), norm_color))
    base = tuple(sorted(cells))
    if region.kind == "corner":
        mirrored = tuple(sorted((b, a, color) for a, b, color in base))
        base = min(base, mirrored)  # 対角対称を同一視
    body = ";".join(f"{a},{b},{color}" for a, b, color in base)
    return f"{region.kind}:{body}"
