## 改动说明

<!-- 这个 PR 解决什么问题？为什么这样改？关联 Issue 请写 Closes #123 / Refs #123。 -->

## 改动类型

- [ ] Bug 修复
- [ ] 新功能（工具 / 参数 / 几何配方 / 脚本）
- [ ] 文档或示例改进
- [ ] 重构 / 测试 / CI（不改变对外行为）
- [ ] 涉及回执、门禁、错误分类或 `recovery` 语义的变更（必须在下方单列说明）
- [ ] 破坏性变更（必须在下方单列说明）

## 验证记录

<!-- 请在本地实际运行并贴结果；在线测试需要本机 Creo 10，GitHub CI 不运行在线链路。 -->

- [ ] `python 测试\tests.py offline`（11 项）通过
- [ ] `python 测试\test_mcp.py`（9 项）通过
- [ ] `python -m compileall -q "MCP 服务源码" "测试" "桥与页面" "脚本" "几何与验证配方"` 通过
- [ ] `python 脚本\check-repo.py` 通过
- [ ] 需要 Creo 的在线测试（`python 测试\tests.py` / `python MCP 服务源码\run_tool.py chain`）：
      <!-- 未运行请写"未运行（无 Creo 环境）"；运行了请贴摘要（脱敏） -->

## 安全与脱敏检查

- [ ] 没有提交密钥、token、真实用户名/本机路径、客户资料或内部地址
- [ ] 没有提交 `.venv/`、`out/`、`logs/`、`__pycache__/`、`*.prt`、`*.stp`、`*.jsonl`
- [ ] 没有提交 PTC 的 `桥与页面/web/creojs.js` 或生成的 `DSH Bundle/cordis.patch.yml`
- [ ] 涉及桥/工具/权限的变更已评估对 `技能与文档/SECURITY.md` 的影响，并更新了文档
- [ ] 没有降低门禁严格度（`completed` 需全部 required PASS、顶层 PASS 不能覆盖 FAIL、重试上限 2、写操作默认只落副本）

## 文档与测试

- [ ] 已更新相关文档（`README.md` / `技能与文档/tool-reference.md` / `技能与文档/SKILL.md` 等）
- [ ] 已更新 `技能与文档/CHANGELOG.md` 的 `[Unreleased]`（如面向用户）
- [ ] 新增/修改的行为已有测试；门禁/安全语义变更已单列说明并附测试

## 补充说明（破坏性变更、回执/门禁语义变更、人工复核情况）

<!-- 没有可删除本节。 -->
