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
- 真实解析：`parse_document` 现基于 PyMuPDF 提取文本层，文本过少时可开启 `use_vision=True`
  调用千问视觉生成 Markdown 描述（按量付费）。
- 已注册工具 `index_document`：文档解析 → 语义分块 → FlagEmbedding 向量化 → 写入 Milvus
  （集合 `review_documents`，记录页码/章节/区块类型/边界框等元数据）。
- 已注册工具 `index_pdf`：批量解析 PDF 连续页并入库，支持 `start_page`/`end_page`/`use_vision` 参数。
- 已注册工具 `search_documents`：语义检索，从 Milvus 召回与问题最相关的文档片段。
- 已注册工具 `describe_image`：调用千问视觉模型（qwen3.7-plus）描述图片内容，供多模态入库使用。
- 端到端链路测试：`python tests/e2e_pipeline_test.py`（自动使用轻量模型与独立测试集合，需 Milvus 已启动）。

向量化 / Milvus 相关配置通过环境变量调整（均有默认值）：
`MILVUS_URI`（默认 `http://localhost:19530`）、`EMBEDDING_MODEL`（默认 `BAAI/bge-m3`）、
`EMBEDDING_DEVICE`（默认 `cpu`）。首次调用向量化工具时会自动下载模型，请耐心等待。
千问视觉服务需要 `DASHSCOPE_API_KEY`（阿里云百炼），通过环境变量提供。
页面图片服务相关环境变量：`DOCUMENTS_DIR`（文档目录，默认 `D:/ReviewRAG`）、
`PAGE_CACHE_DIR`（页面图片缓存，默认 `python-mcp-server/.cache/pages`）。

### 版面分析（PP-StructureV3，GPU 优先）

图像化/混合页面（扫描件、图片型 PPT、图文混排页）采用**布局分块 + 视觉补全**
的组合策略（互补而非互斥）：
1. PaddleX PP-StructureV3 先做版面分析，把页面切成标题/正文/列表/表格/图等块并定位；
2. 文本块直接使用版面 OCR 文本 + 区域 bbox；
3. 图/表块按 bbox 从页面渲染图裁剪出区域，交给千问视觉生成语义描述并挂回该块坐标；
4. 仅在版面分析整体失败时，回退千问视觉整页描述。

纯文本页始终走 PyMuPDF 区域级提取（更轻量）。

环境要求（本项目虚拟环境已装好）：

```powershell
python -m pip install paddlepaddle-gpu==3.0.0 -i https://www.paddlepaddle.org.cn/packages/stable/cu126/
python -m pip install "paddlex[ocr]"
```

相关开关（均有默认值）：
- `PDF_LAYOUT_ENABLED`（默认 `true`）：弱网/环境不稳定时可设为 `false` 回退千问视觉；
- `PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK`（代码内默认开启）：模型已本地缓存时
  跳过模型源连通性检查，避免弱网挂起。

## 三、启动 Java Gateway

前置：JDK 17+、Maven 3.9+。

```powershell
cd java-gateway
mvn spring-boot:run
```

启动后默认监听 http://localhost:8081（本机 8080 可能被其他程序占用）。需要调用大模型时先配置环境变量：

```powershell
$env:DEEPSEEK_API_KEY = "sk-..."
```

说明：未配置 Key 时网关会使用占位 Key 正常启动，但真正的模型调用需在设置
`DEEPSEEK_API_KEY` 后重启服务。

网关通过 MCP（SSE）连接 Python MCP Server，因此**请先启动 Python 服务，再启动 Java 网关**。
MCP 请求超时已放宽到 600 秒，以容纳整本 PDF 的解析入库等长任务。

基础可用端点：
- `GET /api/ping`：健康检查（服务状态与时间戳）。
- `POST /api/chat`：RAG 问答，请求体 `{"question": "问题", "topK": 5}`，
  返回 `answer`（DeepSeek 生成，带 [n] 引用标注）与 `citations`
  （含页码、章节、区块类型、边界框、来源文档、页面尺寸与 `pageImageUrl` 等溯源元数据）。
  请求体可带 `sessionId`，问答将自动写入 MySQL（chat_messages）。
- `POST /api/sessions`：创建会话（`{"userId":1,"knowledgeBaseId":1,"title":"..."}`）。
- `GET /api/sessions/{id}/messages`：查询会话历史消息。
- `GET/POST /api/knowledge-bases`：知识库列表 / 创建（`{"courseId":1,"name":"...","description":"..."}`）。
- `DELETE /api/knowledge-bases/{id}`：删除知识库（MySQL 记录 + Milvus 向量）。
- `GET /api/knowledge-bases/{id}/documents`：知识库文档列表。
- `POST /api/knowledge-bases/{id}/documents`：上传 PDF 并入库
  （multipart：`file`、可选 `startPage`/`endPage`/`useVision`）。
- `GET /`：图文溯源演示页（静态页面），输入问题 → 查看答案与引用 → 点击引用
  在原始文档页面图片上渲染高亮框。
- Python 侧 `GET /api/page-image?file=<文档名>&page=<页码>`：页面图片端点，
  响应头携带页面尺寸（pt），供前端坐标换算。

已验证：DeepSeek API 支持 token 级 `logprobs` 返回，为“基于置信度估计的安全拒答”
创新点提供 API 基础（验证探针结果记录于项目文档）。

说明：入库切片带 `source`（来源文档名）字段，Java 网关通过
`reviewrag.python-base-url`（默认 `http://localhost:8000`）拼接页面图片地址。
引用已按页去重（每页保留相似度最高的一条，总数封顶 5 条）；文本页高亮为区域级
边界框（PyMuPDF 文本块合并），图像页暂为整页高亮（待 PP-StructureV3 接入）。
检索先取 ≥20 条候选再按页去重，避免单页块挤占导致覆盖不足。
Java 侧在检索前会先让 LLM 把问题改写成 2~4 个子查询**多路召回**后合并，
缓解“字面匹配”局限（如“设计模式”可扩展到“架构/协作模式”等语义相关片段）；
改写失败时自动回退为原始问题单路检索。

## 七、交接文档

面向下一个开发/Codex Agent 的完整交接文档见
[docs/HANDOVER.md](docs/HANDOVER.md)：架构、运行指南、数据模型、
关键设计决策与踩坑记录、已知限制、下一步 TODO 与健康验证清单。

## 四、MySQL 建模（Flyway 自动迁移）

Java 网关启动时通过 Flyway 自动执行 `db/migration` 下的迁移脚本，当前版本 V1 包含：

| 表 | 说明 |
| --- | --- |
| `users` | 用户（学号唯一） |
| `courses` | 课程 |
| `knowledge_bases` | 知识库（归属课程） |
| `documents` | 文档（`source_name` 对应 Milvus source） |
| `document_chunks` | 切片映射（Milvus doc_id + 页码/章节/区块/bbox，供溯源） |
| `chat_sessions` / `chat_messages` | 会话与消息（引用 JSON 落库） |

数据源配置（默认连接本机 3307 的 `review_rag` 库，可通过环境变量覆盖）：
`MYSQL_URL`、`MYSQL_USERNAME`、`MYSQL_PASSWORD`。

种子数据（V2 迁移）：用户（高浩宸/23301148）、课程、知识库与示例文档记录。

## 六、多知识库与文件上传

向量层采用**单集合 + `kb_id` 标量字段 + 检索过滤**实现知识库隔离：
- 入库时写入 `kb_id`，`search_documents`/`/api/chat` 携带 `knowledgeBaseId` 只召回该库内容；
- 删除知识库时按 `kb_id` 清理 Milvus 向量并删除 MySQL 记录。

上传链路：前端选文件 → Java 保存到 `REVIEWRAG_UPLOAD_DIR`
（默认 `D:/ReviewRAG/uploads`，gitignore 忽略）→ 调 MCP `index_pdf`
（带 `kb_id` 与页码范围/视觉开关）→ Python 解析入库 → 回写文档记录。

相关配置：Spring 上传上限 50MB；Python 端 `DOCUMENTS_DIR` 支持分号分隔多目录
（页面图片服务按文件名跨目录解析，上传目录需加入其中）。

## 五、RAG 策略预留

问答逻辑通过 `RagStrategy` 接口解耦，当前默认实现为无 Agent 的确定性策略
（`NonAgentRagStrategy`：MCP 检索 → 提示词组装 → 模型生成）。
后续 Agent 化（意图路由、多步工具调用）只需实现同一接口并替换装配即可。

## 四、后续规划

1. Python 算力层：真实文档解析 → FlagEmbedding 向量化 → 写入 / 检索 Milvus。
   （向量化与 Milvus 读写骨架已完成，待接入真实解析管线。）
2. Java 网关：会话编排、大模型调用，并通过 MCP 调用 Python 工具。
3. 业务数据：基于 MySQL 存储用户、课程、知识点等结构化数据。
