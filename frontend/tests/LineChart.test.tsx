import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import LineChart from "../src/components/LineChart";

const LABELS = ["2026-07-01", "2026-07-02", "2026-07-03"];
const SERIES = [
  { name: "全体", color: "#333", values: [2.0, 1.5, 1.0] },
  { name: "攻め", color: "#d22", values: [2.0, null, 1.0] },
];

describe("LineChart", () => {
  it("renders a legend entry per series", () => {
    const { getByText } = render(
      <LineChart labels={LABELS} series={SERIES}
                 formatValue={(v) => v.toFixed(1)} />,
    );
    expect(getByText("全体")).toBeInTheDocument();
    expect(getByText("攻め")).toBeInTheDocument();
  });

  it("renders one marker per non-null value with formatted title", () => {
    const { container } = render(
      <LineChart labels={LABELS} series={SERIES}
                 formatValue={(v) => `${v.toFixed(1)}目`} />,
    );
    const markers = container.querySelectorAll("circle.marker");
    expect(markers).toHaveLength(5);
    const titles = [...container.querySelectorAll("circle.marker title")]
      .map((t) => t.textContent);
    expect(titles).toContain("2026-07-01 全体: 2.0目");
  });

  it("renders nothing when there are no labels", () => {
    const { container } = render(
      <LineChart labels={[]} series={[]} formatValue={(v) => String(v)} />,
    );
    expect(container.querySelector("svg")).toBeNull();
  });
});
