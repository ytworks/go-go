import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { apiGet, apiPost } from "../api/client";
import Board from "../components/Board";
import ResultSplash from "../components/ResultSplash";
import ScoreGraph from "../components/ScoreGraph";
import { boardFromMoves } from "../go";
import { movesFromSgf } from "../sgf";
import type { Problem, ProblemAnalysis, ReviewData, SessionStart } from "../types";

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
  const location = useLocation();
  const justFinished =
    (location.state as { justFinished?: boolean } | null)?.justFinished ??
    false;
  const [showSplash, setShowSplash] = useState(justFinished);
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

  const total = data?.moves.length ?? 0;
  const step = useCallback((delta: number) => {
    setIndex((i) => Math.min(Math.max(i + delta, 0), total));
  }, [total]);

  // ← → キーで局面を移動
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
      if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step]);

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
  const moveNumbers = Object.fromEntries(
    sessionPlies.slice(0, index)
      .map((p, i) => [p.vertex, i + 1] as const)
      .filter(([vertex]) => vertex !== "pass"));

  // 表示中の局面そのものの解析。候補手=「これから打つ手」の選択肢
  const currentAnalysis: ProblemAnalysis =
    index === 0 ? data.problem.analysis : data.moves[index - 1].analysis;
  const nextColor: "b" | "w" =
    index % 2 === 0 ? toPlay : toPlay === "b" ? "w" : "b";
  // この局面で実際に打たれた手(最終図では undefined)
  const upcoming = index < total ? data.moves[index] : null;
  const bestPv = showPv ? currentAnalysis.candidates[0]?.pv ?? [] : [];
  const ownership = currentAnalysis.ownership ?? null;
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

  const nextRandom = async () => {
    try {
      const problem = await apiGet<Problem>(
        `/api/problems/random?exclude=${data.problem.id}`);
      const started = await apiPost<SessionStart>("/api/sessions",
        { problem_id: problem.id });
      navigate(`/practice/${started.session_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div>
      {showSplash && data.session.verdict && data.session.total_loss !== null
        && (
        <ResultSplash verdict={data.session.verdict}
                      totalLoss={data.session.total_loss}
                      onDone={() => setShowSplash(false)} />
      )}
      <div className="page-head">
        <h1>感想戦 — セッション #{data.session.id}</h1>
        {data.session.verdict && data.session.total_loss !== null && (
          <p className="result-line">
            結果: <strong>{VERDICT_LABEL[data.session.verdict] ??
              data.session.verdict}</strong>
            (あなたの合計損 {data.session.total_loss.toFixed(1)} 目)
          </p>
        )}
      </div>
      <div className="review-layout">
        <div>
          <Board stones={stones} highlightRect={rect}
                 lastMove={index > 0 ? sessionPlies[index - 1]?.vertex
                   : baseMoves[baseMoves.length - 1]?.vertex}
                 pv={showPv ? bestPv.slice(0, 5) : undefined}
                 pvFirstColor={nextColor}
                 candidates={showCandidates ? candidateMarks : undefined}
                 moveNumbers={moveNumbers}
                 playedMarker={upcoming?.move}
                 ownership={showOwnership && ownership ? ownership : undefined} />
          <div className="board-nav">
            <button onClick={() => setIndex(0)} disabled={index === 0}
                    aria-label="出題図へ">⏮</button>
            <button onClick={() => step(-1)} disabled={index === 0}
                    aria-label="1手戻る">◀</button>
            <span className="move-counter">
              {index < total ? `第 ${index + 1} 手を打つ局面` : "最終図"}
            </span>
            <button onClick={() => step(1)} disabled={index >= total}
                    aria-label="1手進む">▶</button>
            <button onClick={() => setIndex(total)} disabled={index >= total}
                    aria-label="最終図へ">⏭</button>
            <span className="thinking-quiet">←→キーでも動かせます</span>
          </div>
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
        </div>
        <div className="review-side">
          {upcoming ? (
            <div className="move-card">
              <strong>第 {index + 1} 手 —
                {upcoming.player === "user" ? " あなた" : " KataGo"}は
                {upcoming.move} に打った(▲)</strong>
              <span className={lossBadgeClass(upcoming.point_loss)}>
                損 {upcoming.point_loss.toFixed(1)} 目
              </span>
              <p>盤上の色付き数字がこの局面の選択肢です(数字は最善比の損)。
                {upcoming.player === "user" && upcoming.point_loss >= 1 &&
                  best !== undefined && (
                  <> 最善は <strong>{best.move}</strong> でした。</>
                )}
              </p>
            </div>
          ) : (
            <div className="move-card">
              <strong>最終図</strong>
              <p>攻防の結果です。◀ で各手の選択肢に戻れます。</p>
            </div>
          )}
          <ScoreGraph points={points} selected={index} onSelect={setIndex} />
          <ol className="move-list">
            {data.moves.map((m, i) => (
              <li key={m.move_number}
                  className={index === i ? "selected" : ""}
                  onClick={() => setIndex(i)}>
                <span>{m.move_number}.</span>
                <span>{m.player === "user" ? "あなた" : "KataGo"} {m.move}</span>
                <span className={lossBadgeClass(m.point_loss)}>
                  損 {m.point_loss.toFixed(1)} 目
                </span>
              </li>
            ))}
          </ol>
          <div className="toolbar">
            <button className="primary" onClick={nextRandom}>
              次のランダム問題へ
            </button>
            <button onClick={retry}>もう一度打つ</button>
            <Link to="/">一覧へ</Link>
          </div>
        </div>
      </div>
    </div>
  );
}
