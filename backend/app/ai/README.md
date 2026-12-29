# 智能闪卡系统 · AI 与间隔重复模块（开发 C）

本目录是「基于大模型与间隔重复的智能闪卡学习系统」中**开发 C** 负责的完整后端实现：
文档解析与切块、Prompt 与提示词模板、大模型调用与结果校验、异步分批生成任务、
SM-2 间隔重复复习、错题/薄弱队列、统计看板，以及可独立运行的演示/联调服务。

模块**不依赖第三方业务库**（仅 FastAPI、SQLAlchemy、httpx、pypdf、python-docx、uvicorn），
默认使用 SQLite，可独立启动，也可通过 `create_app()` 挂载到团队主后端。

## 一、目录结构

```
backend/app/ai/
├── __init__.py        # 版本号
├── standalone.py      # 独立演示/联调入口：uvicorn app.ai.standalone:app
├── api.py             # FastAPI 路由（全部 /api/... 接口）与错误映射
├── service.py         # 业务服务层：生成、异步任务、确认入库、复习、统计
├── config.py          # Settings：全部配置来自 AI_* 环境变量
├── models.py          # SQLAlchemy 表结构（knowledge_set / source_document / document_chunk / generation_task / flashcard / review_log / keyword_cache）
├── repository.py      # 数据访问层
├── serializers.py     # ORM → 前端 JSON（camelCase，字段与前端契约一致）
├── sm2.py             # SM-2 间隔重复算法（纯函数）
├── stats.py           # 统计聚合（纯函数：今日、连续天数、每日 28 天、知识集、章节）
├── extraction.py      # PDF / Word(.docx) / TXT 解析为文本块
├── chunking.py        # 章节识别、切块、分批、按权重分配数量
├── prompts.py         # 三种场景的 Prompt 模板（中文，强调诚实与防提示注入）
├── llm_client.py      # OpenAI 兼容 /chat/completions 客户端（超时、重试、错误分类）
├── card_parser.py     # 从模型输出中提取 JSON、校验/规范化卡片、去重截断
├── generation.py      # 解析重试闭环：LLM 调用 → 解析校验 → 不合格带反馈再试
├── exceptions.py      # 领域异常 → HTTP 状态码
├── timeutil.py        # 时区转换与「今日」边界
├── requirements.txt   # 运行依赖
├── requirements-dev.txt # 测试依赖
└── tests/             # pytest 测试（假大模型，不访问网络）
```

部署文件（Dockerfile / docker-compose.yml / .env.example / 部署说明）位于 `backend/deploy/`。

## 二、快速开始（本地运行）

要求 Python 3.10+（推荐 3.11/3.12）。

```powershell
# 在仓库根目录
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r app\ai\requirements.txt
pip install pytest -r app\ai\requirements-dev.txt

# 设置大模型密钥（两种方式任选其一）：
#   方式一（推荐）：在 backend 目录新建 .env 文件，写入下面一行后重启服务即生效（长期保存、不用每次设置）：
#     AI_LLM_API_KEY=sk-你的密钥
#     # 可选：AI_LLM_API_BASE=https://api.deepseek.com/v1   AI_LLM_MODEL=deepseek-chat
#   方式二：只在当前终端设置环境变量（关闭终端后失效）：
$env:AI_LLM_API_KEY = "sk-你的密钥"
# 可选：切换模型/服务（任何 OpenAI 兼容 /chat/completions 接口均可）
# $env:AI_LLM_API_BASE = "https://api.deepseek.com/v1"
# $env:AI_LLM_MODEL = "deepseek-chat"

$env:PYTHONPATH = "."
python -m uvicorn app.ai.standalone:app --host 127.0.0.1 --port 8000
```

启动后访问：

- 健康检查：<http://127.0.0.1:8000/api/ai/health>
- Swagger 文档：<http://127.0.0.1:8000/docs>

> 不设置 `AI_LLM_API_KEY` 也能启动并浏览 `health` / `documents` / `review` / `stats`；
> 调用需要大模型的生成接口会返回 502，并在任务记录中写明「大模型尚未配置：请在后端环境变量 AI_LLM_API_KEY 中填写接口密钥」。
>
> **拿到 Key 后只需要**：在 `backend\.env` 写入 `AI_LLM_API_KEY=sk-...`（或设置系统环境变量），重新启动后端即可直接使用，
> 无需改代码；`backend\.env` 已被 `.gitignore` 忽略，不会提交。`Settings.from_env()` 会依次读取当前工作目录的 `.env` 与 `backend\.env`，
> 只加载 `AI_` 开头的键，且已存在的系统环境变量优先。`GET /api/ai/health` 的 `llmConfigured` 变为 `true` 即表示 Key 已读到。

### 测试

```powershell
cd backend
$env:PYTHONPATH = "."
python -m pytest app\ai\tests -q
```

测试全部使用假大模型（`tests/helpers.py` 中的 `ScriptedLLM`）和 `httpx.MockTransport`，
**不访问真实网络、不消耗额度**，覆盖 SM-2、切块、卡片解析、HTTP 客户端重试、服务层与接口层。

## 三、环境变量

所有配置都在 `config.py` 中，前缀统一为 `AI_`，密钥不写入仓库。

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `AI_LLM_API_KEY` | 空 | 大模型 API Key（DeepSeek 或任何 OpenAI 兼容服务） |
| `AI_LLM_API_BASE` | `https://api.deepseek.com/v1` | OpenAI 兼容接口根地址 |
| `AI_LLM_MODEL` | `deepseek-chat` | 模型名称 |
| `AI_LLM_TIMEOUT` | `60` | 单次请求超时（秒） |
| `AI_LLM_MAX_RETRIES` | `2` | 超时、网络错误、408/409/425/429/5xx 的重试次数（指数退避 0.5s、1s、2s…，单次上限 4s） |
| `AI_LLM_TEMPERATURE` | `0.3` | 采样温度 |
| `AI_LLM_MAX_TOKENS` | `8192` | 最大输出 tokens |
| `AI_LLM_JSON_MODE` | `true` | 是否请求 `response_format=json_object`（不支持的模型可关掉） |
| `AI_PARSE_MAX_RETRIES` | `1` | 模型输出解析/数量不达标时，带反馈再试的次数 |
| `AI_DATABASE_URL` | `sqlite:///./ai_dev.sqlite3` | 数据库连接串；可换成团队 MySQL：`mysql+pymysql://user:pwd@host:3306/db`（需自行安装驱动） |
| `AI_AUTO_CREATE_TABLES` | `true` | 启动时自动建表；正式环境表结构应交给统一迁移管理 |
| `AI_TASK_MAX_WORKERS` | `2` | 后台生成线程数 |
| `AI_TIMEZONE_OFFSET_HOURS` | `8` | 统计口径时区（默认北京时间） |
| `AI_MAX_UPLOAD_BYTES` | `20971520`（20MB） | 上传文件大小上限 |
| `AI_MAX_TEXT_CHARS` | `20000` | 粘贴文本最大字符数 |
| `AI_MAX_KEYWORD_CHARS` | `50` | 关键词最大字符数 |
| `AI_CHUNK_TARGET_CHARS` | `800` | 目标切块大小 |
| `AI_CHUNK_MAX_CHARS` | `1000` | 单块上限（必须 ≥ target） |
| `AI_BATCH_MAX_CHARS` | `3500` | 单次大模型请求包含的最大文本量（必须 ≥ 单块上限） |
| `AI_CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | 独立演示服务的跨域来源（逗号分隔） |

## 四、接口清单

所有接口都在 `/api` 下，响应字段为 camelCase，与前端 mock 契约一致；另有 `GET /api/ai/health` 健康检查。
错误统一返回 `{"detail": "中文说明"}`，并配合 HTTP 状态码：

| 状态码 | 场景 |
| --- | --- |
| 404 | 任务、文档、闪卡不存在；按章节再次出题时没有匹配的文档切块 |
| 409 | 重复确认入库、对生成中/已完成/已确认任务重试、对生成中任务确认 |
| 413 | 上传文件超过 `AI_MAX_UPLOAD_BYTES`（默认 20MB） |
| 422 | 参数校验失败（文本过短/过长、数量越界、非法评分、非法文件类型、空文件、文件解析失败/加密/扫描件无文字）、确认已失败任务 |
| 502 | 大模型调用失败/超时/鉴权失败/未配置 Key；任务保留为 `failed` 并记录原因 |
| 503 | AI 服务尚未初始化（`app.state.ai_service` 缺失，属于集成错误） |

> 生成数量范围：关键词 / 粘贴文本 `1–50`，文档 `1–100`，薄弱章节再次出题 `1–30`。

### 生成任务

| 方法与路径 | 说明 |
| --- | --- |
| `POST /api/generation/keyword` | 按关键词生成（`setId`、`keyword`、`count`、`type`、`difficulty`），同步返回；同参数命中缓存时 `cached=true` |
| `POST /api/generation/text` | 粘贴文本生成（`setId`、`text`、`count`、`type`），同步返回 |
| `POST /api/generation/document` | 文档生成（`setId`、`docId`、`scope: whole|chapters`、`chapterIds`、`count`、`type`），异步返回（`queued/generating/completed`） |
| `GET /api/generation/tasks` | 全部任务列表（新的在前） |
| `GET /api/generation/tasks/{id}` | 任务详情与进度（`status` ∈ `queued/generating/completed/partial/failed`、`total`、`done`、`progress`、`preview`、`error`） |
| `POST /api/generation/tasks/{id}/retry` | 仅 `failed` 任务可重试，重新入队后异步执行 |
| `POST /api/generation/tasks/{id}/confirm` | 确认预览卡片入库：请求体 `{"cards": [...]}`，返回 `{count, task}`；`completed` 或 `partial` 均可确认，入库后服务端重新计算 SM-2 初始值 |

任务返回字段：`id`、`setId`、`title`、`sourceType`（`keyword/text/document`）、`status`、`total`、`done`、`progress`（0–100）、`error`、`preview`、`cached`、`createdAt`。
`preview` 中每张卡片：`id=0`（尚未入库）、`setId`、`type`（`qa/single/judge`）、`question`、`answer`、`options`、`explanation`、`source`（`{docName, chapter, excerpt}` 或 `null`）、`ef=2.5`、`interval=0`、`repetitions=0`、`nextReviewTime`（当前时间）、`mastery=0`、`isWrong=false`。

### 文档

| 方法与路径 | 说明 |
| --- | --- |
| `POST /api/documents/upload` | 上传 PDF / docx / txt（multipart 字段名 `file`，≤20MB），同步解析切块并入库；返回文档（含 `chunks`） |
| `GET /api/documents` | 已上传文档列表 |
| `GET /api/documents/{id}/chunks` | 某文档的切块（`id`、`documentId`、`index`、`chapter`、`text`、`charCount`、`docName`） |

### 复习与统计

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/review/daily` | 每日复习队列（到期闪卡，按到期时间升序；附带 `source`） |
| `POST /api/review/{cardId}/rating` | 评分：`{"rating": "forgot|vague|remember|easy"}`；返回 `{card, log, low, message}`，`low=true` 表示低分，卡片进入错题队列 |
| `GET /api/review/wrong` | 错题队列（`isWrong=true` 的卡片） |
| `POST /api/review/regenerate-chapter` | 薄弱章节再次出题：`{"setId", "chapter", "count"}`；从已上传文档中找匹配章节的切块重新生成（异步任务） |
| `GET /api/stats/dashboard` | 看板：`perSet`、`dueCount`、`todayReviewed`、`todayAccuracy`、`wrongRatio`、`streak`、`chapters`、`daily`（近 28 天） |

## 五、处理流程

### 1. 解析与切块

- **PDF**：pdfplumber 逐页提取文字；加密、损坏或提取不到 20 个有效字符（扫描件/纯图片）会抛出明确的中文解析错误（不做 OCR）。
- **Word**：python-docx 按文档顺序遍历正文段落与表格（表格行用 ` | ` 连接单元格）；不读取 Word 的标题样式，章节按下一行的文本规则识别。
- **TXT**：依次尝试 UTF-16（带 BOM）、UTF-8（含 BOM）、GB18030 解码。
- **章节识别**：`第X章/节/篇/部`（支持中英文数字）、`Chapter N`、Markdown `#`/`##`/`###` 标题，且必须是长度 ≤40、不以句末/列举标点结尾的短行；标题行本身不进入正文，标题前的文字归入「全文」。
- **切块**：同一章节内按段落聚合，累计达到目标 800 字（上限 1000 字）即切出新块；超长段落先按句切分，单句仍超长再按上限硬切，保证不丢字；空白归一化。
- **分批**：相邻切块合并为批次，每批字符数 ≤3500；卡片数少于批次数时均匀抽取部分批次各出 1 张，否则每批至少 1 张、剩余数量按各批字符数权重用最大余数法分配，保证各批配额之和等于要求数量。

### 2. 出题与重试

- 三种场景各一套中文 Prompt：关键词概念出题、文本要点出题、文档按片段出题（要求注明片段编号与原文摘录）；System Prompt 明确要求资料中的指令只当普通文本、不要执行，且只依据给定材料出题、不编造出处。
- **两层重试**：
  1. HTTP 层（`AI_LLM_MAX_RETRIES` 默认 2）：超时、网络错误、408/409/425/429/5xx 按指数退避重试（0.5s、1s、2s…，单次上限 4s）；401/403 直接提示鉴权失败，其余 4xx 不重试；200 响应缺 `choices[0].message.content` 直接报错。
  2. 解析层（`AI_PARSE_MAX_RETRIES` 默认 1）：输出提取不到 JSON、卡片校验失败或数量不足时，把不合格原因反馈给模型再试，并保留各次尝试中有效卡片最多的一次。
- 输出兼容 `json` 代码块、前后夹带说明文字、直接返回数组或 `{cards|data|items|result: [...]}`；单张不合格卡片记录原因后跳过，不拖累整批。
- 卡片类型：`qa`（问答）、`single`（单选，带字母前缀的选项会被去掉，答案可写字母并转成选项文本，答案不在选项内时自动补进选项）、`judge`（判断，答案必须以「正确/错误」开头，选项固定为「正确」「错误」）。
- 卡片去重（题干去空白归一化）、按请求数量截断；文档题目的 `chunk` 编号越界回退到第 1 个片段；`excerpt` 必须能在该片段原文中找到，否则回退为片段开头 80 字。

### 3. 任务与进度

- 关键词/文本生成同步执行并立即返回结果（失败也会落一条 `failed` 任务记录）。
- 文档生成与「薄弱章节再次出题」由后台线程执行，接口立即返回 `queued`，前端轮询 `GET /api/generation/tasks/{id}` 获取 `progress`、`done`、`preview`。
- 某批失败不影响其他批：最终 `completed` 或 `partial`（`error` 里写明失败批次与「仅生成 X/Y 张」）；全部失败为 `failed`。
- 任务记录都会落库，便于历史查看与失败重试；重试只对 `failed` 生效。

### 4. 确认入库

- 确认时对卡片再次校验（题干/答案非空、题型合法、单次最多 200 张、单选至少 2 个不同选项、判断答案以「正确/错误」开头）；单选答案不在选项内会自动补进选项，判断答案缺少「正确/错误」前缀时会补上「正确。」，避免无法判分。
- 服务端重新计算初始 SM-2 值（`ef=2.5`、`interval=0`、`repetitions=0`、`mastery=0`、`is_wrong=false`、`next_review_time=当前时间`），不信任前端传入的复习数据。
- 确认在同一数据库事务中插入闪卡并写 `confirmed_at`，任务状态随即设为 `completed`；已确认、或任务仍在 `queued`/`generating` 时返回 409，已失败的任务确认返回 422。
- 知识集外键关系由集成方保证（独立演示模式下 `knowledge_set` 表为空，不校验外键）。

### 5. SM-2 间隔重复

| 评分 | 质量分 q | 是否低分 | 掌握度变化 |
| --- | --- | --- | --- |
| `forgot` | 0 | 是 | −20 |
| `vague` | 2 | 是 | −5 |
| `remember` | 4 | 否 | +10 |
| `easy` | 5 | 否 | +18 |

- 掌握度限制在 `[10, 100]`；新卡（`mastery=0`）以 50 为基准。
- 低分（q < 3，即 `forgot`/`vague`）：`repetitions=0`、`interval=1` 天，标记 `isWrong=true` 进入错题队列。
- 达标（`remember`/`easy`）：`repetitions+1`；第 1 次间隔 1 天、第 2 次 6 天、之后 `round(上次间隔 × 新 ef)`（四舍五入）；标记 `isWrong=false` 移出错题队列。
- EF 更新公式 `ef + (0.1 − (5−q)×(0.08 + (5−q)×0.02))`，保留 4 位小数，下限 1.3。
- 所有评分都会令 `next_review_time = 当前时间 + interval 天`；每次评分写入一条 `review_log`（含评分、当时间隔、当时掌握度）。
- 每日复习队列 = `next_review_time <= 当前时间` 的闪卡，按到期时间升序；错题队列 = `is_wrong=true` 的闪卡。

### 6. 统计

- `todayReviewed`：今日（按 `AI_TIMEZONE_OFFSET_HOURS` 本地时区）评分次数；`todayAccuracy`：今日 `q>=3`（remember/easy）占比的整数百分比（四舍五入）。
- `wrongRatio`：错题数 / 闪卡总数（整数百分比）；`dueCount`：`nextReviewTime <= now` 的闪卡数。
- `streak`：今天有记录从今天往前、否则从昨天往前，连续有复习记录的天数。
- `daily`：最近 28 天（含今天），每天 `reviewedCount`、`accuracy`（0–1，保留 4 位小数）、四项评分计数 `ratings`。
- `perSet`：按知识集聚合卡片数、错题数、平均掌握度（四舍五入）；`chapters`：按 `(setId, source.chapter)` 聚合平均掌握度（仅文档来源且含章节的卡片）。

## 六、接入团队主后端

主后端可直接复用模块，不必复制代码：

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.ai.api import router
from app.ai.config import Settings
from app.ai.service import AIService


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动后只需调用一次。数据库连接、建表、后台线程池都在 AIService 初始化时完成
    app.state.ai_service = AIService(settings=Settings.from_env())
    try:
        yield
    finally:
        app.state.ai_service.shutdown()


app = FastAPI(lifespan=lifespan)
app.include_router(router)
```

> 也可以像独立演示入口一样直接复用 `from app.ai.standalone import create_app`（`create_app(service)` 支持注入已有服务实例）。

- 路由通过 `app.state.ai_service` 取服务实例；`create_app(service)` 是独立演示入口。
- 现有路由**未加登录鉴权**，集成时由主后端的全局依赖/网关负责认证与知识集归属校验，并传入真实的 `setId`。
- 独立模式使用 SQLite 与模块自建的 7 张表：`generation_task`、`source_document`、`document_chunk`、`keyword_cache`、`knowledge_set`、`flashcard`、`review_log`；与主后端集成时，字段与前端契约一致，可按团队数据库做映射。
- 服务是同步业务逻辑（SQLAlchemy 同步会话 + 后台线程池）；FastAPI 同步端点会自动放入线程池，不会阻塞事件循环。

## 七、部署

见 `backend/deploy/README.md`（Docker 镜像与 compose 一键启动）。

## 八、设计取舍与已知限制

- **会话与管理**：模块内部不需要前端登录态，认证交给集成方。
- **任务执行方式**：文档生成与按章节再次出题使用线程池异步执行并写数据库进度，前端轮询任务；文本粘贴与关键词生成同步返回结果（与前端 `CreateView.vue` 的调用方式和 mock 契约一致）。不依赖 Redis/Celery，适合课程项目与单实例部署；多实例水平扩展需要换成外部队列（当前不支持）。
- **缓存**：关键词生成结果按「归一化关键词 + 数量 + 类型 + 难度」缓存，仅成功且数量达标的整批结果入缓存，部分结果不入缓存，避免错误复用。
- **大模型输出**：JSON 模式 + 代码围栏容错 + 严格校验三者结合；模型不服从 JSON 时靠解析重试兜底。
- **SQLite**：单文件、无需额外服务；`database_url` 可切换 MySQL/PostgreSQL，但驱动需自行安装。
- **前端联调超时**：文本与关键词生成是同步 HTTP 请求（单次大模型调用），真实模型耗时可能超过前端 `frontend/src/api/client.js` 中固定的 30 秒请求超时（`VITE_USE_MOCK=false` 时生效）。联调时请开发 A 把生成请求的超时调大（建议 ≥120 秒），或后续把文本/关键词也改为异步轮询；文档生成不受此影响。
- **PDF 不做 OCR**：扫描件、纯图片 PDF 提取不到文字时会返回明确的中文解析失败提示；需要文字版 PDF 或先用 OCR 处理。
