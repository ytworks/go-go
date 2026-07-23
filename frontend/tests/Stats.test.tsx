import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Stats from "../src/pages/Stats";

const STAT_ROWS = [
  { theme: "attack", region: "corner", attempts: 4, avg_loss: 2.5,
    best_rate: 0.25 },
];

const TS_TWO_DAYS = [
  { day: "2026-07-01", theme: "attack", attempts: 2, avg_loss: 3.0,
    best_rate: 0.5 },
  { day: "2026-07-01", theme: "defense", attempts: 1, avg_loss: 1.0,
    best_rate: 1.0 },
  { day: "2026-07-02", theme: "attack", attempts: 1, avg_loss: 2.0,
    best_rate: 0.0 },
];

function stubFetch(stats: unknown[], timeseries: unknown[]) {
  vi.stubGlobal("fetch", vi.fn().mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => ({
      success: true,
      data: String(url).includes("/timeseries") ? timeseries : stats,
      error: null,
    }),
  })));
}

describe("Stats", () => {
  afterEach(() => vi.restoreAllMocks());

  it("renders trend charts and the theme table", async () => {
    stubFetch(STAT_ROWS, TS_TWO_DAYS);
    render(<Stats />);
    await waitFor(() =>
      expect(screen.getByText("平均損(目)の推移")).toBeInTheDocument());
    expect(screen.getByText("最善率の推移")).toBeInTheDocument();
    expect(screen.getAllByText("全体").length).toBeGreaterThan(0);
    expect(screen.getByRole("table")).toBeInTheDocument();
  });

  it("computes the weighted overall average for a day", async () => {
    stubFetch(STAT_ROWS, TS_TWO_DAYS);
    const { container } = render(<Stats />);
    await waitFor(() =>
      expect(screen.getByText("平均損(目)の推移")).toBeInTheDocument());
    // 2026-07-01 全体 = (3.0*2 + 1.0*1) / 3 = 2.3目
    const titles = [...container.querySelectorAll("circle.marker title")]
      .map((t) => t.textContent);
    expect(titles).toContain("2026-07-01 全体: 2.3目");
  });

  it("shows a notice instead of charts when fewer than 2 days", async () => {
    stubFetch(STAT_ROWS, [TS_TWO_DAYS[0]]);
    render(<Stats />);
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument());
    expect(screen.getByText(/まだ推移を表示できるほどデータがありません/))
      .toBeInTheDocument();
    expect(screen.queryByText("平均損(目)の推移")).toBeNull();
  });

  it("keeps the empty state when there are no records", async () => {
    stubFetch([], []);
    render(<Stats />);
    await waitFor(() =>
      expect(screen.getByText(/まだ記録がありません/)).toBeInTheDocument());
  });
});
