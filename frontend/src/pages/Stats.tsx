import { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import type { StatRow } from "../types";

const LABEL: Record<string, string> = {
  attack: "攻め", defense: "守り", corner: "隅", side: "辺",
};

export default function Stats() {
  const [rows, setRows] = useState<StatRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<StatRow[]>("/api/stats").then(setRows)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  }, []);

  if (error) return <p className="error">{error}</p>;
  if (!rows) return <p>読み込み中…</p>;
  if (rows.length === 0) return <p>まだ記録がありません。</p>;
  return (
    <table>
      <thead>
        <tr><th>テーマ</th><th>場所</th><th>回数</th>
            <th>平均損(目)</th><th>最善率</th></tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={`${r.theme}-${r.region}`}>
            <td>{LABEL[r.theme]}</td>
            <td>{LABEL[r.region]}</td>
            <td>{r.attempts}</td>
            <td>{r.avg_loss.toFixed(1)}</td>
            <td>{(r.best_rate * 100).toFixed(0)}%</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
