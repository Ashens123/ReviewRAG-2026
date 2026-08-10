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
from pathlib import Path
from typing import Any, Iterator

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24 推荐导入方式
except ImportError:  # pragma: no cover
    import fitz

from services.vision import vision_service

# 文本少于该字符数视为图像化页面，触发视觉兜底
TEXT_ONLY_THRESHOLD = int(os.getenv("PDF_TEXT_ONLY_THRESHOLD", "50"))
# 文档所在目录（页面图片服务按文件名在这些目录内解析，分号分隔支持多根）
DOCUMENTS_DIRS = [
    directory.strip()
    for directory in os.getenv("DOCUMENTS_DIR", "D:/ReviewRAG").split(";")
    if directory.strip()
]
# 页面图片缓存目录
PAGE_CACHE_DIR = os.getenv("PAGE_CACHE_DIR", "D:/ReviewRAG/python-mcp-server/.cache/pages")
# 版面分析输入渲染缩放（像素 = 磅 * ZOOM）
PAGE_RENDER_ZOOM = 2.0
# 是否启用 PP-StructureV3 版面分析（弱网/环境不稳定时可关闭，回退千问视觉整页）
LAYOUT_ENABLED = os.getenv("PDF_LAYOUT_ENABLED", "true").lower() != "false"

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
            blocks = _extract_text_blocks(page)
            content = _blocks_to_markdown(blocks)
            if not section:
                section = _guess_section(text)
        elif use_vision:
            image_path = _render_page_to_png(page)
            try:
                blocks, content, source = _layout_or_vision_parse(
                    image_path, text, page_number, rect
                )
                if not section:
                    section = _first_heading(content) or f"第 {page_number} 页"
            finally:
                _cleanup(image_path)
        else:
            content = _text_to_markdown(text) if text else "（本页无可提取文本）"
            blocks = [
                {
                    "text": content,
                    "bbox": [0.0, 0.0, float(rect.width), float(rect.height)],
                    "type": "page",
                }
            ]
            if not section:
                section = f"第 {page_number} 页"

    if not section:
        section = f"第 {page_number} 页"
    return {
        "text_content": content,
        "page_number": page_number,
        "bounding_box": [0.0, 0.0, float(rect.width), float(rect.height)],
        "page_width": float(rect.width),
        "page_height": float(rect.height),
        "section": section,
        "block_type": "page",
        "source": source,
        "blocks": blocks,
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


def get_pdf_page_count(file_path: str) -> int:
    """返回 PDF 页数。"""
    with fitz.open(file_path) as doc:
        return doc.page_count


def render_page_image(
    file_name: str,
    page_number: int,
    zoom: float = 2.0,
) -> tuple[str, float, float]:
    """按文档名与页码渲染（或返回缓存的）页面图片。

    Returns:
        (图片路径, 页面宽度pt, 页面高度pt)
    """
    base_dirs = [Path(directory).resolve() for directory in DOCUMENTS_DIRS]
    pdf_path = None
    for base in base_dirs:
        candidate = (base / file_name).resolve()
        if candidate.is_relative_to(base) and candidate.exists():
            pdf_path = candidate
            break
    if pdf_path is None:
        raise FileNotFoundError(f"文档不存在或不在允许目录内: {file_name}")

    cache_dir = Path(PAGE_CACHE_DIR)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / f"{pdf_path.stem}_p{int(page_number):03d}.png"

    with fitz.open(str(pdf_path)) as doc:
        page_number = int(page_number)
        if page_number < 1 or page_number > doc.page_count:
            raise ValueError(
                f"页码越界：文档共 {doc.page_count} 页，请求第 {page_number} 页"
            )
        page = doc[page_number - 1]
        width, height = float(page.rect.width), float(page.rect.height)
        if not cache_file.exists():
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            pix.save(str(cache_file))
    return str(cache_file), width, height


def _render_page_to_png(page: Any) -> str:
    """将 PDF 页面渲染为临时 PNG 图片。"""
    pix = page.get_pixmap(matrix=fitz.Matrix(PAGE_RENDER_ZOOM, PAGE_RENDER_ZOOM), alpha=False)
    fd, path = tempfile.mkstemp(suffix=".png", prefix="reviewrag_page_")
    os.close(fd)
    pix.save(path)
    return path


def _layout_or_vision_parse(
    image_path: str,
    page_text: str,
    page_number: int,
    rect: Any,
) -> tuple[list[dict[str, Any]], str, str]:
    """混合页解析：版面分析切块定位 + 千问视觉补全非文本区域。

    策略为互补而非互斥：
    - 文本块（标题/正文/列表等）：使用版面 OCR 文本 + 区域 bbox；
    - 图/表块：按 bbox 裁出区域，调用千问视觉生成语义描述并挂回该块；
    - 版面分析整体失败时，才回退千问视觉整页描述。
    """
    full_bbox = [0.0, 0.0, float(rect.width), float(rect.height)]
    if LAYOUT_ENABLED:
        try:
            from services.layout import analyze_page_image

            raw_blocks = analyze_page_image(image_path)
            blocks, vision_used = _build_blocks_with_vision(image_path, raw_blocks)
            if blocks:
                content = _blocks_to_markdown(blocks)
                if page_text:
                    content = f"> 页面自带文本：\n{page_text}\n\n{content}"
                return blocks, content, "mixed" if vision_used else "layout"
        except Exception:
            # 版面分析失败（如模型未就绪），走千问视觉整页描述
            pass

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
    if page_text:
        content = f"> 页面自带文本：\n{page_text}\n\n{content}"
    blocks = [{"text": content, "bbox": full_bbox, "type": "page"}]
    return blocks, content, "vision"


def _build_blocks_with_vision(
    image_path: str,
    raw_blocks: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    """把版面块转为入库块：文本块直接用 OCR，图/表块用视觉补全语义。"""
    blocks: list[dict[str, Any]] = []
    vision_used = False
    for raw in raw_blocks:
        label = raw["label"]
        bbox = [value / PAGE_RENDER_ZOOM for value in raw["bbox"]]
        text = raw["text"]
        if "title" in label or label in ("head", "header", "abstract"):
            block_type = "heading"
        elif label == "list":
            block_type = "list"
        elif label == "table":
            block_type = "table"
            if not text:
                text = _describe_region(image_path, raw["bbox"], "表格")
                vision_used = vision_used or bool(text)
        elif label in ("figure", "chart"):
            block_type = "paragraph"
            if not text:
                text = _describe_region(image_path, raw["bbox"], "图表")
                vision_used = vision_used or bool(text)
        elif label == "formula":
            block_type = "formula"
        else:
            block_type = "paragraph"
        if text:
            blocks.append({"text": text, "bbox": bbox, "type": block_type})
    return blocks, vision_used


def _describe_region(image_path: str, bbox: list[float], kind: str) -> str:
    """按 bbox 从页面渲染图裁剪区域，调用千问视觉生成语义描述。"""
    try:
        from PIL import Image

        with Image.open(image_path) as img:
            x0, y0, x1, y1 = [int(value) for value in bbox]
            pad = 6
            x0 = max(0, x0 - pad)
            y0 = max(0, y0 - pad)
            x1 = min(img.width, x1 + pad)
            y1 = min(img.height, y1 + pad)
            crop = img.crop((x0, y0, x1, y1))
        fd, path = tempfile.mkstemp(suffix=".png", prefix="reviewrag_region_")
        os.close(fd)
        crop.save(path)
        try:
            return vision_service.describe_image(
                path,
                f"这是文档中的{kind}区域，请用中文简要描述其主要内容与要点。",
            )
        finally:
            _cleanup(path)
    except Exception:
        return ""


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


def _extract_text_blocks(page: Any) -> list[dict[str, Any]]:
    """用 PyMuPDF 提取文本层块及其边界框（type=0 的文本块）。"""
    raw = page.get_text("dict")
    blocks: list[dict[str, Any]] = []
    for block in raw.get("blocks", []):
        if block.get("type") != 0:
            continue
        lines = []
        max_size = 0.0
        for line in block.get("lines", []):
            parts = []
            for span in line.get("spans", []):
                span_text = span.get("text", "")
                if span_text.strip():
                    parts.append(span_text)
                    max_size = max(max_size, float(span.get("size", 0)))
            if parts:
                lines.append("".join(parts))
        text = "\n".join(lines).strip()
        if not text:
            continue
        bbox = [float(value) for value in block["bbox"][:4]]
        blocks.append(
            {
                "text": text,
                "bbox": bbox,
                "type": _classify_text_block(text, max_size),
            }
        )
    return blocks


def _classify_text_block(text: str, max_size: float = 0.0) -> str:
    """根据字号与行特征判断文本块类型（标题/列表/引用/段落）。"""
    first = text.splitlines()[0].strip()
    short_line = (
        len(first) <= 30
        and not _LINE_END_RE.search(first)
        and not first.replace(" ", "").isdigit()
    )
    if max_size >= 15 and short_line:
        return "heading"
    if max_size <= 0 and short_line:
        return "heading"
    if first.startswith(("- ", "* ", "•", "1.", "1、")):
        return "list"
    if first.startswith(">"):
        return "quote"
    return "paragraph"


def _blocks_to_markdown(blocks: list[dict[str, Any]]) -> str:
    """将文本块转为 Markdown（标题块加 # 前缀）。"""
    lines = []
    for block in blocks:
        text = block["text"]
        if block.get("type") == "heading" and not text.startswith("#"):
            lines.append("# " + text)
        else:
            lines.append(text)
    return "\n\n".join(lines)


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
