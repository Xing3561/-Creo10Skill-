# 已知限制

这些不是"以后再修"的 TODO，而是当前实现的硬边界。**别浪费轮次去试**，先看这张表。

## 1. 能力矩阵（`capabilities` 工具原样返回）

| 能力 | 级别 | 说明 |
|---|---|---|
| 附着会话 `session_attach` | L2 | 只附着；冷启动另起 `parametric.bat` |
| 打开模型 `open_model` | L2 | 桥内置 `RetrieveModel` → `RetrieveModelWithOpts` 回退 |
| 复制副本 `copy_model` | L2 | 写操作前提 |
| 质量属性 `get_mass_properties` | L2 | 只走 `mass_props2`（带密度） |
| 读参数 `param_read` | L2 | — |
| 写参数 `param_write` | L2 | 不能写 `PTC_MATERIAL_NAME` |
| 再生 `regen` | L2 | 返回 0 ≠ 几何正确 |
| 导入特征 `import_feature` | L2 | ADD / CUT，要求闭合实体 |
| 导出 STEP `export_step` | L2 | 扩展名强制 `.stp` |
| ModelCheck `modelcheck` | L2 | 只能证明执行成功，拿不到报告正文 |
| **原生特征** `create_native_feature` | **L0** | `pfcFeature.CreateFeature` 未暴露 |
| **出图** `drawing` | **L1** | 未验证，必须人工复核 |
| `pfcIntfNeutral` | **L0** | 走 `pfcIntfStep` |

## 2. 逐条限制

1. 质量属性只用 `mass_props2`；裸 `GetMassProperty()` 在本 build 抛
   `XToolkitGeneralError in ProSolidMassPropertyGet`。
2. 导入 STEP 必须闭合实体，否则 Creo 静默退化成 0.01 mm 薄片（体积能对上，体积比错）。
3. `CreateFeature` 在 Creo.JS 未实现 → 只能"外部合成 STEP + `import_feature`"。
4. `pfcIntfNeutral` 未实现 → STEP 走 `pfcIntfStep`。
5. 外部 bat 版 ModelCheck 静默退出，是死路 → 用 `eval` 调 `S.ExecuteModelCheck`。
6. 每步看 `ok`；`import_feature` 要看 `importOk === true`，不是顶层 `ok`。
7. 桥死先看 `logs/bridge_report.jsonl` 尾部：`page-loaded` 后没有 `api` 行 = 页面没起来。
8. `nmsd.exe` 绝不能杀（许可证守护）；重启只杀 `parametric/xtop/zbcefr` 树。
9. `import_feature` 的 STEP 路径 ≤32 字符（`XStringTooLong`）；服务端自动生成短路径。
10. `ExportIntf3D` 把扩展名归一为 `.stp`（请求 `.step` 也落成 `.stp`）。
11. `S.GetModel(name)` 需两参且不可靠；`S.ListModels()` 返回 JS 数组。
12. 裸 `RetrieveModel` 抛 `XToolkitNotFound` → 用 `RetrieveModelWithOpts`。
13. **新件默认英寸**：桥的 `create_part` 用 `S.CreatePart`，不读 `config.pro` 模板。
    要公制件 = 复制 `mmns_part_solid_abs.prt`（`copy_model`）。
14. `param_set` 写 `PTC_MATERIAL_NAME` 抛 `XToolkitNotValid`；材料必须走材料库。

## 3. 工程层面的限制

- **没有并行**：一个 MCP 进程对应一个桥；同时调多个工具会互相干扰。
- **没有事务**：`create_feature` 失败时，已导入的特征可能留在模型里；靠"只改副本"兜底。
- **没有参数化**：导入特征是死几何，改 `mn/z/β` 不能再生，只能重建 STEP 再导入。
- **没有出图**：工程图未实现。
- **单用户**：桥与静态服务都无鉴权，见 [SECURITY.md](SECURITY.md)。
- **版本敏感**：依赖 PTC 未公开支持的 Creo.JS 接口；小版本升级可能整段失效。

## 4. 实测覆盖范围

在 Creo 10.0 / build 2023073 上验过：

- 13 步链路（连接 → 复制模板 → 加料 → 减料 → 改参 → 再生 → 导出 → 体检 → 收尾）全
  `completed`；
- 字符串/数值参数类型推断；
- 非副本写入被拒（`policy_blocked`）；
- `PTC_MATERIAL_NAME` 写入被门禁判 FAIL；
- 不存在 STEP、超长路径、非法几何的拒绝路径；
- 一个 63 齿斜齿轮的实际导入（207637 mm³，回读偏差 0.0001%）。

**没验过**：装配、钣金、曲面、出图、J-Link、多用户并发、大模型（>100 MB STEP）。
