# dsh-creo10-mcp

DSH **carrier bundle**：把本仓库的 Creo 10 MCP 服务（`MCP 服务源码/server.py`，零依赖 stdio）
挂到 DSH 自带的官方 MCP 客户端 `@deepseek-ai/dsh-mcp-client` 上，工具暴露为 `mcp__creo10__*`。

这个 bundle 自己不跑业务代码，只有一行 loader 配置 + 显示元数据（图标/中英文文案）。

## 安装

```powershell
# 1) 从 cordis.patch.template.yml 生成本机用的 cordis.patch.yml（生成物含本机路径，勿提交；不改 DSH 配置）
powershell -ExecutionPolicy Bypass -File 脚本\install-bundle.ps1 -Repo <仓库绝对路径>

# 2) 在 DSH 里装（本地目录 = 链接安装，幂等）
plugin_manager(action: "install_bundle", target: "<仓库绝对路径>\DSH Bundle")
```

## 验证

```json
mcp__creo10__capabilities   // 能力矩阵 + 门禁表，不碰 Creo
mcp__creo10__connect_session  // 附着本机 Creo 10
```

## 前提

1. `MCP 服务源码/server.py` 存在，Python 3.8+（纯标准库）；
2. Creo Parametric 10 已启动，且 Creo.JS 桥在 `127.0.0.1:8790` 响应；
   `connect_session` 传 `allow_launch: true` 可代为冷启动（需要 `PARAM_BAT` 与含 bridge 页面的目录）；
3. 可选：`CREO10_PYTHON` 指向带 cadquery/OCP 的解释器，用于几何合成与 STEP 回读互证。

细节见本包的 `docs/DETAIL.md`（仓库 `DSH Bundle/docs/DETAIL.md`），安全边界见仓库 `技能与文档/SECURITY.md`。
