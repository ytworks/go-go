import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useVariation } from "../src/hooks/useVariation";
import type { ProblemAnalysis } from "../src/types";

const ANALYSIS: ProblemAnalysis = {
  score_lead: 1.0,
  winrate: 0.5,
  candidates: [
    { move: "D5", score_lead: 1.0, winrate: 0.5, visits: 30, pv: ["D5"] },
  ],
  ownership: null,
};

function stubAnalyzeApi() {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({ success: true, data: ANALYSIS, error: null }),
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function sentBody(fetchMock: ReturnType<typeof vi.fn>, call: number) {
  return JSON.parse(
    (fetchMock.mock.calls[call][1] as RequestInit).body as string);
}

describe("useVariation", () => {
  afterEach(() => vi.restoreAllMocks());

  it("starts a branch at the given main index on first play", async () => {
    const fetchMock = stubAnalyzeApi();
    const { result } = renderHook(() => useVariation("7"));
    await act(async () => { await result.current.play("C3", 2); });
    expect(fetchMock).toHaveBeenCalledWith("/api/sessions/7/analyze",
      expect.objectContaining({ method: "POST" }));
    expect(sentBody(fetchMock, 0)).toEqual({ base_index: 2, branch: ["C3"] });
    expect(result.current.variation?.baseIndex).toBe(2);
    expect(result.current.variation?.moves).toEqual(["C3"]);
    expect(result.current.cursor).toBe(1);
    expect(result.current.variation?.analyses).toEqual([ANALYSIS]);
  });

  it("appends moves and keeps the original base index", async () => {
    const fetchMock = stubAnalyzeApi();
    const { result } = renderHook(() => useVariation("7"));
    await act(async () => { await result.current.play("C3", 2); });
    await act(async () => { await result.current.play("D5", 2); });
    expect(sentBody(fetchMock, 1)).toEqual(
      { base_index: 2, branch: ["C3", "D5"] });
    expect(result.current.cursor).toBe(2);
  });

  it("truncates the branch when playing after stepping back", async () => {
    const fetchMock = stubAnalyzeApi();
    const { result } = renderHook(() => useVariation("7"));
    await act(async () => { await result.current.play("C3", 0); });
    await act(async () => { await result.current.play("D5", 0); });
    act(() => { result.current.stepBack(); });
    await act(async () => { await result.current.play("E4", 0); });
    expect(sentBody(fetchMock, 2)).toEqual(
      { base_index: 0, branch: ["C3", "E4"] });
    expect(result.current.variation?.moves).toEqual(["C3", "E4"]);
    expect(result.current.cursor).toBe(2);
  });

  it("navigates within the branch and clears at the branch point", async () => {
    stubAnalyzeApi();
    const { result } = renderHook(() => useVariation("7"));
    await act(async () => { await result.current.play("C3", 1); });
    let moved = false;
    act(() => { moved = result.current.stepBack(); });
    expect(moved).toBe(true);
    expect(result.current.cursor).toBe(0);
    act(() => { moved = result.current.stepForward(); });
    expect(moved).toBe(true);
    expect(result.current.cursor).toBe(1);
    // 末尾では進めない
    act(() => { moved = result.current.stepForward(); });
    expect(moved).toBe(false);
    // 起点まで戻ってさらに戻ると分岐を破棄して偽を返す
    act(() => { result.current.stepBack(); });
    act(() => { moved = result.current.stepBack(); });
    expect(moved).toBe(false);
    expect(result.current.variation).toBeNull();
  });

  it("ignores a stale response when the branch is cleared mid-flight", async () => {
    let resolveFetch!: (value: unknown) => void;
    vi.stubGlobal("fetch", vi.fn(() =>
      new Promise((resolve) => { resolveFetch = resolve; })));
    const { result } = renderHook(() => useVariation("7"));
    act(() => { void result.current.play("C3", 0); });
    expect(result.current.analyzing).toBe(true);
    // 解析待ちの間にユーザーが分岐を破棄した
    act(() => { result.current.clear(); });
    await act(async () => {
      resolveFetch({
        ok: true,
        json: async () => ({ success: true, data: ANALYSIS, error: null }),
      });
    });
    expect(result.current.variation).toBeNull();
    expect(result.current.analyzing).toBe(false);
  });

  it("ignores a stale response after navigating within the branch", async () => {
    const fetchMock = stubAnalyzeApi();
    const { result } = renderHook(() => useVariation("7"));
    await act(async () => { await result.current.play("C3", 0); });
    // 2 手目の解析中に ◀ で戻った
    let resolveFetch!: (value: unknown) => void;
    fetchMock.mockImplementationOnce(() =>
      new Promise((resolve) => { resolveFetch = resolve; }));
    act(() => { void result.current.play("D5", 0); });
    act(() => { result.current.stepBack(); });
    await act(async () => {
      resolveFetch({
        ok: true,
        json: async () => ({ success: true, data: ANALYSIS, error: null }),
      });
    });
    expect(result.current.variation?.moves).toEqual(["C3"]);
    expect(result.current.cursor).toBe(0);
  });

  it("keeps state and reports error when the API fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false, status: 400,
      json: async () => ({ success: false, data: null,
                           error: "打てない手です" }),
    }));
    const { result } = renderHook(() => useVariation("7"));
    await act(async () => { await result.current.play("C3", 0); });
    expect(result.current.variation).toBeNull();
    expect(result.current.error).toBe("打てない手です");
    expect(result.current.analyzing).toBe(false);
  });
});
