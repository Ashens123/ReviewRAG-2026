"""基于千问（DashScope OpenAI 兼容接口）的视觉理解服务。

用于第二阶段多模态解析：对 PDF/PPT 中的图表等非文本内容生成语义描述，
使其可被文本检索覆盖。密钥通过环境变量 DASHSCOPE_API_KEY 提供，
不会写入仓库。
"""

from __future__ import annotations

import base64
import mimetypes
import os
from pathlib import Path

import httpx

DASHSCOPE_BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL",
    "https://dashscope.aliyuncs.com/compatible-mode/v1",
)
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
VISION_MODEL = os.getenv("VISION_MODEL", "qwen3.7-plus")


class VisionService:
    """封装千问视觉模型，提供图片 -> 语义描述能力。"""

    def __init__(
        self,
        base_url: str = DASHSCOPE_BASE_URL,
        api_key: str = DASHSCOPE_API_KEY,
        model: str = VISION_MODEL,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def describe_image(
        self,
        image_path: str,
        prompt: str = "用中文详细描述这张图片的内容，包括版式与文字。",
    ) -> str:
        """读取本地图片并调用千问视觉模型，返回文字描述。"""
        if not self.api_key:
            raise RuntimeError("未配置 DASHSCOPE_API_KEY，无法调用千问视觉模型。")

        image_url = self._to_data_uri(image_path)
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": image_url}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "stream": False,
            "max_tokens": 1024,
        }
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                response = httpx.post(
                    f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json=payload,
                    timeout=90,
                )
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]
            except (httpx.HTTPError, OSError) as exc:
                last_error = exc
        raise RuntimeError(f"千问视觉调用失败: {last_error}")

    @staticmethod
    def _to_data_uri(image_path: str) -> str:
        path = Path(image_path)
        mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{encoded}"


# 全局单例
vision_service = VisionService()
