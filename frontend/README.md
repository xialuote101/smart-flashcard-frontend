# 前端子项目（开发 A）

本目录是《基于大模型与间隔重复的智能闪卡学习系统》的前端工程，由**开发 A（前端主力）**负责。包含登录注册、知识集与闪卡管理、三大 AI 制卡入口与生成任务、每日复习（翻卡与四档自评）、测验模式、ECharts 统计看板、分享与导出。项目总说明、小组分工与协作规范见仓库根目录的 `README.md` 和 `CONTRIBUTING.md`。

## 技术栈
Vue 3.5 + Vite 8 + Vue Router 5 + Pinia 4（状态管理）+ Element Plus 2.14 + ECharts 6（按需引入）+ Vitest 5（单元测试）。

## 本地运行
```bash
npm install
cp .env.example .env          # Windows PowerShell：Copy-Item .env.example .env
npm run dev                   # 默认打开 http://127.0.0.1:5173
npm run test                  # 单元测试
npm run build                 # 生产构建
bash scripts/verify.sh        # 合并前一键自检
```

默认 `VITE_USE_MOCK=true`，页面使用本地模拟数据，可独立演示；后端就绪后改为 `false` 并配置 `VITE_API_BASE_URL`。演示账号 `demo` / `123456`。

## 接口对齐
- `src/api/contract.js`：按设计文档整理的前端侧接口草案，需与开发 B 的正式接口文档核对后调整。
- `src/api/mock.js`：本地模拟数据与适配器，演示与联调前自测使用。
- `src/api/client.js`：统一请求封装、错误提示与 mock 切换；页面不直接拼接接口地址。

## 边界
- 前端不实现 SM-2（间隔重复算法），不保存大模型 API Key。
- 视觉规范：深蓝 `#16324F` + 香槟金 `#B89A6A`、圆角与胶囊按钮，全局样式在 `src/styles/theme.css`。
