import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet } from "../src/api/client";

describe("apiGet", () => {
  afterEach(() => vi.restoreAllMocks());

  it("unwraps a success envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ success: true, data: [1, 2], error: null }),
    }));
    await expect(apiGet<number[]>("/api/problems")).resolves.toEqual([1, 2]);
  });

  it("throws the envelope error message on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ success: false, data: null, error: "problem not found" }),
    }));
    await expect(apiGet("/api/problems/9")).rejects.toThrow("problem not found");
  });
});
