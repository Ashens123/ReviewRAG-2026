"""轻量冒烟测试：不依赖向量化模型与数据库，验证服务可导入、工具可调用。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from main import app, parse_document  # noqa: E402


def test_health() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_parse_document_schema() -> None:
    result = parse_document("demo.pdf", 2)

    assert set(result.keys()) == {"text_content", "page_number", "bounding_box"}
    assert isinstance(result["page_number"], int)
    assert isinstance(result["text_content"], str)
    assert result["text_content"].startswith("# ")

    box = result["bounding_box"]
    assert len(box) == 4
    assert all(isinstance(value, float) for value in box)


if __name__ == "__main__":
    test_health()
    test_parse_document_schema()
    print("SMOKE TEST OK: /health and parse_document")
