#!/usr/bin/env bash
# 合并前一键自检：安装依赖 + 单元测试 + 生产构建
set -e
npm ci
npm run test
npm run build
