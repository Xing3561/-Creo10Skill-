"""Verification 件套：外部 OCP 体积互证 + deltaV 断言 + ModelCheck。

OCP 部分需带 cadquery 2.8 的解释器（CREO10_PYTHON）。
用法:
  <venv>python verification.py check-step <step>        # OCP 体积/面积/包围盒 + 闭合实体自检
  <venv>python verification.py predict-delta <base.step> <cutter.step>   # 交集体积预测（减料参考值）
  python verification.py delta <v0> <v1> <expected> [tol_frac]   # 断言 (v0-v1)≈expected
  python verification.py mc <model> [out_dir]           # ModelCheck（桥 API 通道）
"""
import json
import os
import sys

# 实测恒定偏差：OCP 绝对体积比 Creo 高约 +0.005%（差分可消），差分断言用相对容差。
DEFAULT_TOL = 0.005


def _load_cq():
    try:
        import cadquery as cq
        return cq
    except ImportError as e:
        raise SystemExit(
            f"cadquery 不可用（需带 cadquery 的解释器 CREO10_PYTHON）：{e}"
        ) from e


def _solid_count(shp):
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID
    exp = TopExp_Explorer(shp.wrapped, TopAbs_SOLID)
    n = 0
    while exp.More():
        n += 1
        exp.Next()
    return n


def check_step(step_path, tol=1e-3):
    """OCP 读取 STEP → 体积/面积/包围盒；非闭合实体报错。"""
    cq = _load_cq()
    wp = cq.importers.importStep(step_path)
    shp = wp.val()
    n_solids = _solid_count(shp)
    closed = False
    try:
        closed = bool(shp.isClosed())
    except Exception:
        closed = n_solids > 0
    if n_solids == 0 or not closed:
        raise ValueError(f"{step_path}: 不是闭合实体（n_solids={n_solids}, isClosed={closed}，可能是纯曲面/线框）")
    bb = shp.BoundingBox()
    return {
        "path": os.path.abspath(step_path),
        "n_solids": n_solids,
        "volume": shp.Volume(),
        "area": shp.Area(),
        "bbox": {
            "lo": [bb.xmin, bb.ymin, bb.zmin],
            "hi": [bb.xmax, bb.ymax, bb.zmax],
        },
    }


def predict_delta(base_step, cutter_step):
    """减料体积预测 = 基础件与 cutter 的交集体积（OCP 解析积分）。"""
    cq = _load_cq()
    base = cq.importers.importStep(base_step).val().wrapped
    cutter = cq.importers.importStep(cutter_step).val().wrapped
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps

    common = BRepAlgoAPI_Common(base, cutter).Shape()
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(common, props)
    return props.Mass()


def assert_delta(v0, v1, expected, tol_frac=DEFAULT_TOL):
    got = v0 - v1
    err = abs(got - expected) / expected if expected else abs(got - expected)
    ok = err <= tol_frac
    return {
        "ok": ok,
        "v0": v0,
        "v1": v1,
        "delta_got": got,
        "delta_expected": expected,
        "rel_err": err,
        "tol": tol_frac,
    }


def modelcheck(model, out_dir=None):
    """ModelCheck（桥 API 通道）：需要同目录下的 capabilities.py + bridge.py（POC 内核模块）。

    这两个模块是 POC 阶段的能力探测件套，不属于本仓库的最小运行集（MCP 工具
    ``creo_run_check`` 直接走 ``eval``，不依赖它们）。未携带时给出明确提示。
    """
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        from capabilities import probe_b3  # noqa: E402
    except ImportError as e:
        raise SystemExit(
            "ModelCheck 需要同目录的 capabilities.py / bridge.py（POC 内核件套），"
            f"本包未携带：{e}。请改用 MCP 工具 creo_run_check。"
        ) from e
    if out_dir is None:
        out_dir = os.path.join(os.getcwd(), "out", "mc_report")
    return probe_b3(model, out_dir)


def _main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "check-step":
        print(json.dumps(check_step(sys.argv[2]), ensure_ascii=False, indent=2))
    elif cmd == "predict-delta":
        print(json.dumps({"intersection_volume": predict_delta(sys.argv[2], sys.argv[3])}, ensure_ascii=False, indent=2))
    elif cmd == "delta":
        v0, v1, expected = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
        tol = float(sys.argv[5]) if len(sys.argv) > 5 else DEFAULT_TOL
        r = assert_delta(v0, v1, expected, tol)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        sys.exit(0 if r["ok"] else 1)
    elif cmd == "mc":
        model = sys.argv[2]
        out_dir = sys.argv[3] if len(sys.argv) > 3 else None
        print(json.dumps(modelcheck(model, out_dir), ensure_ascii=False, indent=2))
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    _main()
