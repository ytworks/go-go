import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiGet, apiPost } from "../api/client";
import type { GenerationStatus, Problem, SessionStart } from "../types";

const THEME_LABEL: Record<string, string> = { attack: "攻め", defense: "守り" };
const REGION_LABEL: Record<string, string> = { corner: "隅", side: "辺" };
const POLL_MS = 3000;

export default function ProblemList() {
  const [problems, setProblems] = useState<Problem[] | null>(null);
  const [theme, setTheme] = useState("");
  const [region, setRegion] = useState("");
  const [status, setStatus] = useState<GenerationStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  const load = useCallback(async () => {
    const params = new URLSearchParams();
    if (theme) params.set("theme", theme);
    if (region) params.set("region", region);
    const query = params.toString() ? `?${params}` : "";
    try {
      setProblems(await apiGet<Problem[]>(`/api/problems${query}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [theme, region]);

  useEffect(() => { void load(); }, [load]);

  useEffect(() => {
    if (!status?.running) return;
    const timer = setInterval(async () => {
      try {
        const next = await apiGet<GenerationStatus>(
          "/api/problems/generate/status");
        setStatus(next);
        if (!next.running) void load();
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [status?.running, load]);

  const generate = async () => {
    try {
      await apiPost("/api/problems/generate", {});
      setStatus({ running: true, stored: null, error: null });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const start = async (problemId: number) => {
    try {
      const started = await apiPost<SessionStart>("/api/sessions",
        { problem_id: problemId });
      navigate(`/practice/${started.session_id}`, { state: started });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div>
      <h1>問題一覧</h1>
      {error && <p className="error">{error}</p>}
      <div className="toolbar">
        <select value={theme} onChange={(e) => setTheme(e.target.value)}>
          <option value="">テーマ: 全て</option>
          <option value="attack">攻め</option>
          <option value="defense">守り</option>
        </select>
        <select value={region} onChange={(e) => setRegion(e.target.value)}>
          <option value="">場所: 全て</option>
          <option value="corner">隅</option>
          <option value="side">辺</option>
        </select>
        <button onClick={generate} disabled={status?.running ?? false}>
          {status?.running ? "生成中…" : "棋譜から問題を生成"}
        </button>
        {status && !status.running && status.stored !== null &&
          <span>{status.stored} 問を生成しました</span>}
        {status?.error && <span className="error">{status.error}</span>}
      </div>
      {problems && problems.length === 0 && (
        <p>問題がありません。「棋譜から問題を生成」を押してください。</p>
      )}
      <ul className="problems">
        {problems?.map((p) => (
          <li key={p.id}>
            <button onClick={() => start(p.id)}>
              #{p.id} {REGION_LABEL[p.region]}の{THEME_LABEL[p.theme]}
              (難易度 {p.difficulty.toFixed(1)} /
              {p.to_play === "b" ? " 黒番" : " 白番"})
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
