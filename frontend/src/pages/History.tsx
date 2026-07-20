import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiGet } from "../api/client";

interface HistoryRow {
  id: number;
  problem_id: number;
  started_at: string;
  finished_at: string | null;
  total_loss: number | null;
  verdict: string | null;
  region: string;
  theme: string;
  difficulty: number;
  to_play: string;
}

const VERDICT_LABEL: Record<string, string> = {
  best: "最善", ok: "許容", bad: "失敗",
};
const LABEL: Record<string, string> = {
  attack: "攻め", defense: "守り", corner: "隅", side: "辺",
};

export default function History() {
  const [rows, setRows] = useState<HistoryRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<HistoryRow[]>("/api/sessions").then(setRows)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  if (error) return <p className="error">{error}</p>;
  if (!rows) return <p>読み込み中…</p>;
  if (rows.length === 0) {
    return (
      <div>
        <h1>対局履歴</h1>
        <div className="empty-state">
          <p>まだ対局がありません。問題一覧から始めてください。</p>
        </div>
      </div>
    );
  }
  return (
    <div>
      <h1>対局履歴</h1>
      <p className="lede">過去のセッションの感想戦にいつでも戻れます。</p>
      <table>
        <thead>
          <tr><th>#</th><th>問題</th><th>結果</th><th>合計損</th><th></th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.id}</td>
              <td>#{r.problem_id} {LABEL[r.region]}の{LABEL[r.theme]}</td>
              <td>{r.verdict
                ? (VERDICT_LABEL[r.verdict] ?? r.verdict)
                : "対局中"}</td>
              <td>{r.total_loss !== null
                ? `${r.total_loss.toFixed(1)} 目` : "—"}</td>
              <td>
                {r.finished_at
                  ? <Link to={`/review/${r.id}`}>感想戦</Link>
                  : <Link to={`/practice/${r.id}`}>再開</Link>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
