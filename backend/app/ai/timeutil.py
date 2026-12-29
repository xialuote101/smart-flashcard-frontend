"""时间工具：内部统一使用不带时区的 UTC 时间（naive UTC），对外输出带 Z 的 ISO 字符串。"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def utc_now() -> datetime:
    """当前 UTC 时间（naive），便于存入 SQLite / MySQL DATETIME。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_iso(dt: datetime | None) -> str | None:
    """把 naive UTC 时间序列化为带 Z 的 ISO 字符串（前端可直接 new Date()）。"""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def from_iso(value: str | datetime) -> datetime:
    """把 ISO 字符串解析为 naive UTC 时间。"""
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def local_date(dt_utc: datetime, offset_hours: int) -> date:
    """把 naive UTC 时间转换为指定时区偏移下的本地日期（统计按本地日聚合）。"""
    tz = timezone(timedelta(hours=offset_hours))
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=timezone.utc)
    return dt_utc.astimezone(tz).date()
