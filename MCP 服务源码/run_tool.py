"""独立 CLI：不经过 DSH 也能跑通全部工具，用于排障与出证据包。

用法：
  python run_tool.py list
  python run_tool.py call <tool> '<json args>'
  python run_tool.py chain [--reuse <session_id>]
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass

import core  # noqa: E402
import env  # noqa: E402
import tools  # noqa: E402


def call(name, args):
    env = tools.dispatch(name, args)
    return env


def show(env, brief=True):
    head = (f"[{env['status']:<9}] {env['tool']:<24} gate={env['gate'].get('pass')} "
            f"run={env['run_id']}")
    print(head)
    for c in env["verification"]:
        print(f"    {c['status']:<7} {c['name']:<22} {c['detail'][:110]}")
    if env.get("error"):
        print(f"    !! {env['error']['kind']}: {env['error']['message']}")
        print(f"    -> {env['recovery']}")
    if not brief:
        print(json.dumps(env, ensure_ascii=False, indent=2))
    return env


def step(results, name, args, brief=True):
    t0 = time.time()
    env = call(name, args)
    env["_elapsed"] = round(time.time() - t0, 2)
    results.append(env)
    show(env, brief)
    return env


def chain():
    out = []
    print("=" * 78)
    print("Creo 10 POC 端到端链路：模板→加料→减料→改参→再生→导出→互证")
    print("=" * 78)

    env = step(out, "creo_connect_session", {"allow_launch": True})
    if not env["ok"]:
        return out
    sid = env["data"]["session_id"]

    # 1) mm 件：复制绝对精度模板，避开"新件默认 inch"
    env = step(out, "creo_get_model_info", {
        "session_id": sid,
        "model": env.MMNS_TEMPLATE,
        "sections": ["params"],
    })
    if not env["ok"]:
        return out
    ts = time.strftime("%m%d%H%M%S")
    part = f"poc_base_{ts}"
    env = step(out, "creo_copy_model", {
        "session_id": sid, "model": "mmns_part_solid_abs.prt", "new_name": part})
    if not env["ok"]:
        return out

    # 2) 加料：100×60×20 的方块，坐落在 XY 平面上
    env = step(out, "creo_create_feature", {
        "session_id": sid, "model": part, "kind": "add",
        "geometry": {"type": "box", "length": 100, "width": 60, "height": 20,
                     "center": [0, 0, 10]},
        "expected_delta_volume": 120000.0,
    })
    if not env["ok"]:
        return out

    # 3) 减料：Φ20 通孔，期望切掉 π·10²·20
    exp_cut = 3.141592653589793 * 10 * 10 * 20
    env = step(out, "creo_create_feature", {
        "session_id": sid, "model": part, "kind": "cut",
        "geometry": {"type": "cylinder", "radius": 10, "height": 40,
                     "center": [0, 0, 10]},
        "expected_delta_volume": -exp_cut,
    })
    if not env["ok"]:
        return out

    # 4) 改参 + 再生
    step(out, "creo_set_parameter", {
        "session_id": sid, "model": part, "name": "POC_CUT_DIA", "value": 20.0})
    # 字符串参数：验证类型推断（缺省 double 会读回 null 的那条回归）
    step(out, "creo_set_parameter", {
        "session_id": sid, "model": part, "name": "POC_NOTE", "value": "chain-ok"})

    # 5) 导出 STEP + OCP 互证
    step_path = os.path.join(core.OUT_ROOT, f"{part}.stp").replace("\\", "/")
    env = step(out, "creo_export_file", {
        "session_id": sid, "model": part, "out_path": step_path})
    if not env["ok"]:
        return out

    # 6) 独立体检
    step(out, "creo_verify_geometry", {
        "session_id": sid, "step_path": step_path, "model": part})

    # 7) 产物核对
    step(out, "creo_list_artifacts", {"since_minutes": 30})

    # 8) 运行记录可回溯
    step(out, "creo_get_run_status", {"run_id": out[-3]["run_id"]})

    # 9) 能力矩阵
    step(out, "creo_capabilities", {})

    step(out, "creo_close_session", {"session_id": sid})
    return out


def summarize(out, path):
    rows = []
    for e in out:
        rows.append({
            "tool": e["tool"], "status": e["status"], "gate": e["gate"].get("pass"),
            "run_id": e["run_id"], "elapsed_s": e.get("_elapsed"),
            "checks": e["verification"],
            "error": e["error"],
        })
    ok = sum(1 for r in rows if r["status"] == "completed")
    report = {
        "generated_at": core.now_iso(),
        "creo": next((e["data"].get("creo") for e in out
                      if e["tool"] == "creo_connect_session" and e["ok"]), None),
        "calls": rows,
        "completed": ok,
        "total": len(rows),
        "all_completed": ok == len(rows),
    }
    core.ensure_dir(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print("-" * 78)
    print(f"{ok}/{len(rows)} 步 completed → {path}")
    return report


def main():
    argv = sys.argv[1:]
    if not argv or argv[0] == "list":
        for t in tools.TOOLS:
            print(f"{t['name']:<24} {t['description'][:80]}")
        return
    if argv[0] == "call":
        raw = argv[2] if len(argv) > 2 else "{}"
        if raw.startswith("@"):
            with open(raw[1:], encoding="utf-8-sig") as f:
                raw = f.read()
        elif raw == "-":
            raw = sys.stdin.read()
        args = json.loads(raw) if raw.strip() else {}
        show(call(argv[1], args), brief=False)
        return
    if argv[0] == "chain":
        t0 = time.time()
        out = chain()
        path = os.path.join(core.OUT_ROOT, "reports",
                            f"poc_chain_{time.strftime('%m%d%H%M%S')}.json")
        rep = summarize(out, path)
        print(f"总耗时 {time.time() - t0:.1f}s  all_completed={rep['all_completed']}")
        sys.exit(0 if rep["all_completed"] else 1)
    print(__doc__)
    sys.exit(2)


if __name__ == "__main__":
    main()
