#requires -version 5
<#
  起桥：8765 静态服务 + 确认 8790 的 Creo.JS 桥在响应。
  不负责启动 Creo 本身（那要靠带 config.pro 的目录启动 parametric.bat）。

  .\start-bridge.ps1 -Repo <仓库路径>
  .\start-bridge.ps1 -Repo <仓库路径> -CreoDir <含 config.pro 的启动目录>
  .\start-bridge.ps1 -Repo <仓库路径> -Python C:\Python312\python.exe
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Repo,
    [string]$CreoDir,
    [string]$Python,
    [int]$StaticPort = 8765,
    [int]$BridgePort = 8790
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path -LiteralPath $Repo).Path
. (Join-Path $PSScriptRoot '_python.ps1')
$Python = Resolve-Creo10Python -Repo $Repo -Python $Python
$serve = Join-Path $Repo '桥与页面\serve.py'
if (-not (Test-Path -LiteralPath $serve -PathType Leaf)) { throw "缺少文件: $serve" }

function Test-StaticServer {
    param([int]$Port)
    try {
        $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/" -UseBasicParsing -TimeoutSec 2
        return ($resp.StatusCode -eq 200)
    } catch {
        return $false
    }
}

if (Test-StaticServer -Port $StaticPort) {
    Write-Host "端口 $StaticPort 已在监听，跳过启动静态服务" -ForegroundColor Yellow
} else {
    # Start-Process 会把 -ArgumentList 数组用空格拼接，路径含空格时必须自行加引号
    $serveArg = '"' + $serve + '"'
    $proc = Start-Process -FilePath $Python -ArgumentList @($serveArg, "$StaticPort") `
        -WorkingDirectory $Repo -WindowStyle Hidden -PassThru
    $up = $false
    for ($i = 0; $i -lt 12; $i++) {
        Start-Sleep -Milliseconds 500
        if (Test-StaticServer -Port $StaticPort) { $up = $true; break }
    }
    if ($up) {
        Write-Host "静态服务: http://127.0.0.1:$StaticPort/" -ForegroundColor Green
    } else {
        if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
        Write-Host "静态服务未能在端口 $StaticPort 监听。请手动运行看看报错：" -ForegroundColor Yellow
        Write-Host "  & '$Python' '$serve' $StaticPort"
    }
}

try {
    $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$BridgePort/api" `
        -ContentType 'application/json' -Body '{"op":"ping"}' -TimeoutSec 8
    if ($r.ok) {
        Write-Host "桥在线: $($r.creoVersion) / $($r.buildCode)" -ForegroundColor Green
    } else {
        Write-Host "桥返回不 ok: $($r | ConvertTo-Json -Compress)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "桥不在线（$BridgePort）。请用带 config.pro 的目录启动 Creo：" -ForegroundColor Yellow
    if ($CreoDir) {
        Write-Host "  Start-Process '<Creo 安装目录>\Parametric\bin\parametric.bat' -WorkingDirectory '$CreoDir'"
    } else {
        Write-Host '  Start-Process "<Creo>\Parametric\bin\parametric.bat" -WorkingDirectory <含 config.pro 的目录>'
    }
    Write-Host '  页面加载后看 <CREO10_LOG>\bridge_report.jsonl 里是否出现 "api" 行。'
}
