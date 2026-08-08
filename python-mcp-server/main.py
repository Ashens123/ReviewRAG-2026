"""ReviewRAG Python 算力层（MCP Server）入口。

当前阶段职责：
- 以 FastMCP 向 Java 网关 / 大模型暴露文档解析等工具；
- 注册 parse_document 的 Mock 实现，用于打通 MCP 工具调用链路。

后续规划：在 tools 包中补充真实文档解析（PyMuPDF / OCR）、
向量化（FlagEmbedding）与 Milvus 读写（pymilvus）。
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
        "Milvus 检索。当前提供 parse_document 模拟工具。"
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
