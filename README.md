# 魔方全域重构进度画板与方案中心（`mofang-refactor-board`）

用于协同推进 **2026-12-30 ~ 2027-01-09（下周六）** 全域重构（数据中台一刀切 · `services/toolhub` · 自管新计费 · 对话流 V2 · 工作流 V2 · `pre → dev` 双线同步），集中承载**全套定稿重构方案（`docs/`）**、**零冲突实时进度看板**与**支持自动热更新的 AI 协同技能（`skill/mofang-sprint-board` v2.1）**。

- **在线画板与方案查阅（GitHub Pages）**：https://xiaojiecode.github.io/mofang-refactor-board/
- **三仓统一开发分支**：`refactor/20261230-toolhub-v2`（基于最新 `origin/dev`，不 rebase 老 `20261223` 分支）

![pre 与 dev 双线并行研发路线图](./docs/assets/team-parallel-route.drawio.png)

---

## 一、四人泳道分工基线

| 泳道 | 负责人 | 主责模块 |
| --- | --- | --- |
| `lane-a` | **熊文杰** | 契约冻结 · 对话流 V2 框架 · L0/L1 意图 · 20 位官方专家包 · 前端 ToolHub/7直调点接线 · `pre → dev` 每日 17:30 同步 |
| `lane-b` | **王炜** | 数据中台能力适配与拨测 · 同题双盲质量评测 · 精修覆盖配置 · 工作流 24 个生产节点（13 条官方流） |
| `lane-c` | **时忻序** | `card-kit` 统一收口 · V2 新积木 · `card-host/v099/` 白名单安全清理 · 暗色/窄屏/焦点/老会话验收 |
| `lane-d` | 待认领（暂由熊文杰并行 AI 托管） | `services/toolhub` 独立服务 · Builtin/`ecom`/`config` 切流 · 自管新计费 · `mofang_file` 多版本/`seq` |

---

## 二、全套重构方案文档（`docs/`）

| 序号 | 文档 | 说明 |
| --- | --- | --- |
| **00** | [方案总索引与 10 条高危防坑红线](./docs/README.md) | 源码深扫 10 条防炸雷红线与核心导航 |
| **01** | [魔方全域重构统筹方案（v2 深扫版）](./docs/master-refactor-plan.md) | 五大支柱架构、`toolhub` 隔离、Builtin 全家桶、自管计费、V2 与 24 节点分档 |
| **02** | [魔方零兼容统一迁移方案](./docs/unified-migration-plan.md) | 7 个 PG 物理库 9 类对象表清单、触发器/分区表防坑、停写 Runbook 与回滚 |
| **03** | [重构后产品实际风险与效果问题清单](./docs/product-risks-and-impact.md) | 能力断层、7 类效果波动、计费体感变化与 `G1`–`G6` 量化红线 |
| **04** | [数据中台接入架构对比与效果预期评估](./docs/architecture-risk-assessment.md) | 直连 vs 数据中台一刀切对比、8 项结构性根因与上线指标预期 |
| **05** | [全域重构档期与每日硬产出计划](./docs/sprint-schedule.md) | `Day 0`–`Day 6 (01-09 周六)` 逐日硬产出、`pre → dev` 规则与三仓门禁命令 |
| **06** | [魔方 AI 流式对话 V2 实现与验收规范](./docs/chat-v2-spec.md) | `FlowPresentation` 契约、部分交付/二轮承接 + **`mf-client` React/TS 真实目录映射** |

---

## 三、团队一键同步 Skill（自带自动更新 `self-update`）

### 1. 新机器首次一行安装（自动同步至工作区 `.agents/skills` + `.claude/skills` 及全局目录）

**macOS / Linux**：
```bash
curl -fsSL https://raw.githubusercontent.com/xiaojiecode/mofang-refactor-board/main/install.sh | bash
```

**Windows PowerShell**：
```powershell
irm https://raw.githubusercontent.com/xiaojiecode/mofang-refactor-board/main/install.ps1 | iex
```

*(或已克隆本仓库后直接执行 `python3 scripts/install_skill.py`)*

### 2. 技能自动热更新与手动更新
- **自动热更新**：每次运行 `status`、`plan`、`tasks`、`report`、`task-update` 拉取最新数据时，CLI 会自动校验仓库内 `skill/mofang-sprint-board/` 的 SHA256 指纹并热更新本机全部已安装副本（同步更新本地 `~/.cache/mofang-refactor-board/docs/` 方案）。
- **手动检查/更新**：
  ```bash
  python3 ~/.agents/skills/mofang-sprint-board/scripts/board_cli.py self-update --check
  python3 ~/.agents/skills/mofang-sprint-board/scripts/board_cli.py self-update
  ```

### 3. AI 与研发高频命令（零第三方依赖 Python 3）

```bash
# 查看 10 条源码深扫高危红线 + 三仓验收命令（AI 开工前必跑）
python3 ~/.agents/skills/mofang-sprint-board/scripts/board_cli.py plan --redlines

# 查看某位成员的任务单与验收标准
python3 ~/.agents/skills/mofang-sprint-board/scripts/board_cli.py tasks --owner "王炜"

# 查看全局进度、活跃卡点与可完成性
python3 ~/.agents/skills/mofang-sprint-board/scripts/board_cli.py status

# 更新单项任务进度
python3 ~/.agents/skills/mofang-sprint-board/scripts/board_cli.py task-update \
  --lane lane-b --task B-01 --status in_progress --progress 60 --feasibility 72 \
  --author "王炜" --note "已完成美站与 TK 拨测，正在核验英德站点国家码"

# 主动上报阶段进展与可完成性
python3 ~/.agents/skills/mofang-sprint-board/scripts/board_cli.py report \
  --lane lane-a --author "熊文杰" \
  --summary "完成三仓统一新分支与 4 份跨端契约冻结" \
  --completed "A-01 新分支就绪" --completed "A-02 契约冻结" \
  --next "推进 D-01 toolhub 骨架" \
  --feasibility 78 --rationale "主线与深扫防坑清单已齐，待 B-01 锁死中台清单"
```

尚未获得仓库 Collaborator push 权限时，在任意写命令末尾加 `--via-issue`，仓库 GitHub Actions 会自动校验并合入看板。

---

## 四、公共仓库安全红线
本仓库为公共临时协同看板，**严禁提交任何密码、Token、API Key、Cookie、私钥、完整手机号、本机个人绝对路径（如 `/Users/...`）、内网私有 IP 或生产数据库实例名**（本地 CLI 与 GitHub Actions 均开启全量 JSON + Markdown 正则阻断门禁）。重构收官后可整体归档删除。
