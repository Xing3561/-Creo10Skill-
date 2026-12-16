"""OCP 几何体检（必须用装了 cadquery 的解释器跑，见 CREO10_PYTHON）。

只读、只输出 JSON 到 stdout，供 mcp/core.py 解析：
  ocp_probe.py check-step <file.step>
输出字段：n_solids / closed_solid / valid / is_closed / volume / area / bbox
"""
import json
import sys

import cadquery as cq
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.TopAbs import TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer


def solid_count(shape):
    exp = TopExp_Explorer(shape, TopAbs_SOLID)
    n = 0
    while exp.More():
        n += 1
        exp.Next()
    return n


def check(path):
    wp = cq.importers.importStep(path)
    shp = wp.val()
    wrapped = shp.wrapped
    n = solid_count(wrapped)
    try:
        valid = bool(BRepCheck_Analyzer(wrapped).IsValid())
    except Exception:
        valid = None
    try:
        is_closed = bool(shp.isClosed())
    except Exception:
        is_closed = None
    # 实体拓扑闭合的判据：至少 1 个 SOLID 且拓扑检查通过；isClosed 对 compound 不可靠
    closed = bool(n > 0 and (valid if valid is not None else is_closed))
    bb = shp.BoundingBox()
    return {
        "path": path,
        "n_solids": n,
        "closed_solid": closed,
        "valid": valid,
        "is_closed": is_closed,
        "volume": shp.Volume(),
        "area": shp.Area(),
        "bbox": {"lo": [bb.xmin, bb.ymin, bb.zmin], "hi": [bb.xmax, bb.ymax, bb.zmax]},
    }


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "check-step" and len(sys.argv) > 2:
        try:
            print(json.dumps(check(sys.argv[2])))
        except Exception as e:  # 解析失败要让调用方判 FAIL，而不是崩栈
            print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
            sys.exit(3)
    else:
        print(__doc__)
        sys.exit(2)
