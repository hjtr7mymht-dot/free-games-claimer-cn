# Epic 每周免费游戏自动领取 · 中国大陆网络版

基于 [P-Adamiec/Free-Games-Claimer-Remaster](https://github.com/P-Adamiec/Free-Games-Claimer-Remaster) v1.18 的完整修改版：上游源码、Docker 部署文件、**中国大陆网络下 Cloudflare Turnstile 适配补丁**都合在这一个仓库里，clone 下来就能跑。

上游功能：自动领取 Epic / Steam / Prime Gaming / GOG / Ubisoft 等平台的限时免费游戏，反检测 Chromium 浏览器 + 内置调度器 + 网页 VNC。

## 为什么要改

从中国大陆家宽 IP 访问 `store.epicgames.com`，**每个商品页都会先撞 Cloudflare Turnstile**。浏览器能过，但页面要 20~45 秒才把右侧的 `Get` 按钮渲染出来。

上游 v1.18 的 `_page_state()` 只等 15 秒就判定页面没有按钮：

```
Page state for flotsam-266287: button='' flow=unknown
WARNING  No purchase/claim button found for 'Flotsam'.
```

结果：6 个免费游戏全部失败，领取数 0。

本仓库相对上游的改动（`patches/epic-cn-cloudflare.patch`，**已应用到 `src/stores/epic.py`**）：

1. `_page_state` 等待从 15 秒放宽到 45 秒，并在第 5、15 秒检查是否出现 Cloudflare 挑战，出现就等它通过后再继续读。
2. `_open_game_page` 打开页面后的等待从 4 秒改到 7 秒。
3. 区服不可用判断从只看 `<h1>` 改成看整页可见文本，`This content is currently unavailable in your platform or region.` 这类页面会正确归为 `skipped:region`，不再每周重试。

补丁通过 `docker-compose.yml` 把仓库里的 `./src/stores` 挂进容器生效，不需要重新构建镜像。

## 快速开始

需要 Docker（Docker Desktop / colima / podman 都行）。

```bash
git clone https://github.com/hjtr7mymht-dot/epic-claimer-cn.git
cd epic-claimer-cn
bash scripts/setup.sh
```

脚本会：检查 Docker → 确认补丁在 `src/` 里 → 生成 `.env` → 拉镜像（国内默认走 `ghcr.nju.edu.cn` 南大源再 tag 回 ghcr.io）→ 起容器。

也可以手动来：

```bash
cp .env.example .env
docker compose up -d --no-build
```

### 首次登录

浏览器打开 <http://localhost:7080/?autoconnect=true>，在容器里的 Chromium 中正常登录 Epic。登录态保存在 `fgc_data` 卷里，之后不用再登。

默认不填账号密码——凭据不会明文落到 `.env`。想完全无人值守可以自己填 `EG_EMAIL` / `EG_PASSWORD`。

## 实测

2026-11-07，中国大陆家宽，`STORES=epic`，一轮跑完：

```
✓ Claimed 'Flotsam' successfully!
✓ Claimed 'GMH - Good Morning Human' successfully!
✓ Claimed 'Highway Driving' successfully!
✓ Claimed 'Dark Mystery' successfully!
✓ Claimed 'Horse Racing' successfully!
✓ Claimed 'Epic World - Hunt For Quest' successfully!
✓ Claimed 'Quiztopia : The Ultimate Trivia' successfully!
✓ Claimed 'Idle Champions of the Forgotten Realms (Android)' successfully!
✓ Claimed 'Idle Champions of the Forgotten Realms (iOS)' successfully!
'Chants of Sennaar (Android)' is not available in your region on Epic, skipping.
```

一轮 9 款进库。补丁前同一环境是 0 领取。

## 配置

全部在 `.env`，常用几项：

```
STORES=epic            # 只跑 Epic；可加 steam,prime,gog,ubisoft,microsoft...
SCHEDULER_HOURS=12     # 每 12 小时一轮；要固定时间就用 SCHEDULER_FIXED_TIMES=23:30 + SCHEDULER_HOURS=0
TZ=Asia/Shanghai
NOVNC_PORT=7080        # 网页 VNC 端口
VNC_LOGIN_TIMEOUT=1200 # 等你手动登录/过验证码的秒数
```

完整的变量列表（通知、OTP、各平台账号等）见 [README.upstream.md](README.upstream.md)。

## 常见问题

**noVNC 打开是黑屏** — 一轮跑完浏览器会自己关掉，正常。等下一轮或 `docker restart fgc-remaster` 立刻跑一轮。

**日志里出现 `behind a Cloudflare / captcha human-check`** — 机器人会在 VNC 里等你点一下复选框，`VNC_LOGIN_TIMEOUT` 内有效，过了它自己继续领。

**每轮开头卡好几分钟** — 容器访问 `gamerpower.com` 常超时，它在逐个尝试额外 giveaway。只影响额外发现，不影响 Epic 本体。

**手机版领不到** — Epic 手机 SKU（Android/iOS 分开）在中国区大量是「currently unavailable in your platform or region」，属正常，跳过即可。

**改了 `.env` 不生效** — `docker compose up -d --force-recreate` 重建容器。

**别删 `fgc_data` 卷** — 登录态和浏览器 profile 在里面，新 profile 更容易被 Cloudflare 盯上。

## 目录结构

```
src/        上游源码（已含补丁）
patches/    补丁原件（供参考 / 重新应用）
scripts/    setup.sh 一键部署
docker-compose.yml
.env.example
README.upstream.md   上游原始说明
NOTICE.md            来源与版权
```

## 原理

Epic 对「领取免费游戏」强制了人机校验，早期只调 GraphQL 接口的方案（如 epicgames-freebies-claimer）已经失效。现在必须在真浏览器里点 `Get` → `Add to library` 走结账流程。

上游用 nodriver 驱动打了反检测补丁的 Chromium，所以能做的不是绕过校验，而是**等对时间、认对页面**。

## 许可

AGPL-3.0，与上游一致。本仓库包含上游完整源码并做了修改，修改点见上；版权与来源见 [NOTICE.md](NOTICE.md) 和 `LICENSE`。
