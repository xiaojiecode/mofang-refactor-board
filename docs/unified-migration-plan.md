# 魔方零兼容统一迁移方案

> **配套主文档**：[魔方全域重构统筹方案](./master-refactor-plan.md) · [冲刺排期与硬产出计划](./sprint-schedule.md)
> **设计前提**：**全链路零运行时兼容**（新代码不保留 `_billing` hint 解析、不保留旧工具渠道 `pricing_rule` 读取、不保留旧工具 ID 转发、不保留双模式开关）。所有历史数据与线上状态在**统一切换窗口**一次性迁移到位。
> **数据库安全红线**：凡涉及生产 PostgreSQL 各物理库（`mofang_credit` / `mofang_config` / `mofang_file` / `mf_clond` / `mofang_workflow` / `mofang_task` / `mofang_ecom`）的变更脚本，均须遵循 `mofang-sql-migrations` 规范（登记 `audit_sql_migrations.py` → `make check-sql` → 真实 PG `make test-sql` 零 SKIP），先在克隆库全量演练并留存快照备份。

---

## 一、9 类存量对象、真实物理库表与高危陷阱处置总表

| # | 存量对象 | 真实物理库 & 核心表（源码核实） | 处置原则与迁移方式 | 源码深扫发现的高危陷阱（必防！） |
| --- | --- | --- | --- | --- |
| **1** | **计费账户、预冻结与历史流水** | **`mofang_credit`**：`credit_account`、`credit_reservation`、`credit_log`（按 `user_id` HASH x16 分区）、`credit_bill_summary` | **原地保留复用**，余额一分不动；切换前排空 Redis `asynq` `credit:report_usage` 队列并清算未决 `credit_reservation`；将 `credit_reservation.biz_id` 从 `varchar(128)` 扩至 `varchar(256)` | 历史 `credit_log` / `credit_bill_summary` 账单文本已固化，原样保留可读，严禁篡改历史金额与流水 |
| **2** | **计费定价规则** | **`mofang_credit`**：`pricing_rule`（同时被 `services/user` 与 `services/admin` 直连读写） | 新建独立 `toolhub_pricing_rule` 表写入全量新 `pricing_key`（同步适配 `services/admin` 定价管理接口）；旧工具规则置 `status = 0` 只读归档 | **【P0 禁全表置 0】** `pricing_rule` 同表混存了主对话 LLM 模型定价（`biz_type = 'model_price'`）、代理（`proxy`）、浏览器环境（`env`）与语音输入（`voice_asr`）！归档脚本**必须严格限定旧工具 `biz_type`/`match_key`**，严禁触碰上述 4 类规则 |
| **3** | **老工具目录、老 MCP 与类目缓存** | **`mofang_config`**：`tool`、`tool_category`、`tool_channel`、`tool_operation_ledger`、`atomic_v2_mcp_server`、`atomic_v2_mcp_tool`、`system_skill_mcp_tool`、11 张 `atomic_v2_*`、`fastmoss_category`/`amazon_category`/`temu_category`、`compliance_check_record`<br>**`mofang_file`**：`media_generation_task`/`asset` | **不迁移老 `tool` 脏行与老 MCP 表，直接冻结冷备**；在 `services/toolhub` 由「中台定时拉取 + Builtin 清单 + 精修覆盖配置」重建权威目录；三级类目字典、`compliance_check_record` 与 `media_generation_task` 衔接至 `toolhub` Builtin | 客户端升级时同步通过 `RETIRED_MCP_SERVERS` 自动清理用户本机 `config.toml` 中残留的 8 个旧供应商 HTTP MCP 条目 |
| **4** | **官方与用户自建专家包** | **`mofang_config`**：`expert`、`expert_version`、`expert_package`、`expert_package_version`、`expert_catalog_state`（ID=1）、`expert_event`、`system_skill` | 18+2 官方专家通过更新后的 `services/config` + `upgrade-experts-v2.mjs` 重发覆盖；用户自建专家（`official = false`）按静态映射表批量升级 `toolGrants`，未映射项输出清单并提示用户重选 | **【P0 不可变触发器】** `expert_version` 建有 `BEFORE UPDATE OR DELETE` 触发器 `expert_version_immutable`（抛 `23514`）！迁移脚本**严禁 `UPDATE expert_version`**，必须：① 更新 `expert.draft`；② `INSERT` 新行 `(expert_id, published_version + 1)` 到 `expert_version` 并推进 `expert.published_version`；③ 递增 `expert_catalog_state.revision` 与 `client_revision` |
| **5** | **历史对话会话、轻快照与画布** | **`mf_clond`**：`clond_sessions`、`clond_session_lines`（分区）、`clond_session_events`（分区）、`clond_session_snapshots`<br>**`mofang_config`**：`conversation_canvas_state`<br>+ 客户端本地 SQLite `session_team_plans`/`session_handoff_data` | **只读静态快照兼容（不回放旧工具）**：历史消息文本、结论、产物 URL 原样保留；新行内协作区直接消费历史 `TeamPlanSnapshot` 渲染静态只读回放（禁用旧回调按钮），新建与二轮续跑走对话流 V2 | **【防误碰红线】** `mofang-server/services/sqlite`（`message`/`attachment` 表）存的是 **CRM 客户建联邮件月度归档正文**，不是 AI 聊天记录，会话迁移脚本严禁触碰 `services/sqlite`！ |
| **6** | **工作流定义、拆表节点与在途运行** | **`mofang_workflow`**：`mf_node`、`mf_workflow_code_version`（存 JS 源码）、`mf_workflow`、`mf_workflow_version`、`mf_workflow_node_instance`（存冻结 `definition_copy` 与 `code_version_id`）、`mf_workflow_graph_node`、`mf_node_rollout_job`、`mf_workflow_run` | 24 个官方生产节点与 13 条官方工作流重发新包并执行 `mf_node_rollout_job` 刷新实例引用；在途未终态 `mf_workflow_run` 在窗口前禁新建并在窗口内排空/终止；用户自建节点与克隆流输出失效工具审计清单 | **【拆表存储陷阱】** 工具调用不在 `mf_workflow` 主表，而在 `mf_workflow_code_version` 与 `mf_workflow_node_instance` / `mf_workflow_graph_node`！仅发 `mf_node` 不会自动更新工作流实例引用，必须触发 rollout 或整包重发 |
| **7** | **资源中心素材多版本** | **`mofang_file`**：`file`（**按 `workspace_id` HASH x16 分区表**）、`file_permission` | 增量加列 `asset_group_id`、`version`、`is_primary`、`parent_file_id`；存量素材幂等回填 `version = 1`、`is_primary = true`、`asset_group_id = id`，不改历史 OSS URL | **【P0 分区表唯一索引陷阱】** PostgreSQL 分区表强制要求唯一索引包含分区键！主素材部分唯一索引必须建在 `(workspace_id, asset_group_id) WHERE is_primary = true AND deleted_at IS NULL`，且 SQL 头须声明 `-- 目标库：mofang_file` 并在 `schema_pg_test.go` 预置分区基表 |
| **8** | **定时任务与自动触发器** | **`mofang_task`**：`tc_task_plan`（`task_type IN ('workflow','agent','shop')`、`is_enabled`、`plan_config` JSONB）、`tc_task_instance`<br>**`mofang_task_executor`**：`task` | 切流窗口 `S1` 暂停定时调度器；`S3` 扫描并迁移 `tc_task_plan.plan_config` 中引用的旧专家 slug 或旧工作流版本参数；依赖已下线能力的计划置 `is_enabled = false` 并通知用户 | `tc_task_instance` 带 `ON DELETE RESTRICT` 外键 `tc_task_instance_plan_fk` 指向 `tc_task_plan`，**严禁物理 `DELETE tc_task_plan`** |
| **9** | **电商处理中心能力与在途批次** | **`mofang_ecom`**：`ecom_capability`（`tool_name` 列）、`ecom_job`、`ecom_item`、`ecom_batch`、`ecom_batch_item` | 切流窗口 `S2` 排空 `ecom_job` / `ecom_batch` 中 `status IN ('queued','running')` 的在途作业；`S3` 执行升级 SQL 将 `ecom_capability.tool_name` 切换至 `services/toolhub` 新工具 ID | `services/ecom` 须与 `services/toolhub` 同窗口切换发布，避免新作业仍发往老 `mf-tool-rpc` |

---

## 二、切换前准备工作（Day 0–Day 4 完成，不中断线上）

### 1. 生产依赖热力只读盘点（Day 0–Day 1 必做）
在**生产 PostgreSQL 只读库**执行 30–90 天统计，明确影响面：
- `mofang_config.expert WHERE official = true` 与 `system_skill` 实盘核对（锁定 18 个源码包以外的 **2 个库内官方专家**精确 `expert_id`）；
- 老 `services/tool/` 各供应商渠道近 30–90 天真实调用量与活跃租户数；
- 用户自建专家（`expert WHERE official = false`）数量及 `expert_version` 使用的旧 `toolGrants` 明细；
- 用户自建工作流/节点（`mf_node WHERE official = false` + `mf_workflow_node_instance` + `mf_workflow_code_version`）引用的旧工具名明细；
- 启用中的定时任务（`mofang_task.tc_task_plan WHERE is_enabled = true`）、未终态 `credit_reservation` 笔数、在途 `ecom_job`/`ecom_batch` 数量。

### 2. 编制三份权威静态映射表（仅供一次性迁移 CLI 使用，不进业务运行时）
1. `legacy-tool-to-v2-domain.json`：旧 `toolId` / 旧 `channel` → 新 `tooltaxonomy` 域名 / 新 `toolId`（或标记 `RETIRED_NO_EQUIVALENT`，同步覆盖 `ecom_capability.tool_name`）。
2. `legacy-pricing-to-v2.json`：旧工具 `pricing_rule` → 新 `toolhub_pricing_rule` `pricing_key`（含计量单位、`markup_rate` 与 `reserve_credits` 预冻结门槛），与产品/财务核对签收。
3. `legacy-session-normalize-spec.md`：锁定历史会话保留原样展示的结构（文本、图片/视频/文件 URL、合规报告）与历史 `TeamPlanSnapshot` 只读静态回放规则（禁用旧回调按钮）。

### 3. 编写幂等一次性迁移 CLI（`mofang-server/scripts/migrate-cutover/`，禁止在线服务引用）
每个子命令统一支持 `--dry-run` / `--apply` / `--verify`：
- `migrate-pricing-v2`：写入 `toolhub_pricing_rule`，精确过滤归档旧工具 `pricing_rule`（强断言 `model_price`/`proxy`/`env`/`voice_asr` 状态未变）；
- `migrate-experts-grants`：遵循 `expert_version_immutable` 规则为自建专家追加新 `expert_version` 并推进 `expert_catalog_state` 修订号，输出未映射 CSV；
- `migrate-workflows-And-tasks`：联合扫描 `mf_workflow_code_version` / `mf_workflow_node_instance` 与 `mofang_task.tc_task_plan`，迁移配置或输出停用通知清单；
- `migrate-ecom-capabilities`：更新 `mofang_ecom.ecom_capability.tool_name` 并校验新 `toolhub` 目录存在性；
- `migrate-media-versions`：对 `mofang_file.file` 分区表幂等回填 `version = 1`、`is_primary = true`、`asset_group_id = id`。

### 4. 克隆库全量彩排（Day 4 硬闸门 `G5` 必过项）
- 使用克隆库完整跑通全部迁移 CLI（`--dry-run` → `--apply` → `--verify`），实测单步耗时并按 `2×` 缓冲核定停写窗口；
- 演练一次**完整快照回滚恢复**（恢复受影响物理库表 + 切回老服务镜像），实测 RTO。

---

## 三、维护窗口一次性切换 Runbook

```mermaid
flowchart TD
    S0["T-24h: 禁发新自建专家/工作流<br/>通知用户维护窗口时间"] --> S1["T-0: 7个受影响PG物理库快照备份<br/>开启网关维护模式(停写) + 暂停 taskcenter 定时调度"]
    S1 --> S2["排空在途存量:<br/>1. Redis asynq credit:report_usage 归零<br/>2. 核清未决 credit_reservation<br/>3. 排空/终止在途 mf_workflow_run 与 ecom_job/ecom_batch"]
    S2 --> S3["执行一次性迁移 CLI:<br/>1. 建 toolhub 与 toolhub_pricing_rule 表，精确归档旧工具 pricing_rule<br/>2. mofang_file 分区表回填素材 v1 与主素材索引<br/>3. 自建专家追加新 expert_version 并推进 catalog revision<br/>4. 更新 ecom_capability.tool_name 与 tc_task_plan"]
    S3 --> S4["S4 全量一致性硬断言校验"]
    S4 --> S5{"校验是否 100% 通过?"}
    S5 -->|"否"| RB["立即执行回滚预案<br/>(恢复PG快照 + 切回老服务栈 + 恢复定时调度)"]
    S5 -->|"是"| S6["按序发布新服务栈:<br/>services/user → services/toolhub → services/config & services/cloud<br/>→ services/ecom & services/workflow → gateway<br/>→ 发布 20 位官方专家包 + 24 节点 & 13 官方工作流 rollout → 新版 mf-client"]
    S6 --> S7["冒烟拨测:<br/>登录/余额/模型对话计费/tool_search/单次扣费+账单列表展示<br/>SettleReservation 预冻结退差/Code Mode/对话流 V2/老会话只读/工作流/处理中心"]
    S7 --> S8["恢复 taskcenter 调度，解除维护模式，放开流量并盯盘 24h"]
```

### 关键校验断言（`S4` 必过，任一失败即阻断切流）
1. **财务账务零偏差 & 非工具规则零误伤**：`SUM(balance)` 与 `SUM(frozen)` 迁移前后差值严格为 **0**；历史 `credit_log` 与 `credit_bill_summary` 行数及金额合计完全一致；`pricing_rule` 中 `model_price`、`proxy`、`env`、`voice_asr` 启用行数迁移前后 100% 一致。
2. **新计价规则全覆盖**：`services/toolhub` 所有 `billMode != free` 的启用工具在 `toolhub_pricing_rule` 中 **100%** 命中有效规则（缺失 1 条即阻断切流）。
3. **工具目录纯净度**：`services/toolhub` 导出目录零 `ForbiddenVendorTokens`、零老 `services/tool` 依赖、零未授权 `raw_only` 暴露；`ecom_capability.tool_name` 100% 命中新目录。
4. **专家、工作流与定时任务零死链**：20 位官方专家包、24 个生产节点与 13 条官方工作流实例（`mf_workflow_node_instance`）100% 校验通过；自建资产与 `tc_task_plan` 未映射项已全部安全停用并生成通知名单。
5. **会话历史只读无白屏**：抽检含图片、商品、旧 `TeamCardTabs`（`TeamPlanSnapshot`）的历史会话，在新版 `mf-client` 中正常打开阅读，无白屏、无崩溃、无旧工具重放。

---

## 四、回滚预案与不可逆边界

1. **回滚触发条件**：账务扣费/账单汇总异常、主对话或工作流大面积 5xx、数据中台出现无法绕过的线上中断、`S4` 或 `S7` 任一核心冒烟失败。
2. **无损回滚窗口（`S8` 放开生产流量前）**：保持维护停写 → 将网关、工作流、处理中心指回老版本镜像（老 `services/tool/` 全程未动、随时可接管） → 从 `S1` 快照恢复 `mofang_credit` / `mofang_config` / `mofang_ecom` / `mofang_task` 受变更表 → 恢复调度并解除维护模式。
3. **不可逆点声明**：一旦 `S8` 放开流量产生新 `toolhub_v2` 扣费流水、`mofang_file` 多版本素材与 V2 会话快照，回滚将涉及新增业务数据核销；因此 **`S7` 必须真实跑通“单次扣费进账单列表 + 预冻结部分退差 + 主对话 LLM token 正常扣费 + 老会话只读打开”四项实测后才允许放流**。

---

## 五、老目录归档与下线收尾（切流稳定 7–14 天后）

1. 确认老 `mf-tool-rpc (:8840)`、老 `/toomcp` 与旧计费路由连续 7 天 **0 请求、0 积压**，且 `ModelCatalogService` / 管理后台大盘在新链路运行正常。
2. 摘除网关、Jenkins 与 K8s 中的老 `services/tool/` 工作负载，导出老 `mofang_config.tool`、`atomic_v2_mcp_*` 与旧 `pricing_rule` 冷备归档。
3. 迁移/清理全仓仅存的 4 个引用 `services/tool` 的测试文件（`pkg/boot/*_test.go`、`gateway/router/atomic_v2_test.go`、`video_ledger_test.go`），物理移除 `mofang-server/services/tool/` 与 `scripts/migrate-cutover/`，同步更新 `docs/README.md` 与 `AGENTS.md`。

---

## 六、P0 拍板默认裁决与核对项

1. **老会话卡片处置（已定默认方案）**：采用**历史 `TeamPlanSnapshot` 静态只读回放 + 禁用旧回调按钮**，不保留旧工具重放通路。
2. **停写维护窗口**：按克隆库彩排实测耗时的 `2×` 申请低峰维护窗口（目标控制在 30–60 分钟内，期间同步暂停 `taskcenter` 定时调度）。
3. **受影响自建资产与在途任务通知**：基于只读库热力盘点名单，在 T-3 / T-1 提前通知受影响用户，对依赖本期暂下线能力的自建专家/工作流/定时计划保留草稿并提示替代路径。
4. **新单价表与财务签收**：Day 3 前基于王炜产出的《中台上游单次消耗参考表》核定 `toolhub_pricing_rule` 单价与 `markup_rate`，确保切流前完成产品与财务双签收。
