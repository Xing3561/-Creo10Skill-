# 安装指南

本指南把 **DSH → MCP 服务 → Creo.JS 桥 → Creo Parametric 10** 整条链路装起来。
只想先跑离线测试、不想装 Creo？直接跳到[第 6 节「验证」](#6-验证)。

> 状态：POC 0.1.0，单机单用户，已在 Creo 10.0 / build 2023073 实测通过。
> 动手前先读 [SECURITY.md](SECURITY.md)：桥没有鉴权、工具不是沙箱、`eval` 等价于你的用户权限。

## 1. 环境由哪几部分组成

| 环境件 | 在本仓库里的位置 | 说明 |
|---|---|---|
| ① DSH 侧（把 MCP 挂进来） | `DSH Bundle/` | DSH carrier bundle：只插一条官方 MCP 客户端配置，指向 `MCP 服务源码/server.py` |
| ② MCP 服务（工具与门禁） | `MCP 服务源码/` | 零第三方依赖的 stdio MCP 服务（13 个工具）+ 执行核 / 证据 / 门禁 / 桥客户端 |
| ③ Python + cadquery（几何配方 + STEP 体检） | `几何与验证配方/`、`根目录/requirements.txt` | `recipes.py` 合成闭合 STEP；`verification.py` 用 OCP 独立回读体检 |
| ④ Creo.JS 桥 | `桥与页面/` | `serve.py` 8765 静态服务、`web/index.html` 桥页面、`config.pro` 样例 |
| ⑤ Skill（让 Agent 按回执办事） | `技能与文档/SKILL.md` | 复制到 `%USERPROFILE%\.dsh\skills\creo10-automation\SKILL.md` 即可被 DSH 加载 |
| 辅助 | `脚本/`、`根目录/install.ps1`、`技能与文档/` | 生成 bundle 配置、起桥、跑 13 步链路；架构 / 工具参考 / 已知限制 |

## 2. 仓库没有、需要你自备的部分

这些是商业软件或本机运行时，**不随仓库分发**：

1. **Creo Parametric 10（正版，含许可证）**——商业软件，本仓库不含任何 PTC 二进制。
2. **DeepSeek Harness（DSH）桌面客户端**——已装好并能在本机打开即可。
3. **Creo.JS 运行时库 `creojs.js`**——PTC 随 Creo 安装的库，本仓库不含，也请不要提交到 GitHub。
   装好后从你的 Creo 安装目录复制到本仓库的 `桥与页面\web\creojs.js`（与 `index.html` 同目录）：
   `<Creo 安装目录>\Common Files\apps\creojs\creojsweb\creojs.js`。
   `桥与页面\web\creojs.js` 已被 `.gitignore` 忽略。
4. **Python 3.8+**——MCP 服务本身零依赖；cadquery 部分建议 Python 3.10–3.12（实测 3.12.14）。
   cadquery / OCP 通过 `pip install -r 根目录\requirements.txt` 安装（实测 cadquery 2.8.0 +
   cadquery-ocp 7.9.3.1.1，**下载体积较大且需要联网**），**不要把 `.venv` 提交/上传**。

> Windows 提示：如果 `python` 命令弹出 Microsoft Store，说明 PATH 上是商店别名。
> 请安装 python.org 官方发行版，或给脚本传 `-Python <真实解释器路径>`。

## 3. 获取仓库

把本仓库放到任意**不含空格和中文**的路径（示例用 `<仓库路径>`；PTC 的 `creojs.js` 与
`parametric.bat` 对路径较敏感）。如下载方式为 git：

```powershell
git clone https://github.com/OWNER/REPO.git Creo10Skill   # 把 OWNER/REPO 换成你的仓库
cd Creo10Skill
```

也可以直接在 GitHub 页面下载仓库源码后解压到本地目录。

## 4. 一键安装助手（推荐）

`根目录\install.ps1` 会做两件幂等的事（只写仓库内的本机生成物和用户技能目录）：

1. 从模板 `cordis.patch.template.yml` 生成 `DSH Bundle\cordis.patch.yml`
   （写入本机绝对路径，**生成物不提交**）；
2. 把 `技能与文档\SKILL.md` 复制到 `%USERPROFILE%\.dsh\skills\creo10-automation\SKILL.md`。

```powershell
# 只做上面两件事
powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1

# 顺便创建 .venv 并安装 cadquery/OCP（联网、体积较大、可能需要几分钟）
powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1 -WithGeometryDeps

# 已指定解释器 / 想装到别处
powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1 -Python C:\Python312\python.exe
powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1 -SkillDir D:\my-dsh\skills
```

它**不会**替你启动 Creo、安装 DSH bundle 或修改 `config.pro`；这些步骤在下一节手动完成。
如果把 `-SkillDir` 指向了非 DSH 的技能目录，请自行确认 DSH 会加载该目录。

## 5. 手动安装顺序

如果不想用安装助手，按下面步骤做（`<仓库路径>` 换成你的实际路径，`<python>` 换成真实解释器）：

### 5.1 几何依赖（cadquery / OCP）

```powershell
cd <仓库路径>
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r 根目录\requirements.txt
# 没装 venv 也可以：在任一真实 Python 里 pip install -r 根目录\requirements.txt，
# 再设环境变量 CREO10_PYTHON 指向那个解释器
```

脚本与 `MCP 服务源码/env.py` 会优先使用 `<仓库路径>\.venv\Scripts\python.exe`；否则自动探测
`py` launcher / PATH 上的 `python`。`CREO10_PYTHON` 可显式指定带 cadquery 的解释器。

### 5.2 放入 Creo.JS 运行时库

从你的 Creo 安装目录复制 `creojs.js`：

```powershell
Copy-Item -LiteralPath '<Creo 安装目录>\Common Files\apps\creojs\creojsweb\creojs.js' `
  -Destination '.\桥与页面\web\creojs.js'
```

本仓库不分发此文件；没有它，8765 页面会显示等待，8790 不会监听。

### 5.3 启动 8765 静态服务

```powershell
# 任选其一
powershell -ExecutionPolicy Bypass -File 脚本\start-bridge.ps1 -Repo "<仓库路径>"
.\.venv\Scripts\python.exe 桥与页面\serve.py 8765
```

`start-bridge.ps1` 用隐藏窗口启动静态服务，然后探测 8790 是否在线，并打印下一步。

### 5.4 让 Creo 加载桥页面

把 `桥与页面\config.pro` 复制进你的 Creo 启动目录（或把其中内容合并进你的 `config.pro`）。
关键配置是：

```text
web_browser_homepage http://127.0.0.1:8765/index.html
web_browser_in_separate_window no
```

用**含该 `config.pro` 的目录**作为工作目录启动 Creo（`<Creo 安装目录>` 改成你的实际安装路径）：

```powershell
Start-Process '<Creo 安装目录>\Parametric\bin\parametric.bat' -WorkingDirectory '<含 config.pro 的启动目录>'
```

Creo 启动后，内嵌浏览器加载页面 → 页面调用 `CreoJS.bridgeStart(8790)` → 桥就绪。
如果 Creo 已在运行，`connect_session(allow_launch=true)` 会尝试以 MCP 进程的环境重新冷启动它；
是否成功取决于 `CREO10_PARAM_BAT`、`CREO10_JSBRIDGE` 与启动目录配置，先在日志里确认。

### 5.5 确认桥在线

```powershell
curl.exe -s -X POST http://127.0.0.1:8790/api -H "Content-Type: application/json" -d "{\"op\":\"ping\"}"
# 期望：{"ok":true,"pong":...,"creoVersion":...,"buildCode":...}
```

### 5.6 跑通 13 步链路（不需要 DSH）

```powershell
powershell -ExecutionPolicy Bypass -File 脚本\run-chain.ps1 -Repo "<仓库路径>"
# 或： .\.venv\Scripts\python.exe MCP 服务源码\run_tool.py chain
# 期望：13/13 步 completed（证据落 <CREO10_LOG>\runs\）
```

### 5.7 挂进 DSH

```powershell
# 1) 生成 cordis.patch.yml（如果还没运行过 根目录\install.ps1）
powershell -ExecutionPolicy Bypass -File 脚本\install-bundle.ps1 -Repo "<仓库路径>"
```

在 DSH 中安装本地 bundle（把 `<仓库路径>` 换成绝对路径）：

```text
plugin_manager(action="install_bundle", target="<仓库路径>\DSH Bundle")
```

装好后工具以 `mcp__creo10__*` 出现（13 个）；用 `mcp__creo10__capabilities` 验证。
如果 DSH 当前会话看不到新工具，重启 DSH 或新建会话。

### 5.8 安装 Skill

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.dsh\skills\creo10-automation" | Out-Null
Copy-Item -Force ".\技能与文档\SKILL.md" "$env:USERPROFILE\.dsh\skills\creo10-automation\SKILL.md"
```

DSH 加载的是 `SKILL.md`；本仓库的这个技能是脱敏通用版，不引用任何本机私人路径。

## 6. 验证

```powershell
# 离线门禁不变式（不需要 Creo、不需要 cadquery）：11 项
python 测试\tests.py offline

# MCP stdio 协议冒烟（桥不在时自动 SKIP 在线断言、以 0 退出）：9 项
python 测试\test_mcp.py

# 语法编译检查（会在本地生成 __pycache__，已被 .gitignore 忽略；提交前可删除）
python -m compileall -q "MCP 服务源码" "测试" "桥与页面" "脚本" "几何与验证配方"

# 仓库自检（需要 PyYAML，仅开发/CI 用；MCP 服务本身零第三方依赖）
python -m pip install pyyaml
python 脚本\check-repo.py
```

自检清单：

- [ ] `测试\tests.py offline` → `11/11 passed`，退出码 0
- [ ] `测试\test_mcp.py` → `9/9 passed`，退出码 0（无桥时含一条 SKIP）
- [ ] `python 脚本\check-repo.py` → `RESULT: PASS`
- [ ] 8765 能打开桥页面；8790 `ping` 返回 `ok:true`
- [ ] `MCP 服务源码\run_tool.py chain` → 13/13 `completed`
- [ ] DSH 里 `mcp__creo10__capabilities` 可调用
- [ ] `桥与页面\web\creojs.js` 已就位（且未提交）

## 7. 路径与变量

所有路径/地址都可被环境变量覆盖（缺省值就是「仓库即工作目录」，见 `MCP 服务源码/env.py`）：

| 变量 | 作用 | 缺省 |
|---|---|---|
| `CREO10_ROOT` | 工作根 | 仓库根（`MCP 服务源码` 的上一级） |
| `CREO10_OUT` | 产物目录 | `<ROOT>\out` |
| `CREO10_LOG` | 日志/证据 | `<ROOT>\logs` |
| `CREO10_JSBRIDGE` | 桥脚本目录（`config.pro` 在此） | `<ROOT>\桥与页面` |
| `CREO10_KERNEL` | `recipes.py` / `verification.py` 所在 | `<ROOT>\几何与验证配方` |
| `CREO10_PYTHON` | cadquery 解释器 | `<ROOT>\.venv\Scripts\python.exe`（存在时）否则当前解释器 |
| `CREO10_BRIDGE_URL` | 桥地址 | `http://127.0.0.1:8790/api` |
| `CREO10_STATIC_URL` | 静态页地址 | `http://127.0.0.1:8765/index.html` |
| `CREO10_PARAM_BAT` / `CREO10_TEMPLATE` | 启动器 / 公制模板 | 在 Program Files\PTC 下自动探测 |

桥的 `serve.py` 还读取 `CREO10_ROOT`（工作根，影响默认日志位置）、`CREO10_WEB`（页面目录）、
`CREO10_CREOJS_ASSETS`（PTC 前端资源目录）、`CREO10_BRIDGE_LOG`（`bridge_report.jsonl` 位置）、
`CREO10_BRIDGE_CMD`（`cmd.txt` 位置），默认均落在本仓库与 `<CREO10_LOG>` 内。

## 8. 上传到 GitHub 的注意点

- 上传仓库根目录下的全部内容：根目录只有三个文件 `.gitignore`、`README.md`、`LICENSE`；
  其余按类别放在同名文件夹中：`GitHub 配置/`、`桥与页面/`、`根目录/`、`技能与文档/`、`DSH Bundle/`、`脚本/`、
  `MCP 服务源码/`、`测试/`、`几何与验证配方/`。请保持这个目录结构，不需要生成压缩包。
- **不要上传**：`.git/`、`.venv/`、`out/`、`logs/`、`__pycache__/`、任何 `.prt/.stp` 产物、
  `桥与页面/web/creojs.js`、`桥与页面/cmd.txt`、生成的 `DSH Bundle/cordis.patch.yml`、
  本地 `.env`（这些均已写入 `.gitignore`）。
- 仓库内没有密钥、token、本机用户路径或个人文件；`桥与页面/config.pro` 里只有回环地址
  `127.0.0.1`，示例路径均为占位符。
- GitHub 只会自动识别仓库根目录的 `.github/`。本仓库按分类把 workflow、Issue/PR 模板和 Dependabot
  放在 `GitHub 配置/` 中；若要启用这些 GitHub 功能，请在发布后把该文件夹里的内容复制到根目录
  的 `.github/`（保持 `workflows/`、`ISSUE_TEMPLATE/` 等子目录不变）。不启用也不影响克隆后本地使用。
- 推荐用 git 提交并推送到空仓库（GitHub 默认分支 `main`）：

```powershell
git init -b main
git add .
git status            # 确认没有被忽略的生成物/运行时文件混入
git commit -m "chore: release Creo10Skill 0.1.0"
git remote add origin https://github.com/OWNER/REPO.git
git push -u origin main
```

发布后建议在仓库 Settings 里开启 **Private vulnerability reporting**（对应 `技能与文档/SECURITY.md`），
并在 About 里填写简介与 Topics（`creo`、`mcp`、`cad`、`dsh`、`automation`）。

## 9. 已知边界（详见 [limitations.md](limitations.md)）

- 不能新建原生特征（拉伸/旋转/扫描）：只能外部合成闭合 STEP → 导入特征（Creo.JS 未暴露 CreateFeature）。
- `PTC_MATERIAL_NAME` 写不进去；无材料时 mass 按密度 1.0，只看 volume。
- 单会话、单进程桥，并发调用会互相干扰；STEP 导入路径 ≤32 字符。
- 出图 / PDF 未验证（L1，需人工复核）；J-Link 通道未实现。
- ModelCheck 只回计数；`几何与验证配方\verification.py mc` 需要 POC 内核里的 `capabilities.py`/`bridge.py`
  （不在本仓库），请用 MCP 工具 `run_check`。
