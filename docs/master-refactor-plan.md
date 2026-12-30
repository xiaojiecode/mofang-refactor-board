# 魔方全域重构统筹方案

> **版本与状态**：v2 源码深扫修订版（已完成决策对齐与三仓源码级耦合核查，不构成代码修改授权）
> **涉及仓库**：`mofang-server`、`mf-client`、`nodes/mofang_nodes`（不动 `magic-client/` 与 `codex/` 原生引擎）
> **统一集成开发分支**：三仓均从最新 `origin/dev` 切出 `refactor/20261230-toolhub-v2`（严禁 rebase 老 `20261223` 分支）
> **核心铁律**：**目录物理隔离（不动老 `services/tool/`）、全面零运行时兼容、切换窗口统一迁移**
> **配套文档**：[零兼容统一迁移方案](./unified-migration-plan.md) · [产品风险与效果清单](./product-risks-and-impact.md) · [架构对比风险评估](./architecture-risk-assessment.md) · [冲刺排期与硬产出计划](./sprint-schedule.md)

---

## 一、全局目标与五大重构支柱

本次重构将分散在工具、中台、计费、对话流与工作流中的历史包袱一次性拉齐为**同底座、零兼容、物理隔离**的新架构：

| 板块 | 核心动作 | 关键结果 |
| --- | --- | --- |
| **1. 数据中台一刀切** | 停止我方托管三方适配器（FastMoss/Sorftime/Coladata/Eric/Aoxia）与业务 MCP（GeekSend/海鸥/FancyAgent）；外部数据、原子多模态/AI 模型、汇率、联网搜索与三方调用审计全部交由数据中台 | 老 `services/tool/` 冻结不动；新链路对老三方与业务 MCP **零引用、零注册**（含清理客户端残留 HTTP MCP 配置） |
| **2. 新建 `services/toolhub/` 与工具发现** | 新建物理隔离微服务 `mofang-server/services/toolhub/`（`mf-toolhub-rpc`，本地 `:8845`）；内置一方业务工具重写去重并封装适配层；定时拉取数据中台全量工具并与精修覆盖配置合并；接入前端 ToolHub（`tool_search`/`tool_call`/`code_mode`）及处理中心 `services/ecom` | 零供应商泄露、ERP 商品库等前后端重复工具收口为单一权威源、Code Mode 精确按 `effectMode === 'read'` 放行 |
| **3. 全新自管计费体系** | 复用 `services/user` 账户/冻结/流水/账单汇总底座，重做 `toolhub` 计量定价层与 `CreditService` 结算接口；彻底拔除工具内 `_billing` hint 与旧渠道硬编码，**实时计量与结算完全由我方自主掌控** | 入口统一预检/预冻结、单事务 `SettleReservation` 实扣退差、缺规则硬阻断、新账单归集 `credit_bill_summary` 零漏展示；中台用量仅作周期采购成本对账 |
| **4. 对话流 V2 大重构** | 落地 [对话流 V2 实现与验收规范](./chat-v2-spec.md)：`FlowPresentation` 外层确定性路由、`card-kit` 统一组件层、移除 `TeamCardTabs`（单专家无框/多专家行内协作区）、`EXEC99-2` 并发边界（单轮 ≤6 / 并发 ≤4）、Thin-Shell 确定性集合账本与分级弹性 Loop；后端补 `mofang_file` 素材多版本与会话快照事件 `seq` | 消除假完成、同源可点指标与部分交付二轮续跑、统一 18+2（共 20 位）官方专家包与前后端 L0/L1 意图分类 |
| **5. 工作流全量重构** | `services/workflow` 与 `mofang_nodes`（24 个正式生产节点，覆盖全部 13 条官方工作流）切换至 `services/toolhub/` 与数据中台契约，启用 `TC-06` 门禁清除老三方引用与空串参数 | 工作流、对话流与电商处理中心共享同一套鉴权、计量计费、操作账本与 `ToolSpec` 元数据底座 |

---

## 二、总体目标架构

```mermaid
flowchart TD
    subgraph Client["客户端 mf-client（对话流 V2 + ToolHub）"]
        UI["对话流 V2 展示层<br/>FlowPresentation + card-kit<br/>单专家无框 / 多专家行内协作区"]
        Loop["Thin-Shell 运行时<br/>确定性集合账本 + 分级弹性 Loop<br/>EXEC99-2 (单轮≤6 / 并发≤4)"]
        LHub["前端 UnifiedToolHub<br/>ETag 缓存精修快照 + 保留纯客户端工具<br/>(UI/文件/画布/local_library_ops/usePageTools)"]
        CM["Code Mode (mofang_data)<br/>按 ToolSpec.effectMode == 'read' 精确放行"]
        UI <--> Loop
        Loop --> LHub
        Loop --> CM --> LHub
    end

    subgraph GW["gateway 薄代理"]
        Intent["L1 intent_classify (+ 前端 L0 l0-rules)<br/>同源读取 tooltaxonomy 域名"]
        ToolGW["/v1/client/tools/catalog,search,call<br/>+ selection-categories + ai/polish"]
        ChatGW["对话/快照/资源接口<br/>mofang_file 多版本 + mf_clond 快照 seq"]
    end

    subgraph Toolhub["新建独立微服务 mofang-server/services/toolhub/（物理隔离）"]
        Catalog["统一工具注册与合并索引<br/>定时拉取中台全量 + Builtin 目录 + 精修覆盖配置<br/>+ ModelCatalogService 模型目录同步"]
        Adapter["内置工具统一封装适配层 (internal/builtin/)<br/>ERP(含商品库/经营看板/价卡) / CRM(15工具+退订拦截)<br/>ecom批次桥接 / 多步媒体编排 / 浏览器环境 / 知识库 / OSS / 合规导出"]
        DPClient["数据中台统一适配层<br/>定时同步目录 + 变更通知 + 调用执行<br/>剥空串 / 逐能力 siteFormat / 脱敏 / 用量留档对账"]
        BillMW["统一计费中间件<br/>缺规则强阻断 / 入口预检或预冻结<br/>复合单笔合账 / 透传 bill_title"]
        Ledger["OperationLedger + 日志脱敏<br/>unknown 挂起禁重试"]
        Catalog --> BillMW
        BillMW --> Adapter
        BillMW --> DPClient
        BillMW --> Ledger
    end

    subgraph DataPlatform["数据中台（外部能力与模型源）"]
        DP["全量外部数据 + 原子多模态/AI 模型<br/>汇率 + 联网搜索 + 原业务 MCP 替代<br/>三方调用审计与周期对账参考"]
    end

    subgraph UserSvc["services/user (mofang_credit)"]
        Credit["credit_account / credit_reservation<br/>credit_log / credit_bill_summary<br/>+ ListToolPricingRules / SettleReservation"]
    end

    subgraph Callers["其它后端调用方（同步切流）"]
        WFEngine["services/workflow + mofang_nodes<br/>(24 个正式生产节点)"]
        EcomSvc["services/ecom<br/>(电商处理中心批量作业)"]
        CfgSvc["services/config<br/>(专家包 toolGrants 目录校验器)"]
    end

    subgraph Legacy["老目录 mofang-server/services/tool/（冻结不动）"]
        Old["vendors/* · upstream/* · dataplatform v1<br/>切流观察稳定后整体归档下线"]
    end

    LHub --> ToolGW --> Catalog
    Intent -.->|"同源域名"| Catalog
    UI --> ChatGW
    DPClient --> DP
    BillMW --> Credit
    WFEngine --> Toolhub
    EcomSvc --> Toolhub
    CfgSvc -.->|"校验目录快照"| Toolhub
```

### 物理隔离与跨仓硬约束
- **新服务 zero-import**：`mofang-server/services/toolhub/` 任何 `.go` 文件严禁 import `mofang/services/tool/...`（通过 CI 依赖门禁强锁；全仓仅存的 4 个测试文件对 `services/tool` 的引用在 P4 下线前同步迁移）。
- **独立部署与同进程服务承接**：独立端口（本地 `:8845`）、独立 Consul 服务名 `mf-toolhub-rpc`、独立配置与 Jenkins 任务；原 `mf-tool-rpc (:8840)` 同进程挂载的 **`ModelCatalogService`（中台 `/v1/models` 同步及管理后台模型目录）与必要的中台连通探活接口同步迁入 `services/toolhub`**，确保 P4 摘除老 `services/tool/` 时 `web/admin` 不出现 503。
- **日志脱敏必配**：在 `mofang-server/pkg/middleware/common.go` 注册 `toolhub` Thrift 请求/响应脱敏器，防止 base64 大图或长负载打爆日志。
- **双线并行同步（`pre` → `dev`）**：重构期间其他同事持续往 `pre` 发布日常需求与 Bug 修复，每日固定 **17:30** 执行 `pre → dev` 差异同步（任务 `A-10`）；涉及冻结老 `services/tool/` 的改动严禁盲搬——一方业务/ERP/CRM/计费 Bug 在 `services/toolhub/` 复刻并补单测，老三方适配器专属 Bug 登记免同步。
- **不碰原生壳与引擎**：不修改 `magic-client/` 与 `codex/`；并发边界 `EXEC99-2`（单轮 ≤6 / 并发 ≤4）在 `mf-client` 的 `coordinator.ts` 与 `core-catalog.ts` 收口（`codex-config.ts` 现行 `max_concurrent_threads_per_session = 4` 已原生匹配）。

---

## 三、代码基线与老工作树 `20261223-unified-tool-registry` 取舍

实测分叉：`mofang-server` 落后 `origin/dev` **436** 个提交（86 文件撞 **61**，且 `origin/dev` 在 12.23–12.29 新增了 15 个 CRM 工具、经营看板激活与 `selection.*` 工具）、`mf-client` 落后 **655** 个提交（13 文件撞 **7**）、`mofang_nodes` 落后 **54** 个提交（1 文件 **0** 冲突）。

**决定**：三仓统一从最新 `origin/dev` 创建 `refactor/20261230-toolhub-v2`，**不 rebase 老分支**，仅摘取 8 项纯净资产：
1. **正交双层业务域字典**（`pkg/tooltaxonomy/taxonomy.go` + `mf-client/.../registry/tool-taxonomy.json`）：按操作对象切分业务域、支持 `domain:<major>` 通配、强制隔离 `raw_only`、`ExportJSON()` 单源导出（按“无业务 MCP”裁去外部 MCP 域，保留 `core.page_browser` 供 `usePageTools` 路由）。
2. **供应商名零泄露 CI 门禁**（`ForbiddenVendorTokens` + `expert_packages_v2_test.go`）。
3. **前端 ToolHub 正交检索算法**（`gateway-tool-search.ts` + 单测）：叶子域（≤20）全集直出 + 大域展开 + 加权评分 + `platforms` 过滤 + 剔除 `avoidWhen` 正向误召回。
4. **前端描述符扩展契约**（`gateway-client.ts`）：补齐 `sourceClass`、`summary`、`useWhen`、`avoidWhen`、`keywords`、`synonyms`、`outputSummary`、`effectMode: 'read' | 'write'`、`loadPolicy`。
5. **契约与节点门禁**：`dataplatformv2/fetch.go` 透传 `calls`/`budget`（**仅写入操作账本供周期采购成本对账，不作实时扣费依据**）；`snapshot.go` 注入 `OutputSchema`；`pkg/toolpolicy/workflow.go` `ResolveAtomicV2WorkflowCapability`；`mofang_nodes` `tooling/verify/tool-call-gates.mjs` **TC-06**（拦空串字面量与校验 `code@semver`）。
6. **隔离原始能力探针**（`SearchRawCapabilities`/`CallRawCapability`）：仅内部研发双开关白名单可用，永久拦截余额等运维接口。
7. **薄适配清洗与复合合账框架**（`spec`/`executor`）：入口剥离空串 `""`、逐能力 `siteFormat` 转换（`LEGACY_UK` / `ISO_UPPER_GB` / `ISO_LOWER`）、错误脱敏、复合只读工具（`includeSections`）并发子调用与单笔合账。
8. **意图分类同源生成**：后端 `gateway/internal/llm/intent_classify.go` 与前端本地 L0 路由 `mf-client/src/features/mofang-chat/intent-router/l0-rules.ts` 同步切为业务语义域。

**明确丢弃**：`LegacyRunner` 与 78 条 `BackingLegacyTool`、`MF_AGENT_TOOLS_MODE` 双模式开关、`atomic_v2_mcp_server` 业务 MCP、以及老 `services/config/logic/expert/tool_catalog.go` 对 `mofang_config.tool` 表的过渡直查。

---

## 四、模块详细设计（含源码深扫补丁）

### 4.1 能力归属、Builtin 全量清单与前后端去重红线

| 归属层 | 包含范围（已对齐 12.29 最新 `origin/dev` 源码） | 工程与边界约束 |
| --- | --- | --- |
| **数据中台（外部能力源）** | • 全部外部电商与货源数据（商品、类目、榜单、关键词、店铺、达人、视频直播、1688 货源、外部侵权/合规检测）<br>• 全部原业务 MCP 外部执行替代能力（潜客检索、外发渠道、物流报价/履约、广告外部接口）<br>• 全部原子多模态/AI 模型推理（文生图/图生图、视频生成、抠图、去水印、文本生成/润色、向量 embedding）<br>• 汇率查询、联网搜索<br>• 三方调用审计与周期采购成本对账参考 | `toolhub` 只做薄适配客户端；中台在 `12-31 18:00` 前未就绪的能力列入《降级建议 / 暂下线签收表》，严禁在 `toolhub` 私建三方直连或业务 MCP 兜底 |
| **`services/toolhub/internal/builtin/`（我方业务状态与多步编排）** | • **ERP 全家桶**：采集任务、采集箱与店铺商品库（`erp.library.*`）、草稿 CRUD/绑店/上架预检与刊登、利润测算与 **`selectionprofit` TikTok 官方物流价卡定时刷新协程**、店铺与授权、订单查询（`erp_order_query`）、**经营数据看板激活与状态查询（`ops_activate_board` / `ops_get_board_status`）**、ERP 草稿内嵌 AI（底层改调中台模型网关）、**工作流三级类目字典查询（承接 `/selection-categories/*`）**<br>• **CRM 自有业务全套（15 个工具）**：达人/客户建档与画像、会话/消息预览与发送状态、模板创建/提审/刷新、发件人列表、回复草稿、**`crm_email_verify`（计费）** 及 **`SuppressionChecker` 退订黑名单硬拦截**<br>• **电商处理中心桥接（`mf-ecom-rpc`）**：`ecom.{optimize,compliance,pricing,publish}.create_batch` 与 `get_batch`（同时将 `services/ecom` 下游执行反切至 `toolhub`）<br>• **多步媒体编排与异步状态机**：保留魔方套图多图位规划、卖点图拆解、参考图绑定、OSS 归档转存及 `mofang_file.media_generation_task` 异步状态机（底层原子推理全部调中台模型网关）<br>• **合规留档与草稿投影**：自有 `compliance_check_record` 落库、`compliance.export_report` HTML 报告导出 OSS、`project_compliance_report` 投影回 ERP 草稿<br>• **基础支撑**：浏览器环境记录卡服务端接口、知识库检索、OSS 上传转存、Markdown 生成、会话摘要检索、`builtin.passthrough`（工作流透传） | 统一封装下游 Kitex RPC（`mf-erp-rpc`/`mf-crm-rpc`/`mf-ecom-rpc`/`mf-config-rpc`/`mf-message-rpc`）；彻底下线网关 `/toomcp` 内存注入的 10 个 demo 工具（`ads_*`/`logistics_*`/`fulfillment_*`/`ops_*`），同步清理对应专家 `toolGrants` |
| **`mf-client` 本地 ToolHub（纯客户端能力）** | • 运行时元工具（`tool_search`/`tool_call`/`tool_wait`/`tool_cancel`/`skill_load`/`plan_set`/`progress_report`/`result_query`/`handoff_data_save`）<br>• 团队编排（`core.team`）、卡片 UI（`core.ui`）、长期记忆（`core.memory`）、本地工作区文件（`core.workspace`）、无限画布（`canvas`）、客户端浏览器操控<br>• **「我的资料库」`local.product.local_library_ops`（客户端本地 SQLite + FTS5 知识资产库，与 ERP 商品库无关，100% 原样保留！）**<br>• **右侧同源 iframe 与侧栏动态交互 `usePageTools`（`sidebar_control` / `page_tools_list` / `page_tools_call`，完整保留）**<br>• `core.code_mode`（`mofang_data/call_data_tool`、`mofang_data/read_receipt`） | **前后端去重红线**：真正与 `toolhub` Builtin 重叠的 4 个前端 REST 直调工具（**`product_library_ops`、`crm_ops`、`env_ops`、`shop_auth_ops`**）在 Day 0 契约冻结时统一收口至 `toolhub` Builtin（前端仅留必须唤起原生窗口的壳动作），严禁前后端双份暴露同一业务能力 |

### 4.2 新工具注册发现、快照缓存与前端 7 处直调点收口

1. **精修覆盖配置（`services/toolhub/resources/overrides/*.yaml`）**：
   - 声明式维护 `toolId`、`capabilityCode`（锁 `code@semver`）、`domain`、`displayName`、`summary`、`useWhen`、`avoidWhen`、`keywords`、`synonyms`、`platforms`、`siteFormat`（`LEGACY_UK` | `ISO_UPPER_GB` | `ISO_LOWER` | `NONE`）、`effectMode`（`read` | `write`）、`riskLevel`、`pricingKey`、`billMode`、`enabled`；未登记覆盖的新中台接口默认仅 `raw_only` 可见。
2. **保留前端 `GET /v1/client/tools/catalog` ETag 精修快照缓存（关键架构修正）**：
   - `mf-client` 的 `UnifiedToolHub` 在 `tool_call` 执行前依赖本地缓存的 `gwEntry.inputSchema` 同步完成双层 JSON 解包（`unwrapStringifiedStructuredArgs`）、参数 Schema 本地预检与风险分级。因此网关继续提供带 ETag / 304 与 `X-MF-Expert-Ref` 裁剪的 `GET /v1/client/tools/catalog`（数据源切向 `services/toolhub` 合并索引），同时支持 `POST /v1/client/tools/search` 与 `/call`。
3. **Code Mode 精确放行与子专家快照修复**：
   - `mf-client/src/lib/thin-shell/tool-hub/hub-code-mode-data.ts` 废除关键词正则猜写操作，改为强校验 `gwEntry.effectMode === 'read'`；
   - **必修现存 Bug**：`hub-code-mode-data.ts` 查找 `gwEntry` 时必须先查 `getExpertSnapshot(activeExpertRef)` 再回退主快照（与 `hub.ts` `lookupGatewayToolEntry` 对齐），防止隔离子专家在主快照未预热时调 `call_data_tool` 被误拦。
4. **前端绕过 `UnifiedToolHub` 硬编码旧 `gw.*` 的 7 处隐蔽调用点必改清单**：
   1) `src/features/mofang-chat/canvas/graph/creative-brief.ts`（硬编码 `gw.sorftime.*` / `gw.fastmoss.*`）；
   2) `src/features/mofang-chat/canvas/graph/image-request.ts` & `video-request.ts`（硬编码 `gw.mf_core.agent.{image,video}.create`，注意保留新图像工具 `inputSchema['x-mofang-image'].sizes` 扩展元数据供画布读取尺寸）；
   3) `src/lib/agent-runtime/codex-middleware.ts`（`TRUSTED_MEDIA_CREATE_TOOL_NAMES` 防篡改 `reference_image_urls` 注入白名单，工具改名必须同步，否则参考图防篡改静默失效）；
   4) `src/lib/thin-shell/async-job-normalizer.ts`（`AsyncJobWatcher` 轮询/重试/取消硬编码 `gw.media_task.media_task_get` 等）；
   5) `src/features/mofang-chat/visual-analysis/job.ts`（分镜视觉分析硬编码查 `source === 'atomic' && toolName === 'gen_text'`）；
   6) `src/lib/thin-shell/tool-hub/workflow-capability-probe.ts`（`workflow_build`/`workflow_admin` 改走新 `toolhub` 目录与 `raw_probe`）；
   7) `src/lib/thin-shell/tool-hub/permission-guard-labels.ts`（免审批白名单 `compliance.export_report` 新 ID）。
5. **`services/config` 专家目录校验死锁解除（Day 1 必做）**：
   - 改造 `mofang-server/services/config/logic/expert/tool_catalog.go`、`tool_refs.go` 及 `scripts/upgrade-experts-v2.mjs`（移除 `SELECT ... FROM tool` 直查与旧 `GATEWAY_SERVERS` 供应商白名单，改读 `tooltaxonomy` 与 `services/toolhub` 目录快照），确保 Day 3 新版专家包可正常校验发布。

### 4.3 全新自管计费体系（`services/toolhub` + `services/user` 闭环补齐）

#### 核心规则
- **彻底拔除 `_billing` hint**，实时计量与结算权威 100% 在我方 `services/toolhub` 统一计费中间件；中台 `calls`/`budget` 与 `GetUsage` 仅留档作周期采购成本与毛利对账。
- **缺规则强阻断**：凡 `billMode != free` 的工具未命中有效新计价规则，在调用下游前直接拦截报错，**严禁沿用旧 `ReportUsageEvent`“查无规则打 WARN 并 0 扣费放行”的行为**。
- **计费策略矩阵**：
  - **普通查询 / 低价动作**：入口 `GetBalance` 预检 → 成功后按固定次价 / 分页系数 / 附加因子 × `(1 + markup_rate)` 实扣；`cache=true` 照常扣；
  - **高单价 / 异步多模态 / 工作流异步节点**：入口走 `credit_reservation` 预冻结 → 终态调单事务 `SettleReservation` 按实际成功产出实扣并退回多冻差额（明确失败全额解冻）；
  - **复合只读工具**：入口 1 次预检 → 仅汇总成功子项金额以主 `call_id` 落 **1 条流水 + 1 笔账单**，全败不扣；
  - **异常 `unknown`**：超时结果未知时严禁自动重发，保持冻结/挂起写入对账状态，查明原任务终态后再结算或解冻。

#### 源码核查后必须在 `services/user`（`mofang_credit`）补齐的 4 项改动
1. **新增规则快照查询 RPC `ListToolPricingRules`**：新建独立表 `toolhub_pricing_rule`（计量单位支持 `calls` / `unit` / `image` / `video_second` / `token`，不含 `cost_passthrough`；同步适配 `services/admin` 定价管理接口），供 `toolhub` 拉取带版本号的内存快照。
2. **打通 `credit_bill_summary` 账单归集与 `bill_title`（防扣款不显账单 P0 漏洞）**：
   - 在 `services/user/logic/credit/credit_bill_summary_service.go`（`resolveBillIdentity`）与 `deductBizHandlers` 正式注册 `biz_type = "toolhub_v2"`（带对话 `session_id` 归入 `session:<threadId>`，带 `wfrun:<runId>` 归入 `workflow:<runId>`，独立/处理中心调用归入 `tool:<id>`，并放宽无会话场景 `session_id` 校验）；
   - 在结算 RPC 与 `UsageEvent` 新增 `optional string bill_title`，由 `toolhub` 传入 `ToolSpec.displayName` 直通 `SerCreditBillSummary.RefreshFromLog(..., billTitleHint, "")`（零 `credit_log` DDL 彻底清除旧供应商名硬编码）。
3. **新增单事务原子结算 RPC `SettleReservation` + 扩容 `biz_id`**：
   - 在 `idl/credit.thrift` 新增 `SettleReservation`：单事务内支持 `0 <= actual_amount <= remaining`，原子完成实扣流水与退回多余冻结额（消除拆调 `ConfirmDeduct` + `RollbackDeduct` 中间崩溃卡死冻结额及 0 元报错问题）；
   - 新增 SQL 迁移将 `credit_reservation.biz_id` 从 `varchar(128)` 扩至 `varchar(256)`（与 `credit_log.biz_id` 对齐）。
4. **SQL 门禁强制接入**：凡在 `services/toolhub/model/sql` 或 `services/user/migrations` 新增 SQL，必须在同次提交登记 `audit_sql_migrations.py` 的 `PG_SQL_DIRS` 与 `schema_pg_test.go`，跑通 `make check-sql` 与真实 PG `make test-sql`（零 SKIP）。

### 4.4 对话流 V2 大重构（组件红线、状态账本、提示词全触点与后端落点）

1. **外层 `FlowPresentation` + 内层 `card-kit` 收口（含 `card-host/v099/` 安全清理白名单）**：
   - 在 `mf-client/src/features/mofang-chat/flow-presentation/` 新建 TS 版 `FlowPresentation.resolve(input)`；
   - 将分散在 `components/card-kit/`、`card-host/kit/`、`card-host/widgets/` 的结果渲染统一收口，补齐 V2 积木（同源可点指标 + 右侧筛选、部分交付二轮确认卡、方案确认撤销卡）；
   - **`card-host/v099/` 禁整删红线**：该目录共 90 个文件，其中被 `src/features/business-data/`（23 个文件）引用的共享图表/类型，以及 `generate-report-tool.ts` / `report-*` 图文报告引擎、回合壳 `V099TurnRow`/`V099AgentBadge`/`data-source.ts` **必须保留（或无损抽离至公共层）**；仅清理已替代的 13 个旧结果卡与 Mock 文件（`V099AgentShellCard`、`V099DataCard*`、`V099GeoCard`、`V099ExecutionChoiceCard`、`V099LiveStrip`、`V099NextStepsCard`、`V099WorkflowResultCard`、`mock-*`）。
2. **`TeamCardTabs` 家族（16 个文件）替换与 3 处耦合必改**：
   - 单专家无协作外框直出；多专家执行中用行内协作区，完成后默认收起、主对话区直出合并结论；
   - **必改联动 ①**：重写 `components/message.tsx` 的 `rendersTeamCardTabs` / `teamAbsorbsReply` 与 `turn-card-ownership.ts`，解除主回复吞字逻辑；
   - **必改联动 ②**：修复 `components/output-subagent-workspace.tsx` 中“子专家进入终态即自动 `closeSubagentTab`”的逻辑，确保完成后点击专家条目或任务状态栏可在右侧稳定回看；
   - **必改联动 ③**：新行内协作区直接兼容消费历史 `TeamPlanSnapshot`（`session-snapshot-codec.ts` / 本地 `session_team_plans`）做静态只读回放，保障老会话打开零白屏。
3. **确定性集合账本、分级弹性 Loop 与 `EXEC99-2` 并发配置**：
   - 在现有 `handoff-data-store.ts`（`session_handoff_data`，`d_xxxxxx`）之上扩展 `{ target, criteriaVersion, retainedIds, excludedIds, qualifiedIds }` 集合投影层，使指标数字与右侧筛选明细严格同源；
   - 同轮允许不违背用户硬条件的自愈 1 次；需放宽条件或仍有缺口时停住出 V2 缺口卡，用户确认后带 `parentTurnId`/`criteriaVersion`/`retainedIds`/`excludedIds` 进二轮；
   - **`EXEC99-2` 两处前端硬上限同步修改**：`team-coordinator/coordinator.ts` 改为 `MAX_ASSIGNMENTS_PER_DISPATCH = 6`、`MAX_MEMBERS_PER_TURN = 6`、`MAX_CONCURRENT_RUNNING = 4`；`tool-hub/core-catalog.ts` 中 `team_plan_dispatch` 的 `assignments.maxItems` 从 `4` 改为 `6`。
4. **提示词、废弃 MCP 清理与单测同步全清单（严守 `AGENTS.md` 一致性强约束）**：
   - **清理本机残留 HTTP MCP**：将 `codex-config.ts`（`MANAGED_HTTP_MCP_SERVERS`）与 `runtime-helpers.ts` 中的 8 个旧供应商（`sorftime`/`haiou`/`fastmoss`/`fancyagent`/`eric`/`aoxia`/`coladata`/`liuxingerp`）全部移入 `RETIRED_MCP_SERVERS` 自动卸载；
   - **8 个必改 `.templateprompt`**：`kernel-prompt`、`developer-instructions`、`role-main-orchestrator`、`role-isolated-subagent`、`subagent-developer-instructions`、`AGENTS`、**`shared-canvas-widgets`**、**`team-dispatch-guard`**（清除“上方 XX 专家页签”“并发 ≤3”及旧 `*_ops`/供应商词）；
   - **运行时与内置技能**：`builtin-skills.ts`、`product-skills.ts`、`product-client-skill.ts`、`product-crm-skill.ts`、`task-policies.ts`、`expert-build-skill.ts`、`expert-admin-skill.ts`、`runtime-expert-bridge.ts`、`hub-helpers.ts`；
   - **双层意图路由与专家包**：前端 L0 `intent-router/l0-rules.ts` + 后端 L1 `gateway/internal/llm/intent_classify.go` + **18 个源码官方专家包 + 2 个数据库官方专家**（Day 0 用 `dbx` 实盘确认 `mofang_config.expert WHERE official = true`）；
   - **配套单测更新**：`model-catalog.test.ts`、`composer.test.ts`、`codex-config.test.ts`、`pre-send-router.test.ts`、`intent_classify_test.go`。
5. **对话流 V2 后端持久化精确落点**：
   - **① 资源中心素材多版本**：归属 **`services/config` (`FileService`)**，物理库为 **`mofang_file`**（`file` 表按 `workspace_id` HASH x16 分区！新增 `asset_group_id`、`version`、`is_primary`、`parent_file_id`，部分唯一索引**必须包含分区键 `(workspace_id, asset_group_id)`**，并在 `schema_pg_test.go` 补齐独立分区基表测试）；
   - **② 任务事件 `seq` 与跨端快照恢复**：桌面端主对话由本地 Thin-Shell 权威生成单调 `seq` 与任务快照，跨端同步扩展 **`services/cloud`（物理库 `mf_clond` 的 `clond_session_snapshots` / `stream`）**，支持丢弃旧序号事件、缺序拉最新快照；
   - **③ 广告 / 物流 / 履约**：中台提供写接口前仅落“方案生成 + 卖家确认/撤销账本记录”，严禁伪造外部平台已执行回执。

### 4.5 工作流全量重构（`services/workflow` + `mofang_nodes` 24 个生产节点三档拆解）

- **服务端执行通道**：`services/workflow/clients/` 与 `nodev2/jsrt/` 切向 `services/toolhub/`（锁死 `code@semver`），复用 `ResolveAtomicV2WorkflowCapability` 推导读写副作用与异步媒体并发类，`execution_uncertain == true` 严格映射 `unknown` 禁重发。
- **节点工程基建改造**：升级 `nodes/mofang_nodes/tooling/sync-contracts/tools.mjs`（从旧 `/v1/workflow/user-nodes/capabilities` 切向 `services/toolhub` 带 `@semver` 快照导出），合入 `TC-06` 门禁，清理 `LEGACY_RETIRED_TOOLS` 豁免表与 `aoxia-report.mjs`。
- **全量 30 个节点目录精确盘点与三档改造策略**（24 个正式生产节点 + 6 个已在 `NON_PRODUCTION_NODE_CODES` 豁免的 demo/game/debug 节点；注意 **13 条官方工作流仅覆盖 17 个生产节点，另有 7 个独立生产节点同样受 `gates` 硬约束**）：
  - **A 档（9 个节点，已纯调数据中台 `dp_*` + 基础模型/OSS，仅需绑定 `code@semver` 与过 `TC-06`）**：8 个 `dp-amazon-*` / `dp-tk-*` 节点 + `product-discovery`；
  - **B 档（6 个节点，纯一方业务/ERP/会话工具，切 `toolhub` Builtin 新契约）**：`product-library-collected`、`product-library-shop`、`profit-calculation`、`product-collection`、`conversation-chat`、`amazon-margin-filter`（仅 1 个合规工具需切中台）；
  - **C 档（9 个节点，重度依赖老三方 `sorftime`/`fastmoss`/`coladata`/`eric`/`aoxia`，王炜核心攻坚面）**：
    - *13 条官方流内的 5 个核心节点*：`market-analysis`（5 工具）、`product-evaluation`（21 工具，被 7 条主流引用）、`supplier-sourcing`（6 工具，1688 货源）、`product-optimization`（23 工具，含合规+生图抠图去水印+`ecom` 批次，须同步移除缺失的 `image_translation`）、`product-publishing`（14 工具）；
    - *未进官方流的 4 个节点*：`compliance`（7 个合规工具）、`product-sourcing-collection`（6 个 1688 工具），以及绑死已退役 `aoxia_*`/`storage_*` 的 **`product-research` 与 `product-research-dedup-v2`**（Day 0 优先确认将这两个旧研究节点归档移入 `NON_PRODUCTION_NODE_CODES`，避免无效迁移）。

---

## 五、三人分工与四泳道协同矩阵

> 排期画板（`mofang-refactor-board`）按职责拆为 4 条泳道（`lane-a` ~ `lane-d`），由 **熊文杰、王炜、时忻序** 三人推进（其中 `lane-d` 后端底座在无第 4 位后端加入时，由熊文杰通过独立 Worktree AI 会话并行托管）。

| 泳道 | 负责人 | 负责模块与对应画板任务 ID | 关键交付物 | 上下游依赖 |
| --- | --- | --- | --- | --- |
| **`lane-a`（业务编排与对话流）** | **熊文杰** | `A-01`~`A-10`：三仓建分支与跨端 4 份契约冻结、前后端 L0/L1 意图路由、前端 ToolHub 接线 + 7 处直调点收口 + Code Mode `effectMode`、对话流 V2 框架（`FlowPresentation`/集合账本/弹性 Loop/`EXEC99-2`）、18+2 官方专家包重写、一次性迁移 CLI、全量对话回归/计费对账/迁移彩排、每日 17:30 `pre → dev` 双线同步 | 冻结契约、对话流 V2 主干、20 位官方专家包、迁移 CLI、对账与彩排报告、`pre→dev` 清零台账 | 依赖王炜 `B-01`/`B-02` 锁定中台可用清单与精修覆盖表；与时忻序 `C-01`~`C-05` 联调 `card-kit` |
| **`lane-b`（数据中台与工作流）** | **王炜** | `B-01`~`B-07`：数据中台全量能力拨测与缺口定表、精修覆盖配置（含 `siteFormat`/`effectMode`/`pricingKey`）与沙盒验证、同题双盲评测题库、`services/workflow` 切 `toolhub`、24 个生产节点分批迁移（覆盖全部 13 条官方工作流 + 主流外节点收口）、工作流回归与双盲评测报告及复测签收 | 《上线可用/降级/暂下线》表、上游消耗参考表、精修覆盖配置、全绿 `mofang_nodes` 包、同题双盲评测签收单 | **Day 0 最先解锁全链路**（`12-31 18:00` 锁定 `B-01` 清单）；依赖 `D-02` `toolhub` 底座联调 |
| **`lane-c`（对话流组件与视觉）** | **时忻序** | `C-01`~`C-05`：`FlowPresentation` props 与 `card-kit` 积木拆解、`card-kit` 主体收口（行内协作区/状态栏联动/单专家无框/`message.tsx` 与右栏回看修复）、V2 新积木与 `card-host/v099/` 白名单安全清理、真流式与老会话静态快照联调、暗色/窄屏/大列表/键盘焦点验收与二次复测 | 收口后的 `card-kit` 全套 V2 组件、安全清理后的 `v099` 目录、多态视觉与交互验收报告 | 依赖 `A-02` 冻结 `FlowPresentation` 契约；不阻塞于后端数据库改造 |
| **`lane-d`（后端底座与新计费）** | **待认领（暂由熊文杰并行 AI 托管）** | `D-01`~`D-04`：`services/toolhub/` 隔离骨架与 CI zero-import 门禁、中台定时同步 + Builtin 全套重写（ERP/CRM/ecom/媒体编排/类目/价卡）+ `services/config` 专家校验器与 `services/ecom` 切流、`services/user` 新计价规则表 + `SettleReservation`/`resolveBillIdentity` + `toolhub` 计费中间件、`mofang_file` 素材多版本与 `mf_clond` 快照 `seq` | 独立 `mf-toolhub-rpc` 服务、自管新计费闭环、`ecom`/`config` 切流、`mofang_file` 与快照接口 | 若有第 4 位后端研发加入，可整条泳道直接独立接手 |

---

## 六、分阶段实施里程碑与 6 条封版硬闸门（`2026-12-30 ~ 2027-01-09`）

```mermaid
flowchart LR
    D0["Day 0 (12-30~12-31)<br/>契约冻结 + 中台拨测<br/>(硬闸门 G1)"] --> D12["Day 1~2 (01-04~01-05)<br/>底座成型 + 全端垂直贯通"]
    D12 --> D3["Day 3 (01-06 12:00)<br/>首次全端合拢 + 专家/节点/迁移CLI<br/>(硬闸门 G2)"]
    D3 --> D45["Day 4~5 (01-07~01-08)<br/>双盲评测 + 对账彩排 + pre合入清零"]
    D45 --> D6["Day 6 (01-09 周六)<br/>封版冒烟 + G3~G6 签收 → 切流窗口"]
```

| 闸门编号 | 触发节点 | 准出硬标准（不过线不切流） |
| --- | --- | --- |
| **`G1`** | `2026-12-31 18:00` | 三仓 `refactor/20261230-toolhub-v2` 就绪；4 份跨端契约冻结；王炜输出中台拨测可用/缺口签收表并确认旧节点归档范围 |
| **`G2`** | `2027-01-06 12:00` | `mf-client` ↔ `gateway` ↔ `services/toolhub` ↔ 数据中台 ↔ `services/user` 新计费 ↔ `services/workflow` / `services/ecom` 首次端到端真实跑通 |
| **`G3`** | `2027-01-09 12:00` | 重构前后同题双盲评测（覆盖美站、英/德非美站、合规正负样本、1688 货源及 20–30 组生图/视频）核心准确率、合规召回率与生图可用率不低于基线 |
| **`G4`** | `2027-01-09 12:00` | 自管实时计费 100% 规则覆盖（零静默 0 扣费）、`SettleReservation` 预冻结退差与 `credit_bill_summary` 账单展示对账差额严格为 **0** |
| **`G5`** | `2027-01-09 12:00` | 自动化门禁全绿（zero-import `services/tool`、`ForbiddenVendorTokens`、`TC-06`、`make check-sql` & `make test-sql` 零 SKIP）+ **克隆库一次性迁移彩排与快照回滚演练 100% 通过、老会话只读打开无白屏** |
| **`G6`** | `2027-01-09 12:00` | `pre → dev` 双线同步台账清零（`pre` 上所有一方业务/计费修复已在 `toolhub` 复刻验证，无遗漏回退） |

---

## 七、开工前必须盯紧的 3 项首日动作（Day 0 落实）

1. **锁定中台缺口与旧节点裁剪（王炜 `B-01`）**：`12-31 18:00` 前完成中台全量拨测，书面锁定非美 Amazon、1688、Temu、Shopee/Walmart、多模态与原业务 MCP 的“可用 / 降级建议 / 暂下线”清单；同步确认将未进官方流且绑死 `aoxia_*` 的 `product-research`、`product-research-dedup-v2` 归档进 `NON_PRODUCTION_NODE_CODES`。
2. **保护主仓本地未提交工作（熊文杰 `A-01`）**：切出 `refactor/20261230-toolhub-v2`（或独立 Worktree）前，先核对保留 `mofang-server`（4 个 `SKILL.md`）与 `mf-client` 当前本地未提交改动，严禁执行重置清空；同日提请或配置 `mf-toolhub-rpc` 的 Jenkins / K8s / 本地隔离栈槽位。
3. **确认 `lane-d` 是否增派后端专人（`BLK-A1`）**：若维持 3 人编制，严格执行 `sprint-schedule.md` 中的多 Worktree AI 并行纪律与周二（`01-05`）范围弹性裁剪阀。
