---
name: mofang-sprint-board
description: 魔方全域重构 GitHub 公共进度画板协同技能。用于查询整体进度、活跃卡点与各泳道可完成性，以及在完成阶段性任务、遇到阻塞或评估进度风险时主动向 GitHub 仓库（xiaojiecode/mofang-refactor-board）上报进展、卡点、下一步与可完成性评分。支持协作者直推与非协作者 Issue 上报双模式。
---

# 魔方全域重构进度画板（`mofang-sprint-board`）

依托 GitHub 公共仓库 `xiaojiecode/mofang-refactor-board` 及其 GitHub Pages 在线画板，让参与重构的每位成员（及各自 AI 代理）按泳道独立提交状态、零冲突同步进度。

## 泳道与仓库定位

| 泳道 ID | 负责内容 | 默认负责人 |
| --- | --- | --- |
| `lane-a` | 契约冻结 · 对话流 V2 框架 · 意图 · 专家包 · ToolHub 接线 | 熊文杰 |
| `lane-b` | 数据中台适配 · 质量评测 · 精修覆盖 · 工作流 24+ 节点 | 成员 B |
| `lane-c` | `card-kit` 统一收口 · V2 新积木 · 暗色/窄屏/焦点验收 | 时忻序 |
| `lane-d` | `services/toolhub` 独立服务 · Builtin 重写 · 自管新计费 · 素材多版本/seq | 待认领（暂托管） |

- 在线画板：`https://xiaojiecode.github.io/mofang-refactor-board/`
- 仓库地址：`https://github.com/xiaojiecode/mofang-refactor-board`
- 本地克隆目录优先级：环境变量 `MOFANG_BOARD_DIR` → 当前目录（若含 `board.config.json`）→ `~/.cache/mofang-refactor-board`（缺失时自动克隆）。

## 何时主动上报

在执行重构开发时，遇到以下任一节点应**主动上报**（若用户未提前授权自动 push，先说明上报摘要再推送）：
1. **完成任务或过门禁**：更新对应任务状态/进度并上报已完成项与验证证据。
2. **发现外部或跨泳道卡点**：立即用 `blocker-add` 登记 `P0`/`P1`/`P2` 卡点、影响泳道、缓解动作与预计解除日；卡点解除后及时 `blocker-resolve`。
3. **每日结束 / 评估发生变化**：用 `report` 或 `assess` 刷新泳道**可完成性评分（0–100）**与简明判断理由（下周六 01-09 前能否接通）。

## 核心命令（零依赖 Python 3）

脚本路径：本技能目录下的 `scripts/board_cli.py`。

```bash
# 1. 拉取并查看全局进度、活跃卡点与各泳道可完成性
python3 <skill-dir>/scripts/board_cli.py status

# 2. 更新单项任务进度（自动同步并生成上报动态）
python3 <skill-dir>/scripts/board_cli.py task-update \
  --lane lane-b --task B-01 --status in_progress --progress 60 --feasibility 75 \
  --author "成员 B" --note "已完成美站拨测，正在测英德站国家码"

# 3. 主动上报进展与泳道可完成性
python3 <skill-dir>/scripts/board_cli.py report \
  --lane lane-a --author "熊文杰" \
  --summary "冻结 4 份跨端契约并完成新分支创建" \
  --completed "A-01 三仓拉新分支" --completed "A-02 契约评审通过" \
  --next "启动 D-01 toolhub 骨架与 A-03 意图改造" \
  --feasibility 78 --rationale "契约已对齐，等待 B-01 锁死中台可用清单"

# 4. 新增卡点
python3 <skill-dir>/scripts/board_cli.py blocker-add \
  --lane lane-b --severity P0 \
  --title "1688 同款能力缺失变体库存字段" \
  --detail "中台试调返回字段缺少 skuStock" \
  --impacted lane-b,lane-a --owner "成员 B" \
  --mitigation "同步中台补字段或一期降级" --eta 2027-01-04

# 5. 解除卡点
python3 <skill-dir>/scripts/board_cli.py blocker-resolve \
  --lane lane-b --id BLK-B1 --note "已完成中台拨测并书面确认本期清单"

# 6. 仅更新泳道可完成性评估
python3 <skill-dir>/scripts/board_cli.py assess \
  --lane lane-c --author "时忻序" --score 85 \
  --summary "card-kit 主体已通，剩余暗色与窄屏验收"
```

### 常用参数
- `--dry-run`：仅预览将写入的 JSON，不改文件、不推送。
- `--no-push`：本地写入并校验生成 `board.generated.json`，不提交推送。
- `--via-issue`：尚未获得仓库协作者 push 权限时，自动通过 `gh issue create` 提交结构化进展 Issue。

## 安全底线
- 严禁在上报摘要、备注、卡点详情或任务说明中写入密码、Token、API Key、Cookie、私钥或完整手机号；`board_cli.py` 与 CI 均内置正则门禁，命中即阻断提交。
- 写操作前会自动执行 `git pull --rebase`；因各泳道文件相互独立且上报动态采用时间戳独立文件，并行提交基本零冲突。
