# 来源与版权

本仓库是 **Free Games Claimer Remaster 的修改版**（衍生作品），包含上游完整源码（`src/`、`main.py`、`tests/`、`Dockerfile` 等），并在其上做了中国大陆网络适配。

上游：

- 项目：Free Games Claimer Remaster
- 作者：Paweł Adamiec (P-Adamiec)
- 地址：https://github.com/P-Adamiec/Free-Games-Claimer-Remaster
- 基线版本：v1.20（dev 预发布，2026-12-15）
- 许可：GNU Affero General Public License v3.0
- 上游原始说明保留在 `README.upstream.md`

上游自身受 vogler/free-games-claimer 启发：

- https://github.com/vogler/free-games-claimer
- 许可：AGPL-3.0

## 本仓库的修改

1. `src/stores/epic.py`
   - `_page_state` 等待 15 秒 → 45 秒（中国 IP 下页面过完 Cloudflare 后渲染慢）
   - `_open_game_page` 打开页面后等待 4 秒 → 6 秒
   - 改动原件见 `patches/epic-cn-cloudflare.patch`
2. `docker-compose.yml`：卷名固定、日志滚动、healthcheck 带 start_period、noVNC 端口两端一致、项目名固定
3. `.env.example`：`FGC_TAG=dev`、只跑 Epic、固定时间调度、时区、VNC 端口、PUID/PGID 提示
4. 新增 `scripts/setup.sh`（国内镜像源、补丁检查、一键启动）与 `scripts/pull-ghcr-via-mirror.py`（分块拉 dev 镜像）
5. 新增中文 `README.md`、本 `NOTICE.md`，上游 README 改名 `README.upstream.md`
6. 移除了上游 `.github/` 目录（CI 工作流、issue 模板）

依据 AGPL-3.0，本修改版同样以 AGPL-3.0 发布（见 `LICENSE`），完整对应源码随本仓库提供。
