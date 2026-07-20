import { describe, expect, it } from "vitest";
import { boardFromMoves } from "../src/go";

describe("boardFromMoves", () => {
  it("removes captured stones (アゲハマ)", () => {
    // 白 A1 を 黒 B1 + 黒 A2 で取る
    const stones = boardFromMoves([
      { color: "w", vertex: "A1" },
      { color: "b", vertex: "B1" },
      { color: "w", vertex: "K10" },
      { color: "b", vertex: "A2" },
    ]);
    const vertices = stones.map((s) => s.vertex);
    expect(vertices).not.toContain("A1");
    expect(vertices).toEqual(expect.arrayContaining(["B1", "A2", "K10"]));
  });

  it("removes multi-stone groups when their last liberty is filled", () => {
    // 白 A1,B1 の 2 子を黒 A2,B2,C1 で取る
    const stones = boardFromMoves([
      { color: "w", vertex: "A1" },
      { color: "b", vertex: "A2" },
      { color: "w", vertex: "B1" },
      { color: "b", vertex: "B2" },
      { color: "w", vertex: "K10" },
      { color: "b", vertex: "C1" },
    ]);
    const vertices = stones.map((s) => s.vertex);
    expect(vertices).not.toContain("A1");
    expect(vertices).not.toContain("B1");
    expect(vertices).toEqual(
      expect.arrayContaining(["A2", "B2", "C1", "K10"]));
  });

  it("ignores passes", () => {
    const stones = boardFromMoves([
      { color: "b", vertex: "Q16" },
      { color: "w", vertex: "pass" },
    ]);
    expect(stones).toEqual([{ vertex: "Q16", color: "b" }]);
  });
});
