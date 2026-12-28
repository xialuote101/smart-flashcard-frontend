"""SM-2 间隔重复算法单元测试。"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.ai.exceptions import ValidationError
from app.ai.sm2 import MIN_EF, schedule, update_ef

NOW = datetime(2026, 1, 1, 12, 0, 0)


def test_first_good_review_uses_one_day():
    result = schedule(rating="remember", now=NOW)
    assert result.interval == 1
    assert result.repetitions == 1
    assert result.ef == 2.5
    assert result.next_review_time == NOW + timedelta(days=1)
    assert result.is_wrong is False and result.low is False
    assert result.mastery == 60  # 新卡视为 50，记得 +10


def test_easy_then_remember_sequence():
    r1 = schedule(rating="easy", now=NOW)
    assert r1.quality == 5
    assert r1.interval == 1 and r1.repetitions == 1
    assert r1.ef == 2.6  # EF + 0.1
    assert r1.mastery == 68

    r2 = schedule(
        rating="easy",
        ef=r1.ef,
        interval=r1.interval,
        repetitions=r1.repetitions,
        mastery=r1.mastery,
        now=r1.next_review_time,
    )
    assert r2.interval == 6 and r2.repetitions == 2
    assert r2.ef == 2.7
    assert r2.mastery == 86

    r3 = schedule(
        rating="remember",
        ef=r2.ef,
        interval=r2.interval,
        repetitions=r2.repetitions,
        mastery=r2.mastery,
        now=r2.next_review_time,
    )
    # remember(q=4) 不改变 EF；第 3 次间隔 = round(6 * 2.7) = 16
    assert r3.ef == 2.7
    assert r3.repetitions == 3
    assert r3.interval == 16
    assert r3.next_review_time == r2.next_review_time + timedelta(days=16)
    assert r3.mastery == 96
    assert r3.is_wrong is False


def test_forgot_resets_and_marks_wrong():
    result = schedule(rating="forgot", ef=2.5, interval=10, repetitions=4, mastery=60, now=NOW)
    assert result.quality == 0
    assert result.repetitions == 0
    assert result.interval == 1
    assert result.ef == 1.7  # 2.5 + (0.1 - 5*(0.08+5*0.02)) = 1.7
    assert result.is_wrong is True and result.low is True
    assert result.mastery == 40  # 60 - 20


def test_vague_is_low_and_interval_one_day():
    result = schedule(rating="vague", now=NOW)
    assert result.quality == 2
    assert result.repetitions == 0
    assert result.interval == 1
    assert result.ef == 2.18
    assert result.is_wrong is True
    assert result.mastery == 45


def test_new_card_mastery_floor_and_ceiling():
    assert schedule(rating="forgot", now=NOW).mastery == 30  # 50 - 20
    assert schedule(rating="easy", mastery=95, now=NOW).mastery == 100
    assert schedule(rating="forgot", mastery=15, now=NOW).mastery == 10


def test_ef_floor_is_one_point_three():
    ef = 2.5
    for _ in range(20):
        ef = update_ef(ef, 0)
    assert ef == MIN_EF == 1.3


def test_invalid_rating_rejected():
    with pytest.raises(ValidationError):
        schedule(rating="master", now=NOW)
