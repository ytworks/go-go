"""アプリ全体で共有する定数。判定閾値は spec の決定値。"""

BOARD_SIZE = 19

JUDGE_BEST_THRESHOLD = 1.0  # 損失がこの目数未満なら best
JUDGE_OK_THRESHOLD = 3.0    # この目数未満なら ok、以上は bad
