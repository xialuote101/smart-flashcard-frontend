"""数据库模型（SQLAlchemy 2.0）。

表名与设计文档草案保持一致：
- knowledge_set / source_document / document_chunk / generation_task / flashcard / review_log / keyword_cache
说明：
- ``knowledge_set`` 由开发 B 的业务模型维护，这里只建最小结构用于独立演示与统计读取；
  联调时以 B 的正式表为准（若已存在同名表，create_all 不会改动它）。
- ``generation_task.set_id``、``flashcard.set_id`` 故意不加外键，避免与 B 的迁移顺序强耦合。
- ``flashcard.interval`` 在 MySQL 中是关键字，列名使用 ``interval_days``，API 字段仍为 ``interval``。
- 时间列统一存 naive UTC。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .timeutil import utc_now

# SQLite 用 TEXT（不限长）；MySQL 用 LONGTEXT，避免预览 JSON / 题目原文超过 TEXT 64KB。
LONG_TEXT = Text().with_variant(LONGTEXT(), "mysql")


class Base(DeclarativeBase):
    pass


class KnowledgeSet(Base):
    """知识集（最小结构，仅用于独立演示与统计时读取名称）。"""

    __tablename__ = "knowledge_set"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)


class SourceDocument(Base):
    """上传并解析后的来源文档。"""

    __tablename__ = "source_document"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    ext: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    text_length: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)


class DocumentChunk(Base):
    """文档切块（带章节与序号，是卡片出处的依据）。"""

    __tablename__ = "document_chunk"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("source_document.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chapter: Mapped[str] = mapped_column(String(255), nullable=False, default="全文")
    text: Mapped[str] = mapped_column(LONG_TEXT, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class GenerationTask(Base):
    """统一生成任务：文本粘贴 / 文档整书（或章节、薄弱章节再生成）/ 关键词。"""

    __tablename__ = "generation_task"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    set_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    params_json: Mapped[str] = mapped_column(LONG_TEXT, nullable=False, default="{}")
    preview_json: Mapped[str] = mapped_column(LONG_TEXT, nullable=False, default="[]")
    error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cached: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)


class Flashcard(Base):
    """闪卡：内容 + SM-2 间隔重复状态。"""

    __tablename__ = "flashcard"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    set_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    question: Mapped[str] = mapped_column(LONG_TEXT, nullable=False)
    answer: Mapped[str] = mapped_column(LONG_TEXT, nullable=False)
    type: Mapped[str] = mapped_column(String(10), nullable=False, default="qa")
    options_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    explanation: Mapped[str] = mapped_column(LONG_TEXT, nullable=False, default="")
    source_json: Mapped[str | None] = mapped_column(Text, nullable=True, default=None)
    ef: Mapped[float] = mapped_column(Float, nullable=False, default=2.5)
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_review_time: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    mastery: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_wrong: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)


class ReviewLog(Base):
    """每次评分产生的复习日志（统计与间隔调整依据）。"""

    __tablename__ = "review_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    card_id: Mapped[int] = mapped_column(
        ForeignKey("flashcard.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rating: Mapped[str] = mapped_column(String(10), nullable=False)
    quality: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True, default=utc_now)
    ef_after: Mapped[float] = mapped_column(Float, nullable=False, default=2.5)
    interval_after: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    repetitions_after: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_review_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class KeywordCache(Base):
    """关键词生成结果缓存（按关键词+难度+题型+数量）。"""

    __tablename__ = "keyword_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cache_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    keyword: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    difficulty: Mapped[str] = mapped_column(String(10), nullable=False, default="medium")
    card_type: Mapped[str] = mapped_column(String(10), nullable=False, default="qa")
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cards_json: Mapped[str] = mapped_column(LONG_TEXT, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utc_now, onupdate=utc_now)
