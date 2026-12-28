"""独立演示入口：不依赖开发 B 的业务后端，直接运行 AI 模块的全部接口。

本地运行（在仓库根目录，使用已安装依赖的 Python）：
    set PYTHONPATH=backend
    python -m uvicorn app.ai.standalone:app --host 127.0.0.1 --port 8000

注意：这是开发 C 模块的独立演示/联调入口，只包含 AI 相关接口（文档解析、生成任务、
复习评分、统计）。登录、知识集管理、闪卡列表等仍由开发 B 的主后端提供。
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .api import router
from .service import AIService


def create_app(service: AIService | None = None) -> FastAPI:
    """创建独立应用。传入 ``service`` 时复用它（测试/嵌入场景），否则启动时按环境变量创建。"""
    injected = service

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        svc = injected or AIService()
        app.state.ai_service = svc
        try:
            yield
        finally:
            if injected is None:
                svc.shutdown()

    app = FastAPI(
        title="智能闪卡学习系统 · 开发 C AI 服务（独立演示）",
        description="文档解析与切块、大模型出题、SM-2 间隔重复、统计看板。完整业务请使用团队主后端。",
        version=__version__,
        lifespan=lifespan,
    )
    origins = [o.strip() for o in (service.settings.cors_origins if service is not None else AIService_default_origins()) if o.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins or ["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    app.include_router(router)
    return app


def AIService_default_origins() -> str:
    """未注入 service 时从环境变量读取 CORS 允许来源（与服务初始化使用同一配置）。"""
    from .config import Settings

    return Settings.from_env().cors_origins


app = create_app()
