#requires -version 5
<#
  Creo10Skill 一键安装助手（Windows / Creo Parametric 10）。

  默认只做两件事，均幂等、只写仓库内生成物和用户技能目录，不改 Creo：
    1) 从模板生成 DSH Bundle\cordis.patch.yml（内含本机路径，不提交）；
    2) 把 技能与文档\SKILL.md 复制到 %USERPROFILE%\.dsh\skills\creo10-automation\。
  它不会替你安装 DSH bundle、启动 Creo 或修改 config.pro，这些步骤会打印出来。

  例：
    powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1
    powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1 -WithGeometryDeps
    powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1 -SkillDir C:\temp\skills-test -SkipBundle
    powershell -ExecutionPolicy Bypass -File .\根目录\install.ps1 -Python C:\Python312\python.exe

  -WithGeometryDeps 会创建 <repo>\.venv 并执行 pip install -r 根目录\requirements.txt
  （cadquery/OCP 体积较大，且需要联网；只做离线门禁测试时不需要）。
#>
[CmdletBinding()]
param(
    [string]$Repo,
    [string]$Python,
    [string]$SkillDir,
    [switch]$WithGeometryDeps,
    [switch]$SkipBundle,
    [switch]$SkipSkill
)

$ErrorActionPreference = 'Stop'
if (-not $Repo) {
    # 本脚本位于 <repo>\根目录\，未显式指定 -Repo 时自动以仓库根目录为工作仓库
    $Repo = Split-Path -Parent $PSScriptRoot
}
$Repo = (Resolve-Path -LiteralPath $Repo).Path
. (Join-Path $Repo '脚本\_python.ps1')
$Python = Resolve-Creo10Python -Repo $Repo -Python $Python

Write-Host "仓库: $Repo"
Write-Host "Python: $Python"

if ($WithGeometryDeps) {
    $venvDir = Join-Path $Repo '.venv'
    $venvPy = Join-Path $venvDir 'Scripts\python.exe'
    $req = Join-Path $Repo '根目录\requirements.txt'
    if (-not (Test-Path -LiteralPath $req -PathType Leaf)) { throw "缺少文件: $req" }
    if (-not (Test-Path -LiteralPath $venvPy -PathType Leaf)) {
        Write-Host '创建 .venv ...' -ForegroundColor Cyan
        & $Python -m venv $venvDir
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $venvPy -PathType Leaf)) {
            throw '创建 .venv 失败。请确认 Python 安装包含 venv 模块（python.org 官方安装包默认包含）。'
        }
    }
    Write-Host '安装几何依赖（cadquery / OCP，可能需要几分钟）...' -ForegroundColor Cyan
    & $venvPy -m pip install --disable-pip-version-check -r $req
    if ($LASTEXITCODE -ne 0) { throw 'pip install 失败，请查看上方输出。' }
    # 后续脚本的探测顺序会优先选 .venv
    $Python = $venvPy
    Write-Host '几何依赖已安装。' -ForegroundColor Green
}

if (-not $SkipBundle) {
    & (Join-Path $Repo '脚本\install-bundle.ps1') -Repo $Repo -Python $Python
}

if (-not $SkipSkill) {
    if (-not $SkillDir) { $SkillDir = Join-Path $HOME '.dsh\skills' }
    $srcSkill = Join-Path $Repo '技能与文档\SKILL.md'
    if (-not (Test-Path -LiteralPath $srcSkill -PathType Leaf)) {
        throw "缺少技能文件: $srcSkill"
    }
    $target = Join-Path $SkillDir 'creo10-automation'
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Copy-Item -Path $srcSkill -Destination (Join-Path $target 'SKILL.md') -Force
    Write-Host "已复制技能: $target" -ForegroundColor Green
}

Write-Host ""
Write-Host "还需要手动完成（详见 README.md / 技能与文档\installation.md）：" -ForegroundColor Cyan
Write-Host "  1. 放好 PTC 的 桥与页面\web\creojs.js（从你的 Creo 安装目录复制，不要提交）"
Write-Host "  2. 启动静态服务与 Creo：powershell -ExecutionPolicy Bypass -File 脚本\start-bridge.ps1 -Repo `"$Repo`""
Write-Host "  3. 在 DSH 中安装 bundle：plugin_manager(action=`"install_bundle`", target=`"$Repo\DSH Bundle`")"
Write-Host "  4. 重启/刷新 DSH 会话后，调用 mcp__creo10__capabilities 验证工具已加载"
