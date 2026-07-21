import { useEffect } from "react";

const DISPLAY_MS = 2600;

const VERDICT_META: Record<string, { label: string; className: string }> = {
  best: { label: "最善", className: "splash-best" },
  ok: { label: "許容", className: "splash-ok" },
  bad: { label: "失敗", className: "splash-bad" },
};

interface ResultSplashProps {
  verdict: string;
  totalLoss: number;
  onDone: () => void;
}

/** 決着 → 感想戦遷移時の結果スタンプ演出。クリックまたは時間経過で閉じる。 */
export default function ResultSplash({ verdict, totalLoss,
                                       onDone }: ResultSplashProps) {
  useEffect(() => {
    const timer = setTimeout(onDone, DISPLAY_MS);
    return () => clearTimeout(timer);
  }, [onDone]);

  const meta = VERDICT_META[verdict] ?? VERDICT_META.ok;
  return (
    <div className={`result-splash ${meta.className}`} onClick={onDone}
         role="status" aria-live="polite">
      <div className="splash-stamp">
        <span className="splash-label">{meta.label}</span>
      </div>
      <p className="splash-loss">合計損 {totalLoss.toFixed(1)} 目</p>
      <p className="splash-hint">クリックで感想戦へ</p>
    </div>
  );
}
