"""几何合成配方库（cadquery 2.8，需带 cadquery 的解释器：CREO10_PYTHON）。

所有产物单位=mm，且必须是闭合实体（导入前用 check 自检）。
用法:
  recipes.py box  <L> <W> <H> <cx> <cy> <cz> <out.step>            # 方盒（cutter/boss）
  recipes.py cyl  <r> <h> <cx> <cy> <cz> <out.step>                # 圆柱
  recipes.py ring <n> <r> <hole_r> <h> <ccx> <ccy> <cz> <out.step> # 极坐标 n 孔/柱（融合单实体）
  recipes.py pattern <n> <r> <hole_r> <h> <ccx> <ccy> <cz> <prefix> # 逐个体输出 prefix_0.step..（分体导入）
  recipes.py check <step>                                          # 闭合实体自检
"""
import os
import sys

try:
    import cadquery as cq
except ImportError as e:
    raise SystemExit(
        f"需要带 cadquery 2.8 的解释器（CREO10_PYTHON）— {e}"
    ) from e


def _export(wp, path):
    path = os.path.abspath(path)
    if not path.lower().endswith(".step"):
        path += ".step"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cq.exporters.export(wp, path)
    return path


def box(L, W, H, cx=0, cy=0, cz=0, out="box.step"):
    wp = cq.Workplane("XY").box(L, W, H).translate((cx, cy, cz))
    return _export(wp, out)


def cyl(r, h, cx=0, cy=0, cz=0, out="cyl.step"):
    wp = cq.Workplane("XY").cylinder(h, r).translate((cx, cy, cz))
    return _export(wp, out)


def _ring(n, r, hole_r, h, ccx, ccy, cz):
    import math
    parts = []
    for i in range(n):
        a = math.radians(360.0 * i / n)
        x = ccx + r * math.cos(a)
        y = ccy + r * math.sin(a)
        parts.append(cq.Workplane("XY").cylinder(h, hole_r).translate((x, y, cz)))
    if not parts:
        raise ValueError("n 必须 ≥1")
    wp = parts[0]
    for p in parts[1:]:
        wp = wp.union(p)
    return wp


def ring(n, r, hole_r, h, ccx=0, ccy=0, cz=0, out="ring.step"):
    wp = _ring(int(n), float(r), float(hole_r), float(h), float(ccx), float(ccy), float(cz))
    return _export(wp, out)


def pattern(n, r, hole_r, h, ccx=0, ccy=0, cz=0, prefix="cutter"):
    import math
    outs = []
    for i in range(int(n)):
        a = math.radians(360.0 * i / int(n))
        x = float(ccx) + float(r) * math.cos(a)
        y = float(ccy) + float(r) * math.sin(a)
        outs.append(cyl(float(hole_r), float(h), x, y, float(cz), f"{prefix}_{i}.step"))
    return outs


def _solid_count(shp):
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
    exp = TopExp_Explorer(shp.wrapped, TopAbs_SOLID)
    n = 0
    while exp.More():
        n += 1
        exp.Next()
    return n


def check(step):
    wp = cq.importers.importStep(step)
    shp = wp.val()
    n_solids = _solid_count(shp)
    closed = False
    try:
        closed = bool(shp.isClosed())
    except Exception:
        closed = n_solids > 0
    bb = shp.BoundingBox()
    out = {
        "path": os.path.abspath(step),
        "closed_solid": n_solids > 0 and closed,
        "n_solids": n_solids,
        "volume": shp.Volume(),
        "bbox": {"lo": [bb.xmin, bb.ymin, bb.zmin], "hi": [bb.xmax, bb.ymax, bb.zmax]},
    }
    if not out["closed_solid"]:
        raise SystemExit(f"FAIL {step}: 不是闭合实体（n_solids={n_solids}, isClosed={closed}），导入 Creo 会退化成薄片！")
    return out


def _main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    try:
        if cmd == "box":
            print(_box_float(sys.argv[2:]))
        elif cmd == "cyl":
            print(cyl(*map(float, sys.argv[2:7]), sys.argv[7]))
        elif cmd == "ring":
            print(ring(*map(float, sys.argv[2:9]), sys.argv[9]))
        elif cmd == "pattern":
            print(pattern(*map(float, sys.argv[2:9]), sys.argv[9]))
        elif cmd == "check":
            import json
            print(json.dumps(check(sys.argv[2]), ensure_ascii=False, indent=2))
        else:
            print(__doc__)
            sys.exit(2)
    except IndexError:
        print(__doc__)
        sys.exit(2)


def _box_float(args):
    L, W, H, cx, cy, cz = map(float, args[:6])
    return box(L, W, H, cx, cy, cz, args[6])


if __name__ == "__main__":
    _main()
