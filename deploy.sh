#!/bin/bash
# ============================================================
# 运动学知识图谱 — 云服务器一键部署
# 在服务器上运行此脚本即可完成部署
#
# 前置条件：
#   1. 服务器已安装 Docker 和 Docker Compose
#   2. 已配置 SSH key 访问 GitHub 私有仓库
#
# 用法：
#   chmod +x deploy.sh
#   ./deploy.sh git@github.com:yourname/knowledge-graph.git
# ============================================================

set -e

REPO_URL="${1:-}"
PROJECT_DIR="/opt/knowledge-graph"

if [ -z "$REPO_URL" ]; then
    echo "用法: ./deploy.sh <your-git-repo-url>"
    echo "示例: ./deploy.sh git@github.com:yourname/knowledge-graph.git"
    exit 1
fi

echo "==============================================="
echo "  运动学知识图谱 — 服务器部署"
echo "==============================================="

# 1. 克隆或更新代码
if [ -d "$PROJECT_DIR" ]; then
    echo "📥 更新已有代码..."
    cd "$PROJECT_DIR"
    git pull origin main
else
    echo "📥 克隆仓库..."
    git clone "$REPO_URL" "$PROJECT_DIR"
    cd "$PROJECT_DIR"
fi

# 2. 给同步脚本添加执行权限
chmod +x sync.sh

# 3. 构建并启动 Docker
echo "🐳 构建 Docker 镜像..."
docker compose down 2>/dev/null || true
docker compose build
docker compose up -d

# 4. 设置 cron 自动同步（每5分钟）
echo "⏰ 设置自动同步定时任务..."
CRON_JOB="*/5 * * * * cd $PROJECT_DIR && bash sync.sh >> $PROJECT_DIR/sync.log 2>&1"
(crontab -l 2>/dev/null | grep -v "sync.sh" ; echo "$CRON_JOB") | crontab -

echo ""
echo "==============================================="
echo "  ✅ 部署完成！"
echo "  访问地址: http://$(curl -s ifconfig.me):8501"
echo "  数据目录: $PROJECT_DIR"
echo "  同步日志: $PROJECT_DIR/sync.log (每5分钟自动同步)"
echo "==============================================="
echo ""
echo "📋 后续操作:"
echo "  查看日志:    docker compose logs -f"
echo "  重启服务:    cd $PROJECT_DIR && docker compose restart"
echo "  停止服务:    cd $PROJECT_DIR && docker compose down"
echo "  手动同步:    cd $PROJECT_DIR && bash sync.sh"
