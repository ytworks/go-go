import { useState } from "react";

const SIZE = 19;
const CELL = 30;
const MARGIN = 40;
const BOARD_PX = MARGIN * 2 + CELL * (SIZE - 1);
const GTP_COLS = "ABCDEFGHJKLMNOPQRST";
const STAR_POINTS = [3, 9, 15];

export function gtpToXy(vertex: string): { x: number; y: number } {
  const x = GTP_COLS.indexOf(vertex[0].toUpperCase());
  const row = parseInt(vertex.slice(1), 10) - 1;
  return { x, y: SIZE - 1 - row };
}

export function xyToGtp(x: number, y: number): string {
  return `${GTP_COLS[x]}${SIZE - y}`;
}

const px = (n: number) => MARGIN + n * CELL;

export interface CandidateMark {
  move: string;
  /** 手番側から見た最善比の目数損 */
  loss: number;
}

export interface BoardProps {
  stones: { vertex: string; color: "b" | "w" }[];
  lastMove?: string;
  pv?: string[];
  /** PV の 1 手目を打つ側の色(省略時は黒) */
  pvFirstColor?: "b" | "w";
  /** 候補手マーク(検討モード用) */
  candidates?: CandidateMark[];
  /** 石に重ねる手数番号(検討モード用)。vertex → 手数 */
  moveNumbers?: Record<string, number>;
  /** この局面で実際に打たれた点(候補手との比較用の ▲ マーカー) */
  playedMarker?: string;
  ownership?: number[];
  onPlay?: (vertex: string) => void;
  /** 空点ホバー時に半透明で表示する石の色(着手可能なときのみ指定) */
  hoverColor?: "b" | "w";
}

function candidateColor(loss: number): string {
  if (loss < 0.5) return "#2e7d55";   // ほぼ最善: 松green
  if (loss < 2) return "#b8860b";     // 一考: 琥珀
  return "#b93a26";                    // 損な手: 朱
}

const LINES = Array.from({ length: SIZE }, (_, i) => i);

export default function Board({
  stones, lastMove, pv, pvFirstColor = "b", candidates,
  moveNumbers, playedMarker, ownership, onPlay, hoverColor,
}: BoardProps) {
  const occupied = new Set(stones.map((s) => s.vertex));
  const [hoveredVertex, setHoveredVertex] = useState<string | null>(null);
  const showPreview =
    hoverColor !== undefined && hoveredVertex !== null &&
    !occupied.has(hoveredVertex);

  return (
    <svg viewBox={`0 0 ${BOARD_PX} ${BOARD_PX}`} className="board"
         style={{ background: "#e3b96f" }}>
      {ownership && LINES.map((y) => LINES.map((x) => {
        {/* KataGo の ownership は左上(表示 y=0)起点の row-major */}
        const value = ownership[y * SIZE + x];
        if (value === undefined || Math.abs(value) < 0.2) return null;
        const fill = value > 0 ? "#000" : "#fff";
        return (
          <rect key={`o${x}-${y}`} x={px(x) - CELL / 2} y={px(y) - CELL / 2}
                width={CELL} height={CELL} fill={fill}
                opacity={Math.abs(value) * 0.35} />
        );
      }))}
      {LINES.map((i) => (
        <g key={i} stroke="#5a4318" strokeWidth={1}>
          <line x1={px(0)} y1={px(i)} x2={px(SIZE - 1)} y2={px(i)} />
          <line x1={px(i)} y1={px(0)} x2={px(i)} y2={px(SIZE - 1)} />
        </g>
      ))}
      {LINES.map((i) => (
        <g key={`label${i}`} fill="#5a4318" fontSize={13}
           textAnchor="middle">
          <text x={px(i)} y={px(SIZE - 1) + 26}>{GTP_COLS[i]}</text>
          <text x={px(0) - 22} y={px(SIZE - 1 - i) + 4}>{i + 1}</text>
        </g>
      ))}
      {STAR_POINTS.map((sx) => STAR_POINTS.map((sy) => (
        <circle key={`s${sx}-${sy}`} cx={px(sx)} cy={px(sy)} r={3}
                fill="#5a4318" />
      )))}
      {stones.map(({ vertex, color }) => {
        const { x, y } = gtpToXy(vertex);
        const number = moveNumbers?.[vertex];
        return (
          <g key={vertex}>
            <circle className="stone" cx={px(x)} cy={px(y)} r={CELL * 0.47}
                    fill={color === "b" ? "#111" : "#fafafa"}
                    stroke="#333" strokeWidth={1} />
            {number !== undefined && (
              <text className="move-number" x={px(x)} y={px(y) + 4.5}
                    textAnchor="middle" fontSize={12}
                    fill={color === "b" ? "#fff" : "#111"}>{number}</text>
            )}
            {number === undefined && vertex === lastMove && (
              <circle cx={px(x)} cy={px(y)} r={CELL * 0.2} fill="none"
                      stroke={color === "b" ? "#fff" : "#111"} strokeWidth={2} />
            )}
          </g>
        );
      })}
      {candidates?.map(({ move, loss }) => {
        if (move === "pass") return null;
        const { x, y } = gtpToXy(move);
        const color = candidateColor(loss);
        return (
          <g key={`cand${move}`} className="candidate">
            <circle cx={px(x)} cy={px(y)} r={CELL * 0.44} fill={color}
                    opacity={0.82} />
            <text className="candidate-loss" x={px(x)} y={px(y) + 4.5}
                  textAnchor="middle" fontSize={11.5} fill="#fff">
              {loss.toFixed(1)}
            </text>
          </g>
        );
      })}
      {playedMarker && playedMarker !== "pass" && (() => {
        const { x, y } = gtpToXy(playedMarker);
        const size = CELL * 0.36;
        return (
          <path className="played-marker"
                d={`M ${px(x)} ${px(y) - size}
                    L ${px(x) - size} ${px(y) + size * 0.8}
                    L ${px(x) + size} ${px(y) + size * 0.8} Z`}
                fill="none" stroke="var(--sumi, #211d18)" strokeWidth={2.5} />
        );
      })()}
      {playedMarker && playedMarker !== "pass" && (() => {
        const { x, y } = gtpToXy(playedMarker);
        const size = CELL * 0.36;
        return (
          <path className="played-marker"
                d={`M ${px(x)} ${px(y) - size}
                    L ${px(x) - size} ${px(y) + size * 0.8}
                    L ${px(x) + size} ${px(y) + size * 0.8} Z`}
                fill="none" stroke="var(--sumi, #211d18)" strokeWidth={2.5} />
        );
      })()}
      {pv?.map((vertex, i) => {
        const { x, y } = gtpToXy(vertex);
        const isBlackStone = (i % 2 === 0) === (pvFirstColor === "b");
        return (
          <g key={`pv${i}`} opacity={0.75}>
            <circle cx={px(x)} cy={px(y)} r={CELL * 0.45}
                    fill={isBlackStone ? "#111" : "#fafafa"}
                    stroke="#2b7" strokeWidth={2} />
            <text className="pv-num" x={px(x)} y={px(y) + 5}
                  textAnchor="middle" fontSize={14}
                  fill={isBlackStone ? "#fff" : "#111"}>{i + 1}</text>
          </g>
        );
      })}
      {showPreview && (() => {
        const { x, y } = gtpToXy(hoveredVertex);
        return (
          <circle className="hover-preview" cx={px(x)} cy={px(y)}
                  r={CELL * 0.47}
                  fill={hoverColor === "b" ? "#111" : "#fafafa"}
                  opacity={0.5} pointerEvents="none" />
        );
      })()}
      {onPlay && LINES.map((y) => LINES.map((x) => {
        const vertex = xyToGtp(x, y);
        const isOccupied = occupied.has(vertex);
        return (
          <rect key={vertex} data-vertex={vertex}
                x={px(x) - CELL / 2} y={px(y) - CELL / 2}
                width={CELL} height={CELL} fill="transparent"
                style={isOccupied ? undefined : { cursor: "pointer" }}
                onClick={isOccupied ? undefined : () => onPlay(vertex)}
                onMouseEnter={isOccupied
                  ? undefined : () => setHoveredVertex(vertex)}
                onMouseLeave={isOccupied
                  ? undefined : () => setHoveredVertex(null)} />
        );
      }))}
    </svg>
  );
}
