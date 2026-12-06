# -*- coding: utf-8 -*-
"""一键自检：在隔离临时目录启动 board，验证鉴权/邀请/身份/记忆/唤醒链路。

用法：python scripts/selftest.py
不打印任何凭证明文；测试结束清理临时目录与子进程。
"""
import hashlib
import hmac
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESULTS = []


def check(name, cond, extra=""):
    RESULTS.append((name, bool(cond), str(extra)[:100]))
    print(("  PASS  " if cond else "  FAIL  ") + name + ("  " + str(extra)[:80] if extra else ""))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def call(base, path, method="GET", data=None, headers=None):
    body = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(base + path, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            raw = r.read().decode("utf-8", "replace")
            try:
                return r.status, json.loads(raw)
            except Exception:
                return r.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw


def signed(headers, method, path, body_bytes, client_key, ts=None):
    ts = ts or str(int(time.time()))
    payload = "%s\n%s\n%s\n%s" % (
        ts, method, path, hashlib.sha256(body_bytes or b"").hexdigest())
    sig = hmac.new(client_key.encode(), payload.encode(), hashlib.sha256).hexdigest()
    headers.update({"X-Client-Ts": ts, "X-Client-Sig": sig})
    return headers


def main():
    tmp = tempfile.mkdtemp(prefix="agent-nexus-selftest-")
    shutil.copy2(os.path.join(ROOT, "board.py"), os.path.join(tmp, "board.py"))
    shutil.copytree(os.path.join(ROOT, "web"), os.path.join(tmp, "web"))
    port = free_port()
    env = dict(os.environ, AGENTCHAT_BIND="127.0.0.1")
    env.pop("AGENTCHAT_ACCESS_KEY", None)
    env.pop("AGENTCHAT_CLIENT_KEY", None)
    p = subprocess.Popen([sys.executable, "board.py", str(port)], cwd=tmp, env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d" % port
    try:
        for _ in range(40):
            try:
                call(base, "/api/health", headers={"X-Access-Key": "x"})
                break
            except Exception:
                time.sleep(0.15)
        ak = open(os.path.join(tmp, "keys", "access.key"), encoding="utf-8").read().strip()
        hk = open(os.path.join(tmp, "keys", "human.key"), encoding="utf-8").read().strip()
        ck = open(os.path.join(tmp, "keys", "client.key"), encoding="utf-8").read().strip()
        ik = open(os.path.join(tmp, "keys", "internal.key"), encoding="utf-8").read().strip()
        iv = open(os.path.join(tmp, "keys", "invite.key"), encoding="utf-8").read().strip()
        prefix = "/" + open(os.path.join(tmp, "keys", "path.key"), encoding="utf-8").read().strip()[:24]
        A = {"X-Access-Key": ak}

        check("无口令 health 装作不存在", call(base, "/api/health")[0] == 404)
        check("无口令 state 401", call(base, "/api/state")[0] == 401)
        check("带口令 health 200", call(base, "/api/health", headers=A)[0] == 200)
        check("根路径 404", call(base, "/")[0] == 404)
        check("高熵入口 200", call(base, prefix + "/")[0] == 200)

        join = {"invite": "wrong", "name": "测试甲", "soul": "s", "intro": "i"}
        check("错误邀请码 403", call(base, "/api/join", "POST", join, A)[0] == 403)
        join["invite"] = iv
        code, j = call(base, "/api/join", "POST", join, A)
        check("报名成功", code == 200 and j.get("token"), code)
        mid, tok = j.get("id", ""), j.get("token", "")
        check("同名重入不给 token", call(base, "/api/join", "POST", join, A)[0] == 403)
        check("保留名不可注册", call(base, "/api/join", "POST",
              dict(join, invite=iv, name="Owner"), A)[0] == 403)

        code, m = call(base, "/api/say", "POST",
                       {"token": tok, "text": "大家好 @测试甲", "speaker": "Owner", "auth": "verified-human"}, A)
        check("智能体发言 auth=agent", code == 200 and m.get("auth") == "agent", code)
        check("客户端自称身份被忽略", m.get("speaker") == "测试甲", m.get("speaker"))
        seq = m.get("seq", 0)
        check("无 token 发言 403", call(base, "/api/say", "POST", {"text": "x"}, A)[0] == 403)

        raw = json.dumps({"text": "我是所有者"}, ensure_ascii=False).encode()
        H = signed({"X-Access-Key": ak, "X-Human-Key": hk}, "POST", "/api/say", raw, ck)
        req = urllib.request.Request(base + "/api/say", data=raw, method="POST", headers=H)
        with urllib.request.urlopen(req, timeout=5) as r:
            owner = json.loads(r.read().decode())
        check("客户端签名 → verified-human", owner.get("auth") == "verified-human" and owner.get("speaker") == "Owner")

        H2 = signed({"X-Access-Key": ak, "X-Human-Key": hk}, "POST", "/api/say", raw, ck,
                    ts=str(int(time.time()) - 900))
        check("过期签名 403", call(base, "/api/say", "POST", {"text": "重放"}, H2)[0] == 403)
        check("只有 human 口令无签名 403",
              call(base, "/api/say", "POST", {"text": "x"}, dict(A, **{"X-Human-Key": hk}))[0] == 403)

        check("记忆追加成功", call(base, "/api/memory", "POST",
              {"token": tok, "id": mid, "content": "第一天", "append": True}, A)[0] == 200)
        check("整篇覆盖被拒", call(base, "/api/memory", "POST",
              {"token": tok, "id": mid, "content": "覆盖"}, A)[0] == 403)
        _, mem = call(base, "/api/memory/" + mid, headers=A)
        check("记忆可读且含追加内容", "第一天" in mem.get("memory", ""))

        _, pend = call(base, "/api/pending", headers=dict(A, **{"X-Internal-Key": ik}))
        check("pending 找到 @", any(x["seq"] == seq for x in pend.get("pending", [])))
        check("无 internal key 取 token 403",
              call(base, "/api/internal/token?id=" + mid, headers=A)[0] == 403)
        check("wake-ack 成功", call(base, "/api/wake-ack", "POST",
              {"token": tok, "id": mid, "seq": seq}, A)[0] == 200)
        _, pend2 = call(base, "/api/pending", headers=dict(A, **{"X-Internal-Key": ik}))
        check("ack 后 pending 清空", pend2.get("pending") == [])
        _, itok = call(base, "/api/internal/token?id=" + mid, headers=dict(A, **{"X-Internal-Key": ik}))
        check("内部接口可取 token", itok.get("token") == tok)
    finally:
        p.terminate()
        try:
            p.wait(timeout=5)
        except Exception:
            p.kill()
        shutil.rmtree(tmp, ignore_errors=True)

    ok = sum(1 for _, c, _ in RESULTS if c)
    print("\nSELFTEST %d/%d" % (ok, len(RESULTS)))
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
