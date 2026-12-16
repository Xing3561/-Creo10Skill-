"""Creo.JS 桥 HTTP 客户端（零依赖，仅标准库）。

桥 = Creo 内嵌浏览器页面里的 Creo.JS WebServer，POST http://127.0.0.1:8790/api。
本模块只做协议与错误分类，不做业务判断（业务在 core.py）。
"""
import json
import socket
import urllib.error
import urllib.request

import env

BRIDGE_URL = env.BRIDGE_URL
STATIC_URL = env.STATIC_URL
JSBRIDGE_DIR = env.JSBRIDGE_DIR
PARAM_BAT = env.PARAM_BAT

# 实测：pfcIntfData.Name 上限 32 字符，超长抛 XStringTooLong。
IMPORT_PATH_MAX = 32


class BridgeError(RuntimeError):
    """通道层错误；kind 取值见 catalog.ERROR_KINDS。"""

    def __init__(self, message, kind="backend_unavailable", detail=None):
        super().__init__(message)
        self.kind = kind
        self.detail = detail or {}


def _post(payload, timeout=180.0, url=BRIDGE_URL):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
    except socket.timeout as e:
        raise BridgeError(f"bridge timeout after {timeout}s", "transient",
                          {"payload_op": payload.get("op"), "url": url}) from e
    except (urllib.error.URLError, ConnectionError, OSError) as e:
        raise BridgeError(f"bridge POST failed: {e}", "backend_unavailable",
                          {"payload_op": payload.get("op"), "url": url}) from e
    try:
        return json.loads(raw)
    except Exception as e:  # 桥返回非 JSON（多半是页面没起来 / 404 文本）
        raise BridgeError(f"bridge returned non-JSON: {raw[:200]!r}",
                          "backend_unavailable", {"raw": raw[:500]}) from e


def call(op, timeout=180.0, **kw):
    """调用桥 op；顶层 ok=false 转成 BridgeError（kind=tool_unavailable）。"""
    payload = {"op": op}
    payload.update(kw)
    out = _post(payload, timeout=timeout)
    if not out.get("ok"):
        err = str(out.get("error") or "")
        kind = "tool_unavailable" if "unknown op" in err else "invalid_argument"
        if "XStringTooLong" in err:
            kind = "invalid_argument"
        raise BridgeError(f"{op}: {err}", kind, {"op": op, "raw": out})
    return out


def ping(timeout=8.0):
    return call("ping", timeout=timeout)


def is_alive(timeout=3.0):
    try:
        return bool(ping(timeout=timeout).get("pong"))
    except BridgeError:
        return False


def info():
    return call("info")


def probe():
    return call("probe")


def list_models():
    return call("list_models")


def open_model(path):
    return call("open", path=str(path).replace("\\", "/"))


def create_part(name):
    return call("create_part", name=name)


def params(model):
    return call("params", model=model)


def param_get(model, name):
    return call("param_get", model=model, name=name)


def param_set(model, name, value, type_=None):
    """type_ 缺省按值推断；桥的 brMakeVal 默认 double，传字符串会读回 null。"""
    if type_ is None:
        type_ = "string" if isinstance(value, str) else ("bool" if isinstance(value, bool) else "double")
    return call("param_set", model=model, name=name, value=value, type=type_)


def regen(model):
    return call("regen", model=model)


def save(model):
    return call("save", model=model)


def export_step(model, path):
    return call("export_step", model=model, path=str(path).replace("\\", "/"))


def mass_props(model, density=1.0, density_opt="if_missing"):
    """唯一可靠的质量通道（裸 GetMassProperty 在本 build 抛 XToolkitGeneralError）。"""
    return call("mass_props2", model=model, density=density, density_opt=density_opt)


def copy_model(model, new_name):
    return call("copy_model", model=model, new_name=new_name)


def import_feature(model, path, mode="add", make_solid=True, join_surfs=True):
    path = str(path).replace("\\", "/")
    if len(path) > IMPORT_PATH_MAX:
        raise BridgeError(
            f"import path too long ({len(path)} > {IMPORT_PATH_MAX}): {path}",
            "invalid_argument",
            {"path": path, "limit": IMPORT_PATH_MAX,
             "hint": "把 cutter 放到 CREO10_OUT 目录并用短名（如 out/c57.step）"},
        )
    return call("import_feature", model=model, path=path, mode=mode,
                make_solid=make_solid, join_surfs=join_surfs)


def evaluate(src):
    return call("eval", src=src)


def processes():
    """返回 Creo 相关进程是否存活（不依赖 psutil）。"""
    import subprocess
    names = ("parametric", "xtop", "nmsd", "zbcefr")
    try:
        out = subprocess.run(
            ["tasklist", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=20,
        ).stdout
    except Exception:
        return {}
    alive = {n: False for n in names}
    for line in out.splitlines():
        low = line.lower()
        for n in names:
            if low.startswith(f'"{n}.exe"'):
                alive[n] = True
    return alive


def launch_creo(wait_s=240.0, poll_s=5.0):
    """受控冷启动：从 jsbridge 目录起 parametric.bat（config.pro 在此目录）。"""
    import subprocess
    import time
    proc = subprocess.Popen(
        ["cmd", "/c", PARAM_BAT], cwd=JSBRIDGE_DIR,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
    )
    deadline = time.time() + wait_s
    while time.time() < deadline:
        time.sleep(poll_s)
        if is_alive(timeout=6.0):
            return {"launched": True, "pid": proc.pid, "waited_s": round(wait_s - (deadline - time.time()), 1)}
    return {"launched": False, "pid": proc.pid, "waited_s": wait_s,
            "hint": "Creo 未在限时内应答，见 CREO10_LOG/bridge_report.jsonl 尾部"}
