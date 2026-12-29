"""服务层测试：三种生成入口、异步任务、重试、确认入库、复习与统计（假大模型，不访问网络）。"""

from __future__ import annotations

from datetime import timedelta

import pytest

from app.ai.exceptions import ConflictError, GenerationError, LLMError, NotFoundError, ValidationError
from app.ai.timeutil import utc_now
from app.ai.tests.helpers import ScriptedLLM, cards_payload, make_docx_bytes, make_pdf_bytes, make_service, qa

TEXT_PAYLOAD = {"setId": 2, "text": "一段用于生成闪卡的较长文本内容。", "count": 1, "type": "qa"}


def _long_document_text():
    base1 = "数据库系统存储与管理数据。"
    base2 = "事务是一组不可分割的操作集合。"
    chapter1 = "\n".join(f"段落{i}：" + base1 * 5 for i in range(1, 5))
    chapter2 = "\n".join(f"段落{i}：" + base2 * 4 for i in range(1, 5))
    return "第一章 长文\n" + chapter1 + "\n第二章 事务\n" + chapter2


# --------------------------------------------------------------------------- 文本粘贴


def test_text_task_success_and_confirm(tmp_path):
    llm = ScriptedLLM([
        cards_payload(
            qa("什么是数据库？", "存储与管理数据的系统", explanation="基础概念"),
            qa("什么是事务？", "一组操作的集合"),
        )
    ])
    service = make_service(tmp_path, llm)
    try:
        task = service.create_text_task({
            "setId": 1,
            "text": "数据库是存储与管理数据的系统。事务是一组操作的集合。",
            "count": 2,
            "type": "qa",
        })
        assert task["status"] == "completed"
        assert task["progress"] == 100 and task["done"] == 2 and task["total"] == 2
        assert task["cached"] is False and task["error"] == ""
        assert [c["question"] for c in task["preview"]] == ["什么是数据库？", "什么是事务？"]
        assert all(c["id"] == 0 and c["setId"] == 1 and c["nextReviewTime"] for c in task["preview"])
        assert all(c["source"] is None for c in task["preview"])
        assert task["preview"][0]["explanation"] == "基础概念"
        assert "数据库是存储与管理数据的系统" in llm.calls[0]["prompt"]
        assert "params" not in task  # 内部参数不对外

        saved = service.get_task(task["id"])
        assert saved["status"] == "completed" and len(saved["preview"]) == 2

        result = service.confirm_task(task["id"], {"cards": task["preview"]})
        assert result["count"] == 2
        cards = service.repo.list_flashcards()
        assert len(cards) == 2
        assert cards[0]["id"] > 0 and cards[0]["setId"] == 1
        assert cards[0]["ef"] == 2.5 and cards[0]["interval"] == 0 and cards[0]["mastery"] == 0
        assert cards[0]["isWrong"] is False
        assert [c["id"] for c in service.get_daily_queue()] == [c["id"] for c in cards]
        assert service.get_wrong_queue() == []

        # 确认后任务标记为已确认，预览不再返回；重复确认被拒绝且不会重复入库
        confirmed_task = service.get_task(task["id"])
        assert confirmed_task["preview"] == []
        with pytest.raises(ConflictError):
            service.confirm_task(task["id"], {"cards": task["preview"]})
        assert len(service.repo.list_flashcards()) == 2
    finally:
        service.shutdown()


def test_text_generation_retries_with_feedback_on_bad_output(tmp_path):
    llm = ScriptedLLM(["这不是JSON", cards_payload(qa("问题一", "答案一"))])
    service = make_service(tmp_path, llm)
    try:
        task = service.create_text_task({"setId": 2, "text": "一段用于生成闪卡的较长文本内容。", "count": 1, "type": "qa"})
        assert task["status"] == "completed"
        assert len(llm.calls) == 2
        assert "上次输出不合格" in llm.calls[1]["prompt"]
        assert "问题一" == task["preview"][0]["question"]
    finally:
        service.shutdown()


def test_text_task_failure_and_retry(tmp_path):
    llm = ScriptedLLM([LLMError("大模型鉴权失败（HTTP 401）")])
    service = make_service(tmp_path, llm)
    try:
        with pytest.raises(GenerationError) as excinfo:
            service.create_text_task({
                "setId": 1,
                "text": "这是足够长的文本内容，用于测试生成失败。",
                "count": 1,
                "type": "qa",
            })
        assert "鉴权失败" in str(excinfo.value)
        tasks = service.list_tasks()
        assert tasks[0]["status"] == "failed" and tasks[0]["preview"] == []
        assert "鉴权失败" in tasks[0]["error"]

        # 失败任务确认入库 → 校验失败
        with pytest.raises(ValidationError):
            service.confirm_task(tasks[0]["id"], {"cards": [{"question": "q", "answer": "a", "type": "qa"}]})

        llm.script.append(cards_payload(qa("重试问题", "重试答案")))
        retried = service.retry_task(tasks[0]["id"])
        assert retried["status"] == "queued"
        done = service.wait_for_task(tasks[0]["id"], timeout=10)
        assert done["status"] == "completed"
        assert done["preview"][0]["question"] == "重试问题"
        # 已完成的任务不能重试
        with pytest.raises(ConflictError):
            service.retry_task(tasks[0]["id"])
    finally:
        service.shutdown()


def test_validation_errors_do_not_create_tasks(tmp_path):
    service = make_service(tmp_path)
    try:
        with pytest.raises(ValidationError):
            service.create_text_task({"setId": 1, "text": "太短", "count": 1, "type": "qa"})
        with pytest.raises(ValidationError):
            service.create_text_task({"setId": 0, "text": "这是一段足够长的正文内容。", "count": 1, "type": "qa"})
        with pytest.raises(ValidationError):
            service.create_text_task({"setId": 1, "text": "这是一段足够长的正文内容。", "count": 101, "type": "qa"})
        with pytest.raises(ValidationError):
            service.create_text_task({"setId": 1, "text": "这是一段足够长的正文内容。", "count": 1, "type": "essay"})
        with pytest.raises(ValidationError):
            service.create_keyword_task({"setId": 1, "keyword": "数据库", "count": 1, "type": "qa", "difficulty": "insane"})
        with pytest.raises(ValidationError):
            service.create_keyword_task({"setId": 1, "keyword": "  ", "count": 1, "type": "qa", "difficulty": "easy"})
        with pytest.raises(NotFoundError):
            service.get_task(99999)
        assert service.list_tasks() == []
    finally:
        service.shutdown()


# --------------------------------------------------------------------------- 关键词


def test_keyword_generation_and_cache(tmp_path):
    llm = ScriptedLLM([cards_payload(qa("数据库的主键是什么？", "唯一标识记录的一个或一组属性"))])
    service = make_service(tmp_path, llm)
    try:
        payload = {"setId": 3, "keyword": "数据库", "count": 1, "type": "qa", "difficulty": "medium"}
        task1 = service.create_keyword_task(payload)
        assert task1["status"] == "completed" and task1["cached"] is False
        assert "学习主题「数据库」" in llm.calls[0]["prompt"]
        assert len(llm.calls) == 1

        # 同参数再次生成：命中缓存，不再调用大模型
        task2 = service.create_keyword_task(payload)
        assert task2["status"] == "completed" and task2["cached"] is True
        assert "命中缓存" in task2["title"]
        assert task2["progress"] == 100 and task2["done"] == 1
        assert task2["preview"][0]["question"] == task1["preview"][0]["question"]
        assert len(llm.calls) == 1

        # 大小写/首尾空白归一化后仍命中同一缓存
        task3 = service.create_keyword_task({**payload, "keyword": "  数据库  "})
        assert task3["cached"] is True and len(llm.calls) == 1

        # 数量不同：缓存键不同，需要重新调用大模型
        llm.script.append(cards_payload(qa("问题A", "答案A"), qa("问题B", "答案B")))
        task4 = service.create_keyword_task({**payload, "count": 2})
        assert task4["cached"] is False and len(llm.calls) == 2
        assert [c["question"] for c in task4["preview"]] == ["问题A", "问题B"]
    finally:
        service.shutdown()


def test_partial_keyword_result_is_not_cached_and_requires_count(tmp_path):
    llm = ScriptedLLM([
        cards_payload(qa("唯一的问题", "答案")),
        cards_payload(qa("唯一的问题", "答案")),
    ])
    service = make_service(tmp_path, llm)
    try:
        payload = {"setId": 3, "keyword": "索引", "count": 2, "type": "qa", "difficulty": "easy"}
        task = service.create_keyword_task(payload)
        assert task["status"] == "partial"
        assert task["done"] == 1 and task["total"] == 2 and task["progress"] == 100
        assert "仅生成 1/2 张有效闪卡" in task["error"]
        assert len(llm.calls) == 2  # 解析重试了一次

        # 部分结果不入缓存：再次请求会重新调用大模型，而不会错误地直接返回 partial
        llm.script.append(cards_payload(qa("问题一", "答案一"), qa("问题二", "答案二")))
        again = service.create_keyword_task(payload)
        assert again["cached"] is False and again["status"] == "completed"
        assert len(llm.calls) == 3
    finally:
        service.shutdown()


# --------------------------------------------------------------------------- 文档生成


def test_document_upload_and_generation_with_source(tmp_path):
    docx_bytes = make_docx_bytes(
        [
            ("第一章 数据库基础", 1),
            "数据库系统是存储与管理数据的软件系统。",
            "关系模型用二维表表示数据。",
            ("第二章 事务", 1),
            "事务是一组不可分割的操作集合。",
        ],
        table_rows=[["隔离级别", "读未提交"]],
    )
    llm = ScriptedLLM([
        cards_payload(
            qa("数据库系统的作用是什么？", "存储与管理数据", chunk=1, excerpt="数据库系统是存储与管理数据的软件系统。"),
            qa("事务是什么？", "一组不可分割的操作集合", chunk=2, excerpt="事务是一组不可分割的操作集合。"),
        )
    ])
    service = make_service(tmp_path, llm)
    try:
        doc = service.upload_document("数据库原理.docx", docx_bytes)
        assert doc["name"] == "数据库原理.docx" and doc["ext"] == "docx"
        assert doc["chunkCount"] == len(doc["chunks"]) == 2
        assert {c["chapter"] for c in doc["chunks"]} == {"第一章 数据库基础", "第二章 事务"}

        task = service.create_document_task({"setId": 4, "docId": doc["id"], "scope": "whole", "count": 2, "type": "qa"})
        assert task["status"] == "queued" and task["sourceType"] == "document"
        finished = service.wait_for_task(task["id"], timeout=15)
        assert finished["status"] == "completed", finished.get("error")
        assert finished["progress"] == 100 and finished["done"] == 2
        assert [c["question"] for c in finished["preview"]] == ["数据库系统的作用是什么？", "事务是什么？"]
        first_source = finished["preview"][0]["source"]
        assert first_source["docName"] == "数据库原理.docx"
        assert first_source["chapter"] == "第一章 数据库基础"
        assert "数据库系统是存储与管理数据" in first_source["excerpt"]
        assert finished["preview"][1]["source"]["chapter"] == "第二章 事务"
        prompt = llm.calls[0]["prompt"]
        assert "【片段 1" in prompt and "【片段 2" in prompt
        assert "隔离级别 | 读未提交" in prompt

        result = service.confirm_task(task["id"], {"cards": finished["preview"]})
        assert result["count"] == 2
        saved = service.repo.list_flashcards()
        assert saved[0]["source"]["chapter"] == "第一章 数据库基础"
        dash = service.dashboard()
        assert dash["perSet"] == [{"id": 4, "name": "知识集 4", "mastery": 0, "count": 2, "wrongCount": 0}]
        assert {c["chapter"] for c in dash["chapters"]} == {"第一章 数据库基础", "第二章 事务"}
        assert all(c["mastery"] == 0 for c in dash["chapters"])
    finally:
        service.shutdown()


def test_document_chapter_scope_only_uses_selected_chunks(tmp_path):
    docx = make_docx_bytes([
        ("第一章 数据库基础", 1),
        "数据库系统是存储与管理数据的软件系统。",
        ("第二章 事务", 1),
        "事务是一组不可分割的操作集合。",
    ])
    llm = ScriptedLLM([cards_payload(qa("事务是什么？", "一组不可分割的操作集合", chunk=1, excerpt="事务是一组不可分割的操作集合。"))])
    service = make_service(tmp_path, llm)
    try:
        doc = service.upload_document("数据库原理.docx", docx)
        chapter_two = next(c for c in doc["chunks"] if c["chapter"] == "第二章 事务")
        task = service.create_document_task({
            "setId": 1,
            "docId": doc["id"],
            "scope": "chapters",
            "chapterIds": [chapter_two["id"]],
            "count": 1,
            "type": "qa",
        })
        finished = service.wait_for_task(task["id"], timeout=15)
        assert finished["status"] == "completed"
        assert finished["preview"][0]["source"]["chapter"] == "第二章 事务"
        assert "数据库系统是存储与管理数据" not in llm.calls[0]["prompt"]

        with pytest.raises(ValidationError):
            service.create_document_task({
                "setId": 1, "docId": doc["id"], "scope": "chapters", "chapterIds": [], "count": 1, "type": "qa"
            })
        with pytest.raises(ValidationError):
            service.create_document_task({
                "setId": 1, "docId": doc["id"], "scope": "chapters", "chapterIds": [99999], "count": 1, "type": "qa"
            })
        with pytest.raises(ValidationError):
            service.create_document_task({"setId": 1, "docId": doc["id"], "scope": "whatever", "count": 1, "type": "qa"})
        with pytest.raises(NotFoundError):
            service.create_document_task({"setId": 1, "docId": 999, "scope": "whole", "count": 1, "type": "qa"})
        # 上传解析失败的场景
        with pytest.raises(Exception):
            service.upload_document("扫描件.pdf", make_pdf_bytes(None))
    finally:
        service.shutdown()


def test_document_generation_partial_when_one_batch_fails(tmp_path):
    llm = ScriptedLLM([
        LLMError("boom"),
        cards_payload(qa("事务是什么？", "一组不可分割的操作集合", chunk=1, excerpt="事务是一组不可分割的操作集合。")),
    ])
    service = make_service(tmp_path, llm, batch_max_chars=400, chunk_target_chars=150, chunk_max_chars=200)
    try:
        doc = service.upload_document("长文档.txt", _long_document_text().encode("utf-8"))
        assert len(doc["chunks"]) == 4
        task = service.create_document_task({"setId": 5, "docId": doc["id"], "scope": "whole", "count": 3, "type": "qa"})
        finished = service.wait_for_task(task["id"], timeout=15)
        assert finished["status"] == "partial"
        assert finished["progress"] == 100 and finished["done"] == 1 and finished["total"] == 3
        assert len(finished["preview"]) == 1
        assert "第 1/2 批生成失败" in finished["error"]
        assert "仅生成 1/3 张有效闪卡" in finished["error"]
        assert finished["preview"][0]["source"]["chapter"] == "第二章 事务"
        assert len(llm.calls) == 2

        # 部分失败的任务仍可确认入库已有卡片
        result = service.confirm_task(task["id"], {"cards": finished["preview"]})
        assert result["count"] == 1
        with pytest.raises(ConflictError):
            service.retry_task(task["id"])
    finally:
        service.shutdown()


def test_document_generation_failed_then_retry(tmp_path):
    llm = ScriptedLLM([LLMError("失败一"), LLMError("失败二")])
    service = make_service(tmp_path, llm, batch_max_chars=400, chunk_target_chars=150, chunk_max_chars=200)
    try:
        doc = service.upload_document("长文档.txt", _long_document_text().encode("utf-8"))
        task = service.create_document_task({"setId": 5, "docId": doc["id"], "scope": "whole", "count": 3, "type": "qa"})
        failed = service.wait_for_task(task["id"], timeout=15)
        assert failed["status"] == "failed" and failed["preview"] == []
        assert "生成失败" in failed["error"] and failed["progress"] == 0

        llm.script.extend([
            cards_payload(qa("问题1", "答案1", chunk=1), qa("问题2", "答案2", chunk=2)),
            cards_payload(qa("问题3", "答案3", chunk=1)),
        ])
        retried = service.retry_task(task["id"])
        assert retried["status"] == "queued"
        done = service.wait_for_task(task["id"], timeout=15)
        assert done["status"] == "completed", done.get("error")
        assert done["done"] == 3 and len(done["preview"]) == 3
        assert [c["question"] for c in done["preview"]] == ["问题1", "问题2", "问题3"]
        assert [c["source"]["chapter"] for c in done["preview"]] == ["第一章 长文", "第一章 长文", "第二章 事务"]
    finally:
        service.shutdown()


def test_regenerate_chapter_uses_stored_chunks(tmp_path):
    docx = make_docx_bytes([("第一章 数据库基础", 1), "数据库系统是存储与管理数据的软件系统。"])
    llm = ScriptedLLM([cards_payload(qa("数据库系统是什么？", "存储与管理数据的软件系统", chunk=1))])
    service = make_service(tmp_path, llm)
    try:
        doc = service.upload_document("数据库原理.docx", docx)
        assert doc["id"] > 0
        task = service.create_regenerate_chapter_task({"setId": 5, "chapter": "第一章 数据库基础", "count": 1})
        assert task["sourceType"] == "document" and task["status"] == "queued"
        assert "薄弱章节再次出题" in task["title"]
        finished = service.wait_for_task(task["id"], timeout=15)
        assert finished["status"] == "completed", finished.get("error")
        source = finished["preview"][0]["source"]
        assert source["docName"] == "数据库原理.docx" and source["chapter"] == "第一章 数据库基础"

        # 章节名支持包含匹配（前端统计页的 chapter 可能带前缀或被截断）
        llm.script.append(cards_payload(qa("再出一题", "答案", chunk=1)))
        loose = service.create_regenerate_chapter_task({"setId": 5, "chapter": "数据库基础", "count": 1})
        assert service.wait_for_task(loose["id"], timeout=15)["status"] == "completed"

        # 还没有上传过任何文档时给出明确提示
        with pytest.raises(NotFoundError):
            service.create_regenerate_chapter_task({"setId": 5, "chapter": "第九十九章 不存在", "count": 1})
    finally:
        service.shutdown()


# --------------------------------------------------------------------------- 复习与统计


def test_review_flow_sm2_wrong_queue_and_dashboard(tmp_path):
    llm = ScriptedLLM([cards_payload(qa("问题A", "答案A"), qa("问题B", "答案B"))])
    service = make_service(tmp_path, llm)
    try:
        set_id = service.repo.create_knowledge_set("数据库")
        task = service.create_text_task({
            "setId": set_id,
            "text": "数据库是存储与管理数据的系统，事务是一组操作的集合。",
            "count": 2,
            "type": "qa",
        })
        assert task["status"] == "completed"
        service.confirm_task(task["id"], {"cards": task["preview"]})
        cards = service.repo.list_flashcards()
        id_a, id_b = cards[0]["id"], cards[1]["id"]
        assert {c["id"] for c in service.get_daily_queue()} == {id_a, id_b}
        assert service.get_wrong_queue() == []

        r1 = service.submit_rating(id_a, "remember")
        assert r1["low"] is False and r1["card"]["isWrong"] is False
        assert r1["card"]["interval"] == 1 and r1["card"]["repetitions"] == 1
        assert r1["card"]["mastery"] == 60 and r1["card"]["ef"] == 2.5
        assert [c["id"] for c in service.get_daily_queue()] == [id_b]

        r2 = service.submit_rating(id_b, "forgot")
        assert r2["low"] is True and r2["card"]["isWrong"] is True
        assert r2["card"]["interval"] == 1 and r2["card"]["repetitions"] == 0
        assert r2["card"]["ef"] == 1.7 and r2["card"]["mastery"] == 30
        assert service.get_daily_queue() == []
        assert [c["id"] for c in service.get_wrong_queue()] == [id_b]

        dash = service.dashboard()
        assert dash["todayReviewed"] == 2
        assert dash["todayAccuracy"] == 50
        assert dash["dueCount"] == 0
        assert dash["wrongRatio"] == 50
        assert dash["streak"] == 1
        assert len(dash["daily"]) == 28
        today = dash["daily"][-1]
        assert today["reviewedCount"] == 2 and today["accuracy"] == 0.5
        assert today["ratings"] == {"forgot": 1, "vague": 0, "remember": 1, "easy": 0}
        assert dash["perSet"] == [
            {"id": set_id, "name": "数据库", "mastery": 45, "count": 2, "wrongCount": 1}
        ]

        # 次日再次评分：A 选 easy → 第 2 次高分间隔 6 天；B 选 remember → 移出错题队列
        later = utc_now() + timedelta(days=1)
        r3 = service.submit_rating(id_a, "easy", now=later)
        assert r3["card"]["ef"] == 2.6 and r3["card"]["interval"] == 6 and r3["card"]["repetitions"] == 2
        assert r3["card"]["mastery"] == 78
        r4 = service.submit_rating(id_b, "remember", now=later)
        assert r4["card"]["isWrong"] is False and r4["card"]["repetitions"] == 1 and r4["card"]["interval"] == 1
        assert r4["card"]["mastery"] == 40
        assert service.get_wrong_queue() == []

        with pytest.raises(ValidationError):
            service.submit_rating(id_a, "master")
        with pytest.raises(NotFoundError):
            service.submit_rating(99999, "easy")
        assert len(service.repo.list_review_logs()) == 4
    finally:
        service.shutdown()


# --------------------------------------------------------------------------- 确认入库校验


def test_confirm_validation_and_card_normalization(tmp_path):
    llm = ScriptedLLM([
        cards_payload(
            qa("问题一", "答案一"),
            qa("问题二", "答案二"),
        ),
        cards_payload(qa("判断题：事务具有原子性。", "正确，事务不可分割。")),
    ])
    service = make_service(tmp_path, llm)
    try:
        task = service.create_text_task({
            "setId": 9,
            "text": "数据库是存储与管理数据的系统，事务是一组操作的集合。",
            "count": 2,
            "type": "qa",
        })
        cards = [
            {"type": "qa", "question": "问题一", "answer": "答案一", "options": [], "explanation": "", "source": None},
            {"type": "qa", "question": "问题二", "answer": "  ", "options": [], "explanation": "", "source": None},
        ]
        with pytest.raises(ValidationError) as excinfo:
            service.confirm_task(task["id"], {"cards": cards})
        assert "第 2 张卡片" in str(excinfo.value) and "答案不能为空" in str(excinfo.value)
        with pytest.raises(ValidationError):
            service.confirm_task(task["id"], {"cards": []})
        with pytest.raises(ValidationError):
            service.confirm_task(task["id"], {"cards": [{"type": "single", "question": "Q", "answer": "甲", "options": ["甲"]}]})
        # 上面的失败确认不应改变任何状态
        assert service.get_task(task["id"])["preview"] and service.repo.list_flashcards() == []

        normalized_cards = [
            {"type": "single", "question": "单选题", "answer": "丙", "options": ["甲", "乙"], "explanation": "解析"},
            {"type": "judge", "question": "判断题", "answer": "错误，因为原子性不可分割", "options": ["正确", "错误"]},
            {"type": "qa", "question": "文档题", "answer": "答案", "source": {"docName": "书.pdf", "chapter": "第一章", "excerpt": "摘录"}},
        ]
        result = service.confirm_task(task["id"], {"cards": normalized_cards})
        assert result["count"] == 3
        saved = service.repo.list_flashcards()
        assert saved[0]["options"] == ["甲", "乙", "丙"] and saved[0]["answer"] == "丙"
        assert saved[1]["options"] == ["正确", "错误"] and saved[1]["answer"].startswith("错误")
        assert saved[2]["source"] == {"docName": "书.pdf", "chapter": "第一章", "excerpt": "摘录"}
        assert {c["setId"] for c in saved} == {9}
        assert all(c["mastery"] == 0 and c["repetitions"] == 0 and c["ef"] == 2.5 for c in saved)
    finally:
        service.shutdown()
