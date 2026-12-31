# 魔方全域重构方案与研发规范索引（`docs/`）

本目录存放 **2026-12-30 ~ 2027-01-09（周六）** 全域重构的全套定稿方案、迁移 Runbook、风险评估与流式对话 V2 规范，供全体成员（**熊文杰 / 王炜 / 时忻序**）及各自 AI 代理本地直读或在线查阅。

![pre 与 dev 双线并行研发路线图](./assets/team-parallel-route.drawio.png)

---

## 一、核心方案导航

| 序号 | 文档 | 适用对象与核心用途 |
| --- | --- | --- |
| **01** | [魔方全域重构统筹方案](./master-refactor-plan.md) | **全员必读**：五大板块架构、`services/toolhub/` 物理隔离、`Builtin` 全量范围、前后端去重红线、自管新计费、对话流 V2 与 24 个生产节点三档改造策略 |
| **02** | [魔方零兼容统一迁移方案](./unified-migration-plan.md) | **后端 / 切流负责人必读**：覆盖 7 个 PostgreSQL 物理库的 9 类存量对象精确表清单、5 大数据库触发器/分区陷阱、一次性迁移 CLI、停写 Runbook 与回滚预案 |
| **03** | [重构后产品实际风险与效果问题清单](./product-risks-and-impact.md) | **产品 / 评测 / 研发共读**：能力断层矩阵、7 类 Agent/工作流效果波动、计费体感变化及 `G1`–`G6` 量化验收红线 |
| **04** | [数据中台接入架构对比与效果预期评估](./architecture-risk-assessment.md) | **产品 / 架构评估**：现有多渠道直连 vs 数据中台一刀切对比、8 项结构性根因与上线首两周核心指标波动基准 |
| **05** | [全域重构档期与每日产出计划](./sprint-schedule.md) | **全员每日执行表**：`Day 0 (12-30~12-31)` 至 `Day 6 (01-09 周六)` 四泳道逐日硬产出（全任务 ID 对齐画板）、每日 17:30 `pre → dev` 双线合入机制与三仓门禁命令 |
| **06** | [魔方 AI 流式对话 V2 实现与验收规范](./chat-v2-spec.md) | **对话流前后端必读（熊文杰 / 时忻序）**：`FlowPresentation` 界面选择契约、目标达成/部分交付/二轮承接规则，附 **`mf-client` React/TS 真实源码目录映射表** |
| **07** | [B-01 数据中台全量能力拨测与旧工具对比检查报告](./b01-dataplatform-audit.html) | **硬闸门 G1 拨测交付物（王炜）**：dev 中台 132 项数据能力（182 次分片实调）与 2 个已接入模型工具核查、描述污染、250 活跃旧 tool 覆盖度、141 项参数 Diff、`siteFormat`/缓存实证与三档定表 |

---

## 二、源码深扫 10 条高危防坑红线（AI 开工前必读）

1. **三仓统一集成开发分支**：`mofang-server`、`mf-client`、`nodes/mofang_nodes` 统一从最新 `origin/dev` 切出 `refactor/20261230-toolhub-v2`（严禁 rebase 老 `20261223` 分支，切分支前保留主仓未提交工作）。
2. **`services/toolhub/` 物理隔离与同进程服务承接**：禁止 import `mofang/services/tool/...`；原 `mf-tool-rpc (:8840)` 同进程挂载的 `ModelCatalogService` 须同步迁入 `toolhub`，且 `services/ecom`（处理中心）、`services/config`（专家 `tool_catalog.go` 校验器）、`gateway/handlers/selection_category.go`、`pkg/middleware/common.go`（日志脱敏）必须同批切流。
3. **前端 `local_library_ops` ≠ ERP 商品库**：`local_library_ops` 是客户端本地「我的资料库」（SQLite + FTS5），**必须 100% 原样保留**！真正与后端 `toolhub` Builtin 重叠需收口的是 **`product_library_ops`、`crm_ops`、`env_ops`、`shop_auth_ops`**；右侧动态交互 **`usePageTools`（`sidebar_control` / `page_tools_list` / `page_tools_call`）完整保留**。
4. **前端 7 处绕过 ToolHub 的硬编码 `gw.*` 必改**：`creative-brief.ts`、`image-request.ts`/`video-request.ts`（保留 `x-mofang-image.sizes`）、`codex-middleware.ts`（`TRUSTED_MEDIA_CREATE_TOOL_NAMES` 参考图防篡改）、`async-job-normalizer.ts`、`visual-analysis/job.ts`、`workflow-capability-probe.ts`、`permission-guard-labels.ts`；并修复 `hub-code-mode-data.ts` 漏查 `getExpertSnapshot(activeExpertRef)`。
5. **`card-host/v099/` 严禁整目录删除**：该目录 90 个文件内含 `business-data/`（23 文件依赖）共享图表与 `generate_report`（`report-*`）图文报告引擎；仅按白名单清理 13 个已替代旧结果卡与 Mock 文件，同时修复 `message.tsx`（`teamAbsorbsReply`）与 `output-subagent-workspace.tsx`（终态自动关右栏页签）。
6. **自管实时计费 3 处必补（`services/user`）**：① `toolhub` 缺规则硬阻断（禁 0 扣费放行）；② `credit_bill_summary_service.go` (`resolveBillIdentity`) 注册 `"toolhub_v2"` 并透传 `bill_title`（防扣款不进账单页）；③ 新增单事务 `SettleReservation`（`0 <= actual_amount <= remaining`）并将 `credit_reservation.biz_id` 扩至 `varchar(256)`。
7. **`pricing_rule` 归档严禁全表置 `status = 0`**：同表混存主对话模型 `model_price`、`proxy`、`env`、`voice_asr`，迁移脚本只能精确归档旧工具计价行。
8. **`mofang_file` 分区表与 `expert_version` 不可变触发器**：`file` 表位于 `mofang_file` 物理库且按 `workspace_id` HASH x16 分区，部分唯一索引必须含 `(workspace_id, asset_group_id)`；`expert_version` 含 `expert_version_immutable` 触发器，自建专家迁移严禁 `UPDATE`，必须 `INSERT` `published_version + 1` 并推进 `expert_catalog_state` 修订号。
9. **工作流 24 个生产节点全覆盖（含 7 个主流外节点）**：13 条官方流仅覆盖 17 个节点，`gates` 会校验全部 24 个生产节点（Day 0 优先确认将绑死 `aoxia_*` 的 `product-research` / `product-research-dedup-v2` 归档入 `NON_PRODUCTION_NODE_CODES`）；发布官方流须跑 `mf_node_rollout_job` 刷新 `mf_workflow_node_instance`。
10. **数据中台调用清洗铁律**：入口统一剥离空字符串 `""`；国家码严禁全局 `GB → UK`，必须按逐能力 `siteFormat`（`LEGACY_UK` / `ISO_UPPER_GB` / `ISO_LOWER`）转换。
