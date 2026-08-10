"""真实 PDF 解析管线测试：文本提取 + 千问视觉兜底 → 分块 → 入库 → 检索。

前置条件：
- Milvus 已启动（docker compose up -d）；
- 环境变量 DASHSCOPE_API_KEY 已配置（千问视觉按量付费，建议限定页码范围）。
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
os.environ.setdefault("MILVUS_VECTOR_DIM", "512")
os.environ.setdefault("MILVUS_COLLECTION", "review_documents_test")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymilvus import MilvusClient  # noqa: E402

from main import index_pdf, parse_document, search_documents  # noqa: E402
from services.milvus_store import DEFAULT_COLLECTION, DEFAULT_MILVUS_URI  # noqa: E402
from services.pdf_parser import parse_pdf_page  # noqa: E402


def main() -> None:
    pdf = next(Path(r"D:\ReviewRAG").glob("*.pdf"))
    print("pdf:", pdf.name)

    print("== step 1: text-only parse (page 1) ==")
    parsed = parse_document(str(pdf), 1, use_vision=False)
    print(json.dumps(parsed, ensure_ascii=False)[:200])
    assert set(parsed.keys()) == {"text_content", "page_number", "bounding_box"}

    print("== step 2: vision parse (page 2, image slide) ==")
    page2 = parse_pdf_page(str(pdf), 2, use_vision=True)
    print("source:", page2["source"], "| section:", page2["section"])
    print("content head:", page2["text_content"][:180].replace("\n", " / "))
    assert page2["text_content"]

    print("== step 3: index pages 1-2 with vision ==")
    MilvusClient(uri=DEFAULT_MILVUS_URI).drop_collection(DEFAULT_COLLECTION)
    time.sleep(2)
    indexed = index_pdf(str(pdf), 1, 2, use_vision=True)
    print(json.dumps(indexed, ensure_ascii=False))
    assert indexed["status"] == "ok", indexed
    assert indexed["total_chunks"] >= 2

    print("== step 4: search ==")
    results = search_documents("智能体系统设计模式有哪些", top_k=3)
    print(json.dumps(results, ensure_ascii=False)[:400])
    assert results["status"] == "ok", results
    assert "source" in results["results"][0]

    print("PDF PIPELINE TEST OK")


if __name__ == "__main__":
    main()
