#requires -version 5
<#
  从模板生成 DSH Bundle/cordis.patch.yml（把占位符换成本机绝对路径）。

  .\install-bundle.ps1 -Repo <仓库路径>
  .\install-bundle.ps1 -Repo <仓库路径> -Python C:\Python312\python.exe

  模板 cordis.patch.template.yml 是入库文件；生成物 cordis.patch.yml 已在 .gitignore 中，
  不要提交。只写文件，不改 DSH 配置；渲染完按提示在 DSH 里执行 install_bundle。
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Repo,
    [string]$Python,
    [string]$ServerName = 'creo10'
)

$ErrorActionPreference = 'Stop'
$Repo = (Resolve-Path -LiteralPath $Repo).Path
. (Join-Path $PSScriptRoot '_python.ps1')
$Python = Resolve-Creo10Python -Repo $Repo -Python $Python

$bundle = Join-Path $Repo 'DSH Bundle'
$template = Join-Path $bundle 'cordis.patch.template.yml'
$patch = Join-Path $bundle 'cordis.patch.yml'
$server = Join-Path $Repo 'MCP 服务源码\server.py'
$cwd = Join-Path $Repo 'MCP 服务源码'

foreach ($p in @($template, $server)) {
    if (-not (Test-Path -LiteralPath $p -PathType Leaf)) { throw "缺少文件: $p" }
    if ((Get-Item -LiteralPath $p).Length -eq 0) { throw "空文件: $p" }
}

$utf8 = [System.Text.UTF8Encoding]::new($false)
$text = [System.IO.File]::ReadAllText($template, $utf8)
foreach ($token in @('__PYTHON__', '__SERVER__', '__CWD__')) {
    if ($text -notmatch $token) { throw "模板缺少占位符 ${token}: $template" }
}

# YAML 单引号是字面量：反斜杠原样写，不转义；路径里的单引号 YAML 写法要求成对
$text = $text.Replace('__PYTHON__', $Python.Replace("'", "''"))
$text = $text.Replace('__SERVER__', $server.Replace("'", "''"))
$text = $text.Replace('__CWD__', $cwd.Replace("'", "''"))
[System.IO.File]::WriteAllText($patch, $text, $utf8)
Write-Host "已生成: $patch" -ForegroundColor Green

Write-Host ""
Write-Host "下一步（在 DSH 里）：" -ForegroundColor Cyan
Write-Host "  plugin_manager(action: `"install_bundle`", target: `"$bundle`")"
Write-Host "  然后调用 mcp__${ServerName}__capabilities 验证。"
Write-Host ""
Write-Host "注意：bundle 目录是本地链接安装；改了生成物或模板后需要重装或重启 DSH 才生效。"
Write-Host "生成物可能包含本机路径，已被 .gitignore 忽略，请勿提交。"
