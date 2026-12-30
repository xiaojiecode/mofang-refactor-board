#!/usr/bin/env python3
"""One-step cross-platform installer/synchronizer for mofang-sprint-board skill.

Usage:
  python3 scripts/install_skill.py                  # sync to workspace (if inside one) + global agent skill dirs
  python3 scripts/install_skill.py --target global  # sync only to ~/.agents/skills (+ ~/.claude/skills, ~/.codex/skills)
  python3 scripts/install_skill.py --target workspace
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLI = ROOT / "skill" / "mofang-sprint-board" / "scripts" / "board_cli.py"


def main() -> int:
    p = argparse.ArgumentParser(description="安装或同步 mofang-sprint-board 技能到本机 AI 代理目录")
    p.add_argument("--target", default="all", help="安装目标：all（默认）| workspace | global | 自定义路径")
    args = p.parse_args()
    res = subprocess.run([sys.executable, str(CLI), "self-update", "--install", "--target", args.target])
    return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())
