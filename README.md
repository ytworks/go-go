# go-go — 囲碁 隅・辺攻防トレーナー

実戦頻出の隅・辺の形を KataGo 相手に攻防練習し、目数損ベースで振り返れる
ローカル Web アプリ。

## 起動

    docker compose up --build

- アプリ: http://localhost:3000
- API: http://localhost:8000/api/health

## 使い方

1. 「棋譜から問題を生成」で公開棋譜(OGS)から問題を自動生成(初回は数分)
2. 問題を選んで出題領域(赤枠)で攻め/守りの攻防
3. 決着後「振り返り」で各手の目数損・最善手 PV・ownership を確認
4. 「統計」でテーマ別の弱点を確認

## 開発

    cd backend && python -m pytest tests/ --cov=app   # backend テスト
    cd frontend && npm test                            # frontend テスト

E2E(`docker compose up -d` で起動しておくこと):

    docker compose cp e2e/seed.py backend:/tmp/seed.py
    docker compose exec -e PYTHONPATH=/app backend python /tmp/seed.py
    cd e2e && npx playwright test
