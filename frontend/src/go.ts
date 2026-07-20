import type { Stone } from "./types";

const SIZE = 19;
const GTP_COLS = "ABCDEFGHJKLMNOPQRST";

type Grid = ("b" | "w" | null)[];

const index = (row: number, col: number) => row * SIZE + col;

function rcFromGtp(vertex: string): [number, number] {
  const col = GTP_COLS.indexOf(vertex[0].toUpperCase());
  const row = parseInt(vertex.slice(1), 10) - 1;
  return [row, col];
}

function neighbors(row: number, col: number): [number, number][] {
  const cells: [number, number][] = [];
  if (row > 0) cells.push([row - 1, col]);
  if (row < SIZE - 1) cells.push([row + 1, col]);
  if (col > 0) cells.push([row, col - 1]);
  if (col < SIZE - 1) cells.push([row, col + 1]);
  return cells;
}

function groupWithLiberties(grid: Grid, row: number, col: number):
  { group: number[]; hasLiberty: boolean } {
  const color = grid[index(row, col)];
  const seen = new Set<number>([index(row, col)]);
  const stack: [number, number][] = [[row, col]];
  let hasLiberty = false;
  while (stack.length > 0) {
    const [r, c] = stack.pop()!;
    for (const [nr, nc] of neighbors(r, c)) {
      const value = grid[index(nr, nc)];
      if (value === null) {
        hasLiberty = true;
      } else if (value === color && !seen.has(index(nr, nc))) {
        seen.add(index(nr, nc));
        stack.push([nr, nc]);
      }
    }
  }
  return { group: [...seen], hasLiberty };
}

/** 着手列から盤面を再現する(取り石=アゲハマを正しく除去)。 */
export function boardFromMoves(
  moves: { color: "b" | "w"; vertex: string }[],
): Stone[] {
  const grid: Grid = Array(SIZE * SIZE).fill(null);
  for (const { color, vertex } of moves) {
    if (vertex === "pass") continue;
    const [row, col] = rcFromGtp(vertex);
    grid[index(row, col)] = color;
    const opponent = color === "b" ? "w" : "b";
    for (const [nr, nc] of neighbors(row, col)) {
      if (grid[index(nr, nc)] !== opponent) continue;
      const { group, hasLiberty } = groupWithLiberties(grid, nr, nc);
      if (!hasLiberty) {
        for (const cell of group) grid[cell] = null;
      }
    }
  }
  const stones: Stone[] = [];
  for (let row = 0; row < SIZE; row += 1) {
    for (let col = 0; col < SIZE; col += 1) {
      const color = grid[index(row, col)];
      if (color !== null) {
        stones.push({ vertex: `${GTP_COLS[col]}${row + 1}`, color });
      }
    }
  }
  return stones;
}
