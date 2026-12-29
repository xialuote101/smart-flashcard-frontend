"""卡片生成编排：构造 Prompt -> 调大模型 -> 解析校验 -> 不达标时带反馈重试。

- 网络/鉴权等 LLMError 向上抛出（由任务层记为失败，可手动重试）；
- JSON 不合法、卡片不达标或数量不足属于“模型输出质量问题”，会追加反馈重试
  parse_max_retries 次，并保留所有尝试中有效卡片最多的一次。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from .card_parser import CardParseError, parse_cards
from .exceptions import ValidationError
from .prompts import (
    CARD_TYPE_LABELS,
    SYSTEM_PROMPT,
    build_document_prompt,
    build_keyword_prompt,
    build_text_prompt,
)


@dataclass
class GenerationOutcome:
    cards: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    requests: int = 0

    @property
    def has_cards(self) -> bool:
        return bool(self.cards)


def keyword_cache_key(keyword: str, count: int, card_type: str, difficulty: str) -> str:
    raw = "|".join([str(keyword).strip().lower(), str(count), str(card_type), str(difficulty)])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _generate_with_retries(
    llm: Any,
    prompt: str,
    *,
    expected_type: str,
    count: int,
    chunk_refs: list[dict[str, Any]] | None = None,
    doc_name: str = "",
    parse_retries: int = 1,
) -> GenerationOutcome:
    best_cards: list[dict[str, Any]] = []
    errors: list[str] = []
    request_count = 0
    current_prompt = prompt
    label = CARD_TYPE_LABELS.get(expected_type, "闪卡")
    attempts = max(0, int(parse_retries)) + 1

    for attempt in range(attempts):
        request_count += 1
        raw = llm.generate(current_prompt, system=SYSTEM_PROMPT)  # LLMError 向上抛
        try:
            parsed = parse_cards(
                raw,
                expected_type=expected_type,
                count=count,
                chunk_refs=chunk_refs,
                doc_name=doc_name,
            )
        except CardParseError as exc:
            errors = [str(exc)]
            parsed = None
        if parsed is not None:
            if len(parsed.cards) > len(best_cards):
                best_cards = parsed.cards
            errors = list(parsed.errors)
            if len(best_cards) >= count:
                break
        if attempt < attempts - 1:
            problem = "；".join(errors[:5]) if errors else f"仅得到 {len(best_cards)} 张，少于要求的 {count} 张"
            current_prompt = (
                prompt
                + "\n\n【上次输出不合格，请修正后重新输出】"
                + f"上次输出存在的问题：{problem}。"
                + f"请严格生成 {count} 张符合要求的{label}，只输出一个合法的 JSON 对象，不要输出 JSON 以外的任何内容。"
            )

    return GenerationOutcome(cards=best_cards[:count], errors=errors, requests=request_count)


def generate_text(llm: Any, text: str, count: int, card_type: str, *, parse_retries: int = 1) -> GenerationOutcome:
    prompt = build_text_prompt(text, count, card_type)
    return _generate_with_retries(
        llm, prompt, expected_type=card_type, count=count, chunk_refs=None, doc_name="", parse_retries=parse_retries
    )


def generate_keyword(
    llm: Any,
    keyword: str,
    count: int,
    card_type: str,
    difficulty: str,
    *,
    parse_retries: int = 1,
) -> GenerationOutcome:
    prompt = build_keyword_prompt(keyword, count, card_type, difficulty)
    return _generate_with_retries(
        llm, prompt, expected_type=card_type, count=count, chunk_refs=None, doc_name="", parse_retries=parse_retries
    )


def generate_for_chunks(
    llm: Any,
    chunks: list[dict[str, Any]],
    *,
    count: int,
    card_type: str,
    parse_retries: int = 1,
) -> GenerationOutcome:
    """为一批文档切块生成 count 张带出处的卡片。chunks 需含 chapter、text，可选 docName。"""
    if not chunks:
        raise ValidationError("没有可用于出题的文档片段")
    doc_names = []
    for chunk in chunks:
        name = str(chunk.get("docName") or "").strip()
        if name and name not in doc_names:
            doc_names.append(name)
    doc_name = doc_names[0] if len(doc_names) == 1 else "、".join(doc_names)
    prompt = build_document_prompt(chunks, count, card_type, doc_name=doc_names[0] if doc_names else "")
    return _generate_with_retries(
        llm,
        prompt,
        expected_type=card_type,
        count=count,
        chunk_refs=list(chunks),
        doc_name=doc_name,
        parse_retries=parse_retries,
    )
