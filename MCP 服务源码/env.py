"""集中配置：所有路径/地址都可被环境变量覆盖。

默认值面向"仓库即工作目录"：ROOT 默认取仓库根（`MCP 服务源码/` 的上一级），产物落 `<repo>\\out`、
证据落 `<repo>\\logs`。桥脚本目录默认 `<repo>\\桥与页面`，几何配方/体检默认 `<repo>\\几何与验证配方`。

环境变量
--------
CREO10_ROOT        工作根目录，默认仓库根
CREO10_OUT         产物目录，默认 <ROOT>\\out
CREO10_LOG         日志/证据目录，默认 <ROOT>\\logs
CREO10_JSBRIDGE    桥脚本目录（config.pro 所在），默认 <ROOT>\\桥与页面
CREO10_KERNEL      几何配方/体检脚本目录，默认 <ROOT>\\几何与验证配方
CREO10_PYTHON      装了 cadquery/OCP 的解释器，默认 <ROOT>\\.venv\\Scripts\\python.exe
CREO10_BRIDGE_URL  桥地址，默认 http://127.0.0.1:8790/api
CREO10_STATIC_URL  静态服务地址，默认 http://127.0.0.1:8765/index.html
CREO10_PARAM_BAT   parametric.bat，默认在 Program Files\\PTC 下自动探测
CREO10_TEMPLATE    公制模板 prt，默认在 Common Files\\templates 下自动探测
"""
import glob
import os
import sys

ROOT = os.environ.get(
    "CREO10_ROOT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT_ROOT = os.environ.get("CREO10_OUT", os.path.join(ROOT, "out"))
LOG_ROOT = os.environ.get("CREO10_LOG", os.path.join(ROOT, "logs"))
JSBRIDGE_DIR = os.environ.get("CREO10_JSBRIDGE", os.path.join(ROOT, "桥与页面"))
KERNEL_DIR = os.environ.get("CREO10_KERNEL", os.path.join(ROOT, "几何与验证配方"))
BRIDGE_URL = os.environ.get("CREO10_BRIDGE_URL", "http://127.0.0.1:8790/api")
STATIC_URL = os.environ.get("CREO10_STATIC_URL", "http://127.0.0.1:8765/index.html")

_DEFAULT_PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
VENV_PY = os.environ.get("CREO10_PYTHON") or (
    _DEFAULT_PY if os.path.isfile(_DEFAULT_PY) else sys.executable)
RECIPES = os.path.join(KERNEL_DIR, "recipes.py")
OCP_CLI = os.path.join(KERNEL_DIR, "verification.py")

_PROGRAM_FILES = os.environ.get("PROGRAMFILES", r"C:\Program Files")


def _first(pattern):
    hits = sorted(glob.glob(pattern), reverse=True)
    return hits[0] if hits else None


def _param_bat():
    p = os.environ.get("CREO10_PARAM_BAT")
    if p and os.path.isfile(p):
        return p
    hit = _first(os.path.join(_PROGRAM_FILES, "PTC", "Creo *", "Parametric", "bin", "parametric.bat"))
    return hit or r"C:\Program Files\PTC\Creo 10.0.0.0\Parametric\bin\parametric.bat"


def _mmns_template():
    p = os.environ.get("CREO10_TEMPLATE")
    if p and os.path.isfile(p):
        return p
    hit = _first(os.path.join(_PROGRAM_FILES, "PTC", "Creo *", "Common Files", "templates",
                              "mmns_part_solid_abs.prt"))
    return hit or r"C:\Program Files\PTC\Creo 10.0.0.0\Common Files\templates\mmns_part_solid_abs.prt"


PARAM_BAT = _param_bat()
MMNS_TEMPLATE = _mmns_template()


def summary():
    return {
        "root": ROOT, "out": OUT_ROOT, "log": LOG_ROOT, "bridge_url": BRIDGE_URL,
        "jsbridge": JSBRIDGE_DIR, "python": VENV_PY, "python_exists": os.path.isfile(VENV_PY),
        "param_bat": PARAM_BAT, "param_bat_exists": os.path.isfile(PARAM_BAT),
        "mmns_template": MMNS_TEMPLATE, "mmns_exists": os.path.isfile(MMNS_TEMPLATE),
        "executable": sys.executable,
    }


if __name__ == "__main__":
    import json
    print(json.dumps(summary(), ensure_ascii=False, indent=2))
