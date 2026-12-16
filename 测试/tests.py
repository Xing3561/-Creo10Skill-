"""POC 自测：门禁不变式（离线）+ 拒绝路径（在线，需 Creo）。

  python 测试/tests.py            # 全部
  python 测试/tests.py offline    # 只跑离线不变式
任何一个用例失败 → 退出码 1。
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "MCP 服务源码"))
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass

import catalog  # noqa: E402
import core  # noqa: E402
import tools  # noqa: E402

RESULTS = []


def ok(name, cond, detail=""):
    RESULTS.append((bool(cond), name, detail))
    print(f"  {'PASS' if cond else 'FAIL'}  {name}  {detail}")


# ------------------------------------------------------------ 离线：门禁不变式
def test_offline():
    print("[offline] 门禁不变式")

    r = core.Run("query", "t", {}).start()
    r.check("model_found", True, "x", required=True)
    env = r.finish()
    ok("query 有 required PASS → completed", env["ok"] and env["gate"]["pass"])

    r = core.Run("modify_param", "t", {}).start()
    r.check("param_write_ok", True, "x", required=True)
    env = r.finish()
    ok("缺 readback_ok/regen_ok → 不得 completed",
       not env["ok"] and "readback_ok" in env["gate"]["missing"],
       str(env["gate"]["missing"]))

    r = core.Run("modify_param", "t", {}).start()
    r.check("param_write_ok", True, "x", required=True)
    r.check("readback_ok", False, "12 != 15", required=True)
    r.check("regen_ok", True, "x", required=True)
    env = r.finish()
    ok("required FAIL → blocked", not env["ok"] and env["gate"]["failed"],
       str(env["gate"]["failed"]))

    r = core.Run("export", "t", {}).start()
    for n in ("produced_this_run", "size_ok", "readback_ok"):
        r.check(n, True, "x", required=True)
    r.check("volume_agreement", False, "偏差 3%")  # 非 required
    env = r.finish()
    ok("非 required 的 FAIL 不阻断（但记录在案）",
       env["ok"] and any(c["name"] == "volume_agreement" and c["status"] == "FAIL"
                         for c in env["verification"]))

    r = core.Run("export", "t", {}).start()
    r.check("produced_this_run", True, "x", required=True)
    r.block("verification_failed", "文件不存在")
    env = r.finish()
    ok("blocked 传播且不降级为 completed", env["status"] == "blocked" and not env["ok"])

    r = core.Run("query", "t", {}).start()
    r.block("capability_gap", "无此能力")
    env = r.finish()
    ok("capability_gap → recovery=replan_required",
       env["recovery"]["decision"] == "replan_required")

    ok("10 类 ErrorKind 全覆盖", len(catalog.ERROR_KINDS) == len(
        set(catalog.ERROR_RECOVERY))) 
    ok("每条 kind 都有恢复决策",
       all(k in catalog.ERROR_RECOVERY for k in catalog.ERROR_KINDS))

    env = tools.dispatch("creo_get_run_status", {"run_id": "r-nonexistent"})
    ok("未知 run_id → blocked", env["status"] == "blocked" and not env["ok"])

    env = tools.dispatch("no_such_tool", {})
    ok("未知工具 → capability_gap",
       env["error"] and env["error"]["kind"] == "capability_gap")

    env = tools.dispatch("creo_capabilities", {})
    ok("能力矩阵可读", env["ok"] and env["data"]["capabilities"])


# ------------------------------------------------------------ 在线：拒绝路径
def test_live():
    print("[live] 拒绝路径（不改动任何模型）")
    env = tools.dispatch("creo_connect_session", {"allow_launch": False})
    if not env["ok"]:
        ok("连接 Creo", False, env.get("error", {}).get("message", ""))
        return
    sid = env["data"]["session_id"]

    env = tools.dispatch("creo_set_parameter", {
        "session_id": sid, "model": "mmns_part_solid_abs",
        "name": "POC_X", "value": 1})
    ok("非副本模型写入 → policy_blocked",
       env["error"] and env["error"]["kind"] == "policy_blocked")

    env = tools.dispatch("creo_set_parameter", {
        "session_id": sid, "model": "mmns_part_solid_abs",
        "name": "PTC_MATERIAL_NAME", "value": "STEEL", "confirm_token": "ALLOW-INPLACE"})
    ok("写 PTC_MATERIAL_NAME → param_write_ok FAIL",
       any(c["name"] == "param_write_ok" and c["status"] == "FAIL"
           for c in env["verification"]))

    env = tools.dispatch("creo_create_feature", {
        "session_id": sid, "model": "mmns_part_solid_abs", "kind": "cut",
        "geometry": {"type": "sweep"}, "confirm_token": "ALLOW-INPLACE"})
    ok("不支持的几何 → capability_gap",
       env["error"] and env["error"]["kind"] == "capability_gap", str(env.get("error")))

    env = tools.dispatch("creo_create_feature", {
        "session_id": sid, "model": "mmns_part_solid_abs", "kind": "cut",
        "geometry": {"type": "step_file", "path": os.path.join(core.OUT_ROOT, "no_such_file.step")},
        "confirm_token": "ALLOW-INPLACE"})
    ok("不存在的 STEP → invalid_argument",
       env["error"] and env["error"]["kind"] == "invalid_argument")

    env = tools.dispatch("creo_export_file", {
        "session_id": sid, "model": "no_such_model_zzz"})
    ok("导出不存在的模型 → blocked 且 produced_this_run 非 true",
       env["status"] == "blocked" and env["produced_this_run"] is not True,
       str(env.get("error")))

    env = tools.dispatch("creo_verify_geometry", {
        "session_id": sid, "step_path": os.path.join(core.OUT_ROOT, "no_such_file.step")})
    ok("体检不存在文件 → step_readable FAIL",
       any(c["name"] == "step_readable" and c["status"] == "FAIL"
           for c in env["verification"]))

    env = tools.dispatch("creo_close_session", {"session_id": sid})
    ok("会话可释放", env["ok"])


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode in ("all", "offline"):
        test_offline()
    if mode in ("all", "live"):
        test_live()
    bad = [r for r in RESULTS if not r[0]]
    print("-" * 60)
    print(f"{len(RESULTS) - len(bad)}/{len(RESULTS)} passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
