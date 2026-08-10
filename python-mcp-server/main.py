"""ReviewRAG Python 算力层（MCP Server）入口。

当前职责：
- 以 FastMCP 向 Java 网关 / 大模型暴露文档解析、向量化入库与检索工具；
- parse_document 为 Mock 实现；index_document / search_documents 已接通
  FlagEmbedding 与 Milvus（依赖对应服务运行）。

后续规划：用真实文档解析管线（PyMuPDF / OCR / 版面分析）替换 Mock。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# FastMCP：面向大模型 / MCP Client 的工具层
# ---------------------------------------------------------------------------
mcp = FastMCP(
    "reviewrag-python-mcp-server",
    instructions=(
        "校园复习智能辅导系统的 Python 算力层：负责文档解析、向量化与"
        "Milvus 检索。提供 parse_document / index_document / "
        "search_documents 等工具。"
    ),
)


@mcp.tool()
def parse_document(
    file_path: str,
    page_number: int = 1,
    use_vision: bool = False,
) -> dict[str, Any]:
    """解析 PDF 文档的指定页（真实解析：文本层 + 可选千问视觉兜底）。

    Args:
        file_path: PDF 文件路径。
        page_number: 需要解析的页码，默认 1。
        use_vision: 文本过少时是否调用千问视觉模型（默认 False，避免意外费用）。

    Returns:
        JSON 对象，严格包含三个字段：
        - text_content: Markdown 格式的文本内容；
        - page_number: 整型页码；
        - bounding_box: [x_min, y_min, x_max, y_max] 浮点数数组。
    """
    from services.pdf_parser import parse_pdf_page

    parsed = parse_pdf_page(file_path, page_number, use_vision=use_vision)
    return {
        "text_content": parsed["text_content"],
        "page_number": parsed["page_number"],
        "bounding_box": parsed["bounding_box"],
    }


@mcp.tool()
def index_document(
    file_path: str,
    page_number: int = 1,
    use_vision: bool = True,
    knowledge_base_id: int = 0,
) -> dict[str, Any]:
    """解析 PDF 单页、语义分块并写入 Milvus（解析 → 分块 → 向量化 → 入库）。

    Args:
        file_path: PDF 文件路径。
        page_number: 需要解析的页码，默认 1。
        use_vision: 文本过少时是否调用千问视觉模型，默认 True。

    Returns:
        JSON 对象，包含 status、doc_ids、chunks 与 collection 等入库结果信息。
    """
    try:
        from services.chunker import chunk_blocks
        from services.embedding import embedding_service
        from services.milvus_store import MilvusStore
        from services.pdf_parser import parse_pdf_page

        parsed = parse_pdf_page(file_path, page_number, use_vision=use_vision)

        chunks = chunk_blocks(
            parsed["blocks"],
            page_number=parsed["page_number"],
        )
        for chunk in chunks:
            if chunk["section"] == "未知章节":
                chunk["section"] = parsed["section"]
        vectors = embedding_service.encode([chunk["text"] for chunk in chunks])
        store = MilvusStore()
        entities = [
            {
                "embedding": vector,
                "text_content": chunk["text"],
                "page_number": chunk["page_number"],
                "bounding_box": chunk["bounding_box"],
                "section": chunk["section"],
                "block_type": chunk["block_type"],
                "chunk_index": chunk["chunk_index"],
                "source": Path(file_path).name,
                "page_width": parsed["page_width"],
                "page_height": parsed["page_height"],
                "kb_id": int(knowledge_base_id),
            }
            for vector, chunk in zip(vectors, chunks)
        ]
        doc_ids = store.insert_batch(entities)
        return {
            "status": "ok",
            "doc_ids": doc_ids,
            "chunks": len(doc_ids),
            "collection": store.collection_name,
            "page_number": parsed["page_number"],
            "source": parsed["source"],
        }
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": str(exc)}


@mcp.tool()
def index_pdf(
    file_path: str,
    start_page: int = 1,
    end_page: int | None = None,
    use_vision: bool = True,
    knowledge_base_id: int = 0,
) -> dict[str, Any]:
    """批量解析并入库 PDF 的连续页（解析 → 分块 → 向量化 → 批量入库）。

    Args:
        file_path: PDF 文件路径。
        start_page: 起始页码，默认 1。
        end_page: 结束页码，默认到文档末尾。
        use_vision: 图像化页面是否调用千问视觉模型，默认 True。
            注意：启用视觉时每页一次 API 调用（按量付费），请按需限定页码范围。
        knowledge_base_id: 目标知识库 ID（Milvus 按 kb_id 隔离），默认 0。

    Returns:
        JSON 对象，包含每页解析摘要、总块数与入库结果。
    """
    try:
        from services.chunker import chunk_blocks
        from services.embedding import embedding_service
        from services.milvus_store import MilvusStore
        from services.pdf_parser import get_pdf_page_count, parse_pdf_page

        pages_meta = []
        page_errors = []
        entities = []
        total_chunks = 0
        total = get_pdf_page_count(file_path)
        end = total if end_page is None else min(int(end_page), total)
        start = max(1, int(start_page))
        for page_number in range(start, end + 1):
            try:
                parsed = parse_pdf_page(file_path, page_number, use_vision=use_vision)
            except Exception as exc:  # noqa: BLE001
                page_errors.append({"page": page_number, "error": str(exc)})
                continue
            chunks = chunk_blocks(
                parsed["blocks"],
                page_number=parsed["page_number"],
            )
            for chunk in chunks:
                if chunk["section"] == "未知章节":
                    chunk["section"] = parsed["section"]
                entities.append(
                    {
                        "embedding": None,
                        "text_content": chunk["text"],
                        "page_number": chunk["page_number"],
                        "bounding_box": chunk["bounding_box"],
                        "section": chunk["section"],
                        "block_type": chunk["block_type"],
                        "chunk_index": chunk["chunk_index"],
                        "source": Path(file_path).name,
                        "page_width": parsed["page_width"],
                        "page_height": parsed["page_height"],
                        "kb_id": int(knowledge_base_id),
                    }
                )
            pages_meta.append(
                {
                    "page": parsed["page_number"],
                    "chunks": len(chunks),
                    "source": parsed["source"],
                }
            )
            total_chunks += len(chunks)

        if not entities:
            return {
                "status": "ok",
                "pages": pages_meta,
                "total_chunks": 0,
                "page_errors": page_errors,
            }

        vectors = embedding_service.encode(
            [entity["text_content"] for entity in entities]
        )
        for entity, vector in zip(entities, vectors):
            entity["embedding"] = vector

        store = MilvusStore()
        doc_ids = store.insert_batch(entities)
        return {
            "status": "ok",
            "pages": pages_meta,
            "total_chunks": total_chunks,
            "doc_ids": doc_ids,
            "collection": store.collection_name,
            "page_errors": page_errors,
        }
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": str(exc)}


@mcp.tool()
def search_documents(
    query: str,
    top_k: int = 5,
    knowledge_base_id: int = 0,
) -> dict[str, Any]:
    """基于语义检索从 Milvus 召回与问题最相关的文档片段。

    Args:
        query: 用户的复习问题 / 查询文本。
        top_k: 返回结果条数，默认 5。
        knowledge_base_id: 知识库 ID（>0 时仅在该库内检索），默认 0 检索全部。

    Returns:
        JSON 对象，包含 status 与 results 列表。
    """
    try:
        from services.embedding import embedding_service
        from services.milvus_store import MilvusStore

        query_vector = embedding_service.encode([query])[0]
        hits = MilvusStore().search(
            query_vector,
            top_k=top_k,
            kb_id=knowledge_base_id,
        )
        return {"status": "ok", "results": hits}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": str(exc)}


@mcp.tool()
def delete_knowledge_base(knowledge_base_id: int) -> dict[str, Any]:
    """删除指定知识库在 Milvus 中的全部向量。

    Args:
        knowledge_base_id: 知识库 ID。

    Returns:
        JSON 对象，包含 status 与 deleted 条数。
    """
    try:
        from services.milvus_store import MilvusStore

        deleted = MilvusStore().delete_by_kb(knowledge_base_id)
        return {"status": "ok", "knowledge_base_id": int(knowledge_base_id), "deleted": deleted}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": str(exc)}


@mcp.tool()
def describe_image(
    image_path: str,
    prompt: str = "用中文详细描述这张图片的内容，包括版式与文字。",
) -> dict[str, Any]:
    """调用千问视觉模型描述图片内容（供多模态知识入库使用）。

    Args:
        image_path: 本地图片路径（支持 PNG/JPG 等常见格式）。
        prompt: 自定义描述要求，默认用中文详细描述。

    Returns:
        JSON 对象，包含 status 与 description。
    """
    try:
        from services.vision import vision_service

        description = vision_service.describe_image(image_path, prompt)
        return {"status": "ok", "description": description}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": str(exc)}


# ---------------------------------------------------------------------------
# FastAPI：对外 HTTP 服务（健康检查 + MCP 传输端点）
# ---------------------------------------------------------------------------
app = FastAPI(
    title="ReviewRAG Python MCP Server",
    description="基于 FastAPI + FastMCP 的校园复习智能辅导系统算力层",
    version="0.1.0",
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "python-mcp-server"}


@app.get("/api/page-image", response_model=None)
def page_image(file: str, page: int = 1) -> FileResponse | JSONResponse:
    """按文档名与页码返回页面图片（响应头携带页面尺寸，单位 pt）。"""
    try:
        from services.pdf_parser import render_page_image

        image_path, width, height = render_page_image(file, page)
        return FileResponse(
            image_path,
            media_type="image/png",
            headers={"X-Page-Width": str(width), "X-Page-Height": str(height)},
        )
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"error": str(exc)}, status_code=404)


# 将 FastMCP 以 SSE 传输协议挂载到 FastAPI：
#   MCP 端点: http://localhost:8000/mcp/sse
#   消息端点: http://localhost:8000/mcp/messages
app.mount("/mcp", mcp.sse_app())


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=os.getenv("MCP_SERVER_HOST", "0.0.0.0"),
        port=int(os.getenv("MCP_SERVER_PORT", "8000")),
        reload=os.getenv("MCP_SERVER_RELOAD", "true").lower() == "true",
    )
