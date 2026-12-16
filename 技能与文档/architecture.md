# 架构与设计取舍

## 1. 为什么是这条链路

目标不是"让 LLM 会点 CAD 按钮"，而是**让每一步都能被证据否决**。所以选了最窄、可脚本化
的通道：

| 方案 | 结论 | 原因 |
|---|---|---|
| J-Link（Java） | 暂不采用 | 需要 JDK + `jlink.jar`，本机没装；启动成本更高 |
| OTK / Toolkit C++ | 不采用 | 需要 SDK + 编译链，POC 性价比低 |
| Creo.JS 内嵌桥 | **采用** | Creo 自带浏览器就能跑；零安装；HTTP 即可驱动 |
| 原生特征 API | 不可用 | Creo.JS 没有暴露 `pfcFeature.CreateFeature` |

Creo.JS 的限制直接决定了工具形态：**没有原生建模特征**，所以"加料/减料"只能是
"外部合成闭合实体 → 导入特征"；参数只能改用户参数、不能驱动几何。

## 2. 分层

```
┌─────────────────────────────────────────────┐
│ Agent（DSH）                                 │  自然语言 ↔ 工具调用
├─────────────────────────────────────────────┤
│ MCP 协议层  MCP 服务源码/server.py                    │  JSON-RPC 2.0 over stdio
├─────────────────────────────────────────────┤
│ 工具层      MCP 服务源码/tools.py                     │  13 个工具：校验→执行→回读→交门禁
├─────────────────────────────────────────────┤
│ 执行核      MCP 服务源码/core.py / MCP 服务源码/catalog.py     │  Run / Check / gate / evidence / 错误分类
├─────────────────────────────────────────────┤
│ 通道        MCP 服务源码/creo_bridge.py               │  HTTP → 127.0.0.1:8790
├─────────────────────────────────────────────┤
│ 桥          桥与页面/web/index.html            │  Creo.JS WebServer + op 分发
├─────────────────────────────────────────────┤
│ CAD         Creo Parametric 10               │
└─────────────────────────────────────────────┘
```

依赖方向严格向下：工具层不认识 Creo.JS，桥不认识"门禁"。

## 3. 执行核不变量

写在 `MCP 服务源码/core.py` 顶部，代码强制：

1. `completed` 必须至少有一条 `verification`，且没有 required 项为 FAIL/BLOCKED；
2. 顶层 PASS 不得覆盖 required FAIL（`gate()` 取"表驱动 required ∪ 运行时 required"）；
3. `blocked` 只向上传播，不降级为 `warn`；
4. 同一失败最多重试 2 次；
5. trace 写失败不中断执行。

`Run` 的状态机：`created → running → completed | blocked | failed`。
`block()` 会同时写 `error` 与 `recovery`，所以 Agent 永远拿得到"下一步该做什么"。

## 4. 门禁表（`MCP 服务源码/catalog.py: GATE_REQUIRED`）

| task_type | required checks |
|---|---|
| `query` | `model_found` |
| `copy` | `copy_exists` |
| `modify_param` | `param_write_ok`、`readback_ok`、`regen_ok` |
| `add_material` / `remove_material` | `import_ok`、`delta_sign`、`delta_expected_ok` |
| `export` | `produced_this_run`、`size_ok`、`readback_ok` |
| `modelcheck` | `mc_ok` |
| `drawing` | `sheet_ok`、`text_layer_ok`、`manual_review` |

`produced_this_run` 是三值：`true/false/null`。**`null` 是 FAIL**——"不知道是不是本轮产出的"
和"不是本轮产出的"一样不能交付。

## 5. 关键取舍

### 5.1 写操作只允许落在副本

`copy_model` 产生副本并登记 `copies`；写入非副本需要 `confirm_token: "ALLOW-INPLACE"`。
代价是不能直接改用户打开的原件，换来"零损伤"这条硬保证。

### 5.2 导入前必须自检几何

Creo 对非水密实体的处理是**静默退化**（变成 0.01 mm 薄片），体积能对上、体积比却错。
所以 `create_feature` 在调桥之前跑 `ocp_probe.py`：至少 1 个 SOLID + `BRepCheck_Analyzer`
通过；失败直接 `geometry_invalid`，不浪费 Creo 的再生时间。

### 5.3 体积互证用两个独立实现

模型侧是 Creo 的 `mass_props2`，文件侧是 OCP 的 `BRepGProp`。两者独立，偏差 >0.5% 说明
导出或单位有问题。实测偏差 0.0%–0.0001%。

### 5.4 参数类型必须"先沿用、再推断、最后补试"

桥的 `brMakeVal` 默认 `double`，字符串参数会被建成 double 并读回 `null`。
`set_parameter` 现在的顺序：显式 `type` → 同名参数已有类型 → 按 Python 值推断 →
回读不符时换一种类型再试一次。这是实测踩出来的，不是设计出来的。

### 5.5 为什么零依赖

MCP server 只用标准库：装 DSH 的机器上不需要额外 `pip install`，也不会因为依赖冲突
在 Agent 启动阶段挂掉。cadquery/OCP 只在"合成几何 + 体检"时需要，用另一个解释器。

## 6. 运行时产物

```
<CREO10_LOG>/
  runs/<run_id>.json(l)     # 每次调用的完整回执 + 分阶段 trace
  mcp_evidence.jsonl        # 全局证据流（追加）
  mcp_sessions.json         # 会话与副本登记（跨进程重建）
  bridge_report.jsonl       # 桥页面回报（由 桥与页面/serve.py 写）
```

## 7. 测试

- `测试/tests.py offline`：11 条门禁不变式（不需要 Creo）
- `测试/tests.py`：再加在线拒绝路径（需要 Creo 桥）
- `测试/test_mcp.py`：MCP 协议冒烟；桥不在时自动 SKIP 在线断言

## 8. 已知的设计债

1. 单会话、单桥；没有并发控制，多 Agent 同时调会互相覆盖。
2. `eval` op 仍在桥上（工具层不暴露），是排障便利与攻击面的交换。
3. 导入特征是"死几何"，没有参数化链路；要参数化只能重建 STEP。
4. 出图完全没做；`drawing` 只是能力矩阵里的占位。
