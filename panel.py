#!/usr/bin/env python3
"""免费游戏领取器 · 图形化控制面板（单文件，仅用 Python 标准库）

用法:
    python3 panel.py
然后浏览器打开 http://127.0.0.1:7070

能做的事:
  - 勾选要跑的平台（直接改 .env 的 STORES）
  - 看每个平台的登录状态（读容器里各家浏览器的 cookie）
  - 点「VNC 登录」直接跳到 noVNC 去登录
  - 保存后自动重启容器生效
"""
from __future__ import annotations

import html
import json
import os
import subprocess
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(BASE, ".env")
CONTAINER = "fgc-remaster"
HOST = "127.0.0.1"
PORT = int(os.environ.get("PANEL_PORT", "7070"))

# key, 名字, 说明, 是否需要登录
STORES = [
    ("steam", "Steam", "限免游戏 / DLC", True),
    ("epic", "Epic Games", "每周免费游戏（含手机版）", True),
    ("prime", "Prime Gaming", "Amazon Prime 会员权益", True),
    ("gog", "GOG", "限免游戏", True),
    ("microsoft", "Microsoft Store", "Xbox / 微软商店免费内容", True),
    ("ubisoft", "Ubisoft", "育碧限免（不用登录）", False),
    ("aliexpress", "AliExpress", "速卖通金币签到", True),
    ("legacy", "Legacy Games", "限免激活码", True),
    ("fab", "Fab", "虚幻引擎素材（用 Epic 登录）", True),
    ("unity", "Unity Asset Store", "每周限免素材", True),
    ("nintendo", "My Nintendo", "任天堂点数 / 奖励", True),
    ("fanatical", "Fanatical", "限免 & Steam key", True),
    ("indiegala", "IndieGala", "限免礼包", True),
    ("alienware", "Alienware Arena", "限免 key", True),
    ("msrewards", "Microsoft Rewards", "Bing 积分（要美区）", True),
    ("itchio", "itch.io", "国内被墙，基本用不了", True),
]

# 各家「已登录」的招牌 cookie
LOGIN_KEYS = {
    "steam": ["steamLoginSecure"],
    "epic": ["EPIC_SSO", "EPIC_BEARER_TOKEN"],
    "gog": ["galaxy-login-al", "gog-al"],
    "microsoft": ["ESTSAUTHPERSISTENT", "ESTSAUTH"],
    "msrewards": ["ESTSAUTHPERSISTENT", "ESTSAUTH"],
}

# 日志里的店铺名 → store key（日志里明说「Signed in as」或「Not signed in」时以日志为准）
LOG_LABEL = {
    "Steam": "steam", "Epic": "epic", "GOG": "gog", "Microsoft": "microsoft",
    "Prime": "prime", "Ubisoft": "ubisoft", "AliExpress": "aliexpress",
    "Microsoft Rewards": "msrewards", "Nintendo": "nintendo", "Fanatical": "fanatical",
    "IndieGala": "indiegala", "Alienware": "alienware", "Legacy": "legacy",
    "Unity": "unity", "Fab": "fab", "Itch.io": "itchio", "Itch": "itchio",
}


def log_states() -> dict:
    """从容器日志里读每个平台最近一次明确的登录结论。"""
    rc, out, err = run(["docker", "logs", "--tail", "4000", CONTAINER])
    states = {}
    import re
    for line in (out + "\n" + err).splitlines():
        m = re.search(r"\[([^\]]{1,24})\]\s+(.*)", line)
        if not m:
            continue
        label, rest = m.group(1).strip(), m.group(2)
        key = LOG_LABEL.get(label)
        if not key:
            lw = label.lower()
            for lbl, k in LOG_LABEL.items():
                if lbl.lower() == lw:
                    key = k
                    break
        if not key:
            continue
        if "Signed in as" in rest:
            states[key] = "on"
        elif "Not signed in" in rest or "no account first name" in rest:
            states[key] = "off"
    return states

_CK_SCRIPT = r"""
import sqlite3, shutil, os, json
base = "/fgc/data/browser"
out = {}
if os.path.isdir(base):
    for s in os.listdir(base):
        p = os.path.join(base, s, "Default", "Cookies")
        if not os.path.exists(p):
            continue
        t = "/tmp/_panel_ck_%s.db" % s
        try:
            shutil.copy(p, t)
            c = sqlite3.connect(t)
            out[s] = [r[0] for r in c.execute("select distinct name from cookies")]
        except Exception:
            pass
print(json.dumps(out))
"""


def read_env() -> dict:
    env = {}
    if os.path.exists(ENV_FILE):
        for line in open(ENV_FILE, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip()
    return env


def selected_stores(env: dict) -> list[str]:
    raw = env.get("STORES", "")
    return [s.strip() for s in raw.split(",") if s.strip()]


def write_stores(stores: list[str]) -> None:
    """改写 .env 的 STORES 行（没有就追加）。"""
    lines = open(ENV_FILE, encoding="utf-8").read().splitlines() if os.path.exists(ENV_FILE) else []
    out, done = [], False
    for line in lines:
        if line.startswith("STORES="):
            out.append("STORES=" + ",".join(stores))
            done = True
        else:
            out.append(line)
    if not done:
        out.append("STORES=" + ",".join(stores))
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def run(cmd: list[str], timeout: int = 60) -> tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, cwd=BASE, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:  # noqa: BLE001
        return 1, "", str(e)


def container_status() -> str:
    rc, out, _ = run(["docker", "ps", "-a", "--filter", f"name={CONTAINER}", "--format", "{{.Status}}"])
    return out.strip().splitlines()[0] if rc == 0 and out.strip() else "未找到容器"


def cookie_names() -> dict:
    rc, out, _ = run(["docker", "exec", CONTAINER, "python3", "-c", _CK_SCRIPT], timeout=30)
    if rc != 0 or not out.strip():
        return {}
    try:
        return json.loads(out.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        return {}


def login_state(key: str, need_login: bool, cookies: dict, logs: dict) -> tuple[str, str]:
    if not need_login:
        return "na", "无需登录"
    if key in logs:
        return ("on", "已登录") if logs[key] == "on" else ("off", "未登录")
    names = set(cookies.get(key, []))
    if not names:
        return "off", "未登录"
    if key in LOGIN_KEYS:
        return ("on", "已登录") if any(k in names for k in LOGIN_KEYS[key]) else ("off", "未登录")
    return "login", "有浏览记录"


CSS = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:#0f1117;color:#e6e8ee;font:15px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC","Segoe UI",sans-serif}
.wrap{max-width:980px;margin:0 auto;padding:36px 22px 72px}
h1{font-size:24px;margin:0 0 4px;letter-spacing:.5px}
.sub{color:#8b93a7;font-size:13px;margin-bottom:22px}
.bar{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:22px}
.pill{background:#191c26;border:1px solid #262b3a;border-radius:10px;padding:10px 14px;font-size:13px;color:#b8c0d4}
.pill b{color:#e6e8ee;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:12px}
.card{position:relative;display:flex;gap:12px;align-items:flex-start;background:#161923;border:1px solid #262b3a;border-radius:12px;padding:14px;cursor:pointer;transition:.15s}
.card:hover{border-color:#3b4a6b}
.card input{margin-top:4px;width:16px;height:16px;accent-color:#4f7cff}
.card.on{border-color:#4f7cff;background:#171d2f}
.name{font-weight:600}
.desc{font-size:12px;color:#8b93a7;margin-top:2px}
.tag{display:inline-block;font-size:11px;border-radius:6px;padding:1px 7px;margin-left:6px;vertical-align:1px}
.tag.on{background:#143a2a;color:#4ade80}
.tag.off{background:#3a2020;color:#f87171}
.tag.na{background:#262b3a;color:#9aa3b8}
.tag.login{background:#1c2f45;color:#60a5fa}
.vnc{margin-left:auto;font-size:12px;color:#7aa2ff;text-decoration:none;white-space:nowrap}
.vnc:hover{text-decoration:underline}
.actions{display:flex;gap:12px;align-items:center;margin-top:24px;flex-wrap:wrap}
button{background:#4f7cff;border:none;color:#fff;font-size:14px;font-weight:600;padding:11px 22px;border-radius:10px;cursor:pointer}
button:hover{background:#3f6bf0}
.msg{font-size:13px;padding:10px 14px;border-radius:8px;margin-bottom:18px}
.msg.ok{background:#143a2a;color:#4ade80}
.msg.err{background:#3a2020;color:#f87171}
.foot{margin-top:34px;color:#6b7386;font-size:12px}
code{background:#1c2030;padding:1px 6px;border-radius:5px;font-size:12px}
"""


def render(msg: str = "", err: bool = False) -> bytes:
    env = read_env()
    cur = selected_stores(env)
    cookies = cookie_names()
    logs = log_states()
    port = env.get("NOVNC_PORT", "7080")
    vnc = f"http://localhost:{port}/?autoconnect=true"

    cards = []
    for key, name, desc, need in STORES:
        st, txt = login_state(key, need, cookies, logs)
        checked = "checked" if key in cur else ""
        cls = "card on" if key in cur else "card"
        vnc_link = f'<a class="vnc" href="{vnc}" target="_blank" rel="noopener">VNC 登录 →</a>' if need else ""
        cards.append(
            f'<label class="{cls}"><input type="checkbox" name="store" value="{key}" {checked}>'
            f'<div><div class="name">{html.escape(name)}<span class="tag {st}">{txt}</span></div>'
            f'<div class="desc">{html.escape(desc)}</div></div>{vnc_link}</label>'
        )

    message = f'<div class="msg {"err" if err else "ok"}">{html.escape(msg)}</div>' if msg else ""
    status = container_status()
    body = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>免费游戏领取器 · 控制面板</title><style>{CSS}</style></head>
<body><div class="wrap">
<h1>免费游戏领取器</h1>
<div class="sub">勾选要跑的平台，保存后自动重启生效 · 每个平台第一次用要先点「VNC 登录」</div>
{message}
<div class="bar">
  <div class="pill">容器：<b>{html.escape(status)}</b></div>
  <div class="pill">已选：<b>{len(cur)}</b> 个平台</div>
  <div class="pill"><a href="{vnc}" target="_blank" rel="noopener" style="color:#7aa2ff">打开 VNC 画面</a></div>
</div>
<form method="post" action="/save" id="f">
<div class="grid">{''.join(cards)}</div>
<div class="actions"><button type="submit">保存并重启</button>
<span class="sub" style="margin:0">保存会写 <code>.env</code> 并重建容器（~10 秒）</span></div>
</form>
<div class="foot">面板只监听 127.0.0.1，仅本机可访问 · 登录态存在 docker 卷 <code>epic-claimer_fgc_data</code> 里，重启不会丢</div>
</div>
<script>
document.querySelectorAll('.card input').forEach(function(cb){{
  cb.addEventListener('change', function(){{ cb.closest('.card').classList.toggle('on', cb.checked); }});
}});
</script></body></html>"""
    return body.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, location: str):
        self.send_response(303)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            q = urllib.parse.parse_qs(parsed.query)
            self._send(200, render(q.get("msg", [""])[0], q.get("err", [""])[0] == "1"))
        else:
            self._send(404, b"not found")

    def do_POST(self):  # noqa: N802
        if urllib.parse.urlparse(self.path).path != "/save":
            self._send(404, b"not found")
            return
        n = int(self.headers.get("Content-Length") or 0)
        data = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8"))
        picked = data.get("store", [])
        valid = [k for k, *_ in STORES]
        picked = [s for s in valid if s in picked]  # 保持固定顺序去重
        if not picked:
            self._redirect("/?msg=" + urllib.parse.quote("至少要选一个平台") + "&err=1")
            return
        try:
            write_stores(picked)
            rc, out, err = run(["docker", "compose", "up", "-d", "--no-build", "--force-recreate"], timeout=180)
            if rc != 0:
                msg = "重启失败：" + (err or out)[-200:]
                self._redirect("/?msg=" + urllib.parse.quote(msg) + "&err=1")
                return
            msg = "已保存并重启，现在跑：" + ", ".join(picked)
            self._redirect("/?msg=" + urllib.parse.quote(msg))
        except Exception as e:  # noqa: BLE001
            self._redirect("/?msg=" + urllib.parse.quote("出错：" + str(e)[:150]) + "&err=1")


def main():
    if not os.path.exists(ENV_FILE):
        raise SystemExit(f"找不到 {ENV_FILE}，先在仓库目录里 cp .env.example .env")
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"控制面板: http://{HOST}:{PORT}  (Ctrl+C 退出)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
