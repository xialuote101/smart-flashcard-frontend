"""SM-2 间隔重复算法（SuperMemo-2）与四档评分映射。

四档评分与 SM-2 的 quality（0~5）对应：
- forgot  (忘记)   -> quality 0：低分，重置重复次数，间隔 1 天，进入错题队列
- vague   (模糊)   -> quality 2：低分，重置重复次数，间隔 1 天，进入错题队列
- remember(记得)   -> quality 4：高分，按 SM-2 正常递增间隔
- easy    (非常熟) -> quality 5：高分，按 SM-2 正常递增间隔

EF 更新公式：EF' = EF + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))，下限 1.3。
间隔规则：第 1 次高分 1 天，第 2 次高分 6 天，之后 round(上次间隔 × 新 EF)。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from .exceptions import ValidationError
from .timeutil import utc_now

RATINGS = ("forgot", "vague", "remember", "easy")
RATING_QUALITY = {"forgot": 0, "vague": 2, "remember": 4, "easy": 5}
# 掌握度（0~100）随评分的变化；新卡初值视为 50，限制在 10~100
MASTERY_DELTA = {"forgot": -20, "vague": -5, "remember": 10, "easy": 18}
DEFAULT_EF = 2.5
MIN_EF = 1.3
LOW_QUALITY_THRESHOLD = 3


@dataclass(frozen=True)
class Sm2Result:
    rating: str
    quality: int
    ef: float
    interval: int
    repetitions: int
    next_review_time: datetime
    low: bool
    is_wrong: bool
    mastery: int


def _round_half_up(value: float) -> int:
    """与前端 Math.round 对齐的四舍五入（Python 内置 round 是银行家舍入）。"""
    return int(math.floor(value + 0.5))


def update_ef(ef: float | None, quality: int) -> float:
    """按 SM-2 公式更新难度系数，保留 4 位小数，下限 1.3。"""
    current = float(ef) if ef and ef > 0 else DEFAULT_EF
    delta = 5 - quality
    next_ef = current + (0.1 - delta * (0.08 + delta * 0.02))
    return round(max(MIN_EF, next_ef), 4)


def schedule(
    *,
    rating: str,
    ef: float = DEFAULT_EF,
    interval: int = 0,
    repetitions: int = 0,
    mastery: int = 0,
    now: datetime | None = None,
) -> Sm2Result:
    """根据评分计算新的 SM-2 状态与下次复习时间（不修改数据库）。"""
    if rating not in RATING_QUALITY:
        raise ValidationError("评分必须是 forgot / vague / remember / easy 之一")
    current_time = now or utc_now()
    quality = RATING_QUALITY[rating]
    new_ef = update_ef(ef, quality)

    if quality < LOW_QUALITY_THRESHOLD:
        new_repetitions = 0
        new_interval = 1
    else:
        new_repetitions = int(repetitions or 0) + 1
        if new_repetitions == 1:
            new_interval = 1
        elif new_repetitions == 2:
            new_interval = 6
        else:
            base_interval = int(interval) if interval and interval > 0 else 6
            new_interval = max(1, _round_half_up(base_interval * new_ef))

    low = quality < LOW_QUALITY_THRESHOLD
    base_mastery = int(mastery) if mastery else 50
    new_mastery = max(10, min(100, base_mastery + MASTERY_DELTA[rating]))
    next_review_time = current_time + timedelta(days=new_interval)
    return Sm2Result(
        rating=rating,
        quality=quality,
        ef=new_ef,
        interval=new_interval,
        repetitions=new_repetitions,
        next_review_time=next_review_time,
        low=low,
        is_wrong=low,
        mastery=new_mastery,
    )
