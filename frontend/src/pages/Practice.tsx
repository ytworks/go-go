import { useMemo, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { apiPost } from "../api/client";
import Board from "../components/Board";
import { movesFromSgf, type SgfMove } from "../sgf";
import type { MoveResult, SessionStart } from "../types";

const VERDICT_LABEL: Record<string, string> = {
  best: "最善", ok: "許容", bad: "失敗",
};

export default function Practice() {
  const { sessionId } = useParams();
  const started = useLocation().state as SessionStart | null;
  const [plies, setPlies] = useState<SgfMove[]>([]);
  const [feedback, setFeedback] = useState<MoveResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const problem = started?.problem;
  const baseMoves = useMemo(
    () => (problem ? movesFromSgf(problem.sgf) : []), [problem]);
  if (!problem) {
    return <p>セッション情報がありません。<Link to="/">一覧へ戻る</Link></p>;
  }

  const allMoves = [...baseMoves, ...plies];
  const stones = allMoves.filter((m) => m.vertex !== "pass")
    .map((m) => ({ vertex: m.vertex, color: m.color }));
  const lastResult = feedback[feedback.length - 1];
  const finished = lastResult?.finished ?? false;
  const colorAt = (n: number): "b" | "w" =>
    n % 2 === 0 ? problem.to_play : problem.to_play === "b" ? "w" : "b";

  const play = async (vertex: string) => {
    if (busy || finished) return;
    setBusy(true);
    setError(null);
    try {
      const result = await apiPost<MoveResult>(
        `/api/sessions/${sessionId}/moves`, { move: vertex });
      const added: SgfMove[] = [{ color: colorAt(plies.length), vertex }];
      if (result.engine_move) {
        added.push({ color: colorAt(plies.length + 1),
                     vertex: result.engine_move });
      }
      setPlies((prev) => [...prev, ...added]);
      setFeedback((prev) => [...prev, result]);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const rect = problem.region_coords.split(",").map(Number) as
    [number, number, number, number];
  return (
    <div>
      <h1>攻防練習 — {problem.region === "corner" ? "隅" : "辺"}の
        {problem.theme === "attack" ? "攻め" : "守り"}
        ({problem.to_play === "b" ? "黒番" : "白番"})</h1>
      {error && <p className="error">{error}</p>}
      <Board stones={stones} highlightRect={rect}
             lastMove={stones[stones.length - 1]?.vertex}
             onPlay={busy || finished ? undefined : play} />
      {busy && <p>KataGo 思考中…</p>}
      <ol>
        {feedback.map((f, i) => (
          <li key={i}>
            {f.user_move.move}: 損 {f.user_move.point_loss.toFixed(1)} 目
            ({VERDICT_LABEL[f.user_move.verdict]})
            {f.engine_move && ` → 応手 ${f.engine_move}`}
          </li>
        ))}
      </ol>
      {finished && lastResult?.result && (
        <p>
          決着: 合計損 {lastResult.result.total_loss.toFixed(1)} 目
          ({VERDICT_LABEL[lastResult.result.verdict]})
          — <Link to={`/review/${sessionId}`}>振り返りを見る</Link>
        </p>
      )}
    </div>
  );
}
