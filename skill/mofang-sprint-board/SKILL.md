---
name: mofang-sprint-board
description: 魔方全域重构 GitHub 公共进度画板与方案协同技能（v2.1 自更新版）。用于同步/自更新本技能与全套重构方案文档（docs/），查询泳道任务、源码深扫高危红线、整体进度、活跃卡点与可完成性，并在完成阶段任务、遇到阻塞或评估风险时主动向 xiaojiecode/mofang-refactor-board 上报进展、卡点与可完成性评分。支持协作者直推与非协作者 Issue 自动入库双模式。
---

# 魔方全域重构进度画板与方案协同（`mofang-sprint-board` v2.1）

依托 GitHub 公共仓库 `xiaojiecode/mofang-refactor-board` 及其 GitHub Pages 在线画板，让参与全域重构的三位核心成员（**熊文杰 / 王炜 / 时忻序** 及各自 AI 代理）共享同一套定稿方案、高危防坑红线与零冲突进度看板，并支持**技能自动更新与跨机器一键同步**。

## 四条泳道与分工基线（`2026-12-30 ~ 2027-01-09` 周六）

| 泳道 ID | 负责模块 | 负责人 |
| --- | --- | --- |
| `lane-a` | 契约冻结 · 对话流 V2 框架 · L0/L1 意图 · 20 位专家包 · ToolHub/7直调点接线 · `pre→dev` 每日 17:30 同步 | **熊文杰** |
| `lane-b` | 数据中台适配与拨测 · 同题双盲评测 · 精修覆盖配置 · 工作流 24 个生产节点（13 条官方流） | **王炜** |
| `lane-c` | `card-kit` 统一收口 · V2 新积木 · `card-host/v099/` 白名单安全清理 · 暗色/窄屏/焦点/老会话验收 | **时忻序** |
| `lane-d` | `services/toolhub` 独立服务 · Builtin/`ecom`/`config` 切流 · 自管新计费 · `mofang_file` 多版本/`seq` | 待认领（暂由熊文杰并行 AI 托管） |

- **三仓统一开发分支**：`refactor/20261230-toolhub-v2`（基于最新 `origin/dev`，严禁 rebase 老 `20261223` 分支）
- **在线画板与方案阅读**：`https://xiaojiecode.github.io/mofang-refactor-board/`
- **仓库地址**：`https://github.com/xiaojiecode/mofang-refactor-board`
- **本地缓存目录优先级**：环境变量 `MOFANG_BOARD_DIR` → 当前目录（若为画板仓根）→ `~/.cache/mofang-refactor-board`（首次运行自动克隆，内含 `docs/` 全套定稿方案）。

---

## 一、技能自更新与团队成员首次同步

1. **日常自动自更新**：执行 `status`、`plan`、`tasks`、`report`、`task-update` 等联网拉取命令时，`board_cli.py` 会自动比对远端仓库 `skill/mofang-sprint-board/` 的 SHA256 指纹；一旦仓库技能升级，**会自动热更新本机已安装的技能副本**并同步最新 `docs/` 方案（若提示已升级，请重新阅读本 `SKILL.md`）。
2. **手动触发检查 / 强制自更新 / 安装到工作区或全局目录**：

```bash
# 检查远端是否有新版技能与方案（只读不改文件）
python3 <skill-dir>/scripts/board_cli.py self-update --check

# 拉取最新仓库并自动更新本机所有已安装的 mofang-sprint-board 副本（保留软链结构）
python3 <skill-dir>/scripts/board_cli.py self-update

# 将技能一键安装/同步到当前工作区（.agents/skills + .claude/skills）及用户全局技能目录
python3 <skill-dir>/scripts/board_cli.py self-update --install --target all
```

3. **其他同事新机器零门槛首次安装**：
   - macOS / Linux：`curl -fsSL https://raw.githubusercontent.com/xiaojiecode/mofang-refactor-board/main/install.sh | bash`
   - Windows PowerShell：`irm https://raw.githubusercontent.com/xiaojiecode/mofang-refactor-board/main/install.ps1 | iex`

---

## 二、开工前必查：读取同步方案、10 条深扫红线与个人任务单

开始任何重构编码前，**先用 `plan` 和 `tasks` 加载权威方案与验收门禁**，避免踩入源码深扫已排明的坑位（如误删 `local_library_ops`、整删 `card-host/v099/`、全表置零 `pricing_rule`、漏改 `resolveBillIdentity` 或 `expert_version` 不可变触发器）：

```bash
# 1. 查看已同步到本地的全部 7 份重构方案路径（可直接用 read_file 读取本地路径）
python3 <skill-dir>/scripts/board_cli.py plan

# 2. 一键打印「源码深扫 10 条高危防坑红线 + 三仓标准验收门禁命令」
python3 <skill-dir>/scripts/board_cli.py plan --redlines

# 3. 按代号全文查看某份方案（readme | master | migration | risks | assessment | schedule | chat-v2）
python3 <skill-dir>/scripts/board_cli.py plan --show master

# 4. 在全套方案中按关键词检索契约或表名（例如 SettleReservation / siteFormat / v099）
python3 <skill-dir>/scripts/board_cli.py plan --search "SettleReservation"

# 5. 查看某位成员或泳道的待办/进行中任务及验收标准（支持 --owner / --lane / --milestone / --status）
python3 <skill-dir>/scripts/board_cli.py tasks --owner "王炜"
python3 <skill-dir>/scripts/board_cli.py tasks --lane lane-c --milestone D1
```

---

## 三、何时主动上报进度、卡点与可完成性

推进重构任务时，遇到以下节点应**主动上报**（若用户未预先授权自动 push，先告知摘要再推送）：
1. **开始或完成某项任务 / 过门禁**：用 `task-update` 更新任务状态（`todo` / `in_progress` / `blocked` / `done`）、完成度百分比与验证证据。
2. **发现外部缺口或跨泳道阻塞**：立即用 `blocker-add` 登记 `P0`/`P1`/`P2` 卡点、受影响泳道、缓解措施与预计解除日；解除后及时 `blocker-resolve`。
3. **每日收尾（含 17:30 `pre → dev` 同步后）或风险变化**：用 `report` 或 `assess` 刷新泳道**可完成性评分（0–100）**与判断理由（`01-09` 周六前能否高质量接通）。

```bash
# 1. 查看全局进度、活跃卡点与各泳道可完成性
python3 <skill-dir>/scripts/board_cli.py status

# 2. 更新单项任务状态与进度（--author 仅记录提交人，不会篡改泳道默认负责人）
python3 <skill-dir>/scripts/board_cli.py task-update \
  --lane lane-b --task B-01 --status in_progress --progress 60 --feasibility 72 \
  --author "王炜" --note "已完成美站与 TK 拨测，正在核验英德站点 siteFormat 与 1688 字段"

# 3. 主动上报阶段进展与泳道可完成性
python3 <skill-dir>/scripts/board_cli.py report \
  --lane lane-a --author "熊文杰" \
  --summary "三仓切出 refactor/20261230-toolhub-v2 并冻结 4 份跨端契约" \
  --completed "A-01 三仓新分支就绪" --completed "A-02 契约冻结广播" \
  --next "推进 D-01 toolhub 骨架与 A-03 L0/L1 意图改造" \
  --feasibility 78 --rationale "契约与深扫防坑清单已对齐，等待 B-01 锁定中台可用表"

# 4. 登记或解除卡点
python3 <skill-dir>/scripts/board_cli.py blocker-add \
  --lane lane-b --severity P0 \
  --title "1688 同款能力缺失变体库存字段" \
  --detail "中台试调返回缺少 skuStock 字段" \
  --impacted lane-b,lane-a --owner "王炜" \
  --mitigation "协调中台补字段或本期降级为标题搜款" --eta 2027-01-04

python3 <skill-dir>/scripts/board_cli.py blocker-resolve \
  --lane lane-b --id BLK-B1 --author "王炜" --note "已完成全量拨测并与产品书面签收本期清单"

# 5. 单独更新泳道可完成性评估
python3 <skill-dir>/scripts/board_cli.py assess \
  --lane lane-c --author "时忻序" --score 85 \
  --summary "card-kit 主体与 v099 白名单清理全绿，进入真流式与暗色窄屏验收"
```

### 权限与预览选项
- `--dry-run`：仅输出将写入的 JSON 预览，不改文件、不推送。
- `--no-push`：本地写入并校验生成 `data/board.generated.json`，不执行 `git commit/push`。
- `--via-issue`：尚未加入仓库 Collaborator 时，任意写命令（`task-update` / `report` / `blocker-add` / `blocker-resolve` / `assess`）均可追加 `--via-issue`，通过 `gh issue create` 提交结构化 Issue，仓库 GitHub Actions 会自动校验并合入画板数据！

## 四、安全红线
- 仓库为**公开（Public）协同仓库**：**严禁**在上报内容、备注、卡点或同步文档中写入密码、Token、API Key、Cookie、私钥、完整手机号、本机个人绝对路径（如 `/Users/<name>/...`）、内网测试机 IP 或生产数据库实例标识。`board_cli.py` 与 CI `build_board.py` 均内置全量扫描门禁，命中即阻断。
