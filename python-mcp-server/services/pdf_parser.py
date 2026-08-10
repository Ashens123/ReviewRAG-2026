"""基于 PyMuPDF + 千问视觉的真实 PDF 解析服务。

解析策略（对应开题报告"混合型文档复合处理"）：
1. 优先提取 PDF 文本层；
2. 若文本过少（图像化页面 / 扫描件），渲染页面为图片，
   调用千问视觉模型生成 Markdown 结构化描述；
3. 输出统一结构：text_content / page_number / bounding_box，
   并附带 section 与 block_type 元数据供入库。
"""

from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Iterator

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24 推荐导入方式
except ImportError:  # pragma: no cover
    import fitz

from services.vision import vision_service

# 文本少于该字符数视为图像化页面，触发视觉兜底
TEXT_ONLY_THRESHOLD = int(os.getenv("PDF_TEXT_ONLY_THRESHOLD", "50"))

_LINE_END_RE = re.compile(r"[。！？.!?；;：:]$")


def parse_pdf_page(
    file_path: str,
    page_number: int,
    use_vision: bool = True,
    section_hint: str = "",
) -> dict[str, Any]:
    """解析 PDF 的某一页，返回统一结构（含元数据）。"""
    page_number = int(page_number)
    with fitz.open(file_path) as doc:
        if page_number < 1 or page_number > doc.page_count:
            raise ValueError(
                f"页码越界：文档共 {doc.page_count} 页，请求第 {page_number} 页"
            )
        page = doc[page_number - 1]
        rect = page.rect
        text = page.get_text("text").strip()
        section = section_hint.strip()
        source = "text"

        if len(text) >= TEXT_ONLY_THRESHOLD:
            content = _text_to_markdown(text)
            if not section:
                section = _guess_section(text)
        elif use_vision:
            image_path = _render_page_to_png(page)
            try:
                description = vision_service.describe_image(
                    image_path,
                    prompt=(
                        "这是教材课件的一页，请用中文提取并整理为 Markdown："
                        "1) 第一行用 # 写出本页标题/主题；"
                        "2) 用 - 列表列出正文要点；"
                        "3) 如含图表，用一句话描述图表内容。"
                    ),
                )
                content = _to_markdown(description)
                if text:
                    content = f"> 页面自带文本：\n{text}\n\n{content}"
                source = "vision"
                if not section:
                    section = _first_heading(content) or f"第 {page_number} 页"
            finally:
                _cleanup(image_path)
        else:
            content = _text_to_markdown(text) if text else "（本页无可提取文本）"
            if not section:
                section = f"第 {page_number} 页"

    if not section:
        section = f"第 {page_number} 页"
    return {
        "text_content": content,
        "page_number": page_number,
        "bounding_box": [0.0, 0.0, float(rect.width), float(rect.height)],
        "section": section,
        "block_type": "page",
        "source": source,
    }


def parse_pdf_range(
    file_path: str,
    start_page: int = 1,
    end_page: int | None = None,
    use_vision: bool = True,
) -> Iterator[dict[str, Any]]:
    """按页遍历解析 PDF 的连续页。"""
    with fitz.open(file_path) as doc:
        total = doc.page_count
    end = total if end_page is None else min(int(end_page), total)
    start = max(1, int(start_page))
    for page_number in range(start, end + 1):
        yield parse_pdf_page(file_path, page_number, use_vision=use_vision)


def _render_page_to_png(page: Any) -> str:
    """将 PDF 页面渲染为临时 PNG 图片。"""
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
    fd, path = tempfile.mkstemp(suffix=".png", prefix="reviewrag_page_")
    os.close(fd)
    pix.save(path)
    return path


def _text_to_markdown(text: str) -> str:
    """把纯文本粗略转为 Markdown：短行且无句末标点视为标题。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    output = []
    for line in lines:
        if (
            len(line) <= 30
            and not _LINE_END_RE.search(line)
            and not line.replace(" ", "").isdigit()
            and not line.startswith("#")
        ):
            output.append(f"# {line}")
        else:
            output.append(line)
    return "\n".join(output)


def _to_markdown(description: str) -> str:
    """规整千问视觉返回的描述文本。"""
    description = description.strip()
    if not description.startswith("#"):
        description = "# 课件内容\n\n" + description
    return description


def _guess_section(text: str) -> str:
    """从文本中猜测章节名：取第一行短标题。"""
    for line in text.splitlines():
        line = line.strip()
        if line and len(line) <= 30 and not _LINE_END_RE.search(line):
            return line
    return ""


def _first_heading(markdown: str) -> str:
    for line in markdown.splitlines():
        line = line.strip()
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def _cleanup(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass
