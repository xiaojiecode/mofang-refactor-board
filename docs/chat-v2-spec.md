# 魔方 AI · 流式对话 V2 实现与验收规范（附 `mf-client` 真实目录映射）

> **来源说明**：同步自流式对话 V2 评审规范（`v0.9.9 / V2 独立评审稿`），并针对 `mf-client`（React + TypeScript + Thin-Shell）与 `mofang-server` 生产仓库补充了**源码落点映射表与清理保护边界**，供 **熊文杰（`lane-a`）** 与 **时忻序（`lane-c`）** 并行开发验收直接对齐。
> **配套文档**：[魔方全域重构统筹方案](./master-refactor-plan.md) · [冲刺排期与硬产出计划](./sprint-schedule.md)

---

## 00　评审原型脚本 → `mf-client` / `mofang-server` 生产源码映射表（必读）

> 评审稿第 04、06 节引用的 `assets/presentation.js`、`v099-*.js`、`CreativeNode.vue` 均出自原型演示仓库，**不能直接在生产仓按原文件名查找**。实际施工请严格按下表定位：

| V2 规范职责 | 评审原型入口 | `mf-client` / `mofang-server` 真实生产路径与施工动作 |
| --- | --- | --- |
| **界面选择契约 `FlowPresentation.resolve`** | `assets/presentation.js` | **新建** `mf-client/src/features/mofang-chat/flow-presentation/`（纯函数确定性推导 `scene / component / summary / team / count / remaining / outcome / canContinue` 并配单测） |
| **确定性集合账本与二轮承接** | `assets/outcomes.js` | **扩展** `mf-client/src/lib/thin-shell/tool-hub/handoff-data-store.ts`（复用本地 SQLite `session_handoff_data` `d_xxxxxx`，新增 `{ target, criteriaVersion, retainedIds, excludedIds, qualifiedIds }` 集合投影层） |
| **并发与单轮分派边界 `EXEC99-2`** | 规范第 02 节（单轮 ≤6 / 同时 ≤4） | **修改 2 处**：① `mf-client/src/lib/thin-shell/team-coordinator/coordinator.ts`（改为 `6 / 6 / 4`）；② `mf-client/src/lib/thin-shell/tool-hub/core-catalog.ts`（`team_plan_dispatch` `assignments.maxItems: 4 → 6`）；`codex-config.ts` 现行 `max_concurrent_threads_per_session = 4` 已匹配 |
| **替换 `TeamCardTabs` 与多专家行内协作区** | `v099-team-card.js` | **替换** `src/features/mofang-chat/card-host/TeamCard*.tsx` 与 `components/final-card-extensions/live-team-card-tabs.tsx`（共 16 文件）；**同步必改**：① `components/message.tsx`（解除 `teamAbsorbsReply` 吞主回复）；② `components/output-subagent-workspace.tsx`（取消终态自动 `closeSubagentTab`）；③ 兼容消费 `TeamPlanSnapshot` 静态只读回放老会话 |
| **统一业务结果组件层 `card-kit`** | `v099-structured-result.js` / `v099-product-signals.js` / `v099-analysis.js` | **收口** `src/features/mofang-chat/components/card-kit/`、`card-host/kit/`、`card-host/widgets/`（接入 `mf.ui/1` `ui_upsert_card`）；新增同源可点指标、部分交付二轮确认卡、方案确认撤销卡 |
| **`card-host/v099/` 安全清理红线** | `v099-*.js` | **严禁整目录删除 `src/features/mofang-chat/card-host/v099/`（90 文件）**！必须保留被 `src/features/business-data/`（23 文件）引用的共享图表/类型，以及 `generate-report-tool.ts` / `report-*` 图文报告引擎；仅清理 `V099AgentShellCard`、`V099DataCard*`、`V099GeoCard`、`V099ExecutionChoiceCard`、`V099LiveStrip`、`V099NextStepsCard`、`V099WorkflowResultCard`、`mock-*` |
| **澄清与图形简报** | `brief-templates.js` / `gen-input-form.js` | **复用** `src/features/mofang-chat/components/ClarifyDock.tsx`（解除与旧 `TeamCardTabs` 激活页签的强耦合） |
| **引用、无限画布与素材多版本** | `CreativeNode.vue` / `inlineCanvasOutputs` | 前端 `src/features/mofang-chat/canvas/`（同步替换 `creative-brief.ts`、`image-request.ts`、`video-request.ts` 硬编码旧 `gw.*` 工具名）；后端 **`mofang-server/services/config` (`FileService`，物理库 `mofang_file` 分区表 `file`)** 补 `asset_group_id / version / is_primary` |
| **任务事件 `seq` 与断线快照** | `run-model.js` / `v099-task-status.js` | 客户端本地 Thin-Shell 生成单调 `seq`，跨端轻快照同步扩展 **`mofang-server/services/cloud`（物理库 `mf_clond` `clond_session_snapshots`）** |

---

## 01　先确定展示责任

> **同一份任务数据，三种读法。** 对话给判断和选择，任务状态与输出保留过程与产物，操作区展示选中对象的完整内容。三处共用任务、轮次、版本和对象标识。

| 谁提供 | 需要提供什么 | 前端如何使用 |
|---|---|---|
| 主控 | 用户目标、约束、缺失项、任务依赖、执行者、是否需确认 | 能开工则给计划。只追问会改变范围、成本或可执行性的内容。 |
| 执行专家 | 当前动作、已完成项、待完成项、取数范围、证据和产物 | 单专家直接展示相应业务内容。多专家共用一个协作区，展开定位到单项。 |
| 任务服务 | 任务状态、每次重试、最新序号、计时、错误和可恢复操作 | 任务栏、行内说明和时间一起更新。忽略重复或过时的事件。 |
| 业务模块 | 可查对象、版本、权限、允许的动作、写入回执 | 选择与预览绑定同一个对象，根据权限和状态决定可用操作。 |
| 主控汇总 | 目标完成量、限制、各专家主要成果、交付物索引 | 多专家完成后合并同义结论。保留影响决策的例外。图表、图片、视频、文件各有可打开的入口。 |

**输出顺序**　先交付用户请求的结果，再给改变决策的依据，最后提供与所选对象对应的动作。空项直接省略。主控直答和单专家都不增加协作外框。只输出用户可核对的动作与依据，内部提示、原始推理、令牌与调试日志不进对话或附件。

---

## 02　澄清和执行

**沿用 v0.9.9**　选品、做图和视频使用图形简报，固定入口按需提供多选或业务澄清。输入框上方只放当前需处理的一份表，确认后收成一条可修改回执。首屏保留最多 4 个主要字段，其他放在更多设置。字段随上级选项变化，隐藏字段不提交。

- 用户明确给出的值优先。推荐、记忆、用户原话分别标来源。修改已有回执时恢复上次选择。
- 仅在原入口允许且条件完整时启动 60 秒倒计时。接触表单即暂停。建联、授权、发布、付费等需按原规则确认，不让通用倒计时替用户决定。
- 同一专家重复调用按任务分段，按专家标识去重统计人数。遵循 `EXEC99-2` 的单轮分派与并发约束，**一轮最多 6 位、同时最多 4 位执行**。并行任务分行显示，依赖项显示在等什么。
- 用户展开「任务说明」后保留展开位置，依次显示已完成、当前动作、待完成、依据。计划变化时更新对应行并解释分母为何改变。倒计时、已用时与实际处理量分别计算。
- 总量未知时显示最新有效动作与时间。断连时标注最近一次同步，不自行推进。暂停保留阶段，取消保留已交付结果。恢复时只重试未完成对象。

---

## 03　回执与目标分别判断

| 层次 | 定义与例子 | 不能推断的事 |
|---|---|---|
| 任务运行状态 | `pending` 待处理、`running` 执行中、`paused` 已暂停、`blocked` 已阻断、`completed` 已完成、`failed` 失败、`canceled` 已取消 | 专家全部返回不代表用户目标达成 |
| 组件展示状态 | 保持组件呈现状态，如警告或部分完成 | 组件提示不反写任务枚举 |
| 目标达成 | 有目标时区分全部达成、部分交付、零条达标。无数量目标按交付内容说明 | 估算值不标实测，预览不标已发布 |
| 业务动作 | 记录具体对象的确认、请求、成功、失败和可撤销性 | 生成方案不代表已执行，已上架不代表有库存 |

**部分交付的判断**　对符合约束的稳定业务标识去重，缺口等于目标减去累计达标数，最低为零。只有目标单位、范围与达标定义一致才可跨轮累加。更改条件时生成新口径，重新评估历史对象。无目标、无证据或仍在执行时不推测达成率。

**数字要能解释**　指标带上标签、单位、筛选条件和对应查询。数字和右侧明细由同一结果集产生，点击后第一屏显示筛选与总数。原因可能重叠时指定互斥主因或明确可重复计数。空集打开后说明空的原因。没有明细就去掉可点击样式。

**二轮承接**　给「部分交付」提供悬停、键盘聚焦与点按三种入口。按原因展示可修复范围，允许先改追问。补选继承有效条件和已达标集合，排除查过的对象。若问题是缺报价，可改为仅复核缺报价集合。重新授权、改条件、补查和扩大范围分别描述影响。保留首轮快照和文件。

---

## 04　界面选择契约（`FlowPresentation`）

最小判定样本：

```json
{
  "scene": "selection",
  "status": "completed",
  "assignments": [{"expert":"selection"},{"expert":"pricing"}],
  "missing": [],
  "requiresApproval": false,
  "items": [{"id":"SKU-A","qualified":true},{"id":"SKU-B","qualified":false}],
  "target": 2,
  "actions": [{"id":"compare","enabled":true}]
}
```

该输入推导得到：`scene=selection`、`component=product-gallery`、`summary=true`、`team=false`、`count=1`、`remaining=1`、`outcome=partial`、`canContinue=true`（合并成果直出、执行分工默认收起、展示 1 项缺口可继续二轮处理）。

| 规则 | 处理方式 |
|---|---|
| 需要确认或缺条件 | `requiresApproval` 先进入确认界面，必填不全时不得放行。普通缺项优先澄清。其余按 `scene`，无声明时由 `kind` 和 `blocks` 交给组件注册表判断。 |
| 未知类型或未知状态 | 未登记场景回退到可读内容，未知状态暂按待处理展示。正式接入时需提示同步，并阻止依赖该状态的写入。 |
| 协作区 | 多名不同专家且处于执行、等待、暂停或阻断时展示。确认和澄清优先。结束后默认收起，可在右上角任务状态栏或点击条目在右侧回看。 |
| 接续动作 | 只呈现可用动作。注册表最多 2 个，通用回退最多 1 个。预览、引用、下载等对象工具与业务主操作分开。 |
| 结果选择 | 集合账本条件同时驱动计数和右侧列表，从真实请求和 `session_handoff_data` 回执读取。 |

**正式联调核心字段契约**（复用既有服务标识，不重复建任务中心或文件库）：

| 数据 | 最少需要字段 | 失败与边界处理 |
|---|---|---|
| 任务事件 | `runId / turnId / taskId / attempt / seq / status / updatedAt`，依赖、动作、完成量和单位 | 旧 `seq` 事件直接丢弃；发现缺序拉取最新快照，避免重放过期按钮 |
| 成果与依据 | `artifactId / version / type / source / observedAt`，估算假设、分母和可预览对象 | 数据缺失显示待核实；失效版本保留名称并允许重新选择 |
| 指标和查询 | `metricId / snapshotId / filter / total / unit / cursor` | 明细与总数不一致时提示刷新，保留已有勾选 |
| 二轮补足 | `parentTurnId / criteriaVersion / retainedIds / excludedIds / target / reason` | 不同口径不合并；重复返回的达标项只计一次 |
| 操作回执 | `actionId / objectIds / version / permission / confirmation / requestId / receipt` | 防止重复提交；按对象报告成功和失败，缺外部写接口时诚实标为方案确认记录，严禁伪造已执行回执 |

---

## 05　选择、引用和画布

- **商品与列表规模**：对话流内只放少量代表性条目，大列表（超列表 20 条 / 表格 30×8 `RESULT_LIMITS`）进入右侧操作区按快照分页，翻页勾选按稳定 ID 保存，筛选后提示隐藏已选项。
- **混合引用**：商品映射为 `product`，文章与文件映射为 `document`，画布图片与视频映射为 `canvas`，保留 ID、名称、类型和版本；输入框与消息均可打开来源，超 8 项支持改引完整清单并提示范围变化。
- **图片与视频多版本**：同一来源与版本重复放入画布时定位已有节点；新生成版本保留旧版本，采用后同步 `mofang_file.file` 的 `is_primary = true` 主素材标记。
- **底部任务文件区**：有文件才渲染，优先露出主文件，多余文件支持「查看全部文件」原位展开；文件名面向用户，**严禁暴露本地文件系统路径**。

---

## 06　19 项业务能力与展示交付对照表

| 能力 | 固定必填信息 | 交付类型 | 可接续能力 |
|---|---|---|---|
| 选品 `selection` | 平台、站点、品类或关键词 | 候选商品、评估对比、竞店名单、选品报告 | 利润测算、合规检查、商品采集、Listing 优化 |
| 商品采集 `collect` | 商品链接或关键词 | 已采集商品、字段完整度 | Listing 优化、合规检查、利润测算 |
| Listing 优化 `content` | 商品、平台、站点与语言 | 标题与卖点、质量检查 | 合规检查、图片生成、商品上架 |
| 合规检查 `compliance` | 商品名称或文案、平台、站点 | 风险项、合规结论 | Listing 优化、商品上架 |
| 图片生成 `media` | 画面要求 | 图片、生成说明 | 视频生成、Listing 优化、商品上架 |
| 视频生成 `video` | 镜头与文案要求 | 视频、分镜脚本 | 达人建联、商品上架 |
| 达人建联 `influencer` | 商品、目标市场 | 达人名单、匹配对比、建联话术 | 工作流、数据运营 |
| 外贸获客 `prospect` | 产品或工厂资料、目标市场 | 客户线索、开发计划、开发信草稿 | 工作流、Listing 优化 |
| 跨境浏览器 `browser` | 要在页面上完成的事 | 操作步骤、涉及页面 | 商品采集、店铺授权 |
| 店铺授权 `auth` | 平台 | 授权状态、授权步骤 | 数据运营、商品上架、选品 |
| 流量增长 `geo` | 增长对象（商品链接、店铺、品牌或网站） | 流量诊断、排名归因、动作与验证标准、增长计划 | Listing 优化、广告优化、达人建联、利润测算 |
| 数据运营 `ops` | 店铺、指标或问题 | 经营指标、经营数据卡与来源、经营判断、建议动作 | 选品、利润测算、流量增长 |
| 商品上架 `publish` | 商品、目标店铺、Listing 内容 | 上架检查、发布确认 | 数据运营、流量增长、达人建联 |
| 广告优化 `ads` | 按场景 | 账户体检、改动方案、确认记录 | 利润测算、视频生成、数据运营 |
| 物流方案 `logistics` | 按场景 | 线路比价、落地成本、补货计划 | 利润测算、广告优化 |
| 订单履约 `fulfillment` | 按场景 | 发货倒计时、在途异常、处理清单 | 物流方案、利润测算 |
| 利润测算 `pricing` | 商品与成本、平台与站点 | 成本与利润、定价方案、利润结论 | 合规检查、Listing 优化、商品上架 |
| 工作流 `workflow` | 要自动化的事 | 工作流方案、节点与顺序 | 选品、商品上架 |
| 电商运营 `commerce` | 经营目标 | 运营计划、优先级、运营建议 | 数据运营、选品、商品上架 |

---

## 07　正式接入四步验收顺序

1. **产品与交互**：核对同一能力的不同问法、简报必填项与回执卡片，确认单专家无框、多专家行内收起、部分交付缺口原因一目了然。
2. **主控与状态账本**：用真流式事件验证 4 并发排队、乱序/重复 `seq` 丢弃、缺序拉快照、暂停恢复、部分交付与二轮去重补查，确认状态栏数字与右侧明细严格同源。
3. **多态视觉与老会话兼容**：在窄屏、暗色模式和纯键盘焦点下核对草稿、翻页勾选、主素材切换与右栏回看；抽检历史 `TeamPlanSnapshot` 老会话确认静态只读打开零白屏。
4. **权限、扣费与门禁**：对店铺授权、建联、上架、扣费/预冻结退差与方案确认单独校验权限及回执；对失败单测先核查真实规则，严禁删断言换取绿灯。
