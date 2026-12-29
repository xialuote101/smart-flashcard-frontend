"""大模型输出 JSON 抽取与卡片规范化单元测试。"""

from __future__ import annotations

import json

import pytest

from app.ai.card_parser import CardParseError, extract_json_payload, parse_cards


def test_extract_json_payload_handles_fence_and_chatter():
    raw = '好的，以下是卡片：\n```json\n{"cards": [{"question": "问题"}]}\n```\n希望有帮助。'
    assert extract_json_payload(raw) == {"cards": [{"question": "问题"}]}
    assert extract_json_payload('[{"question": "q"}]') == [{"question": "q"}]
    with pytest.raises(CardParseError):
        extract_json_payload("完全不是 JSON")
    with pytest.raises(CardParseError):
        extract_json_payload("  ")


def test_parse_qa_cards_dedupes_and_truncates():
    payload = {
        "cards": [
            {"question": "什么是数据库？", "answer": "存储与管理数据的系统", "explanation": "基础"},
            {"question": " 什么是数据库？ ", "answer": "重复的题"},
            {"question": "什么是事务？", "answer": "一组操作的集合"},
            {"question": "第三题？", "answer": "会被截断"},
        ]
    }
    parsed = parse_cards(json.dumps(payload, ensure_ascii=False), expected_type="qa", count=2)
    assert [c["question"] for c in parsed.cards] == ["什么是数据库？", "什么是事务？"]
    first = parsed.cards[0]
    assert first["type"] == "qa" and first["options"] == [] and first["source"] is None
    assert first["answer"] == "存储与管理数据的系统" and first["explanation"] == "基础"
    assert any("重复" in e for e in parsed.errors)


def test_parse_accepts_json_array_and_single_card_object():
    raw = json.dumps([{"question": "Q1", "answer": "A1"}], ensure_ascii=False)
    parsed = parse_cards(raw, expected_type="qa", count=3)
    assert len(parsed.cards) == 1

    single = json.dumps({"question": "Q2", "answer": "A2"}, ensure_ascii=False)
    parsed = parse_cards(single, expected_type="qa", count=3)
    assert parsed.cards[0]["question"] == "Q2"


def test_single_choice_strips_option_labels_and_maps_letter_answer():
    card = {
        "type": "single",
        "question": "关系模型用什么表示数据？",
        "options": ["A. 二维表", "B、树结构", "C. 图结构", "D．链表"],
        "answer": "A",
    }
    parsed = parse_cards(json.dumps({"cards": [card]}, ensure_ascii=False), expected_type="single", count=1)
    result = parsed.cards[0]
    assert result["options"] == ["二维表", "树结构", "图结构", "链表"]
    assert result["answer"] == "二维表"


def test_single_choice_appends_answer_when_missing_from_options():
    card = {"question": "Q", "options": ["甲", "乙"], "answer": "丙"}
    parsed = parse_cards(json.dumps({"cards": [card]}, ensure_ascii=False), expected_type="single", count=1)
    assert parsed.cards[0]["options"] == ["甲", "乙", "丙"]
    assert parsed.cards[0]["answer"] == "丙"


def test_invalid_cards_are_skipped_with_reasons():
    payload = {
        "cards": [
            {"question": "Q1", "answer": "A", "options": ["只有一个"], "type": "single"},
            {"question": "", "answer": "A"},
            {"question": "Q3", "answer": "A3", "options": ["甲", "乙"]},
        ]
    }
    parsed = parse_cards(json.dumps(payload, ensure_ascii=False), expected_type="single", count=5)
    assert [c["question"] for c in parsed.cards] == ["Q3"]
    assert any("第 1 张卡无效" in e for e in parsed.errors)
    assert any("第 2 张卡无效" in e for e in parsed.errors)


def test_judge_requires_correct_or_wrong_prefix():
    good = {"question": "事务具有原子性。", "answer": "正确，事务不可分割。"}
    bad = {"question": "坏题", "answer": "不确定"}
    payload = {"cards": [bad, good]}
    parsed = parse_cards(json.dumps(payload, ensure_ascii=False), expected_type="judge", count=5)
    assert len(parsed.cards) == 1
    card = parsed.cards[0]
    assert card["options"] == ["正确", "错误"]
    assert card["answer"] == "正确，事务不可分割。"
    assert any("正确" in e and "错误" in e for e in parsed.errors)


def test_expected_type_mismatch_yields_no_cards():
    payload = {"cards": [{"question": "Q", "answer": "A"}]}
    with pytest.raises(CardParseError):
        parse_cards(json.dumps(payload, ensure_ascii=False), expected_type="single", count=1)
    with pytest.raises(CardParseError):
        parse_cards("```json\n{\"cards\": []}\n```", expected_type="qa", count=1)


def test_source_is_resolved_from_chunk_refs_with_fallback_excerpt():
    chunks = [
        {
            "chapter": "第一章 数据库",
            "text": "数据库是存储与管理数据的系统。事务是一组操作的集合。",
            "docName": "数据库原理.pdf",
        }
    ]
    payload = {
        "cards": [
            {
                "question": "什么是数据库？",
                "answer": "存储与管理数据的系统",
                "chunk": 1,
                "excerpt": "数据库是存储与管理数据的系统。",
            },
            {
                "question": "什么是事务？",
                "answer": "一组操作的集合",
                "chunk": "第 99 段",
                "excerpt": "这句话原文里根本不存在",
            },
        ]
    }
    parsed = parse_cards(
        json.dumps(payload, ensure_ascii=False),
        expected_type="qa",
        count=2,
        chunk_refs=chunks,
        doc_name="数据库原理.pdf",
    )
    first, second = parsed.cards
    assert first["source"] == {
        "docName": "数据库原理.pdf",
        "chapter": "第一章 数据库",
        "excerpt": "数据库是存储与管理数据的系统。",
    }
    # 越界 chunk 回退到第 1 块；无法在原文中找到的 excerpt 回退为原文开头
    source = second["source"]
    assert source["docName"] == "数据库原理.pdf"
    assert source["chapter"] == "第一章 数据库"
    assert source["excerpt"] and source["excerpt"] in chunks[0]["text"]
    assert "根本不存在" not in source["excerpt"]
