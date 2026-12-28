# 部署说明（开发 C · AI 服务）

本目录提供 AI 与间隔重复模块的部署文件：`Dockerfile`、`docker-compose.yml`、`.env.example`。
模块说明与接口文档见 [../app/ai/README.md](../app/ai/README.md)。

## 一、本地直接运行（无 Docker）

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r app\ai\requirements.txt
# 将 AI_LLM_API_KEY=sk-你的密钥 写入 backend\.env（推荐，启动时自动读取），或在当前终端设置：
$env:AI_LLM_API_KEY = "sk-你的密钥"
$env:PYTHONPATH = "."
python -m uvicorn app.ai.standalone:app --host 0.0.0.0 --port 8000
```

检查：

```powershell
curl http://127.0.0.1:8000/api/ai/health
# {"status":"ok","llmConfigured":true,...}
```

Swagger 文档：<http://127.0.0.1:8000/docs>

> 国内网络装依赖较慢时，可加 `-i https://pypi.tuna.tsinghua.edu.cn/simple`。

## 二、Docker Compose 一键启动

在 `backend/deploy` 目录下执行：

```powershell
copy .env.example .env
# 编辑 .env，至少填写 AI_LLM_API_KEY（以及需要时的 AI_LLM_API_BASE / AI_LLM_MODEL）
docker compose up -d --build
docker compose ps
docker compose logs -f ai-service
```

- 访问地址：<http://127.0.0.1:8000>（可用 `.env` 中的 `AI_PORT` 修改宿主机端口）。
- 健康检查：容器内置 `HEALTHCHECK` 请求 `/api/ai/health`，`docker compose ps` 显示 `healthy`。
- 数据持久化：SQLite 数据库位于镜像内 `/data/ai.sqlite3`，挂载在命名卷 `ai-data` 上，重建容器不丢数据。
- 停止：`docker compose down`（数据卷保留）；如需连同数据一起删除：`docker compose down -v`（**会删除全部闪卡与文档数据，慎用**）。

### 单独使用 Dockerfile

```powershell
cd backend
docker build -f deploy/Dockerfile -t smart-flashcard-ai:latest --build-arg PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple .
docker run -d --name smart-flashcard-ai -p 8000:8000 \
  -e AI_LLM_API_KEY=sk-你的密钥 \
  -v smart-flashcard-ai-data:/data \
  smart-flashcard-ai:latest
```

## 三、与前端 / 主后端联调

1. 开发 C 独立演示服务只提供 AI 相关接口（`/api/generation/*`、`/api/documents/*`、`/api/review/*`、`/api/stats/dashboard`），默认跨域允许 `http://localhost:5173` 与 `http://127.0.0.1:5173`，与前端 Vite 开发地址一致。
2. 前端开发期可用混合模式联调：`VITE_USE_MOCK=true`、`VITE_USE_MOCK_AI=false`、`VITE_API_BASE_URL=http://127.0.0.1:8000`（只让 AI 四个模块走本服务）；或 `VITE_USE_MOCK=false` 全部走真实后端。路由与字段契约见 [../app/ai/README.md](../app/ai/README.md) 第四节。
3. 正式整合时，由开发 B 的主后端 `app.include_router(app.ai.api.router)` 并设置 `app.state.ai_service`（见模块 README 第六节），认证与知识集归属由主后端统一处理。

## 四、生产环境注意事项

- **单进程运行**：生成任务依赖进程内线程池与数据库记录，uvicorn 必须 `--workers 1`；不要在同一数据库上同时启动多个实例。需要水平扩展时应改用 Redis/Celery 等外部任务队列。
- **数据库**：默认 SQLite（零依赖、适合课程演示与单实例）。可切换 MySQL：设置 `AI_DATABASE_URL=mysql+pymysql://user:password@host:3306/dbname?charset=utf8mb4`（`pymysql` 已在依赖中）。正式上线建议关闭 `AI_AUTO_CREATE_TABLES` 并纳入统一的数据库迁移。
- **密钥**：只通过环境变量 / `.env` 注入，`.env` 已在仓库中排除（仅提交 `.env.example`）。
- **鉴权**：本模块路由默认不带登录校验，对外暴露前应放在网关或主后端鉴权之后。
- **备份**：SQLite 数据在 Docker 卷 `ai-data` 中，可执行 `docker run --rm -v <项目>_ai-data:/data -v ${PWD}:/backup alpine tar czf /backup/ai-data.tar.gz -C /data .` 备份，或用任何能挂载该卷的方式复制 `ai.sqlite3`。
- **升级**：更新代码后 `docker compose up -d --build`；数据卷保留。变更表结构前先备份。
- **日志**：`docker compose logs -f ai-service`；业务异常与任务失败原因同时记录在任务的 `error` 字段中，可在前端任务详情查看。
- **资源配置**：模块本身很轻（无模型权重），瓶颈在大模型网络调用；`AI_TASK_MAX_WORKERS` 决定并发生成批次数，过高可能触发大模型服务限流。
