import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import Board, { gtpToXy, xyToGtp } from "../src/components/Board";

describe("coordinate helpers", () => {
  it("converts GTP to x/y and back, skipping I", () => {
    expect(gtpToXy("A1")).toEqual({ x: 0, y: 18 }); // y は SVG 上から
    expect(gtpToXy("Q16")).toEqual({ x: 15, y: 3 });
    expect(xyToGtp(8, 18)).toBe("J1");
  });
});

describe("Board", () => {
  it("renders stones and fires onPlay for empty intersections", () => {
    const onPlay = vi.fn();
    const { container } = render(
      <Board stones={[{ vertex: "Q16", color: "b" }]} onPlay={onPlay} />,
    );
    expect(container.querySelectorAll("circle.stone")).toHaveLength(1);
    const overlay = container.querySelector('[data-vertex="D4"]')!;
    fireEvent.click(overlay);
    expect(onPlay).toHaveBeenCalledWith("D4");
  });

  it("does not fire onPlay on occupied intersections", () => {
    const onPlay = vi.fn();
    const { container } = render(
      <Board stones={[{ vertex: "Q16", color: "b" }]} onPlay={onPlay} />,
    );
    fireEvent.click(container.querySelector('[data-vertex="Q16"]')!);
    expect(onPlay).not.toHaveBeenCalled();
  });

  it("renders highlight rect and pv numbers", () => {
    const { container } = render(
      <Board stones={[]} highlightRect={[0, 0, 8, 8]} pv={["C3", "D3"]} />,
    );
    expect(container.querySelector("rect.highlight")).toBeInTheDocument();
    const pvNums = [...container.querySelectorAll("text.pv-num")]
      .map((t) => t.textContent);
    expect(pvNums).toEqual(["1", "2"]);
  });
});
