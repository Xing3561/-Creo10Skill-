"""能力矩阵（capabilities.yaml 的等价物，零依赖写成 Python 常量）。

设计约束（来自可行性方案 §4.3 D6 / §5 / 附录 C）：
- 能力必须分级并锁版本：本机 verified_versions 只有 10.0.0.0/2023073。
- 能力不足就报 capability_gap，不猜、不硬试。
- limitations 是全项目最贵的资产，逐条对应实测教训。
"""

VERIFIED_CREO_VERSIONS = ["Creo 10.0/2023073"]

BACKENDS = {
    "creojs": {
        "kind": "http_js",
        "endpoint": "http://127.0.0.1:8790/api",
        "verified_versions": VERIFIED_CREO_VERSIONS,
        "status": "stable",
    },
    "jlink": {
        "kind": "java_async",
        "requires": ["jlink_component", "jdk17"],
        "verified_versions": [],
        "status": "unavailable",  # 本机未安装 J-Link 组件与 JDK
    },
    "otk": {"kind": "c_dll", "requires": ["protoolkit_sdk", "msvc"], "status": "excluded"},
}

OPERATION_ROUTES = {
    "mass_props":      {"primary": "creojs.mass_props2", "fallback": []},
    "param_write":     {"primary": "creojs.param_set", "fallback": []},
    "feature_cut":     {"primary": "creojs.import_feature", "fallback": ["manual.trail_replay"]},
    "feature_add":     {"primary": "creojs.import_feature", "fallback": ["manual.trail_replay"]},
    "feature_native":  {"primary": "jlink.create_feature", "fallback": []},
    "export_step":     {"primary": "creojs.export_step", "fallback": ["manual.trail_replay"]},
    "export_pdf":      {"primary": "creojs.eval_drawing", "fallback": ["manual.plotter"]},
    "drawing":         {"primary": "creojs.eval_drawing", "fallback": []},
}

CAPABILITIES = {
    "session_attach": {
        "level": "L2", "backend": "creojs.ping/info",
        "note": "仅附着；冷启动走 parametric.bat（config.pro 必须在该目录）",
    },
    "open_model": {
        "level": "L2", "backend": "creojs.open",
        "note": "桥内置 RetrieveModel → RetrieveModelWithOpts 双通道回退，返回 via 字段",
    },
    "copy_model": {"level": "L2", "backend": "creojs.copy_model"},
    "get_mass_properties": {
        "level": "L2", "backend": "creojs.mass_props2",
        "limitations": [
            "裸 GetMassProperty() 在本 build 抛 XToolkitGeneralError in ProSolidMassPropertyGet，只走带密度通道",
            "无材料时 density 默认 1.0，mass 数值无工程意义，只能用 volume",
        ],
    },
    "param_read": {"level": "L2", "backend": "creojs.params"},
    "param_write": {
        "level": "L2", "backend": "creojs.param_set",
        "limitations": [
            "写 PTC_MATERIAL_NAME 抛 XToolkitNotValid（材料必须走材料库）",
            "普通字符串参数（如 PTC_COMMON_NAME）可设",
            "param_set 的 ok 不等于生效，必须回读比对",
        ],
    },
    "regen": {
        "level": "L2", "backend": "creojs.regen",
        "limitations": ["再生返回 0 不代表几何正确，必须配合回读/体积比对"],
    },
    "import_feature": {
        "level": "L2", "backend": "creojs.import_feature",
        "allowed_modes": ["ADD", "CUT"],
        "limitations": [
            "STEP 路径 ≤32 字符（XStringTooLong）→ 放 CREO10_OUT 下且用短名",
            "非水密体会退化成 0.01 mm 薄片 → 导入前必须闭合自检",
            "判据是 importOk===true，不是顶层 ok",
        ],
    },
    "export_step": {
        "level": "L2", "backend": "creojs.export_step",
        "limitations": [
            "ExportIntf3D 把扩展名归一为 .stp（请求 .step 也落成 .stp）",
            "落盘后必须做存在性 + 大小 + 本轮新鲜度 + OCP 回读体积互证",
        ],
    },
    "create_native_feature": {
        "level": "L0", "backend": "pfcFeature",
        "reason": "pfcFeature 创建未在 Creo.JS 暴露（CreateFeature 未实现）",
        "workaround": "外部合成闭合 STEP → import_feature(ADD|CUT)",
    },
    "drawing": {
        "level": "L1", "backend": "creojs.eval_drawing",
        "manual_review_required": True,
        "limitations": ["未在本次 POC 验证；出图必须人工抽检后才可算完成"],
    },
    "modelcheck": {
        "level": "L2", "backend": "creojs.eval → S.ExecuteModelCheck",
        "limitations": ["外部 bat 版 ModelCheck 静默退出，是死路"],
    },
    "pfcIntfNeutral": {
        "level": "L0", "reason": "Creo.JS 未实现 pfcIntfNeutral，STEP 走 pfcIntfStep",
    },
}

# 10 类错误（附录 C）
ERROR_KINDS = [
    "transient", "invalid_argument", "environment_missing", "tool_unavailable",
    "backend_unavailable", "verification_failed", "user_action_required",
    "policy_blocked", "capability_gap", "fatal",
]

# 6 种恢复决策
RECOVERY_DECISIONS = [
    "retry", "fallback_backend", "replan_required", "user_action_required", "block", "fail",
]

ERROR_RECOVERY = {
    "transient":           ("retry", "退避 5/15 s 重试，最多 2 次"),
    "invalid_argument":    ("user_action_required", "参数名/尺寸/路径不合法，先问用户"),
    "environment_missing": ("block", "Creo 未装或未启动，或 config.pro 缺失"),
    "tool_unavailable":    ("replan_required", "该 op 在通道未实现，换路径"),
    "backend_unavailable": ("fallback_backend", "8790 不响应；J-Link 未装则 block"),
    "verification_failed": ("retry", "重试 1 次仍不符则 block"),
    "user_action_required": ("user_action_required", "需要人确认（覆盖/选材料/看图纸）"),
    "policy_blocked":      ("block", "缺 confirm_token 或路径不在白名单"),
    "capability_gap":      ("replan_required", "能力缺口，交还 Agent 重规划"),
    "fatal":               ("fail", "Creo 崩溃/许可证掉线，人工介入"),
}

# 交付门禁：任务类型 → 必须为 True 的检查项（5.4 + 5B.4）
GATE_REQUIRED = {
    # 方案 §5.4 还要求 units_known；Creo.JS 侧无单位查询 op，POC 降级为 WARN
    "query":            ["model_found"],
    "copy":             ["copy_exists"],
    "modify_param":     ["param_write_ok", "readback_ok", "regen_ok"],
    "add_material":     ["import_ok", "delta_sign", "delta_expected_ok"],
    "remove_material":  ["import_ok", "delta_sign", "delta_expected_ok"],
    "export":           ["produced_this_run", "size_ok", "readback_ok"],
    "modelcheck":       ["mc_ok"],
    "drawing":          ["sheet_ok", "text_layer_ok", "manual_review"],
}

# limitations 清单（附录 C 14 条实测教训，供 SKILL 与 tools 直接引用）
LIMITATIONS_14 = [
    "质量属性只用 mass_props2；裸 GetMassProperty() 抛 XToolkitGeneralError",
    "导入 STEP 必须闭合实体，否则退化成 0.01 mm 薄片",
    "CreateFeature 在 Creo.JS 未实现 → 外部合成 STEP + import_feature",
    "pfcIntfNeutral 未实现 → 用 pfcIntfStep",
    "外部 bat 版 ModelCheck 静默退出 → eval 走 S.ExecuteModelCheck",
    "每步查 ok；import_feature 要看 importOk===true",
    "桥死先看 logs/bridge_report.jsonl 尾部（page-loaded 后无 api = 页面没起来）",
    "nmsd.exe 绝不能杀；重启只杀 parametric/xtop/zbcefr 树",
    "import_feature 的 STEP 路径 ≤32 字符（XStringTooLong）",
    "ExportIntf3D 把扩展名归一为 .stp",
    "S.GetModel(name) 需 2 参且不可靠；S.ListModels() 返回 JS 数组",
    "裸 RetrieveModel 抛 XToolkitNotFound → 用 RetrieveModelWithOpts",
    "新件默认 inch；mm 件 = 复制 mmns_part_solid_abs.prt → open → copy_model(new_name)",
    "param_set 写 PTC_MATERIAL_NAME 抛 XToolkitNotValid",
]
