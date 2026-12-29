"""配置加载测试：.env 文件解析与系统环境变量优先级。"""

from __future__ import annotations

import os
from pathlib import Path

from app.ai import config as config_module
from app.ai.config import Settings


def test_dotenv_file_fills_missing_env_and_does_not_override_system_env(tmp_path, monkeypatch):
    for name in ("AI_LLM_API_KEY", "AI_LLM_MODEL", "AI_LLM_TIMEOUT", "AI_LLM_TEMPERATURE", "OTHER_SETTING"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AI_LLM_MODEL", "from-system")

    fixture = tmp_path / "env_fixture.txt"
    fixture.write_text(
        "\n".join(
            [
                "# 注释行",
                'AI_LLM_API_KEY="sk-dotenv-test"',
                "export AI_LLM_TIMEOUT=90",
                "AI_LLM_TEMPERATURE=0.7  # 行尾注释",
                "AI_LLM_MODEL=from-file",
                "OTHER_SETTING=should-be-ignored",
                "",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(config_module, "_dotenv_paths", lambda: [fixture])

    settings = Settings.from_env()

    assert settings.llm_api_key == "sk-dotenv-test"  # 引号已去掉
    assert settings.llm_timeout == 90.0
    assert settings.llm_temperature == 0.7
    assert settings.llm_model == "from-system"  # 系统环境变量优先于 .env
    assert "OTHER_SETTING" not in os.environ  # 非 AI_ 前缀不加载


def test_missing_dotenv_file_is_ignored(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, "_dotenv_paths", lambda: [tmp_path / "not-exists.env"])
    monkeypatch.delenv("AI_LLM_API_KEY", raising=False)
    settings = Settings.from_env()
    assert settings.llm_api_key == ""


def test_default_dotenv_candidates_point_to_cwd_and_backend_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    backend_dir = Path(__file__).resolve().parents[3]  # tests/ -> ai/ -> app/ -> backend/
    candidates = config_module._dotenv_paths()
    assert candidates[0] == tmp_path / ".env"
    assert candidates[1] == backend_dir / ".env"
