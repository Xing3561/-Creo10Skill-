# Creo10Skill

把本机 **Creo Parametric 10** 接到 **DeepSeek Harness（DSH）** Agent 的可分享实现：
一个零依赖的 MCP stdio 服务 + Creo.JS 内嵌桥 + 证据/门禁回执 + 可选的 DSH 技能与插件。

> **状态：POC 0.1.0**（单机单用户）。已在 Creo Parametric 10.0 / build 2023073 上实测通过；接口仍可能变化。
>
> ⚠️ **安全前置**：桥没有鉴权、工具不是沙箱、桥页面里的 `eval` 等价于你的 Windows 用户权限。
> 运行前请先读 [技能与文档/SECURITY.md](技能与文档/SECURITY.md)，尤其是"本项目不提供"那一节。
>
> 📦 **仓库定位**：本仓库的 GitHub 名称是 `Creo10Skill`；其中技能目录是
> `技能与文档/`，MCP 服务/桥沿用内部名 `creo10-mcp`，DSH carrier bundle 名为
> `dsh-creo10-mcp`。三者是同一套实现的不同分发形态。

---

## 1. 这是什么、包含什么

本仓库是**完整可安装的源码仓库**，不是压缩包，也不含任何 PTC 专有二进制：

| 组成 | 位置 | 作用 |
|---|---|---|
| DSH 技能（Skill） | `技能与文档/SKILL.md` | 教 Agent 按标准流程用工具、读回执、按 `recovery` 决策、遵守重试上限 |
| MCP 服务 | `MCP 服务源码/server.py` 等 | 零第三方依赖的 stdio JSON-RPC 服务，暴露 13 个工具 |
| 执行核与门禁 | `MCP 服务源码/core.py`、`MCP 服务源码/catalog.py` | `Run / Check / gate / evidence / recovery`，每个调用都有结构化回执 |
| 几何配方与体检 | `几何与验证配方/recipes.py`、`几何与验证配方/verification.py` | 用 cadquery/OCP 合成闭合 STEP、导出前体检、导出后独立回读 |
| Creo.JS 桥 | `桥与页面/serve.py`、`桥与页面/web/index.html`、`桥与页面/config.pro` | 8765 静态页面 + Creo 内嵌浏览器里的 8790 本地桥 |
| DSH carrier bundle | `DSH Bundle/` | 插入一条 `@deepseek-ai/dsh-mcp-client` 配置，把 MCP 挂进 DSH |
| 安装与验证脚本 | `脚本/`、`测试/` | `根目录/install.ps1` 生成 bundle 配置与复制技能；起桥、13 步端到端链路、离线/在线测试 |
| 文档与社区文件 | `技能与文档/`、`GitHub 配置/`、`README.md`、`LICENSE` | 安装、架构、工具参考、限制、贡献、安全策略与变更记录 |

**需要自备（不随仓库分发）**：Creo Parametric 10 正版许可、DeepSeek Harness 客户端、
PTC 的 `creojs.js` 运行时库（从你自己的 Creo 安装目录复制）、Python 与 cadquery/OCP。

## 2. 它解决什么问题

LLM Agent 会"很自信地宣布成功"，而 CAD 操作的失败往往是静默的：
导入一个非水密 STEP，Creo 会悄悄退化成 0.01 mm 薄片；参数写错类型，回读得到 `null`；
导出的是上一次的旧文件。自然语言总结完全看不出来。

所以这里每个工具都返回**结构化回执**（示例）：

```json
{
  "ok": false,
  "status": "blocked",
  "run_id": "r-20261129-220938-23de",
  "verification": [
    {"name": "param_write_ok", "status": "PASS", "required": true, "detail": "created=True"},
    {"name": "readback_ok", "status": "FAIL", "required": true,
     "detail": "requested='chain-ok' readback=None type=double"}
  ],
  "gate": {"pass": false, "required": ["param_write_ok", "readback_ok", "regen_ok"],
           "missing": ["regen_ok"], "failed": [{"name": "readback_ok"}]},
  "error": {"kind": "verification_failed", "message": "参数回读不一致"},
  "recovery": {"decision": "retry", "hint": "同参数重试一次；仍失败则停"},
  "trace": "<CREO10_LOG>/runs/r-20261129-220938-23de.jsonl"
}
```

规则写在执行核里（`MCP 服务源码/core.py`），Agent 绕不过去：

1. `completed` 必须有验证记录，且没有 required 项为 FAIL/BLOCKED；
2. 顶层 `ok: true` 不能覆盖 required FAIL；
3. `blocked` 只向上传播，不降级成警告；
4. 同一个失败最多重试 2 次；
5. 证据写盘失败不阻塞执行（但会体现在回执里）。

## 3. 主要能力

- 查模型参数、质量属性（`mass_props2`）与体积；
- **复制副本后再写**（Save a Copy 语义），默认不碰原件；
- 用闭合 STEP 做加料（ADD）/减料（CUT），支持几何配方 `cylinder`、`box`、`ring`，或引用已有 `step_file`；
- 改参数 → 再生 → 回读类型/数值核对；支持 `double/string/int/bool` 类型沿用/推断；
- 导出 STEP，校验**本轮新增**、大小、sha256，并用 OCP 独立回读体积互证；
- 独立几何体检（闭合性、solid 数量、体积、包围盒）；
- ModelCheck 可执行性检查（只回计数，拿不到报告正文）；
- 运行时故障诊断与恢复（探活/进程树/桥页面重载/冷启动）；
- 可用 `--help` 式 CLI（`MCP 服务源码/run_tool.py`）脱离 DSH 排障。

## 4. 架构

```
Agent (DSH)
   │  stdio JSON-RPC (MCP)
   ▼
MCP 服务源码/server.py ──► MCP 服务源码/tools.py ──► MCP 服务源码/core.py（Run/Check/gate/evidence）
   │                                   │
   │                                   └─► MCP 服务源码/catalog.py（能力矩阵/错误分类/门禁表）
   ▼
MCP 服务源码/creo_bridge.py ──HTTP──► 127.0.0.1:8790（Creo.JS 桥页面里的 WebServer）
                                     │
                                     ▼
                              Creo 10 零件
```

桥有两个进程外依赖，都在 `桥与页面/`：

- `桥与页面/serve.py`：8765 静态服务（托管桥页面，供 Creo 内嵌浏览器加载）；
- `桥与页面/web/index.html`：桥页面，定义 `op` 协议（`pillar`、`param_set`、`import_feature`、`export_step` …）。

> `桥与页面/web/creojs.js` 是 PTC 的运行时库，**不在本仓库**。运行前从你自己的 Creo 安装目录复制到
> `桥与页面/web/creojs.js`；路径与步骤见 [安装指南](技能与文档/installation.md)。
> 本仓库的 `.gitignore` 已忽略该文件。

更详细的设计取舍见 [技能与文档/architecture.md](技能与文档/architecture.md)。

## 5. 环境要求

| 项 | 要求 |
|---|---|
| 操作系统 | Windows（Creo 10 宿主所在机器） |
| CAD | Creo Parametric 10，商业许可自备；实测 `10.0 / build 2023073` |
| Agent 宿主 | DeepSeek Harness（DSH）客户端，已安装并能加载本地 bundle |
| MCP 服务运行环境 | Python 3.8+，只用标准库（CI 覆盖 3.10 / 3.12） |
| 几何配方/体检 | 带 `cadquery==2.8.0`（含 `cadquery-ocp`）的 Python，建议 3.10–3.12 venv；下载体积较大 |
| PTC 运行时 | 从本机 Creo 安装目录复制 `creojs.js`，不由本仓库分发 |
| 网络 | 全链路只绑定 `127.0.0.1`（8765 / 8790），不用外网；Agent 本身会联模型服务商 |

## 6. 安装

### 6.1 一键安装助手（推荐）

下载/克隆本仓库到任意**纯英文、无空格**路径后：

```powershell
powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1               # 生成 bundle 配置 + 复制技能
powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1 -WithGeometryDeps  # 另外创建 .venv 并安装 cadquery/OCP
```

`根目录/install.ps1` 只写本仓库内生成的 `DSH Bundle\cordis.patch.yml`（已忽略、勿提交）和
`%USERPROFILE%\.dsh\skills\creo10-automation\SKILL.md`。它**不会**启动 Creo、改 `config.pro` 或替你执行
DSH 的 `install_bundle`。支持 `-Python`、`-SkillDir`、`-Repo`、`-SkipBundle`、`-SkipSkill`。

### 6.2 完整步骤

完整安装（含起桥、加载到 Creo、挂进 DSH、手工安装方式与排障）见
[技能与文档/installation.md](技能与文档/installation.md)。最短路径：

```powershell
# 0) 先读 技能与文档/SECURITY.md

# 1) 建带 cadquery/OCP 的解释器（或 根目录\install.ps1 -WithGeometryDeps）
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r 根目录\requirements.txt

# 2) 从你的 Creo 安装目录复制 PTC 的 creojs.js 到 桥与页面\web\creojs.js（不提交）

# 3) 起 8765 静态服务，用含 桥与页面\config.pro 内容的启动目录启动 Creo，确认 8790 ping
powershell -ExecutionPolicy Bypass -File 脚本\start-bridge.ps1 -Repo "<仓库绝对路径>"

# 4) 端到端链路（不经过 DSH）
powershell -ExecutionPolicy Bypass -File 脚本\run-chain.ps1 -Repo "<仓库绝对路径>"

# 5) 生成 bundle 配置并在 DSH 中安装（plugin_manager 由 Agent/DSH 执行）
powershell -ExecutionPolicy Bypass -File 脚本\install-bundle.ps1 -Repo "<仓库绝对路径>"
# plugin_manager(action="install_bundle", target="<仓库绝对路径>\DSH Bundle")
```

装好后工具以 `mcp__creo10__<name>` 出现（共 13 个）。技能可把 `技能与文档\SKILL.md` 手动复制到
`%USERPROFILE%\.dsh\skills\creo10-automation\SKILL.md`（`根目录\install.ps1` 已代劳）。

## 7. 配置

所有路径与地址走环境变量，缺省值就是"仓库即工作目录"（见 `MCP 服务源码/env.py`）：

| 变量 | 作用 | 缺省 |
|---|---|---|
| `CREO10_ROOT` | 工作根 | 仓库根 |
| `CREO10_OUT` | 产物目录 | `<ROOT>\out` |
| `CREO10_LOG` | 日志/证据 | `<ROOT>\logs` |
| `CREO10_JSBRIDGE` | 桥脚本目录（`config.pro` 在此） | `<ROOT>\桥与页面` |
| `CREO10_KERNEL` | `recipes.py` / `verification.py` 所在 | `<ROOT>\几何与验证配方` |
| `CREO10_PYTHON` | cadquery 解释器 | `<ROOT>\.venv\Scripts\python.exe`（存在时）否则当前解释器 |
| `CREO10_BRIDGE_URL` | 桥地址 | `http://127.0.0.1:8790/api` |
| `CREO10_STATIC_URL` | 静态页地址 | `http://127.0.0.1:8765/index.html` |
| `CREO10_PARAM_BAT` / `CREO10_TEMPLATE` | 启动器 / 公制模板 | 在 Program Files\PTC 下自动探测，可覆盖 |

`几何与验证配方/` 里已有 `recipes.py` 与 `verification.py`，默认即可用；仓库外的配方目录用
`CREO10_KERNEL` 指过去。桥的 `serve.py` 还读取 `CREO10_WEB`、`CREO10_CREOJS_ASSETS`、
`CREO10_BRIDGE_LOG`、`CREO10_BRIDGE_CMD`、`CREO10_ROOT`（细节见安装指南）。

## 8. 使用方式

### 8.1 在 DSH 中使用 Skill 与 MCP 工具

技能安装并被 DSH 加载后，向 Agent 提出任务即可，例如"把这个零件打一个 Φ20 通孔，
导出 STEP 并体检"。技能会要求 Agent 按以下流程和三条铁律执行：

```
connect_session → get_model_info → copy_model → create_feature / set_parameter
→ export_file → verify_geometry → close_session
```

三条铁律：**先复制再改**；**只看 `status=completed` 与 `verification[]`，按 `recovery.decision` 走**；
**同一个失败最多重试 2 次**。

典型工具参数示例（MCP 工具名去掉 `mcp__creo10__` 前缀）：

```jsonc
// create_feature：在副本上打 Φ20 通孔（减料）
{"session_id":"s-xxxxxx","model":"poc_base_xxxx","kind":"cut",
 "geometry":{"type":"cylinder","radius":10,"height":40,"center":[0,0,10]},
 "expected_delta_volume":-6283.185}

// create_feature：加 100×60×20 凸台（加料）
{"session_id":"s-xxxxxx","model":"poc_base_xxxx","kind":"add",
 "geometry":{"type":"box","length":100,"width":60,"height":20,"center":[0,0,10]},
 "expected_delta_volume":120000}

// export_file：导出后看回执里的 produced_this_run / readback_ok
{"session_id":"s-xxxxxx","model":"poc_base_xxxx","out_path":"<CREO10_OUT>/x.stp"}
```

新件请 `copy_model(model="mmns_part_solid_abs", new_name=...)` 复制公制模板；不要依赖桥的
底层 `create_part` op（工具层未暴露，建出来是英寸件）。

### 8.2 命令行（不经过 DSH，用于排障与取证）

```powershell
python MCP 服务源码\run_tool.py list
python MCP 服务源码\run_tool.py call creo_capabilities "{}"
python MCP 服务源码\run_tool.py chain
```

每次调用的完整回执与 trace 落在 `CREO10_LOG\runs\`，全局证据追加到 `mcp_evidence.jsonl`。

## 9. 工具一览（13 个）

| 工具（MCP 下为 `mcp__creo10__*`） | 作用 | 关键门禁 |
|---|---|---|
| `connect_session` | 附着/冷启动 Creo，拿 `session_id` | 版本已知、桥可达 |
| `get_model_info` | 参数、质量属性、体积、特征/BOM | `model_found` |
| `copy_model` | 复制副本（写操作的前提） | `copy_exists` |
| `create_feature` | 导入闭合 STEP 做加料/减料 | `import_ok`、`delta_sign`、`delta_expected_ok` |
| `set_parameter` | 写参数 + 再生 + 回读 | `param_write_ok`、`readback_ok`、`regen_ok` |
| `export_file` | 导出 STEP | `produced_this_run`、`size_ok`、`readback_ok` |
| `verify_geometry` | OCP 独立体检（闭合性/体积/包围盒） | 与模型体积偏差 ≤0.5% |
| `run_check` | ModelCheck | `mc_ok` |
| `list_artifacts` | 产物清单（sha256/mtime） | — |
| `get_run_status` | 按 `run_id` 取完整记录 | — |
| `recover` | 探活/诊断/重载桥/冷启动 | — |
| `close_session` | 释放会话 | — |
| `capabilities` | 能力矩阵（L0/L1/L2）与门禁表 | — |

参数、回执字段与 `recovery.decision` 决策表见 [技能与文档/tool-reference.md](技能与文档/tool-reference.md)。

## 10. 实测证据（历史记录）

在 Creo 10.0 / build 2023073 上验过（2026-11-29 记录，属历史实测；本仓库发布打包时未重新启动 Creo 做在线实测）：

| 项 | 值 |
|---|---|
| 链路 | 13/13 步 `completed`，约 17–19 s（不含冷启动） |
| 加料 | 100×60×20 方块：V0=0 → V1=120000.0 mm³ |
| 减料 | Φ20 通孔：ΔV=−6283.185307179607（=π·10²·20） |
| 导出 | STEP 约 11.5 KB（不同运行 11484/11485 B），sha256 校验，`produced_this_run=true` |
| 互证 | OCP 回读 113716.8146928204 mm³，与模型偏差 0.0% |
| 齿轮案例 | 63 齿斜齿轮（mn2/β12°/x−0.33）导入后 207637 mm³，回读偏差 0.0001% |

**未验证**：装配、钣金、曲面、出图、J-Link、多用户并发、大于 100 MB 的 STEP。

## 11. 验证

离线即可运行（不需要 Creo、不需要 cadquery）：

```powershell
python 测试\tests.py offline     # 11 项门禁不变式
python 测试\test_mcp.py          # 9 项 MCP stdio 协议冒烟；无桥时在线断言自动 SKIP
python -m compileall -q "MCP 服务源码" "测试" "桥与页面" "脚本" "几何与验证配方"
python -m pip install pyyaml          # 仅仓库自检脚本需要；MCP 服务本身零第三方依赖
python 脚本\check-repo.py          # 必备文件 / JSON / YAML / Markdown 相对链接 / 脱敏检查
```

本次发布前在本仓库实际执行的结果：

- `测试\tests.py offline`：**11/11 passed**，退出码 0；
- `测试\test_mcp.py`：**9/9 passed**，退出码 0（无 Creo 桥时 `connect_session` 的在线断言按设计 SKIP，其余协议断言通过）；
- `compileall`：`src`、`vendor`、`bridge` 编译通过，退出码 0；
- `脚本\check-repo.py`：必备文件 43 项、JSON 3 个、YAML 6 个、Markdown 相对链接 25 条全部通过，敏感信息/本机私有路径扫描通过；
- 5 个 `.ps1` 脚本在 Windows PowerShell 5.1 下语法解析通过；`根目录\install.ps1 -SkipBundle`、`脚本\install-bundle.ps1` 与 `脚本\start-bridge.ps1` 在临时副本中实测通过（未改动本机已有 DSH 配置）。

以上是**离线验证**结果；需要 Creo 10 与本机 Creo.JS 桥的在线链路（`run-chain.ps1`、8765/8790 联调）未在发布前重新执行。

修改后请在本地跑一遍离线测试与语法检查再提 PR；CI 也会在 Windows + Python 3.10/3.12 上运行
离线门禁与 MCP 冒烟（见 `GitHub 配置/workflows/ci.yml`）。在线链路测试需要本机 Creo 10，不在 GitHub CI 中运行。

## 12. 已知限制

- **不能建原生特征**（拉伸/旋转/扫描）：Creo.JS 未暴露 `pfcFeature.CreateFeature`，
  只能"外部合成闭合 STEP → 导入特征"。导入的是死几何，改驱动参数不会重新生成齿形等特征，只能重建 STEP。
- **`PTC_MATERIAL_NAME` 写不进去**；无材料时 `mass` 按密度 1.0 计算，没有工程意义，只看 `volume`。
- 单会话、单桥；没有并发控制和事务，并发调用会互相干扰；`create_feature` 失败时已导入的特征可能残留在副本里。
- STEP 导入路径 ≤32 字符（桥的 `XStringTooLong` 硬限制），工具会自动生成短路径。
- 出图/PDF 未实现或未验证（标 L1，必须人工复核）；J-Link 通道未实现；ModelCheck 只证明执行成功，拿不到报告正文。
- 质量属性只走 `mass_props2`；`GetMassProperty()` 在当前 build 会抛错。
- 桥依赖 PTC 未公开支持的 Creo.JS 接口，Creo 小版本升级可能失效。
- 没有安全审计、没有 SLA；这是 POC，不是生产级产品。

完整清单与"别浪费轮次去试"的事项见 [技能与文档/limitations.md](技能与文档/limitations.md)。

## 13. 目录结构

```
Creo10Skill/
├── README.md / LICENSE / .gitignore   # 根目录只保留这三个文件
├── 根目录/                            # .editorconfig / .gitattributes（参考配置） / install.ps1 / requirements.txt
├── GitHub 配置/                       # Issue/PR 模板、CI 工作流、Dependabot
├── 技能与文档/                        # SKILL.md + installation / architecture / limitations / tool-reference
│                                      #   + CONTRIBUTING / CODE_OF_CONDUCT / SECURITY / CHANGELOG
├── MCP 服务源码/                      # MCP server + 工具 + 执行核 + 桥客户端（零依赖）
├── 测试/                              # 离线门禁不变式 + 在线拒绝路径 + MCP 协议冒烟
├── 几何与验证配方/                    # recipes.py（几何配方）、verification.py（STEP 体检）
├── 桥与页面/                          # 8765 静态服务、桥页面、config.pro 样例
├── DSH Bundle/                        # DSH carrier bundle（模板 + 生成物不入库）
└── 脚本/                              # 解释器探测、起桥、跑链路、生成 bundle 配置、仓库自检
```

为满足“根目录只保留三个文件”，`.editorconfig` 与 `.gitattributes` 作为参考配置放在 `根目录/`，
不会在根目录自动生效；如本地需要启用，可临时复制到根目录，但不要把多出的根目录文件提交或发布。
同理，`GitHub 配置/` 按分类命名保存 workflow、Dependabot 与 Issue/PR 模板；GitHub 只自动识别仓库的
`.github/`。若要让 Actions、Issue 模板和 Dependabot 真正生效，请把 `GitHub 配置/` 里的内容复制到
仓库的 `.github/`（保持 `workflows/`、`ISSUE_TEMPLATE/` 等子结构不变）；不复制也不影响本地使用脚本与 MCP 服务。

## 14. 安全

**先读 [技能与文档/SECURITY.md](技能与文档/SECURITY.md)。** 一句话版本：

- 桥无鉴权、无沙箱，等价于你的 Windows 账户权限；桥页面的 `eval` 是任意 Creo.JS 代码执行入口；
- 只在**本机单用户**、**专用（非管理员）账户**、**防火墙阻断 8790/8765 入站**的前提下使用；
- 不要导入来源不明的 STEP；不要让 Agent 无人工复核地写你的正式模型；
- 工具回执（含绝对路径）会经 Agent 发给模型服务商，可能含敏感文件名；
- 本仓库不收集遥测、不自动上传；`桥与页面/web/creojs.js` 等 PTC 运行时文件不要提交或再分发。

漏洞请通过 GitHub 的 **Security → Advisories → Report a vulnerability** 私下报告，不要公开开 issue。

## 15. 参与贡献与许可

- 贡献指南：[技能与文档/CONTRIBUTING.md](技能与文档/CONTRIBUTING.md)；行为准则：[技能与文档/CODE_OF_CONDUCT.md](技能与文档/CODE_OF_CONDUCT.md)；
  变更记录：[技能与文档/CHANGELOG.md](技能与文档/CHANGELOG.md)。
- 本项目以 **MIT License** 发布，见 [LICENSE](LICENSE)。提交 PR 即表示同意以同一许可证贡献。
- 第三方组件：cadquery（Apache-2.0）、**OCP/OCCT（LGPL-2.1，注意合规）**、DeepSeek Harness 与
  `@deepseek-ai/dsh-mcp-client`（由 DSH 提供）。它们不随本仓库打包；详见 [技能与文档/SECURITY.md](技能与文档/SECURITY.md) 第 7 节。
- **免责声明**：本工具按 MIT "AS IS" 提供，不附带任何担保；`gate` 只证明"体积变化与期望一致、
  导出件可回读"等事实，**不替代工程评审**。使用本工具操作 Creo 可能导致会话崩溃或未保存的模型丢失，
  请先备份并只在副本上操作。Creo 是 PTC 的商业产品，本项目与 PTC 无关联、未获其背书。

---

## English overview

**Creo10Skill** is a proof-of-concept toolkit that connects a local **Creo Parametric 10** installation
to a **DeepSeek Harness** agent via a zero-dependency stdio MCP server and a Creo.JS in-page bridge.
It ships an agent skill (`creo10-automation`), an optional DSH carrier bundle, geometry recipes built on
cadquery/OCP, and a receipt/gate model in which every tool call returns structured verification,
evidence and a recovery decision. Writes are only allowed on session copies (`copy_model`) unless the
caller explicitly confirms an in-place change. No PTC binaries are included: you must supply your own
licensed Creo 10 installation, DSH client, and the `creojs.js` runtime copied from your Creo install.
The toolkit is Windows-only, single-user, has no authentication or sandbox, and is provided
**AS IS** under the MIT License. See [技能与文档/SECURITY.md](技能与文档/SECURITY.md), [技能与文档/installation.md](技能与文档/installation.md),
and [技能与文档/limitations.md](技能与文档/limitations.md) before use.
