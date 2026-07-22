import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import ProblemList from "../src/pages/ProblemList";

const PROBLEM = {
  id: 1, sgf: "(;GM[1]SZ[19])", region: "corner", region_coords: "0,0,8,8",
  to_play: "b", theme: "attack", difficulty: 2.5,
  analysis: { score_lead: 2, winrate: 0.6, candidates: [] },
  created_at: "2026-07-20",
};

function stubFetch(items: unknown[], total?: number) {
  vi.stubGlobal("fetch", vi.fn().mockImplementation(async (url: string) => ({
    ok: true,
    json: async () => (String(url).includes("/generate/status")
      ? { success: true,
          data: { running: false, stored: null, error: null }, error: null }
      : { success: true,
          data: { items, total: total ?? items.length, limit: 24, offset: 0 },
          error: null }),
  })));
}

describe("ProblemList", () => {
  afterEach(() => vi.restoreAllMocks());

  it("lists fetched problems with theme labels", async () => {
    stubFetch([PROBLEM]);
    render(<MemoryRouter><ProblemList /></MemoryRouter>);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /#1 左下隅の\s*攻め/ }))
        .toBeInTheDocument());
  });

  it("shows pager info and total count", async () => {
    stubFetch([PROBLEM], 60);
    render(<MemoryRouter><ProblemList /></MemoryRouter>);
    await waitFor(() =>
      expect(screen.getByText(/全 60 問/)).toBeInTheDocument());
    expect(screen.getByRole("button", { name: "次のページ" }))
      .toBeInTheDocument();
  });

  it("shows empty state when no problems exist", async () => {
    stubFetch([]);
    render(<MemoryRouter><ProblemList /></MemoryRouter>);
    await waitFor(() =>
      expect(screen.getByText(/問題がありません/)).toBeInTheDocument());
  });
});
