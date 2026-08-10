# ReviewRAG 交接文档（供下一个 Codex Agent）

> 项目：基于大模型与 MCP 的校园复习智能辅导系统（2026 大创项目）
> 仓库：https://github.com/Ashens123/ReviewRAG-2026
> 本文件是面向下一个开发者的完整交接说明。先读本文件，再读根目录 README。

## 1. 项目一句话

Java(Spring Boot) + Python(FastAPI/FastMCP) 异构微服务的 RAG 校园复习辅导系统：
支持多知识库、PDF 上传解析入库（文本/版面/视觉三种通道）、带图文溯源的问答、会话落库。

## 2. 当前状态（截至 2026-08-10）

已完成并验证：
- Docker 底座：Milvus 2.5.27（etcd/MinIO 依赖）+ MySQL 8.0（宿主机 3307）
- Python 算力层：FastAPI + FastMCP（端口 8000），真实 PDF 解析（PyMuPDF 文本层 /
  PP-StructureV3 版面分析 + 千问视觉补全 / 整页视觉兜底），Milvus 读写，页面图片服务
- Java 网关（端口 8081）：Spring AI 1.0.0 + DeepSeek，MCP Client(SSE)，RAG 问答
  （`RagStrategy` 接口，无 Agent 默认实现），知识库 CRUD + 文件上传入库，
  会话/消息 MySQL 落库（Flyway），静态演示页（知识库管理 + 问答溯源两个 Tab）
- 已修复的关键问题：MCP 超时（20s→600s）、检索覆盖（多路查询改写 + 按页去重）、
  高亮坐标（页面尺寸字段）、Milvus 可见性（flush）

## 3. 目录结构

```
ReviewRAG/
├── docker-compose.yml          # Milvus + etcd + MinIO + MySQL
├── python-mcp-server/
│   ├── main.py                 # FastAPI + FastMCP 入口与 MCP 工具
│   ├── requirements.txt
│   ├── services/
│   │   ├── pdf_parser.py       # 文本/版面/视觉三通道解析
│   │   ├── layout.py           # PaddleX PP-StructureV3 封装（GPU）
│   │   ├── vision.py           # 千问视觉（DashScope OpenAI 兼容）
│   │   ├── chunker.py          # 语义分块（块合并 + 区域 bbox）
│   │   ├── embedding.py        # FlagEmbedding（bge，离线优先）
│   │   └── milvus_store.py     # Milvus 读写（kb_id 隔离）
│   └── tests/                  # 冒烟 / 端到端 / PDF 管线测试
├── java-gateway/
│   ├── pom.xml                 # Boot 3.5.3 + Spring AI 1.0.0 + JDBC/Flyway
│   └── src/main/
│       ├── java/.../gateway/   # controller / dto / service
│       └── resources/
│           ├── application.yml
│           ├── db/migration/   # V1 schema, V2 seed
│           └── static/index.html  # 演示页
└── docs/HANDOVER.md            # 本文件
```

## 4. 启动指南

顺序：**Docker → Python → Java**。

```powershell
# 1) 数据库
cd D:\ReviewRAG
docker compose up -d
docker compose ps          # 全部 healthy

# 2) Python（端口 8000；示例环境变量）
cd python-mcp-server
$env:EMBEDDING_MODEL='BAAI/bge-small-zh-v1.5'   # 生产切 bge-m3
$env:MILVUS_VECTOR_DIM='512'
$env:MILVUS_COLLECTION='review_documents_test'
$env:DOCUMENTS_DIR='D:/ReviewRAG;D:/ReviewRAG/uploads'
$env:DASHSCOPE_API_KEY='<你的千问 Key>'
$env:PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True'
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# GPU paddle（可选，见 README 版面分析一节）
uvicorn main:app --host 127.0.0.1 --port 8000

# 3) Java（端口 8081）
cd java-gateway
$env:DEEPSEEK_API_KEY='<你的 DeepSeek Key>'
mvn spring-boot:run
```

验证：`http://localhost:8000/health`、`http://localhost:8081/api/ping`，
浏览器打开 `http://localhost:8081/`。

## 5. 环境变量汇总

| 端 | 变量 | 默认 | 说明 |
| --- | --- | --- | --- |
| Python | EMBEDDING_MODEL | BAAI/bge-m3 | 演示用 bge-small-zh-v1.5（512d） |
| Python | MILVUS_VECTOR_DIM | 1024 | 必须与模型维度一致 |
| Python | MILVUS_COLLECTION | review_documents | 集合名 |
| Python | DOCUMENTS_DIR | D:/ReviewRAG | 分号分隔多根（页面图片按文件名解析） |
| Python | PAGE_CACHE_DIR | python-mcp-server/.cache/pages | 页面图片缓存 |
| Python | DASHSCOPE_API_KEY | 空 | 千问视觉，必填才启用视觉 |
| Python | PDF_LAYOUT_ENABLED | true | 版面分析开关；弱网可 false 兜底视觉 |
| Python | PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK | true（代码内） | 跳过模型源连通检查 |
| Python | PDF_TEXT_ONLY_THRESHOLD | 50 | 文本少于该字符数视为图像页 |
| Java | DEEPSEEK_API_KEY | 空 | 必填才能问答 |
| Java | MYSQL_URL / USERNAME / PASSWORD | localhost:3307/review_rag, review/ReviewRag@2026 | 数据源 |
| Java | REVIEWRAG_PYTHON_BASE_URL | http://localhost:8000 | 页面图片等资源地址 |
| Java | REVIEWRAG_UPLOAD_DIR | D:/ReviewRAG/uploads | 上传文件目录 |

## 6. API 清单（Java 网关 :8081）

- `GET /api/ping` 健康检查
- `POST /api/chat` `{question, topK, sessionId?, knowledgeBaseId?}` → answer + citations
- `POST /api/sessions` / `GET /api/sessions/{id}/messages` 会话
- `GET|POST /api/knowledge-bases` 列表/创建
- `DELETE /api/knowledge-bases/{id}` 删库（清 MySQL + Milvus 向量）
- `GET /api/knowledge-bases/{id}/documents` 文档列表
- `POST /api/knowledge-bases/{id}/documents` 上传 PDF（multipart: file, startPage, endPage, useVision）

Python :8000：`/health`、`/api/page-image?file=&page=`、MCP SSE `/mcp/sse`。

## 7. 数据模型

### MySQL（Flyway V1/V2）

users / courses / knowledge_bases / documents / document_chunks /
chat_sessions / chat_messages。V2 种子：用户高浩宸、课程、知识库 1、示例文档。
`document_chunks` 表暂未填充（预留溯源映射，当前溯源数据在 Milvus）。

### Milvus 集合（单集合 + kb_id 隔离）

字段：id(自增) / embedding(FLOAT_VECTOR, 维度=模型维度) / text_content /
page_number / bounding_box(JSON) / section / block_type / chunk_index /
source / page_width / page_height / kb_id(INT64)。
检索：COSINE，`kb_id == n` 过滤。插入与删除后调用 flush 保证可见。

## 8. 关键设计决策与踩坑记录（务必先读）

1. **Spring AI 1.0.0 MCP SSE 配置**：正确路径是
   `spring.ai.mcp.client.sse.connections.<名称>.url` + `.sse-endpoint`；
   `url` 用根地址（如 `http://localhost:8000`），`sse-endpoint` 用 `/mcp/sse`。
   SDK 用 `URI.resolve` 拼接，端点必须带完整前缀。
2. **MCP 工具返回值**是 `[{"text":"<JSON 字符串>"}]`，Java 端要先解包再解析。
3. **MCP 请求超时**默认 20s，已改 600s（整本 PDF 入库可能数分钟）。
4. **PowerShell 传参**会吞内嵌双引号，curl 联调一律用请求体文件。
5. **paddle/paddlex**：GPU 版从官方 cu126 源安装；需 `paddlex[ocr]`；
   导入顺序必须“先 paddlex 后 paddle”（torch DLL 冲突）；弱网下管线创建可能挂起，
   设 `PDF_LAYOUT_ENABLED=false` 用视觉兜底（本项目沙箱环境即如此）。
6. **高亮坐标**：`page_width/page_height` 必须是页面尺寸（960×540），
   前端 `scale = naturalWidth / pageWidth`；之前误用区块宽导致高亮错位。
7. **检索覆盖**：旧版 top-5 被单页块挤占；现为“查询改写（LLM 子查询 2~4 个）
   → 每路 top-8~16 → 合并 → 按页去重 5 条”。
8. **kb_id 隔离**：单集合 + 过滤，删除按 `kb_id` 清理（带 flush）。
9. **嵌入模型离线优先**：FlagEmbedding 加载时先设 `HF_HUB_OFFLINE=1`，
   避免新版 transformers 联网检查模板超时。

## 9. 已知限制

- 弱网下 PP-StructureV3 管线创建可能挂起 → 视觉页暂时整页高亮（布局分块+视觉补全
  代码已就绪，网络稳定时默认启用）；
- 检索模型偏轻（bge-small 512d）：查询改写已缓解字面匹配，bge-m3 + rerank 未做；
- 单用户（userId=1），无鉴权；
- 上传为同步阻塞（大文件需等待数分钟，前端有“解析入库中”提示）；
- 删除知识库清向量与记录，但上传文件仍留在磁盘；
- `document_chunks` 表未填充。

## 10. 下一步 TODO（按优先级）

1. 上传异步化：任务表 + 状态轮询（前端进度条）；
2. 检索升级：bge-m3（1024d，需重建集合重入库）+ 检索指令 + 交叉编码器 rerank
   （bge-reranker） + 混合检索（BM25/稀疏）；
3. 章节层级检索 / 上下文注入分块（前缀章节标题），支撑“大纲式梳理”；
4. Agent 化（`RagStrategy` 已预留）：意图路由、多步检索、自反思；
5. logprobs 置信度拒答（DeepSeek 已验证支持 logprobs）；
6. 前端：会话历史页、文档删除、解析进度；
7. MySQL 业务化补全：`document_chunks` 填充、多用户/鉴权；
8. 生产化：对象存储、日志、部署脚本、压测。

## 11. 健康验证清单

```powershell
docker compose ps                          # 4 个容器 healthy
curl http://localhost:8000/health
curl http://localhost:8081/api/ping
# 建库→上传→问答→溯源 一轮冒烟：
#   POST /api/knowledge-bases → POST .../documents(multipart) → POST /api/chat
#   浏览器 http://localhost:8081/ 点引用看高亮
```

## 12. 密钥与账号

- DeepSeek / 千问（DashScope）Key 由项目负责人提供，只通过环境变量注入，不入库；
- 交接时如 Key 已轮换，请向负责人重新索取；
- MySQL：root/ReviewRag@2026（3307），业务账号 review/ReviewRag@2026；
- MinIO 控制台：minioadmin/minioadmin（9001）。
