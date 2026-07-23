# ホバー時の半透明石プレビュー 設計

日付: 2026-07-23

## 目的

攻防練習(Practice)ページで、碁盤の空点にマウスオーバーしたとき、
次に打つ石の色を半透明で表示し、着手位置と手番の色を直感的に確認できるようにする。

## 対象範囲

- 対象: `Board` コンポーネント + `Practice` ページ
- 対象外: `Review` ページ(着手不可のため)、`MiniBoard`、タッチ操作向けの特別対応

## 設計(案A: Board 内で hover 状態管理)

### Board.tsx

- `BoardProps` に `hoverColor?: "b" | "w"` を追加。
  未指定または `onPlay` 未指定のときプレビューは無効。
- `useState` で `hoveredVertex: string | null` を保持。
- 既存の透明クリック用 `<rect>`(空点のみ)に
  `onMouseEnter` / `onMouseLeave` を追加して hover 中の交点を更新。
- hover 中の空点に `class="hover-preview"` の `<circle>` を
  石と同じ半径・塗り(黒 `#111` / 白 `#fafafa`)、`opacity 0.5` で描画。
  クリックを妨げないよう `pointerEvents: "none"` を指定し、
  クリック用 rect レイヤーより前に描画する。

### Practice.tsx

- `<Board>` に `hoverColor={problem.to_play}` を渡す
  (ユーザーは常に `to_play` の色を打つ)。
- `busy` 中(KataGo 思考中)は `onPlay` と同様に着手不可のため、
  `hoverColor` も `undefined` にしてプレビューを消す。

## エラー処理

追加の外部入力はなく、既存の型 (`"b" | "w"`) で閉じるため特別な処理は不要。
石がある交点には hover ハンドラを付けず、プレビューも描画しない。

## テスト

`frontend/tests/Board.test.tsx` に追加:

1. 空点に mouseEnter すると半透明石(hover-preview)が hoverColor の色で表示される
2. mouseLeave で消える
3. 石がある交点では表示されない
4. `hoverColor` 未指定なら表示されない

`frontend/tests/Practice.test.tsx` に追加:

5. Practice ページの盤面で hover プレビューが手番色で出る(統合確認)
