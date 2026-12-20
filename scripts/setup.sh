#!/usr/bin/env bash
# 一键部署：仓库已内置上游源码（v1.19）+ 中国网络补丁，直接拉镜像起容器
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> 1/4 检查 Docker daemon"
docker info --format '{{.ServerVersion}}' >/dev/null 2>&1 \
  || { echo "Docker 没运行，先启动 Docker Desktop（或 colima start）"; exit 1; }

echo "==> 2/4 检查补丁"
if ! grep -q "tries: int = 45" src/stores/epic.py 2>/dev/null; then
  echo "    src/ 缺少补丁，尝试应用 patches/epic-cn-cloudflare.patch"
  patch -p1 < patches/epic-cn-cloudflare.patch
fi
echo "    Cloudflare 等待补丁 OK"

echo "==> 3/4 准备 .env"
if [ -f .env ]; then
  echo "    .env 已存在，保持不动"
else
  cp .env.example .env
  echo "    已从 .env.example 生成"
fi

TAG="$(grep -E '^FGC_TAG=' .env | cut -d= -f2 | tr -d '[:space:]')"
TAG="${TAG:-latest}"
IMAGE="ghcr.io/p-adamiec/free-games-claimer-remaster:${TAG}"
MIRROR_IMAGE="ghcr.nju.edu.cn/p-adamiec/free-games-claimer-remaster:${TAG}"

echo "==> 4/4 拉镜像并启动（tag: ${TAG}）"
if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  if docker pull "$MIRROR_IMAGE"; then
    docker tag "$MIRROR_IMAGE" "$IMAGE"
  else
    echo "    镜像源不可用，直连 ghcr.io 拉取（可能很慢）"
    docker pull "$IMAGE"
  fi
fi
docker compose up -d --no-build
docker ps --filter name=fgc-remaster --format '    {{.Names}}  {{.Status}}  {{.Ports}}'

PORT="$(grep -E '^NOVNC_PORT=' .env | cut -d= -f2 | tr -d '[:space:]')"
echo
echo "下一步：浏览器打开 http://localhost:${PORT:-7080}/?autoconnect=true 登录 Epic"
echo "看日志：docker logs -f fgc-remaster"
