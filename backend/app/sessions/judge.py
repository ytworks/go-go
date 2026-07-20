"""目数損の計算と判定(純関数)。"""
from app.constants import JUDGE_BEST_THRESHOLD, JUDGE_OK_THRESHOLD


def verdict_for_loss(total_loss: float) -> str:
    if total_loss < JUDGE_BEST_THRESHOLD:
        return "best"
    if total_loss < JUDGE_OK_THRESHOLD:
        return "ok"
    return "bad"


def point_loss(before_score_lead: float, after_score_lead: float,
               mover: str) -> float:
    delta = (before_score_lead - after_score_lead if mover == "b"
             else after_score_lead - before_score_lead)
    return max(delta, 0.0)
