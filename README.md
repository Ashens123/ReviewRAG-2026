# 校园复习智能辅导系统（ReviewRAG）

基于大模型（LLM）与 MCP 的校园复习智能辅导系统，采用 Monorepo（单体仓库）组织：

远程仓库：<https://github.com/Ashens123/ReviewRAG-2026>

| 目录 / 文件 | 说明 |
| --- | --- |
| `docker-compose.yml` | 一键拉起 Milvus（含 etcd、MinIO）与 MySQL 8.0 |
| `python-mcp-server/` | Python 算力层：FastAPI + FastMCP，提供文档解析等 MCP 工具 |
| `java-gateway/` | Java 控制网关：Spring Boot 3.x + Spring AI，预留大模型与 MCP Client 接入点 |

## 一、一键启动数据库

前置：Docker Desktop（或 Docker Engine + Docker Compose v2）。

```powershell
docker compose up -d
```

启动完成后：

| 服务 | 端口 | 说明 |
| --- | --- | --- |
| Milvus（向量库） | 19530（gRPC）、9091（健康检查 / WebUI） | 依赖 etcd 与 MinIO |
| MinIO | 9000（API）、9001（控制台） | 默认账号 minioadmin / minioadmin |
| MySQL 8.0 | 3307（容器内 3306） | root / ReviewRag@2026，默认库 `review_rag`（另有 review 账号） |

> 若你的电脑已安装原生 MySQL 占用 3306，项目使用宿主机 3307 映射容器内 3306，避免端口冲突。
> 连接串示例：`mysql -h 127.0.0.1 -P 3307 -u root -p`。

验证服务状态：

```powershell
docker compose ps
Invoke-RestMethod http://localhost:9091/healthz
```

停止（保留数据）与清理（删除全部数据，谨慎执行）：

```powershell
docker compose down
docker compose down -v
```

## 二、启动 Python MCP Server

```powershell
cd python-mcp-server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

- 接口文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health
- MCP（SSE）端点：http://localhost:8000/mcp/sse
- 已注册工具 `parse_document`（Mock），返回 JSON 三字段：
  `text_content`（Markdown）、`page_number`（整型）、`bounding_box`（`[x_min, y_min, x_max, y_max]` 浮点数组）。
- 已注册工具 `index_document`：文档解析 → FlagEmbedding 向量化 → 写入 Milvus（集合 `review_documents`）。
- 已注册工具 `search_documents`：语义检索，从 Milvus 召回与问题最相关的文档片段。
- 端到端链路测试：`python tests/e2e_pipeline_test.py`（自动使用轻量模型与独立测试集合，需 Milvus 已启动）。

向量化 / Milvus 相关配置通过环境变量调整（均有默认值）：
`MILVUS_URI`（默认 `http://localhost:19530`）、`EMBEDDING_MODEL`（默认 `BAAI/bge-m3`）、
`EMBEDDING_DEVICE`（默认 `cpu`）。首次调用向量化工具时会自动下载模型，请耐心等待。

## 三、启动 Java Gateway

前置：JDK 17+、Maven 3.9+。

```powershell
cd java-gateway
mvn spring-boot:run
```

启动后默认监听 http://localhost:8080。需要调用大模型时先配置环境变量：

```powershell
$env:OPENAI_API_KEY = "sk-..."
```

说明：未配置 Key 时网关会使用占位 Key 正常启动，但真正的模型调用需在设置
`OPENAI_API_KEY` 后重启服务。

后续在 `java-gateway/src/main/resources/application.yml` 中启用 MCP Client 配置，即可连接 Python MCP Server。

基础可用端点：`GET /api/ping`（返回服务状态与时间戳），用于快速验证网关是否正常运行。

## 四、后续规划

1. Python 算力层：真实文档解析 → FlagEmbedding 向量化 → 写入 / 检索 Milvus。
   （向量化与 Milvus 读写骨架已完成，待接入真实解析管线。）
2. Java 网关：会话编排、大模型调用，并通过 MCP 调用 Python 工具。
3. 业务数据：基于 MySQL 存储用户、课程、知识点等结构化数据。
