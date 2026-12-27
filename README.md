# 智能闪卡学习系统 · 前端仓库（成员 A）

《基于大模型与间隔重复的智能闪卡学习系统》前端工程，对应 4 人团队分工中的**开发 A（前端主力）**。

- 远端仓库：https://github.com/xialuote101/smart-flashcard-frontend （私有，团队成员需加入协作者后克隆）
- 分支：`main`（稳定版）、`dev`（集成）

## 分工边界

- 本仓库负责：登录注册与个人信息、知识集与闪卡管理、三大 AI 制卡入口、统一生成任务状态、翻卡复习与四档自评、错题薄弱入口、ECharts 统计看板、分享与导出页面。
- 后端业务接口、文件上传与任务状态管理、管理员后台归开发 B；文档解析、大模型调用、SM-2（间隔重复算法）与部署归开发 C。
- 前端不实现 SM-2 算法，也不保存接口密钥（API Key 只放后端）。
- 管理员后台页面归属、仓库平台与分支细则待团队确认后补充。

## 技术栈

Vue 3.5 + Vite 8 + Vue Router 5 + Pinia 4 + Element Plus 2.14 + ECharts 6 + Vitest 5（单元测试）。

## 本地运行

```bash
npm install
cp .env.example .env     # Windows PowerShell 可用：Copy-Item .env.example .env
npm run dev              # 默认打开 http://127.0.0.1:5173
npm run test             # 运行单元测试
npm run build            # 生成 dist/
bash scripts/verify.sh   # 合并前一键自检（安装 + 测试 + 构建）
```

默认 `VITE_USE_MOCK=true`，页面使用本地模拟数据，可独立演示；后端就绪后改为 `false` 并配置 `VITE_API_BASE_URL`。

## 接口对齐约定

所有请求集中在 `src/api/`：

- `src/api/contract.js`：按设计文档实体定义的接口路径与字段约定，**需与开发 B 的正式接口文档逐项核对后调整**；此处不是已确认的线上接口。
- `src/api/mock.js`：本地模拟数据与适配器，演示与联调前自测使用。
- `src/api/client.js`：统一请求封装、错误提示与 mock 切换。

切换真实后端时只改 `src/api/client.js` 的适配层与环境变量，页面不直接拼接接口地址。

## 推送到 GitHub

GitHub 连接器（Copilot 应用）可读取账号信息，但应用权限不包含创建仓库，因此首次建库与推送需要个人访问令牌（PAT）：

1. 打开 <https://github.com/settings/tokens/new>（登录后「Settings → Developer settings → Personal access tokens → Tokens (classic)」）
2. Note 填 `flashcard-frontend`，Expiration 选 90 天，勾选 `repo` 权限，点击 `Generate token` 并复制（只显示一次）
3. 在本仓库目录执行：

```bash
# Windows PowerShell
$env:GITHUB_TOKEN = "粘贴你的Token"
python scripts/publish_to_github.py
```

脚本会自动检查／创建名为 `smart-flashcard-frontend` 的私有仓库，并推送 `main` 与 `dev` 两个分支。Token 仅通过环境变量传入，不会写入仓库或 `.git/config`。如需公开仓库，执行前设置 `$env:GITHUB_PRIVATE = "false"`。

## Git 协作规范（建议，团队确认后生效）

- 分支：`main`（可演示稳定版）、`dev`（集成分支）、`feature/a-<模块>`（个人功能分支）。
- 提交：按「一个页面或一项功能」小步提交，提交信息格式 `feat(模块): 具体动作`。
- 合并：开工前先拉取最新主干；仅提交前端目录，不改动 B/C 的文件；冲突先与对应成员核对。

## 视觉规范

深蓝主色 `#16324F`、香槟金点缀 `#B89A6A`、圆角与胶囊按钮；全局样式集中在 `src/styles/theme.css`。
