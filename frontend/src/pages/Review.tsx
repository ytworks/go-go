import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { apiGet, apiPost } from "../api/client";
import Board from "../components/Board";
import ResultSplash from "../components/ResultSplash";
import ScoreGraph from "../components/ScoreGraph";
import { boardFromMoves } from "../go";
import { useVariation } from "../hooks/useVariation";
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
  const { variation, cursor, analyzing, error: variationError,
          play, stepForward, stepBack, jumpToLatest, clear } =
    useVariation(sessionId);

  useEffect(() => {
    apiGet<ReviewData>(`/api/sessions/${sessionId}/review`)
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, [sessionId]);

  const total = data?.moves.length ?? 0;
  // 分岐中は分岐内を遷移し、起点からさらに戻ると本譜へ復帰する
  const step = useCallback((delta: number) => {
    if (delta > 0) {
      if (variation !== null) { stepForward(); return; }
      setIndex((i) => Math.min(i + delta, total));
      return;
    }
    if (variation !== null && stepBack()) return;
    setIndex((i) => Math.max(i + delta, 0));
  }, [total, variation, stepForward, stepBack]);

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
  const colorAt = (n: number): "b" | "w" =>
    n % 2 === 0 ? toPlay : toPlay === "b" ? "w" : "b";
  const sessionPlies = data.moves.map((m, i) => ({
    color: colorAt(i), vertex: m.move,
  }));
  const inBranch = variation !== null;
  const mainIndex = inBranch ? variation.baseIndex : index;
  const branchMoves = inBranch ? variation.moves.slice(0, cursor) : [];
  const branchPlies = branchMoves.map((vertex, i) => ({
    color: colorAt(mainIndex + i), vertex,
  }));
  const visible = [...baseMoves, ...sessionPlies.slice(0, mainIndex),
                   ...branchPlies];
  const stones = boardFromMoves(visible);  // アゲハマを正しく除去して再現
  const moveNumbers = Object.fromEntries(
    (inBranch
      ? branchMoves.map((vertex, i) => [vertex, i + 1] as const)
      : sessionPlies.slice(0, index)
          .map((p, i) => [p.vertex, i + 1] as const))
      .filter(([vertex]) => vertex !== "pass"));

  // 表示中の局面そのものの解析。候補手=「これから打つ手」の選択肢
  const currentAnalysis: ProblemAnalysis =
    inBranch && cursor > 0 ? variation.analyses[cursor - 1]
      : mainIndex === 0 ? data.problem.analysis
        : data.moves[mainIndex - 1].analysis;
  const nextColor: "b" | "w" = colorAt(mainIndex + branchMoves.length);
  // この局面で実際に打たれた手(分岐中・最終図では null)
  const upcoming = !inBranch && index < total ? data.moves[index] : null;
  const lastVertex =
    branchMoves.length > 0 ? branchMoves[branchMoves.length - 1]
      : mainIndex > 0 ? sessionPlies[mainIndex - 1]?.vertex
        : baseMoves[baseMoves.length - 1]?.vertex;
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
          {variationError && <p className="error">{variationError}</p>}
          <Board stones={stones}
                 lastMove={lastVertex}
                 pv={showPv ? bestPv.slice(0, 5) : undefined}
                 pvFirstColor={nextColor}
                 candidates={showCandidates ? candidateMarks : undefined}
                 moveNumbers={moveNumbers}
                 playedMarker={upcoming?.move}
                 ownership={showOwnership && ownership ? ownership : undefined}
                 onPlay={analyzing ? undefined
                   : (vertex) => { void play(vertex, index); }}
                 hoverColor={analyzing ? undefined : nextColor} />
          <div className="board-nav">
            <button onClick={() => { clear(); setIndex(0); }}
                    disabled={index === 0 && !inBranch}
                    aria-label="出題図へ">⏮</button>
            <button onClick={() => step(-1)}
                    disabled={index === 0 && !inBranch}
                    aria-label="1手戻る">◀</button>
            <span className="move-counter">
              {inBranch
                ? cursor === 0 ? "検討中 — 分岐起点"
                  : `検討中 — 分岐 ${cursor} 手目`
                : index < total ? `第 ${index + 1} 手を打つ局面` : "最終図"}
            </span>
            <button onClick={() => step(1)}
                    disabled={inBranch
                      ? cursor >= variation.moves.length : index >= total}
                    aria-label="1手進む">▶</button>
            <button onClick={() => inBranch ? jumpToLatest()
                      : setIndex(total)}
                    disabled={inBranch
                      ? cursor >= variation.moves.length : index >= total}
                    aria-label="最終図へ">⏭</button>
            {inBranch && <button onClick={clear}>分岐を終了</button>}
            {analyzing && <span className="thinking">KataGo 解析中</span>}
            <span className="thinking-quiet">
              盤クリックで試し打ち・←→キーで移動
            </span>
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
          {inBranch ? (
            <div className="move-card">
              <strong>分岐で試し打ち中(本譜 {mainIndex} 手目から)</strong>
              <p>盤をクリックすると続きを打てます(手番は交互)。
                ◀▶ は分岐内を移動し、起点からさらに ◀ で本譜へ戻ります。</p>
            </div>
          ) : upcoming ? (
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
          <ScoreGraph points={points} selected={mainIndex}
                      onSelect={(i) => { clear(); setIndex(i); }} />
          <ol className="move-list">
            {data.moves.map((m, i) => (
              <li key={m.move_number}
                  className={index === i && !inBranch ? "selected" : ""}
                  onClick={() => { clear(); setIndex(i); }}>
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
