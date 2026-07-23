import { useEffect, useState } from "react";
import { apiGet } from "../api/client";
import LineChart, { type ChartSeries } from "../components/LineChart";
import type { StatRow, TimeseriesRow } from "../types";

const LABEL: Record<string, string> = {
  attack: "攻め", defense: "守り", corner: "隅", side: "辺",
};

const TREND_THEMES = [
  { theme: "attack", name: "攻め", color: "#d22" },
  { theme: "defense", name: "守り", color: "#28b" },
];
const OVERALL = { name: "全体", color: "#333" };
const MIN_TREND_DAYS = 2;

function uniqueDays(rows: TimeseriesRow[]): string[] {
  return [...new Set(rows.map((r) => r.day))].sort();
}

function buildSeries(rows: TimeseriesRow[], days: string[],
                     metric: (r: TimeseriesRow) => number): ChartSeries[] {
  const overallValues = days.map((day) => {
    const dayRows = rows.filter((r) => r.day === day);
    const attempts = dayRows.reduce((sum, r) => sum + r.attempts, 0);
    if (attempts === 0) return null;
    const weighted = dayRows.reduce(
      (sum, r) => sum + metric(r) * r.attempts, 0);
    return weighted / attempts;
  });
  const themed = TREND_THEMES.map((t) => ({
    name: t.name,
    color: t.color,
    values: days.map((day) => {
      const row = rows.find((r) => r.day === day && r.theme === t.theme);
      return row ? metric(row) : null;
    }),
  }));
  return [{ ...OVERALL, values: overallValues }, ...themed];
}

function TrendCharts({ trend }: { trend: TimeseriesRow[] }) {
  const days = uniqueDays(trend);
  if (days.length < MIN_TREND_DAYS) {
    return (
      <p className="empty-state">
        まだ推移を表示できるほどデータがありません。日をまたいで練習すると、ここに上達の推移が表示されます。
      </p>
    );
  }
  return (
    <>
      <h2>平均損(目)の推移</h2>
      <LineChart labels={days}
                 series={buildSeries(trend, days, (r) => r.avg_loss)}
                 formatValue={(v) => `${v.toFixed(1)}目`} />
      <h2>最善率の推移</h2>
      <LineChart labels={days}
                 series={buildSeries(trend, days, (r) => r.best_rate)}
                 formatValue={(v) => `${(v * 100).toFixed(0)}%`} />
    </>
  );
}

export default function Stats() {
  const [rows, setRows] = useState<StatRow[] | null>(null);
  const [trend, setTrend] = useState<TimeseriesRow[] | null>(null);
  const [trendFailed, setTrendFailed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<StatRow[]>("/api/stats").then(setRows)
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
    apiGet<TimeseriesRow[]>("/api/stats/timeseries").then(setTrend)
      .catch(() => setTrendFailed(true));
  }, []);

  if (error) return <p className="error">{error}</p>;
  if (!rows) return <p>読み込み中…</p>;
  if (rows.length === 0) {
    return (
      <div>
        <h1>統計</h1>
        <div className="empty-state">
          <p>まだ記録がありません。</p>
          <p>問題を打って感想戦まで進むと、テーマ別の成績がここに貯まります。</p>
        </div>
      </div>
    );
  }
  return (
    <div>
      <h1>統計</h1>
      {trendFailed && <p className="error">推移データの取得に失敗しました。</p>}
      {trend && <TrendCharts trend={trend} />}
      <h2>テーマ別成績</h2>
      <p className="lede">テーマ別の成績です。平均損が大きい形があなたの弱点です。</p>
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
    </div>
  );
}
