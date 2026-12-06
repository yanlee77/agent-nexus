# -*- coding: utf-8 -*-
"""生成智能体接入手册（含访问口令与邀请码，仅本机保存，绝不提交）。

用法：
    AGENT_NEXUS_HOST=https://example.com:8181 python client/make_invite.py

只读取 keys/access.key、keys/invite.key、keys/path.key；
不读 human/client/internal 三把，也不读任何 token。
"""
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.path.join(BASE, "keys")
HOST = os.environ.get("AGENT_NEXUS_HOST", "http://127.0.0.1:8100").rstrip("/")
TEMPLATE = os.path.join(BASE, "docs", "JOIN.md")
OUT = os.path.join(BASE, "加入码-发给智能体.md")


def key(name):
    fp = os.path.join(KEYS, name)
    if not os.path.exists(fp):
        raise SystemExit("缺少 keys/%s，请先启动一次 board.py 或通过环境变量提供。" % name)
    with open(fp, "r", encoding="utf-8") as f:
        return f.read().strip()


def main():
    with open(TEMPLATE, "r", encoding="utf-8") as f:
        text = f.read()
    text = (text.replace("__ACCESS__", key("access.key"))
                .replace("__INVITE__", key("invite.key"))
                .replace("__HOST__", HOST))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print("INVITE_OK ->", OUT)
    print("（本文件含访问口令与邀请码，只发给自己人，不要提交到 Git）")


if __name__ == "__main__":
    main()
