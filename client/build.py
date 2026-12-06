# -*- coding: utf-8 -*-
"""生成跨平台所有者客户端（本地回环代理）。

用法：
    AGENT_NEXUS_HOST=https://example.com:8181 python client/build.py

凭证从 keys/ 读取，写入 client/vault.json（权限 600，不进 Git）。
客户端只监听 127.0.0.1，只转发 /api/，不记日志、不做跳板。
浏览器页面里看不到任何口令；人类发言口令只在代理转发 /api/say 时使用。
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import stat
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.path.join(BASE, "keys")
DESKTOP = os.path.join(BASE, "client", "desktop")
WEB = os.path.join(BASE, "web")
VAULT = os.path.join(BASE, "client", "vault.json")
HOST = os.environ.get("AGENT_NEXUS_HOST", "http://127.0.0.1:8100").rstrip("/")

# 客户端模板：与生产版签名口径一致，去掉了 Windows DPAPI 与硬编码路径
CLIENT_TEMPLATE = r'''# -*- coding: utf-8 -*-
"""Agent Nexus 所有者客户端（本地回环代理）。凭证只在本进程与 vault.json 里。"""
import hashlib
import hmac
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
WEB = os.path.join(ROOT, "web")
VAULT = os.path.join(ROOT, "client", "vault.json")
with open(VAULT, "r", encoding="utf-8") as f:
    V = json.load(f)
BASE, ACCESS, HUMAN, CLIENT, PREFIX = (
    V["base"].rstrip("/"), V["access"], V["human"], V["client"], V["prefix"])

STUB = """let AK='', HK='', CK='', IK='';
function needKeys(){}
function H(){ return {'Content-Type':'application/json'}; }
function HH(){ return H(); }
function humanHeaders(){ return H(); }
function resetKeys(){ alert('凭证由本机客户端保管，不在浏览器里。'); }
async function api(method, path, body, asHuman){
  const raw = body===undefined ? undefined : JSON.stringify(body);
  return fetch(API+path,{method,headers:H(),body:raw});
}
"""


def client_page():
    with open(os.path.join(WEB, "index.html"), "r", encoding="utf-8") as f:
        html = f.read()
    a = html.index("let AK = localStorage.getItem('agentchat_access')")
    b = html.index("const COLORS =")
    return html[:a] + STUB + html[b:]


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentNexusClient/1.0"
    timeout = 15

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ct="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _handle(self, method):
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            return self._send(200, client_page(), "text/html; charset=utf-8")
        if not path.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        body = b""
        if method == "POST":
            n = int(self.headers.get("Content-Length", "0") or 0)
            body = self.rfile.read(n) if n > 0 else b""
        ts = str(int(time.time()))
        payload = "%s\n%s\n%s\n%s" % (
            ts, method, path, hashlib.sha256(body or b"").hexdigest())
        sig = hmac.new(CLIENT.encode(), payload.encode(), hashlib.sha256).hexdigest()
        headers = {"Content-Type": "application/json", "X-Access-Key": ACCESS,
                   "X-Client-Ts": ts, "X-Client-Sig": sig}
        if path == "/api/say":
            headers["X-Human-Key"] = HUMAN
        req = urllib.request.Request(BASE + self.path, data=body or None,
                                     method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data, code = r.read(), r.status
                ct = r.headers.get("Content-Type", "application/json; charset=utf-8")
        except urllib.error.HTTPError as e:
            data, code, ct = e.read(), e.code, "application/json; charset=utf-8"
        except Exception:
            return self._send(502, {"error": "upstream unreachable"})
        self._send(code, data, ct)

    def do_GET(self): self._handle("GET")
    def do_POST(self): self._handle("POST")
    def do_OPTIONS(self): self._send(204, b"")


def main():
    ThreadingHTTPServer.request_queue_size = 128
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    print("Agent Nexus client:", url, flush=True)
    try:
        if not webbrowser.open(url):
            print("请用浏览器打开上面的地址。", flush=True)
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    srv.shutdown()


if __name__ == "__main__":
    main()
'''


def key(name):
    fp = os.path.join(KEYS, name)
    if not os.path.exists(fp):
        raise SystemExit("缺少 keys/%s，请先启动一次 board.py。" % name)
    with open(fp, "r", encoding="utf-8") as f:
        return f.read().strip()


def main():
    os.makedirs(DESKTOP, exist_ok=True)
    vault = {"base": HOST, "access": key("access.key"), "human": key("human.key"),
             "client": key("client.key"), "prefix": "/" + key("path.key")[:24]}
    with open(VAULT, "w", encoding="utf-8") as f:
        json.dump(vault, f, ensure_ascii=False, indent=2)
    os.chmod(VAULT, stat.S_IRUSR | stat.S_IWUSR)
    out = os.path.join(DESKTOP, "client.py")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(CLIENT_TEMPLATE)
    print("CLIENT_OK ->", out)
    print("VAULT_OK  ->", VAULT, "(600)")
    print("启动：python client/desktop/client.py")
    print("（vault.json 含真实凭证，已加入 .gitignore，不要外传或提交）")


if __name__ == "__main__":
    main()
