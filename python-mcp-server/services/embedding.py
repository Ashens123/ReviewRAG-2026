"""基于 FlagEmbedding 的文本向量化服务。

模型采用延迟加载：首次调用 encode 时才下载/加载模型，
避免 MCP Server 启动阶段产生大量网络与内存开销。
支持 BGE-M3（BGEM3FlagModel）与常规 BGE 系列稠密模型（FlagModel）。
"""

from __future__ import annotations

import os
from typing import Any

DEFAULT_EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")


class EmbeddingService:
    """封装 FlagEmbedding 模型，对外提供文本 -> 稠密向量能力。"""

    def __init__(self, model_name: str = DEFAULT_EMBEDDING_MODEL) -> None:
        self.model_name = model_name
        self._model: Any | None = None
        self._model_type: str | None = None

    def _ensure_model(self) -> Any:
        if self._model is None:
            # 延迟导入：只有真正用到向量化时才加载 FlagEmbedding（含 torch）。
            from FlagEmbedding import BGEM3FlagModel, FlagModel

            if "bge-m3" in self.model_name.lower():
                self._model = BGEM3FlagModel(
                    self.model_name,
                    use_fp16=False,
                    device=os.getenv("EMBEDDING_DEVICE", "cpu"),
                )
                self._model_type = "m3"
            else:
                self._model = FlagModel(
                    self.model_name,
                    use_fp16=False,
                    device=os.getenv("EMBEDDING_DEVICE", "cpu"),
                )
                self._model_type = "flag"
        return self._model

    def encode(self, texts: list[str]) -> list[list[float]]:
        """将文本列表编码为稠密向量列表（与 Milvus FLOAT_VECTOR 字段对应）。"""
        if not texts:
            return []
        model = self._ensure_model()
        if self._model_type == "m3":
            outputs = model.encode(
                texts,
                return_dense=True,
                return_sparse=False,
                return_colbert_vecs=False,
            )
            return [vector.tolist() for vector in outputs["dense_vecs"]]
        vectors = model.encode(texts)
        return [vector.tolist() for vector in vectors]


# 全局单例：整个进程共享同一份模型实例。
embedding_service = EmbeddingService()
