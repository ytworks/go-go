"""問題データセットを構築する(backend コンテナ内で実行)。

OGS から高段者対局を段階的に取得し、品質フィルタを通った問題が
target 件に達するまで生成して JSON.gz にエクスポートする。

使い方(リポジトリ直下):
  docker compose run --rm \
    -v "$(pwd)/backend/scripts:/app/scripts" \
    -v "$(pwd)/backend/data:/app/data" \
    backend python /app/scripts/build_dataset.py --target 1000
"""
import argparse
import logging
import os
import shlex
import sys
import time

import httpx

sys.path.insert(0, "/app")

from app import db  # noqa: E402
from app.katago.engine import KatagoEngine  # noqa: E402
from app.problems.generator import generate_problems  # noqa: E402
from app.problems.seed import export_problems  # noqa: E402
from app.sgf.fetcher import fetch_and_store  # noqa: E402

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("build_dataset")

FETCH_CHUNK = 500          # 1 回の fetch_and_store で狙う新規対局数
GAMES_PER_PROBLEM = 2.5    # 経験値: 1 問あたり必要な対局数(通過率 ~35%)
DEFAULT_KATAGO_CMD = ("katago analysis -config /app/katago/analysis.cfg"
                      " -model /app/katago/model.bin.gz")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=1000)
    parser.add_argument("--visits", type=int, default=80)
    # 序盤(定石直後)プロファイル用: 対象手数範囲と最低難易度
    parser.add_argument("--min-move", type=int, default=None)
    parser.add_argument("--max-move", type=int, default=None)
    parser.add_argument("--min-difficulty", type=float, default=0.0)
    # ビルド DB は data/ に置き、中断しても取得済み棋譜・生成済み問題を再利用する
    parser.add_argument("--db", default="/app/data/dataset_build.db")
    parser.add_argument("--out", default="/app/data/problems_seed.json.gz")
    args = parser.parse_args()

    conn = db.get_conn(args.db)
    games_needed = int(args.target * GAMES_PER_PROBLEM)

    # フェーズ 1: 供給が尽きるか必要数に達するまで棋譜を取得
    with httpx.Client(base_url="https://online-go.com",
                      timeout=30.0) as client:
        while len(db.list_source_games(conn)) < games_needed:
            have_games = len(db.list_source_games(conn))
            logger.info("fetching games: %d / %d", have_games, games_needed)
            fetched = fetch_and_store(
                conn, client,
                limit=min(FETCH_CHUNK, games_needed - have_games))
            logger.info("fetched %d new games", fetched)
            if fetched == 0:
                logger.warning("game supply exhausted at %d games",
                               len(db.list_source_games(conn)))
                break

    # フェーズ 2: 品質フィルタを通る問題を target 件まで生成
    engine = KatagoEngine.from_command(
        shlex.split(os.environ.get("KATAGO_CMD", DEFAULT_KATAGO_CMD)),
        timeout_sec=120.0)
    try:
        have = len(db.list_problems(conn))
        start = time.time()
        stored = generate_problems(conn, engine,
                                   max_problems=args.target - have,
                                   visits=args.visits,
                                   min_move=args.min_move,
                                   max_move=args.max_move,
                                   min_difficulty=args.min_difficulty)
        logger.info("generated %d problems in %.0fs", stored,
                    time.time() - start)
    finally:
        engine.close()

    total = len(db.list_problems(conn))
    exported = export_problems(conn, args.out)
    logger.info("done: %d problems generated, %d exported to %s",
                total, exported, args.out)
    if total < args.target:
        logger.warning("SHORTFALL: target %d, got %d", args.target, total)


if __name__ == "__main__":
    main()
