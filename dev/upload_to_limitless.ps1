$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Output "【开发者上传】开始上传发布产物到 limitless 服务器（不是用户侧的程序更新）"
Write-Output "上传程序包: wp_publisher.zip"
scp dist\wp_publisher.zip root@limitless.net.cn:/www/wwwroot/limitless.net.cn/forDown/wp_publisher/
if ($LASTEXITCODE -ne 0) { Write-Output "❌ 上传 wp_publisher.zip 失败（退出码 $LASTEXITCODE）"; exit 1 }
Write-Output "上传源码包: wp_publisher_src.zip"
scp dist\wp_publisher_src.zip root@limitless.net.cn:/www/wwwroot/limitless.net.cn/forDown/wp_publisher/
if ($LASTEXITCODE -ne 0) { Write-Output "❌ 上传 wp_publisher_src.zip 失败（退出码 $LASTEXITCODE）"; exit 1 }
Write-Output "上传版本号文件: version.txt"
scp version.txt root@limitless.net.cn:/www/wwwroot/limitless.net.cn/forDown/wp_publisher/
if ($LASTEXITCODE -ne 0) { Write-Output "❌ 上传 version.txt 失败（退出码 $LASTEXITCODE）"; exit 1 }
Write-Output "发布产物上传完成！"
Write-Output "随后同步网站上的 wp_publisher 自述文档文章（文章 ID 4591，属于文章内容更新，不是程序版本更新）..."
Write-Output "等待 3s 以避免服务器仍在上传中阻塞..."
Start-Sleep -Seconds 3
python .\wp_publisher.py update 4591 --md .\README.md
if ($LASTEXITCODE -ne 0) { Write-Output "❌ 同步自述文档文章失败（退出码 $LASTEXITCODE）"; exit 1 }
Write-Output "自述文档文章同步完成"
