#requires -version 5
# 共享的 Python 解释器探测（供 脚本\*.ps1 点源加载）。
#
# 顺序：显式 -Python → <repo>\.venv\Scripts\python.exe → py launcher → PATH 上的 python。
# 跳过 WindowsApps 下的商店别名，避免误弹 Microsoft Store。
function Resolve-Creo10Python {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true)][string]$Repo,
        [string]$Python
    )

    if ($Python) {
        if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
            throw "指定的解释器不存在: $Python"
        }
        return (Resolve-Path -LiteralPath $Python).Path
    }

    $venv = Join-Path $Repo '.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $venv -PathType Leaf) { return $venv }

    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        $candidate = $null
        try { $candidate = (& py -3 -c "import sys; print(sys.executable)" 2>$null | Select-Object -First 1) } catch { }
        if ($LASTEXITCODE -eq 0 -and $candidate) {
            $candidate = "$candidate".Trim()
            if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) { return $candidate }
        }
    }

    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) {
        if ($cmd.Source -match '\\WindowsApps\\') {
            throw "PATH 上的 python 是 Microsoft Store 别名（$($cmd.Source)）。请安装 python.org 发行版，或用 -Python 指定真实解释器。"
        }
        return $cmd.Source
    }

    throw '找不到 Python 3.8+。请安装 Python，或用 -Python 指定解释器路径。'
}
