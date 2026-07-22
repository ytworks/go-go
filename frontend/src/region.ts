const CORNER_LABELS: Record<string, string> = {
  "0,0": "左下隅", "10,0": "右下隅", "0,10": "左上隅", "10,10": "右上隅",
};

const SIDE_LABELS: Record<string, string> = {
  "6,0": "下辺", "6,13": "上辺", "0,6": "左辺", "13,6": "右辺",
};

/** 出題領域の座標("c0,r0,c1,r1")から日本語の場所名を返す。 */
export function regionLabel(
  region: "corner" | "side",
  regionCoords: string,
): string {
  const key = regionCoords.split(",").slice(0, 2).join(",");
  const table = region === "corner" ? CORNER_LABELS : SIDE_LABELS;
  return table[key] ?? (region === "corner" ? "隅" : "辺");
}
