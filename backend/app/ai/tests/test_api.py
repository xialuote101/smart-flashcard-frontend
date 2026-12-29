"""HTTP 接口测试：使用 FastAPI TestClient 与独立演示应用，不访问真实大模型。"""

from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from app.ai.exceptions import LLMError
from app.ai.standalone import create_app
from app.ai.tests.helpers import ScriptedLLM, cards_payload, make_service, qa

TEXT_PAYLOAD = {"setId": 1, "text": "测试是验证系统行为是否满足需求的过程。", "count": 1, "type": "qa"}


def wait_http_task(client: TestClient, task_id: int, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        response = client.get(f"/api/generation/tasks/{task_id}")
        assert response.status_code == 200
        data = response.json()
        if data["status"] not in ("queued", "generating"):
            return data
        assert time.monotonic() < deadline, f"任务 {task_id} 超时未完成：{data}"
        time.sleep(0.02)


@pytest.fixture
def api(tmp_path):
    llm = ScriptedLLM()
    service = make_service(tmp_path, llm)
    app = create_app(service)
    with TestClient(app) as client:
        yield {"client": client, "llm": llm, "service": service}
    service.shutdown()


def test_health(api):
    response = api["client"].get("/api/ai/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["llmConfigured"] is True
    assert data["llmModel"] == api["service"].settings.llm_model
    assert data["database"] == "sqlite"


def test_text_generation_confirm_review_and_dashboard(api):
    client, llm = api["client"], api["llm"]
    llm.script.append(cards_payload(qa("什么是测试？", "验证系统行为的过程")))
    response = client.post("/api/generation/text", json=TEXT_PAYLOAD)
    assert response.status_code == 200, response.text
    task = response.json()
    assert task["status"] == "completed" and task["done"] == 1 and task["total"] == 1
    assert task["sourceType"] == "text" and task["preview"][0]["question"] == "什么是测试？"
    assert "params" not in task and "confirmed" not in task  # 只向前端返回公开字段

    confirm = client.post(f"/api/generation/tasks/{task['id']}/confirm", json={"cards": task["preview"]})
    assert confirm.status_code == 200
    assert confirm.json()["count"] == 1
    assert confirm.json()["task"]["preview"] == []
    again = client.post(f"/api/generation/tasks/{task['id']}/confirm", json={"cards": task["preview"]})
    assert again.status_code == 409 and "已确认入库" in again.json()["detail"]

    daily = client.get("/api/review/daily")
    assert daily.status_code == 200 and len(daily.json()) == 1
    card_id = daily.json()[0]["id"]
    rated = client.post(f"/api/review/{card_id}/rating", json={"rating": "remember"})
    assert rated.status_code == 200
    body = rated.json()
    assert body["low"] is False and body["card"]["interval"] == 1 and body["card"]["mastery"] == 60
    assert client.get("/api/review/daily").json() == []
    assert client.get("/api/review/wrong").json() == []

    stats = client.get("/api/stats/dashboard")
    assert stats.status_code == 200
    dash = stats.json()
    assert dash["todayReviewed"] == 1 and dash["todayAccuracy"] == 100
    assert dash["wrongRatio"] == 0 and dash["dueCount"] == 0 and dash["streak"] == 1
    assert dash["perSet"][0]["count"] == 1 and dash["perSet"][0]["mastery"] == 60
    assert len(dash["daily"]) == 28


def test_upload_document_async_generation_and_regenerate_chapter(api):
    client, llm = api["client"], api["llm"]
    content = (
        "第一章 数据库基础\n数据库系统是存储与管理数据的软件系统。\n"
        "第二章 事务\n事务是一组不可分割的操作集合。\n"
    ).encode("utf-8")
    response = client.post("/api/documents/upload", files={"file": ("数据库原理.txt", content, "text/plain")})
    assert response.status_code == 200, response.text
    doc = response.json()
    assert doc["name"] == "数据库原理.txt" and doc["ext"] == "txt" and doc["chunkCount"] == 2
    chunks = client.get(f"/api/documents/{doc['id']}/chunks").json()
    assert [c["chapter"] for c in chunks] == ["第一章 数据库基础", "第二章 事务"]
    assert all(c["docName"] == "数据库原理.txt" for c in chunks)
    documents = client.get("/api/documents").json()
    assert [d["id"] for d in documents] == [doc["id"]]

    llm.script.append(
        cards_payload(
            qa("数据库系统是什么？", "存储与管理数据的软件系统", chunk=1, excerpt="数据库系统是存储与管理数据的软件系统。"),
            qa("事务是什么？", "一组不可分割的操作集合", chunk=2, excerpt="事务是一组不可分割的操作集合。"),
        )
    )
    response = client.post(
        "/api/generation/document",
        json={"setId": 2, "docId": doc["id"], "scope": "whole", "count": 2, "type": "qa"},
    )
    assert response.status_code == 200, response.text
    created = response.json()
    assert created["status"] in ("queued", "generating", "completed")
    task = wait_http_task(client, created["id"])
    assert task["status"] == "completed", task.get("error")
    assert [c["source"]["chapter"] for c in task["preview"]] == ["第一章 数据库基础", "第二章 事务"]
    confirm = client.post(f"/api/generation/tasks/{task['id']}/confirm", json={"cards": task["preview"]})
    assert confirm.status_code == 200 and confirm.json()["count"] == 2

    # 错题复习后按薄弱章节再次出题（复用已解析入库的文档切块）
    daily = client.get("/api/review/daily").json()
    assert len(daily) == 2
    first_card = daily[0]
    client.post(f"/api/review/{first_card['id']}/rating", json={"rating": "forgot"})
    wrong = client.get("/api/review/wrong").json()
    assert [c["id"] for c in wrong] == [first_card["id"]]
    chapter = wrong[0]["source"]["chapter"]

    llm.script.append(cards_payload(qa("再出题：数据库系统的作用？", "存储与管理数据", chunk=1)))
    response = client.post("/api/review/regenerate-chapter", json={"setId": 2, "chapter": chapter, "count": 1})
    assert response.status_code == 200, response.text
    regen = wait_http_task(client, response.json()["id"])
    assert regen["status"] == "completed", regen.get("error")
    assert regen["title"].startswith("薄弱章节再次出题")
    assert regen["preview"][0]["source"]["chapter"] == chapter


def test_keyword_endpoint_and_cache_hit(api):
    client, llm = api["client"], api["llm"]
    llm.script.append(cards_payload(qa("什么是索引？", "加速查询的数据结构")))
    payload = {"setId": 1, "keyword": "索引", "count": 1, "type": "qa", "difficulty": "medium"}
    first = client.post("/api/generation/keyword", json=payload)
    assert first.status_code == 200
    assert first.json()["cached"] is False and first.json()["status"] == "completed"
    second = client.post("/api/generation/keyword", json=payload)
    assert second.status_code == 200
    data = second.json()
    assert data["cached"] is True and "命中缓存" in data["title"]
    assert data["preview"][0]["question"] == "什么是索引？"
    assert data["status"] == "completed"
    tasks = client.get("/api/generation/tasks").json()
    assert len(tasks) == 2 and all(t["sourceType"] == "keyword" for t in tasks)


def test_error_mapping_and_validation(api):
    client, llm = api["client"], api["llm"]
    # 非法文本与数量
    response = client.post("/api/generation/text", json={"setId": 1, "text": "太短", "count": 1, "type": "qa"})
    assert response.status_code == 422 and "至少需要 10 个字符" in response.json()["detail"]
    response = client.post("/api/generation/text", json={"setId": 1, "text": "这是足够长的文本内容。", "count": 0, "type": "qa"})
    assert response.status_code == 422 and "生成数量" in response.json()["detail"]
    # 不支持的文件类型 / 空文件
    response = client.post("/api/documents/upload", files={"file": ("旧版.doc", b"xxx", "application/msword")})
    assert response.status_code == 422 and "仅支持 PDF、Word（docx）与 TXT" in response.json()["detail"]
    response = client.post("/api/documents/upload", files={"file": ("空.txt", b"", "text/plain")})
    assert response.status_code == 422 and "文件内容为空" in response.json()["detail"]
    # 不存在的资源
    assert client.get("/api/generation/tasks/9999").status_code == 404
    assert client.get("/api/documents/9999/chunks").status_code == 404
    response = client.get("/api/generation/tasks/abc")
    assert response.status_code == 422

    # 生成一张卡用于后续评分校验
    llm.script.append(cards_payload(qa("问题", "答案")))
    task = client.post("/api/generation/text", json=TEXT_PAYLOAD).json()
    client.post(f"/api/generation/tasks/{task['id']}/confirm", json={"cards": task["preview"]})
    card_id = client.get("/api/review/daily").json()[0]["id"]
    response = client.post(f"/api/review/{card_id}/rating", json={"rating": "master"})
    assert response.status_code == 422 and "评分必须" in response.json()["detail"]
    assert client.post(f"/api/review/{card_id}/rating", json={}).status_code == 422
    assert client.post("/api/review/9999/rating", json={"rating": "easy"}).status_code == 404

    # 大模型失败 → 502，任务落为 failed 并保留原因
    llm.script.append(LLMError("大模型服务暂时不可用（HTTP 503）（已重试 2 次）"))
    response = client.post(
        "/api/generation/keyword",
        json={"setId": 1, "keyword": "索引", "count": 1, "type": "qa", "difficulty": "easy"},
    )
    assert response.status_code == 502 and "暂时不可用" in response.json()["detail"]
    tasks = client.get("/api/generation/tasks").json()
    failed = next(t for t in tasks if t["status"] == "failed")
    assert "暂时不可用" in failed["error"] and failed["preview"] == []
    # failed 任务确认入库 → 422
    response = client.post(
        f"/api/generation/tasks/{failed['id']}/confirm",
        json={"cards": [{"question": "q", "answer": "a", "type": "qa"}]},
    )
    assert response.status_code == 422 and "重试" in response.json()["detail"]

    # 重试失败任务：先记到队列，随后后台完成
    llm.script.append(cards_payload(qa("索引是什么？", "加速查询的数据结构")))
    response = client.post(f"/api/generation/tasks/{failed['id']}/retry")
    assert response.status_code == 200 and response.json()["status"] == "queued"
    retried = wait_http_task(client, failed["id"])
    assert retried["status"] == "completed"
    assert retried["preview"][0]["question"] == "索引是什么？"
    # 已完成（非失败）任务不能重试
    response = client.post(f"/api/generation/tasks/{failed['id']}/retry")
    assert response.status_code == 409
