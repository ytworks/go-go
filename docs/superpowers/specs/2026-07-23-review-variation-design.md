# 検討モードの分岐検討(別ルート試打)設計

日付: 2026-07-23

## 目的

感想戦(Review)ページで、表示中の局面から任意の場所に石を打って
別ルートを検討できるようにする。打った後もその局面の候補手
(KataGo 解析)が表示され、左右ボタンで分岐内を行き来できる。

## 要件

- 盤クリックで分岐開始。相手の手も自分で打つ(手番は交互に切替)。
- 打った直後に新しい局面の候補手・読み筋・地の帰属を表示する。
- ◀▶ ボタン(および ←→ キー)は分岐中は分岐内を遷移する。
  分岐起点まで戻った状態でさらに ◀ で分岐を破棄して本譜へ復帰。
- 分岐はページを離れると消える(保存しない)。

## 設計(案A: ステートレス解析 API + フロント側分岐管理)

### バックエンド

`POST /api/sessions/{session_id}/analyze`

リクエスト: `{ "base_index": int, "branch": ["D4", ...] }`

- `base_index`: 本譜(セッションの手)の何手目までを土台にするか(0〜手数)。
- `branch`: 分岐の着手列(GTP 形式)。手番は本譜の続きから交互。

レスポンス(保存済み解析と同じ形):

```json
{ "score_lead": 1.2, "winrate": 0.55,
  "candidates": [{"move": "D4", "score_lead": 1.0,
                   "winrate": 0.54, "visits": 30, "pv": ["D4", "C3"]}],
  "ownership": [ ... 361 個 ... ] }
```

実装: `PracticeService.analyze_variation(session_id, base_index, branch)`

- 出題 SGF の石 + 本譜 `base_index` 手 + 分岐手を再構築し、
  `engine.analyze(..., include_ownership=True)` で解析して snapshot を返す。
- 既存 `_move_lock` で直列化(エンジンは並行アクセス不可)。
- 終了済みセッションでも解析可能(感想戦で使うため)。

エラー処理:

- セッションなし → 404
- `base_index` 範囲外・着点の重複・形式不正 → 400(ValueError)
- KataGo 非合法手エラー → 400、その他エンジン障害 → 502
- `branch` は 1〜32 手に制限(暴走防止)

### フロントエンド

#### useVariation フック(`src/hooks/useVariation.ts`)

分岐状態と遷移を一元管理する。Review.tsx の肥大化を防ぐ。

状態: `{ baseIndex: number, moves: string[], analyses: ProblemAnalysis[] } | null`
と `cursor`(0=分岐起点、n=分岐 n 手目表示)、`analyzing`(解析中)、
`analyzeError`。

操作:

- `play(vertex, mainIndex)` — 分岐外なら `baseIndex=mainIndex` で分岐開始。
  分岐中は `cursor` から先を切り捨てて着手。API を呼び、成功したら
  moves/analyses に追加して cursor を進める。失敗したら状態を変えず
  エラー表示。解析中の追加クリックは無視。
- `stepForward()` — `cursor < moves.length` なら cursor+1 で真を返す。
  分岐末尾なら偽(呼び出し側は何もしない)。
- `stepBack()` — `cursor > 0` なら cursor-1 で真。cursor=0 なら分岐を
  破棄して偽を返す(呼び出し側が本譜の `baseIndex` から -1 する)。
- `jumpToLatest()` — cursor を分岐末尾へ。
- `clear()` — 分岐破棄。

#### Review.tsx の変更

- `Board` に `onPlay`(分岐着手)と `hoverColor`(次の手番色)を渡す。
  解析中は両方 undefined(クリック・プレビュー無効)。
- 表示局面 = 本譜 index 手 + 分岐 cursor 手。分岐の石には 1〜n の
  手数番号を表示(分岐中は本譜の番号ではなく分岐の番号のみ)。
- 表示解析 = 分岐中(cursor>0)は `analyses[cursor-1]`、それ以外は既存の
  本譜解析。候補手マーク・PV・ownership は既存ロジックをそのまま使う。
- ナビゲーション:
  - ▶ / →: 分岐中は `stepForward()`、分岐外は本譜 +1。
  - ◀ / ←: 分岐中は `stepBack()`、偽が返ったら本譜 -1。
  - ⏭: 分岐中は `jumpToLatest()`、分岐外は最終図へ。
  - ⏮・手順リスト・グラフのクリック: `clear()` して本譜へ。
- 分岐中の表示: 手数カウンタに「検討中 分岐 n 手目」、
  「分岐を終了」ボタン、解析中は「KataGo 解析中…」を表示。
- 分岐中の右パネルの手カード(第 n 手 — あなたは…)は非表示にし、
  代わりに検討中である旨の簡単なカードを出す。

#### 型(types.ts)

`ProblemAnalysis` を流用(レスポンスが同形のため追加型は不要)。

## テスト

バックエンド(`backend/tests/`):

1. 正常系: 分岐 1 手で解析結果(candidates 付き)が返る
2. base_index 範囲外 → 400
3. 既に石がある点 → 400
4. branch 手数超過(33 手)→ 400
5. セッションなし → 404

フロントエンド(`frontend/tests/`):

6. useVariation: play で分岐開始・cursor 遷移・切り捨て打ち直し・
   stepBack が起点で偽を返し破棄されること
7. Review 統合: 盤クリック → fetch が呼ばれ分岐の石と候補手が表示される
8. Review 統合: 分岐中の ◀▶ が分岐内を遷移し、起点からの ◀ で本譜へ戻る
