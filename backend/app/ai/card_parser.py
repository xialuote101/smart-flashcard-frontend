"""大模型输出的 JSON 抽取与卡片校验/规范化。

设计目标：
- 兼容模型常见的“```json 代码块”“前后夹带说明文字”“直接返回数组”等情况；
- 对每张卡逐项校验，无效卡记录原因并跳过，不因一张坏卡丢掉整批；
- 单选题答案必须落在选项内、判断题选项固定为 正确/错误；
- 文档来源的卡片按模型给出的 chunk 编号回填出处 {docName, chapter, excerpt}，
  excerpt 若不能在该片段原文中找到则回退为片段开头的原文，保证出处真实。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .exceptions import AIError

CARD_TYPES = ("qa", "single", "judge")

_JSON_DECODER = json.JSONDecoder()


class CardParseError(AIError):
    """模型输出无法解析为卡片列表。"""


class CardFormatError(AIError):
    """单张卡片字段不符合要求。"""


@dataclass
class ParsedCards:
    cards: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.cards)


def extract_json_payload(raw: str) -> Any:
    """从模型文本中抽取 JSON 值（对象或数组）。"""
    if not isinstance(raw, str) or not raw.strip():
        raise CardParseError("模型返回内容为空")
    text = raw.strip().lstrip("\ufeff")
    fence = re.match(r"^```(?:json|JSON)?\s*\n?(.*?)\n?```\s*$", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # 文本前后夹带说明：从左到右找第一个能完整解析的 JSON 对象/数组
    for index, char in enumerate(text):
        if char in "[{":
            try:
                value, _end = _JSON_DECODER.raw_decode(text, index)
                return value
            except json.JSONDecodeError:
                continue
    raise CardParseError("模型返回的内容不是合法 JSON")


def _as_card_list(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("cards", "data", "items", "result"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
        if "question" in payload and "answer" in payload:
            return [payload]
    raise CardParseError("JSON 中缺少 cards 卡片数组")


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return ""


def _strip_option_label(text: str) -> str:
    return re.sub(r"^[A-Da-d][\.、．:：\)）]\s*", "", text.strip()).strip()


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _normalize_single(answer: str, raw_options: Any) -> tuple[list[str], str]:
    options: list[str] = []
    if isinstance(raw_options, list):
        for raw in raw_options:
            if not isinstance(raw, (str, int, float)) or isinstance(raw, bool):
                continue
            option = _strip_option_label(str(raw))
            if option and option not in options:
                options.append(option)
    if not options:
        raise CardFormatError("单选题缺少 options 选项")

    answer_clean = _strip_option_label(answer)
    if answer_clean not in options:
        letter = re.fullmatch(r"([A-Da-d])", answer.strip())
        if letter:
            idx = ord(letter.group(1).upper()) - ord("A")
            if 0 <= idx < len(options):
                answer_clean = options[idx]
            else:
                raise CardFormatError("单选题答案字母超出选项范围")
        else:
            # 模型没有把答案文本放进选项：兜底追加，保证前端判分可用
            options.append(answer_clean)
    if len(options) < 2:
        raise CardFormatError("单选题至少需要 2 个不同选项")
    if not answer_clean:
        raise CardFormatError("单选题答案为空")
    return options, answer_clean


def _normalize_judge(answer: str) -> tuple[list[str], str]:
    if not (answer.startswith("正确") or answer.startswith("错误")):
        raise CardFormatError("判断题 answer 必须以「正确」或「错误」开头")
    return ["正确", "错误"], answer


def _resolve_chunk(item: dict[str, Any], chunk_refs: list[dict[str, Any]]) -> dict[str, Any]:
    raw = item.get("chunk")
    if raw is None:
        raw = item.get("chunkIndex")
    if raw is None:
        raw = item.get("sourceChunk")
    index: int | None = None
    if isinstance(raw, bool) or raw is None:
        index = None
    elif isinstance(raw, int):
        index = raw
    elif isinstance(raw, float) and raw.is_integer():
        index = int(raw)
    elif isinstance(raw, str):
        match = re.search(r"\d+", raw)
        if match:
            index = int(match.group(0))
    if index is None or index < 1 or index > len(chunk_refs):
        index = 1
    return chunk_refs[index - 1]


def _build_source(item: dict[str, Any], chunk_refs: list[dict[str, Any]], doc_name: str) -> dict[str, str] | None:
    if not chunk_refs:
        return None
    chunk = _resolve_chunk(item, chunk_refs)
    chunk_text = str(chunk.get("text") or "").strip()
    excerpt = _text(item.get("excerpt"))
    if not excerpt or _compact(excerpt) not in _compact(chunk_text):
        excerpt = re.sub(r"\s+", " ", chunk_text)[:80].strip()
    else:
        excerpt = re.sub(r"\s+", " ", excerpt)[:120].strip()
    return {
        "docName": str(doc_name or chunk.get("docName") or "").strip()[:255],
        "chapter": str(chunk.get("chapter") or "全文").strip()[:255],
        "excerpt": excerpt,
    }


def _normalize_card(
    item: Any,
    expected_type: str,
    *,
    chunk_refs: list[dict[str, Any]] | None,
    doc_name: str,
) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise CardFormatError("卡片不是 JSON 对象")
    question = _text(item.get("question"))
    answer = _text(item.get("answer"))
    if not question:
        raise CardFormatError("question 为空")
    if not answer:
        raise CardFormatError("answer 为空")
    explanation = _text(item.get("explanation"))

    if expected_type == "single":
        options, answer = _normalize_single(answer, item.get("options"))
    elif expected_type == "judge":
        options, answer = _normalize_judge(answer)
    else:
        options = []

    source = None
    if chunk_refs is not None:
        source = _build_source(item, chunk_refs, doc_name)

    return {
        "type": expected_type,
        "question": question,
        "answer": answer,
        "options": options,
        "explanation": explanation,
        "source": source,
    }


def parse_cards(
    raw: str,
    *,
    expected_type: str,
    count: int,
    chunk_refs: list[dict[str, Any]] | None = None,
    doc_name: str = "",
) -> ParsedCards:
    """解析模型输出，返回最多 count 张有效且题目不重复的卡片草稿，以及被跳过的原因。"""
    if expected_type not in CARD_TYPES:
        raise CardParseError(f"不支持的题型：{expected_type}")
    payload = extract_json_payload(raw)
    items = _as_card_list(payload)
    if not items:
        raise CardParseError("模型没有返回任何卡片")

    result = ParsedCards()
    seen: set[str] = set()
    for index, item in enumerate(items, start=1):
        if len(result.cards) >= count:
            break
        try:
            card = _normalize_card(item, expected_type, chunk_refs=chunk_refs, doc_name=doc_name)
        except CardFormatError as exc:
            result.errors.append(f"第 {index} 张卡无效：{exc}")
            continue
        key = re.sub(r"\s+", "", card["question"]).lower()
        if key in seen:
            result.errors.append(f"第 {index} 张卡与前面的题目重复，已忽略")
            continue
        seen.add(key)
        result.cards.append(card)
    if not result.cards:
        detail = "；".join(result.errors[:3]) if result.errors else "没有有效卡片"
        raise CardParseError(f"没有解析出有效卡片：{detail}")
    return result
