# 变更记录（Changelog）

本项目的显著变更都记录在此文件。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [Unreleased]

- 欢迎通过 Issue / PR 提出改进；计划中的事项见仓库 Issues。
- 仓库文件归类整理：根目录只保留 `.gitignore`、`README.md`、`LICENSE`；
  `根目录/` 放 EditorConfig、Git 属性参考配置、`install.ps1` 与 `requirements.txt`；
  `技能与文档/` 放 `SKILL.md` 与全部中文文档；`GitHub 配置/`、`DSH Bundle/`、`脚本/`、`桥与页面/`、
  `MCP 服务源码/`、`测试/`、`几何与验证配方/` 分别收纳对应文件，安装命令与文档链接同步更新。

## [0.1.0] - 2026-12-16

首个公开的 GitHub 仓库版本（POC，单机单用户）。

### Added

- MCP stdio 服务（`MCP 服务源码/server.py`）与 13 个工具：`connect_session`、`get_model_info`、
  `set_parameter`、`copy_model`、`create_feature`、`export_file`、`verify_geometry`、`run_check`、
  `list_artifacts`、`get_run_status`、`recover`、`close_session`、`capabilities`。
- 执行核与交付门禁：验证记录、required 检查、`gate`、证据、错误分类、`recovery.decision`；
  规则包括 `completed` 必须有验证且无 required 失败、重试上限 2 次、导出必须是本轮新增产物。
- 写操作只允许落在会话副本的默认策略，以及对非副本写入的显式 `confirm_token: "ALLOW-INPLACE"`。
- Creo.JS 内嵌桥页面与 8765 静态服务、`config.pro` 样例；支持质量属性、参数读写、导入特征
  ADD/CUT、STEP 导出、ModelCheck 执行、桥页面重载与冷启动恢复。
- `几何与验证配方/recipes.py` 与 `几何与验证配方/verification.py`：cadquery 几何配方（cylinder / box / ring）、
  STEP 闭合实体体检、体积/减料预测，以及 `根目录/requirements.txt`（`cadquery==2.8.0`）。
- DSH carrier bundle `DSH Bundle/`（`@deepseek-ai/dsh-mcp-client`，工具命名空间 `mcp__creo10__`）；
  入库配置模板 `cordis.patch.template.yml`，由脚本生成含本机路径的 `cordis.patch.yml`（不入库）。
- DSH 技能 `技能与文档/SKILL.md`：标准作业流、回执与 recovery 决策表、已知限制。
- 安装助手 `根目录/install.ps1`、脚本 `脚本/install-bundle.ps1`、`脚本/start-bridge.ps1`、
  `脚本/run-chain.ps1`，并统一跳过 WindowsApps 的 `python` 商店别名。
- 测试：`测试/tests.py`（11 项离线门禁不变式 + 在线拒绝路径）与
  `测试/test_mcp.py`（9 项 MCP 协议冒烟，无桥时在线断言自动 SKIP）。
- 文档：`README.md`、`技能与文档/installation.md`、`技能与文档/architecture.md`、`技能与文档/limitations.md`、
  `技能与文档/tool-reference.md`、`技能与文档/SECURITY.md`、`技能与文档/CONTRIBUTING.md`、`技能与文档/CODE_OF_CONDUCT.md`、`LICENSE`（MIT）。
- GitHub 仓库规范：Issue Forms、PR 模板、CI 工作流（Windows + Python 3.10/3.12 离线测试）、Dependabot；
  文件放在 `GitHub 配置/`，启用 GitHub 功能时需复制到仓库 `.github/`。

### Security

- 默认只监听 `127.0.0.1`，不在仓库中保存 token、密钥、本机用户路径或 PTC 专有文件。
- 已知边界见 `技能与文档/SECURITY.md`：桥无鉴权、无沙箱，`eval` 等价于本机用户权限，不适用于多用户或公网暴露。

### Known limitations

- 不支持原生特征（拉伸/旋转/扫描）、装配、钣金、曲面、出图、J-Link、并发与事务保证。
- 仅在 Creo 10.0 / build 2023073 上做过在线实测；更高/更低版本未验证。
