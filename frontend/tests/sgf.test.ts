import { describe, expect, it } from "vitest";
import { movesFromSgf } from "../src/sgf";

describe("movesFromSgf", () => {
  it("parses B/W nodes into GTP vertices", () => {
    // SGF は列 a-s(左→右)・行 a-s(上→下)。pd = 16列目・上から4行目 = Q16
    const moves = movesFromSgf("(;GM[1]FF[4]SZ[19];B[pd];W[dp];B[tt])");
    expect(moves).toEqual([
      { color: "b", vertex: "Q16" },
      { color: "w", vertex: "D4" },
      { color: "b", vertex: "pass" },
    ]);
  });

  it("returns empty array for sgf without moves", () => {
    expect(movesFromSgf("(;GM[1]SZ[19])")).toEqual([]);
  });

  it("parses sgfmill line-wrapped output (newline between ; and move)", () => {
    // sgfmill は 79 桁で折り返し、`;` と手の間に改行が入ることがある
    const wrapped = "(;FF[4]GM[1]SZ[19];B[pd];W[dq];\nB[cp];W[eq])\n";
    const moves = movesFromSgf(wrapped);
    expect(moves.map((m) => m.vertex)).toEqual(["Q16", "D3", "C4", "E3"]);
  });
});
