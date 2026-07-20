import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiGet, apiPost } from "../api/client";
import Board from "../components/Board";
import ScoreGraph from "../components/ScoreGraph";
import { boardFromMoves } from "../go";
import { movesFromSgf } from "../sgf";
import type { ProblemAnalysis, ReviewData, SessionStart } from "../types";

const VERDICT_LABEL: Record<string, string> = {
  best: "最善", ok: "許容", bad: "失敗",
};

function lossBadgeClass(loss: number): string {
  if (loss >= 3) return "loss-badge bad";
  if (loss >= 1) return "loss-badge ok";
  return "loss-badge";
}

export default function Review() {
  const { sessionId } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState<ReviewData | null>(null);
  const [index, setIndex] = useState(0); // 0 = 出題局面
  const [showCandidates, setShowCandidates] = useState(true);
  const [showPv, setShowPv] = useState(false);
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
  const stones = boardFromMoves(visible);  // アゲハマを正しく除去して再現

  // i 手目(1-indexed)を打つ「前」の解析 = 最善手比較の根拠
  const prevAnalysis = (i: number): ProblemAnalysis =>
    i <= 1 ? data.problem.analysis : data.moves[i - 2].analysis;
  const selectedMove = index > 0 ? data.moves[index - 1] : null;
  const bestPv = selectedMove && showPv
    ? prevAnalysis(index).candidates[0]?.pv ?? []
    : [];
  const ownership = selectedMove?.analysis.ownership ?? null;

  // 表示中の局面そのものの解析(次の一手の候補)
  const currentAnalysis: ProblemAnalysis =
    index === 0 ? data.problem.analysis : data.moves[index - 1].analysis;
  const nextColor: "b" | "w" =
    index % 2 === 0 ? toPlay : toPlay === "b" ? "w" : "b";
  const best = currentAnalysis.candidates[0];
  const candidateMarks = best === undefined ? [] :
    currentAnalysis.candidates.map((c) => ({
      move: c.move,
      loss: Math.max(
        nextColor === "b"
          ? best.score_lead - c.score_lead
          : c.score_lead - best.score_lead,
        0),
    }));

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

  const retry = async () => {
    try {
      const started = await apiPost<SessionStart>("/api/sessions",
        { problem_id: data.problem.id });
      navigate(`/practice/${started.session_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div>
      <h1>感想戦 — セッション #{data.session.id}</h1>
      {data.session.verdict && data.session.total_loss !== null && (
        <p className="result-line">
          結果: <strong>{VERDICT_LABEL[data.session.verdict] ??
            data.session.verdict}</strong>
          (あなたの合計損 {data.session.total_loss.toFixed(1)} 目)
        </p>
      )}
      <div className="review-layout">
        <div>
          <Board stones={stones} highlightRect={rect}
                 lastMove={index > 0 ? sessionPlies[index - 1]?.vertex
                   : baseMoves[baseMoves.length - 1]?.vertex}
                 pv={showPv && index > 0 ? bestPv.slice(0, 5) : undefined}
                 pvFirstColor={index > 0 ? sessionPlies[index - 1].color : "b"}
                 candidates={showCandidates ? candidateMarks : undefined}
                 ownership={showOwnership && ownership ? ownership : undefined} />
          <div>
            <label>
              <input type="checkbox" checked={showCandidates}
                     onChange={(e) => setShowCandidates(e.target.checked)} />
              次の一手の候補を表示
            </label>
            <label>
              <input type="checkbox" checked={showPv}
                     onChange={(e) => setShowPv(e.target.checked)} />
              最善手の読み筋を表示
            </label>
            <label>
              <input type="checkbox" checked={showOwnership}
                     onChange={(e) => setShowOwnership(e.target.checked)} />
              地の帰属を表示
            </label>
          </div>
          <p className="play-note">
            候補の数字は手番側から見た最善比の損(目)。緑=ほぼ最善、
            琥珀=一考、朱=損な手。
          </p>
        </div>
        <div>
          <ScoreGraph points={points} selected={index} onSelect={setIndex} />
          <ol className="move-list">
            {data.moves.map((m, i) => (
              <li key={m.move_number}
                  className={index === i + 1 ? "selected" : ""}
                  onClick={() => setIndex(i + 1)}>
                <span>{m.move_number}.</span>
                <span>{m.player === "user" ? "あなた" : "KataGo"} {m.move}</span>
                <span className={lossBadgeClass(m.point_loss)}>
                  損 {m.point_loss.toFixed(1)} 目
                </span>
                {m.player === "user" && m.point_loss >= 1 && (
                  <span>
                    (最善は {prevAnalysis(i + 1).candidates[0]?.move ?? "—"})
                  </span>
                )}
              </li>
            ))}
          </ol>
        </div>
      </div>
      <div className="toolbar">
        <button className="primary" onClick={retry}>
          もう一度この問題を打つ
        </button>
        <Link to="/">一覧へ戻る</Link>
      </div>
    </div>
  );
}
