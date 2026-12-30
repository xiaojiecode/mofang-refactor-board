# 一键克隆/更新魔方全域重构进度画板与方案仓库，并同步 mofang-sprint-board 技能（Windows PowerShell）
$ErrorActionPreference = "Stop"
$RepoUrl = "https://github.com/xiaojiecode/mofang-refactor-board.git"
$CacheDir = if ($env:MOFANG_BOARD_DIR) { $env:MOFANG_BOARD_DIR } else { Join-Path $HOME ".cache\mofang-refactor-board" }

if (Test-Path (Join-Path $CacheDir ".git")) {
    Write-Host ">>> 正在更新本地画板与方案缓存仓: $CacheDir"
    git -C $CacheDir pull --rebase --autostash origin main
} else {
    Write-Host ">>> 首次克隆画板与方案缓存仓: $CacheDir"
    New-Item -ItemType Directory -Force -Path (Split-Path $CacheDir -Parent) | Out-Null
    git clone $RepoUrl $CacheDir
}

$Py = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { "python3" }
& $Py (Join-Path $CacheDir "skill\mofang-sprint-board\scripts\board_cli.py") self-update --install --target all
Write-Host ""
Write-Host ">>> 同步完成！可运行以下命令查看进度与 10 条高危防坑红线："
Write-Host "    $Py `"$CacheDir\skill\mofang-sprint-board\scripts\board_cli.py`" status"
Write-Host "    $Py `"$CacheDir\skill\mofang-sprint-board\scripts\board_cli.py`" plan --redlines"
