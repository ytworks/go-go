import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ResultSplash from "../src/components/ResultSplash";

describe("ResultSplash", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("shows the verdict label and total loss", () => {
    render(<ResultSplash verdict="best" totalLoss={0.4} onDone={() => {}} />);
    expect(screen.getByText("最善")).toBeInTheDocument();
    expect(screen.getByText(/合計損 0.4 目/)).toBeInTheDocument();
  });

  it("auto-dismisses after the display duration", () => {
    const onDone = vi.fn();
    render(<ResultSplash verdict="bad" totalLoss={5.2} onDone={onDone} />);
    expect(screen.getByText("失敗")).toBeInTheDocument();
    act(() => { vi.advanceTimersByTime(3000); });
    expect(onDone).toHaveBeenCalled();
  });

  it("dismisses on click", () => {
    const onDone = vi.fn();
    const { container } = render(
      <ResultSplash verdict="ok" totalLoss={2.0} onDone={onDone} />);
    fireEvent.click(container.querySelector(".result-splash")!);
    expect(onDone).toHaveBeenCalled();
  });
});
