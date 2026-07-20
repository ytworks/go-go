const GTP_COLS = "ABCDEFGHJKLMNOPQRST";
const SIZE = 19;

export interface SgfMove {
  color: "b" | "w";
  vertex: string;
}

export function movesFromSgf(sgf: string): SgfMove[] {
  const moves: SgfMove[] = [];
  // sgfmill の折り返しで `;` と手の間に空白・改行が入ることがある
  for (const match of sgf.matchAll(/;\s*([BW])\s*\[([a-t]{0,2})\]/g)) {
    const color = match[1] === "B" ? "b" : "w";
    const coord = match[2];
    if (coord === "" || coord === "tt") {
      moves.push({ color, vertex: "pass" });
      continue;
    }
    const col = coord.charCodeAt(0) - 97;
    const rowFromTop = coord.charCodeAt(1) - 97;
    moves.push({ color, vertex: `${GTP_COLS[col]}${SIZE - rowFromTop}` });
  }
  return moves;
}
