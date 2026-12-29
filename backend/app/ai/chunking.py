"""章节切块与分批计划。

流程：
1. 识别章节标题（「第X章/节/篇/部」、Chapter N、Markdown # 标题），无标题的内容归入「全文」；
2. 每个章节内按段落聚合切块，目标 500~1000 字（由 chunk_target_chars / chunk_max_chars 控制），
   超长段落按句切分，仍超长则硬切，保证不丢字；
3. 文档整书生成时把切块按 batch_max_chars 合并成若干批次，并把卡片数量按篇幅分配到各批次。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .exceptions import DocumentParseError
from .extraction import normalize_text

DEFAULT_TARGET_CHARS = 800
DEFAULT_MAX_CHARS = 1000
DEFAULT_BATCH_MAX_CHARS = 3500
DEFAULT_CHAPTER = "全文"

_CN_NUMBER = "一二三四五六七八九十百千万零〇两0-9０-９"
_HEADING_CN = re.compile(rf"^第\s*[{_CN_NUMBER}]+\s*[章节篇部]")
_HEADING_EN = re.compile(r"^(?:Chapter|CHAPTER|chapter)\s+\d+")
_HEADING_MD = re.compile(r"^#{1,3}\s+\S")
_SENTENCE_BOUNDARY = re.compile(r"(?<=[。！？!?；;])|(?<=[.!?])\s+|\n+")


@dataclass(frozen=True)
class TextChunk:
    index: int
    chapter: str
    text: str
    char_count: int


def _clean_heading(line: str) -> str:
    return re.sub(r"^#{1,3}\s+", "", line.strip()).strip()


def is_chapter_heading(line: str) -> bool:
    """保守地识别章节标题：短行、不以句末/列举标点结尾，且符合常见章节格式。"""
    s = (line or "").strip()
    if not s or len(s) > 40:
        return False
    if s.endswith(("。", "；", "，", "！", "？", ".", ",", ";", "：", ":")):
        return False
    return bool(_HEADING_CN.match(s) or _HEADING_EN.match(s) or _HEADING_MD.match(s))


def split_by_chapters(text: str) -> list[tuple[str, str]]:
    """把文本按章节标题拆分，返回 [(章节名, 章节内容)]（章节标题行本身不进入正文）。"""
    normalized = normalize_text(text)
    if not normalized:
        return []
    chapters: list[tuple[str, str]] = []
    current_chapter: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        content = "\n".join(buffer).strip()
        buffer = []
        if content:
            chapters.append((current_chapter or DEFAULT_CHAPTER, content))

    for line in normalized.split("\n"):
        if is_chapter_heading(line):
            flush()
            current_chapter = _clean_heading(line)[:255] or DEFAULT_CHAPTER
            continue
        buffer.append(line)
    flush()
    return chapters


def _split_sentences(paragraph: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_BOUNDARY.split(paragraph) if part and part.strip()]


def _join_unit(buffer: str, unit: str) -> str:
    if not buffer:
        return unit
    # 英文句子之间补一个空格；中文直接拼接
    if buffer[-1] in ".!?" and unit[:1].isascii() and unit[:1].isalnum():
        return buffer + " " + unit
    return buffer + unit


def _split_oversized_paragraph(paragraph: str, max_chars: int) -> list[str]:
    """把超长段落按句切成不超过 max_chars 的片段；单句仍超长时硬切。"""
    pieces: list[str] = []
    buffer = ""
    for sentence in _split_sentences(paragraph) or [paragraph]:
        if len(sentence) > max_chars:
            if buffer:
                pieces.append(buffer)
                buffer = ""
            pieces.extend(sentence[i : i + max_chars] for i in range(0, len(sentence), max_chars))
            continue
        if buffer and len(_join_unit(buffer, sentence)) > max_chars:
            pieces.append(buffer)
            buffer = sentence
        else:
            buffer = _join_unit(buffer, sentence)
    if buffer:
        pieces.append(buffer)
    return pieces


def split_into_chunks(
    text: str,
    *,
    target_chars: int = DEFAULT_TARGET_CHARS,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[TextChunk]:
    """按章节切块；每块不超过 max_chars，通常接近 target_chars（短章节/短段落可能更小）。"""
    if not (0 < target_chars <= max_chars):
        raise ValueError("切块参数需满足 0 < target_chars <= max_chars")
    chapters = split_by_chapters(text)
    if not chapters:
        raise DocumentParseError("文档未包含可用的文字内容")

    chunks: list[TextChunk] = []
    for chapter, content in chapters:
        units: list[str] = []
        for paragraph in (p.strip() for p in content.split("\n")):
            if not paragraph:
                continue
            units.extend(_split_oversized_paragraph(paragraph, max_chars))

        buffer = ""

        def flush() -> None:
            nonlocal buffer
            cleaned = buffer.strip()
            if cleaned:
                chunks.append(TextChunk(index=len(chunks), chapter=chapter[:255], text=cleaned, char_count=len(cleaned)))
            buffer = ""

        for unit in units:
            candidate = _join_unit(buffer, "\n" + unit) if buffer else unit
            # _join_unit 对 "\n" 开头不会补空格，结果为 buffer + "\n" + unit
            if buffer and len(candidate) > max_chars:
                flush()
                buffer = unit
            else:
                buffer = candidate
            if len(buffer) >= target_chars:
                flush()
        flush()

    if not chunks:
        raise DocumentParseError("文档未包含可用的文字内容")
    return chunks


def plan_batches(chunks: list[dict], *, max_chars: int = DEFAULT_BATCH_MAX_CHARS) -> list[list[dict]]:
    """把按顺序排列的切块合并成批次（每批文字总长不超过 max_chars，单个超长切块独占一批）。"""
    batches: list[list[dict]] = []
    current: list[dict] = []
    current_len = 0
    for chunk in chunks:
        text = str(chunk.get("text") or "")
        size = len(text)
        if current and current_len + size > max_chars:
            batches.append(current)
            current = []
            current_len = 0
        current.append(chunk)
        current_len += size
        if current_len >= max_chars:
            batches.append(current)
            current = []
            current_len = 0
    if current:
        batches.append(current)
    return batches


def allocate_batch_counts(batches: list[list[dict]], total_cards: int) -> list[int]:
    """把卡片总数分配到各批次，保证各批数量之和恰好等于 total_cards。

    - total_cards 少于批次数：在整本书中均匀抽取 total_cards 个批次各出 1 张；
    - 否则每批至少 1 张，剩余数量按各批字符数占比用最大余数法分配。
    """
    n = len(batches)
    if n == 0 or total_cards <= 0:
        return [0] * n
    if total_cards < n:
        picked = {int((i + 0.5) * n / total_cards) for i in range(total_cards)}
        # 极端情况下取整可能重复，补齐缺失位置
        idx = 0
        while len(picked) < total_cards and idx < n:
            picked.add(idx)
            idx += 1
        return [1 if i in picked else 0 for i in range(n)]

    allocations = [1] * n
    remaining = total_cards - n
    if remaining == 0:
        return allocations
    weights = [max(1, sum(len(str(c.get("text") or "")) for c in batch)) for batch in batches]
    total_weight = sum(weights)
    exact = [remaining * w / total_weight for w in weights]
    floors = [int(x) for x in exact]
    leftover = remaining - sum(floors)
    order = sorted(range(n), key=lambda i: (exact[i] - floors[i], -i), reverse=True)
    for i in order[:leftover]:
        floors[i] += 1
    return [a + b for a, b in zip(allocations, floors)]
