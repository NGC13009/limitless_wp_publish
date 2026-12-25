# coding = utf-8
# =====================================================================
# dev\build_and_upload.ps1 — 开发者一键上传全流程：编译打包 → 上传服务器，并统计总耗时
# （仅开发者使用；与用户侧收到新版本提示后的「程序更新」无关）
#
# 用法（在仓库根目录执行）:
#   .\dev\build_and_upload.ps1              # 编译（CLI+GUI 合并打包）→ 生成两个 zip → 上传
#   .\dev\build_and_upload.ps1 -Cli         # 只编译 CLI（透传给 dev\build.ps1）
#   .\dev\build_and_upload.ps1 -Gui         # 只编译 GUI
#   .\dev\build_and_upload.ps1 -Clean       # 编译前清理 build/ 与 dist/
#   .\dev\build_and_upload.ps1 -SkipBuild   # 跳过编译，直接上传现有 dist\ 产物
#   .\dev\build_and_upload.ps1 -SkipUpload  # 只编译打包，不上传
#
# 流程:
#   1. dev\build.ps1                 → 编译 + 生成 dist\wp_publisher.zip / wp_publisher_src.zip
#   2. dev\upload_to_limitless.ps1   → scp 上传两个 zip 与 version.txt 到服务器
# =====================================================================

param(
    [switch]$Cli,
    [switch]$Gui,
    [switch]$Clean,
    [switch]$SkipBuild,
    [switch]$SkipUpload
)

$ErrorActionPreference = "Stop"
# 脚本位于 dev\，仓库根目录为其上一级
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    [OK] $msg" -ForegroundColor Green }
function Die($msg)        { Write-Host "`n[错误] $msg" -ForegroundColor Red; exit 1 }

# ---------- 0. 确保 PATH 里的 python 装有 PyInstaller ----------
# dev\build.ps1 依赖 PATH 里的 `python` 能 import PyInstaller。
# 这里探测并前置一个"装有 PyInstaller"的 python 目录，
# 子进程 dev\build.ps1 用 -NoProfile 也继承该 PATH。
$pySource = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($pySource -like "*\WindowsApps\*") { $pySource = $null }   # Microsoft Store 的占位 stub，跳过

$pyOk = $false
if ($pySource) {
    & $pySource -c "import PyInstaller" 2>$null
    $pyOk = ($LASTEXITCODE -eq 0)
}
if (-not $pyOk) {
    Write-Host "    当前 python 无 PyInstaller，正在探测可用的解释器..." -ForegroundColor Yellow
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
    )
    $pySource = $null
    foreach ($c in $candidates) {
        if (Test-Path $c) {
            & $c -c "import PyInstaller" 2>$null
            if ($LASTEXITCODE -eq 0) { $pySource = $c; break }
        }
    }
    if (-not $pySource) {
        Die "未找到装有 PyInstaller 的 python，请先执行: pip install pyinstaller pillow"
    }
}
$env:Path = "$(Split-Path -Parent $pySource);$env:Path"
Write-Ok "使用 Python: $pySource"

$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

$buildArgs = @()
if ($Cli)   { $buildArgs += "-Cli" }
if ($Gui)   { $buildArgs += "-Gui" }
if ($Clean) { $buildArgs += "-Clean" }

try {
    if ($SkipBuild -and $SkipUpload) {
        Die "同时指定了 -SkipBuild 与 -SkipUpload，无事可做"
    }

    if (-not $SkipBuild) {
        Write-Step "第 1 步 / 2：编译打包（dev\build.ps1）"
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "dev\build.ps1") @buildArgs
        if ($LASTEXITCODE -ne 0) { Die "dev\build.ps1 失败（退出码 $LASTEXITCODE）" }
        Write-Ok "编译打包完成"
    } else {
        Write-Host "    跳过编译（-SkipBuild），复用现有 dist\ 产物" -ForegroundColor Yellow
    }

    if (-not $SkipUpload) {
        Write-Step "第 2 步 / 2：开发者上传服务器（dev\upload_to_limitless.ps1）"
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root "dev\upload_to_limitless.ps1")
        if ($LASTEXITCODE -ne 0) { Die "dev\upload_to_limitless.ps1 失败（退出码 $LASTEXITCODE）" }
        Write-Ok "上传完成（发布产物已上传到服务器）"
    } else {
        Write-Host "    跳过上传（-SkipUpload），未上传服务器" -ForegroundColor Yellow
    }
}
finally {
    $stopwatch.Stop()
    $elapsedStr = "{0:hh\:mm\:ss}" -f $stopwatch.Elapsed
    Write-Host ""
    Write-Host "全流程结束：$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')，总耗时 $elapsedStr" -ForegroundColor Cyan
}