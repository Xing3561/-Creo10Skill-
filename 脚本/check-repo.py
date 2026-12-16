#!/usr/bin/env python3
"""Creo10Skill 仓库自检脚本（离线，不需要 Creo）。

检查内容：
  1. GitHub 发布所需的必备文件是否存在；
  2. 所有 JSON、YAML 文件能否被解析（YAML 需要 PyYAML，仅在开发/CI 时安装）；
  3. Markdown 里的相对链接/图片是否指向仓库内真实存在的文件或目录；
  4. 是否误提交了密钥、私钥、真实用户目录、构建产物或本机生成文件。

用法：
    python 脚本/check-repo.py

只依赖 Python 3.8+ 标准库 + PyYAML（`python -m pip install pyyaml`）。
退出码：0 = 全部通过；1 = 有失败项。仅使用 ASCII 字符输出，避免旧终端代码页问题。
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "out", "logs", "reports", "node_modules"}
SKIP_SUFFIXES = {".prt", ".stp", ".step", ".stl", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".zip"}

REQUIRED = [
    ".gitignore",
    "LICENSE",
    "README.md",
    "根目录/.editorconfig",
    "根目录/.gitattributes",
    "根目录/install.ps1",
    "根目录/requirements.txt",
    "技能与文档/CHANGELOG.md",
    "技能与文档/CODE_OF_CONDUCT.md",
    "技能与文档/CONTRIBUTING.md",
    "技能与文档/SECURITY.md",
    "脚本/_python.ps1",
    "脚本/install-bundle.ps1",
    "脚本/run-chain.ps1",
    "脚本/start-bridge.ps1",
    "脚本/check-repo.py",
    "技能与文档/architecture.md",
    "技能与文档/installation.md",
    "技能与文档/limitations.md",
    "技能与文档/tool-reference.md",
    "技能与文档/SKILL.md",
    "GitHub 配置/ISSUE_TEMPLATE/bug_report.yml",
    "GitHub 配置/ISSUE_TEMPLATE/feature_request.yml",
    "GitHub 配置/ISSUE_TEMPLATE/config.yml",
    "GitHub 配置/PULL_REQUEST_TEMPLATE.md",
    "GitHub 配置/workflows/ci.yml",
    "GitHub 配置/dependabot.yml",
    "MCP 服务源码/server.py",
    "MCP 服务源码/tools.py",
    "测试/tests.py",
    "测试/test_mcp.py",
    "几何与验证配方/recipes.py",
    "几何与验证配方/verification.py",
    "桥与页面/serve.py",
    "桥与页面/config.pro",
    "桥与页面/web/index.html",
    "DSH Bundle/package.json",
    "DSH Bundle/README.md",
    "DSH Bundle/cordis.patch.template.yml",
    "DSH Bundle/icon.svg",
    "DSH Bundle/locale/en.json",
    "DSH Bundle/locale/zh.json",
    "DSH Bundle/docs/DETAIL.md",
]

ALLOWED_ROOT_FILES = {".gitignore", "README.md", "LICENSE"}

# Generated / private / proprietary files that must never be tracked.
FORBIDDEN_PATHS = [
    "DSH Bundle/cordis.patch.yml",
    "桥与页面/web/creojs.js",
    "桥与页面/cmd.txt",
    "github-upload.zip",
]

SECRET_PATTERNS = [
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("OpenAI-style secret key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    (
        "assigned secret literal",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token|password)\b"
            r"\s*[:=]\s*['\"][^'\"\s]{12,}['\"]"
        ),
    ),
]

# Real private/user locations and the author's machine path; generic drive placeholders
# such as C:\Python312\python.exe or D:\my-dsh\skills in install examples are allowed.
LOCAL_PATH_PATTERNS = [
    ("user profile directory", re.compile(r"(?i)\b[A-Za-z]:[\\/]+Users[\\/]+(?!<[^>]+>|%USERPROFILE%|your)[A-Za-z0-9_.-]+")),
    ("author machine Creo POC path", re.compile(r"(?i)(?:[A-Za-z]:[\\/]+)?creo-poc[\\/]+")),
    ("workspace-local Chinese path", re.compile("\u65b0\u5efa\u6587\u4ef6\u5939")),
]

SKIP_SCAN_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".zip", ".pyc"}


def iter_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.suffix.lower() in SKIP_SUFFIXES:
                continue
            yield path


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def check_json(failures):
    count = 0
    for path in iter_files():
        if path.suffix.lower() != ".json":
            continue
        count += 1
        try:
            json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as exc:  # noqa: BLE001
            failures.append(f"JSON parse failed: {rel(path)}: {exc}")
    return count


def check_yaml(failures):
    try:
        import yaml  # type: ignore
    except ImportError:
        failures.append("PyYAML is not installed; run: python -m pip install pyyaml")
        return 0
    count = 0
    for path in iter_files():
        if path.suffix.lower() not in (".yml", ".yaml"):
            continue
        count += 1
        try:
            # BaseLoader accepts every YAML scalar shape and is enough for syntax validation.
            list(yaml.load_all(path.read_text(encoding="utf-8-sig"), Loader=yaml.BaseLoader))
        except Exception as exc:  # noqa: BLE001
            failures.append(f"YAML parse failed: {rel(path)}: {exc}")
    return count


FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_LINK_RE = re.compile(r"!?\[[^\]]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)")
REF_DEF_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(<[^>]+>|\S+)")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")


def is_external(target: str) -> bool:
    return bool(SCHEME_RE.match(target)) or target.startswith("//")


def check_links(failures):
    count = 0
    for path in iter_files():
        if path.suffix.lower() not in (".md", ".markdown"):
            continue
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeDecodeError as exc:
            failures.append(f"Not valid UTF-8: {rel(path)}: {exc}")
            continue
        in_fence = False
        for lineno, line in enumerate(lines, 1):
            if FENCE_RE.match(line):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            # Ignore inline code spans such as `[text](path)` in documentation tables.
            cleaned = re.sub(r"`[^`]*`", "", line)
            targets = [m.group(1) for m in INLINE_LINK_RE.finditer(cleaned)]
            ref = REF_DEF_RE.match(cleaned)
            if ref:
                targets.append(ref.group(1))
            for raw in targets:
                target = raw.strip().strip("<>")
                if not target or target.startswith("#") or is_external(target):
                    continue
                count += 1
                target_path = unquote(target.split("#", 1)[0].split("?", 1)[0])
                if not target_path:
                    continue
                base = ROOT if target_path.startswith("/") else path.parent
                resolved = (base / target_path.lstrip("/\\")).resolve()
                try:
                    resolved.relative_to(ROOT)
                except ValueError:
                    failures.append(f"Link escapes repository: {rel(path)}:{lineno} -> {target}")
                    continue
                if not resolved.exists():
                    failures.append(f"Broken Markdown link: {rel(path)}:{lineno} -> {target}")
    return count


def check_hygiene(failures):
    for item in FORBIDDEN_PATHS:
        if (ROOT / item).exists():
            failures.append(f"Forbidden generated/local file present: {item}")
    # 交付结构：根目录只保留 .gitignore、README.md、LICENSE 三个文件，其余全部归类到子目录。
    for entry in sorted(ROOT.iterdir()):
        if entry.is_file() and entry.name not in ALLOWED_ROOT_FILES:
            failures.append(f"Unexpected root-level file (move into a category folder): {entry.name}")
    for item in sorted(ALLOWED_ROOT_FILES):
        if not (ROOT / item).is_file():
            failures.append(f"Missing root-level file: {item}")
    # 仓库只交付独立源文件；任何压缩包都不应出现在发布目录里。
    archive_suffixes = (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz")
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.lower().endswith(archive_suffixes):
                failures.append(f"Archive present (deliver individual files instead): {rel(Path(dirpath) / name)}")
    for path in iter_files():
        name = path.name
        if name.endswith((".pyc", ".pyo")) or "__pycache__" in path.parts:
            failures.append(f"Compiled artifact present: {rel(path)}")
            continue
        if "github-upload" in name.lower():
            failures.append(f"Delivery archive present: {rel(path)}")
        if path.suffix.lower() in SKIP_SCAN_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (UnicodeDecodeError, OSError):
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(text):
                failures.append(f"Possible secret ({label}): {rel(path)}")
        for label, pattern in LOCAL_PATH_PATTERNS:
            if pattern.search(text):
                failures.append(f"Private/local path ({label}): {rel(path)}")


def main():
    failures = []
    missing = [item for item in REQUIRED if not (ROOT / item).is_file()]
    for item in missing:
        failures.append(f"Missing required file: {item}")

    json_count = check_json(failures)
    yaml_count = check_yaml(failures)
    link_count = check_links(failures)
    check_hygiene(failures)

    print("Creo10Skill repository check")
    print(f"  root: {ROOT}")
    print(f"  required files checked: {len(REQUIRED)} (missing: {len(missing)})")
    print(f"  JSON files parsed: {json_count}")
    print(f"  YAML files parsed: {yaml_count}")
    print(f"  relative Markdown links checked: {link_count}")
    if failures:
        print(f"  FAILED: {len(failures)}")
        for item in failures:
            print(f"    - {item}")
        return 1
    print("  RESULT: PASS")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    raise SystemExit(main())
