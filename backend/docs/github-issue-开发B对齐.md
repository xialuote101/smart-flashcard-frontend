# 【开发 B 对齐】开发 C 后端已完成：数据表契约、接口约定与需确认清单

## 背景

开发 C 负责的「AI 生成 / 文档解析 / 间隔重复复习 / 统计 / 部署」后端已经全部完成并通过测试（后端 56 条、前端 32 条）。成员 B 的后端核心接口尚未开始，请**先按本 issue 对齐表结构与接口约定再动手**；有任何不同意见请先在本 issue 回复，由开发 C 更新文档后再改代码。

对应文档（均在仓库 `backend/` 下）：
- 完整对齐说明：`backend/docs/开发C与开发B对齐说明.md`
- 后端说明（环境变量、接口参数、生成规则、SM-2、已知限制）：`backend/app/ai/README.md`
- 部署说明：`backend/deploy/README.md`
- 前端改动说明与 PR 草稿：`backend/docs/开发C前端改动说明与PR草稿.md`

## 一、开发 C 已完成的工作

- 文档上传解析（PDF / Word / TXT）、章节识别与切块（保留原文出处）
- 大模型接入：Prompt 模板、OpenAI 兼容 `/chat/completions` 调用、JSON 输出解析与校验、超时/限流重试、鉴权失败提示
- 生成：关键词 / 粘贴文本同步生成预览；整书异步分批生成（进度、部分成功、失败重试、确认入库）；关键词结果缓存 24 小时
- 复习：SM-2 间隔重复（again / hard / good / easy）、每日复习队列、评分落库、错题队列、薄弱章节再次出题
- 统计仪表盘：今日复习、连续天数、每日 28 天趋势、知识集与章节维度
- 16 条 HTTP 接口（前缀 `/api`，camelCase，错误统一 `{"detail":"中文说明"}`）
- 独立运行入口（`app.ai.standalone:app`）、测试 56 条、部署文件（Dockerfile / docker-compose.yml / `.env.example`）
- 前端调用层（`frontend/src/api/client.js`）新增「仅 AI 模块走真实后端」的混合联调模式与同步生成 120 秒超时（经同意直接修改，说明与 PR 草稿见文档）

**关于 Key**：目前没有真实大模型 Key（按计划项目完成后再申请），真实调用尚未验收，这不影响成员 B 的开发。拿到 Key 后只需在 `backend/.env` 或环境变量中填入 `AI_LLM_API_KEY`，重启即用，无需改代码。未配置 Key 时生成接口返回 502「大模型尚未配置」，其余接口正常。

**C 已实现的 16 条接口**（由 C 负责，B 无需重复实现）：

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/ai/health` | 健康检查：状态、是否已配置大模型 |
| `POST /api/documents/upload` | 上传 pdf/docx/txt 并解析切块（multipart 字段名 `file`） |
| `GET /api/documents` | 文档列表（含 `chapterCount`） |
| `GET /api/documents/{documentId}/chunks` | 文档各章节切块 |
| `POST /api/generation/text` | 同步：粘贴文本 → 预览 |
| `POST /api/generation/keyword` | 同步：关键词 → 预览 |
| `POST /api/generation/document` | 异步：整书分批生成，立即返回任务 |
| `GET /api/generation/tasks` | 任务列表 |
| `GET /api/generation/tasks/{taskId}` | 任务详情（含预览） |
| `POST /api/generation/tasks/{taskId}/retry` | 失败任务重试 |
| `POST /api/generation/tasks/{taskId}/confirm` | 预览卡写入 `flashcard`，返回 `{count, task}` |
| `GET /api/review/daily` | 今日待复习队列 |
| `POST /api/review/{cardId}/rating` | 提交评分 `again/hard/good/easy` |
| `GET /api/review/wrong` | 错题队列 |
| `POST /api/review/regenerate-chapter` | 薄弱章节重新出题 |
| `GET /api/stats/dashboard` | 统计仪表盘数据 |

## 二、数据表契约（7 张表）

| 表名 | 维护方 | 用途 |
| --- | --- | --- |
| `knowledge_set` | B 维护（C 只读 `id`、`name`） | 知识集 |
| `source_document` | C | 上传文档与统计 |
| `document_chunk` | C | 文档切块（章节 + 原文） |
| `generation_task` | C | 生成任务与预览 |
| `flashcard` | **双方共用**：C 生成确认写入，B 手动管理也读写同一张表 | 闪卡 |
| `review_log` | C | 每次评分的复习记录 |
| `keyword_cache` | C | 关键词生成内容缓存（24 小时有效） |

关键规则：

- 表名与列名以 `backend/app/ai/models.py` 为准，**B 不要改名**。
- `knowledge_set`：C 依赖 `id`、`name`（统计接口显示集合名，为空时显示「知识集 id」）；B 可自行增加 `category`、`tags`、`description`、`is_public` 等列。若 B 想用 `title` 之类代替 `name`，请先告知 C 做映射。
- `flashcard` 字段映射：API（camelCase）↔ 数据库列：`setId`→`set_id`、`options`（数组）→`options_json`（JSON 字符串）、`source`（对象或 null）→`source_json`、`interval`→`interval_days`（避开 MySQL 关键字 `interval`）、`nextReviewTime`→`next_review_time`、`isWrong`→`is_wrong`；`id/type/question/answer/explanation/ef/repetitions/mastery` 同名。
- 闪卡新建默认值：`ef=2.5`、`interval_days=0`、`repetitions=0`、`next_review_time=当前 UTC 时间`、`mastery=0`、`is_wrong=false`；编辑内容字段时**不要重置** SM-2 相关字段。
- 题型校验：`type` 只能是 `qa`、`single`、`judge`；`single` 选项至少 2 个且答案在选项中；`judge` 选项固定 `["正确","错误"]`，答案以「正确」或「错误」开头。
- 删除知识集：由 B 在同一事务里删除 `review_log`（`card_id IN (SELECT id FROM flashcard WHERE set_id=:id)`）、`flashcard`（`set_id=:id`）、`generation_task`（`set_id=:id`）；`keyword_cache` 是内容级缓存，不随集合删除。
- 所有时间列存 naive UTC，接口输出带 `Z` 的 UTC ISO 字符串；`generation_task.params_json / preview_json` 与 `keyword_cache.cards_json` 存 JSON 字符串。
- 闪卡接口响应字段（B 的 CRUD 与 C 保持一致）：`id, setId, type, question, answer, options, explanation, source, ef, interval, repetitions, nextReviewTime, mastery, isWrong`。
- 各表完整列定义见 `backend/docs/开发C与开发B对齐说明.md` 第四节或直接看 `backend/app/ai/models.py`。

## 三、成员 B 需要提供、前端已经在调用的接口（15 条）

| 方法与路径 | 说明 |
| --- | --- |
| `POST /api/auth/login` | 登录，返回 token 与用户信息 |
| `POST /api/auth/register` | 注册 |
| `GET /api/auth/profile` | 获取个人资料 |
| `PUT /api/auth/profile` | 更新个人资料 |
| `GET /api/knowledge-sets` | 知识集列表 |
| `POST /api/knowledge-sets` | 新建知识集 |
| `PUT /api/knowledge-sets/{id}` | 更新知识集 |
| `DELETE /api/knowledge-sets/{id}` | 删除知识集（级联见上） |
| `GET /api/knowledge-sets/{setId}/flashcards` | 闪卡列表，支持 `keyword`、`type` 查询参数 |
| `POST /api/knowledge-sets/{setId}/flashcards` | 新建闪卡 |
| `PUT /api/flashcards/{id}` | 更新闪卡 |
| `DELETE /api/flashcards/{id}` | 删除闪卡 |
| `POST /api/flashcards/batch-delete` | 批量删除闪卡 |
| `POST /api/knowledge-sets/{setId}/share` | 生成分享链接 |
| `GET /api/knowledge-sets/{setId}/export` | 导出知识集 |

字段与响应格式以 `frontend/src/api/mock.js` 现有契约为准；C 的模块不依赖这些接口。

## 四、集成方式（B 的 FastAPI 主应用）

```python
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.ai.api import router as ai_router
from app.ai.service import AIService


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.ai_service = AIService()   # 读取 AI_* 环境变量
    try:
        yield
    finally:
        app.state.ai_service.shutdown()


app = FastAPI(lifespan=lifespan)
app.include_router(ai_router)            # 前缀 /api 已内置，不要重复加
```

- 最小示例见 `backend/app/ai/standalone.py`。
- 集成后 `AI_DATABASE_URL` 必须指向与 B 相同的数据库（SQLite 绝对路径或 `mysql+pymysql://...`）；表结构可用迁移工具从 `app.ai.models.Base` 生成，B 统一建表时可设 `AI_AUTO_CREATE_TABLES=false`（默认 true 只创建缺失的表，不会改已有表）。
- C 的路由目前不做登录校验；联调阶段前端登录走 mock（token 为 `mock-token`），请暂时不要给 C 路由加鉴权依赖，全量联调切换真实登录后再统一加。
- 合并后只启动 B 的后端进程（C 路由已在其内），不要重复占用 8000 端口。

## 五、需要成员 B 确认 / 回复的清单

- [ ] 1. 后端技术栈、入口文件、启动方式与端口（前端默认 `http://localhost:8000`）。
- [ ] 2. `knowledge_set` 实际表名与字段：是否保留 `id`、`name`、`created_at` 三列（名称列是 `name` 而非 `title`）？计划额外加哪些列？
- [ ] 3. B 的全部路由是否都带 `/api` 前缀；分享、导出接口的响应格式。
- [ ] 4. 认证方案：token 形态与存放位置（前端 mock 使用 localStorage 的 `flashcard_token`）、是否有全局登录中间件。
- [ ] 5. 数据库类型（SQLite / MySQL）与迁移工具；是否接受 C 的 6 张表结构并在统一迁移中建表。
- [ ] 6. B 的闪卡 CRUD 是否读写同一张 `flashcard` 表、按同一列名映射（不另建 B 自己的闪卡表）。
- [ ] 7. 删除知识集由 B 在事务里级联删除任务、闪卡、复习记录（或开外键级联）是否可行。
- [ ] 8. 第三节的 15 个接口能否全部提供、字段是否与 mock 一致。
- [ ] 9. 对任何命名或字段有不同意见，请先在本 issue 回复确认，由开发 C 更新文档后再改代码。

## 六、联调方式

1. **开发期（B 未完成时）**：C 独立后端运行在 `http://127.0.0.1:8000`；前端以 `VITE_USE_MOCK=true`、`VITE_USE_MOCK_AI=false`、`VITE_API_BASE_URL=http://127.0.0.1:8000` 启动，只有生成、文档、复习、统计四个模块走真实后端，登录/知识集/闪卡管理仍用 mock。C 已用该方式自测。
2. **B 完成后**：同一个库、B 的单一进程（挂载 C 路由）、前端 `VITE_USE_MOCK=false` 全部走真实后端并切换真实登录。
3. **验收顺序**：登录 → 知识集 CRUD → 文档上传 → 生成并确认（确认后的卡应出现在 B 的闪卡列表）→ B 手动新建的卡应出现在复习队列 → 删除知识集后复习与统计不再包含该集合数据。
