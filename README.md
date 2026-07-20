# go-go — 囲碁 隅・辺攻防トレーナー

実戦頻出の隅・辺の形を KataGo 相手に攻防練習し、目数損ベースで振り返れる
ローカル Web アプリ。

## 起動

    docker compose up --build

- アプリ: http://localhost:3000
- API: http://localhost:8000/api/health

## 使い方

1. 初回起動時に同梱データセット(実戦から生成した問題)が自動で取り込まれます。
   追加したい場合は「棋譜から問題をつくる」で公開棋譜(OGS)から自動生成
2. 問題カード(局面サムネイル付き)を選んで、赤枠の隅/辺で攻め/守りの攻防。
   練習中は評価は表示されません
3. 決着後の「感想戦」で各手の目数損・候補手(色分き損表示)・最善手 PV・
   地の帰属(ownership)を確認
4. 「対局履歴」から過去の感想戦にいつでも戻れる。「統計」で弱点を確認

## 問題データセットの再構築

    docker compose run --rm \
      -v "$(pwd)/backend/scripts:/app/scripts" \
      -v "$(pwd)/backend/data:/app/data" \
      backend python /app/scripts/build_dataset.py --target 1000

## 開発

    cd backend && python -m pytest tests/ --cov=app   # backend テスト
    cd frontend && npm test                            # frontend テスト

E2E(`docker compose up -d` で起動しておくこと):

    docker compose cp e2e/seed.py backend:/tmp/seed.py
    docker compose exec -e PYTHONPATH=/app backend python /tmp/seed.py
    cd e2e && npx playwright test
