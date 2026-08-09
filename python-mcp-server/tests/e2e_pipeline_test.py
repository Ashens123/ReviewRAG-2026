"""端到端链路测试：Mock 解析 → 向量化 → Milvus 入库 → 语义检索。

前置条件：已执行 `docker compose up -d`（Milvus 可用）。
默认使用轻量模型 BAAI/bge-small-zh-v1.5（512 维）与独立测试集合，
避免与生产集合（bge-m3, 1024 维）相互干扰。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
os.environ.setdefault("MILVUS_VECTOR_DIM", "512")
os.environ.setdefault("MILVUS_COLLECTION", "review_documents_test")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from main import index_document, search_documents  # noqa: E402


def main() -> None:
    print("== step 1: index_document (mock parse -> embedding -> milvus) ==")
    indexed = index_document("sample-lecture.pdf", 1)
    print(json.dumps(indexed, ensure_ascii=False))
    assert indexed["status"] == "ok", indexed
    doc_id = indexed["doc_id"]

    print("== step 2: search_documents (query embedding -> milvus search) ==")
    results = search_documents("MCP 工具链路怎么验证", top_k=3)
    print(json.dumps(results, ensure_ascii=False))
    assert results["status"] == "ok", results
    assert len(results["results"]) >= 1, "should retrieve at least one hit"

    print(f"E2E PIPELINE OK (doc_id={doc_id}, hits={len(results['results'])})")


if __name__ == "__main__":
    main()
