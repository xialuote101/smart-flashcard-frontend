"""数据访问层：封装 SQLAlchemy 会话与常用查询，兼容 SQLite（开发/测试）与 MySQL（部署）。

每个方法独立开关会话，可供后台线程池并发调用。
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from sqlalchemy import create_engine, event, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from .exceptions import ConflictError, NotFoundError, ValidationError
from .models import (
    Base,
    DocumentChunk,
    Flashcard,
    GenerationTask,
    KeywordCache,
    KnowledgeSet,
    ReviewLog,
    SourceDocument,
)
from .serializers import (
    chunk_to_dict,
    document_to_dict,
    flashcard_to_dict,
    review_log_to_dict,
    task_to_dict,
)
from .timeutil import utc_now

_INTERRUPTED_ERROR = "服务重启，任务被中断，请点击重试"
_ACTIVE_STATUSES = ("queued", "generating")


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class Repository:
    """数据库仓储。``database_url`` 形如 ``sqlite:///./ai_dev.sqlite3`` 或 ``mysql+pymysql://...``。"""

    def __init__(self, database_url: str, *, echo: bool = False):
        self.database_url = database_url
        kwargs: dict[str, Any] = {"echo": echo, "pool_pre_ping": True}
        if database_url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
            if database_url.rstrip("/") in ("sqlite:", "sqlite://", "sqlite:///:memory:") or database_url in (
                "sqlite://",
                "sqlite:///:memory:",
            ):
                from sqlalchemy.pool import StaticPool

                kwargs["poolclass"] = StaticPool
        elif database_url.startswith("mysql"):
            # MySQL 连接可能因 wait_timeout 被服务端断开，定期回收。
            kwargs["pool_recycle"] = 3600
        self.engine = create_engine(database_url, **kwargs)

        if database_url.startswith("sqlite"):

            @event.listens_for(self.engine, "connect")
            def _set_sqlite_pragma(dbapi_connection, _connection_record):  # pragma: no cover - 驱动回调
                cursor = dbapi_connection.cursor()
                try:
                    cursor.execute("PRAGMA foreign_keys=ON")
                    cursor.execute("PRAGMA journal_mode=WAL")
                except Exception:
                    pass
                finally:
                    cursor.close()

        self._Session = sessionmaker(bind=self.engine, expire_on_commit=False)

    # ------------------------------------------------------------------ 基础
    def create_all(self) -> None:
        Base.metadata.create_all(self.engine)

    def dispose(self) -> None:
        self.engine.dispose()

    @contextmanager
    def session(self) -> Iterator[Session]:
        db = self._Session()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    # ------------------------------------------------------------ 知识集（最小）
    def create_knowledge_set(self, name: str) -> int:
        with self.session() as db:
            row = KnowledgeSet(name=name, created_at=utc_now())
            db.add(row)
            db.flush()
            return row.id

    def list_knowledge_sets(self) -> list[dict[str, Any]]:
        with self.session() as db:
            rows = db.scalars(select(KnowledgeSet).order_by(KnowledgeSet.id.asc())).all()
            return [{"id": r.id, "name": r.name} for r in rows]

    # ---------------------------------------------------------------- 文档与切块
    def create_document(
        self,
        *,
        name: str,
        ext: str,
        size_bytes: int,
        text_length: int,
        chunks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = utc_now()
        with self.session() as db:
            doc = SourceDocument(
                name=name,
                ext=ext,
                size_bytes=size_bytes,
                text_length=text_length,
                chunk_count=len(chunks),
                created_at=now,
            )
            db.add(doc)
            db.flush()
            rows: list[DocumentChunk] = []
            for idx, item in enumerate(chunks):
                row = DocumentChunk(
                    document_id=doc.id,
                    seq=idx,
                    chapter=item["chapter"],
                    text=item["text"],
                    char_count=item.get("char_count", len(item["text"])),
                )
                db.add(row)
                rows.append(row)
            db.flush()
            return document_to_dict(doc, rows)

    def list_documents(self) -> list[dict[str, Any]]:
        with self.session() as db:
            docs = db.scalars(select(SourceDocument).order_by(SourceDocument.id.desc())).all()
            return [document_to_dict(d) for d in docs]

    def get_document(self, doc_id: int) -> dict[str, Any] | None:
        with self.session() as db:
            doc = db.get(SourceDocument, doc_id)
            return document_to_dict(doc) if doc is not None else None

    def get_chunks(self, doc_id: int) -> list[dict[str, Any]]:
        with self.session() as db:
            doc = db.get(SourceDocument, doc_id)
            rows = db.scalars(
                select(DocumentChunk).where(DocumentChunk.document_id == doc_id).order_by(DocumentChunk.seq.asc())
            ).all()
            result = []
            for row in rows:
                item = chunk_to_dict(row)
                item["docName"] = doc.name if doc is not None else ""
                result.append(item)
            return result

    def get_chunks_by_ids(self, chunk_ids: list[int]) -> list[dict[str, Any]]:
        if not chunk_ids:
            return []
        with self.session() as db:
            rows = db.execute(
                select(DocumentChunk, SourceDocument.name)
                .join(SourceDocument, SourceDocument.id == DocumentChunk.document_id)
                .where(DocumentChunk.id.in_(list(chunk_ids)))
            ).all()
            result = []
            for chunk, doc_name in rows:
                item = chunk_to_dict(chunk)
                item["docName"] = doc_name or ""
                result.append(item)
            return result

    def find_chunks_by_chapter(self, chapter: str) -> list[dict[str, Any]]:
        """按章节名找回文档切块：先精确匹配，找不到再按包含关系模糊匹配（跨文档）。"""
        query = (chapter or "").strip()
        if not query:
            return []
        with self.session() as db:
            exact = db.execute(
                select(DocumentChunk, SourceDocument.name)
                .join(SourceDocument, SourceDocument.id == DocumentChunk.document_id)
                .where(DocumentChunk.chapter == query)
                .order_by(SourceDocument.id.asc(), DocumentChunk.seq.asc())
            ).all()
            rows = exact
            if not rows:
                pattern = f"%{_escape_like(query)}%"
                rows = db.execute(
                    select(DocumentChunk, SourceDocument.name)
                    .join(SourceDocument, SourceDocument.id == DocumentChunk.document_id)
                    .where(DocumentChunk.chapter.like(pattern, escape="\\"))
                    .order_by(SourceDocument.id.asc(), DocumentChunk.seq.asc())
                ).all()
            result = []
            for chunk, doc_name in rows:
                item = chunk_to_dict(chunk)
                item["docName"] = doc_name or ""
                result.append(item)
            return result

    # ------------------------------------------------------------------ 生成任务
    def create_task(
        self,
        *,
        set_id: int,
        source_type: str,
        title: str,
        params: dict[str, Any],
        status: str = "queued",
        total: int = 0,
        done: int = 0,
        progress: int = 0,
        preview: list[dict[str, Any]] | None = None,
        error: str = "",
        cached: bool = False,
    ) -> dict[str, Any]:
        now = utc_now()
        with self.session() as db:
            row = GenerationTask(
                set_id=set_id,
                source_type=source_type,
                status=status,
                progress=progress,
                total=total,
                done=done,
                title=title,
                params_json=_dump(params),
                preview_json=_dump(preview or []),
                error=error or "",
                cached=bool(cached),
                confirmed_at=None,
                created_at=now,
                updated_at=now,
            )
            db.add(row)
            db.flush()
            return task_to_dict(row)

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with self.session() as db:
            row = db.get(GenerationTask, task_id)
            return task_to_dict(row) if row is not None else None

    def list_tasks(self) -> list[dict[str, Any]]:
        with self.session() as db:
            rows = db.scalars(select(GenerationTask).order_by(GenerationTask.id.desc())).all()
            return [task_to_dict(r) for r in rows]

    def update_task(self, task_id: int, **fields: Any) -> dict[str, Any] | None:
        """按字段更新任务；params/preview 传 Python 对象，内部转 JSON。"""
        allowed = {"status", "progress", "total", "done", "title", "params", "preview", "error", "cached", "confirmed_at"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"update_task 不支持的字段：{sorted(unknown)}")
        with self.session() as db:
            row = db.get(GenerationTask, task_id)
            if row is None:
                return None
            for key, value in fields.items():
                if key == "params":
                    row.params_json = _dump(value)
                elif key == "preview":
                    row.preview_json = _dump(value if value is not None else [])
                else:
                    setattr(row, key, value)
            row.updated_at = utc_now()
            db.flush()
            return task_to_dict(row)

    def mark_interrupted_tasks(self) -> int:
        """服务启动时把上次进程遗留的 queued/generating 任务标记为 failed，可手动重试。"""
        now = utc_now()
        with self.session() as db:
            result = db.execute(
                update(GenerationTask)
                .where(GenerationTask.status.in_(_ACTIVE_STATUSES))
                .values(status="failed", error=_INTERRUPTED_ERROR, updated_at=now)
            )
            return int(result.rowcount or 0)

    def confirm_task_cards(self, task_id: int, cards: list[dict[str, Any]], confirmed_at: datetime) -> int:
        """原子确认入库：校验任务状态 -> 插入闪卡 -> 标记任务已确认。"""
        with self.session() as db:
            row = db.get(GenerationTask, task_id)
            if row is None:
                raise NotFoundError("生成任务不存在")
            if row.confirmed_at is not None:
                raise ConflictError("该任务已确认入库，请勿重复提交")
            if row.status in _ACTIVE_STATUSES:
                raise ConflictError("任务尚未生成完成，请稍后再确认入库")
            if row.status == "failed":
                raise ValidationError("任务生成失败，没有可用的预览卡片，请先重试")
            if not cards:
                raise ValidationError("没有可入库的闪卡")
            now = confirmed_at
            for card in cards:
                db.add(
                    Flashcard(
                        set_id=row.set_id,
                        question=card["question"],
                        answer=card["answer"],
                        type=card["type"],
                        options_json=_dump(card.get("options") or []),
                        explanation=card.get("explanation") or "",
                        source_json=_dump(card["source"]) if card.get("source") is not None else None,
                        ef=float(card.get("ef", 2.5)),
                        interval_days=int(card.get("interval", 0)),
                        repetitions=int(card.get("repetitions", 0)),
                        next_review_time=card.get("next_review_time", now),
                        mastery=int(card.get("mastery", 0)),
                        is_wrong=bool(card.get("is_wrong", False)),
                        created_at=now,
                        updated_at=now,
                    )
                )
            row.confirmed_at = now
            row.status = "completed"
            row.progress = 100
            row.updated_at = now
            db.flush()
            return len(cards)

    # ---------------------------------------------------------------- 关键词缓存
    def get_keyword_cache(self, cache_key: str) -> dict[str, Any] | None:
        with self.session() as db:
            row = db.scalar(select(KeywordCache).where(KeywordCache.cache_key == cache_key))
            if row is None:
                return None
            try:
                cards = json.loads(row.cards_json or "[]")
            except (ValueError, TypeError):
                cards = []
            return {
                "keyword": row.keyword,
                "difficulty": row.difficulty,
                "cardType": row.card_type,
                "count": row.count,
                "cards": cards,
            }

    def put_keyword_cache(
        self,
        cache_key: str,
        *,
        keyword: str,
        difficulty: str,
        card_type: str,
        count: int,
        cards: list[dict[str, Any]],
    ) -> None:
        now = utc_now()
        with self.session() as db:
            row = db.scalar(select(KeywordCache).where(KeywordCache.cache_key == cache_key))
            if row is None:
                row = KeywordCache(cache_key=cache_key, created_at=now)
                db.add(row)
            row.keyword = keyword
            row.difficulty = difficulty
            row.card_type = card_type
            row.count = count
            row.cards_json = _dump(cards)
            row.updated_at = now
            db.flush()

    # ---------------------------------------------------------------- 闪卡与复习
    def insert_flashcards(self, set_id: int, cards: list[dict[str, Any]]) -> int:
        """批量插入闪卡（供测试/种子数据使用）。每张卡需含 SM-2 初始字段。"""
        now = utc_now()
        with self.session() as db:
            for card in cards:
                db.add(
                    Flashcard(
                        set_id=set_id,
                        question=card["question"],
                        answer=card["answer"],
                        type=card.get("type", "qa"),
                        options_json=_dump(card.get("options") or []),
                        explanation=card.get("explanation") or "",
                        source_json=_dump(card["source"]) if card.get("source") is not None else None,
                        ef=float(card.get("ef", 2.5)),
                        interval_days=int(card.get("interval", 0)),
                        repetitions=int(card.get("repetitions", 0)),
                        next_review_time=card.get("next_review_time", now),
                        mastery=int(card.get("mastery", 0)),
                        is_wrong=bool(card.get("is_wrong", False)),
                        created_at=now,
                        updated_at=now,
                    )
                )
            db.flush()
            return len(cards)

    def get_flashcard(self, card_id: int) -> dict[str, Any] | None:
        with self.session() as db:
            row = db.get(Flashcard, card_id)
            return flashcard_to_dict(row) if row is not None else None

    def list_flashcards(self) -> list[dict[str, Any]]:
        with self.session() as db:
            rows = db.scalars(select(Flashcard).order_by(Flashcard.id.asc())).all()
            return [flashcard_to_dict(r) for r in rows]

    def list_due_flashcards(self, now_utc: datetime) -> list[dict[str, Any]]:
        """每日复习队列：下次复习时间 <= 当前时间。"""
        with self.session() as db:
            rows = db.scalars(
                select(Flashcard)
                .where(Flashcard.next_review_time <= now_utc)
                .order_by(Flashcard.next_review_time.asc(), Flashcard.id.asc())
            ).all()
            return [flashcard_to_dict(r) for r in rows]

    def list_wrong_flashcards(self) -> list[dict[str, Any]]:
        """错题队列：最近一次评分低分的卡，掌握度低的优先（薄弱优先）。"""
        with self.session() as db:
            rows = db.scalars(
                select(Flashcard)
                .where(Flashcard.is_wrong.is_(True))
                .order_by(Flashcard.mastery.asc(), Flashcard.id.asc())
            ).all()
            return [flashcard_to_dict(r) for r in rows]

    def apply_review(
        self,
        card_id: int,
        *,
        ef: float,
        interval: int,
        repetitions: int,
        next_review_time: datetime,
        mastery: int,
        is_wrong: bool,
        rating: str,
        quality: int,
        reviewed_at: datetime,
    ) -> dict[str, Any]:
        """写入一次评分：更新闪卡状态并追加复习日志（同一事务）。"""
        with self.session() as db:
            card = db.get(Flashcard, card_id)
            if card is None:
                raise NotFoundError("闪卡不存在")
            card.ef = float(ef)
            card.interval_days = int(interval)
            card.repetitions = int(repetitions)
            card.next_review_time = next_review_time
            card.mastery = int(mastery)
            card.is_wrong = bool(is_wrong)
            card.updated_at = reviewed_at
            db.add(
                ReviewLog(
                    card_id=card_id,
                    rating=rating,
                    quality=int(quality),
                    reviewed_at=reviewed_at,
                    ef_after=float(ef),
                    interval_after=int(interval),
                    repetitions_after=int(repetitions),
                    next_review_time=next_review_time,
                )
            )
            db.flush()
            return flashcard_to_dict(card)

    def list_review_logs(self) -> list[dict[str, Any]]:
        with self.session() as db:
            rows = db.scalars(select(ReviewLog).order_by(ReviewLog.reviewed_at.asc(), ReviewLog.id.asc())).all()
            return [review_log_to_dict(r) for r in rows]

    # ------------------------------------------------------------------ 统计辅助
    def count_flashcards(self) -> int:
        with self.session() as db:
            return int(db.scalar(select(func.count()).select_from(Flashcard)) or 0)
