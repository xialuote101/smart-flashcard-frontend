"""AI 模块的统一异常类型。

API 层按类型映射为 HTTP 状态码：
- ValidationError / DocumentParseError -> 422
- NotFoundError -> 404
- ConflictError -> 409
- LLMConfigError -> 503
- LLMError / GenerationError / 其他 AIError -> 502
"""

from __future__ import annotations


class AIError(Exception):
    """AI 模块异常基类。"""


class ValidationError(AIError, ValueError):
    """请求参数不合法。"""


class NotFoundError(AIError, LookupError):
    """资源不存在。"""


class ConflictError(AIError):
    """状态冲突（例如任务未完成、重复确认入库、重复重试）。"""


class DocumentParseError(AIError, ValueError):
    """文档解析失败（格式/大小/扫描件等）。"""


class LLMError(AIError):
    """大模型调用失败（网络、超时、HTTP 错误、返回为空等）。"""


class LLMConfigError(LLMError):
    """大模型尚未配置（缺少 API Key 等）。"""


class GenerationError(AIError):
    """生成结果不可用（例如模型连续返回无法解析的内容）。"""
