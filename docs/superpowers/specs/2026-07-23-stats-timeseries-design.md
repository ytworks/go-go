# 統計ページ 時系列推移 設計

日付: 2026-07-23
ステータス: 承認済み

## 目的

統計ページで上達の変化が見えるように、日ごとの成績推移(平均損・最善率)を
折れ線グラフで表示する。

## 背景 / 現状

- 統計ページ(`frontend/src/pages/Stats.tsx`)はテーマ×場所の集計テーブルのみ。
- `sessions` テーブルに `finished_at`・`total_loss`・`verdict` が記録済みで、
  時系列データは既に存在する。スキーマ変更・新規記録は不要。

## 要件

- 指標: 平均損(目)の推移、最善率の推移(2つのグラフ)。
- 系列: 「全体」「攻め」「守り」の3系列。全体は回数(attempts)による重み付け平均。
- 粒度: 日ごと(`date(finished_at, 'localtime')`)。
- チャートは依存追加なしの自前 SVG 折れ線。
- 既存のテーマ別テーブルはグラフの下に残す。
- データが1日分以下の場合はグラフの代わりに案内文を表示。

## 設計

### バックエンド

- `app/db.py` に `stats_timeseries(conn) -> list[dict]` を追加。
  - `finished_at IS NOT NULL` のセッションを
    日(`date(finished_at, 'localtime')`)× テーマで集計。
  - 各行: `day`, `theme`, `attempts`, `avg_loss`, `best_rate`。
  - `day` 昇順で返す。
- `app/api/stats.py` に `GET /api/stats/timeseries` を追加。
  既存と同じ envelope(`ok(...)`)形式。

### フロントエンド

- `src/components/LineChart.tsx` を新規作成。
  - props: 系列の配列(名前・色・点列)、X軸ラベル(日付)、Y値フォーマッタ。
  - SVG で折れ線+軸+凡例を描画。点にホバーで値をタイトル表示(SVG `<title>`)。
  - 系列内の欠損日(その日にその系列のデータがない)は線を繋がず点を打つ。
- `src/pages/Stats.tsx`:
  - `/api/stats/timeseries` を追加取得。
  - 「平均損(目)の推移」「最善率の推移」の2グラフを表に先行して表示。
  - 全体系列はフロントで attempts による重み付け平均を計算。
  - ユニークな日が2日未満ならグラフの代わりに
    「まだ推移を表示できるほどデータがありません。」を表示。

### エラー処理

- API 失敗時は既存パターンどおりエラーメッセージを表示。
- timeseries の取得失敗は既存テーブル部の表示を妨げない。

## テスト

- pytest: `stats_timeseries` の集計(複数日・複数テーマ・未完了セッション除外)。
- pytest: `/api/stats/timeseries` の envelope と内容。
- vitest: `LineChart` の描画(系列数・凡例・空データ)。
- vitest: Stats ページ(グラフ表示、データ不足時の案内文、テーブル併存)。

## 対象外 (YAGNI)

- 週次切替、移動平均、テーマ×場所の4系列分割、期間フィルタ。
