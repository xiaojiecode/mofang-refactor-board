#!/usr/bin/env bash
# 一键克隆/更新魔方全域重构进度画板与方案仓库，并同步 mofang-sprint-board 技能到本机 AI 代理（Antigravity / Claude Code / Codex）
set -euo pipefail

REPO_URL="https://github.com/xiaojiecode/mofang-refactor-board.git"
CACHE_DIR="${MOFANG_BOARD_DIR:-$HOME/.cache/mofang-refactor-board}"
TARGET="${1:-all}"

if [ -d "$CACHE_DIR/.git" ]; then
  echo ">>> 正在更新本地画板与方案缓存仓: $CACHE_DIR"
  git -C "$CACHE_DIR" pull --rebase --autostash origin main
else
  echo ">>> 首次克隆画板与方案缓存仓: $CACHE_DIR"
  mkdir -p "$(dirname "$CACHE_DIR")"
  git clone "$REPO_URL" "$CACHE_DIR"
fi

python3 "$CACHE_DIR/skill/mofang-sprint-board/scripts/board_cli.py" self-update --install --target "$TARGET"
echo ""
echo ">>> 同步完成！现在可在任意 AI 会话中使用 mofang-sprint-board 技能，或运行："
echo "    python3 \"$CACHE_DIR/skill/mofang-sprint-board/scripts/board_cli.py\" status"
echo "    python3 \"$CACHE_DIR/skill/mofang-sprint-board/scripts/board_cli.py\" plan --redlines"
