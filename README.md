# 多平台限免游戏自动领取 · 中国大陆版（Free Games Claimer CN）

基于 [P-Adamiec/Free-Games-Claimer-Remaster](https://github.com/P-Adamiec/Free-Games-Claimer-Remaster) **v1.20（dev 预发布）**的完整修改版：上游源码、Docker 部署文件、**中国大陆网络下的 Cloudflare 等待补丁**都合在这一个仓库里，clone 下来就能跑。

上游功能：自动领取 Epic / Steam / Prime Gaming / GOG / Ubisoft / Nintendo 等平台的限时免费游戏，反检测 Chromium + 内置调度器 + 网页 VNC。

## 相对上游改了什么

补丁（`patches/epic-cn-cloudflare.patch`，**已应用到 `src/stores/epic.py`**）：

1. `_page_state(tries=15 → 45)`：中国 IP 下 Epic 商品页过完 Cloudflare 后渲染慢，原版等 15 秒就判「没有按钮」（日志里 `button='' flow=unknown` → `No purchase/claim button found`），放宽到 45 秒。
2. `_open_game_page` 里打开页面后 `sleep(4)` → `sleep(6)`，给页面渲染留时间。

> 上游 v1.19+ 本身已经会处理 Cloudflare 挑战（挑战会自己等过去，不再 15 秒判死），但「挑战过了之后页面还要渲染几秒」这点仍然需要补丁。补丁是照 **v1.20 源码**打的；换 `FGC_TAG=latest`（v1.18）时源码和补丁都要换成 v1.18 的版本。

部署文件（`docker-compose.yml` / `.env.example` / `scripts/setup.sh`）：

- 镜像默认 `FGC_TAG=dev`（v1.20d），`NOVNC_PORT` 两端一致（v1.19 起容器内也监听该端口）
- 卷名固定 `epic-claimer_fgc_data`，重建容器/换目录不丢登录态
- 日志 json-file 滚动（10m × 3）、healthcheck 带 180s start_period、不加 `init: true`（镜像 entrypoint 已经 exec tini）
- 默认调度每天固定两次 09:05 / 21:05（`SCHEDULER_FIXED_TIMES`，重启不漂移）；也可以改回 `SCHEDULER_HOURS=12` 间隔模式
- `scripts/pull-ghcr-via-mirror.py`：国内 ghcr 拉不动时，走支持 Range 的镜像分块下载再 `docker load`

## 快速开始

需要 Docker（Docker Desktop / colima / podman 都行）。

```bash
git clone https://github.com/hjtr7mymht-dot/free-games-claimer-cn.git
cd free-games-claimer-cn
bash scripts/setup.sh
```

脚本会：检查 Docker → 确认补丁在 `src/` 里 → 生成 `.env` → 拉镜像（国内默认走 `ghcr.nju.edu.cn` 南大源再 tag 回 ghcr.io）→ 起容器。

手动来：

```bash
cp .env.example .env
docker compose up -d --no-build
```

## 控制面板（图形化）

```bash
python3 panel.py
```

浏览器打开 <http://127.0.0.1:7070>：勾选要跑的平台、看每个平台的登录状态（读容器日志 + cookie）、点「VNC 登录」直接跳到 noVNC。点「保存并重启」会改写 `.env` 里的 `STORES` 并重建容器。顶部有下次自动领取的倒计时（按 `SCHEDULER_FIXED_TIMES` 算），下面是领取记录（读 `fgc.db`），可按 已领取 / 已在库 / 失败 / 跳过 筛选，点标题能跳商店页。面板只监听 127.0.0.1，仅本机可访问，用的是 Python 标准库不用装依赖。

### 首次登录

默认开启 15 个平台（`STORES=steam,epic,prime,gog,microsoft,ubisoft,aliexpress,legacy,fab,unity,nintendo,fanatical,indiegala,alienware,msrewards`）；itch.io 被墙（DNS 污染 + IP 不通）所以去掉了。

浏览器打开 <http://localhost:7080/?autoconnect=true>，在容器里的 Chromium 里挨个登录你要用的平台；登录态保存在 `fgc_data` 卷里，之后不用再登。没登录的平台会在 VNC 里等你 `VNC_LOGIN_TIMEOUT` 秒后跳过本轮，不会影响已登录的平台。想只跑某几个平台，把 `STORES` 改成对应列表（例如 `STORES=epic,steam,gog`）即可。

默认不填账号密码，凭据不会明文落到 `.env`。

## 实测

2026-11-07（v1.18 + 早期补丁），`STORES=epic`，一轮跑完领到 9 款：

```
Flotsam / GMH - Good Morning Human / Highway Driving / Dark Mystery /
Horse Racing / Epic World - Hunt For Quest / Quiztopia : The Ultimate Trivia /
Idle Champions of the Forgotten Realms (Android) / (iOS)
Chants of Sennaar (Android) → not available in your region on Epic, skipping
```

2026-11-18（v1.19d + 本仓库补丁）：Contractor: The Clean Up Part II 领取成功（Get → Add to library → 回查 in library）；强制重开页面验证 Knightica（PC / Android / iOS）和 Contractor 四个页面都正确读到 `flow=owned`。

2026-12-20（v1.20d + 本仓库补丁）：容器 healthy，登录态沿用，正常跑完一轮。

补丁前同一环境是 0 领取。

## 配置

全部在 `.env`，见 [.env.example](.env.example)。常用：

```
FGC_TAG=dev            # dev = v1.20d 预发布；latest = 上游稳定版 v1.18
STORES=steam,epic,prime,gog,microsoft,ubisoft,aliexpress,legacy,fab,unity,nintendo,fanatical,indiegala,alienware,msrewards   # 全部平台；删掉不用的即可
SCHEDULER_HOURS=0
SCHEDULER_FIXED_TIMES=09:05,21:05
TZ=Asia/Shanghai
NOVNC_PORT=7080
VNC_LOGIN_TIMEOUT=1200
```

完整的变量列表（通知、OTP、各平台账号等）见 [README.upstream.md](README.upstream.md)。

## 常见问题

**noVNC 打开是黑屏** — 一轮跑完浏览器会自己关掉，正常。等下一轮或 `docker restart fgc-remaster` 立刻跑一轮。

**日志出现 `behind a Cloudflare / captcha human-check`** — 机器人会在 VNC 里等你点一下，`VNC_LOGIN_TIMEOUT` 内有效，过了它自己继续领。

**每轮开头卡几分钟** — 容器访问 `gamerpower.com` 常超时，它在逐个尝试额外 giveaway。只影响额外发现，不影响 Epic 本体。

**手机版领不到** — Epic 手机 SKU 在中国区大量是「currently unavailable in your platform or region」，正常，跳过。

**改了 `.env` 不生效** — `docker compose up -d --force-recreate`。

**Steam 登录页打不开 / 点登录没反应** — 多半是 DNS：校园网/路由器 DNS 会把 `store.steampowered.com` 解析到一个连不上的 IP（实测 2.22.114.151 超时，换 223.5.5.5 查到的 23.15.142.182 是通的）。compose 里已经给容器固定了 `dns: 223.5.5.5 / 119.29.29.29`，不用改主机 DNS。验证：`docker exec fgc-remaster curl -s -o /dev/null -w '%{http_code}\n' https://store.steampowered.com/` 返回 200 就对了。

**别删 `fgc_data` 卷** — 登录态和浏览器 profile 在里面，新 profile 更容易被 Cloudflare 盯上。

**dev 镜像拉不动** — 直连 `docker pull ghcr.io/p-adamiec/free-games-claimer-remaster:dev` 放它自己跑，实测 5 分钟左右能下完（2026-12-20）。实在卡死再用 `scripts/pull-ghcr-via-mirror.py`：走 `ghcr.dockerproxy.net`，镜像支持 Range 就分块、不支持就整包下载，最后打成 tar 再 `docker load`。

## 目录结构

```
src/        上游源码 v1.20（已含补丁）
patches/    补丁原件（供重新应用 / 查看差异）
scripts/    setup.sh 一键部署、pull-ghcr-via-mirror.py 镜像下载工具
docker-compose.yml
.env.example
README.upstream.md   上游原始说明
NOTICE.md            来源与版权
```

## 原理

Epic 对「领取免费游戏」强制了人机校验，早期只调 GraphQL 接口的方案已经失效，现在必须在真浏览器里点 `Get` → `Add to library` 走结账流程。上游用 nodriver 驱动反检测 Chromium；本仓库做的不是绕过校验，而是**等对时间**。

## 许可

AGPL-3.0，与上游一致。本仓库包含上游完整源码并做了修改，修改点见上；版权与来源见 [NOTICE.md](NOTICE.md) 和 `LICENSE`。

---

作者：[Myth Zx](https://hjtr7mymht-dot.github.io/) · 项目地址：https://github.com/hjtr7mymht-dot/free-games-claimer-cn
