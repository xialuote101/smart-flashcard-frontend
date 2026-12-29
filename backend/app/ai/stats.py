"""统计聚合（纯函数，便于单测）：把闪卡、复习日志、知识集聚合为看板数据。

输出字段与前端 StatsView 的约定一致：
{streak, dueCount, wrongRatio, todayReviewed, todayAccuracy,
 daily: [{date, reviewedCount, accuracy(0~1), ratings:{forgot,vague,remember,easy}}],
 perSet: [{id, name, mastery, count, wrongCount}],
 chapters: [{set, chapter, mastery}]}
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from .sm2 import RATINGS, RATING_QUALITY
from .timeutil import from_iso, local_date

DAILY_WINDOW_DAYS = 28


def _avg_half_up(values: list[int]) -> int:
    if not values:
        return 0
    return int(math.floor(sum(values) / len(values) + 0.5))


def _parse_time(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return from_iso(value)
    if isinstance(value, str) and value.strip():
        try:
            return from_iso(value)
        except ValueError:
            return None
    return None


def build_dashboard(
    *,
    now: datetime,
    cards: list[dict[str, Any]],
    logs: list[dict[str, Any]],
    sets: list[dict[str, Any]] | None = None,
    timezone_offset_hours: int = 8,
) -> dict[str, Any]:
    """聚合看板数据。``now`` 为 naive UTC 时间；日期按 timezone_offset_hours 给出的本地时区聚合。"""
    now_utc = _parse_time(now) or now
    today: date = local_date(now_utc, timezone_offset_hours)
    sets = sets or []

    # ---- 复习日志按本地日期聚合 ----
    parsed_logs: list[tuple[date, str, int]] = []
    for log in logs:
        dt = _parse_time(log.get("reviewedAt"))
        if dt is None:
            continue
        rating = str(log.get("rating") or "")
        quality = log.get("quality")
        if quality is None:
            quality = RATING_QUALITY.get(rating, 0)
        try:
            parsed_logs.append((local_date(dt, timezone_offset_hours), rating, int(quality)))
        except (TypeError, ValueError):
            continue

    dates_with_review = {d for d, _, _ in parsed_logs}

    # ---- 连续学习天数：今天有记录从今天往前数，否则从昨天往前数 ----
    cursor = today if today in dates_with_review else today - timedelta(days=1)
    streak = 0
    while cursor in dates_with_review:
        streak += 1
        cursor -= timedelta(days=1)

    # ---- 近 28 天每日统计 ----
    window_start = today - timedelta(days=DAILY_WINDOW_DAYS - 1)
    buckets: dict[date, dict[str, Any]] = {
        window_start + timedelta(days=i): {
            "reviewedCount": 0,
            "correct": 0,
            "ratings": {r: 0 for r in RATINGS},
        }
        for i in range(DAILY_WINDOW_DAYS)
    }
    for day, rating, quality in parsed_logs:
        bucket = buckets.get(day)
        if bucket is None:
            continue
        bucket["reviewedCount"] += 1
        if rating in bucket["ratings"]:
            bucket["ratings"][rating] += 1
        if quality >= 3:
            bucket["correct"] += 1

    daily: list[dict[str, Any]] = []
    for day in sorted(buckets):
        bucket = buckets[day]
        count = bucket["reviewedCount"]
        daily.append(
            {
                "date": day.isoformat(),
                "reviewedCount": count,
                "accuracy": round(bucket["correct"] / count, 4) if count else 0,
                "ratings": bucket["ratings"],
            }
        )

    today_bucket = buckets[today]
    today_reviewed = today_bucket["reviewedCount"]
    today_accuracy = int(round(today_bucket["correct"] / today_reviewed * 100)) if today_reviewed else 0

    # ---- 闪卡相关指标 ----
    total_cards = len(cards)
    wrong_count = sum(1 for c in cards if c.get("isWrong"))
    wrong_ratio = int(round(wrong_count / total_cards * 100)) if total_cards else 0

    due_count = 0
    for card in cards:
        due_at = _parse_time(card.get("nextReviewTime"))
        if due_at is not None and due_at <= now_utc:
            due_count += 1

    # ---- 知识集名称（知识集表 + 数据中出现的未知 setId 兜底）----
    set_names: dict[int, str] = {}
    set_order: list[int] = []
    for item in sets:
        try:
            sid = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        if sid not in set_names:
            set_order.append(sid)
            set_names[sid] = str(item.get("name") or f"知识集 {sid}")

    cards_by_set: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for card in cards:
        try:
            sid = int(card.get("setId") or 0)
        except (TypeError, ValueError):
            sid = 0
        cards_by_set[sid].append(card)
        if sid not in set_names:
            set_names[sid] = f"知识集 {sid}"
            set_order.append(sid)

    per_set: list[dict[str, Any]] = []
    for sid in set_order:
        group = cards_by_set.get(sid, [])
        per_set.append(
            {
                "id": sid,
                "name": set_names[sid],
                "mastery": _avg_half_up([int(c.get("mastery") or 0) for c in group]),
                "count": len(group),
                "wrongCount": sum(1 for c in group if c.get("isWrong")),
            }
        )

    # ---- 章节掌握度：按 (setId, source.chapter) 分组 ----
    chapter_buckets: dict[tuple[int, str], list[int]] = defaultdict(list)
    for card in cards:
        source = card.get("source")
        if not isinstance(source, dict):
            continue
        chapter = str(source.get("chapter") or "").strip()
        if not chapter:
            continue
        try:
            sid = int(card.get("setId") or 0)
        except (TypeError, ValueError):
            sid = 0
        chapter_buckets[(sid, chapter)].append(int(card.get("mastery") or 0))

    chapters: list[dict[str, Any]] = []
    for sid, chapter in sorted(chapter_buckets, key=lambda key: (key[0], key[1])):
        chapters.append(
            {
                "set": set_names.get(sid, f"知识集 {sid}"),
                "chapter": chapter,
                "mastery": _avg_half_up(chapter_buckets[(sid, chapter)]),
            }
        )

    return {
        "streak": streak,
        "dueCount": due_count,
        "wrongRatio": wrong_ratio,
        "todayReviewed": today_reviewed,
        "todayAccuracy": today_accuracy,
        "daily": daily,
        "perSet": per_set,
        "chapters": chapters,
    }
