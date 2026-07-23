import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import Review from "../src/pages/Review";
import type { ProblemAnalysis } from "../src/types";

const MAIN_ANALYSIS: ProblemAnalysis = {
  score_lead: 2.0, winrate: 0.6,
  candidates: [
    { move: "D4", score_lead: 2.0, winrate: 0.6, visits: 30, pv: ["D4"] },
  ],
  ownership: null,
};

const BRANCH_ANALYSIS: ProblemAnalysis = {
  score_lead: 1.0, winrate: 0.5,
  candidates: [
    { move: "F10", score_lead: 1.0, winrate: 0.5, visits: 30, pv: ["F10"] },
  ],
  ownership: null,
};

const REVIEW = {
  session: { id: 1, problem_id: 1, verdict: "best", total_loss: 0.5 },
  problem: {
    id: 1, sgf: "(;GM[1]SZ[19];B[pd])", to_play: "b", region: "corner",
    region_coords: "0,0,8,8", theme: "attack", difficulty: 2.0,
    analysis: MAIN_ANALYSIS,
  },
  moves: [],
};

function stubApis() {
  const fetchMock = vi.fn().mockImplementation((url: string) => {
    const data = String(url).includes("/analyze") ? BRANCH_ANALYSIS : REVIEW;
    return Promise.resolve({
      ok: true,
      json: async () => ({ success: true, data, error: null }),
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

async function renderReview() {
  const view = render(
    <MemoryRouter initialEntries={["/review/1"]}>
      <Routes>
        <Route path="/review/:sessionId" element={<Review />} />
      </Routes>
    </MemoryRouter>,
  );
  await waitFor(() =>
    expect(view.container.querySelectorAll("circle.stone")).toHaveLength(1));
  return view;
}

describe("Review variation", () => {
  afterEach(() => vi.restoreAllMocks());

  it("plays a branch move on click and shows its candidates", async () => {
    const fetchMock = stubApis();
    const { container } = await renderReview();
    fireEvent.click(container.querySelector('[data-vertex="C3"]')!);
    await waitFor(() =>
      expect(container.querySelectorAll("circle.stone")).toHaveLength(2));
    // 分岐局面の候補手(F10)が表示される
    const candidates = [...container.querySelectorAll("g.candidate")];
    expect(candidates).toHaveLength(1);
    const analyzeCall = fetchMock.mock.calls.find((c) =>
      String(c[0]).includes("/analyze"))!;
    expect(JSON.parse((analyzeCall[1] as RequestInit).body as string))
      .toEqual({ base_index: 0, branch: ["C3"] });
    expect(screen.getByText(/検討中/)).toBeInTheDocument();
  });

  it("navigates within the branch and returns to the main line", async () => {
    stubApis();
    const { container } = await renderReview();
    fireEvent.click(container.querySelector('[data-vertex="C3"]')!);
    await waitFor(() =>
      expect(container.querySelectorAll("circle.stone")).toHaveLength(2));
    const back = screen.getByRole("button", { name: "1手戻る" });
    const forward = screen.getByRole("button", { name: "1手進む" });
    // ◀ で分岐起点(石 1 個)へ
    fireEvent.click(back);
    expect(container.querySelectorAll("circle.stone")).toHaveLength(1);
    expect(screen.getByText(/検討中/)).toBeInTheDocument();
    // ▶ で最新の検討手へ
    fireEvent.click(forward);
    expect(container.querySelectorAll("circle.stone")).toHaveLength(2);
    // 起点まで戻ってさらに ◀ で分岐を破棄して本譜へ
    fireEvent.click(back);
    fireEvent.click(back);
    expect(screen.queryByText(/検討中/)).not.toBeInTheDocument();
    expect(container.querySelectorAll("circle.stone")).toHaveLength(1);
  });

  it("ends the branch with the dedicated button", async () => {
    stubApis();
    const { container } = await renderReview();
    fireEvent.click(container.querySelector('[data-vertex="C3"]')!);
    await waitFor(() =>
      expect(container.querySelectorAll("circle.stone")).toHaveLength(2));
    fireEvent.click(screen.getByRole("button", { name: "分岐を終了" }));
    expect(screen.queryByText(/検討中/)).not.toBeInTheDocument();
    expect(container.querySelectorAll("circle.stone")).toHaveLength(1);
  });
});
