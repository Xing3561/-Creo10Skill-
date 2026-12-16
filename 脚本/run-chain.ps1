#requires -version 5
<#
  跑通 13 步链路并落证据包（不需要 DSH）。
  需要：桥在线、cadquery 解释器可用（CREO10_PYTHON）。

  .\run-chain.ps1 -Repo <仓库路径>
  .\run-chain.ps1 -Repo <仓库路径> -Python C:\Python312\python.exe
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Repo,
    [string]$Python
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path -LiteralPath $Repo).Path
. (Join-Path $PSScriptRoot '_python.ps1')
$Python = Resolve-Creo10Python -Repo $Repo -Python $Python
$runner = Join-Path $Repo 'MCP 服务源码\run_tool.py'
if (-not (Test-Path -LiteralPath $runner -PathType Leaf)) { throw "缺少文件: $runner" }

$env:CREO10_KERNEL = Join-Path $Repo '几何与验证配方'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

Write-Host "链路开始（证据落在 <CREO10_LOG>\runs\）..." -ForegroundColor Cyan
& $Python $runner chain
$code = $LASTEXITCODE
Write-Host ""
if ($code -eq 0) {
    Write-Host '全部步骤 completed。' -ForegroundColor Green
} else {
    Write-Host "有步骤未完成（exit=$code），看上面的 verification / recovery。" -ForegroundColor Yellow
}
exit $code
