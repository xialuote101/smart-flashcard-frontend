"""章节识别、切块与分批计划单元测试。"""

from __future__ import annotations

import pytest

from app.ai.chunking import (
    allocate_batch_counts,
    is_chapter_heading,
    plan_batches,
    split_by_chapters,
    split_into_chunks,
)
from app.ai.exceptions import DocumentParseError


def test_heading_detection():
    assert is_chapter_heading("第一章 数据库基础")
    assert is_chapter_heading("第3节 范式")
    assert is_chapter_heading("Chapter 2 Transactions")
    assert is_chapter_heading("CHAPTER 10 索引")
    assert is_chapter_heading("## 事务与并发")
    assert not is_chapter_heading("数据库是存储与管理数据的系统。")
    assert not is_chapter_heading("第一章讲的是数据库基础，很重要。")
    assert not is_chapter_heading("")
    assert not is_chapter_heading("第" + "一" * 50 + "章 标题过长")


def test_split_by_chapters_keeps_preamble_and_content():
    text = "前言介绍。\n第一章 数据库基础\n数据库概述。\n第一段内容。\n第二章 事务\n事务是ACID的集合。"
    chapters = split_by_chapters(text)
    assert [c[0] for c in chapters] == ["全文", "第一章 数据库基础", "第二章 事务"]
    assert chapters[0][1] == "前言介绍。"
    assert "数据库概述。" in chapters[1][1] and "第一段内容。" in chapters[1][1]
    assert "第一章" not in chapters[1][1]
    assert chapters[2][1] == "事务是ACID的集合。"


def test_split_into_chunks_respects_max_chars_and_keeps_text():
    sentence = "这是一段用于测试切块的长文本内容涉及数据库系统的基本概念"
    body = "。".join([sentence] * 30) + "。"
    text = "第一章 示例\n" + body + "\n第二章 另一个\n短内容。"
    chunks = split_into_chunks(text, target_chars=120, max_chars=150)

    assert all(c.char_count == len(c.text) for c in chunks)
    assert all(c.char_count <= 150 for c in chunks)
    assert all(c.text == c.text.strip() and c.text for c in chunks)
    assert [c.index for c in chunks] == list(range(len(chunks)))

    first_chunks = [c for c in chunks if c.chapter == "第一章 示例"]
    second_chunks = [c for c in chunks if c.chapter == "第二章 另一个"]
    assert len(first_chunks) >= 2
    # 块内句子之间会用换行分隔，去掉空白后应与原文一致（不丢字）
    assert "".join(c.text for c in first_chunks).replace("\n", "") == body
    assert len(second_chunks) == 1 and second_chunks[0].text == "短内容。"
    assert [c.chapter for c in chunks] == ["第一章 示例"] * len(first_chunks) + ["第二章 另一个"]


def test_short_trailing_chapter_still_produces_chunk():
    text = "第一章 长章节\n" + ("很长的内容。" * 40) + "\n第二章 短章节\n短内容。"
    chunks = split_into_chunks(text, target_chars=120, max_chars=150)
    shorts = [c for c in chunks if c.chapter == "第二章 短章节"]
    assert len(shorts) == 1 and shorts[0].text == "短内容。"


def test_oversized_paragraph_without_punctuation_is_hard_split():
    long_para = "啊" * 1000
    chunks = split_into_chunks("无标题内容\n" + long_para, target_chars=200, max_chars=300)
    assert all(c.char_count <= 300 for c in chunks)
    assert "".join(c.text for c in chunks).replace("\n", "") == "无标题内容" + long_para
    assert all(c.chapter == "全文" for c in chunks)


def test_empty_text_rejected():
    with pytest.raises(DocumentParseError):
        split_into_chunks("   \n  \n")


def test_plan_batches_and_preserve_order():
    chunks = [{"id": i, "text": "x" * 100} for i in range(10)]
    batches = plan_batches(chunks, max_chars=350)
    assert [len(b) for b in batches] == [3, 3, 3, 1]
    assert [c["id"] for b in batches for c in b] == list(range(10))


def test_plan_batches_single_oversized_chunk_alone():
    chunks = [{"id": 1, "text": "x" * 500}, {"id": 2, "text": "y" * 50}]
    batches = plan_batches(chunks, max_chars=300)
    assert [[c["id"] for c in b] for b in batches] == [[1], [2]]


def test_allocate_batch_counts_exact_sum():
    batches = [[{"text": "a" * 300}], [{"text": "a" * 100}], [{"text": "a" * 100}]]
    allocation = allocate_batch_counts(batches, 8)
    assert len(allocation) == 3 and sum(allocation) == 8 and all(a >= 1 for a in allocation)
    assert allocation == [4, 2, 2]


def test_allocate_batch_counts_fewer_cards_than_batches():
    batches = [[{"text": "a" * 50}] for _ in range(5)]
    allocation = allocate_batch_counts(batches, 2)
    assert len(allocation) == 5 and sum(allocation) == 2
    assert all(a in (0, 1) for a in allocation)
    assert allocate_batch_counts(batches, 1) == [0, 0, 1, 0, 0]


def test_allocate_batch_counts_degenerate_inputs():
    batches = [[{"text": "a" * 50}] for _ in range(3)]
    assert allocate_batch_counts([], 5) == []
    assert allocate_batch_counts(batches, 0) == [0, 0, 0]
    assert sum(allocate_batch_counts(batches, 3)) == 3
