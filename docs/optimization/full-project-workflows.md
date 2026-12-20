# 工作流、Agent、SQL 诊断与模型接入验收

2026-12-19 至 2026-12-20，本机 Windows，Python 3.12.13，SQLGlot 30.29.0。对应[全项目审查](full-project-audit.md)中的 WF-001 至 WF-008、SEC-003、LEARN-001 至 LEARN-004、LLM-001、LLM-002、SQL-002 和 PERF-002。测试使用独立源码副本、合成数据、临时 SQLite、真实本地索引与模拟模型。没有读取用户数据库或调用外部付费模型。

## 一、工作流如何执行

`POST /api/v1/query`、`POST /api/v1/query/stream` 和 MCP `nl_query` 复用 [run_query](../../app/workflow/query_service.py)。查询先确认计划是否可用，再申请容量、绑定租户和会话、捕获数据库目标。每个目标建独立节点注册表，多个目标共享本次请求的模型调用额度。每轮按 [YAML](../../app/workflow/plans/) 中的 `node_order` 执行。模型只能给出内容，流程转移由 [WorkflowRunner](../../app/harness/runner.py) 和固定计划决定。

| 计划 | 固定节点顺序 | 何时使用，返回什么 | 默认最大行数 / 语句毫秒 | 单节点重试上限 / 总迭代上限 |
|---|---|---|---|---|
| `request_query` | parse_nl → schema_linking → generate_sql → validate_sql → execute_sql | 默认入口，可自动选择。生成候选，按需校验和执行 | 继承部署配置，默认 1000 / 30000 | 0 / 5 |
| `gensql_agentic` | schema_linking → generate_sql → validate_sql → execute_sql | 显式选择，跳过独立的自然语言解析节点 | 100 / 30000 | 1 / 10 |
| `ez_query` | schema_linking → generate_sql → execute_sql | 可自动选择。没有 validate_sql，执行时提示该限制。关闭计划评估，保留执行防护 | 100 / 10000 | 1 / 10 |
| `reflection` | schema_linking → generate_sql → execute_sql → reflection，须修正时走 generate_sql → execute_sql → reflection | 显式指定 database 且 execute 为真。使用本轮执行诊断和原模型修正，不含 validate_sql | 两次执行均 100 / 30000 | 3 / 10 |
| `chat_agentic` | parse_nl → hybrid_search → generate_sql → validate_sql → respond | 显式选择，检索 top_k 为 10，返回候选、引用与回答。没有执行节点 | 不执行 | 2 / 5 |
| `explore` | parse_nl → hybrid_search → format_sql | 显式选择，检索 top_k 为 15。返回检索摘要与引用，不生成 SQL、无需模型。关闭计划评估 | 不执行 | 1 / 3 |
| `metric_query` | metric_resolve → validate_sql → execute_sql | 显式指定已连接库、领域、指标与目录版本。须启用 schema 关联，单候选，不接受外部 DDL 或模型覆盖。无模型调用，返回目录版本与摘要 | 500 / 30000 | 2 / 5 |
| `candidate_review` | parse_nl → schema_linking → generate_sql → candidate_review → validate_sql → execute_sql | 须启用 `CANDIDATE_REVIEW_ENABLED`，默认关闭。显式指定数据库、单候选，禁止自动选择。拒绝或不完整的复核立即终止 | 继承部署配置，默认 1000 / 30000 | 0 / 6 |

- 计划编号精确匹配本地常规 `.yml` 文件的主名和 YAML `id`。路径、符号链接、大小写或空白别名、错误节点结构、非法依赖、重复编号、错误预算均须在运行前被拒绝。结构错误的模板在目录中标为不可用。`POST /api/v1/workflows/custom` 只新增本进程内的目录项，`query_executable=false`。执行计划按 mtime 刷新，管理目录中的基本元数据来自进程启动时的快照。
- 默认 `auto_plan=false`。自动选择及 `/api/v1/workflows/simulate` 使用同一规则层与历史层，空领域统一为 `default`。仅选择 `request_query`、`ez_query`，把选择器给出的 `gensql_agentic` 映射为含自然语言解析的 `request_query`。其他结果触发安全回退并保留原因，库内可选的 L3 模型分类不参与公共路由。`agent.workflow.default` 和 `auto_select` 的示例值不能代表请求实际默认值。
- 生命周期为 `setup_input`、权限检查、`execute`、`update_context`、`evaluate_result`。跳过的节点产生 `skipped` 事件。计划评估关闭时，节点报告的错误仍会使工作流失败。重试还受 `max_node_retries` 限制，跳过及重试均消耗总迭代额度，表中上限不能简单相加。预算耗尽返回中止，不将 YAML 中的 `force_output` 当作成功保证。
- 反射首轮只允许数据库执行错误进入修正分支。权限、只读、澄清、目标变化等阻断直接结束。修正前使用本轮 SQL 和脱敏错误类别，修正后清空上一轮候选及结果。`reflection_max_rounds` 额外限制修正次数，设为 0 时不再生成。空结果可触发复查，仍须检查实际行数与错误。
- 要求执行时，含 `validate_sql` 的计划强制校验。只预览时由 `run_validation` 决定，指标和候选复核始终校验。执行需要 `execute=true` 和实际目标库。声明了执行限额的模板只可收紧部署配置。本地构造 130 行 SQLite 后，主计划返回 130 行，`ez_query` 返回 100 行并报告截断。
- 事件 `stage` 含 `stage/status/skipped/db_id/duration_ms/attempt`，最终 `done`、JSON 与任务跟踪均可通过 `query_id`、`workflow_ids` 对照。多库保留每个目标的候选与证据，主 SQL、主校验、主执行、会话 SQL、跟踪行数和 `plan_output` 使用同一主候选。首库 SQL 无效、次库返回 5 行的回归中，主执行保持空值。`/workflows/traces` 返回当前租户可见的进程内最近记录，全局窗口为 100 条，与逐工作流的 JSONL 轨迹分开。

## 二、13 个节点的边界

表中阶段名来自 [plan_runtime.py](../../app/workflow/plan_runtime.py)。测试目录为 [tests/test_nodes](../../tests/test_nodes)、[tests/test_api](../../tests/test_api) 与 [tests/test_harness](../../tests/test_harness)。

| 节点 / SSE 阶段 | 输入与输出 | 已核验行为及适用边界 |
|---|---|---|
| parse_nl / parse | 问题 → SQR、语言、意图、歧义 | 本地解析，不为路由调用模型。缺失语义仍须澄清 |
| schema_linking / retrieve | SQR、Schema、领域 → 关联表列与警告 | 领域词表可匹配中英文、映射表和表达式列。缺向量索引时仍走本地匹配，歧义列不能任意绑定首表 |
| hybrid_search / retrieve | 问题、领域、库 → Schema、指标、文档及可追溯引用 | 租户隔离、领域筛选、命中目标库。无库时跳过表检索。未启用的索引可返回空命中 |
| generate_sql / generate | 问题、上文、Schema、规则、检索资料 → candidates、primary_sql | 元数据捷径可直接提供候选。其他情况用预算路由，修正沿用显式模型。截断和拒答不产生可执行候选 |
| candidate_review / review | 单一 SQL 与问题 → 复核决定 | 只接受符合约定的批准结果，复核不能替换原 SQL。批准后仍须校验 |
| validate_sql / validate | 候选、方言、Schema、业务规则 → ValidationReport | 分开报告语法、引用、类型和业务警告。缺实库时只可声明静态依据 |
| execute_sql / execute | SQL、已绑定连接、限额 → columns、rows、row_count、truncated | 检查连接身份、只读 AST、校验前置条件、驱动保护、行数与超时。澄清文本不执行 |
| reflection / reflect | 当前 SQL、执行结果或错误 → needs_revision、修正建议 | 规则分类，模型只参与下一次 SQL 生成。错误不复用上一轮行数 |
| respond / respond | 查询和候选上下文 → response、response_source | 完整回复标为 model。缺模型、截断、拒答、工具请求等退回 template，旧适配器可省略 finish_reason |
| format_sql / format | SQL 或检索结果 → 格式化 SQL 或中文摘要 | explore 的 response_source 为 search，不构造虚拟查询或结果 |
| metric_resolve / resolve | 服务端目录、显式指标与维度 → 受约束 SQL | `METRIC_CATALOG_PATH`、版本和租户范围必须匹配。v1 聚合与 v2 日历、查找映射有 SQLite 对照测试，未接通任意外部 MetricFlow 服务 |
| explain_plan / explain | 只读 SQL、连接 → 原始计划、规则分析或可选模型解释 | 可独立构造，八个模板没有单独安排该节点。检查 EXPLAIN 和读权限，限制结果和时间 |
| dialect_translate / translate | SQL 与方言 → 翻译后的 SQL | 可独立构造，八个模板未使用。SQLGlot 生成的目标 SQL 仍需目标引擎校验 |

[检索节点](../../app/nodes/hybrid_search.py) 每类至多提供 3 条引用，文档按原文 ID 去重，优先用 `parent_doc_id`。默认领域兼容无领域上传。标题最多 100 字符、片段最多 200 字符、上下文总长最多 1500 字符。[提示构建器](../../app/core/prompt_builder.py) 将这些片段作为不可信资料，实库 Schema 存在时也能使用。`plan_output.search.references` 只给出类别、标识、标题、领域或库等元数据。上传、更新、检索、删除使用本地 LanceDB 与 BM25，通过空领域、跨领域和重复文档检查。模拟向量仅证明接线与隔离。

[共享执行入口](../../app/harness/direct_sql.py) 对 REST 直接执行、MCP 直接 SQL 与内部工具使用当前配置。缺授权、`ask`、`deny` 和损坏配置均拒绝。EXPLAIN 还检查相应工具授权，包含 MCP 传来的已带前缀语句。只读策略独立解析原 SQL，SQL 类型诊断的 AST 复用不会关闭此项防护。SQL 在某个驱动成功执行仅证明该样本可运行。计量口径、时间范围、过滤条件和结果集合需用独立预期值核对。

## 三、Agent、领域实例和反馈

[启动注册表](../../app/bootstrap.py) 注册 6 个工作 Agent。`OrchestratorAgent` 是单独的协调类。它们由内部调用者或领域实例使用，注册本身不会改变正常 SQL 请求的 YAML 路径。`AgentBus` 提供进程内通信，`AgentTraceCollector` 收集协作事件。

| 组件 | 数据流和能力 | 验证与限制 |
|---|---|---|
| orchestrator | 规则分析问题复杂度、选择既有协作函数、汇总结果和冲突 | [test_orchestrator.py](../../tests/test_agents/test_orchestrator.py) 与 [test_collaboration.py](../../tests/test_agents/test_collaboration.py)。缺少执行结果时不能把跳过标记当作真实查询结果 |
| nl_understander | 文本或字典 → NLParser → SQR、语言、意图 | 本地规则解析。`test_nl_understander.py` |
| schema_retriever | SQR 和 Schema → 过滤表、词表、规则 | 需注入检索器和业务知识。未注入时相应列表可为空，词表或规则故障在元数据中体现。`test_schema_retriever.py` |
| sql_generator | 向注入的生成器传递 SQR、Schema、领域、候选数量、策略、模型与修正上下文 | 无生成器时没有候选，调用方必须检查有效结果。`test_sql_generator.py`。没有验证真实模型生成质量 |
| sql_validator | SQL 与 Schema → 校验报告、passed、诊断计数 | 工具执行成功和业务校验通过分别判断。`test_sql_validator.py` |
| tool_executor | 上下文连接或登记的 db_id → 受限只读执行，另可调用已注入 MCP 客户端 | 共享读授权，调用与上下文限额取较小值。无 MCP 客户端返回失败。`test_guarded_execution.py` 和 `test_tool_executor.py` |
| feedback_processor | 评分、问题、原 SQL、编辑 SQL、会话与领域 → 反馈记录、学习样本 | 1 至 5 分，区分 MySQL 保存、进程内记录和本地学习入队。`test_feedback.py` 和 `test_query_rules.py` |
| 领域 Subagent | 已激活实例的能力、领域、库和权限绑定 → 共享查询服务 | [test_subagent_workflow.py](../../tests/test_api/test_subagent_workflow.py) 覆盖 NL、指标能力、REST/MCP 投影、停用、未绑定、越权覆盖和模型额度耗尽。固定请求与指标计划仍有各自的先决条件 |

[协作实现](../../app/agents/collaboration.py) 提供 `pipeline`、`retry_correction`、`parallel_debate`、`negotiation` 和 `multi_step`。第一种模式在每次运行前清空旧 SQL、候选、验证和执行结果，只有本轮生成候选且验证明确通过才调用 SQL 工具。其余模式用于修正、比较、协商和拆分，须由调用方提供相应依赖。这些接口的单元测试不证明五种模式均可通过工作台执行。

### 反馈到规则的实测步骤

1. 系统工作区提交 `POST /api/v1/feedback` 或调用 `FeedbackAgent`。评分可以单独计入趋势。提取规则需要问题和有效的前后 SQL 改动。非默认租户不能把样本写入系统学习队列。REST 的 `learning` 和 Agent 元数据 `learning_pipeline` 指示本地采集情况。REST 的 `persisted` 只表示是否已写入 MySQL。
2. `GET /api/v1/learning/rule-candidates` 或学习统计读取时触发分析。检查近 90 天内、最近最多 500 条记录。按领域、标准化问题、操作及归一化后的 SQL 片段分组。问题使用 NFC、空白合并与小写。两个独立记录出现相同有效改动才产生候选，单条重复片段只计一次。未改变、缺少问题、无效 SQL、不同领域、不同问题和冲突字面值均有负例。
3. 测试问题为 `Orders (paid)?`，领域为 `sales`。两次从 `SELECT id FROM orders` 添加 `WHERE status = 'paid'`，列表产生 1 条 `pending_review` 规则，`source_count=2`。列表返回 `status/candidates/total`。候选可查看 `id/domain/pattern/description/sql_template/source_count/supporting_query_ids/suggested_enforcement/status`。ID 与分组稳定关联，问题中的括号和问号按普通字符匹配。
4. `POST /api/v1/learning/rule-candidates/review?rule_id=<id>&action=approve` 或 `action=reject`。本地 SQLite 决策持久化后才发布内存状态，另尝试同步可选的 MySQL。成功返回 `status=ok`、`persisted=true`、`message` 和 `rule`。保存故障保留原状态，返回 `status=error`、`persisted=false`，客户端需检查响应内容。批准和拒绝均经过关闭并重新打开后的复查。拒绝后同组样本增加可再进入待审队列。
5. 获批后同领域、同问题在 `applied_rules` 中出现该 ID，进入提示和支持的校验提醒。回归原 SQL 未加过滤时收到 `RULE_WARNING`，数据库仍实际返回 5 行。这里只做建议，无自动改写或自动批准。[test_query_rules.py](../../tests/test_api/test_query_rules.py) 同时核验 Agent 和 REST 可以提供同组证据。

### 审批计数与按日评分

[工作台学习面板](../../frontend_design/workspace/Operations.jsx)分别请求统计、候选、近期反馈和评分趋势。它们的时间范围与持久化来源不同。

| 入口 | 数据来源和计数规则 | 复验要点 |
|---|---|---|
| `GET /api/v1/learning/stats` | 每次读取重新分析候选和审批。进程查询数为零、MySQL 存在查询记录且本次分析成功时，只从持久统计补充 `total_queries`、`total_feedback` 和 `avg_rating` | 旧镜像待审为 0，实际有 1 条时，面板展示 1 条。`avg_rating` 使用五分制数值。分析失败时使用可用的回退记录 |
| `GET /api/v1/feedback/recent?limit=20` | [反馈接口](../../app/api/feedback.py)优先读可用的 MySQL，另有本进程的近期记录 | 近期列表和本地 SQLite 的按日评分是不同数据源。只写入本地学习库时，重启后近期列表可能为空 |
| `GET /api/v1/learning/quality?days=30` | [趋势接口](../../app/api/learning.py)使用 [SQLite 按日统计](../../app/learning/feedback_collector.py)，按服务器本地日期统计当日及之前 29 天的显式评分。仅取 1 至 5 分，0 分及未评分自动查询不计入反馈数 | `accuracy` 为当日平均分除以 5，保留三位小数。界面只显示有反馈的日期，按百分数保留一位小数。该值不能用于评估 SQL 正确率 |

趋势中的查询数来自进程内最多 90 条按日历史，内存没有历史时尝试读取 MySQL 旧趋势并限定日期。SQLite 文件以独立只读连接聚合，再按日期覆盖同日评分和反馈数。仅有评分的日期也会出现，查询数默认为 0。`summary.current_accuracy` 取最后一条日期记录的值，不能当作整个时间窗的平均分。无效日数返回 422，读取评分历史失败返回 503。

本机重启演示中，一条 4 分反馈仍显示 1 次、80.0%。[回归测试](../../tests/test_api/test_learning_api.py)将当天 4 分、2 分和 0 分合并为 2 次、60.0%，并排除昨天的记录。在 1 条五星反馈后写入 501 条无评分查询，仍统计到 1 次、100.0%。评分查询按日期覆盖完整窗口，规则提取仍按最近 500 条样本限制运行。

### 过滤条件提取复查

原 SQL 带行首注释、多行排版和 `ORDER BY name`。改成单行，仅在排序子句前添加 `AND name <> 'users'`。旧版按行比对会把整段 SQL 的删除和重写拆成 5 条改动，并把 `ORDER BY` 误判为 `OR`。现在两条反馈只产生 1 条候选，`source_count=2`、`sql_template=AND name <> 'users'`，建议字段为 `require_where=true`、`require=name`。两次反馈中运算符两侧的空格可以不同。

[分析器](../../app/learning/pattern_analyzer.py) 用 SQLGlot 的 SQLite 词法规则忽略真正的注释、排版和末尾分号，保留带引号标识符和字面值中的空格、转义引号、`--`、`/* */`。先检查能否提取单段新增或删除的子句，再逐词对比复杂改动。[回归](../../tests/test_learning/test_pattern_analyzer.py) 包括重复列、首个条件增删、误拼接尾部、未闭合字面量和纯排版。旧的常规 `WHERE status = 'paid'` 审批 ID 有固定断言。存量审批记录未改写，旧版按整行生成的异常候选与新片段可能不同。这里未验证所有数据库专有的字符串语法，词法筛选也无法证明 SQL 能执行。

## 四、LLM 提供商与配置

本节按 [配置工厂](../../app/llm/factory.py)、[路由实现](../../app/llm/router.py) 和 [设置 API](../../app/api/settings.py) 列出仓库支持的配置名。表内模型名称来自本地默认项。没有验证上游仍提供这些型号、实际账号是否有权限或报价是否有效。

| 提供商配置名 | 仓库默认设置中的模型 | 启动推断与运行条件 |
|---|---|---|
| openai | gpt-4.1、gpt-4.1-mini、gpt-4o | 默认启用。gpt、o1、o3、o4 前缀，`OPENAI_API_KEY`，可指定 `OPENAI_BASE_URL` |
| anthropic | claude-sonnet-4、claude-haiku-4.5 | 默认启用。claude 前缀，`ANTHROPIC_API_KEY` |
| deepseek | deepseek-v4-flash、deepseek-v4-pro | 默认启用。deepseek 前缀，`DEEPSEEK_API_KEY`，可指定 `DEEPSEEK_BASE_URL` |
| google、gemini | google 的 gemini-2.0-flash、gemini-2.5-pro | google 默认启用。gemini 前缀归到 google。设置路由支持两种配置名，系统密钥为 `GOOGLE_API_KEY` |
| qwen | qwen-max、qwen-plus | 默认关闭，启用时需配置模型和可用凭据 |
| groq | llama-3.1-70b、mixtral-8x7b | 默认关闭，启用时需配置模型和可用凭据 |
| azure、azure_ai、bedrock、vertex_ai | 未预置 | 路由认识前缀，需显式配置，并核实部署名、鉴权和 SDK 能力 |
| cohere、mistral、together_ai、ollama、xai | 未预置 | 路由认识前缀。即使为本地模型，当前设置路由也会跳过无可用密钥的提供商 |
| fireworks_ai、perplexity、moonshot、zhipu、openrouter、deepinfra | 未预置 | 走 LiteLLM 前缀分派，逐项实连仍待授权环境验证 |
| 其他自定义名称 | 用户配置 | 系统侧需明确 base_url，按 OpenAI 兼容协议分派，模型名与服务端部署对应 |
| mock | 测试占位响应 | 强制离线模式或系统无可用默认凭据可进入。查询会提示模拟来源，不能据此认定生成正确 |

| 配置或行为 | 生效位置和边界 | 验证入口 |
|---|---|---|
| 选择模型 | [agent.yml](../../app/config/agent.yml) 启动默认 deepseek-v4-flash，fallback 为空。未知启动模型按 openai 兼容处理。系统设置可重建路由，显式请求模型仍须通过校验，修正、复核和回答也传递该模型 | test_factory、test_factory_settings、test_settings_llm、test_plan_execution |
| 设置与密钥 | `providers` 更新模型支持 enabled、models、base_url 和密钥。路由工厂可读取已存的 `rate_limit_rpm`，更新模型没有这个可写字段。保存的有效密钥优先，系统内置项可读取环境变量。禁用及无密钥项不参加设置路由。默认模型缺失时回退至可用列表第一项，fallback_model 须可用且与默认项不同 | test_settings_structure、test_factory_settings |
| 租户模型隔离 | 非默认租户使用自身配置和 `TENANT_LLM_ENDPOINTS` 中批准的 OpenAI 兼容地址，检查地址解析并限定传输目标，关闭代理环境继承和重定向。缺模型、密钥或授权地址不能借用系统路由 | 租户与 SDK 边界测试，未接客户线上端点 |
| 生成温度 | [加载器](../../app/harness/plan_loader.py)接受有限非负数，未声明时为 0.3。[运行器](../../app/harness/runner.py)传入当前步骤参数。快速查询 0.1、反射首轮 0.3、修正 0.5。普通、多候选、多视角和流式调用均保留本步温度，0 也有效 | [实际调用参数](../../tests/test_api/test_plan_execution.py)、[各调用方式](../../tests/test_nodes/test_generate_sql_node.py)、[非法值](../../tests/test_workflow/test_plan_runtime.py) |
| 路由和输出上限 | [模型设置](../../app/api/settings.py)返回 `temperature_policy=caller_supplied`。更新接口拒绝额外的 `temperature` 和 `routing_strategy`。经设置构建的路由默认 `max_tokens=4096`，允许 1 至 32768 的整数。仅从 agent.yml 构建时未显式设置该上限 | test_token_policy、test_settings_structure、test_factory_settings |
| 上下文 | PromptBuilder 的简单、标准、复杂、修正四级估算预算分别为 5000、4000、6000、2000。上下文还受 Schema、规则、资料和最近 8 轮历史影响。估算值不保证吻合供应商分词或实际上下文窗口 | test_prompt_builder、test_hybrid_search_node |
| 模型容量、限流和重试 | 默认 `LLM_MAX_CONCURRENCY=4`、`LLM_RATE_LIMIT_RPM=60`、`LLM_MAX_RETRIES=1`（0 至 3）、`LLM_TIMEOUT_SECONDS=30`、`LLM_COOLDOWN_SECONDS=5`。对限流、超时、连接或服务端暂时故障重试和回退，配置错误不盲重试 | test_resilience、test_shared_rate_contract、test_budget_adapter |
| 请求容量与权限 | 默认 `MAX_CONCURRENT_QUERIES=8`、`QUERY_TIMEOUT_SECONDS=120`、`SESSION_TTL_SECONDS=3600`。agent.yml 默认模型调用 10 次、节点重试 3 次、反射修正 3 轮、只读、1000 行、30000 毫秒。工具缺少明确 allow 时拒绝。模型调用预算覆盖跨库、重试和回退 | test_runtime_limits、test_harness_settings、test_direct_sql |
| 响应与流式 | SSE 报告真实节点事件。模型适配器另处理普通响应与流式结束状态，截断、拒答和工具请求不得作为成功 SQL。取消、超时和错误后清理流与资源 | test_completion_finish、test_stream_evidence、test_sdk_boundary、test_response_boundary |
| Token 与审计 | `llm_calls` 与 `llm_usage` 按请求记录，后者含尝试、耗时、终止原因、已知输入输出量、缺失数及覆盖率。支持字典与 SDK 对象，缺失、布尔、负数等不伪造成有效消耗。`LLM_AUDIT_PATH` 默认空，开启后默认保留 1000 条，候选摘要须另启用。CostTracker 仅估算部分价格，未知价格可能显示零 | test_usage、test_usage_costs、test_router、test_usage_audit、test_candidate_audit |
| 向量提供商 | `RAG_EMBEDDING_PROVIDER` 支持 ollama（默认）、openai、bge 和 mock，本次指定 mock。检索向量与聊天模型分开配置，应用关闭时清理本地学习库和自有异步向量客户端 | test_storage_lifespan、test_learning_api、test_plan_execution |

[SQL 生成节点](../../app/nodes/generate_sql.py)与[生成器](../../app/core/sql_generator.py)会把温度逐次转交路由。模板只做基础数值检查，布尔值、字符串、负数、非有限值和超出浮点范围的整数在生成前被拒绝。具体提供商仍可能限制温度范围或不支持该参数。候选复核节点另用 0，查询接口没有统一温度覆盖项。

22 个已知前缀和 1 个自定义提供商都使用离线函数替代实际 SDK 传输，检查提交的模型名、地址、输出上限与禁用底层重试的参数。模型测试路径见 [tests/test_llm](../../tests/test_llm)。本地模拟和回环 SDK 可以核验适配、失败处理与统计协议。真实模型的生成正确率、结构化输出支持、流式 usage 完整度、回退可用性、延迟与费用需要对应部署单独验收。

## 五、可复测数据

### 基准

保留改动前对应模块的独立副本，和新实现按顺序在同一 Python 进程中运行。每种实现先预热一次，`gc.collect()` 后逐次调用 `perf_counter_ns()`。分位数用排序后第 `ceil(n × q)` 项。另一次垃圾回收后单次调用 `tracemalloc` 记录 Python 分配峰值。峰值不含所有数据库原生内存。合成单机结果随机器负载变化，未作生产容量承诺。

| 工作负载 | 实现 | 均值 ms | 中位 ms | P95 ms | P99 ms | 单次峰值字节 |
|---|---|---:|---:|---:|---:|---:|
| 同领域历史相似匹配，10000 条，50 次 | 原实现 | 309.117 | 310.893 | 375.092 | 397.982 | 7160641 |
| 同上 | 改后 | 55.600 | 55.331 | 67.490 | 67.569 | 9781 |
| 双表同名异型列校验，200 次 | 原实现 | 3.529 | 3.377 | 4.472 | 6.349 | 102987 |
| 同上 | 改后 | 1.990 | 1.877 | 2.896 | 3.422 | 53031 |

- 历史基准使用 `PlanHistoryStore(":memory:")`。依次插入 `paid orders in region {i}`，i 为 0 至 9999，计划 ID 为其十进制字符串，领域为 `default`。每次调用 `find_similar("paid orders in region north", "default", 5)`。前后均按 9999 至 9995 倒序返回，相似度均为 0.6。新实现用租户和领域索引，先匹配规范化文本，再逐行计算 Jaccard，按相似度和新近顺序保留前 K 项，每 500 项批量回表。历史读写移出事件循环。模糊匹配仍要扫描同租户、同领域候选。
- SQL 基准用 `supplied_schema` 构建下述 SQLite 方言的 Schema，重复 `await SQLValidator("sqlite").validate(query, schema=schema)`，每个版本复用自己的校验器实例。新实现复用诊断语法树，按别名、作用域和直接投影解析来源。原实现对 status 比较和 amount 求和共报两项类型错误，改后为零。类型报告与可执行性判断须分别核对。

```sql
CREATE TABLE orders(uid INT, status TEXT, amount DECIMAL(10,2));
CREATE TABLE users(id INT, status INT, amount TEXT);
SELECT SUM(o.amount) FROM orders o JOIN users u ON o.uid=u.id WHERE o.status='paid' AND u.status=1
```

### 请求分段观察

用 [test_plan_execution.py](../../tests/test_api/test_plan_execution.py) 的 `plan_env` 和 `test_stream_preserves_stage_times_and_reported_model_usage` 场景，问题为 `list every order id`，脚本固定返回 `SELECT id FROM orders ORDER BY id`。对同一测试服务连续发送 11 个默认计划 SSE 请求，每次新建会话，舍弃首个预热样本，对其余 10 次求中位数。结果均为 SQLite 测试表中的 5 行。

| parse | retrieve | generate | validate | execute | 测试客户端请求到响应完整读取 |
|---:|---:|---:|---:|---:|---:|
| 0.499 ms | 1.149 ms | 1.000 ms | 2.204 ms | 4.542 ms | 24.442 ms |

阶段数据来自每轮 completed 的 `duration_ms`。客户端还包括会话、轨迹、序列化和传输适配耗时，各列中位数无法相加得到总中位数。每次只有一次脚本模型调用，注入 12 个输入和 7 个输出 token，返回的 usage_coverage 为 1。该数字检验用量传递，不估计真实问题的分词量。

### SQL 语法、实际执行与业务结果

[acceptance_v3](../../tests/fixtures/acceptance_v3/README.md) 冻结了 30 个问题的手工预期结果、参考 SQL 和可执行的错误反例。数据覆盖同名分组、重复行、NULL、跨表关联、聚合、月份边界、退款、排序并列、CTE 及空结果。使用该目录的 schema.sql 构建 supplied_schema，对每条 gold_sql 和 counterexamples 中的 SQL 调用 SQLite 方言 SQLValidator，再用 [sql_self_check](../../app/evaluation/acceptance_sql.py) 在 base、edge、empty 三组真实 SQLite 测试库中运行。

| 样本 | 无语法错误 | 静态校验通过且类型有效 | 成功执行 | 结果与手工标签比对 |
|---|---:|---:|---:|---|
| 30 条参考 SQL | 30/30 | 30/30 | 90/90 | 90 次全部符合 |
| 30 条错误反例 | 30/30 | 30/30 | 90/90 | 30 条各自至少在一组数据中被识别出差异 |

内容比较要求输出列一致，要求顺序的样本还核对行序和顶层排序，其余样本保留重复行计数。该检查衡量静态诊断是否误报，以及样本能否识别结果差异。所有 SQL 均来自冻结数据，没有测量模型生成准确率。[test_sql_validator.py](../../tests/test_core/test_sql_validator.py) 固定参考 SQL 的静态和语义回归。使用错误反例的静态通过数只记录本次观察，避免将漏检当成未来必须保留的行为。

[查询证据测试](../../tests/test_api/test_query_evidence.py) 另覆盖子查询、RANK、LAG、实库和用户 DDL、仅说明、推断结构、缺列、需澄清和执行失败，分别通过 JSON、SSE 验证。分页用例使用订单金额降序和编号升序，前两笔同额。窗口排名查询每页两行，第二页必须得到编号 4 和 2、排名 3 和 4。

### 功能评估与回归

在独立源码副本设置 `PYTHONUTF8=1`、`LITELLM_LOCAL_MODEL_COST_MAP=True`、`LLM_MOCK_MODE=1`、`RAG_EMBEDDING_PROVIDER=mock`，将 `PYTHONPATH` 与临时轨迹、历史、索引目录指向副本。单进程执行，排除 `real_database` 标记。各组是当时版本的独立检查。测试集有重叠，后续增加了覆盖场景，复测例数可能上升。下表通过数不能相加。

| 检查 | 结果 | 能证明的范围 |
|---|---|---|
| `python -m scripts.evaluate_sql_validation --output wf-sql-report.json` | 18/18，数据集哈希前缀 `d94b860b` | 合成 SQL 与真实 SQLite 的校验决策 |
| `python -m scripts.evaluate_schema_linking --output wf-link-report.json` | 12/12，数据集哈希前缀 `549b4882` | 注入检索边界样本，检查表列与歧义处理 |
| 计划、选择、历史、查询合同 | 294 通过，62.74 秒 | 自动选择、历史与查询服务，含一条 SDK 类型提示 |
| 核心 SQL、校验节点、查询证据 | 840 通过，26.11 秒 | 类型、作用域、规则与证据。含方言静态样本 |
| 学习、反馈、审批和关闭 | 137 通过，12.96 秒 | 样本分组、词法比对、持久化、重开、应用和拒绝。修复前新增的首批 8 项回归全部失败 |
| 评分趋势、学习及接口 | 103 通过，11.63 秒 | 原先 3 个窗口与未评分样本回归均失败。此组含 90 项学习库、9 项学习 API 和 4 项接口测试，与其他组有交集 |
| 执行与反馈专项 | 274 通过，28.52 秒 | JSON/SSE、无模型检索和指标、EXPLAIN 双授权、反射轮数、Agent 反馈、超时和权限 |
| 模型与租户传输 | 281 通过，21.95 秒，2 条 SDK 类型提示 | SDK 回环、预算、回退、用量、令牌上限和端点检查 |
| 温度传递与生成 | 280 通过，27.40 秒，1 条 SDK 类型提示 | 普通、流式、多候选、反射修正、配置拒绝和无模型指标 |
| 冻结 SQL、分页与查询依据 | 149 通过，24.66 秒 | 补充参考查询、窗口排名与分页，复核静态检查、执行结果及极端温度值 |
| Ruff 与 strict mypy | Ruff 通过，mypy 96 个源码文件通过 | 范围见下，未覆盖仓库所有模块 |

在项目副本根目录可按如下分组复测。

```powershell
python -m pytest -q -m "not real_database" tests/test_workflow tests/test_api/test_plan_selection_api.py tests/test_api/test_plan_execution.py tests/test_api/test_query_contract.py
python -m pytest -q -m "not real_database" tests/test_core tests/test_nodes/test_validate_sql_node.py tests/test_learning/test_query_pair_store.py tests/test_api/test_query_evidence.py
python -m pytest -q -m "not real_database" tests/test_learning tests/test_agents/test_feedback.py tests/test_api/test_feedback_api.py tests/test_api/test_query_rules.py tests/e2e/test_learning_loop.py tests/test_api/test_storage_lifespan.py
python -m pytest -q -m "not real_database" tests/test_learning tests/test_api/test_learning_api.py tests/test_api/test_api_surface.py
python -m pytest -q -m "not real_database" tests/test_harness/test_direct_sql.py tests/test_harness/test_runner_evaluation.py tests/test_api/test_plan_execution.py tests/test_api/test_metric_query.py tests/test_api/test_query_rules.py tests/test_api/test_runtime_limits.py tests/test_agents/test_feedback.py tests/test_agents/test_guarded_execution.py tests/test_nodes/test_execute_sql_explain.py tests/test_nodes/test_explain_plan.py tests/test_nodes/test_execute_sql_node.py tests/test_api/test_harness_settings.py tests/test_workflow/test_plan_runtime.py
python -m pytest -q -m "not real_database" tests/test_llm/test_router.py tests/test_llm/test_factory_settings.py tests/test_llm/test_sdk_boundary.py tests/test_llm/test_budget_adapter.py tests/test_security/test_tenant_model_endpoints.py tests/test_llm/test_usage_costs.py tests/test_llm/test_token_policy.py tests/test_llm/test_resilience.py tests/test_llm/test_stream_evidence.py
python -m pytest -q -m "not real_database" tests/test_core/test_sql_generator.py tests/test_core/test_self_heal.py tests/test_nodes/test_generate_sql_node.py tests/test_workflow/test_plan_runtime.py tests/test_api/test_plan_execution.py tests/test_llm/test_stream_evidence.py tests/test_llm/test_completion_finish.py tests/test_llm/test_budget_adapter.py tests/test_api/test_metric_query.py
python -m pytest -q -m "not real_database" tests/test_api/test_plan_execution.py tests/test_core/test_sql_validator.py tests/test_api/test_query_evidence.py tests/test_workflow/test_plan_runtime.py
python -m ruff check app/workflow app/harness app/nodes app/agents app/core app/llm app/learning app/models/workflow.py app/api/workflows.py app/api/feedback.py app/api/learning.py tests/test_harness/test_direct_sql.py tests/test_agents/test_guarded_execution.py tests/test_api/test_plan_execution.py tests/test_workflow/test_plan_runtime.py tests/test_nodes/test_respond.py tests/test_llm/test_router.py tests/test_learning/test_pattern_analyzer.py tests/e2e/test_learning_loop.py tests/test_api/test_query_rules.py tests/test_workflow/test_history_limits.py tests/test_core/test_sql_validator.py tests/test_learning/test_query_pair_store.py tests/test_api/test_metric_query.py tests/test_nodes/test_generate_sql_node.py
python -m mypy app/workflow app/harness app/nodes app/agents app/core app/llm app/learning app/models/workflow.py app/api/workflows.py app/api/feedback.py app/api/learning.py
```

## 六、仍需的验收条件

- 准备目标模型和授权测试端点后，按提供商、模型、实际数据库方言、领域和问题类型分别比较 SQL 可解析率、校验通过率、执行成功率、结果与独立预期值一致率、澄清率、Token 覆盖率及端到端 P95。空结果和错误结果需分开审查。此轮不能给出外部模型准确率。
- 生产索引需使用部署时实际的向量提供商和版本，单独验证术语、跨表、时间范围和领域歧义的命中质量。外部数据库驱动、共享协调和多租户并发需查阅相应独立验收记录。
- 学习候选由 SQL 编辑差异启发式提取，有效改动仍可能不符合业务。需要人工决定是否批准，保留样本、拒绝和复审机制。上线前确认工作流配置的实际来源和额度，保留只读账号、超时和回滚方案。
