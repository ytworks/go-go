import { gtpToXy } from "./Board";
import { boardFromMoves } from "../go";
import { movesFromSgf } from "../sgf";

const SIZE = 19;
const CELL = 10;
const MARGIN = 8;
const PX = MARGIN * 2 + CELL * (SIZE - 1);

const at = (n: number) => MARGIN + n * CELL;

interface MiniBoardProps {
  sgf: string;
}

/** 問題カード用の非インタラクティブな盤面サムネイル。 */
export default function MiniBoard({ sgf }: MiniBoardProps) {
  const stones = boardFromMoves(movesFromSgf(sgf));
  const lines = Array.from({ length: SIZE }, (_, i) => i);
  return (
    <svg viewBox={`0 0 ${PX} ${PX}`} className="mini-board"
         style={{ background: "var(--kaya)" }} aria-hidden="true">
      {lines.map((i) => (
        <g key={i} stroke="#5a4318" strokeWidth={0.5}>
          <line x1={at(0)} y1={at(i)} x2={at(SIZE - 1)} y2={at(i)} />
          <line x1={at(i)} y1={at(0)} x2={at(i)} y2={at(SIZE - 1)} />
        </g>
      ))}
      {stones.map(({ vertex, color }) => {
        const { x, y } = gtpToXy(vertex);
        return (
          <circle key={vertex} cx={at(x)} cy={at(y)} r={CELL * 0.46}
                  fill={color === "b" ? "#161311" : "#f6f4ef"}
                  stroke="#3a332b" strokeWidth={0.4} />
        );
      })}
    </svg>
  );
}
