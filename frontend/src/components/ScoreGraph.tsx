export interface GraphPoint {
  label: string;
  scoreLead: number;
  winrate: number;
}

interface ScoreGraphProps {
  points: GraphPoint[];
  selected: number;
  onSelect: (index: number) => void;
}

const W = 560;
const H = 160;
const PAD = 30;

export default function ScoreGraph({ points, selected, onSelect }: ScoreGraphProps) {
  if (points.length === 0) return null;
  const leads = points.map((p) => p.scoreLead);
  const min = Math.min(...leads, 0) - 1;
  const max = Math.max(...leads, 0) + 1;
  const x = (i: number) =>
    PAD + (i * (W - PAD * 2)) / Math.max(points.length - 1, 1);
  const y = (v: number) => H - PAD - ((v - min) * (H - PAD * 2)) / (max - min);
  const wr = (v: number) => H - PAD - v * (H - PAD * 2);
  const line = points.map((p, i) => `${x(i)},${y(p.scoreLead)}`).join(" ");
  const wrLine = points.map((p, i) => `${x(i)},${wr(p.winrate)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W }}>
      <line x1={PAD} y1={y(0)} x2={W - PAD} y2={y(0)}
            stroke="#999" strokeDasharray="4 4" />
      <polyline points={wrLine} fill="none" stroke="#9bd" strokeWidth={1.5} />
      <polyline points={line} fill="none" stroke="#d22" strokeWidth={2} />
      {points.map((p, i) => (
        <circle key={i} className="marker" cx={x(i)} cy={y(p.scoreLead)}
                r={i === selected ? 7 : 5}
                fill={i === selected ? "#d22" : "#fff"}
                stroke="#d22" style={{ cursor: "pointer" }}
                onClick={() => onSelect(i)}>
          <title>{`${p.label}: 黒リード ${p.scoreLead.toFixed(1)}目`}</title>
        </circle>
      ))}
    </svg>
  );
}
