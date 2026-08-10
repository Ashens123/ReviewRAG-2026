"""基于 pymilvus 的 Milvus 向量库读写服务。"""

from __future__ import annotations

import os
from typing import Any

from pymilvus import DataType, MilvusClient

DEFAULT_MILVUS_URI = os.getenv("MILVUS_URI", "http://localhost:19530")
DEFAULT_COLLECTION = os.getenv("MILVUS_COLLECTION", "review_documents")
# BAAI/bge-m3 稠密向量维度
DEFAULT_VECTOR_DIM = int(os.getenv("MILVUS_VECTOR_DIM", "1024"))


class MilvusStore:
    """封装集合（Collection）创建、数据写入与相似度检索。"""

    def __init__(
        self,
        uri: str = DEFAULT_MILVUS_URI,
        collection_name: str = DEFAULT_COLLECTION,
        dim: int = DEFAULT_VECTOR_DIM,
    ) -> None:
        self.client = MilvusClient(uri=uri)
        self.collection_name = collection_name
        self.dim = dim
        self.ensure_collection()

    def ensure_collection(self) -> None:
        """集合不存在时自动创建（幂等操作）。"""
        if self.client.has_collection(self.collection_name):
            return

        schema = self.client.create_schema(auto_id=True, enable_dynamic_field=False)
        schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True, auto_id=True)
        schema.add_field(field_name="embedding", datatype=DataType.FLOAT_VECTOR, dim=self.dim)
        schema.add_field(field_name="text_content", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="page_number", datatype=DataType.INT64)
        schema.add_field(field_name="bounding_box", datatype=DataType.JSON)
        schema.add_field(field_name="section", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="block_type", datatype=DataType.VARCHAR, max_length=64)
        schema.add_field(field_name="chunk_index", datatype=DataType.INT64)
        schema.add_field(field_name="source", datatype=DataType.VARCHAR, max_length=512)
        schema.add_field(field_name="page_width", datatype=DataType.FLOAT)
        schema.add_field(field_name="page_height", datatype=DataType.FLOAT)
        schema.add_field(field_name="kb_id", datatype=DataType.INT64)

        index_params = self.client.prepare_index_params()
        index_params.add_index(field_name="embedding", index_type="AUTOINDEX", metric_type="COSINE")
        self.client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
            index_params=index_params,
        )

    def insert(
        self,
        embedding: list[float],
        text_content: str,
        page_number: int,
        bounding_box: list[float],
        section: str = "",
        block_type: str = "text",
        chunk_index: int = 0,
    ) -> int:
        """写入一条文档向量记录，返回自增 doc_id。"""
        ids = self.insert_batch([
            {
                "embedding": embedding,
                "text_content": text_content,
                "page_number": page_number,
                "bounding_box": bounding_box,
                "section": section,
                "block_type": block_type,
                "chunk_index": chunk_index,
            }
        ])
        return ids[0]

    def insert_batch(self, entities: list[dict[str, Any]]) -> list[int]:
        """批量写入文档向量记录，返回自增 doc_id 列表。"""
        normalized = []
        for entity in entities:
            normalized.append(
                {
                    "embedding": entity["embedding"],
                    "text_content": entity["text_content"],
                    "page_number": int(entity["page_number"]),
                    "bounding_box": [float(value) for value in entity["bounding_box"]],
                    "section": str(entity.get("section", "")),
                    "block_type": str(entity.get("block_type", "text")),
                    "chunk_index": int(entity.get("chunk_index", 0)),
                    "source": str(entity.get("source", "")),
                    "page_width": float(entity.get("page_width", 0.0)),
                    "page_height": float(entity.get("page_height", 0.0)),
                    "kb_id": int(entity.get("kb_id", 0)),
                }
            )
        result = self.client.insert(
            collection_name=self.collection_name,
            data=normalized,
        )
        # 入库后立即落盘，保证后续检索立即可见；
        # 生产环境可按批次定时 flush 以降低开销。
        self.client.flush(self.collection_name)
        return [int(doc_id) for doc_id in result["ids"]]

    def search(
        self,
        embedding: list[float],
        top_k: int = 5,
        kb_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """按余弦相似度检索；指定 kb_id 时仅在该知识库内检索。"""
        filter_expr = None
        if kb_id is not None and kb_id > 0:
            filter_expr = f"kb_id == {int(kb_id)}"
        hits = self.client.search(
            collection_name=self.collection_name,
            data=[embedding],
            filter=filter_expr,
            limit=top_k,
            output_fields=[
                "text_content",
                "page_number",
                "bounding_box",
                "section",
                "block_type",
                "chunk_index",
                "source",
                "page_width",
                "page_height",
                "kb_id",
            ],
            search_params={"metric_type": "COSINE"},
        )
        return [
            {"distance": float(hit["distance"]), **hit["entity"]}
            for hit in hits[0]
        ]

    def delete_by_kb(self, kb_id: int) -> int:
        """按知识库 ID 删除该库全部向量，返回删除条数。"""
        result = self.client.delete(
            collection_name=self.collection_name,
            filter=f"kb_id == {int(kb_id)}",
        )
        # 落盘确保删除立即可见（与入库一致）
        self.client.flush(self.collection_name)
        return int(result.get("delete_count", 0))
