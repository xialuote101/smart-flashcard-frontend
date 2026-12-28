"""AI 服务门面：文档解析入库、三种生成入口、异步任务、确认入库、复习评分、统计看板。

开发 B 的业务后端可直接实例化 ``AIService`` 后调用本类方法（见 README“与开发 B 集成”），
也可以直接挂载 ``app.ai.api.router`` 使用本模块自带的 HTTP 接口。

任务状态约定（与前端一致）：
- queued     ：已创建、等待后台执行（文档生成、薄弱章节再出题、所有重试）
- generating ：执行中
- partial    ：完成但部分失败或数量不足，preview 中有可入库的卡片
- completed  ：达到请求数量（确认入库后仍为 completed，并记录 confirmed_at）
- failed     ：失败，error 给出原因，可调用 retry_task 重试

同步 vs 异步：
- 文本粘贴、关键词首次生成：同步完成后返回（preview 立即可用）；失败时任务记为 failed 并抛 GenerationError。
- 文档整书/章节生成、薄弱章节再出题、以及任何 retry：提交后台线程池后立即返回任务。
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable

from .card_parser import CARD_TYPES
from .chunking import allocate_batch_counts, plan_batches, split_into_chunks
from .config import Settings
from .exceptions import (
    AIError,
    ConflictError,
    DocumentParseError,
    GenerationError,
    LLMError,
    NotFoundError,
    ValidationError,
)
from .extraction import extract_text
from .generation import (
    generate_for_chunks,
    generate_keyword,
    generate_text,
    keyword_cache_key,
)
from .llm_client import LLMClient
from .repository import Repository
from .sm2 import DEFAULT_EF, RATINGS, schedule
from .stats import build_dashboard
from .timeutil import to_iso, utc_now

logger = logging.getLogger("app.ai.service")

DIFFICULTIES = ("easy", "medium", "hard")
SOURCE_TYPES = ("text", "document", "keyword")
TASK_STATUSES = ("queued", "generating", "partial", "completed", "failed")
_PUBLIC_TASK_FIELDS = (
    "id",
    "setId",
    "sourceType",
    "status",
    "progress",
    "total",
    "done",
    "title",
    "createdAt",
    "preview",
    "error",
    "cached",
)


# --------------------------------------------------------------------------- 辅助


def _truncate(text: str, limit: int = 600) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _require_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or value is None:
        raise ValidationError(f"{name}必须是整数")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        stripped = value.strip()
        body = stripped[1:] if stripped[:1] in "+-" else stripped
        if body.isdigit():
            return int(stripped)
    raise ValidationError(f"{name}必须是整数")


def _require_id(value: Any, name: str) -> int:
    number = _require_int(value, name)
    if number < 1:
        raise ValidationError(f"{name}必须是正整数")
    return number


def _require_count(value: Any, low: int, high: int) -> int:
    number = _require_int(value, "生成数量")
    if not (low <= number <= high):
        raise ValidationError(f"生成数量需在 {low}~{high} 之间")
    return number


def _require_str(value: Any, name: str) -> str:
    if not isinstance(value, str):
        raise ValidationError(f"{name}必须是非空文本")
    stripped = value.strip()
    if not stripped:
        raise ValidationError(f"{name}不能为空")
    return stripped


def _require_card_type(value: Any) -> str:
    if value not in CARD_TYPES:
        raise ValidationError("题型必须是 qa / single / judge 之一")
    return str(value)


def _require_difficulty(value: Any) -> str:
    if value not in DIFFICULTIES:
        raise ValidationError("难度必须是 easy / medium / hard 之一")
    return str(value)


def _payload_dict(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValidationError("请求体必须是 JSON 对象")
    return payload


def public_task(task: dict[str, Any] | None) -> dict[str, Any] | None:
    """只保留对前端公开的任务字段（去掉服务端内部参数 params/confirmed 等）。"""
    if task is None:
        return None
    return {key: task.get(key) for key in _PUBLIC_TASK_FIELDS}


def _preview_card(set_id: int, draft: dict[str, Any], now: datetime) -> dict[str, Any]:
    """把生成草稿包装成与闪卡对象同构的预览（id=0，初始 SM-2 状态，待确认入库后才有真实 id）。"""
    return {
        "id": 0,
        "setId": set_id,
        "type": draft.get("type", "qa"),
        "question": draft.get("question", ""),
        "answer": draft.get("answer", ""),
        "options": list(draft.get("options") or []),
        "explanation": draft.get("explanation", ""),
        "source": draft.get("source"),
        "ef": DEFAULT_EF,
        "interval": 0,
        "repetitions": 0,
        "nextReviewTime": to_iso(now),
        "mastery": 0,
        "isWrong": False,
    }


def _normalize_source(source: Any) -> dict[str, str] | None:
    """把预览中可能被用户编辑过的 source 规范为 {docName, chapter, excerpt} 或 None。"""
    if source is None:
        return None
    if isinstance(source, str):
        text = source.strip()
        if not text:
            return None
        return {"docName": "", "chapter": "", "excerpt": text[:200]}
    if not isinstance(source, dict):
        raise ValidationError("source 格式错误")
    doc_name = str(source.get("docName") or "").strip()[:255]
    chapter = str(source.get("chapter") or "").strip()[:255]
    excerpt = str(source.get("excerpt") or "").strip()[:200]
    if not (doc_name or chapter or excerpt):
        return None
    if doc_name and not chapter:
        raise ValidationError("文档来源闪卡需要填写出处章节")
    return {"docName": doc_name, "chapter": chapter, "excerpt": excerpt}


class AIService:
    """AI 模块对外门面。线程安全：可被 FastAPI 多线程/多请求共享。"""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        llm: Any | None = None,
        repository: Repository | None = None,
    ):
        self.settings = settings or Settings.from_env()
        self.settings.validate()
        self.repo = repository or Repository(self.settings.database_url)
        if self.settings.auto_create_tables:
            self.repo.create_all()
        self.llm = llm if llm is not None else LLMClient(self.settings)
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, self.settings.task_max_workers), thread_name_prefix="ai-task"
        )
        self._futures: dict[int, Future] = {}
        self._lock = threading.Lock()
        interrupted = self.repo.mark_interrupted_tasks()
        if interrupted:
            logger.warning("检测到 %d 个因服务重启而中断的生成任务，已标记为 failed，可手动重试", interrupted)

    # ------------------------------------------------------------------ 生命周期
    def shutdown(self, *, wait: bool = True) -> None:
        """关闭线程池并释放数据库连接（应用退出时调用）。"""
        self._executor.shutdown(wait=wait, cancel_futures=False)
        close = getattr(self.llm, "close", None)
        if callable(close):
            try:
                close()
            except Exception:  # pragma: no cover
                pass
        self.repo.dispose()

    close = shutdown

    # ------------------------------------------------------------------ 文档
    def upload_document(self, filename: str, data: bytes) -> dict[str, Any]:
        """解析上传文件 -> 章节切块 -> 入库；返回文档对象（含 chunks）。失败抛 DocumentParseError。"""
        extracted = extract_text(filename, data, max_bytes=self.settings.max_upload_bytes)
        chunks = split_into_chunks(
            extracted.text,
            target_chars=self.settings.chunk_target_chars,
            max_chars=self.settings.chunk_max_chars,
        )
        doc = self.repo.create_document(
            name=extracted.name,
            ext=extracted.ext,
            size_bytes=len(data),
            text_length=len(extracted.text),
            chunks=[{"chapter": c.chapter, "text": c.text, "char_count": c.char_count} for c in chunks],
        )
        logger.info("文档入库：id=%s name=%s ext=%s chunks=%d", doc["id"], doc["name"], doc["ext"], len(chunks))
        return doc

    def list_documents(self) -> list[dict[str, Any]]:
        return self.repo.list_documents()

    def get_document_chunks(self, doc_id: int) -> list[dict[str, Any]]:
        doc_id = _require_id(doc_id, "文档 ID")
        if self.repo.get_document(doc_id) is None:
            raise NotFoundError("文档不存在")
        return self.repo.get_chunks(doc_id)

    # ------------------------------------------------------------------ 任务基础
    def _must_task(self, task_id: Any) -> dict[str, Any]:
        tid = _require_id(task_id, "任务 ID")
        task = self.repo.get_task(tid)
        if task is None:
            raise NotFoundError("生成任务不存在")
        return task

    def get_task(self, task_id: int) -> dict[str, Any]:
        return public_task(self._must_task(task_id))  # type: ignore[return-value]

    def list_tasks(self) -> list[dict[str, Any]]:
        return [public_task(t) for t in self.repo.list_tasks()]  # type: ignore[misc]

    def wait_for_task(self, task_id: int, timeout: float = 30.0, interval: float = 0.02) -> dict[str, Any]:
        """轮询等待后台任务结束（供脚本/测试使用；HTTP 端由前端轮询）。"""
        import time

        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            task = self._must_task(task_id)
            if task["status"] not in ("queued", "generating"):
                return public_task(task)  # type: ignore[return-value]
            if time.monotonic() >= deadline:
                return public_task(task)  # type: ignore[return-value]
            time.sleep(interval)

    def _submit(self, task_id: int, fn: Callable[[int], Any]) -> None:
        def runner() -> None:
            try:
                fn(task_id)
            except Exception as exc:  # 兜底：线程内未预期异常也要把任务落为 failed，避免永远“生成中”
                logger.exception("生成任务 %s 执行异常", task_id)
                try:
                    self.repo.update_task(task_id, status="failed", error=_truncate(f"生成任务执行异常：{exc}"), progress=0)
                except Exception:  # pragma: no cover
                    logger.exception("标记任务 %s 失败状态时又出错", task_id)

        future = self._executor.submit(runner)
        with self._lock:
            self._futures[task_id] = future

        def _cleanup(_fut: Future, tid: int = task_id) -> None:
            with self._lock:
                self._futures.pop(tid, None)

        future.add_done_callback(_cleanup)

    # ------------------------------------------------------------------ 文本粘贴
    def create_text_task(self, payload: Any) -> dict[str, Any]:
        body = _payload_dict(payload)
        set_id = _require_id(body.get("setId"), "setId")
        text = _require_str(body.get("text"), "粘贴文本")
        if len(text) < 10:
            raise ValidationError("粘贴文本至少需要 10 个字符")
        if len(text) > self.settings.max_text_chars:
            raise ValidationError(
                f"粘贴文本过长（最多 {self.settings.max_text_chars} 字符），请改用文档上传按章节生成"
            )
        count = _require_count(body.get("count"), 1, 50)
        card_type = _require_card_type(body.get("type"))
        title = f"文本粘贴生成 · {text[:14].replace(chr(10), ' ')}…"
        params = {"setId": set_id, "text": text, "count": count, "type": card_type}
        task = self.repo.create_task(
            set_id=set_id,
            source_type="text",
            title=title,
            params=params,
            status="generating",
            total=count,
            done=0,
            progress=0,
        )
        finished = self._execute_text_task(task["id"])
        if finished["status"] == "failed":
            raise GenerationError(finished["error"] or "生成失败，请稍后重试")
        return public_task(finished)  # type: ignore[return-value]

    def _execute_text_task(self, task_id: int) -> dict[str, Any]:
        task = self._must_task(task_id)
        params = task["params"]
        set_id = int(params["setId"])
        text = str(params["text"])
        count = int(params["count"])
        card_type = str(params["type"])
        self.repo.update_task(task_id, status="generating", error="", progress=0, done=0)
        try:
            outcome = generate_text(
                self.llm, text, count, card_type, parse_retries=self.settings.parse_max_retries
            )
        except LLMError as exc:
            return self._finish_failed(task_id, str(exc))
        except Exception as exc:  # 非预期异常
            logger.exception("文本生成任务 %s 异常", task_id)
            return self._finish_failed(task_id, f"生成任务执行异常：{exc}")

        now = utc_now()
        preview = [_preview_card(set_id, draft, now) for draft in outcome.cards[:count]]
        if not preview:
            detail = "；".join(outcome.errors[:3]) if outcome.errors else "模型未返回有效闪卡"
            return self._finish_failed(task_id, f"未能生成有效闪卡：{detail}")
        status = "completed" if len(preview) >= count else "partial"
        error = ""
        if status == "partial":
            error = f"仅生成 {len(preview)}/{count} 张有效闪卡"
            if outcome.errors:
                error += "：" + "；".join(outcome.errors[:3])
        return self.repo.update_task(
            task_id,
            status=status,
            preview=preview,
            total=count,
            done=len(preview),
            progress=100,
            error=_truncate(error),
            cached=False,
        )  # type: ignore[return-value]

    def _finish_failed(self, task_id: int, message: str) -> dict[str, Any]:
        updated = self.repo.update_task(
            task_id, status="failed", error=_truncate(message or "生成失败，请稍后重试"), progress=0, preview=[], cached=False
        )
        return updated  # type: ignore[return-value]

    # ------------------------------------------------------------------ 关键词
    def create_keyword_task(self, payload: Any) -> dict[str, Any]:
        body = _payload_dict(payload)
        set_id = _require_id(body.get("setId"), "setId")
        keyword = _require_str(body.get("keyword"), "学习主题")
        if len(keyword) > self.settings.max_keyword_chars:
            raise ValidationError(f"学习主题不能超过 {self.settings.max_keyword_chars} 个字符")
        count = _require_count(body.get("count"), 1, 50)
        card_type = _require_card_type(body.get("type"))
        difficulty = _require_difficulty(body.get("difficulty"))
        params = {
            "setId": set_id,
            "keyword": keyword,
            "count": count,
            "type": card_type,
            "difficulty": difficulty,
        }
        task = self.repo.create_task(
            set_id=set_id,
            source_type="keyword",
            title=f"关键词：{keyword}",
            params=params,
            status="generating",
            total=count,
            done=0,
            progress=0,
        )
        finished = self._execute_keyword_task(task["id"])
        if finished["status"] == "failed":
            raise GenerationError(finished["error"] or "生成失败，请稍后重试")
        return public_task(finished)  # type: ignore[return-value]

    def _execute_keyword_task(self, task_id: int) -> dict[str, Any]:
        task = self._must_task(task_id)
        params = task["params"]
        set_id = int(params["setId"])
        keyword = str(params["keyword"])
        count = int(params["count"])
        card_type = str(params["type"])
        difficulty = str(params["difficulty"])
        base_title = f"关键词：{keyword}"
        self.repo.update_task(task_id, status="generating", error="", progress=0, done=0)

        cache_key = keyword_cache_key(keyword, count, card_type, difficulty)
        try:
            cached = self.repo.get_keyword_cache(cache_key)
        except Exception:  # 缓存读取失败不应影响正常生成
            logger.exception("读取关键词缓存失败，将直接调用大模型")
            cached = None

        if cached is not None and isinstance(cached.get("cards"), list) and cached["cards"]:
            now = utc_now()
            drafts = [d for d in cached["cards"] if isinstance(d, dict)][:count]
            preview = [_preview_card(set_id, draft, now) for draft in drafts]
            if preview:
                status = "completed" if len(preview) >= count else "partial"
                error = "" if status == "completed" else f"缓存中仅有 {len(preview)}/{count} 张有效闪卡"
                return self.repo.update_task(
                    task_id,
                    status=status,
                    title=f"{base_title}（命中缓存）",
                    preview=preview,
                    total=count,
                    done=len(preview),
                    progress=100,
                    error=error,
                    cached=True,
                )  # type: ignore[return-value]

        try:
            outcome = generate_keyword(
                self.llm, keyword, count, card_type, difficulty, parse_retries=self.settings.parse_max_retries
            )
        except LLMError as exc:
            return self._finish_failed(task_id, str(exc))
        except Exception as exc:
            logger.exception("关键词生成任务 %s 异常", task_id)
            return self._finish_failed(task_id, f"生成任务执行异常：{exc}")

        now = utc_now()
        drafts = outcome.cards[:count]
        preview = [_preview_card(set_id, draft, now) for draft in drafts]
        if not preview:
            detail = "；".join(outcome.errors[:3]) if outcome.errors else "模型未返回有效闪卡"
            return self._finish_failed(task_id, f"未能生成有效闪卡：{detail}")
        status = "completed" if len(preview) >= count else "partial"
        error = ""
        if status == "partial":
            error = f"仅生成 {len(preview)}/{count} 张有效闪卡"
            if outcome.errors:
                error += "：" + "；".join(outcome.errors[:3])
        else:
            # 只缓存完整结果，避免部分结果长期污染缓存
            try:
                self.repo.put_keyword_cache(
                    cache_key,
                    keyword=keyword,
                    difficulty=difficulty,
                    card_type=card_type,
                    count=count,
                    cards=drafts,
                )
            except Exception:
                logger.exception("写入关键词缓存失败（不影响本次生成结果）")
        return self.repo.update_task(
            task_id,
            status=status,
            title=base_title,
            preview=preview,
            total=count,
            done=len(preview),
            progress=100,
            error=_truncate(error),
            cached=False,
        )  # type: ignore[return-value]

    # ------------------------------------------------------------------ 文档生成
    def create_document_task(self, payload: Any) -> dict[str, Any]:
        body = _payload_dict(payload)
        set_id = _require_id(body.get("setId"), "setId")
        doc_id = _require_id(body.get("docId"), "docId")
        scope = body.get("scope")
        if scope not in ("whole", "chapters"):
            raise ValidationError("scope 必须是 whole（整本书）或 chapters（指定章节）")
        count = _require_count(body.get("count"), 1, 100)
        card_type = _require_card_type(body.get("type"))

        doc = self.repo.get_document(doc_id)
        if doc is None:
            raise NotFoundError("文档不存在，请先上传")
        all_chunks = self.repo.get_chunks(doc_id)
        if not all_chunks:
            raise ValidationError("文档没有可用的解析内容，请重新上传")

        if scope == "whole":
            selected = all_chunks
            scope_label = "整本书"
        else:
            raw_ids = body.get("chapterIds")
            if not isinstance(raw_ids, list) or not raw_ids:
                raise ValidationError("请至少选择一个章节")
            valid_ids = {c["id"] for c in all_chunks}
            chosen: list[int] = []
            for raw in raw_ids:
                cid = _require_id(raw, "章节 ID")
                if cid not in valid_ids:
                    raise ValidationError("所选章节不属于该文档或已被删除")
                if cid not in chosen:
                    chosen.append(cid)
            selected = [c for c in all_chunks if c["id"] in set(chosen)]
            chapters: list[str] = []
            for chunk in selected:
                if chunk["chapter"] not in chapters:
                    chapters.append(chunk["chapter"])
            scope_label = "、".join(chapters)[:80]

        title = _truncate(f"{doc['name']} · {scope_label}", 250)
        params = {
            "setId": set_id,
            "docId": doc_id,
            "docName": doc["name"],
            "chunkIds": [c["id"] for c in selected],
            "count": count,
            "type": card_type,
        }
        task = self.repo.create_task(
            set_id=set_id,
            source_type="document",
            title=title,
            params=params,
            status="queued",
            total=count,
            done=0,
            progress=0,
        )
        self._submit(task["id"], self._execute_document_task)
        return public_task(task)  # type: ignore[return-value]

    def _execute_document_task(self, task_id: int) -> dict[str, Any]:
        task = self._must_task(task_id)
        params = task["params"]
        set_id = int(params["setId"])
        count = int(params["count"])
        card_type = str(params["type"])
        chunk_ids = [int(x) for x in params.get("chunkIds", [])]

        self.repo.update_task(task_id, status="generating", error="", preview=[], progress=0, done=0, total=count)

        rows = self.repo.get_chunks_by_ids(chunk_ids)
        by_id = {c["id"]: c for c in rows}
        ordered = [by_id[cid] for cid in chunk_ids if cid in by_id]
        if not ordered:
            return self._finish_failed(task_id, "文档章节内容已失效（可能文档已被删除），请重新上传后再试")

        batches = plan_batches(ordered, max_chars=self.settings.batch_max_chars)
        allocations = allocate_batch_counts(batches, count)
        total_batches = sum(1 for n in allocations if n > 0)

        preview: list[dict[str, Any]] = []
        batch_errors: list[str] = []
        warnings: list[str] = []
        processed = 0

        for batch, n in zip(batches, allocations):
            if n <= 0:
                continue
            processed += 1
            try:
                outcome = generate_for_chunks(
                    self.llm,
                    batch,
                    count=n,
                    card_type=card_type,
                    parse_retries=self.settings.parse_max_retries,
                )
            except LLMError as exc:
                batch_errors.append(f"第 {processed}/{total_batches} 批生成失败：{exc}")
                continue
            except Exception as exc:
                logger.exception("文档任务 %s 第 %d 批处理异常", task_id, processed)
                batch_errors.append(f"第 {processed}/{total_batches} 批处理异常：{exc}")
                continue

            now = utc_now()
            new_cards = [_preview_card(set_id, draft, now) for draft in outcome.cards[:n]]
            preview.extend(new_cards)
            if outcome.errors:
                warnings.append(f"第 {processed} 批：" + "；".join(outcome.errors[:3]))
            self.repo.update_task(
                task_id,
                status="generating",
                preview=preview[:count],
                done=len(preview[:count]),
                progress=min(99, int(len(preview) / max(1, count) * 100)),
            )

        preview = preview[:count]
        if not preview:
            message = "；".join(batch_errors[:3]) if batch_errors else "没有生成任何有效闪卡"
            return self._finish_failed(task_id, f"生成失败：{message}")

        if len(preview) >= count and not batch_errors:
            status = "completed"
            error = ""
        else:
            status = "partial"
            parts = list(batch_errors[:3])
            if len(preview) < count:
                parts.insert(0, f"仅生成 {len(preview)}/{count} 张有效闪卡")
            if warnings:
                parts.append("部分卡片被忽略：" + "；".join(warnings[:2]))
            error = "；".join(parts)
        return self.repo.update_task(
            task_id,
            status=status,
            preview=preview,
            total=count,
            done=len(preview),
            progress=100,
            error=_truncate(error),
            cached=False,
        )  # type: ignore[return-value]

    # ------------------------------------------------------------------ 薄弱章节再出题
    def create_regenerate_chapter_task(self, payload: Any) -> dict[str, Any]:
        body = _payload_dict(payload)
        set_id = _require_id(body.get("setId"), "setId")
        chapter = _require_str(body.get("chapter"), "章节名称")
        if len(chapter) > 120:
            raise ValidationError("章节名称过长")
        count = _require_count(body.get("count"), 1, 30)

        matches = self.repo.find_chunks_by_chapter(chapter)
        if not matches:
            raise NotFoundError(
                f"未找到与章节「{chapter}」匹配的文档解析内容，请先在「新建生成」中上传并解析对应文档"
            )
        # 控制单次任务规模：按文档顺序取前 80 个切块
        matches = matches[:80]
        doc_names: list[str] = []
        for chunk in matches:
            name = str(chunk.get("docName") or "")
            if name and name not in doc_names:
                doc_names.append(name)
        doc_name = doc_names[0] if len(doc_names) == 1 else "、".join(doc_names)
        params = {
            "setId": set_id,
            "docId": None,
            "docName": doc_name,
            "chapter": chapter,
            "chunkIds": [c["id"] for c in matches],
            "count": count,
            "type": "qa",
        }
        task = self.repo.create_task(
            set_id=set_id,
            source_type="document",
            title=_truncate(f"薄弱章节再次出题：{chapter}", 250),
            params=params,
            status="queued",
            total=count,
            done=0,
            progress=0,
        )
        self._submit(task["id"], self._execute_document_task)
        return public_task(task)  # type: ignore[return-value]

    # ------------------------------------------------------------------ 重试 / 确认入库
    def retry_task(self, task_id: int) -> dict[str, Any]:
        task = self._must_task(task_id)
        if task.get("confirmed"):
            raise ConflictError("该任务已确认入库，不能重试")
        if task["status"] in ("queued", "generating"):
            raise ConflictError("任务正在执行中，请等待完成后再重试")
        if task["status"] not in ("failed", "partial", "completed"):
            raise ConflictError("当前任务状态不支持重试")
        if task["status"] in ("partial", "completed"):
            # 前端只在 failed 时启用“重试”，这里也拒绝，避免误覆盖已有预览
            raise ConflictError("只有失败的任务可以重试")

        source = task["sourceType"]
        runners = {
            "text": self._execute_text_task,
            "keyword": self._execute_keyword_task,
            "document": self._execute_document_task,
        }
        runner = runners.get(source)
        if runner is None:
            raise ConflictError("未知的任务来源类型，无法重试")

        updated = self.repo.update_task(
            task_id,
            status="queued",
            error="",
            progress=0,
            done=0,
            preview=[],
            total=int(task["params"].get("count", task["total"]) or task["total"]),
            cached=False,
        )
        self._submit(task_id, runner)
        return public_task(updated)  # type: ignore[return-value]

    def confirm_task(self, task_id: int, payload: Any) -> dict[str, Any]:
        """确认入库：接收前端预览中（可能经过用户编辑）的卡片列表并写入闪卡表。"""
        task = self._must_task(task_id)
        if task.get("confirmed"):
            raise ConflictError("该任务已确认入库，请勿重复提交")
        if task["status"] in ("queued", "generating"):
            raise ConflictError("任务尚未生成完成，请稍后再确认入库")
        if task["status"] == "failed":
            raise ValidationError("任务生成失败，没有可用的预览卡片，请先重试")

        if isinstance(payload, dict):
            cards = payload.get("cards")
        else:
            cards = payload
        if not isinstance(cards, list) or not cards:
            raise ValidationError("没有可入库的闪卡")
        if len(cards) > 200:
            raise ValidationError("单次确认入库的卡片数量过多（最多 200 张）")

        now = utc_now()
        normalized: list[dict[str, Any]] = []
        for index, raw in enumerate(cards, start=1):
            try:
                normalized.append(self._normalize_confirmed_card(raw, now=now))
            except ValidationError as exc:
                raise ValidationError(f"第 {index} 张卡片：{exc}") from exc

        count = self.repo.confirm_task_cards(task["id"], normalized, now)
        updated = self.repo.get_task(task["id"])
        logger.info("任务 %s 确认入库：%d 张卡片，setId=%s", task["id"], count, task["setId"])
        return {"count": count, "task": public_task(updated)}

    @staticmethod
    def _normalize_confirmed_card(raw: Any, *, now: datetime) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValidationError("卡片格式错误")
        question = str(raw.get("question") or "").strip()
        answer = str(raw.get("answer") or "").strip()
        if not question:
            raise ValidationError("题目不能为空")
        if not answer:
            raise ValidationError("答案不能为空")
        card_type = raw.get("type")
        if card_type not in CARD_TYPES:
            raise ValidationError("题型必须是 qa / single / judge 之一")
        explanation = str(raw.get("explanation") or "").strip()

        if card_type == "single":
            raw_options = raw.get("options")
            if not isinstance(raw_options, list):
                raise ValidationError("单选题至少需要 2 个选项")
            options: list[str] = []
            for item in raw_options:
                if item is None or isinstance(item, (dict, list)):
                    continue
                option = str(item).strip()
                if option and option not in options:
                    options.append(option)
            if len(options) < 2:
                raise ValidationError("单选题至少需要 2 个不同的选项")
            if answer not in options:
                # 兜底：答案不在选项中时补进选项，避免后端出现无法判分的题
                options.append(answer)
            if len(options) < 2:
                raise ValidationError("单选题至少需要 2 个不同的选项")
        elif card_type == "judge":
            options = ["正确", "错误"]
            if not (answer.startswith("正确") or answer.startswith("错误")):
                answer = "正确。" + answer
        else:
            options = []

        source = _normalize_source(raw.get("source"))
        return {
            "question": question,
            "answer": answer,
            "type": card_type,
            "options": options,
            "explanation": explanation,
            "source": source,
            "ef": DEFAULT_EF,
            "interval": 0,
            "repetitions": 0,
            "next_review_time": now,
            "mastery": 0,
            "is_wrong": False,
        }

    # ------------------------------------------------------------------ 复习
    def get_daily_queue(self, now: datetime | None = None) -> list[dict[str, Any]]:
        return self.repo.list_due_flashcards(now or utc_now())

    def get_wrong_queue(self) -> list[dict[str, Any]]:
        return self.repo.list_wrong_flashcards()

    def submit_rating(self, card_id: int, rating: Any, now: datetime | None = None) -> dict[str, Any]:
        """提交一次评分：按 SM-2 更新 ef/interval/repetitions/nextReviewTime/mastery/isWrong 并写日志。"""
        if rating not in RATINGS:
            raise ValidationError("评分必须是 forgot / vague / remember / easy 之一")
        card = self.repo.get_flashcard(_require_id(card_id, "闪卡 ID"))
        if card is None:
            raise NotFoundError("闪卡不存在")
        current_time = now or utc_now()
        result = schedule(
            rating=str(rating),
            ef=float(card.get("ef") or DEFAULT_EF),
            interval=int(card.get("interval") or 0),
            repetitions=int(card.get("repetitions") or 0),
            mastery=int(card.get("mastery") or 0),
            now=current_time,
        )
        updated = self.repo.apply_review(
            card["id"],
            ef=result.ef,
            interval=result.interval,
            repetitions=result.repetitions,
            next_review_time=result.next_review_time,
            mastery=result.mastery,
            is_wrong=result.is_wrong,
            rating=str(rating),
            quality=result.quality,
            reviewed_at=current_time,
        )
        return {"card": updated, "nextReviewTime": to_iso(result.next_review_time), "low": result.low}

    # ------------------------------------------------------------------ 统计
    def dashboard(self, now: datetime | None = None) -> dict[str, Any]:
        cards = self.repo.list_flashcards()
        logs = self.repo.list_review_logs()
        sets = self.repo.list_knowledge_sets()
        return build_dashboard(
            now=now or utc_now(),
            cards=cards,
            logs=logs,
            sets=sets,
            timezone_offset_hours=self.settings.timezone_offset_hours,
        )
