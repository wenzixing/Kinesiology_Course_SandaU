#!/bin/bash
# ============================================================
# 知识图谱自动同步脚本
# 部署到云服务器后，通过 cron 定时运行
#
# 用法：
#   ./sync.sh           # 拉取并提交本地修改
#   ./sync.sh --push    # 只提交并推送（不拉取）
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_DIR="${REPO_DIR:-$SCRIPT_DIR}"
cd "$REPO_DIR" || exit 1

# 配置 git 用户（首次运行需要）
git config user.email "kg@auto-sync.local" 2>/dev/null
git config user.name "Knowledge Graph Sync" 2>/dev/null

if [ "$1" != "--push" ]; then
    echo "📥 拉取远程更新..."
    git pull origin main --rebase 2>&1
fi

# 检查是否有本地修改
if git diff --quiet && git diff --cached --quiet; then
    echo "✅ 无本地修改"
else
    echo "📤 检测到本地修改，提交并推送..."
    git add -A
    git commit -m "Auto-sync: $(date '+%Y-%m-%d %H:%M:%S')" 2>&1
    git push origin main 2>&1
    echo "✅ 已推送"
fi
