import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import Practice from "../src/pages/Practice";

const STATE = {
  session_id: 1,
  problem: {
    id: 1, sgf: "(;GM[1]SZ[19];B[pd])", to_play: "b", region: "corner",
    region_coords: "0,0,8,8", theme: "attack", difficulty: 2.0,
  },
  stones: [{ vertex: "Q16", color: "b" }],
  moves: [],
  finished: false,
  result: null,
};

function renderPractice() {
  return render(
    <MemoryRouter initialEntries={["/practice/1"]}>
      <Routes>
        <Route path="/practice/:sessionId" element={<Practice />} />
        <Route path="/review/:sessionId" element={<p>review page</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("Practice", () => {
  afterEach(() => vi.restoreAllMocks());

  it("restores session state from the server (no location.state needed)", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true, json: async () => ({ success: true, data: STATE, error: null }),
    }));
    const { container } = renderPractice();
    await waitFor(() =>
      expect(container.querySelectorAll("circle.stone")).toHaveLength(1));
    // 練習中は評価を一切表示しない
    expect(screen.queryByText(/損/)).not.toBeInTheDocument();
    expect(screen.queryByText(/最善/)).not.toBeInTheDocument();
    // 途中終了の導線がある
    expect(screen.getByRole("button", { name: "終了して感想戦へ" }))
      .toBeInTheDocument();
  });

  it("previews the to-play color when hovering an empty vertex", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true, json: async () => ({ success: true, data: STATE, error: null }),
    }));
    const { container } = renderPractice();
    await waitFor(() =>
      expect(container.querySelectorAll("circle.stone")).toHaveLength(1));
    fireEvent.mouseEnter(container.querySelector('[data-vertex="D4"]')!);
    const preview = container.querySelector("circle.hover-preview")!;
    expect(preview).toBeInTheDocument();
    // to_play が黒なのでプレビューは黒石
    expect(preview.getAttribute("fill")).toBe("#111");
  });

  it("redirects to review when the session is already finished", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        success: true, error: null,
        data: { ...STATE, finished: true,
                result: { total_loss: 0.5, verdict: "best" } },
      }),
    }));
    renderPractice();
    await waitFor(() =>
      expect(screen.getByText("review page")).toBeInTheDocument());
  });
});
