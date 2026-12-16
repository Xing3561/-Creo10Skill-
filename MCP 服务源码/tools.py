"""Creo 10 POC 工具层：13 个工具的定义与实现。

每个 handler 的职责固定为四步（方案 §4.3）：
  1) 前置校验（能力/环境/策略）  2) 执行桥调用  3) 回读+互证  4) 交门禁裁决

所有工具返回统一 envelope（见 core.Run.envelope），没有例外。
"""
import json
import os
import time
import uuid

import catalog
import core
import creo_bridge as cb
import env

SESSIONS = {}
SESSION_FILE = os.path.join(core.LOG_ROOT, "mcp_sessions.json")


def _load_sessions():
    try:
        with open(SESSION_FILE, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            SESSIONS.update(data)
    except (OSError, ValueError):
        pass


def _save_sessions():
    try:
        core.ensure_dir(os.path.dirname(SESSION_FILE))
        with open(SESSION_FILE, "w", encoding="utf-8") as f:
            json.dump(SESSIONS, f, ensure_ascii=False, indent=1)
    except OSError:
        pass


_load_sessions()


# ---------------------------------------------------------------- 小工具
_PARAM_TYPES = ("double", "string", "bool", "int")


def _stem(model):
    name = os.path.basename(str(model).replace("\\", "/"))
    for ext in (".prt", ".asm"):
        if name.lower().endswith(ext):
            return name[: -len(ext)]
    return name


def _norm(model):
    return _stem(model).lower()


def _session(session_id):
    sess = SESSIONS.get(session_id)
    if not sess:
        raise cb.BridgeError(
            f"未知 session_id: {session_id}", kind="invalid_argument",
            detail={"known": list(SESSIONS.keys())},
        )
    return sess


def _touch(sess):
    sess["last_used"] = core.now_iso()


def _write_permission(run, sess, model, confirm_token):
    """只有本会话产出的副本，或用户明确给了 ALLOW-INPLACE，才允许改动模型。"""
    stem = _norm(model)
    if stem in sess["copies"]:
        run.check("write_scope_ok", True, f"session copy: {stem}", required=True)
        return True
    if (confirm_token or "").strip() == "ALLOW-INPLACE":
        run.warn("write_scope_ok", f"对非副本件 {stem} 的原地改动，用户已显式确认")
        return True
    run.check("write_scope_ok", None,
              f"{stem} 不是本会话副本，且未提供 confirm_token=ALLOW-INPLACE",
              required=True)
    return False


def _geom_dir():
    return core.ensure_dir(os.path.join(core.OUT_ROOT, "g"))


def _short_path(prefix, ext=".step"):
    # 桥侧 STEP 路径硬限 ≤32 字符（XStringTooLong）
    name = f"{prefix}{uuid.uuid4().hex[:6]}{ext}"
    return os.path.join(_geom_dir(), name)


def _run_recipes(args, timeout=180):
    if not os.path.isfile(core.VENV_PY):
        raise cb.BridgeError(f"venv python missing: {core.VENV_PY}",
                             kind="environment_missing")
    import subprocess
    p = subprocess.run([core.VENV_PY, env.RECIPES, *args],
                       capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise cb.BridgeError(
            f"recipes.py {' '.join(args[:2])} failed: {(p.stderr or p.stdout)[-500:]}",
            kind="verification_failed",
        )
    return p.stdout.strip()


def _make_geometry(geometry):
    """按配方合成闭合 STEP；返回 (path, expected_volume|None)。"""
    g = geometry or {}
    t = (g.get("type") or "").lower()
    out = _short_path({"cylinder": "c", "box": "b", "ring": "r",
                       "pattern": "p", "step_file": "s"}.get(t, "g"))
    c = g.get("center") or [0.0, 0.0, 0.0]
    c = list(c) + [0.0] * (3 - len(c))
    if t == "cylinder":
        _run_recipes(["cyl", str(g["radius"]), str(g["height"]),
                      str(c[0]), str(c[1]), str(c[2]), out])
    elif t == "box":
        _run_recipes(["box", str(g["length"]), str(g["width"]), str(g["height"]),
                      str(c[0]), str(c[1]), str(c[2]), out])
    elif t == "ring":
        _run_recipes(["ring", str(int(g.get("count", 6))), str(g["radius"]),
                      str(g["hole_radius"]), str(g["height"]),
                      str(c[0]), str(c[1]), str(c[2]), out])
    elif t == "step_file":
        src = g.get("path")
        if not src or not os.path.isfile(src):
            raise cb.BridgeError(f"step_file 不存在: {src}", kind="invalid_argument")
        out = src
    else:
        raise cb.BridgeError(
            f"不支持的 geometry.type: {t!r}",
            kind="capability_gap",
            detail={"supported": ["cylinder", "box", "ring", "step_file"]},
        )
    info = core.ocp_check_step(out)
    if not info.get("ok") or not info.get("closed_solid", True):
        raise cb.BridgeError(
            f"合成几何不是闭合实体，拒绝导入：{info}", kind="verification_failed")
    return out, info.get("volume")


def _num(s):
    try:
        return float(str(s).strip())
    except Exception:
        return None


def _values_equal(wanted, got):
    a, b = _num(wanted), _num(got)
    if a is not None and b is not None:
        if a == b:
            return True
        return abs(a - b) <= max(1e-9, abs(a) * 1e-6)
    return str(wanted).strip().lower() == str(got).strip().lower()


def _inside_cutter_limit(delta_v, cutter_v):
    """减料量物理上限：不得超过 cutter 自身体积（1% 容差给布尔运算误差）。"""
    return abs(delta_v) <= abs(cutter_v) * 1.01 + 1e-6


# ---------------------------------------------------------------- 工具 schema
def _schema(props, required):
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}


SID = {"type": "string", "description": "connect_session 返回的会话 id（MCP 暴露名 mcp__creo10__connect_session）"}
MODEL = {"type": "string", "description": "模型名（可带 .prt）或绝对路径"}
CONFIRM = {"type": "string",
           "description": "改动非本会话副本时的确认令牌；用户明确同意后填 ALLOW-INPLACE"}

TOOLS = [
    {
        "name": "creo_connect_session",
        "description": "附着到本机 Creo 10 的 Creo.JS 桥（127.0.0.1:8790）。桥不在时可选择冷启动 Creo。"
                       "返回 session_id，后续所有工具都要带它。",
        "inputSchema": _schema({
            "session_id": {"type": "string", "description": "自定义会话名，缺省自动生成"},
            "channel": {"type": "string", "enum": ["creojs", "jlink"], "default": "creojs"},
            "allow_launch": {"type": "boolean", "default": True,
                             "description": "桥不可用时是否冷启动 Creo（约 40-60 s）"},
            "timeout_s": {"type": "number", "default": 300},
        }, []),
    },
    {
        "name": "creo_get_model_info",
        "description": "读取模型参数、质量属性（mass_props2）、打开状态。只读。"
                       "模型未打开时可传绝对路径先打开。",
        "inputSchema": _schema({
            "session_id": SID,
            "model": MODEL,
            "sections": {"type": "array", "items": {"type": "string",
                         "enum": ["params", "mass_props", "features", "bom"]},
                         "default": ["params", "mass_props"]},
        }, ["session_id", "model"]),
    },
    {
        "name": "creo_set_parameter",
        "description": "写参数 → 回读 → 再生 → 体积比对。写 PTC_MATERIAL_NAME 会失败（材料须走材料库）。",
        "inputSchema": _schema({
            "session_id": SID,
            "model": MODEL,
            "name": {"type": "string"},
            "value": {"type": ["string", "number"]},
            "expected_volume_delta": {"type": "number",
                                      "description": "再生后体积应有的变化量（同单位），用于互证"},
            "type": {"type": "string", "enum": ["double", "string", "bool", "int"],
                     "description": "参数类型；缺省沿用同名参数已有类型，再缺省按 value 推断"},
            "confirm_token": CONFIRM,
        }, ["session_id", "model", "name", "value"]),
    },
    {
        "name": "creo_copy_model",
        "description": "新建副本（Save a Copy 语义），原模型零损伤。后续写操作只允许落在副本上。",
        "inputSchema": _schema({
            "session_id": SID, "model": MODEL, "new_name": {"type": "string"},
        }, ["session_id", "model", "new_name"]),
    },
    {
        "name": "creo_create_feature",
        "description": "加料/减料：外部合成闭合 STEP → 导入为特征。kind=cut 减料、add 加料。"
                       "geometry.type 支持 cylinder/box/ring/step_file。",
        "inputSchema": _schema({
            "session_id": SID, "model": MODEL,
            "kind": {"type": "string", "enum": ["cut", "add"], "default": "cut"},
            "geometry": {
                "type": "object",
                "properties": {
                    "type": {"type": "string", "enum": ["cylinder", "box", "ring", "step_file"]},
                    "center": {"type": "array", "items": {"type": "number"},
                               "description": "[x,y,z] mm"},
                    "radius": {"type": "number"}, "height": {"type": "number"},
                    "length": {"type": "number"}, "width": {"type": "number"},
                    "count": {"type": "integer"}, "hole_radius": {"type": "number"},
                    "path": {"type": "string"},
                },
                "required": ["type"],
            },
            "expected_delta_volume": {"type": "number",
                                      "description": "期望的 ±ΔV（同单位）；缺省时用 cutter 体积做物理上限校验"},
            "confirm_token": CONFIRM,
        }, ["session_id", "model", "kind", "geometry"]),
    },
    {
        "name": "creo_export_file",
        "description": "导出 STEP（POC 仅 STEP；扩展名会被归一为 .stp）。"
                       "门禁：本轮新鲜产出 + 大小>0 + OCP 回读体积与模型互证。",
        "inputSchema": _schema({
            "session_id": SID, "model": MODEL,
            "out_path": {"type": "string", "description": "缺省写 <CREO10_OUT>/<stem>_<ts>.stp"},
            "confirm_token": CONFIRM,
        }, ["session_id", "model"]),
    },
    {
        "name": "creo_verify_geometry",
        "description": "几何体检：STEP 闭合性/体积/包围盒，可与模型质量属性互证。只读。",
        "inputSchema": _schema({
            "session_id": SID,
            "step_path": {"type": "string"},
            "model": MODEL,
            "expected_volume": {"type": "number"},
            "tolerance_pct": {"type": "number", "default": 0.5},
        }, ["session_id", "step_path"]),
    },
    {
        "name": "creo_run_check",
        "description": "模型检查（ModelCheck）与钣金/再生健康度。POC 支持 modelcheck。",
        "inputSchema": _schema({
            "session_id": SID, "model": MODEL,
            "checks": {"type": "array", "items": {"type": "string"},
                       "default": ["modelcheck"]},
        }, ["session_id", "model"]),
    },
    {
        "name": "creo_list_artifacts",
        "description": "列出产物（默认 CREO10_OUT），带大小/mtime/sha256，用于核对 delivered 证据。",
        "inputSchema": _schema({
            "dir": {"type": "string"},
            "since_minutes": {"type": "number", "default": 120},
            "pattern": {"type": "string"},
        }, []),
    },
    {
        "name": "creo_get_run_status",
        "description": "按 run_id 取完整运行记录（checks/evidence/gate）。",
        "inputSchema": _schema({"run_id": {"type": "string"}}, ["run_id"]),
    },
    {
        "name": "creo_recover",
        "description": "故障恢复：探活 → 诊断（进程树/bridge_report 尾部）→ 可选重启桥页或冷启动 Creo。",
        "inputSchema": _schema({
            "session_id": SID,
            "action": {"type": "string", "enum": ["diagnose", "reload_bridge", "launch_creo"],
                       "default": "diagnose"},
            "wait_s": {"type": "number", "default": 240},
        }, ["session_id"]),
    },
    {
        "name": "creo_close_session",
        "description": "释放会话（不动 Creo 里的模型）。",
        "inputSchema": _schema({"session_id": SID}, ["session_id"]),
    },
    {
        "name": "creo_capabilities",
        "description": "返回能力矩阵：哪些操作 L2 可用、哪些是 L0 缺口、已知限制与门禁表。",
        "inputSchema": _schema({}, []),
    },
]


# ---------------------------------------------------------------- handlers
def h_connect(args):
    run = core.Run("connect", "creo_connect_session", args).start()
    channel = args.get("channel", "creojs")
    if channel != "creojs":
        run.data["channel"] = channel
        run.block("capability_gap",
                  f"通道 {channel} 本机不可用（J-Link 需 JDK17 + J-Link 组件，均未安装）",
                  detail={"backends": catalog.BACKENDS})
        return run.finish()

    allow_launch = args.get("allow_launch", True)
    timeout_s = float(args.get("timeout_s", 300))
    alive = cb.is_alive()
    run.add_evidence("probe", bridge_alive=alive, processes=cb.processes())
    if not alive:
        if not allow_launch:
            run.check("bridge_ok", None, "8790 无响应且 allow_launch=false", required=True)
            run.block("environment_missing", "Creo 桥未就绪 (127.0.0.1:8790)")
            return run.finish()
        run.trace("launch_creo.begin")
        started = cb.launch_creo(wait_s=timeout_s)
        alive = bool(started)
        run.add_evidence("launch", ok=alive, processes=cb.processes())
    run.check("bridge_ok", alive, f"ping 127.0.0.1:8790 → {alive}", required=True)
    if not alive:
        run.block("environment_missing",
                  "Creo 未能在超时内启动；看 logs/bridge_report.jsonl 尾部与 config.pro 是否在 jsbridge 目录")
        return run.finish()

    info = cb.info()
    ver = f"{info.get('creoVersion')}/{info.get('buildCode')}"
    known = ver in catalog.VERIFIED_CREO_VERSIONS
    run.check("version_known", True if known else None,
              f"{ver} {'已验收' if known else '未验收，能力按保守档'}", required=True)
    if not known:
        run.data["limited"] = True
    procs = cb.processes()
    run.check("license_ok", bool(procs.get("nmsd")), "nmsd 进程存在（许可证守护）", required=True)
    run.check("backend_alive", bool(procs.get("xtop")), "xtop 几何内核进程存在")

    sid = (args.get("session_id") or "s-" + uuid.uuid4().hex[:6]).strip()
    SESSIONS[sid] = {
        "id": sid, "channel": channel, "created": core.now_iso(),
        "creo_version": ver, "copies": ["active"], "last_used": core.now_iso(),
    }
    models = []
    try:
        models = cb.list_models().get("models", [])
    except cb.BridgeError as e:
        run.warn("list_models", str(e))
    run.data.update({"session_id": sid, "creo_version": ver, "creo": info,
                     "models": models, "processes": procs})
    return run.finish()


def h_model_info(args):
    run = core.Run("query", "creo_get_model_info", args).start()
    sess = _session(args["session_id"]); _touch(sess)
    model = args["model"]
    want = args.get("sections") or ["params", "mass_props"]

    models = cb.list_models().get("models", [])
    names = {_norm(m.get("name")) for m in models}
    opened = None
    if _norm(model) not in names and os.path.isabs(model or ""):
        if not os.path.isfile(model):
            run.check("model_found", False, f"路径不存在: {model}", required=True)
            return run.finish()
        opened = cb.open_model(model)
        models = cb.list_models().get("models", [])
        names = {_norm(m.get("name")) for m in models}
        run.add_evidence("open", **opened)
    found = _norm(model) in names
    if not found and not opened:
        run.check("model_found", False,
                  f"{_stem(model)} 未打开；先 open 或改用绝对路径", required=True)
        return run.finish()
    run.check("model_found", True, f"已打开模型: {sorted(names)}", required=True)

    data = {"model": _stem(model), "opened": bool(opened), "units": {
        "system": "unknown",
        "note": "Creo.JS 无单位查询 op；体积单位由模板决定，mmns 模板为 mm^3",
    }}
    if "params" in want:
        pr = cb.params(_stem(model))
        data["params"] = pr.get("params", [])
        run.check("params_ok", True, f"{len(data['params'])} 个参数")
    if "mass_props" in want:
        mp = cb.mass_props(_stem(model))
        data["mass_props"] = mp
        run.check("mass_ok", mp.get("volume") is not None,
                  f"volume={mp.get('volume')} mass={mp.get('mass')}")
        run.warn("units_known", "单位未由 API 直接读出，按模板 mmns 假设")
    if "features" in want:
        data["features"] = {"supported": False,
                           "reason": "Creo.JS 未暴露特征树遍历；需 J-Link 或特征参数化"}
        run.warn("features_unsupported", "特征树读取是能力缺口")
    if "bom" in want:
        data["bom"] = {"supported": False, "reason": "需要装配体通道，POC 仅零件"}
    run.data = data
    return run.finish()


def h_set_parameter(args):
    run = core.Run("modify_param", "creo_set_parameter", args).start()
    sess = _session(args["session_id"]); _touch(sess)
    model, name, value = args["model"], args["name"], args["value"]
    if not _write_permission(run, sess, model, args.get("confirm_token")):
        run.block("policy_blocked",
                  f"拒绝原地改动 {_stem(model)}：先 creo_copy_model，或由用户明确授权后传 confirm_token=ALLOW-INPLACE")
        return run.finish()
    if name.upper() == "PTC_MATERIAL_NAME":
        run.check("param_write_ok", False, "PTC_MATERIAL_NAME 不可直接写", required=True)
        run.block("user_action_required", "材料必须走材料库/模板，参数通道只读")
        return run.finish()

    v0 = None
    try:
        v0 = cb.mass_props(_stem(model)).get("volume")
    except cb.BridgeError as e:
        run.warn("pre_volume", f"改动前体积不可读: {e}")

    # 类型判定：显式 type > 已存在参数的 type > 按 Python 值推断。
    # 桥的 brMakeVal 缺省 double，字符串写成 double 会读回 null（E2E 实测）。
    ptype = args.get("type")
    if ptype is None:
        try:
            existing = cb.param_get(_stem(model), name)
            ptype = existing.get("type") if existing.get("type") in _PARAM_TYPES else None
            if ptype:
                run.add_evidence("param_type_reused", name=name, type=ptype)
        except cb.BridgeError:
            ptype = None
    if ptype is None:
        ptype = "string" if isinstance(value, str) else ("bool" if isinstance(value, bool) else "double")

    attempts = [ptype] + ([t for t in _PARAM_TYPES if t != ptype]
                          if args.get("auto_type_fallback", True) else [])
    tried = []
    ok_read = False
    for t in attempts[:2]:  # 至多两次（原类型 + 一种替代），不做盲重试
        res = None
        for retry in range(core.MAX_RETRIES + 1):
            try:
                res = cb.param_set(_stem(model), name, value, type_=t)
                break
            except cb.BridgeError as e:
                if e.kind == "transient" and retry < core.MAX_RETRIES:
                    run.warn("param_set_retry", f"{t} 写入瞬态失败: {e}")
                    time.sleep(5 * (retry + 1))
                    continue
                tried.append({"type": t, "error": str(e), "kind": e.kind})
                break
        if res is None:
            continue
        rb_t = res.get("readback") or {}
        tried.append({"type": t, "readback": rb_t, "created": res.get("created")})
        if _values_equal(value, rb_t.get("value")):
            ok_read = True
            rb = rb_t
            break
    run.add_evidence("param_set", name=name, requested=value, attempts=tried)
    last = tried[-1] if tried else {}
    rb = last.get("readback") or {}
    run.check("param_write_ok", "error" not in last,
              f"{name} 尝试类型 {[t['type'] for t in tried]}", required=True)
    run.check("readback_ok", ok_read,
              f"requested={value!r} readback={rb.get('value')!r} type={rb.get('type')} attempts={tried}",
              required=True)
    if not ok_read:
        run.block("verification_failed", "回读值与写入值不一致")
        return run.finish()

    rg = cb.regen(_stem(model))
    run.add_evidence("regen", **{k: rg.get(k) for k in ("ms", "result")})
    run.check("regen_ok", True, f"regen {rg.get('ms')} ms", required=True)

    v1 = None
    try:
        v1 = cb.mass_props(_stem(model)).get("volume")
    except cb.BridgeError as e:
        run.warn("post_volume", f"改动后体积不可读: {e}")
    run.data.update({"model": _stem(model), "name": name, "value": value,
                     "readback": rb, "volume_before": v0, "volume_after": v1})
    if v0 is not None and v1 is not None:
        run.data["volume_delta"] = v1 - v0
        exp = args.get("expected_volume_delta")
        if exp is None:
            run.warn("volume_delta", f"ΔV={v1 - v0:.6g}（未给期望值，仅记录）")
        else:
            tol = max(1e-6, abs(exp) * 0.005)
            run.check("volume_delta_ok", abs((v1 - v0) - exp) <= tol,
                      f"实际 ΔV={v1 - v0:.6g} 期望={exp:.6g} tol={tol:.3g}")
    return run.finish()


def h_copy(args):
    run = core.Run("copy", "creo_copy_model", args).start()
    sess = _session(args["session_id"]); _touch(sess)
    model, new_name = args["model"], _stem(args["new_name"])
    res = cb.copy_model(_stem(model), new_name)
    run.add_evidence("copy", **{k: res.get(k) for k in ("new", "path", "via")})
    models = cb.list_models().get("models", [])
    names = {_norm(m.get("name")) for m in models}
    run.check("copy_exists", _norm(new_name) in names,
              f"打开模型: {sorted(names)}", required=True)
    if _norm(new_name) in names:
        sess["copies"].append(new_name.lower())
    run.data.update({"model": _stem(model), "new_name": new_name,
                     "opened_models": sorted(names)})
    return run.finish()


def h_create_feature(args):
    run = core.Run("remove_material" if args["kind"] == "cut" else "add_material",
                   "creo_create_feature", args).start()
    sess = _session(args["session_id"]); _touch(sess)
    model, kind = args["model"], args["kind"]
    if not _write_permission(run, sess, model, args.get("confirm_token")):
        run.block("policy_blocked", "拒绝在非副本模型上做布尔操作")
        return run.finish()

    step, cutter_v = _make_geometry(args["geometry"])
    run.check("geometry_closed", True, f"{os.path.basename(step)} volume={cutter_v:.6g}",
              required=True)
    if len(step) > cb.IMPORT_PATH_MAX:
        run.check("path_length_ok", False,
                  f"STEP 路径 {len(step)} 字符 > {cb.IMPORT_PATH_MAX}", required=True)
        run.block("invalid_argument", "STEP 路径过长会触发 XStringTooLong")
        return run.finish()
    run.check("path_length_ok", True, f"{len(step)} ≤ {cb.IMPORT_PATH_MAX} 字符")

    res = cb.import_feature(_stem(model), step, mode=kind.upper())
    run.add_evidence("import", step=step, **{k: res.get(k) for k in
                     ("V0", "V1", "deltaV", "importOk", "regen")})
    run.check("import_ok", res.get("importOk") is True,
              f"importOk={res.get('importOk')} V0={res.get('V0')} V1={res.get('V1')}",
              required=True)
    if res.get("importOk") is not True:
        run.block("verification_failed", "导入特征未成功（importOk!==true）")
        return run.finish()

    dv = None
    v0 = (res.get("V0") or {}).get("volume") if isinstance(res.get("V0"), dict) else res.get("V0")
    v1 = (res.get("V1") or {}).get("volume") if isinstance(res.get("V1"), dict) else res.get("V1")
    if v0 is not None and v1 is not None:
        # 桥的 deltaV 约定是 V0-V1（"去掉了多少材料"）；这里统一用带符号的 V1-V0
        dv = v1 - v0
        run.add_evidence("delta_convention", bridge_deltaV=res.get("deltaV"),
                         signed_dv=dv)
    sign_ok = (dv < 0) if kind == "cut" else (dv > 0)
    run.check("delta_sign", sign_ok, f"signed ΔV={dv} kind={kind}", required=True)

    exp = args.get("expected_delta_volume")
    if exp is not None:
        tol = max(1e-6, abs(exp) * 0.005)
        run.check("delta_expected_ok", abs(dv - exp) <= tol,
                  f"实际={dv:.6g} 期望={exp:.6g} tol={tol:.3g}", required=True)
    else:
        run.check("delta_expected_ok", _inside_cutter_limit(dv, cutter_v),
                  f"|ΔV|={abs(dv):.6g} ≤ cutter={cutter_v:.6g}（物理上限）",
                  required=True)
        run.warn("delta_ratio", f"|ΔV|/cutter = {abs(dv) / cutter_v:.4f}" if cutter_v else "n/a")
    run.data.update({"model": _stem(model), "kind": kind, "step": step,
                     "cutter_volume": cutter_v, "V0": v0, "V1": v1, "deltaV": dv})
    return run.finish()


def h_export(args):
    run = core.Run("export", "creo_export_file", args).start()
    sess = _session(args["session_id"]); _touch(sess)
    model = args["model"]
    stem = _stem(model)
    out = args.get("out_path")
    if not out:
        out = os.path.join(core.OUT_ROOT,
                           f"{stem}_{time.strftime('%H%M%S')}.stp")
    out = os.path.abspath(out).replace("\\", "/")
    core.ensure_dir(os.path.dirname(out))

    before = core.file_facts(out)
    mp = None
    try:
        mp = cb.mass_props(stem)
    except cb.BridgeError as e:
        run.warn("model_volume", f"导出前读不到模型体积: {e}")
    res = cb.export_step(stem, out)
    produced = (res.get("path") or out).replace("\\", "/")
    facts = run.artifact(produced, note="export_step")
    run.add_evidence("export", requested=out, returned=produced,
                     result=res.get("result"))

    fresh = bool(facts) and (before is None or facts["sha256"] != before["sha256"]
                             or facts["mtime"] > before["mtime"])
    run.produced_this_run = True if fresh else False
    run.check("produced_this_run", fresh,
              f"{produced} mtime={facts['mtime_iso'] if facts else 'missing'}", required=True)
    run.check("size_ok", bool(facts) and facts["bytes"] > 0,
              f"{facts['bytes'] if facts else 0} bytes", required=True)
    if not facts:
        run.block("verification_failed", "导出文件不存在")
        return run.finish()

    ocp = core.ocp_check_step(produced)
    run.add_evidence("ocp_readback", **{k: ocp.get(k) for k in
                     ("ok", "closed_solid", "n_solids", "volume")})
    run.check("readback_ok", bool(ocp.get("ok")) and bool(ocp.get("closed_solid", True)),
              f"OCP: {ocp.get('volume')} n_solids={ocp.get('n_solids')}", required=True)
    if mp and mp.get("volume") and ocp.get("ok"):
        err = core.rel_err(ocp.get("volume"), mp["volume"])
        run.data["volume_agreement_pct"] = None if err is None else round(err * 100, 4)
        run.check("volume_agreement", err is not None and err <= 0.005,
                  f"模型={mp['volume']} STEP={ocp.get('volume')} 偏差={err * 100 if err is not None else 'n/a'}%",
                  required=True)
    else:
        run.warn("volume_agreement", "模型体积为 0 或 OCP 回读失败，无法做体积互证（空件导出）")
    run.data.update({"model": stem, "path": produced, "facts": facts,
                     "ocp": ocp, "model_volume": (mp or {}).get("volume")})
    return run.finish()


def h_verify(args):
    run = core.Run("verify", "creo_verify_geometry", args).start()
    _session(args["session_id"])
    path = args["step_path"]
    ocp = core.ocp_check_step(path)
    run.add_evidence("ocp", **{k: ocp.get(k) for k in
                     ("ok", "closed_solid", "n_solids", "volume", "bbox", "error")})
    run.check("step_readable", bool(ocp.get("ok")), str(ocp.get("error", "")), required=True)
    if not ocp.get("ok"):
        run.data["ocp"] = ocp
        return run.finish()
    run.check("closed_solid", bool(ocp.get("closed_solid")),
              f"n_solids={ocp.get('n_solids')}", required=True)
    data = {"step_path": path, "ocp": ocp}
    exp = args.get("expected_volume")
    m = args.get("model")
    if exp is None and m:
        try:
            exp = cb.mass_props(_stem(m)).get("volume")
            data["expected_from"] = "mass_props2"
        except cb.BridgeError as e:
            run.warn("model_volume", str(e))
    if exp:
        tol = float(args.get("tolerance_pct", 0.5)) / 100.0
        err = core.rel_err(ocp.get("volume"), exp)
        data["expected_volume"] = exp
        data["rel_err_pct"] = round(err * 100, 4)
        run.check("volume_match", err <= tol, f"偏差 {err * 100:.4f}% ≤ {tol * 100}%",
                  required=True)
    run.data = data
    return run.finish()


def h_run_check(args):
    run = core.Run("modelcheck", "creo_run_check", args).start()
    _session(args["session_id"])
    stem = _stem(args["model"])
    checks = args.get("checks") or ["modelcheck"]
    results = {}
    for c in checks:
        if c != "modelcheck":
            run.warn("check_skipped", f"{c} 未实现（capability_gap）")
            results[c] = {"supported": False}
            continue
        src = ("var m=S.GetModel('" + stem + ".prt',pfcModelType.MDL_PART);"
               "S.ExecuteModelCheck(m);")
        try:
            r = cb.evaluate(src)
            results[c] = {"ok": True, "eval": r}
            run.check("mc_ok", True, "S.ExecuteModelCheck 已执行")
        except cb.BridgeError as e:
            results[c] = {"ok": False, "error": str(e)}
            run.check("mc_ok", False, str(e), required=True)
            run.block(e.kind, f"ModelCheck 失败: {e}")
    run.data = {"model": stem, "results": results}
    return run.finish()


def h_list_artifacts(args):
    run = core.Run("artifact_query", "creo_list_artifacts", args).start()
    root = args.get("dir") or core.OUT_ROOT
    since = time.time() - float(args.get("since_minutes", 120)) * 60
    pat = (args.get("pattern") or "").lower()
    items = []
    if os.path.isdir(root):
        for dirpath, _dirs, files in os.walk(root):
            for fn in files:
                if pat and pat not in fn.lower():
                    continue
                fp = os.path.join(dirpath, fn)
                try:
                    if os.stat(fp).st_mtime < since:
                        continue
                    f = core.file_facts(fp)
                except OSError:
                    continue
                if f:
                    items.append(f)
    items.sort(key=lambda x: x["mtime"], reverse=True)
    run.check("scan_ok", True, f"{len(items)} 个产物 in {root}")
    run.data = {"root": root, "count": len(items), "items": items[:80]}
    return run.finish()


def h_run_status(args):
    run = core.Run("run_query", "creo_get_run_status", args).start()
    rec = core.load_run(args["run_id"])
    if not rec:
        run.check("run_found", False, f"无此运行记录: {args['run_id']}", required=True)
        run.data = {"run_id": args["run_id"]}
        return run.finish()
    run.check("run_found", True, rec.get("status"))
    run.data = {"record": rec}
    return run.finish()


def h_capabilities(args):
    run = core.Run("catalog_query", "creo_capabilities", args).start()
    run.check("catalog_loaded", True, f"{len(catalog.CAPABILITIES)} capabilities")
    run.data = {
        "backends": catalog.BACKENDS,
        "verified_creo_versions": catalog.VERIFIED_CREO_VERSIONS,
        "capabilities": catalog.CAPABILITIES,
        "operation_routes": catalog.OPERATION_ROUTES,
        "gate_required": catalog.GATE_REQUIRED,
        "error_recovery": catalog.ERROR_RECOVERY,
        "limitations": catalog.LIMITATIONS_14,
        "sessions": [{"id": s["id"], "channel": s["channel"], "created": s["created"],
                      "copies": sorted(s["copies"])} for s in SESSIONS.values()],
    }
    return run.finish()


def h_recover(args):
    run = core.Run("recover", "creo_recover", args).start()
    sess = _session(args["session_id"])
    action = args.get("action", "diagnose")
    procs = cb.processes()
    alive = cb.is_alive()
    diag = {"bridge_alive": alive, "processes": procs,
            "bridge_report_tail": _tail(os.path.join(core.LOG_ROOT, "bridge_report.jsonl"), 6),
            "cmd_file": os.path.isfile(os.path.join(cb.JSBRIDGE_DIR, "cmd.txt"))}
    run.add_evidence("diagnose", **diag)
    if action == "launch_creo" and not alive:
        ok = cb.launch_creo(wait_s=float(args.get("wait_s", 240)))
        diag["launched"] = ok
        alive = ok
    run.check("bridge_ok", alive, f"bridge_alive={alive}", required=True)
    run.data = diag
    if not alive:
        run.block("environment_missing",
                  "桥仍不可用；按方案 §10.3：只杀 parametric/xtop/zbcefr，绝不杀 nmsd")
    return run.finish()


def _tail(path, n):
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()[-n:]
    except OSError:
        return []


def h_close(args):
    run = core.Run("close", "creo_close_session", args).start()
    sid = args["session_id"]
    sess = SESSIONS.pop(sid, None)
    run.check("session_removed", sess is not None, f"session {sid}", required=True)
    run.data = {"session_id": sid, "remaining": list(SESSIONS.keys())}
    return run.finish()


HANDLERS = {
    "creo_connect_session": h_connect,
    "creo_get_model_info": h_model_info,
    "creo_set_parameter": h_set_parameter,
    "creo_copy_model": h_copy,
    "creo_create_feature": h_create_feature,
    "creo_export_file": h_export,
    "creo_verify_geometry": h_verify,
    "creo_run_check": h_run_check,
    "creo_list_artifacts": h_list_artifacts,
    "creo_get_run_status": h_run_status,
    "creo_recover": h_recover,
    "creo_close_session": h_close,
    "creo_capabilities": h_capabilities,
}


def dispatch(name, args):
    fn = HANDLERS.get(name)
    if not fn:
        run = core.Run("unknown", name, args or {}).start()
        run.block("capability_gap", f"未知工具: {name}",
                  detail={"tools": list(HANDLERS)})
        return run.finish()
    try:
        return fn(args or {})
    except cb.BridgeError as e:
        run = core.Run("error", name, args or {}).start()
        run.block(e.kind, str(e), detail=e.detail)
        return run.finish()
    except Exception as e:  # 不吞异常信息，交门禁判 fatal
        run = core.Run("error", name, args or {}).start()
        run.block("fatal", f"{type(e).__name__}: {e}")
        return run.finish()
    finally:
        _save_sessions()
