# 贡献指南

感谢你愿意改进 Creo10Skill！这是一个面向本机单用户的 Creo Parametric 10 自动化 POC。
提交 Issue 或 PR 前，请先读 [README.md](../README.md)、[SECURITY.md](SECURITY.md) 和
[limitations.md](limitations.md)，确认你的问题/需求不在已知硬边界内。
下文命令默认在仓库根目录执行。

## 报告问题

- **Bug / 功能请求**：使用仓库 Issues 页面里对应的表单，按模板填写。
  请附上工具名、回执中的 `status` / `verification[]` / `gate` / `recovery.decision` 摘录（脱敏后）。
- **安全问题**：**不要**开公开 Issue。请按 [SECURITY.md](SECURITY.md) 使用 GitHub 私密漏洞报告；
  若入口未开启，先开一个不含利用细节的 Issue 请维护者开启私密渠道。
- 贴日志/回执前请移除：真实用户名与本机路径、客户/公司名称、模型敏感尺寸、
  token/密钥、许可证信息、内网地址。

## 开发环境

- Windows 10/11 + Creo Parametric 10（在线测试需要；离线测试不需要）。
- Python：MCP 服务仅用标准库，支持 3.8+（CI 覆盖 3.10、3.12）。
- 几何部分需要 `cadquery==2.8.0`（会拉取 cadquery-ocp），建议独立 venv，见 [根目录/requirements.txt](../根目录/requirements.txt)。
- 安装与运行见 [installation.md](installation.md)。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r 根目录\requirements.txt
```

只跑离线测试/仓库自检时不需要安装 cadquery：最小依赖只是 Python 3.8+ 与
`python -m pip install pyyaml`（`脚本\check-repo.py` 用它校验 YAML/GitHub 模板）。
`根目录\requirements.txt` 里的 cadquery/OCP 仅用于几何配方与 STEP 体检。

## 开发前检查

离线即可：

```powershell
python 测试\tests.py offline
python 测试\test_mcp.py
python -m compileall -q "MCP 服务源码" "测试" "桥与页面" "脚本" "几何与验证配方"
python 脚本\check-repo.py
```

需要本机 Creo 桥在线（会真实创建/修改副本、产出 STEP 与日志）：

```powershell
python 测试\tests.py
python MCP 服务源码\run_tool.py chain
```

在线测试请仅在**测试安装的副本**上运行，不要指向你的正式项目；它会创建 `poc_base_*` 模型并向
`out/`、`logs/` 写文件。**GitHub CI 不运行在线测试**（没有 Creo）。

## 代码约定

- **保持 MCP 服务零第三方依赖**（`MCP 服务源码/` 只用标准库）；cadquery/OCP 只能出现在 `几何与验证配方/` 或
  通过 `CREO10_PYTHON` 调用的独立解释器里。新增依赖需在 PR 里说明理由与许可证。
- 不改变门禁语义："`completed` 必须有验证且无 required 失败"、"顶层 PASS 不得覆盖 required FAIL"、
  "重试上限 2 次"、"写操作默认只允许副本"——如有必要改动，必须附带测试与文档更新，并在 PR 里单列说明。
- 新增/修改 MCP 工具时同步更新：`MCP 服务源码/tools.py` 的 schema 与 handler、`技能与文档/tool-reference.md`、
  `技能与文档/SKILL.md`（如涉及用法）、并补测试。
- 保持 Windows PowerShell 5.1 兼容：脚本以 `#requires -version 5` 开头，含中文的 `.ps1` 必须保存为 **UTF-8 with BOM + CRLF**（否则 Windows PowerShell 5.1 会按系统代码页误读而报语法错误）。这与 `根目录/.editorconfig` 中的参考约定一致，请勿用会去掉 BOM 的方式保存。
- 代码风格与 Git 属性参考 `根目录/.editorconfig`、`根目录/.gitattributes`；提交前运行测试与 `git diff --check`。
- 不提交：`.venv/`、`__pycache__/`、`out/`、`logs/`、`*.prt`、`*.stp`、`*.pyc`、`*.jsonl`、
  `桥与页面/web/creojs.js`、`桥与页面/cmd.txt`、生成的 `DSH Bundle/cordis.patch.yml`、
  任何包含本机路径/账号/密钥的文件。`桥与页面/web/creojs.js` 是 PTC 的专有运行时，**绝对不要提交**。

## 提交 PR

1. 从 `main` 开分支：`git switch -c fix/your-topic`；
2. 小步提交，说明**为什么**改（不只写"update"）；
3. 确认 `git status` 中没有上述本地/生成/运行时文件；
4. 填写 PR 模板，列出：改动内容、受影响的门禁/工具、跑过的测试及结果、是否破坏兼容性、
   是否更新了文档与 `技能与文档/CHANGELOG.md` 的 `[Unreleased]`；
5. 涉及界面/回执/日志格式的变更请贴脱敏后的前后对比；
6. CI（`GitHub 配置/workflows/ci.yml`）必须全绿。维护者可能会要求补充测试或拆分 PR。

## 文档与语言

- 文档以简体中文为主，关键处可附英文；代码标识符、工具名、回执字段保持英文原样。
- 示例中不要写真实用户名/公司/客户路径；使用 `<仓库路径>`、`<Creo 安装目录>` 等占位符。
- 工具名在 MCP 暴露时带 `mcp__creo10__` 前缀，在文档里可以省略前缀，但同一段落内保持一致。

## 许可证

提交贡献即表示你同意将其按本仓库的 **MIT License**（见 [LICENSE](../LICENSE)）授权。
你提交的代码/文档必须是你有权贡献的原创内容；引用第三方代码或文档请注明来源与许可证。
请勿提交 PTC 的专有代码、`creojs.js` 或其他受限制的运行时文件，也不要提交真实客户数据。
