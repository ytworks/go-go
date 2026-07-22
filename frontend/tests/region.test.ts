import { describe, expect, it } from "vitest";
import { regionLabel } from "../src/region";

describe("regionLabel", () => {
  it("names all four corners", () => {
    expect(regionLabel("corner", "0,0,8,8")).toBe("左下隅");
    expect(regionLabel("corner", "10,0,18,8")).toBe("右下隅");
    expect(regionLabel("corner", "0,10,8,18")).toBe("左上隅");
    expect(regionLabel("corner", "10,10,18,18")).toBe("右上隅");
  });

  it("names all four sides", () => {
    expect(regionLabel("side", "6,0,12,5")).toBe("下辺");
    expect(regionLabel("side", "6,13,12,18")).toBe("上辺");
    expect(regionLabel("side", "0,6,5,12")).toBe("左辺");
    expect(regionLabel("side", "13,6,18,12")).toBe("右辺");
  });

  it("falls back to the kind for unknown coords", () => {
    expect(regionLabel("corner", "1,2,3,4")).toBe("隅");
    expect(regionLabel("side", "")).toBe("辺");
  });
});
