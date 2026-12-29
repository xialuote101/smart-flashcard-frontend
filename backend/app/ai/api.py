"""AI 模块 HTTP 接口（FastAPI APIRouter，前缀 /api）。

路由与前端 ``frontend/src/api/contract.js`` 的接口草案一一对应：
- 文档：POST /api/documents/upload、GET /api/documents、GET /api/documents/{id}/chunks
- 生成：POST /api/generation/text|document|keyword、GET /api/generation/tasks、
        GET /api/generation/tasks/{id}、POST /api/generation/tasks/{id}/retry、
        POST /api/generation/tasks/{id}/confirm
- 复习：GET /api/review/daily、POST /api/review/{cardId}/rating、GET /api/review/wrong、
        POST /api/review/regenerate-chapter
- 统计：GET /api/stats/dashboard
- 健康检查：GET /api/ai/health

服务实例由应用在 ``app.state.ai_service`` 中提供（standalone.create_app 会自动注入；
开发 B 整合进主后端时可在自己的启动流程里赋值，或直接调用 AIService 方法）。

本模块不做登录鉴权（属于开发 B 的 /api/auth 范围）；独立演示时任何人可访问，
正式部署请在开发 B 的网关/中间件中按其权限方案保护这些路由。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, File, HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from .exceptions import (
    AIError,
    ConflictError,
    DocumentParseError,
    LLMConfigError,
    LLMError,
    NotFoundError,
    ValidationError,
)
from .service import AIService
from .timeutil import to_iso, utc_now

router = APIRouter(prefix="/api", tags=["ai"])


def _service(request: Request) -> AIService:
    service = getattr(request.app.state, "ai_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="AI 服务尚未初始化，请检查应用启动流程")
    return service


def _call(fn: Any, *args: Any, **kwargs: Any) -> Any:
    """把 AI 模块异常统一转换为带中文 detail 的 HTTPException。"""
    try:
        return fn(*args, **kwargs)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except DocumentParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LLMConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# --------------------------------------------------------------------------- 健康检查


@router.get("/ai/health")
def ai_health(request: Request) -> dict[str, Any]:
    service = _service(request)
    settings = service.settings
    return {
        "status": "ok",
        "llmConfigured": bool((settings.llm_api_key or "").strip()),
        "llmModel": settings.llm_model,
        "database": "sqlite" if settings.database_url.startswith("sqlite") else "mysql",
        "time": to_iso(utc_now()),
    }


# --------------------------------------------------------------------------- 文档


@router.post("/documents/upload")
async def upload_document(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    service = _service(request)
    limit = service.settings.max_upload_bytes
    try:
        data = await file.read(limit + 1)
    finally:
        await file.close()
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"文件大小不能超过 {limit // (1024 * 1024)} MB")
    filename = file.filename or "未命名"
    result = await run_in_threadpool(_call, service.upload_document, filename, data)
    return result


@router.get("/documents")
def list_documents(request: Request) -> list[dict[str, Any]]:
    service = _service(request)
    return _call(service.list_documents)


@router.get("/documents/{doc_id}/chunks")
def document_chunks(request: Request, doc_id: int) -> list[dict[str, Any]]:
    service = _service(request)
    return _call(service.get_document_chunks, doc_id)


# --------------------------------------------------------------------------- 生成


@router.post("/generation/text")
def create_text_task(request: Request, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    service = _service(request)
    return _call(service.create_text_task, payload)


@router.post("/generation/document")
def create_document_task(request: Request, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    service = _service(request)
    return _call(service.create_document_task, payload)


@router.post("/generation/keyword")
def create_keyword_task(request: Request, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    service = _service(request)
    return _call(service.create_keyword_task, payload)


@router.get("/generation/tasks")
def list_tasks(request: Request) -> list[dict[str, Any]]:
    service = _service(request)
    return _call(service.list_tasks)


@router.get("/generation/tasks/{task_id}")
def get_task(request: Request, task_id: int) -> dict[str, Any]:
    service = _service(request)
    return _call(service.get_task, task_id)


@router.post("/generation/tasks/{task_id}/retry")
def retry_task(request: Request, task_id: int) -> dict[str, Any]:
    service = _service(request)
    return _call(service.retry_task, task_id)


@router.post("/generation/tasks/{task_id}/confirm")
def confirm_task(request: Request, task_id: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    service = _service(request)
    return _call(service.confirm_task, task_id, payload)


# --------------------------------------------------------------------------- 复习


@router.get("/review/daily")
def daily_queue(request: Request) -> list[dict[str, Any]]:
    service = _service(request)
    return _call(service.get_daily_queue)


@router.get("/review/wrong")
def wrong_queue(request: Request) -> list[dict[str, Any]]:
    service = _service(request)
    return _call(service.get_wrong_queue)


@router.post("/review/regenerate-chapter")
def regenerate_chapter(request: Request, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    service = _service(request)
    return _call(service.create_regenerate_chapter_task, payload)


@router.post("/review/{card_id}/rating")
def submit_rating(request: Request, card_id: int, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    service = _service(request)
    return _call(service.submit_rating, card_id, payload.get("rating"))


# --------------------------------------------------------------------------- 统计


@router.get("/stats/dashboard")
def dashboard(request: Request) -> dict[str, Any]:
    service = _service(request)
    return _call(service.dashboard)
