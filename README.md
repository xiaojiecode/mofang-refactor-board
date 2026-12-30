# 魔方全域重构进度画板（`mofang-refactor-board`）

用于协同追踪 **2026-12-30 ~ 2027-01-09（下周六）** 全域重构（数据中台一刀切 · `services/toolhub` · 自管新计费 · 对话流 V2 · 工作流 V2 · `pre → dev` 双线同步）的每日进度、活跃卡点与各泳道可完成性。

- **在线画板（GitHub Pages）**：https://xiaojiecode.github.io/mofang-refactor-board/
- **仓库设计（零冲突）**：各泳道状态拆分为 `data/lanes/lane-*.json`，每次主动上报单独落盘 `data/updates/<timestamp>-*.json`，`push main` 后由 GitHub Actions 自动校验、聚合 `data/board.generated.json` 并刷新 Pages。

## 团队接入 Skill（推荐）

仓库内自带同源技能 `skill/mofang-sprint-board/`，复制或软链到各自 AI 工具的 skills 目录即可使用：

```bash
git clone https://github.com/xiaojiecode/mofang-refactor-board.git ~/.cache/mofang-refactor-board
ln -s ~/.cache/mofang-refactor-board/skill/mofang-sprint-board ~/.agents/skills/mofang-sprint-board
```

常用命令（零依赖 Python 3）：

```bash
# 查看全局进度、卡点与可完成性
python3 skill/mofang-sprint-board/scripts/board_cli.py status

# 更新任务
python3 skill/mofang-sprint-board/scripts/board_cli.py task-update \
  --lane lane-b --task B-01 --status in_progress --progress 60 --feasibility 75 --note "正在测英德站"

# 主动上报阶段进展与可完成性
python3 skill/mofang-sprint-board/scripts/board_cli.py report \
  --lane lane-a --author "你的名字" \
  --summary "完成 4 份契约冻结" \
  --completed "A-01 三仓拉新分支" --completed "A-02 契约冻结" \
  --next "推进 D-01 toolhub 骨架" \
  --feasibility 78 --rationale "主线已齐，待中台清单最终确认"

# 登记 / 解除卡点
python3 skill/mofang-sprint-board/scripts/board_cli.py blocker-add \
  --lane lane-b --severity P0 --title "1688 缺失变体库存" --mitigation "请中台补充或本期降级" --eta 2027-01-04
python3 skill/mofang-sprint-board/scripts/board_cli.py blocker-resolve --lane lane-b --id BLK-B1 --note "已确认清单"
```

无仓库 push 权限时，在任意写命令末尾加 `--via-issue` 即可通过 GitHub Issue 上报，或直接点击仓库 Issues →「主动上报重构进度」。

## 安全提醒
仓库为公共临时协同看板，**严禁提交密码、Token、API Key、Cookie、私钥或完整手机号**（本地脚本与 CI 均含密钥正则校验）。重构结束后可直接删除本仓库。
