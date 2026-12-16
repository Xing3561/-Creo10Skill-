# Creo 10 自动化（MCP）

把本机 **Creo Parametric 10** 接进 DeepSeek Harness。Agent 通过一组 MCP 工具读写零件：
查质量属性、复制模型、导入实体做加料/减料、改参数并再生、导出 STEP、跑 ModelCheck，
每一步都拿到一份**带验证记录和交付门禁**的回执——而不是一句 `ok: true`。

这个 bundle 不带服务，只挂一行 loader 配置，把 DSH 自带的官方 MCP 客户端
（`@deepseek-ai/dsh-mcp-client`）指向本仓库的 `MCP 服务源码/server.py`（零依赖 stdio 服务）。
工具在 DSH 里显示为 `mcp__creo10__*`。

**注意**：仓库里入库的是模板 `cordis.patch.template.yml`；本 bundle 实际读取的
`cordis.patch.yml` 由 `脚本\install-bundle.ps1 -Repo <仓库路径>` 从模板生成，已被
`.gitignore` 忽略（内含本机路径，请勿提交）。不运行生成脚本直接安装，会因缺少
`cordis.patch.yml` 或占位符未替换而启动失败（`failOnStartupError: true` 会直接报出来）。

## 前提

| 项 | 要求 |
|---|---|
| Creo | Parametric 10，已在 `catalog.VERIFIED_CREO_VERSIONS` 里验证过 `10.0/2023073` |
| 桥 | Creo.JS 内嵌 WebServer 在 `127.0.0.1:8790` 响应；静态页由 `8765` 提供 |
| 配置 | 启动目录里放 `桥与页面/config.pro`（`web_browser_homepage` 指向 8765，模板指向 mmns） |
| 服务 | `MCP 服务源码/server.py`、`creo_bridge.py`、`tools.py`、`core.py`、`catalog.py`、`env.py` |
| 可选 | 带 cadquery/OCP 的 Python（`CREO10_PYTHON`）：几何合成 + STEP 回读互证 |

`connect_session` 带 `allow_launch: true` 时，若 8790 无响应会尝试冷启动 Creo；
否则返回 `environment_missing` 并给出排查指向。

## 工具

| 工具 | 作用 | 主要门禁项 |
|---|---|---|
| `connect_session` | 附着/启动 Creo，建立会话 | — |
| `get_model_info` | 参数、质量属性、模型清单 | `model_found` |
| `copy_model` | 另存副本（原文件不动） | `copy_exists` |
| `set_parameter` | 改参 + 再生，回读核对 | `param_write_ok` + `readback_ok` + `regen_ok` |
| `create_feature` | 导入闭合实体做 `ADD`/`CUT` | `import_ok` + `delta_sign` + `delta_expected_ok` |
| `export_file` | 导出 STEP 并回读核对 | `produced_this_run` + `size_ok` + `readback_ok` |
| `verify_geometry` | OCP 回读：闭合实体、体积、包围盒 | — |
| `run_check` | ModelCheck 评测 | `mc_ok` |
| `list_artifacts` | 列出本轮产物及哈希 | — |
| `get_run_status` | 读某次运行的完整回执 | — |
| `recover` | 桥挂了之后的诊断与重载 | — |
| `capabilities` | 能力矩阵、错误分类、门禁表 | — |
| `close_session` | 释放会话 | — |

## 为什么值得装：回执不是"成功"两个字

每次调用返回同一套信封：

```json
{
  "ok": false, "status": "blocked", "run_id": "r-20261129-221500-a1b2",
  "data": {},
  "verification": [{"name": "readback_ok", "status": "FAIL",
                    "detail": "20 != 25", "required": true}],
  "evidence": [{"kind": "artifact", "path": "...", "bytes": 11483, "sha256": "..."}],
  "gate": {"pass": false, "missing": [], "failed": [{"name": "readback_ok"}]},
  "error": {"kind": "verification_failed", "message": "..."},
  "recovery": {"decision": "retry", "hint": "重试 1 次仍不符则 block"}
}
```

不变式：`completed` 必须有验证记录且没有 required 项失败；顶层 PASS 不得掩盖 required FAIL；
`blocked` 永远向上传播；重试上限 2。导出额外要求产物是**本轮新增**（哈希/mtime），
防止拿旧文件充数。

## 已知限制

- 原生特征（拉伸/旋转）在 Creo.JS 通道**未实现**，只能"外部合成闭合 STEP → 导入加料/减料"。
- 导入的 STEP 路径必须 ≤32 字符（桥的 `XStringTooLong`），工具会生成短名放到 `CREO10_OUT\g\`。
- 非水密体会退化成 0.01 mm 薄片，所以导入前必须闭合自检。
- 新件默认英寸：桥的底层 `create_part` op（工具层未暴露）不读 `config.pro`；公制件走 `copy_model` 复制 `mmns_part_solid_abs.prt`。
- `PTC_MATERIAL_NAME` 不能通过参数写入（`XToolkitNotValid`），材料要走材料库。
- 参数类型缺省按值推断（字符串→string、数值→double），也可显式传 `type`；写成错类型会读回 `null`，
  工具会换型补试一次再判失败。
- 空件（体积 0）导出只做存在性/回读，不做体积互证，记 WARN。
- 出图/PDF 未验证，一律标 `manual_review_required`。
- 写非副本模型需要 `confirm_token=ALLOW-INPLACE`（是显式确认，不是鉴权）。

## 安全

桥与 MCP 服务都**没有鉴权**，只应监听 `127.0.0.1`。桥的 `eval` op 等价于在本机执行任意
Creo.JS，任何能连 8790 的本地进程都能调用它。完整边界与部署清单见仓库 `技能与文档/SECURITY.md`。
