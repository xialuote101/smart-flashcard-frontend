"""运行配置：全部来自环境变量（也会自动加载本机 .env），密钥不入库、不写进仓库。"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path


def _dotenv_paths() -> list[Path]:
    """本机 .env 候选文件：当前工作目录的 .env、backend/.env（按顺序读取）。"""
    backend_dir = Path(__file__).resolve().parents[2]
    return [Path.cwd() / ".env", backend_dir / ".env"]


def _apply_dotenv(path: Path) -> None:
    """把一个 .env 文件中的 AI_* 配置写入环境变量（不覆盖已存在的系统环境变量）。

    这样拿到大模型 Key 之后，只需在 backend/.env 里写上
    ``AI_LLM_API_KEY=sk-...`` 并重启服务即可，无需每次在终端设置。
    """
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, _, value = line.partition("=")
        key = key.strip()
        if not key.startswith("AI_"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].rstrip()
        if os.environ.get(key, "") == "":
            os.environ[key] = value


def _env_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"环境变量 {name} 必须是整数，当前值为 {raw!r}") from exc


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ValueError(f"环境变量 {name} 必须是数字，当前值为 {raw!r}") from exc


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on", "y")


@dataclass(frozen=True)
class Settings:
    """AI 模块配置。默认值面向本地开发（SQLite + DeepSeek OpenAI 兼容接口）。"""

    # ---- 大模型（OpenAI 兼容 /chat/completions）----
    llm_api_base: str = "https://api.deepseek.com/v1"
    llm_api_key: str = ""
    llm_model: str = "deepseek-chat"
    llm_timeout: float = 60.0
    llm_max_retries: int = 2
    llm_temperature: float = 0.3
    llm_max_tokens: int = 8192
    llm_json_mode: bool = True
    parse_max_retries: int = 1  # JSON / 卡片不达标时带反馈再试的次数

    # ---- 存储与后台任务 ----
    database_url: str = "sqlite:///./ai_dev.sqlite3"
    auto_create_tables: bool = True
    task_max_workers: int = 2
    timezone_offset_hours: int = 8

    # ---- 输入限制与切块参数 ----
    max_upload_bytes: int = 20 * 1024 * 1024
    max_text_chars: int = 20000
    max_keyword_chars: int = 50
    chunk_target_chars: int = 800
    chunk_max_chars: int = 1000
    batch_max_chars: int = 3500

    # ---- 独立演示服务的 CORS 允许来源（逗号分隔）----
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @classmethod
    def from_env(cls) -> "Settings":
        for path in _dotenv_paths():
            _apply_dotenv(path)
        base = cls()
        return replace(
            base,
            llm_api_base=_env_str("AI_LLM_API_BASE", base.llm_api_base),
            llm_api_key=_env_str("AI_LLM_API_KEY", base.llm_api_key),
            llm_model=_env_str("AI_LLM_MODEL", base.llm_model),
            llm_timeout=_env_float("AI_LLM_TIMEOUT", base.llm_timeout),
            llm_max_retries=_env_int("AI_LLM_MAX_RETRIES", base.llm_max_retries),
            llm_temperature=_env_float("AI_LLM_TEMPERATURE", base.llm_temperature),
            llm_max_tokens=_env_int("AI_LLM_MAX_TOKENS", base.llm_max_tokens),
            llm_json_mode=_env_bool("AI_LLM_JSON_MODE", base.llm_json_mode),
            parse_max_retries=_env_int("AI_PARSE_MAX_RETRIES", base.parse_max_retries),
            database_url=_env_str("AI_DATABASE_URL", base.database_url),
            auto_create_tables=_env_bool("AI_AUTO_CREATE_TABLES", base.auto_create_tables),
            task_max_workers=_env_int("AI_TASK_MAX_WORKERS", base.task_max_workers),
            timezone_offset_hours=_env_int("AI_TIMEZONE_OFFSET_HOURS", base.timezone_offset_hours),
            max_upload_bytes=_env_int("AI_MAX_UPLOAD_BYTES", base.max_upload_bytes),
            max_text_chars=_env_int("AI_MAX_TEXT_CHARS", base.max_text_chars),
            max_keyword_chars=_env_int("AI_MAX_KEYWORD_CHARS", base.max_keyword_chars),
            chunk_target_chars=_env_int("AI_CHUNK_TARGET_CHARS", base.chunk_target_chars),
            chunk_max_chars=_env_int("AI_CHUNK_MAX_CHARS", base.chunk_max_chars),
            batch_max_chars=_env_int("AI_BATCH_MAX_CHARS", base.batch_max_chars),
            cors_origins=_env_str("AI_CORS_ORIGINS", base.cors_origins),
        )

    def validate(self) -> None:
        """配置数值的基本校验（在服务初始化时调用）。"""
        if self.max_upload_bytes <= 0:
            raise ValueError("AI_MAX_UPLOAD_BYTES 必须大于 0")
        if self.max_text_chars <= 0:
            raise ValueError("AI_MAX_TEXT_CHARS 必须大于 0")
        if not (0 < self.chunk_target_chars <= self.chunk_max_chars):
            raise ValueError("切块参数需满足 0 < AI_CHUNK_TARGET_CHARS <= AI_CHUNK_MAX_CHARS")
        if self.batch_max_chars < self.chunk_max_chars:
            raise ValueError("AI_BATCH_MAX_CHARS 不能小于 AI_CHUNK_MAX_CHARS")
        if self.task_max_workers < 1:
            raise ValueError("AI_TASK_MAX_WORKERS 至少为 1")
        if self.llm_max_retries < 0 or self.parse_max_retries < 0:
            raise ValueError("重试次数不能为负数")
