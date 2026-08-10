"""Markdown 语义分块服务。

将解析后的 Markdown 文本按标题 / 段落切分为带元数据的语义块：
- section: 当前最近的标题（章节）；
- block_type: heading / paragraph / list / table / code / quote；
- chunk_index: 块序号（供检索后按序重组）。
"""

from __future__ import annotations

import re
from typing import Any

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
LIST_ITEM_RE = re.compile(r"^\s*([-*•]|\d+[.、])")


def _classify_block(lines: list[str]) -> str:
    joined = "\n".join(lines).strip()
    if joined.startswith("#"):
        return "heading"
    if joined.startswith("|") or joined.startswith("|---"):
        return "table"
    if joined.startswith("```"):
        return "code"
    if joined.startswith(">"):
        return "quote"
    if any(LIST_ITEM_RE.match(line.strip()) for line in lines):
        return "list"
    return "paragraph"


def chunk_markdown(
    text: str,
    page_number: int,
    bounding_box: list[float],
    max_chars: int = 512,
    overlap: int = 64,
) -> list[dict[str, Any]]:
    """把 Markdown 文本切成带页码/章节/区块类型/边界框的语义块。"""

    lines = text.splitlines()
    blocks: list[tuple[str, list[str]]] = []
    current: list[str] = []
    section = "未知章节"

    def flush() -> None:
        nonlocal current
        if not current:
            return
        block_lines = [line for line in current if line.strip()]
        if block_lines:
            blocks.append((section, block_lines))
        current = []

    for line in lines:
        stripped = line.strip()
        heading = HEADING_RE.match(stripped)
        if heading:
            flush()
            section = heading.group(2).strip() or section
            current.append(stripped)
        elif not stripped:
            flush()
        else:
            current.append(line)
    flush()

    chunks: list[dict[str, Any]] = []
    chunk_index = 0
    for block_section, block_lines in blocks:
        block_type = _classify_block(block_lines)
        text_block = "\n".join(block_lines).strip()
        if not text_block:
            continue
        if len(text_block) <= max_chars:
            chunks.append(_make_chunk(text_block, block_section, block_type, page_number, bounding_box, chunk_index))
            chunk_index += 1
            continue
        # 超长块：按 max_chars 切分并保留 overlap 以维持语义连续
        start = 0
        while start < len(text_block):
            end = min(start + max_chars, len(text_block))
            piece = text_block[start:end].strip()
            if piece:
                chunks.append(_make_chunk(piece, block_section, block_type, page_number, bounding_box, chunk_index))
                chunk_index += 1
            if end >= len(text_block):
                break
            start = max(end - overlap, start + 1)
    return chunks


def chunk_blocks(
    blocks: list[dict[str, Any]],
    page_number: int,
    max_chars: int = 512,
    overlap: int = 64,
) -> list[dict[str, Any]]:
    """把带边界框的文本块合并为语义块。

    相邻的小块（列表项、短段落）会合并为一个块，并记录合并后的区域
    bbox（各块 bbox 的并集），使引用能够精确到文本区域而非整页。
    """
    chunks: list[dict[str, Any]] = []
    section = "未知章节"
    group: list[dict[str, Any]] = []
    group_len = 0

    def flush() -> None:
        nonlocal group, group_len
        if not group:
            return
        text = "\n".join(block["text"] for block in group).strip()
        if text:
            bbox = _union_bbox([block["bbox"] for block in group])
            types = {block.get("type", "paragraph") for block in group}
            block_type = (
                "heading"
                if types == {"heading"}
                else ("paragraph" if len(types) > 1 else types.pop())
            )
            chunks.append(
                _make_chunk(
                    text,
                    section,
                    block_type,
                    page_number,
                    bbox,
                    len(chunks),
                )
            )
        group = []
        group_len = 0

    for block in blocks:
        text = block.get("text", "").strip()
        if not text:
            continue
        block_type = block.get("type", "paragraph")
        if block_type == "heading":
            flush()
            section = text.lstrip("#").strip() or section
            group.append(block)
            flush()
            continue
        # 极短块（如孤立的标点）并入前一个块，避免碎片化
        if len(text) <= 4 and chunks:
            last = chunks[-1]
            last["text"] = last["text"] + text
            last["bounding_box"] = _union_bbox([last["bounding_box"], block.get("bbox")])
            continue
        if group and group_len + len(text) + 1 > max_chars:
            flush()
        group.append(block)
        group_len += len(text) + 1
    flush()
    return chunks


def _union_bbox(boxes: list[list[float]]) -> list[float]:
    """计算多个边界框的并集。"""
    return [
        float(min(box[0] for box in boxes)),
        float(min(box[1] for box in boxes)),
        float(max(box[2] for box in boxes)),
        float(max(box[3] for box in boxes)),
    ]


def _make_chunk(
    text: str,
    section: str,
    block_type: str,
    page_number: int,
    bounding_box: list[float],
    chunk_index: int,
) -> dict[str, Any]:
    return {
        "text": text,
        "section": section,
        "block_type": block_type,
        "page_number": int(page_number),
        "bounding_box": [float(value) for value in bounding_box],
        "chunk_index": int(chunk_index),
    }
