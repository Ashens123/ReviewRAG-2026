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
    ) -> int:
        """写入一条文档向量记录，返回自增 doc_id。"""
        result = self.client.insert(
            collection_name=self.collection_name,
            data=[
                {
                    "embedding": embedding,
                    "text_content": text_content,
                    "page_number": int(page_number),
                    "bounding_box": [float(v) for v in bounding_box],
                }
            ],
        )
        return int(result["ids"][0])

    def search(self, embedding: list[float], top_k: int = 5) -> list[dict[str, Any]]:
        """按余弦相似度检索，返回最相关的 top_k 条文档片段。"""
        hits = self.client.search(
            collection_name=self.collection_name,
            data=[embedding],
            limit=top_k,
            output_fields=["text_content", "page_number", "bounding_box"],
            search_params={"metric_type": "COSINE"},
        )
        return [
            {"distance": float(hit["distance"]), **hit["entity"]}
            for hit in hits[0]
        ]
