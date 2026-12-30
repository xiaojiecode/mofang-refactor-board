# 全域重构档期与每日产出计划（全程 AI 开发 · 目标 01-09 周六接通）

> **日历核对**：今天 **2026-12-30（周三）**，明天 **12-31（周四）**，元旦假期 **01-01（周五）– 01-03（周日）**，下周主力冲刺为 **01-04（周一）– 01-09（周六）共 6 个工作日**。
> **统一集成开发分支**：`mofang-server`、`mf-client`、`nodes/mofang_nodes` 统一从最新 `origin/dev` 切出 `refactor/20261230-toolhub-v2`（严禁 rebase 老 `20261223` 分支）。
> **“整体接好”定义**：截至 **01-09（周六）**，`services/toolhub` + 自管新计费 + 数据中台对接 + `services/ecom`/`services/config` 切流 + 前端 ToolHub/Code Mode + 对话流 V2 + 18+2（共 20 位）官方专家包 + 24 个工作流生产节点（13 条官方工作流）**全端联调跑通、双盲评测与克隆库迁移彩排过线、`pre → dev` 同步清零、6 条硬闸门（`G1`–`G6`）签收具备切流条件**。
> **配套文档**：[魔方全域重构统筹方案](./master-refactor-plan.md) · [零兼容统一迁移方案](./unified-migration-plan.md) · [产品风险与效果清单](./product-risks-and-impact.md) · [架构对比风险评估](./architecture-risk-assessment.md)

---

## 一、整体节奏与四人泳道映射（画板 `lane-a` ~ `lane-d`）

```mermaid
flowchart LR
    D0["12/30-12/31<br/>Day 0: 契约冻结<br/>+ 中台拨测 (G1)"] --> HOL["01/01-01/03<br/>元旦假期<br/>(不排硬交付)"]
    HOL --> D1["01/04 周一<br/>Day 1: 底座成型<br/>(toolhub+计费+积木)"]
    D1 --> D2["01/05 周二<br/>Day 2: 垂直贯通<br/>(ToolHub+V2+工作流)"]
    D2 --> D3["01/06 周三<br/>Day 3: 12:00全端合拢(G2)<br/>(专家包+24节点+迁移CLI)"]
    D3 --> D4["01/07 周四<br/>Day 4: 回归评测<br/>(盲测+对账+克隆库彩排)"]
    D4 --> D5["01/08 周五<br/>Day 5: 缺陷清零<br/>+ 二轮复测 + pre合入"]
    D5 --> D6["01/09 周六<br/>Day 6: 封版验收<br/>(G3~G6签收 → 切流窗口)"]
```

| 画板泳道 | 负责人 | 主责模块与任务编号 | 协同与分担边界 |
| --- | --- | --- | --- |
| **`lane-a`（业务编排与对话流）** | **熊文杰** | `A-01`~`A-10`：建分支与 4 份契约冻结、前后端 L0/L1 意图路由、前端 ToolHub + 7 处直调点 + Code Mode `effectMode`、对话流 V2 框架（`FlowPresentation`/集合账本/弹性 Loop/`EXEC99-2`）、20 位官方专家包、迁移 CLI、对话回归/计费对账/克隆库彩排、每日 17:30 `pre → dev` 同步 | 统筹跨端契约冻结与每日合入；无第 4 位后端时用独立 Worktree AI 会话并行托管 `lane-d` |
| **`lane-b`（数据中台与工作流）** | **王炜** | `B-01`~`B-07`：数据中台全量接口拨测与缺口定表、精修覆盖配置与沙盒实测、同题双盲评测题库、`services/workflow` 切 `toolhub`、24 个生产节点 A/B/C 分档迁移（覆盖全部 13 条官方工作流 + 主流外节点收口）、工作流回归与双盲评测签收 | Day 0 优先锁定 `B-01` 清单解锁全员；若有额外人手分担节点，王炜聚焦中台覆盖与双盲评测 |
| **`lane-c`（对话流组件与视觉）** | **时忻序** | `C-01`~`C-05`：`FlowPresentation` props 与 `card-kit` 积木拆解、`card-kit` 主体收口（行内协作区/状态栏联动/单专家无框/`message.tsx` 与右栏回看修复）、V2 新积木与 `card-host/v099/` 白名单安全清理、真流式与老会话静态快照联调、暗色/窄屏/焦点验收与复测 | 独立推进前端组件收口与多态视觉验收，零后端数据库阻塞 |
| **`lane-d`（后端底座与新计费）** | **待认领（暂由熊文杰并行 AI 托管）** | `D-01`~`D-04`：`services/toolhub/` 隔离骨架与 zero-import 门禁、中台同步 + Builtin 全套重写（ERP/CRM 15 工具/ecom/媒体编排/价卡/类目）+ `services/config` 专家校验器与 `services/ecom` 切流、`services/user` 新计价规则表 + `SettleReservation`/`resolveBillIdentity` + `toolhub` 计费中间件、`mofang_file` 素材多版本与 `mf_clond` 快照 `seq` | 若增派第 4 位后端研发，可整条 `lane-d` 独立接手 |

---

## 二、逐日档期与硬产出清单（全任务 ID 对齐画板）

### Day 0：12-30（周三下午）– 12-31（周四）【契约冻结与中台摸底 · 硬闸门 `G1`】

| 泳道 / 负责人 | 当日动作（附任务 ID） | 硬产出与 `12-31 18:00` 门禁 |
| --- | --- | --- |
| **`lane-a` & `lane-d`<br>熊文杰** | • **`A-01`**：核对保留主仓未提交改动，三仓从最新 `origin/dev` 拉出 `refactor/20261230-toolhub-v2`，摘取 `20261223` 8 项纯净资产；用 `dbx` 查 `mofang_config.expert WHERE official = true` 锁定 2 个库内官方专家 ID<br>• **`A-02`**：冻死 4 份跨端契约（① `ToolSpec` 与 `overrides/*.yaml` 枚举；② `idl/toolhub.thrift` 与 `:8845` / 网关 `/v1/client/tools/*`；③ `toolhub_pricing_rule` 计价键与 `product_library_ops`/`crm_ops`/`env_ops`/`shop_auth_ops` 收口边界，明确保留 `local_library_ops` 与 `usePageTools`；④ `FlowPresentation` TS 接口与快照 `seq` 结构）<br>• **`D-01`**：搭建 `mofang-server/services/toolhub/` 隔离骨架（含 `ModelCatalogService` 承接入口、`pkg/middleware/common.go` 脱敏注册、CI 禁止 import `services/tool`、登记 `audit_sql_migrations.py`） | • 三仓 `refactor/20261230-toolhub-v2` 推送远端<br>• 4 份冻结契约广播全员<br>• `services/toolhub/` 编译与 zero-import 门禁全绿 |
| **`lane-b`<br>王炜** | • **`B-01`**：批量拨测数据中台现有全部能力（可用性、延迟、字段饱满度、`siteFormat` 国家码、缓存）；重点核查非美 Amazon、1688、Temu、Shopee/Walmart、多模态与原业务 MCP 替代；确认是否将未进官方流且绑死 `aoxia_*` 的 `product-research`、`product-research-dedup-v2` 归档入 `NON_PRODUCTION_NODE_CODES` | • **【硬闸门 `G1`】** `12-31 18:00` 前锁定《中台上线可用 / 降级建议 / 暂下线》表 + 《上游单次消耗参考表》 |
| **`lane-c`<br>时忻序** | • **`C-01`**：对齐 `FlowPresentation` props 与 `card-kit` 3+1 目录收口清单；划定 `TeamCard*`（16 文件）替换范围与 `card-host/v099/` 13 个可删旧卡白名单（保护 `business-data` 共享图表与 `report-*` 图文报告引擎） | • `card-kit` 积木拆解表、白名单核对单与本地 mock 数据集 |

> **元旦假期（01-01 周五 – 01-03 周日）**：不排硬交付；王炜可选挂机跑中台长耗时批量质量评测脚本，节后直接收结果。

---

### Day 1：01-04（周一）【独立底座与组件主体成型】

| 泳道 / 负责人 | 当日动作 | 硬产出与当日门禁 |
| --- | --- | --- |
| **`lane-d` & `lane-a`<br>熊文杰** | • **`D-02`**：实现 `toolhub` 定时拉取中台合并索引 + `search`/`call`/`raw_probe`；完成 Builtin 适配层重写（ERP 含商品库/经营看板/TikTok 物流价卡/三级类目字典、CRM 15 工具+退订黑名单、`ecom` 批次桥接、套图/视频多步编排、合规报告导出投影）；同步改造 **`services/config`（`expert/tool_catalog.go`）**、**`services/ecom`** 与 **`gateway/handlers/selection_category.go`**<br>• **`D-03`**：落地 `mofang_credit` `toolhub_pricing_rule` 表 + `credit_reservation.biz_id` 扩 `varchar(256)` + `ListToolPricingRules` + 单事务 **`SettleReservation`** + **`resolveBillIdentity` 注册 `"toolhub_v2"` 透传 `bill_title`** + `toolhub` 统一计费中间件（缺规则强阻断）<br>• **`A-03`**：同源改造后端 L1 `intent_classify.go` + 前端 L0 `intent-router/l0-rules.ts`；清理 `codex-config.ts` 8 个废弃 HTTP MCP 至 `RETIRED_MCP_SERVERS`，更新 8 个 `.templateprompt` 与内置技能模板<br>• **`A-10`（17:30）**：首次节后 `pre → dev` 差异盘点合入 | • `services/toolhub` 本地可启可调，zero-import 绿灯<br>• `make check-sql` + `make test-sql`（零 SKIP）全绿<br>• 新扣费实测可落入 `credit_bill_summary` 且账单标题正确<br>• L0/L1 意图与提示词单测全绿 |
| **`lane-b`<br>王炜** | • **`B-02`**：补齐全部可用中台能力的精修覆盖配置（`overrides/*.yaml`：中文摘要/`useWhen`/`avoidWhen`/`platforms`/`siteFormat`/`effectMode`/`pricingKey`），在沙盒跑通核心查询与多模态调用<br>• **`B-03`**：搭建重构前后同题双盲评测题库（覆盖美站、英/德非美站、合规正负样本、1688 货源及 20–30 组生图/视频原图） | • 全量可用能力覆盖配置合入<br>• 双盲评测题库与基线样本落盘 |
| **`lane-c`<br>时忻序** | • **`C-02`**：完成 `card-kit` 主体收口——实现多专家行内协作区、任务状态栏联动、单专家无协作外框容器；同步改造 `message.tsx`（解除 `teamAbsorbsReply` 吞字）与 `output-subagent-workspace.tsx`（修复终态自动关右栏页签） | • 本地 mock 态单专家/多专家/右栏回看全部可交互预览 |

---

### Day 2：01-05（周二）【全端垂直贯通】

| 泳道 / 负责人 | 当日动作 | 硬产出与当日门禁 |
| --- | --- | --- |
| **`lane-a` & `lane-d`<br>熊文杰** | • **`A-04`**：前端 ToolHub 接线（保留 `/v1/client/tools/catalog` ETag 快照缓存 + 正交检索；收口 `product_library_ops` 等重叠工具；修复 `hub-code-mode-data.ts` 子专家快照读取并切为 `effectMode === 'read'` 放行；改齐 **7 处绕过 ToolHub 的 `gw.*` 硬编码调用点**）<br>• **`A-05`**：落地 `FlowPresentation.resolve`、`handoff-data-store.ts` 确定性集合账本与分级弹性 Loop，改齐 `coordinator.ts`（`6/6/4`）与 `core-catalog.ts`（`team_plan_dispatch` `maxItems: 6`）<br>• **`D-04`**：落地 **`mofang_file.file`** 素材多版本（含 `(workspace_id, asset_group_id)` 分区唯一索引与 `schema_pg_test.go` 分区基表测试）及 `services/cloud`（`mf_clond`）快照 `seq` 同步接口<br>• **`A-10`（17:30）**：当日 `pre → dev` 同步 | • `mf-client` `typecheck` + 定向单测全绿<br>• 本地对话流跑通 `tool_search` → `tool_call` / `code_mode` → `toolhub` → 计费出账<br>• `mofang_file` PG 迁移测试零 SKIP 通过 |
| **`lane-b`<br>王炜** | • **`B-04`**：改造 `services/workflow` 执行通道切向 `services/toolhub`；升级 `mofang_nodes` `tooling/sync-contracts/tools.mjs` 拉取带 `@semver` 目录并启用 `TC-06`；完成 **A 档（9 个 `dp_*` 节点）+ B 档（6 个纯一方节点）** 迁移校验 | • `services/workflow` 单测全绿<br>• 前 15 个生产节点过 `TC-06` 与 `gates` |
| **`lane-c`<br>时忻序** | • **`C-03`**：完成 V2 新积木（同源可点指标 + 右侧筛选联动、部分交付二轮确认卡、方案确认撤销卡）；按白名单清理 `card-host/v099/` 13 个旧结果卡并验证 `business-data` 与 `generate_report` 零受损 | • 全部 V2 积木与 `generate_report` / `business-data` 类型检查及单测全绿 |

---

### Day 3：01-06（周三）【中午 12:00 首次全端合拢 · 硬闸门 `G2`】

| 泳道 / 负责人 | 当日动作 | 硬产出与当日门禁 |
| --- | --- | --- |
| **`lane-a`<br>熊文杰** | • **12:00 合拢联调（`G2`）**：打通 `mf-client` ↔ `gateway` ↔ `toolhub` ↔ 中台 ↔ `user` 新计费 ↔ `workflow` / `ecom`<br>• **`A-06`**：更新 `scripts/upgrade-experts-v2.mjs` 并批量重写发布 **18+2（共 20 位）官方专家包**（清零供应商名、最小域授权、合入 V2 交付与二轮规范，下线 `/toomcp` 10 个 demo 工具引用）<br>• **`A-07`**：编写 `scripts/migrate-cutover/` 5 个一次性迁移 CLI（遵循 `pricing_rule` 精确过滤、`expert_version` 追加新版本不 UPDATE、`mofang_file` 分区回填、`mf_workflow_node_instance` + `tc_task_plan` + `ecom_capability` 覆盖）<br>• **`A-10`（17:30）**：当日 `pre → dev` 同步 | • **【硬闸门 `G2`】** 端到端全链路打通<br>• `ForbiddenVendorTokens`、工具引用存在性、主控/子代理隔离门禁全绿<br>• 迁移 CLI `--dry-run` 跑通 |
| **`lane-b`<br>王炜** | • **`B-05`**：攻坚完成剩余 **C 档重度三方耦合生产节点**（`market-analysis`、`product-evaluation`、`supplier-sourcing`、`product-optimization`、`product-publishing`、`compliance`、`product-sourcing-collection`，并完成已确认旧节点归档），覆盖全部 **13 条官方工作流**与主流外生产节点 | • 全仓 24 个生产节点 `node tooling/cli.mjs gates`（含 `TC-06`）与 `npm run verify` 100% 全绿 |
| **`lane-c`<br>时忻序** | • **`C-04`**：对接真实流式事件与快照 `seq` 恢复，验证多专家完成后自动收起并跳右栏工作区、以及历史 `TeamPlanSnapshot` 老会话只读静态回放无白屏 | • 真后端驱动下无白屏/闪烁/错位；老会话抽检可读 |

---

### Day 4：01-07（周四）【同题双盲评测、全量回归与克隆库迁移彩排】

| 泳道 / 负责人 | 当日动作 | 硬产出与当日门禁 |
| --- | --- | --- |
| **`lane-a`<br>熊文杰** | • **`A-08`**：① 跑 `mofang-chat-regression`（20 位专家核心场景、双模型对比、Code Mode 批量测算、并发 4 排队、部分交付二轮补选）及处理中心 `/v1/ecom/*` 回归；② 跑新计费全场景对账（单次扣费进账单列表、`SettleReservation` 预冻结退差/0 元全退、`cache=true` 照扣、复合合 1 笔账、全败不扣、`unknown` 挂起、主对话 LLM `model_price` 正常计费）；③ 在克隆库完整彩排一次迁移 CLI（`--dry-run` → `--apply` → `--verify`）并演练一次快照回滚<br>• **`A-10`（17:30）**：当日 `pre → dev` 同步 | • 计费余额与账单汇总对账差额严格为 **0**<br>• 克隆库迁移耗时记录、S4 断言与回滚 RTO 验证完备 |
| **`lane-b`<br>王炜** | • **`B-06`**：执行 `mofang-workflow-regression`（13 条官方工作流 + 异步预冻结 + 余额不足拦截）及**重构前后同题双盲对比评测**（美站 + 英/德非美站 + 合规正负样本 + 1688 + 20–30 组生图/视频主观打分） | • 13 条官方工作流实测报告<br>• 首轮双盲评测明细（过线 / 需调参 / 建议暂下线） |
| **`lane-c`<br>时忻序** | • **`C-04`（续）**：完成窄屏、暗色模式、键盘焦点、大列表翻页勾选、空集/部分交付/异常态全面视觉走查并集中修复 UI P0/P1 | • 视觉与交互走查问题单闭环 |

---

### Day 5：01-08（周五）【缺陷清零、二轮复测与 `pre → dev` 全量收口】

| 泳道 / 负责人 | 当日动作 | 硬产出与当日门禁 |
| --- | --- | --- |
| **`lane-a`<br>熊文杰** | • 集中清零 Day 4 暴露的后端/计费/对话流/迁移脚本 P0/P1 缺陷并复跑受影响回归<br>• **`A-10`**：执行封版前 **`pre → dev` 全量 diff 逐项审计与合入**（核查 `pre` 期间老 `services/tool` 的所有一方业务/计费修复是否 100% 在 `services/toolhub` 复刻） | • `pre → dev` 同步台账清零<br>• 对话流、计费与迁移二轮复测全绿 |
| **`lane-b`<br>王炜** | • **`B-07`**：复测调参/修复后的中台能力与工作流节点（含 `mf_node_rollout_job` 工作流实例刷新验证），输出最终版双盲评测报告与《上线可用 / 降级 / 暂下线》定稿签收单 | • 最终版双盲评测签收单 & 工作流二轮复测全绿 |
| **`lane-c`<br>时忻序** | • **`C-05`**：完成修复后的暗色/窄屏/大列表/焦点/老会话只读二次回归验收 | • UI P0/P1 零遗留签收 |

---

### Day 6：01-09（周六）【封版冒烟、6 闸门签收与切流窗口】

| 时段 | 核心动作（`A-09`） | 硬闸门核验（`G3`–`G6` 全过才切生产） |
| --- | --- | --- |
| **上午（09:30–12:00）** | 内部团队半天**全量实测冒烟**；最后一次核对昨夜/当日 `pre` 有无新增热修需补合入 `dev` | • **`G3`**：双盲评测核心准确率、合规召回率与生图可用率 ≥ 基线<br>• **`G4`**：自管计费 100% 规则覆盖、零静默 0 扣费、账单页展示与余额对账差额 = 0<br>• **`G5`**：全部 CI 门禁绿灯 + 克隆库迁移与回滚彩排通过 + 老会话打开零白屏<br>• **`G6`**：`pre → dev` 同步零遗漏签收 |
| **下午（14:00–17:00）** | 产品/财务签收最终切流范围表与新单价表；准备受影响用户通知文案；核对发布 Runbook 与 7 个物理库备份指令 | 全部发布前置签收完成 |
| **晚间低峰（或顺延至 01-11 周一）** | 若 `G1`–`G6` 全绿：按 `unified-migration-plan.md` 执行停写 → 排空 → 一次性迁移 → 按序发布新栈（含 `user`/`toolhub`/`config`/`cloud`/`ecom`/`workflow`/`gateway`/专家包/节点 rollout/`mf-client`） → `S7` 真实扣费冒烟 → 放流盯盘 24h<br>*若仍有任一闸门未过：保持封版就绪，修完次周一切流，绝不带账务或阻塞问题强切* | `S4` 断言 + `S7` 四项必测冒烟 100% 通过 |

---

## 三、双线并行治理（`pre` → `dev`）与各仓门禁速查表

### 1. `pre → dev` 每日 17:30 同步铁律（任务 `A-10`）
- **非 `services/tool/` 改动**：涉及 `gateway`、`services/user`、`services/workflow`、`services/config`、`services/ecom`、`mf-client`、`mofang_nodes` 的 `pre` 提交直接合入 `refactor/20261230-toolhub-v2` 并跑受影响单测；
- **老 `services/tool/` 改动（严禁盲搬）**：一方业务/ERP/CRM/合规/计费口径修复必须在 `services/toolhub/` 复刻并补单测；老三方适配器专属修复登记为“随老目录退场免同步”；每次同步把 `pre` commit SHA 记录到画板 `A-10` 备注。

### 2. 三仓核心自动化验收命令速查（禁止在 `mf-client` 跑无过滤全量 `npm test`）

| 仓库 | 验收项 | 标准执行命令 |
| --- | --- | --- |
| **`mofang-server`** | `toolhub` 零引用老 `tool` 检查 | `go list -deps ./services/toolhub/... \| (! grep -E '^mofang/services/tool(/\|$)')` |
| **`mofang-server`** | SQL 静态门禁与真实 PG 迁移测试 | `make check-sql && make test-sql`（必须零 `SKIP`） |
| **`mofang-server`** | 专家包禁词、意图同源与 `toolhub` 单测 | `go test ./pkg/tooltaxonomy/... ./services/toolhub/... ./services/config/logic/expert/... ./gateway/internal/llm/... ./services/user/logic/credit/...` |
| **`mf-client`** | 类型检查 + 定向核心单测 | `npm run typecheck && npx vitest run src/lib/thin-shell/tool-hub/ src/lib/agent-runtime/model-catalog.test.ts src/lib/agent-runtime/prompt-composer/composer.test.ts src/features/mofang-chat/intent-router/pre-send-router.test.ts src/features/mofang-chat/card-host/team-card-tabs.test.tsx` |
| **`nodes/mofang_nodes`** | 合同门禁、预设规范与 `TC-06` 调用门禁 | `node tooling/cli.mjs gates && npm run verify` |
| **进度画板协同** | 上报进展、卡点与自更新技能 | `python3 .agents/skills/mofang-sprint-board/scripts/board_cli.py status` |
