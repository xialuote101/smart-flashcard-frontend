"""ORM 对象 -> 对外的 camelCase 字典（与前端 contract.js 的字段约定一致）。"""

from __future__ import annotations

import json
from typing import Any

from .timeutil import to_iso


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return default


def chunk_to_dict(chunk: Any) -> dict[str, Any]:
    return {
        "id": chunk.id,
        "documentId": chunk.document_id,
        "index": chunk.seq,
        "chapter": chunk.chapter,
        "text": chunk.text,
        "charCount": chunk.char_count,
    }


def document_to_dict(doc: Any, chunks: list[Any] | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": doc.id,
        "name": doc.name,
        "ext": doc.ext,
        "size": doc.size_bytes,
        "textLength": doc.text_length,
        "chunkCount": doc.chunk_count,
        # 前端 mock 的文档列表使用 chapterCount 表示块数，这里两边都给出，便于前端直接替换。
        "chapterCount": doc.chunk_count,
        "createdAt": to_iso(doc.created_at),
    }
    if chunks is not None:
        data["chunks"] = [chunk_to_dict(c) for c in chunks]
    return data


def flashcard_to_dict(card: Any) -> dict[str, Any]:
    return {
        "id": card.id,
        "setId": card.set_id,
        "type": card.type,
        "question": card.question,
        "answer": card.answer,
        "options": _loads(card.options_json, []),
        "explanation": card.explanation,
        "source": _loads(card.source_json, None),
        "ef": round(float(card.ef), 4),
        "interval": card.interval_days,
        "repetitions": card.repetitions,
        "nextReviewTime": to_iso(card.next_review_time),
        "mastery": card.mastery,
        "isWrong": bool(card.is_wrong),
    }


def review_log_to_dict(log: Any) -> dict[str, Any]:
    return {
        "id": log.id,
        "cardId": log.card_id,
        "rating": log.rating,
        "quality": log.quality,
        "reviewedAt": to_iso(log.reviewed_at),
        "efAfter": round(float(log.ef_after), 4),
        "intervalAfter": log.interval_after,
        "repetitionsAfter": log.repetitions_after,
        "nextReviewTime": to_iso(log.next_review_time),
    }


def task_to_dict(task: Any) -> dict[str, Any]:
    """任务内部字典（含 params，供服务端执行用；对前端输出前请用 service.public_task）。"""
    preview = _loads(task.preview_json, [])
    confirmed = task.confirmed_at is not None
    return {
        "id": task.id,
        "setId": task.set_id,
        "sourceType": task.source_type,
        "status": task.status,
        "progress": task.progress,
        "total": task.total,
        "done": task.done,
        "title": task.title,
        "createdAt": to_iso(task.created_at),
        "updatedAt": to_iso(task.updated_at),
        # 已确认入库的任务不再展示可入库预览，避免前端误以为可以重复确认。
        "preview": [] if confirmed else preview,
        "error": task.error or "",
        "cached": bool(task.cached),
        "confirmed": confirmed,
        "confirmedAt": to_iso(task.confirmed_at),
        "params": _loads(task.params_json, {}),
    }
