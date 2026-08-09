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
def parse_document(file_path: str, page_number: int = 1) -> dict[str, Any]:
    """Mock 文档解析：将指定文档的某一页解析为结构化 JSON。

    Args:
        file_path: 待解析文档的本地路径（Mock 阶段仅用于生成示例内容）。
        page_number: 需要解析的页码，默认 1。

    Returns:
        JSON 对象，严格包含三个字段：
        - text_content: Markdown 格式的文本内容；
        - page_number: 整型页码；
        - bounding_box: [x_min, y_min, x_max, y_max] 浮点数数组。
    """
    file_name = Path(file_path).name if file_path else "unknown.pdf"

    # TODO(phase-2): 替换为真实解析管线（PyMuPDF / OCR / 版面分析）。
    markdown_content = (
        f"# 第 {page_number} 页解析结果（Mock）\n\n"
        f"> 文档：{file_name}\n\n"
        "- 这是由 `parse_document` 生成的模拟文本内容，用于验证 MCP 工具链路。\n"
        "- 后续将替换为真实解析出的 Markdown 文本与版面信息。"
    )

    return {
        "text_content": markdown_content,
        "page_number": int(page_number),
        "bounding_box": [10.0, 20.5, 595.0, 841.5],  # [x_min, y_min, x_max, y_max]
    }


@mcp.tool()
def index_document(file_path: str, page_number: int = 1) -> dict[str, Any]:
    """解析文档并写入 Milvus 向量库（解析 → 向量化 → 入库全链路）。

    Args:
        file_path: 待解析文档的本地路径。
        page_number: 需要解析的页码，默认 1。

    Returns:
        JSON 对象，包含 status、doc_id 与 collection 等入库结果信息。
    """
    try:
        parsed = parse_document(file_path, page_number)

        from services.embedding import embedding_service
        from services.milvus_store import MilvusStore

        vectors = embedding_service.encode([parsed["text_content"]])
        store = MilvusStore()
        doc_id = store.insert(
            embedding=vectors[0],
            text_content=parsed["text_content"],
            page_number=parsed["page_number"],
            bounding_box=parsed["bounding_box"],
        )
        return {
            "status": "ok",
            "doc_id": doc_id,
            "collection": store.collection_name,
            "page_number": parsed["page_number"],
        }
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": str(exc)}


@mcp.tool()
def search_documents(query: str, top_k: int = 5) -> dict[str, Any]:
    """基于语义检索从 Milvus 召回与问题最相关的文档片段。

    Args:
        query: 用户的复习问题 / 查询文本。
        top_k: 返回结果条数，默认 5。

    Returns:
        JSON 对象，包含 status 与 results 列表。
    """
    try:
        from services.embedding import embedding_service
        from services.milvus_store import MilvusStore

        query_vector = embedding_service.encode([query])[0]
        hits = MilvusStore().search(query_vector, top_k=top_k)
        return {"status": "ok", "results": hits}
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
