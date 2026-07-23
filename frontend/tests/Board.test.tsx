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

  it("shows a translucent preview stone on hover over an empty vertex", () => {
    const { container } = render(
      <Board stones={[{ vertex: "Q16", color: "b" }]} hoverColor="w"
             onPlay={vi.fn()} />,
    );
    fireEvent.mouseEnter(container.querySelector('[data-vertex="D4"]')!);
    const preview = container.querySelector("circle.hover-preview")!;
    expect(preview).toBeInTheDocument();
    expect(preview.getAttribute("fill")).toBe("#fafafa");
  });

  it("hides the preview stone on mouse leave", () => {
    const { container } = render(
      <Board stones={[]} hoverColor="b" onPlay={vi.fn()} />,
    );
    const overlay = container.querySelector('[data-vertex="D4"]')!;
    fireEvent.mouseEnter(overlay);
    expect(container.querySelector("circle.hover-preview")).toBeInTheDocument();
    fireEvent.mouseLeave(overlay);
    expect(container.querySelector("circle.hover-preview")).toBeNull();
  });

  it("does not show a preview stone over occupied vertices", () => {
    const { container } = render(
      <Board stones={[{ vertex: "Q16", color: "b" }]} hoverColor="w"
             onPlay={vi.fn()} />,
    );
    fireEvent.mouseEnter(container.querySelector('[data-vertex="Q16"]')!);
    expect(container.querySelector("circle.hover-preview")).toBeNull();
  });

  it("does not show a preview stone without hoverColor", () => {
    const { container } = render(
      <Board stones={[]} onPlay={vi.fn()} />,
    );
    fireEvent.mouseEnter(container.querySelector('[data-vertex="D4"]')!);
    expect(container.querySelector("circle.hover-preview")).toBeNull();
  });

  it("renders move numbers on stones when provided", () => {
    const { container } = render(
      <Board stones={[{ vertex: "C3", color: "b" },
                      { vertex: "D4", color: "w" }]}
             moveNumbers={{ C3: 1, D4: 2 }} />,
    );
    const nums = [...container.querySelectorAll("text.move-number")]
      .map((t) => t.textContent);
    expect(nums).toEqual(["1", "2"]);
  });

  it("renders a played-move marker on an empty vertex", () => {
    const { container } = render(
      <Board stones={[]} playedMarker="C3" />,
    );
    expect(container.querySelector("path.played-marker")).toBeInTheDocument();
  });

  it("renders candidate marks with loss labels", () => {
    const { container } = render(
      <Board stones={[]} candidates={[
        { move: "C3", loss: 0 },
        { move: "D5", loss: 1.4 },
      ]} />,
    );
    const marks = [...container.querySelectorAll("g.candidate")];
    expect(marks).toHaveLength(2);
    const labels = [...container.querySelectorAll("text.candidate-loss")]
      .map((t) => t.textContent);
    expect(labels).toEqual(["0.0", "1.4"]);
  });

  it("renders pv numbers", () => {
    const { container } = render(
      <Board stones={[]} pv={["C3", "D3"]} />,
    );
    const pvNums = [...container.querySelectorAll("text.pv-num")]
      .map((t) => t.textContent);
    expect(pvNums).toEqual(["1", "2"]);
  });
});
