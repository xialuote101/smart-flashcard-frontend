#!/usr/bin/env python3
"""创建 GitHub 远程仓库并推送当前本地仓库的 main / dev 分支。

用法（不要将 Token 写入文件或提交到仓库）：
    Windows PowerShell: $env:GITHUB_TOKEN = "你的Token"; python scripts/publish_to_github.py
    Git Bash:           GITHUB_TOKEN="你的Token" python scripts/publish_to_github.py

可选环境变量：
    GITHUB_REPO     仓库名，默认 smart-flashcard-frontend
    GITHUB_PRIVATE  false（默认，公开）/ true（私有）
"""

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO_NAME = os.environ.get("GITHUB_REPO", "smart-flashcard-frontend")
PRIVATE = os.environ.get("GITHUB_PRIVATE", "false").lower() == "true"
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def api(method, path, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {TOKEN}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "flashcard-frontend-publisher",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"{method} {path} 失败：HTTP {exc.code} - {detail[:400]}") from exc


def run_git(args, extraheader=None):
    cmd = ["git"]
    if extraheader:
        cmd += ["-c", f"http.extraheader={extraheader}"]
    cmd += args
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败：\n{result.stdout}{result.stderr}")
    return result.stdout.strip()


def main():
    if not TOKEN:
        print("缺少 GITHUB_TOKEN 环境变量，请参考 README 的「推送到 GitHub」一节设置。")
        return 1

    _, user = api("GET", "/user")
    owner = user["login"]
    full = f"{owner}/{REPO_NAME}"
    print(f"GitHub 账号：{owner}")

    try:
        _, repo = api("GET", f"/repos/{owner}/{REPO_NAME}")
        print(f"仓库已存在：{repo['html_url']}")
    except RuntimeError as exc:
        if "HTTP 404" not in str(exc):
            raise
        _, repo = api("POST", "/user/repos", {
            "name": REPO_NAME,
            "description": "《基于大模型与间隔重复的智能闪卡学习系统》小组项目：文本粘贴/文档整书/关键词检索三种AI制卡入口，SM-2间隔重复复习，统计看板与分享导出（4人团队协同开发）",
            "private": PRIVATE,
            "auto_init": False,
        })
        print(f"已创建{'私有' if PRIVATE else '公开'}仓库：{repo['html_url']}")

    token_b64 = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    header = f"AUTHORIZATION: basic {token_b64}"
    remote = f"https://github.com/{owner}/{REPO_NAME}.git"

    for branch in ("main", "dev"):
        print(f"推送分支 {branch} ...")
        out = run_git(["push", remote, f"refs/heads/{branch}:refs/heads/{branch}"], header)
        if out:
            print(out)

    _, branches = api("GET", f"/repos/{owner}/{REPO_NAME}/branches")
    print("远端分支：", ", ".join(b["name"] for b in branches))
    print("完成：", repo["html_url"])
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("错误：", exc)
        sys.exit(1)
