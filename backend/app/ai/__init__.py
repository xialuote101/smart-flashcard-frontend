"""智能闪卡学习系统 · AI 后端模块（开发 C 负责）。

本包提供：
- 文档解析与章节切块（extraction / chunking）
- 大模型调用、Prompt 模板、JSON 校验与重试、关键词缓存（llm_client / prompts / card_parser / generation）
- 整书异步分批生成与生成任务编排（service）
- SM-2 间隔重复算法、每日复习队列、错题队列（sm2 / service）
- 统计聚合（stats）
- 独立演示用 FastAPI 路由（api / standalone）

对外统一入口：``app.ai.service.AIService``（供开发 B 的业务后端复用）或直接挂载
``app.ai.api.router``。运行方式见本目录 README.md。
"""

__version__ = "1.0.0"

__all__ = ["__version__"]
