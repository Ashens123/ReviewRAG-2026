"""基于 PaddleX PP-StructureV3 的版面分析服务（GPU 优先）。"""

from __future__ import annotations

import os
from typing import Any

# 模型已本地缓存，跳过模型源连通性检查，避免弱网环境下挂起
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

_pipeline: Any | None = None


def _ensure_pipeline() -> Any:
    global _pipeline
    if _pipeline is None:
        # 先导入 paddlex（其内部会先加载 torch），再导入 paddle，
        # 避免 GPU 版 paddle 的 nvidia 库与 torch DLL 发生加载冲突。
        from paddlex import create_pipeline

        import paddle

        if os.getenv("PADDLE_DEVICE"):
            paddle.device.set_device(os.environ["PADDLE_DEVICE"])
        _pipeline = create_pipeline("PP-StructureV3")
    return _pipeline


def analyze_page_image(image_path: str) -> list[dict[str, Any]]:
    """对页面渲染图做版面分析，返回带 bbox（像素坐标）与标签的文本块。"""
    result = _ensure_pipeline().predict(image_path)
    blocks: list[dict[str, Any]] = []
    for prediction in result:
        blocks.extend(_extract_blocks(prediction))
    return blocks


def _extract_blocks(prediction: Any) -> list[dict[str, Any]]:
    """从 PP-StructureV3 的 parsing_res_list 提取版面块（LayoutBlock）。"""
    try:
        if hasattr(prediction, "get"):
            parsing_list = prediction.get("parsing_res_list", [])
        else:
            parsing_list = prediction["parsing_res_list"]
    except (KeyError, TypeError, AttributeError):
        parsing_list = []
    found: list[dict[str, Any]] = []
    for block in parsing_list:
        label = str(getattr(block, "label", "") or "").lower()
        content = str(getattr(block, "content", "") or "").strip()
        bbox = getattr(block, "bbox", None)
        if bbox and (content or label in ("figure", "chart", "table")):
            found.append(
                {
                    "text": content,
                    "bbox": [float(value) for value in bbox],
                    "label": label,
                }
            )
    return found
