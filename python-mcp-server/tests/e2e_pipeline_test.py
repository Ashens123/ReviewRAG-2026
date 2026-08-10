"""端到端链路测试：Mock 解析 → 向量化 → Milvus 入库 → 语义检索。

前置条件：已执行 `docker compose up -d`（Milvus 可用）。
默认使用轻量模型 BAAI/bge-small-zh-v1.5（512 维）与独立测试集合，
避免与生产集合（bge-m3, 1024 维）相互干扰。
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

from main import index_document, search_documents  # noqa: E402

from services.milvus_store import DEFAULT_MILVUS_URI, DEFAULT_COLLECTION  # noqa: E402
from pymilvus import MilvusClient  # noqa: E402


def main() -> None:
    # 测试集合使用新 schema（含 section/block_type/chunk_index），先清空重建
    MilvusClient(uri=DEFAULT_MILVUS_URI).drop_collection(DEFAULT_COLLECTION)
    time.sleep(2)  # 等待删除完全生效，避免与重建产生竞态
    pdf = next(Path(r"D:\ReviewRAG").glob("*.pdf"))

    print("== step 1: index_document (mock parse -> embedding -> milvus) ==")
    indexed = index_document(str(pdf), 1, use_vision=False)
    print(json.dumps(indexed, ensure_ascii=False))
    assert indexed["status"] == "ok", indexed
    assert indexed["chunks"] >= 1, "should produce at least one semantic chunk"
    doc_ids = indexed["doc_ids"]

    print("== step 2: search_documents (query embedding -> milvus search) ==")
    results = search_documents("大型平台分析与设计", top_k=3)
    print(json.dumps(results, ensure_ascii=False))
    assert results["status"] == "ok", results
    assert len(results["results"]) >= 1, "should retrieve at least one hit"
    hit = results["results"][0]
    assert "section" in hit and "block_type" in hit and "chunk_index" in hit
    assert "source" in hit

    print(
        f"E2E PIPELINE OK (doc_ids={doc_ids}, chunks={indexed['chunks']}, "
        f"hits={len(results['results'])}, section={hit['section']}, "
        f"block_type={hit['block_type']})"
    )


if __name__ == "__main__":
    main()
