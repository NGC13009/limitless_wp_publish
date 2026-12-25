# coding = utf-8
# =====================================================================
# dev\build.ps1 — 使用 PyInstaller 编译 wp_publisher 与 wp_publisher_GUI
#
# 用法（在仓库根目录执行）:
#   .\dev\build.ps1              # 编译 CLI + GUI（合并打包，共享 _internal）
#   .\dev\build.ps1 -Cli         # 只编译 CLI
#   .\dev\build.ps1 -Gui         # 只编译 GUI
#   .\dev\build.ps1 -Clean       # 编译前清理 build/ 与 dist/
#
# 产物（onedir 模式）:
#   默认合并打包 → dist\wp_publisher\
#     wp_publisher.exe        CLI（控制台）
#     wp_publisher_GUI.exe    GUI（无控制台，含 ico.png 窗口图标）
#     _internal\              共享依赖目录（两个 exe 共用一份）
#   -Cli 单独编译 → dist\wp_publisher\（仅 CLI + 自己的 _internal）
#   -Gui 单独编译 → dist\wp_publisher_GUI\（仅 GUI + 自己的 _internal）
#   config_example.json     配置模板（不复制 config.json，避免泄露私有凭据）
#   wp_publish_config_schema.json
#                           配置架构注解（JSON Schema，供编辑器补全/校验 config.json）
#
# 额外产物:
#   dist\wp_publisher.zip      发布压缩包：仅程序文件夹 dist\wp_publisher\（含 _internal）
#   dist\wp_publisher_src.zip  源代码压缩包：仅未被 .gitignore 忽略的源代码文件
# =====================================================================

param(
    [switch]$Cli,
    [switch]$Gui,
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
# 脚本位于 dev\，仓库根目录为其上一级
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

try{
    Remove-Item -r dist
    Write-Output " "
    Write-Output "删除了旧版的编译dist"
}
catch{
    Write-Output "无需删除dist，文件夹不存在"
}

# 未指定目标时，两个都编译（合并打包）
if (-not $Cli -and -not $Gui) { $Cli = $true; $Gui = $true }

# 原生命令（python/pip/PyInstaller）的进度信息走 stderr，
# PowerShell 5.1 在 ErrorActionPreference=Stop 下会把 stderr 当作终止错误。
# 此包装临时降级 EAP 并把 stderr 合并到正常输出，真实成败以退出码为准。
function Invoke-Native {
    param([Parameter(Mandatory = $true)][string[]]$ArgList)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        python @ArgList 2>&1 | ForEach-Object { Write-Host "$_" }
        return $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $prev
    }
}

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    [OK] $msg" -ForegroundColor Green }
function Die($msg)        { Write-Host "`n[错误] $msg" -ForegroundColor Red; exit 1 }

# ---------- 0. 依赖检查 ----------
Write-Step "检查依赖"
python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) { Die "未安装 PyInstaller，请先执行: pip install pyinstaller pillow" }
python -c "import PIL" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "    未检测到 Pillow，正在安装..." -ForegroundColor Yellow
    $code = Invoke-Native @("-m", "pip", "install", "pillow")
    if ($code -ne 0) { Die "Pillow 安装失败" }
}
Write-Ok "PyInstaller / Pillow 就绪"

# ---------- 1. 生成 ico.ico（PNG 不能直接做 exe 图标） ----------
if (-not (Test-Path "ico.png")) { Die "缺少 ico.png（图标素材）" }

$needIco = $true
if (Test-Path "ico.ico") {
    $png = Get-Item "ico.png"; $ico = Get-Item "ico.ico"
    if ($ico.LastWriteTime -ge $png.LastWriteTime) { $needIco = $false }
}
if ($needIco) {
    Write-Step "由 ico.png 生成 ico.ico（多尺寸）"
    $code = Invoke-Native @("-c", "from PIL import Image; Image.open('ico.png').save('ico.ico', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])")
    if ($code -ne 0) { Die "ico.ico 生成失败" }
    Write-Ok "ico.ico 已生成"
} else {
    Write-Ok "ico.ico 已存在且为最新，跳过"
}

# ---------- 2. 清理旧产物 ----------
if ($Clean) {
    Write-Step "清理 build/ 与 dist/"
    foreach ($d in @("build", "dist")) {
        if (Test-Path $d) { Remove-Item $d -Recurse -Force }
    }
    Write-Ok "清理完成"
}

# ---------- 3. 编译（spec 驱动） ----------
# pymdown-extensions 的动态导入等 hiddenimports 已写在 spec 文件里
if ($Cli -and $Gui) {
    $spec = "wp_publisher_bundle.spec"
    Write-Step "合并编译 CLI + GUI（共享 _internal）: $spec"
    $distDir = "dist\wp_publisher"
} elseif ($Cli) {
    $spec = "wp_publisher.spec"
    Write-Step "编译 CLI: $spec"
    $distDir = "dist\wp_publisher"
} else {
    $spec = "wp_publisher_GUI.spec"
    Write-Step "编译 GUI: $spec"
    $distDir = "dist\wp_publisher_GUI"
}
if (-not (Test-Path $spec)) { Die "缺少 spec 文件: $spec" }

$code = Invoke-Native @("-m", "PyInstaller", "--noconfirm", $spec)
if ($code -ne 0) { Die "编译失败: $spec" }
Write-Ok "编译完成: $distDir"

# ---------- 4. 复制配置文件到产物目录 ----------
Write-Step "复制配置文件到 $distDir"
if (-not (Test-Path $distDir)) { Die "产物目录不存在: $distDir" }
if (Test-Path "config_example.json") {
    Copy-Item "config_example.json" (Join-Path $distDir "config_example.json") -Force
    Write-Ok "$distDir\config_example.json（模板，首次运行会自动生成 config.json）"
} else {
    Write-Host "    跳过：config_example.json 不存在（程序首次运行时也会自动生成模板）" -ForegroundColor Yellow
}
if (Test-Path "wp_publish_config_schema.json") {
    Copy-Item "wp_publish_config_schema.json" (Join-Path $distDir "wp_publish_config_schema.json") -Force
    Write-Ok "$distDir\wp_publish_config_schema.json（配置架构注解，供编辑器补全/校验）"
} else {
    Write-Host "    跳过：wp_publish_config_schema.json 不存在" -ForegroundColor Yellow
}

# ---------- 5. 汇总 ----------
Write-Step "编译完成"
Get-ChildItem (Join-Path $distDir "*.exe") | ForEach-Object {
    "{0,-24} {1,8:N1} MB" -f $_.Name, ($_.Length / 1MB)
}
$internal = Join-Path $distDir "_internal"
if (Test-Path $internal) {
    $size = (Get-ChildItem $internal -Recurse -File | Measure-Object -Property Length -Sum).Sum
    "{0,-24} {1,8:N1} MB" -f "(_internal)", ($size / 1MB)
}
$total = (Get-ChildItem $distDir -Recurse -File | Measure-Object -Property Length -Sum).Sum
Write-Host ""
"    总计: {0:N1} MB（$distDir）" -f ($total / 1MB)
Write-Host ""

# ---------- 6. 打包发布 zip（程序文件夹） ----------
# 产物: dist\wp_publisher.zip
#   压缩包内只有 dist\<程序文件夹>（如 wp_publisher\，含 _internal）
Write-Step "打包发布 zip"
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$zipName = "wp_publisher.zip"
$zipPath = Join-Path $root (Join-Path "dist" $zipName)
if (Test-Path $zipPath) {
    Remove-Item $zipPath -Force
    Write-Ok "已删除旧压缩包 $zipName"
} else {
    Write-Host "    dist\$zipName 不存在，无需清理" -ForegroundColor Yellow
}

# 程序文件夹整体加入 zip（位于 dist\<文件夹名> 下，含 _internal）
$distAbs = Join-Path $root $distDir
$folderName = Split-Path -Leaf $distDir
$zip = [System.IO.Compression.ZipFile]::Open($zipPath, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    $count = 0
    foreach ($file in Get-ChildItem $distAbs -Recurse -File) {
        $rel = $file.FullName.Substring($distAbs.Length).TrimStart('\') -replace '\\', '/'
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $zip, $file.FullName, "dist/$folderName/$rel") | Out-Null
        $count++
    }
    Write-Ok "已加入程序文件夹: dist\$folderName\（$count 个文件）"
}
finally {
    $zip.Dispose()
}

$zipSize = (Get-Item $zipPath).Length / 1MB
"    压缩包: {0:N1} MB（dist\$zipName）" -f $zipSize

# ---------- 7. 打包源代码 zip ----------
# 产物: dist\wp_publisher_src.zip
#   压缩包内为未被 .gitignore 忽略的源代码文件（git ls-files + --others --exclude-standard）
Write-Step "打包源代码 zip"

$srcZipName = "wp_publisher_src.zip"
$srcZipPath = Join-Path $root (Join-Path "dist" $srcZipName)
if (Test-Path $srcZipPath) {
    Remove-Item $srcZipPath -Force
    Write-Ok "已删除旧压缩包 $srcZipName"
} else {
    Write-Host "    dist\$srcZipName 不存在，无需清理" -ForegroundColor Yellow
}

# 已跟踪文件 (git ls-files) + 未跟踪且未被忽略的文件 (--others --exclude-standard)
# 关闭 core.quotepath（避免中文文件名被转义成引号+八进制），并强制按 UTF-8 解码 git 输出
$prevConsoleEncoding = [Console]::OutputEncoding
$prevOutputEncoding = $OutputEncoding
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
    $srcFiles = (@(& git -c core.quotepath=false ls-files) + @(& git -c core.quotepath=false ls-files --others --exclude-standard)) | Sort-Object -Unique
}
finally {
    [Console]::OutputEncoding = $prevConsoleEncoding
    $OutputEncoding = $prevOutputEncoding
}
$zip = [System.IO.Compression.ZipFile]::Open($srcZipPath, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    $count = 0
    foreach ($rel in $srcFiles) {
        $full = Join-Path $root ($rel -replace '/', '\')
        if (-not (Test-Path $full)) { continue }
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $full, $rel) | Out-Null
        $count++
    }
    Write-Ok "已加入源代码文件: $count 个（忽略 build/dist/config.json 等）"
}
finally {
    $zip.Dispose()
}

$srcZipSize = (Get-Item $srcZipPath).Length / 1MB
"    压缩包: {0:N1} MB（dist\$srcZipName）" -f $srcZipSize