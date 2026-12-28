"""文档文字提取：TXT / Word(.docx) / 文字型 PDF。

明确限制（与设计文档一致）：不支持扫描件与纯图片 PDF（不做 OCR），也不支持旧版 .doc。
解析失败统一抛出 DocumentParseError（中文提示），由 API 层映射为 422。
"""

from __future__ import annotations

import codecs
import io
import os
import re
from dataclasses import dataclass, field

from .exceptions import DocumentParseError

ALLOWED_EXTENSIONS = ("pdf", "docx", "txt")
DEFAULT_MAX_BYTES = 20 * 1024 * 1024


@dataclass
class ExtractedText:
    name: str
    ext: str
    text: str
    page_count: int = 0
    warnings: list[str] = field(default_factory=list)


def detect_extension(filename: str) -> str:
    """返回小写扩展名（不含点）；没有扩展名时返回空字符串。"""
    name = (filename or "").strip()
    if "." not in name:
        return ""
    return name.rsplit(".", 1)[-1].lower()


def safe_name(filename: str) -> str:
    """去掉路径、控制字符，限制长度，作为对外展示与存储的文档名。"""
    raw = (filename or "").replace("\\", "/")
    base = os.path.basename(raw).strip() or "未命名"
    base = re.sub(r"[\x00-\x1f\x7f]", "", base)
    return base[:255]


def decode_text(data: bytes) -> str:
    """尽量正确解码 txt：UTF-8（含 BOM）优先，其次 UTF-16（带 BOM），最后按 GB18030（兼容 GBK）。"""
    if data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


def normalize_text(text: str) -> str:
    """统一换行、去除 BOM 与不间断空格、压缩连续空行，尽量保留原文顺序与段落。"""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")
    text = text.replace("\u00a0", " ").replace("\u3000", " ")
    lines = [ln.strip() for ln in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if not line:
            if out and out[-1] != "":
                out.append("")
            continue
        out.append(line)
    while out and out[-1] == "":
        out.pop()
    while out and out[0] == "":
        out.pop(0)
    return "\n".join(out)


def _extract_txt(data: bytes) -> tuple[str, int, list[str]]:
    return normalize_text(decode_text(data)), 0, []


def _extract_docx(data: bytes) -> tuple[str, int, list[str]]:
    try:
        import docx  # python-docx
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的明确提示
        raise DocumentParseError("缺少 python-docx 依赖，无法解析 Word 文档") from exc
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise DocumentParseError("Word 文档解析失败，请确认文件是有效的 .docx 文档") from exc

    blocks: list[str] = []
    try:
        for block in document.iter_inner_content():
            if hasattr(block, "rows"):  # 表格
                for row in block.rows:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        blocks.append(" | ".join(cells))
            else:  # 段落
                text = block.text.strip()
                if text:
                    blocks.append(text)
    except Exception:
        # 旧版本 python-docx 没有 iter_inner_content 时回退：先段落、后表格
        blocks = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    blocks.append(" | ".join(cells))
    return normalize_text("\n".join(blocks)), 0, []


def _extract_pdf(data: bytes) -> tuple[str, int, list[str]]:
    try:
        import pdfplumber
    except ImportError as exc:  # pragma: no cover
        raise DocumentParseError("缺少 pdfplumber 依赖，无法解析 PDF 文档") from exc
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            page_count = len(pdf.pages)
            pages = [(page.extract_text() or "") for page in pdf.pages]
    except Exception as exc:
        message = str(exc).lower()
        if "password" in message or "encrypt" in message:
            raise DocumentParseError("PDF 已加密，无法解析，请先解除密码保护后再上传") from exc
        raise DocumentParseError("PDF 解析失败，请确认文件是有效的文字型 PDF") from exc

    if page_count == 0:
        raise DocumentParseError("PDF 没有可解析的页面")
    text = normalize_text("\n\n".join(pages))
    if len(re.sub(r"\s+", "", text)) < 20:
        raise DocumentParseError("未检测到可提取文字，暂不支持扫描件或纯图片 PDF（不做 OCR）")
    return text, page_count, []


def extract_text(filename: str, data: bytes, *, max_bytes: int = DEFAULT_MAX_BYTES) -> ExtractedText:
    """按扩展名分派提取器并做基本校验。"""
    if not data:
        raise DocumentParseError("文件内容为空")
    if len(data) > max_bytes:
        raise DocumentParseError(f"文件大小不能超过 {max_bytes // (1024 * 1024)} MB")
    name = safe_name(filename)
    ext = detect_extension(name)
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentParseError("仅支持 PDF、Word（docx）与 TXT 文字型文件")

    if ext == "txt":
        text, page_count, warnings = _extract_txt(data)
    elif ext == "docx":
        text, page_count, warnings = _extract_docx(data)
    else:
        text, page_count, warnings = _extract_pdf(data)

    if not re.sub(r"\s+", "", text):
        raise DocumentParseError("文档未包含可用的文字内容")
    return ExtractedText(name=name, ext=ext, text=text, page_count=page_count, warnings=warnings)
