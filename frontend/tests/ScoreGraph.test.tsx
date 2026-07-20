import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ScoreGraph from "../src/components/ScoreGraph";

const POINTS = [
  { label: "開始", scoreLead: 2.0, winrate: 0.6 },
  { label: "1. C3", scoreLead: 1.2, winrate: 0.55 },
  { label: "2. D5", scoreLead: 1.1, winrate: 0.54 },
];

describe("ScoreGraph", () => {
  it("renders one marker per point and fires onSelect", () => {
    const onSelect = vi.fn();
    const { container } = render(
      <ScoreGraph points={POINTS} selected={0} onSelect={onSelect} />,
    );
    const markers = container.querySelectorAll("circle.marker");
    expect(markers).toHaveLength(3);
    fireEvent.click(markers[2]);
    expect(onSelect).toHaveBeenCalledWith(2);
  });
});
