import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { apiGet } from "../api/client";
import Board from "../components/Board";
import ScoreGraph from "../components/ScoreGraph";
import { movesFromSgf } from "../sgf";
import type { ProblemAnalysis, ReviewData } from "../types";

export default function Review() {
  const { sessionId } = useParams();
  const [data, setData] = useState<ReviewData | null>(null);
  const [index, setIndex] = useState(0); // 0 = 出題局面
  const [showPv, setShowPv] = useState(true);
  const [showOwnership, setShowOwnership] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<ReviewData>(`/api/sessions/${sessionId}/review`)
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [sessionId]);

  const baseMoves = useMemo(
    () => (data ? movesFromSgf(data.problem.sgf) : []), [data]);
  if (error) return <p className="error">{error}</p>;
  if (!data) return <p>読み込み中…</p>;

  const toPlay = data.problem.to_play;
  const sessionPlies = data.moves.map((m, i) => ({
    color: (i % 2 === 0 ? toPlay : toPlay === "b" ? "w" : "b") as "b" | "w",
    vertex: m.move,
  }));
  const visible = [...baseMoves, ...sessionPlies.slice(0, index)];
  const stones = visible.filter((m) => m.vertex !== "pass")
    .map((m) => ({ vertex: m.vertex, color: m.color }));

  // i 手目(1-indexed)を打つ「前」の解析 = 最善手比較の根拠
  const prevAnalysis = (i: number): ProblemAnalysis =>
    i <= 1 ? data.problem.analysis : data.moves[i - 2].analysis;
  const selectedMove = index > 0 ? data.moves[index - 1] : null;
  const bestPv = selectedMove && showPv
    ? prevAnalysis(index).candidates[0]?.pv ?? []
    : [];
  const ownership = selectedMove?.analysis.ownership ?? null;

  const points = [
    { label: "開始", scoreLead: data.problem.analysis.score_lead,
      winrate: data.problem.analysis.winrate },
    ...data.moves.map((m) => ({
      label: `${m.move_number}. ${m.move}`,
      scoreLead: m.analysis.score_lead,
      winrate: m.analysis.winrate,
    })),
  ];
  const rect = data.problem.region_coords.split(",").map(Number) as
    [number, number, number, number];
  return (
    <div>
      <h1>振り返り — セッション #{data.session.id}
        {data.session.verdict && `(${data.session.verdict})`}</h1>
      <Board stones={stones} highlightRect={rect}
             lastMove={stones[stones.length - 1]?.vertex}
             pv={showPv && index > 0 ? bestPv.slice(0, 5) : undefined}
             ownership={showOwnership && ownership ? ownership : undefined} />
      <ScoreGraph points={points} selected={index} onSelect={setIndex} />
      <label>
        <input type="checkbox" checked={showPv}
               onChange={(e) => setShowPv(e.target.checked)} />
        最善手の読み筋を表示
      </label>
      <label>
        <input type="checkbox" checked={showOwnership}
               onChange={(e) => setShowOwnership(e.target.checked)} />
        地の帰属(ownership)を表示
      </label>
      <ol>
        {data.moves.map((m, i) => (
          <li key={m.move_number}
              className={index === i + 1 ? "selected" : ""}
              onClick={() => setIndex(i + 1)}
              style={{ cursor: "pointer" }}>
            {m.player === "user" ? "あなた" : "KataGo"} {m.move}
            — 損 {m.point_loss.toFixed(1)} 目
            {m.player === "user" && m.point_loss >= 1 && (
              <span>(最善は {prevAnalysis(i + 1).candidates[0]?.move ?? "—"})</span>
            )}
          </li>
        ))}
      </ol>
      <Link to="/">一覧へ戻る</Link>
    </div>
  );
}
