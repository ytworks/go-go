from app.problems.extractor import REGIONS
from app.problems.pattern import pattern_key


def region(name: str):
    return next(r for r in REGIONS if r.name == name)


def test_same_shape_in_different_corners_has_same_key():
    # 左下隅の小目+カカリ (row, col)
    stones_ll = {(2, 3): "b", (3, 5): "w"}
    # 右下隅に左右鏡映した同じ形: col -> 18 - col
    stones_lr = {(2, 15): "b", (3, 13): "w"}
    key_ll = pattern_key(stones_ll, region("corner_ll"), to_play="b")
    key_lr = pattern_key(stones_lr, region("corner_lr"), to_play="b")
    assert key_ll == key_lr


def test_different_shapes_have_different_keys():
    a = pattern_key({(2, 3): "b"}, region("corner_ll"), to_play="b")
    b = pattern_key({(3, 3): "b", (2, 2): "w"}, region("corner_ll"), to_play="b")
    assert a != b


def test_white_to_play_normalizes_colors():
    # 黒番で黒石がある形 == 白番で白石がある形(視点正規化)
    key_b = pattern_key({(2, 3): "b"}, region("corner_ll"), to_play="b")
    key_w = pattern_key({(2, 3): "w"}, region("corner_ll"), to_play="w")
    assert key_b == key_w


def test_stones_outside_region_are_ignored():
    inside_only = pattern_key({(2, 3): "b"}, region("corner_ll"), to_play="b")
    with_outside = pattern_key({(2, 3): "b", (15, 15): "w"},
                               region("corner_ll"), to_play="b")
    assert inside_only == with_outside
