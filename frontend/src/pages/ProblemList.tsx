import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiGet, apiPost } from "../api/client";
import MiniBoard from "../components/MiniBoard";
import type { GenerationStatus, Problem, ProblemPage, SessionStart } from "../types";

const THEME_LABEL: Record<string, string> = { attack: "攻め", defense: "守り" };
const REGION_LABEL: Record<string, string> = { corner: "隅", side: "辺" };
const POLL_MS = 3000;
const PAGE_SIZE = 24;

export default function ProblemList() {
  const [page, setPage] = useState<ProblemPage | null>(null);
  const [offset, setOffset] = useState(0);
  const [theme, setTheme] = useState("");
  const [region, setRegion] = useState("");
  const [band, setBand] = useState("");
  const [status, setStatus] = useState<GenerationStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  const load = useCallback(async () => {
    const params = new URLSearchParams();
    if (theme) params.set("theme", theme);
    if (region) params.set("region", region);
    if (band) params.set("band", band);
    params.set("limit", String(PAGE_SIZE));
    params.set("offset", String(offset));
    try {
      setPage(await apiGet<ProblemPage>(`/api/problems?${params}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [theme, region, band, offset]);

  useEffect(() => { void load(); }, [load]);
  // フィルタ変更時は先頭ページへ
  useEffect(() => { setOffset(0); }, [theme, region, band]);

  // リロード・再訪時に進行中の生成ジョブを復元する
  useEffect(() => {
    apiGet<GenerationStatus>("/api/problems/generate/status")
      .then((s) => { if (s.running) setStatus(s); })
      .catch(() => undefined);
  }, []);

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
      const message = e instanceof Error ? e.message : String(e);
      if (message.includes("実行中")) {
        // 既に走っているジョブに追従する
        setStatus({ running: true, stored: null, error: null });
      } else {
        setError(message);
      }
    }
  };

  const start = async (problemId: number) => {
    try {
      const started = await apiPost<SessionStart>("/api/sessions",
        { problem_id: problemId });
      navigate(`/practice/${started.session_id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const startRandom = async () => {
    try {
      const problem = await apiGet<Problem>("/api/problems/random");
      await start(problem.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const rectOf = (p: Problem) =>
    p.region_coords.split(",").map(Number) as [number, number, number, number];

  return (
    <div>
      <h1>問題一覧</h1>
      <p className="lede">
        実戦の棋譜から抽出した隅・辺の頻出形です。形を選ぶと KataGo との攻防が始まります。
      </p>
      {error && <p className="error">{error}</p>}
      <div className="toolbar">
        <select value={theme} onChange={(e) => setTheme(e.target.value)}
                aria-label="テーマで絞り込み">
          <option value="">テーマ: 全て</option>
          <option value="attack">攻め</option>
          <option value="defense">守り</option>
        </select>
        <select value={region} onChange={(e) => setRegion(e.target.value)}
                aria-label="場所で絞り込み">
          <option value="">場所: 全て</option>
          <option value="corner">隅</option>
          <option value="side">辺</option>
        </select>
        <select value={band} onChange={(e) => setBand(e.target.value)}
                aria-label="難易度で絞り込み">
          <option value="">難易度: 全て</option>
          <option value="easy">低(緩やか)</option>
          <option value="medium">中</option>
          <option value="hard">高(一手勝負)</option>
        </select>
        <button className="primary" onClick={startRandom}>
          ランダムに出題
        </button>
        <button onClick={generate} disabled={status?.running ?? false}>
          {status?.running ? "生成中…" : "棋譜から問題をつくる"}
        </button>
        {status && !status.running && status.stored !== null &&
          <span>{status.stored} 問を生成しました</span>}
        {status?.error && <span className="error">{status.error}</span>}
      </div>
      {page && page.total === 0 && (
        <div className="empty-state">
          <p>問題がありません。</p>
          <p>「棋譜から問題をつくる」を押すと、公開棋譜から頻出形を抽出します(数分かかります)。</p>
        </div>
      )}
      {page && page.total > 0 && (
        <div className="toolbar">
          <span>全 {page.total} 問
            ({offset + 1}–{Math.min(offset + PAGE_SIZE, page.total)} 問目)</span>
          <button onClick={() => setOffset((o) => Math.max(o - PAGE_SIZE, 0))}
                  disabled={offset === 0}>前のページ</button>
          <button onClick={() => setOffset((o) => o + PAGE_SIZE)}
                  disabled={offset + PAGE_SIZE >= page.total}>次のページ</button>
        </div>
      )}
      <ul className="problems">
        {page?.items.map((p) => (
          <li key={p.id}>
            <button className="problem-card" onClick={() => start(p.id)}>
              <MiniBoard sgf={p.sgf} highlightRect={rectOf(p)} />
              <span className="card-title">
                #{p.id} {REGION_LABEL[p.region]}の{THEME_LABEL[p.theme]}
              </span>
              <span className="chips">
                <span className={`chip ${p.theme}`}>{THEME_LABEL[p.theme]}</span>
                <span className="chip">{REGION_LABEL[p.region]}</span>
                <span className="chip">
                  {p.to_play === "b" ? "黒番" : "白番"}
                </span>
                <span className="chip">難易度 {p.difficulty.toFixed(1)}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
