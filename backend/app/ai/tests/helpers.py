"""测试辅助：脚本化大模型、构造文档字节、服务工厂。"""

from __future__ import annotations

import io
import json
from dataclasses import replace

from app.ai.config import Settings
from app.ai.service import AIService


class ScriptedLLM:
    """按脚本依次返回结果（字符串）或抛出异常（BaseException）的假大模型。"""

    def __init__(self, script=None):
        self.script = list(script or [])
        self.calls: list[dict] = []

    def generate(self, prompt, *, system=None):
        self.calls.append({"prompt": prompt, "system": system})
        if not self.script:
            raise AssertionError("ScriptedLLM 脚本已用尽：大模型被意外多调用了一次")
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        if callable(item):
            return item(prompt, system=system)
        return item

    def close(self):
        pass


def cards_payload(*cards):
    return json.dumps({"cards": list(cards)}, ensure_ascii=False)


def qa(question, answer="答案", chunk=None, excerpt=None, explanation=""):
    card = {"type": "qa", "question": question, "answer": answer, "explanation": explanation}
    if chunk is not None:
        card["chunk"] = chunk
    if excerpt is not None:
        card["excerpt"] = excerpt
    return card


def make_settings(tmp_path, **overrides):
    base = Settings.from_env()
    changes = {
        "database_url": f"sqlite:///{(tmp_path / 'ai_test.sqlite3').as_posix()}",
        "llm_api_key": "sk-test",
        "task_max_workers": 2,
        "auto_create_tables": True,
        "cors_origins": "http://localhost:5173",
    }
    changes.update(overrides)
    return replace(base, **changes)


def make_service(tmp_path, llm=None, **overrides):
    settings = make_settings(tmp_path, **overrides)
    return AIService(settings, llm=llm if llm is not None else ScriptedLLM())


def make_pdf_bytes(text=None):
    """生成一个最小的单页 PDF：text 为空时是无文字的空白页。"""
    if text:
        encoded = text.encode("latin-1", "replace")
        for raw, escaped in ((b"\\", b"\\\\"), (b"(", b"\\("), (b")", b"\\)")):
            encoded = encoded.replace(raw, escaped)
        ops = b"BT /F1 14 Tf 72 720 Td (" + encoded + b") Tj ET"
    else:
        ops = b""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(ops)).encode() + b" >>\nstream\n" + ops + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    return bytes(out)


def make_docx_bytes(paragraphs=None, table_rows=None):
    """生成 .docx 字节。paragraphs 中的元素可以是字符串或 (标题文本, 级别) 元组。"""
    from docx import Document

    doc = Document()
    items = paragraphs if paragraphs is not None else ["第一章 数据库基础", "数据库是存储与管理数据的系统。"]
    for item in items:
        if isinstance(item, tuple):
            doc.add_heading(item[0], level=item[1])
        else:
            doc.add_paragraph(item)
    if table_rows:
        table = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r, row in enumerate(table_rows):
            for c, value in enumerate(row):
                table.cell(r, c).text = str(value)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()
