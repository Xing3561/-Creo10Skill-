# 工具参考

所有工具返回同一个 envelope（实现见 `MCP 服务源码/core.py: Run.envelope`）。对外名字去掉内部
`creo_` 前缀：MCP 侧是 `mcp__creo10__<name>`（如 `mcp__creo10__create_feature`）。

## 回执结构

| 字段 | 含义 |
|---|---|
| `ok` | `status == "completed"` 的简写，**不要**单独拿它当结论 |
| `status` | `completed` / `blocked` / `failed` |
| `run_id` | 本次调用 id，可用于 `get_run_status` |
| `data` | 工具自身结果（体积、参数、路径…） |
| `verification[]` | 每条检查：`{name, status: PASS/WARN/FAIL/BLOCKED, required, detail}` |
| `gate` | `{pass, required[], missing[], failed[]}`：required 里缺项或非 PASS 即不通过 |
| `produced_this_run` | `true/false/null`。`false`/`null` 的产物**不算交付** |
| `error` | `{kind, message, detail}`，`kind` 见下表 |
| `recovery` | `{decision, hint}`，Agent 必须按它决策 |
| `evidence[]` | 产物事实：路径、字节数、mtime、sha256 |
| `trace` | 本次运行的 jsonl 路径 |

## 错误类型与恢复决策

| `error.kind` | 典型场景 | `recovery.decision` |
|---|---|---|
| `environment_missing` | 桥不通、Creo 没起、venv 不在 | `block` |
| `backend_unavailable` | 8790 无响应 / 页面没加载 | `retry` |
| `transient` | 请求超时 | `retry` |
| `capability_gap` | 要原生特征、要出图 | `replan_required` |
| `policy_blocked` | 写非副本且没给 `ALLOW-INPLACE` | `user_action_required` |
| `invalid_argument` | 参数错、路径 >32 字符、模型不存在 | `block` |
| `verification_failed` | 回读不一致、体积对不上、导出不可回读 | `retry` |
| `geometry_invalid` | STEP 不闭合/0 实体 | `replan_required` |
| `license_or_crash` | Creo 崩溃、许可掉线 | `fail` |
| `tool_unavailable` | 桥不认这个 op | `block` |

规则：同一个失败最多重试 2 次（`MAX_RETRIES=2`），第 3 次必须停。

## 工具

### `connect_session`

附着本机桥；`allow_launch=true` 时桥不通会冷启动 Creo（约 40–60 s）。

| 参数 | 类型 | 说明 |
|---|---|---|
| `session_id` | string | 自定义名字，缺省自动生成 |
| `channel` | string | 目前只有 `creojs`；`jlink` 返回 `capability_gap` |
| `allow_launch` | boolean | 是否允许冷启动 |
| `timeout_s` | number | 冷启动最长等待 |

返回：`session_id`、`creo_version`、`models`、`alive`。

### `get_model_info`

| 参数 | 类型 | 说明 |
|---|---|---|
| `session_id` | string | 必填 |
| `model` | string | 名字（可带 `.prt`）或绝对路径 |
| `sections` | string[] | `params` / `mass_props` / `features` / `bom` |

门禁：`model_found`。模型未打开时传绝对路径会先打开再读。

### `copy_model`

| 参数 | 类型 | 说明 |
|---|---|---|
| `model` | string | 源模型 |
| `new_name` | string | 副本名（不需要扩展名） |

语义是 Save a Copy（`CopyAndRetrieve`），原模型不动；副本登记进当前 session 的
`copies`，之后对它的写入才被允许。**这是所有写操作的前置条件。**

> 建公制件要复制 `mmns_part_solid_abs`：桥的 `create_part` 用 `S.CreatePart`，
> **不读** `config.pro` 的模板，建出来是英寸件。

### `create_feature`

| 参数 | 类型 | 说明 |
|---|---|---|
| `model` | string | 必须是本会话副本 |
| `kind` | `add` \| `cut` | 加料 / 减料 |
| `geometry` | object | 见下 |
| `expected_delta_volume` | number | 期望的带符号 ΔV；缺省时用 cutter 体积做物理上限 |
| `confirm_token` | string | 非副本时才需要 `ALLOW-INPLACE` |

`geometry.type`：

| type | 参数 |
|---|---|
| `cylinder` | `radius`, `height`, `center:[x,y,z]` |
| `box` | `length`, `width`, `height`, `center` |
| `ring` | `count`, `radius`（分布圆半径）, `hole_radius`, `height`, `center` |
| `step_file` | `path`（必须已存在且为闭合实体） |

服务端用 cadquery 合成几何 → `ocp_probe` 自检（1 个 solid、拓扑有效）→ 短路径喂桥
（桥的 STEP 路径 ≤32 字符）。门禁：`import_ok`、`delta_sign`、`delta_expected_ok`。

> 桥返回的 `deltaV` 是 `V0 - V1`（去掉的材料量），工具层已归一成带符号的 `V1 - V0`。

### `set_parameter`

| 参数 | 类型 | 说明 |
|---|---|---|
| `name` | string | 参数名 |
| `value` | string \| number | 值 |
| `type` | `double` \| `string` \| `bool` \| `int` | 缺省：沿用同名参数已有类型 → 按值推断 |
| `expected_volume_delta` | number | 再生后体积变化，用于互证 |
| `confirm_token` | string | 同上 |

流程：读基线体积 → 写参 → 回读 → 再生 → 再读体积。类型不符时会自动换一种类型补试一次。
门禁：`param_write_ok`、`readback_ok`、`regen_ok`。

`PTC_MATERIAL_NAME` 会失败（`XToolkitNotValid`），材料只能走材料库。

### `export_file`

| 参数 | 类型 | 说明 |
|---|---|---|
| `model` | string | 必填 |
| `out_path` | string | 缺省 `<CREO10_OUT>/<stem>_<ts>.stp`；扩展名会被归一为 `.stp` |

门禁：`produced_this_run`（true/false/null，null 按 FAIL）、`size_ok`、
`readback_ok`（OCP 回读）、`volume_agreement`（有模型体积时，偏差 ≤0.5%）。

### `verify_geometry`

| 参数 | 类型 | 说明 |
|---|---|---|
| `step_path` | string | 必填 |
| `model` | string | 提供则与模型体积互证 |
| `expected_volume` | number | 直接给期望值 |
| `tolerance_pct` | number | 默认 0.5 |

返回：`n_solids`、`closed_solid`、`valid`、`volume`、`area`、`bbox`。

### `run_check`

| 参数 | 类型 | 说明 |
|---|---|---|
| `checks` | string[] | 目前支持 `modelcheck` |

调用 `S.ExecuteModelCheck`。Creo.JS 不回传报告正文，所以只能证明"执行成功"，
不能代替你看报告。

### `list_artifacts`

| 参数 | 说明 |
|---|---|
| `dir` | 默认 `CREO10_OUT` |
| `since_minutes` | 只看最近 N 分钟修改的文件 |
| `pattern` | 文件名通配 |

每项含 `size`、`mtime`、`sha256`——**交付前用它核对"这个文件是不是本轮产出的"**。

### `get_run_status`

按 `run_id` 读 `logs/runs/<run_id>.json`。用于复核 Agent 的转述。

### `recover`

| 参数 | 说明 |
|---|---|
| `action` | `diagnose`（默认）/ `reload_bridge` / `launch_creo` |
| `wait_s` | 冷启动等待 |

`diagnose` 返回进程树（parametric/xtop/nmsd/zbcefr）与 `bridge_report.jsonl` 尾部。
**永远不要杀 `nmsd.exe`**（许可证守护）。

### `close_session`

只释放会话记录，不动 Creo 里的模型。

### `capabilities`

返回能力矩阵：`L2`（已实测）/ `L1`（需人工复核）/ `L0`（缺口）、错误类型、恢复决策、
门禁表、已知限制。用它回答"能不能做 X"，而不是猜。
