import { useCallback, useRef, useState } from "react";
import { apiPost } from "../api/client";
import type { ProblemAnalysis } from "../types";

/** 検討モードの分岐(別ルート試打)の状態。 */
export interface VariationState {
  /** 分岐の土台にした本譜の手数 */
  baseIndex: number;
  /** 分岐の着手列(GTP) */
  moves: string[];
  /** moves[i] を打った直後の局面の解析 */
  analyses: ProblemAnalysis[];
}

export interface UseVariation {
  variation: VariationState | null;
  /** 表示中の分岐手数(0 = 分岐起点) */
  cursor: number;
  analyzing: boolean;
  error: string | null;
  /** 着手する。分岐外なら mainIndex を起点に分岐を開始する。 */
  play: (vertex: string, mainIndex: number) => Promise<void>;
  /** 分岐内を 1 手進む。進めたら真。 */
  stepForward: () => boolean;
  /** 分岐内を 1 手戻る。起点でさらに戻ると分岐を破棄して偽を返す。 */
  stepBack: () => boolean;
  /** 最新の検討手へ移動する。 */
  jumpToLatest: () => void;
  /** 分岐を破棄する。 */
  clear: () => void;
}

export function useVariation(sessionId: string | undefined): UseVariation {
  const [variation, setVariation] = useState<VariationState | null>(null);
  const [cursor, setCursor] = useState(0);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // 解析待ちの間に破棄・移動されたら、遅れて届いた応答を無視するための世代
  const requestGen = useRef(0);

  const play = useCallback(async (vertex: string, mainIndex: number) => {
    if (analyzing) return;
    // 分岐中に途中から打ち直した場合は cursor から先を切り捨てる
    const baseIndex = variation ? variation.baseIndex : mainIndex;
    const keptMoves = variation ? variation.moves.slice(0, cursor) : [];
    const keptAnalyses = variation ? variation.analyses.slice(0, cursor) : [];
    const branch = [...keptMoves, vertex];
    requestGen.current += 1;
    const gen = requestGen.current;
    setAnalyzing(true);
    setError(null);
    try {
      const analysis = await apiPost<ProblemAnalysis>(
        `/api/sessions/${sessionId}/analyze`,
        { base_index: baseIndex, branch });
      if (requestGen.current !== gen) return;  // 待機中に状態が変わった
      setVariation({ baseIndex, moves: branch,
                     analyses: [...keptAnalyses, analysis] });
      setCursor(branch.length);
    } catch (e) {
      if (requestGen.current === gen) {
        setError(e instanceof Error ? e.message : String(e));
      }
    } finally {
      setAnalyzing(false);
    }
  }, [analyzing, variation, cursor, sessionId]);

  const stepForward = useCallback((): boolean => {
    if (variation === null || cursor >= variation.moves.length) return false;
    requestGen.current += 1;
    setCursor(cursor + 1);
    return true;
  }, [variation, cursor]);

  const clear = useCallback(() => {
    requestGen.current += 1;
    setVariation(null);
    setCursor(0);
    setError(null);
  }, []);

  const stepBack = useCallback((): boolean => {
    if (variation === null) return false;
    if (cursor > 0) {
      requestGen.current += 1;
      setCursor(cursor - 1);
      return true;
    }
    clear();
    return false;
  }, [variation, cursor, clear]);

  const jumpToLatest = useCallback(() => {
    if (variation === null) return;
    requestGen.current += 1;
    setCursor(variation.moves.length);
  }, [variation]);

  return { variation, cursor, analyzing, error,
           play, stepForward, stepBack, jumpToLatest, clear };
}
