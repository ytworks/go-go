import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiGet, apiPost } from "../api/client";
import Board from "../components/Board";
import type { MoveResult, SessionResult, SessionState, Stone } from "../types";

export default function Practice() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const [state, setState] = useState<SessionState | null>(null);
  const [stones, setStones] = useState<Stone[]>([]);
  const [lastMove, setLastMove] = useState<string | undefined>(undefined);
  const [moveCount, setMoveCount] = useState(0);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [playError, setPlayError] = useState<string | null>(null);

  // 直接遷移・リロードでもサーバーからセッション状態を復元する
  useEffect(() => {
    let cancelled = false;
    apiGet<SessionState>(`/api/sessions/${sessionId}`)
      .then((loaded) => {
        if (cancelled) return;
        if (loaded.finished) {
          navigate(`/review/${sessionId}`, { replace: true });
          return;
        }
        setState(loaded);
        setStones(loaded.stones);
        setMoveCount(loaded.moves.length);
        setLastMove(loaded.moves[loaded.moves.length - 1]?.move);
      })
      .catch((e) => {
        if (!cancelled) {
          setLoadError(e instanceof Error ? e.message : String(e));
        }
      });
    return () => { cancelled = true; };
  }, [sessionId, navigate]);

  if (loadError) {
    return (
      <p className="error">{loadError} — <Link to="/">一覧へ戻る</Link></p>
    );
  }
  if (!state) return <p>読み込み中…</p>;
  const problem = state.problem;

  const goReview = (result: SessionResult | null) => {
    // justFinished: 感想戦側で結果スタンプ演出を出すためのフラグ
    navigate(`/review/${sessionId}`, { state: { result, justFinished: true } });
  };

  const play = async (vertex: string) => {
    if (busy) return;
    setBusy(true);
    setPlayError(null);
    try {
      const moved = await apiPost<MoveResult>(
        `/api/sessions/${sessionId}/moves`, { move: vertex });
      setStones(moved.stones);
      setLastMove(moved.engine_move ?? vertex);
      setMoveCount((n) => n + (moved.engine_move ? 2 : 1));
      if (moved.finished) {
        goReview(moved.result);
        return;
      }
    } catch (e) {
      // 着手エラーは盤面を保ったままインライン表示する
      setPlayError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const finishNow = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const result = await apiPost<SessionResult>(
        `/api/sessions/${sessionId}/finish`, {});
      goReview(result);
    } catch (e) {
      setPlayError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  const rect = problem.region_coords.split(",").map(Number) as
    [number, number, number, number];
  return (
    <div>
      <div className="page-head">
        <h1>攻防練習 — {problem.region === "corner" ? "隅" : "辺"}の
          {problem.theme === "attack" ? "攻め" : "守り"}
          ({problem.to_play === "b" ? "黒番" : "白番"})</h1>
        <p className="play-note">
          赤枠の{problem.region === "corner" ? "隅" : "辺"}で攻防。
          評価は決着後の感想戦で確認できます。
        </p>
      </div>
      {playError && <p className="error">{playError}</p>}
      <Board stones={stones} highlightRect={rect} lastMove={lastMove}
             onPlay={busy ? undefined : play} />
      <div className="toolbar">
        <span className="move-counter">
          {moveCount === 0 ? "あなたの番です" : `第 ${moveCount} 手`}
        </span>
        {busy && <span className="thinking">KataGo 思考中</span>}
        <button onClick={() => play("pass")} disabled={busy}>パス</button>
        <button className="primary" onClick={finishNow} disabled={busy}>
          終了して感想戦へ
        </button>
        <Link to="/">一覧へ戻る</Link>
      </div>
    </div>
  );
}
