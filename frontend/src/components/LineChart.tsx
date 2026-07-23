export interface ChartSeries {
  name: string;
  color: string;
  values: (number | null)[];
}

interface LineChartProps {
  labels: string[];
  series: ChartSeries[];
  formatValue: (v: number) => string;
}

const W = 560;
const H = 200;
const PAD_X = 44;
const PAD_Y = 22;

type SegmentPoint = { index: number; value: number };

function toSegments(values: (number | null)[]): SegmentPoint[][] {
  const segments: SegmentPoint[][] = [];
  let current: SegmentPoint[] = [];
  values.forEach((value, index) => {
    if (value === null) {
      if (current.length > 0) segments.push(current);
      current = [];
      return;
    }
    current = [...current, { index, value }];
  });
  if (current.length > 0) segments.push(current);
  return segments;
}

export default function LineChart({ labels, series, formatValue }: LineChartProps) {
  if (labels.length === 0) return null;
  const allValues = series.flatMap((s) =>
    s.values.filter((v): v is number => v !== null));
  if (allValues.length === 0) return null;
  const rawMin = Math.min(...allValues);
  const rawMax = Math.max(...allValues);
  const margin = (rawMax - rawMin) * 0.1 || 0.5;
  const min = rawMin - margin;
  const max = rawMax + margin;
  const x = (i: number) =>
    PAD_X + (i * (W - PAD_X * 2)) / Math.max(labels.length - 1, 1);
  const y = (v: number) =>
    H - PAD_Y - ((v - min) * (H - PAD_Y * 2)) / (max - min);
  const xTicks = labels.length > 1 ? [0, labels.length - 1] : [0];
  return (
    <div>
      <div style={{ display: "flex", gap: "1em", fontSize: "0.85em" }}>
        {series.map((s) => (
          <span key={s.name}>
            <span style={{ color: s.color }}>●</span> {s.name}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W }}>
        <line x1={PAD_X} y1={H - PAD_Y} x2={W - PAD_X} y2={H - PAD_Y}
              stroke="#ccc" />
        <line x1={PAD_X} y1={PAD_Y} x2={PAD_X} y2={H - PAD_Y} stroke="#ccc" />
        <text x={PAD_X - 6} y={y(rawMax) + 4} textAnchor="end"
              fontSize={11} fill="#666">{formatValue(rawMax)}</text>
        <text x={PAD_X - 6} y={y(rawMin) + 4} textAnchor="end"
              fontSize={11} fill="#666">{formatValue(rawMin)}</text>
        {xTicks.map((i) => (
          <text key={i} x={x(i)} y={H - PAD_Y + 14} textAnchor="middle"
                fontSize={11} fill="#666">{labels[i]}</text>
        ))}
        {series.map((s) => (
          <g key={s.name}>
            {toSegments(s.values).map((seg, gi) => (
              <polyline
                key={gi}
                points={seg.map((p) => `${x(p.index)},${y(p.value)}`).join(" ")}
                fill="none" stroke={s.color} strokeWidth={2} />
            ))}
            {s.values.map((v, i) => v === null ? null : (
              <circle key={i} className="marker" cx={x(i)} cy={y(v)} r={3.5}
                      fill="#fff" stroke={s.color} strokeWidth={2}>
                <title>{`${labels[i]} ${s.name}: ${formatValue(v)}`}</title>
              </circle>
            ))}
          </g>
        ))}
      </svg>
    </div>
  );
}
