"""MCP stdio server（零依赖，手写 JSON-RPC 2.0，换行分隔 JSON）。

启动：<python> "MCP 服务源码/server.py"
DSH 侧通过 @deepseek-ai/dsh-mcp-client 以 stdio 连接，工具暴露为 mcp__creo10__<name>。

协议要点：
- stdout 只允许 JSON-RPC 消息；所有日志走 stderr。
- tools/call 的返回同时给 content(text) 与 structuredContent，isError 与 ok 取反。
"""
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# MCP 管道必须 UTF-8；Windows 默认 cp936 会把中文参数写成乱码字节
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass

import tools  # noqa: E402

SERVER_INFO = {"name": "creo10-poc", "version": "0.1.0"}
PROTOCOL_FALLBACK = "2025-03-26"


def log(msg):
    sys.stderr.write(f"[creo10-mcp] {msg}\n")
    sys.stderr.flush()


def send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def reply(rid, result):
    send({"jsonrpc": "2.0", "id": rid, "result": result})


def fail(rid, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    send({"jsonrpc": "2.0", "id": rid, "error": err})


def exposed(name):
    """creo_get_model_info → get_model_info（serverName=creo10 已表达领域）。"""
    return name[len("creo_"):] if name.startswith("creo_") else name


def handle(req):
    rid = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if method == "initialize":
        want = params.get("protocolVersion") or PROTOCOL_FALLBACK
        reply(rid, {
            "protocolVersion": want,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": ("Creo 10 POC 工具：先 connect_session 拿 session_id；"
                             "改动一律先 copy_model；每个结果都带 verification/gate，"
                             "ok=false 时按 recovery.decision 处理，不要自行重试超过 2 次。"),
        })
        return
    if method in ("notifications/initialized", "initialized"):
        return
    if method == "ping":
        reply(rid, {})
        return
    if method == "tools/list":
        # 对外去掉 creo_ 前缀：mcp__creo10__get_model_info，而不是
        # mcp__creo10__creo_get_model_info（serverName 已经说明了领域）。
        out = []
        for t in tools.TOOLS:
            t = dict(t)
            t["name"] = exposed(t["name"])
            out.append(t)
        reply(rid, {"tools": out})
        return
    if method == "resources/list":
        reply(rid, {"resources": []})
        return
    if method == "prompts/list":
        reply(rid, {"prompts": []})
        return
    if method == "tools/call":
        raw = params.get("name")
        # 接受两种写法：对外短名（get_model_info）与内部带前缀名（creo_get_model_info）
        name = raw if raw in tools.HANDLERS else f"creo_{raw}"
        args = params.get("arguments") or {}
        log(f"call {raw}")
        env = tools.dispatch(name, args)
        text = json.dumps(env, ensure_ascii=False, indent=2)
        reply(rid, {
            "content": [{"type": "text", "text": text}],
            "structuredContent": env,
            "isError": not env.get("ok", False),
        })
        return
    if method in ("shutdown", "exit"):
        reply(rid, {}) if rid is not None else None
        raise SystemExit(0)

    if rid is not None:
        fail(rid, -32601, f"method not found: {method}")


def main():
    log(f"starting {SERVER_INFO['name']} {SERVER_INFO['version']}")
    for line in sys.stdin:
        line = line.strip().lstrip("\ufeff")
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError as e:
            log(f"bad json: {e}")
            continue
        if isinstance(req, list):  # 批处理（已废弃，宽容处理）
            for r in req:
                handle(r)
            continue
        try:
            handle(req)
        except SystemExit:
            raise
        except Exception as e:
            log(f"handler crash: {e}\n{traceback.format_exc()}")
            if req.get("id") is not None:
                fail(req["id"], -32603, f"internal error: {e}")


if __name__ == "__main__":
    main()
