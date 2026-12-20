# QueryHarness 项目结构、配置与状态清单

本清单对应审查任务第 3.1、3.2 节，记录 2026-12-20 工作树的实际入口和验证范围。优化前的数据见[基线审查](full-project-audit.md)，本轮运行证据见[总验收](full-project-acceptance.md)和[逐项结果](full-project-results.md)。静态扫描只读取工作区源码、公开样例和依赖元数据，不加载应用、不打开实际环境文件、业务数据库、用户索引或凭据。下文的存储路径取自代码声明。

## 从功能查入口

| 要查的内容 | 清单及范围 | 如何核对 |
|---|---|---|
| 页面、导航、按钮、表单和管理功能 | [控件与操作](results/full-project/ui-controls.md)和[逐项记录](results/full-project/ui-controls.csv)。3 个构建入口展开为 342 个操作或字段 | 先查页面、角色和输入限制，再按关联编号查请求及回执。多视口行为见[前端验收](full-project-frontend.md) |
| 双向契约与覆盖缺口 | [前后端映射](full-project-interface-matrix.md)。77 处请求构造、81 个变体，对应 76 个后端操作 | 20 个无直接页面调用的操作按原因逐项核对。无页面调用本身不等于未实现 |
| HTTP、SSE、MCP、角色和管理接口 | [后端接口清单](full-project-api.md)。85 个 OpenAPI 路径、96 个操作，含 1 个 SSE 操作。页面与独立传输另列 | 逐条查看调用参数、响应、权限和对应 pytest 节点。基线为 84 个路径、95 个操作 |
| 数据库、领域与检索 | [数据库专项](full-project-database.md)。11 种方言、8 个连接器 | 2 种本地库、5 种临时服务已实测，Snowflake 缺专用环境，另 3 种未接入 |
| 流程、模型和智能体 | [工作流与模型](full-project-workflows.md)。8 个计划、13 个节点、6 个注册工作 Agent，另列协调类、子 Agent 与模型工厂 | 执行前置条件、失败语义、学习审批、性能样本和真实模型边界按对应条目查阅 |
| 分层、导入和未调用候选 | [242 个 Python 模块](full-project-inventory-modules.csv) | 文件、首个公开符号、入出边、最长函数、循环组和直接测试引用可按列筛选 |
| 配置、管理项与运行控制 | [474 条配置记录](full-project-inventory-config.csv)及[29 个脚本的 146 个参数](full-project-inventory-cli.csv) | 前者列声明、使用者、状态与证据，后者按脚本及解析函数定位。独立参数不代表管理页有同名控件 |
| 开发标记和异常处理 | [330 处关键词](full-project-inventory-markers.csv)及[572 处异常处理和静态豁免](full-project-inventory-exceptions.csv) | 同一行可能分别命中注释、类型豁免、异常处理，两个总数不可相加 |
| 持久化、恢复和降级 | 本文末尾按数据来源、读写入口、重启行为和验证方式列出 | 结合[单进程恢复](runtime-recovery.md)和[共享部署](immutable-workers.md)核对各自的状态范围 |

“已实现并通过验证”限于列出的测试路径。“已实现但缺少验证”表示入口存在，仍缺独立行为证据。“部分实现”表示部分调用链、字段或使用情形有效。“尚未实现”表示没有发现对应生效路径。“已废弃”指保留兼容读取、当前写入口已停用的设置。标为“依赖外部环境，暂时无法验证”的项目需指定真实环境。配置项计数按类别和键去重，同名选项在环境、对象、设置 API 和连接器可能各占一行，不能作为产品功能数。

## 模块分工与执行边界

[程序入口](../../main.py)启动 FastAPI。[应用工厂](../../app/api/__init__.py)在 lifespan 初始化和释放资源。[固定查询](../../app/workflow/query_service.py)由经过校验的 YAML、[运行器](../../app/harness/runner.py)、节点及受限执行器完成。模型输出不决定下一步节点或访问权限。

| 路径及 Python 文件数 | 主要职责与实际入口 | 状态和核验范围 |
|---|---|---|
| `app/` 根目录 4 | `bootstrap.py` 组装 Agent、MCP、检索组件。`background.py` 管理后台任务。`recovery.py` 供离线恢复脚本调用，另含包初始化 | 已实现并通过验证。`test_bootstrap_lifecycle.py`、`test_storage_lifespan.py`、`test_state_recovery.py` |
| `api` 17、`auth` 7、`security` 3 | 路由、JWT 账户、角色与租户投影、头像、只读策略和配置保护。入口为 `create_app`、`require_operator`、`sql_policy.py` | 已实现并通过验证。按[接口清单](full-project-api.md)的成功与拒绝路径分别看待 |
| `workflow` 10、`harness` 21、`nodes` 18 | `query_service` 编排请求，`plan_loader`、`runner` 控制依赖和权限，`nodes` 处理输入、执行、更新上下文 | 已实现并通过验证。各模板准入限制和扩展模板的例外见[工作流](full-project-workflows.md) |
| `core` 14、`models` 13 | 解析、SQR、提示构造、模式与业务规则校验、数据记录。`prompt_builder.py`、`models/workflow.py` | 已实现并通过验证。`test_schema_validation_scope.py`、`test_workflow_trace.py`。遗留模型单列 |
| `db` 18、`cache` 2 | 目标解析、驱动、连接租约、事务保护和内省。`QueryPairCache` 是可选库组件 | 部分实现。[数据库专项](full-project-database.md)按驱动记录实测，不能由枚举或缓存类推断主请求已经使用 |
| `knowledge` 22、`rag` 4 | 领域、指标、Schema 关联，向量和全文检索。入口含 `DomainManager`、`MetricCatalog`、`_RAGEngine` | 已实现并通过验证。临时索引、租户和降级边界见[数据库专项](full-project-database.md)，未使用真实付费嵌入 |
| `agents` 13、`subagent` 6 | 内部组件与有明确授权的实例分离。`bootstrap.py` 负责注册，`scoped_query` 限定目标和能力 | 部分实现。`test_subagent_workflow.py` 验证受限工作流。示例实例的别名不构成连接授权 |
| `llm` 11、`audit` 3 | `factory` 准备路由、`router` 调用提供商、`query_audit` 记录用量和候选摘要 | 部分实现。离线调用、预算和审计已验。外部可达性、模型质量及账单待实测 |
| `mcp` 15 | `local_catalog` 绑定本地能力，`fastmcp_client` 消费工具，`fastmcp_server` 是独立工厂 | 部分实现。`test_mcp_catalog.py`、`test_fastmcp_server.py`。目录开关不启动外部服务 |
| `config` 2、`storage` 4、`learning` 5 | 环境配置、MySQL、反馈分析和规则存储。`config_loader` 在 Harness，`settings` 路由在 API | 部分实现。设置及旧表的差异见下文，反馈到审批的完整测试见[学习验收](full-project-workflows.md) |
| `evaluation` 30 | 验收集、预测、计划、约束与产物。`scripts/` 按评估任务调用 | 已实现并通过验证。`test_artifact_inventory.py`、`test_plan_comparison.py` 覆盖离线边界。外部模型样本未实测 |
| `frontend_design/` | HTML 入口、`workspace/` 中的 JSX、样式和共享请求逻辑，通过 `scripts/build-frontend.cjs` 构建 | 按[控件](results/full-project/ui-controls.md)与[接口映射](full-project-interface-matrix.md)逐项核验。`workspace.html` 从基线 5,538 行到本次快照 1,723 行，部分逻辑已拆入组件 |
| `scripts/`、`tests/`、`typings/`、`.github/workflows/`、`docs/` | 当前源码快照含 37 个脚本文件、306 个测试及夹具文件，含 273 个 Python 文件、5 个类型补充文件。构建、数据夹具、评估与恢复脚本，分模块、端到端和实库测试，类型补充、CI 和运维说明 | [参数索引](full-project-inventory-cli.csv)、[常规检查](../../.github/workflows/checks.yml)、[实库检查](../../.github/workflows/real-databases.yml)、[实施记录](full-project-progress.md)。未将生成目录或历史文档计为生产入口 |

### 角色与管理范围

| 身份或作用域 | 入口、允许范围与拒绝规则 | 状态与核验 |
|---|---|---|
| 未登录 | 首页、登录、注册及公开健康信息。受保护的 API 依赖当前身份，注册仍受服务端开关和令牌限制 | 已实现并通过验证。[接口和授权测试](full-project-api.md) |
| 普通账户 `account` | [身份接口](../../app/api/auth.py)提供本人资料等操作。未入管理员名单或租户未启用不获得工作台操作权限 | 已实现并通过验证。[工作区测试](../../tests/test_api/test_workspace_access.py) |
| 系统管理员 `system` | 默认租户且用户在 `ADMIN_USER_IDS`。依[路由](../../app/auth/access.py)管理连接、领域、模型、RAG、学习和 MCP。只读 SQL 限制仍然有效 | 已实现并通过验证。[授权清单](full-project-api.md)和[工作流测试](full-project-workflows.md) |
| 租户管理员 `tenant` | 已启用的其他租户与 `TENANT_ADMIN_USER_IDS` 匹配，仅开放 `_TENANT_ROUTES` 指定的方法和路径。查询目标、领域、模型和会话按租户隔离 | 已实现并通过验证。[工作区测试](../../tests/test_api/test_workspace_access.py)。共享模式还须校验已封存租户快照 |
| 共享发布、子 Agent 与 MCP | [共享模式](../../app/harness/worker_bootstrap.py)收紧在线写入，受限操作可返回 409。子 Agent 另核验用户、领域、能力、数据库。受信本地指标工具需独立授权 | 已实现并通过验证。它们是运行条件，不增加账户角色。`test_worker_release.py`、`test_subagent_workflow.py`、`test_metric_stdio.py` |

## 导入依赖、复用与维护成本

对 `app/` 的 242 个 Python 文件解析 AST，共 52,766 行、1,981 个函数或方法。统计含空行、注释和嵌套函数。用相对导入所属包解析 `from`，对存在的包和具体子模块分别记录边，按来源和目标去重，忽略自引用。`TYPE_CHECKING` 保护下有 15 条边，单列处理。文件顶层直接导入共 611 条，未发现多模块强连通组。加入条件分支、函数内等导入后共有 873 条边，Tarjan 扫描得到以下 5 组。完整成员在[模块表](full-project-inventory-modules.csv)的“强连通组”列。反射、字符串加载、隐式包初始化、容器注册、回调和实际分支执行顺序不在图内。

| 组及规模 | 可复查的路径 | 影响与适合的拆分位置 |
|---|---|---|
| C1，32 个模块 | `api.query ↔ workflow.query_service`，`api.settings ↔ llm.factory`，`harness.direct_sql ↔ nodes.execute_sql` | API 工具和运行服务互相引用，初始化顺序与测试替换容易互相影响。可把会话追加、设置读取和直接执行的参数契约移到无路由依赖的服务中 |
| C2，3 个 | `db.connections`、`db.runtime`、`db.schema_extractor` | 连接租约与快照失效互相依赖。优先保留替换、关闭和失效顺序，抽取窄的失效通知接口 |
| C3，3 个 | `llm.budget`、`llm.protocols`、`llm.router` | 预算封装依赖调用类型。可把通用结果对象和协议集中放在不引用具体提供商的模块中 |
| C4，2 个 | `storage.domain_catalog ↔ storage.mysql_store` | 事务边界与仓储方法相互依赖。可隔离校验与 SQL 行映射，保留租户键和回滚测试 |
| C5，2 个 | `evaluation.embedding_rankings ↔ evaluation.embedding_runtime` | 只涉及离线评估工具。可把输入模型和纯排名函数从执行过程抽出 |

这些组反映潜在重入与耦合，当前的启动和路由回归没有据此显示循环导入异常。以后移动局部导入时，应复跑启动、会话与模型隔离测试。仅把导入搬至函数体不能解除职责依赖。

### 大文件、全局状态和冗余

- 22 个文件超过 500 行，4 个超过 1,000 行。`storage/mysql_store.py` 1,231 行，`llm/router.py` 1,090 行，`api/query.py` 1,051 行，`core/prompt_builder.py` 1,047 行。优先按存储实体、模型重试与流式处理、会话与传输、提示各段拆分，先固定公开契约及失败测试。
- 29 个函数超过 100 行。超过 200 行的为 `workflow.query_service._run_query` 399 行、`TimeParser._resolve` 230 行、`immutable_worker_lifespan` 215 行、`WorkflowRunner._run` 203 行。查询编排与关停清理须保留准入、预算、取消、释放和事件顺序，不能只按行数拆开。
- 应用内引用最多的三个模块为 `auth.tenant` 37、`config.settings` 29、`models.schema` 28。依赖目标最多的是 `workflow.query_service` 38、`api.__init__` 32、`bootstrap` 30。租户身份依赖请求上下文，连接工厂、设置、模型路由、MCP 注册表、检索引擎、学习和轨迹另有进程状态。会话、租户和 lifespan 测试分别约束跨请求污染、重建及关闭。
- 按函数体 AST 去掉行列信息，对超过 8 行且超过 2 条顶层语句的函数找完全相同实现。发现一对 `_parse_json_list`，位于 [document_store.py](../../app/knowledge/retrieval/document_store.py) 和 [metric_rag.py](../../app/knowledge/retrieval/metric_rag.py)。可先补空值、非法 JSON、旧格式测试，再合并为内部解析函数。该方法不能识别所有语义重复。
- 18 个非包模块没有直接的应用或主程序入边。10 个供离线评估脚本使用，`recovery.py` 供恢复脚本使用，`fastmcp_server.py` 提供独立工厂，`nodes/_template.py` 为扩展示例。`core/self_heal.py`、`knowledge/glossary.py`、`knowledge/metricflow_layer.py` 有独立测试或外部注入用途。当前主流程分别使用反射、领域对象、指标目录。`core/performance.py` 和 `models/conversation.py` 没有发现直接使用者，应先确认外部导入和弃用周期。未因为没有直接入边而删除代码。
- `scripts/create_api_files.py`、`scripts/gen_api.py` 保留旧式生成逻辑，需按历史工具对待。它们不能用作今天的授权、路由、持久化或错误响应规范。独立 Agent 协作、`AgenticConfig`、`AdvancedSQLiteSession`、查询缓存、兼容语义层都有单独用途，当前没有证据支持再给固定查询叠加一套执行或会话管理层。

## 标记与生产例外

检索 `app`、`frontend_design`、`scripts`、`tests` 以及 `main.py`、`create_multitable_db.py` 的 Python、前端源码、样例配置、脚本和夹具文本。英文按大小写不敏感的完整单词匹配，中文按字面短语匹配。不扫描已构建文件、依赖目录、历史报告及用户数据。标识符内部如 `mock_mode` 不按独立词计数。每次出现单独落在[逐行清单](full-project-inventory-markers.csv)。优化前快照为 348 条，受文件增删与后缀口径影响，不将数量变化作为修复率。

| 标记 | 应用 | 前端 | 脚本 | 测试 | 实际用途及未完成项 |
|---|---:|---:|---:|---:|---|
| `TODO` | 7 | 0 | 0 | 0 | 6 处为节点扩展模板，另 1 处为检索词。模板没有注册为生产节点 |
| `NotImplementedError` | 10 | 0 | 0 | 3 | 连接和内省各 1 处未支持分支。4 个 Schema API 映射、1 个目标枚举降级、1 个子 Agent 能力门禁、1 个对应路由映射、1 处说明。测试核验拒绝和异常处理 |
| `pass` | 54 | 10 | 29 | 17 | Python AST 中实际语句为应用 32、脚本 2、测试 7。其余有测试通过标记、说明文字与前端校验 |
| `mock` | 42 | 6 | 17 | 70 | 含离线生成、模拟向量、可用性提示、评估开关和测试替身。模拟模型无法证明真实提供商可用 |
| `placeholder` | 3 | 37 | 2 | 0 | 规则模板替换、用户警告、表单提示、样式和脚本断言。需警惕把输入提示误认为实际值 |
| `stub` | 3 | 0 | 0 | 9 | 生产为旧实现说明和拒绝伪成功的注释。测试用于依赖替身 |
| `dummy` | 2 | 1 | 0 | 0 | 模拟适配和前端设计示例，均不能作为真实凭据或运行结果 |
| 未完成 | 0 | 8 | 0 | 0 | 出错或请求中断时的提示，保留给用户判断实际状态 |
| `FIXME`、`HACK`、`XXX`、`hardcoded`、临时实现、待实现、示例数据 | 0 | 0 | 0 | 0 | 本口径无匹配。仍需靠路径检查发现常量、错误降级和缺失业务逻辑 |

[异常与豁免索引](full-project-inventory-exceptions.csv)覆盖 `app/` 和 `main.py` 的 515 个 `except`、34 个 `suppress`、12 个 `type: ignore` 和 11 个 `noqa`。其中 242 个处理器显式捕获单个 `Exception` 或 `BaseException`，未见裸 `except`。按所属符号记录抛出、返回、循环、日志、清理等可见动作。同一作用域可同时包含多条条件路径，动作标签不证明每个异常分支都已执行。

32 个应用 `pass` 已按位置逐条定性，过滤[关键词表](full-project-inventory-markers.csv)的“Python pass 语句”为“是”即可查看。复核优先级较高的有旧反馈时间戳不可解析时跳过时间检查、可选学习或统计写入失败后继续运行、索引探测和释放失败。保留原始请求结果的同时，需依各入口的警告和持久化标志判断是否需要重试。可选 SDK 未安装时的赋空、驱动类型缺失和扩展签名预留的豁免另列，不能和静默丢失业务记录混为一类。

## 配置、依赖与名称兼容

[配置明细](full-project-inventory-config.csv)保留字段名称、类型或公开默认值、声明文件、实际入口、状态和验证方式。环境字段取自 [Settings](../../app/config/settings.py) 的静态注解。YAML 取自 [agent.yml](../../app/config/agent.yml)、仓库中的领域与子 Agent 示例及 [8 个计划](../../app/workflow/plans/)，按点路径展开，结构相同的列表用 `[]` 折叠。没有输出实际部署值、令牌、请求头、密钥或加密内容。

| 来源 | 明细行数 | 使用边界 |
|---|---:|---|
| 环境声明、独立读取和脚本环境 | 68 | 61 个 Settings 字段、4 个独立读取、2 种动态环境名和 1 个脚本离线开关 |
| Agent 和工作流 | 131 | 102 个 Agent YAML 叶字段、1 个加载器可选扩展和 28 个不同计划叶路径 |
| 设置 API | 71 | 默认结构和历史存储 60 个字段、可写模型 10 个字段及 1 个存储兼容字段 |
| 领域、实例、指标、共享发布 | 102 | 25 个领域、12 个旧布局、24 个子 Agent、9 个封存实例、16 个指标、9 个发布包、7 个按租户连接字段 |
| 数据库 | 46 | 连接请求和内部别名、8 个连接器参数以及 3 个未接入的方言 |
| MCP | 23 | 注册表 11、传输 8、独立工厂 4 |
| 代码层选项 | 33 | 路由 9、提供商 7、Agentic 节点 12、采集 5。单独的运维选项见[脚本参数](full-project-inventory-cli.csv) |

### 直接影响部署的差异

1. 公开环境样例对照只提取键名。61 个字段中，`AGENT_CONFIG_PATH`、`CANDIDATE_REVIEW_ENABLED`、`MAX_RESULT_ROWS`、`READ_ONLY`、`SHARED_WORKER_NAMESPACE`、`SHARED_WORKER_RELEASE`、`STATEMENT_TIMEOUT_MS` 在核对时没有同名样例。`APP_ENV`、`APP_DEBUG`、`DATABASE_URL`、`MCP_SERVER_HOST`、`MCP_SERVER_PORT` 有声明，未发现通过这些字段驱动当前应用的入口。单独 FastMCP 工厂读取自身参数。`READ_ONLY` 不能关闭请求执行层的只读保护。
2. [ConfigLoader](../../app/harness/config_loader.py)解析节点、权限、工作流、记忆与全局上下文等结构。`agent.agents` 和 `agent.subagents` 的 20 个叶字段没有对应解析路径。实际注册和启用要核对启动代码及实例配置。节点中的模型、技能、流式等声明也不能逐一等同于公开查询的覆盖参数。
3. 默认请求采用固定计划，实验性候选审查需显式启用并满足条件。`on_fail` 和 `on_exhausted` 的加载不代表支持任意跳转或强制输出。当前模板的预算耗尽和反射重试以[运行器](../../app/harness/runner.py)的分支为准。
4. [设置路由](../../app/api/settings.py)可写模型及提供商字段、RAG 两项融合权重。Harness 和数据库的历史设置允许读取，写入会被拒绝。写入旧的 `routing_strategy` 或统一 `temperature` 会被拒绝。SQL 生成按 [工作流步骤](full-project-workflows.md)的有限非负温度执行，默认值为 0.3。部分旧检索字段也没有当前写入口。LLM 密钥仅在允许的写模型提供，读取按公开状态返回。持久化成功、仅内存和结果未确认须分别处理。
5. [领域加载器](../../app/knowledge/domain_manager.py)扫描顶层 `*.yml`，旧 `default/*.yaml` 分文件样例没有自动导入路径。子 Agent 的 `alias` 和 `connection_ref` 不能替代 `context.databases[].db_id`。样例必须有已连接的合法绑定且显式启用后才能走受限工作流。
6. 连接表单提交顶层 `alias`、`db_type` 与 `config`。服务端生成 `db_id`。共享连接包和按租户预配置连接有独立结构，仅支持 MySQL 和 PostgreSQL，需逐项检查租户绑定。连接器支持范围不能直接移植到共享预置连接。

### 依赖与文档核对

- [Python 声明](../../pyproject.toml)为 `queryharness 0.1.0`、Python 3.12 及以上。[Node 声明](../../package.json)要求 22 及以上。`package-lock.json` 根节点与 9 项开发依赖声明一致。浏览器构建和运行验收见[总验收](full-project-acceptance.md)。
- 在 `.stage62/.venv` 用 Python 隔离模式读取 `importlib.metadata`，通过 `packaging.requirements.Requirement` 对照平台标记和版本区间。[直接约束](../../constraints.txt)覆盖当前 27 个运行声明和 7 个开发工具，34 项均满足。139 个已安装发行版中，222 条当前平台启用、未额外选取 extras 的依赖关系没有缺失或版本冲突。该解释器没有 `pip` 模块，`python -m pip check` 未能执行，以上统计来自安装元数据。可选 Snowflake 驱动缺失。未从当前环境推断其他平台、全量传递锁定或真实连接结果。
- [历史依赖快照](dependency-lock.md)的阶段数字需要结合当期锁定文件理解。旧资料中只列 4 种完整数据库或把完整模板列为默认请求的描述，与[本轮驱动实测](full-project-database.md)和[计划入口](full-project-workflows.md)有出入。支持范围应按真实能力逐项判断。
- 包名、工作台构建包和 API 使用 QueryHarness 名称。`create_nl2sql_server`、浏览器的 `nl2sql_token` 与 `nl2sql_user`、`DE_TRACE_DIR`、`DE_PLAN_HISTORY`、`DE_LEARNED_RULES`、实库脚本的 `DE_REAL_DB_TESTS` 是仍有读写或外部调用的兼容入口。重命名须同步迁移脚本、存储和客户端。历史目录路径或 NL2SQL 算法用语本身不构成产品改名故障。

## 持久化与恢复边界

表中列出可写状态、只读配置来源及易被误认为持久化的内存状态。SQL 表名来自建表语句和实际调用。路径均为默认声明或配置项，未据此探查本机业务文件。“已实现并通过验证”按验证列覆盖的功能判断。需要真实 MySQL、共享进程或外部服务的路径，以[总验收](full-project-acceptance.md)的执行环境为限。

### 账户、配置和业务数据

| 业务数据 | 读写入口与介质 | 状态、重启和失败语义 | 验证方式 |
|---|---|---|---|
| 身份与资料 | [账户 API](../../app/api/auth.py) → [身份库](../../app/auth/database.py)的 MySQL `users` | 已实现并通过验证。身份库与业务库连接分开，注册、登录、本人资料和会话有效性依赖身份库 | [账户边界](../../tests/test_security/test_account_boundaries.py)、[临时身份库](../../tests/real_db/test_tenant_auth_mysql.py) |
| 头像 | [图像校验](../../app/auth/avatars.py)和 [API](../../app/api/auth.py)，受限文件写到 `data/avatars`，资料保存访问路径 | 已实现并通过验证。数据库和文件需要配套恢复。资料更新失败有新文件清理分支，旧文件生命周期需另行管理 | [账户边界测试](../../tests/test_security/test_account_boundaries.py) |
| 模型与 RAG 权重 | [设置 API](../../app/api/settings.py) → [业务存储](../../app/storage/mysql_store.py)的 `user_settings` | 已实现并通过验证。系统可明确返回 `memory_only`，存储结果未确认时返回 503 并保持原运行配置。租户模型遵从独立的持久化和端点校验 | [LLM 保存](../../tests/test_api/test_llm_persistence.py)、[设置恢复](../../tests/real_db/test_settings_recovery.py)、[检索设置](full-project-database.md) |
| 旧密钥与数据源表 | [业务存储](../../app/storage/mysql_store.py)的 `api_keys`、`datasource_connections` | 部分实现。存在仓储方法，未发现主应用调用 `save_api_key` 或 `save_connection`。实际模型配置走设置记录，网页登记的连接句柄随进程释放 | 核对 [settings](../../app/api/settings.py) 与 [schema](../../app/api/schema.py) 中保存和创建连接的分支 |
| 默认工作区领域、术语和规则 | [领域 API](../../app/api/domains.py) → `app/config/domains/*.yml`、内存快照，另同步可选 MySQL | 已实现并通过验证。先提交 YAML，区分 `yaml` 与 `yaml+mysql`。同步故障不会抹掉已提交的文件 | [一致性测试](../../tests/test_api/test_domain_consistency.py) |
| 租户领域、术语和规则 | [租户 API](../../app/api/tenant_domains.py)和[目录存储](../../app/storage/domain_catalog.py) → `domains`、`glossary_terms`、`domain_rules` | 已实现并通过验证。按租户限定，不能把默认领域文件作为其他租户的可写替代 | [租户实库测试](../../tests/real_db/test_tenant_domain_management.py) |
| 连接与 Schema | [连接 API](../../app/api/schema.py) → `ConnectionFactory`、`SchemaExtractor`，按部署也可读取[租户预配置](../../app/db/tenant_profiles.py) | 已实现并通过验证。连接和元数据缓存是进程状态。SQLite 和 DuckDB 可指向文件或内存，远程数据由目标库维护。工作台重启须重新绑定，内省快照要重建 | [数据库结果和限制](full-project-database.md) |
| MCP 服务启停 | [MCP API](../../app/api/mcp_api.py)写 `data/mcp_stopped_servers.json`，注册表保存进程内元数据 | 已实现并通过验证。停止清单原子替换失败保留原配置，损坏或无法读取返回 503。只有目录启停状态被保存 | [目录回归](../../tests/test_api/test_mcp_catalog.py) |
| 预置工作流、Agent 和指标 | [配置加载器](../../app/harness/config_loader.py)、[计划](../../app/harness/plan_loader.py)、[实例](../../app/subagent/manager.py)、[指标](../../app/knowledge/metric_catalog.py) | 部分实现。文件由部署者提供，注册实例、当前使用量及激活状态不等于配置文件更新。已封存配置变更需走重新发布 | [工作流配置](full-project-workflows.md)、[发布包验证](../../tests/test_harness/test_worker_release.py) |

### 查询、会话、学习与审计

| 业务数据 | 读写入口与介质 | 状态、重启和失败语义 | 验证方式 |
|---|---|---|---|
| 查询历史 | [查询服务](../../app/workflow/query_service.py) → 可选业务 MySQL `query_history` | 已实现并通过验证。写失败保留查询结果并报告警告，不能由浏览器历史反推服务器已保存 | [存储生命周期](../../tests/test_api/test_storage_lifespan.py)、[租户边界](../../tests/test_storage/test_mysql_tenant_scope.py) |
| 默认单进程工作台会话及版本 | [会话路由](../../app/api/query.py)、[按会话串行化](../../app/harness/session_keys.py) | 已实现并通过验证。受容量、轮次、版本和 TTL 限制。进程退出后失效，MySQL 查询历史不会自动恢复会话 | [会话与流测试](../../tests/test_api/test_session_stream_boundaries.py) |
| 独立节点会话 | [AdvancedSQLiteSession](../../app/harness/session.py)的 SQLite `sessions` 和 `turns` | 已实现并通过验证。独立组件按路径和节点配置，未发现工作台默认使用它恢复会话 | [节点会话测试](../../tests/test_harness/test_session.py) |
| 共享会话、容量与频率 | [共享会话](../../app/storage/shared_sessions.py)的 `worker_session_config`、`worker_sessions`，[协调器](../../app/harness/mysql_coordination.py)的 `worker_coordination_config`，[频率控制](../../app/harness/mysql_rate_limit.py)的 `worker_rate_config`、`worker_rate_attempts` | 已实现并通过验证。限定共享部署，依赖一致的命名空间和配置。共享存储故障不能默认为本机已接管 | [共享会话](../../tests/real_db/test_shared_sessions.py)、[协调](../../tests/real_db/test_mysql_coordination.py)、[频率](../../tests/real_db/test_mysql_rate_limit.py) |
| 共享发布资料 | [封存包](../../app/harness/worker_release.py)写文件摘要、加密连接与目录绑定，[启动校验](../../app/harness/worker_bootstrap.py)使用 `worker_release_config` | 已实现并通过验证。成员、身份、版本、路径和摘要需匹配。在线变更受限 | [不可变部署](immutable-workers.md)、[发布测试](../../tests/test_harness/test_worker_release.py) |
| 计划选择历史 | [选择入口](../../app/workflow/plan_selection.py)和[存储](../../app/workflow/history_store.py) → `DE_PLAN_HISTORY` 或 `data/plan_history.db` 的 `plan_history` | 已实现并通过验证。仅供适用的计划选择逻辑参考，查询记录写入失败不改变执行路由 | [历史上限](../../tests/test_workflow/test_history_limits.py)、[选择测试](../../tests/test_workflow/test_plan_selection.py) |
| 执行追踪 | [WorkflowTrace](../../app/models/workflow.py)写 `DE_TRACE_DIR` 或按日分目录的 `data/traces` JSONL。[轨迹 API](../../app/api/workflows.py)另保留最近 100 条内存记录 | 已实现并通过验证。磁盘写失败不阻断查询，API 按租户过滤当前内存列表，不能据此查全历史 JSONL | [追踪文件](../../tests/test_models/test_workflow_trace.py)、[租户过滤](../../tests/test_storage/test_workflow_trace_tenant_scope.py) |
| LLM 用量与候选摘要 | [审计记录](../../app/workflow/query_audit.py) → [审计库](../../app/audit/store.py)的 SQLite `llm_usage_audit` | 已实现并通过验证。`LLM_AUDIT_PATH` 为空则关闭，记录上限及候选摘要另配置。失败另行标记，离线结果无真实账单意义 | [用量审计](../../tests/test_llm/test_usage_audit.py) |
| 反馈记录 | [反馈 API](../../app/api/feedback.py)和[反馈 Agent](../../app/agents/feedback.py) → 进程记录、可选 MySQL `feedback` | 已实现并通过验证。业务存储与学习采集为独立步骤，收到评分不代表审批候选已生成 | [反馈接口](../../tests/test_api/test_feedback_api.py)、[反馈实库](../../tests/real_db/test_feedback_storage.py) |
| 学习样本 | [收集器](../../app/learning/feedback_collector.py) → `data/learning.db` 的 `feedback_records` | 已实现并通过验证。系统工作区采集原问题、领域和 SQL 编辑。候选按读取时分析产生，其他租户不写入本地队列 | [反馈收集](../../tests/test_learning/test_feedback_collector.py)、[学习链路](full-project-workflows.md) |
| 规则审批 | [审批路由](../../app/api/learning.py) → [规则库](../../app/learning/rule_registry.py)的 `learned_rules`，使用 `DE_LEARNED_RULES` 或 `data/learned_rules.db`。另可同步 MySQL `learning_rule_candidates` | 已实现并通过验证。本地持久化确认后发布，失败不覆盖原决策。已审批的匹配规则用于建议和校验 | [重开、重新分析和应用测试](../../tests/test_api/test_query_rules.py) |
| 自然语言和 SQL 样本对 | [独立样本库](../../app/learning/query_pair_store.py) → `data/query_pairs.db` 的 `query_pairs`，另有 MySQL `learning_query_pairs` | 部分实现。独立库有写读能力。`/learning/query-pairs` 优先读最多 200 条内存记录，空时尝试 MySQL。没有发现主路径逐条写这两种样本库的证据 | [样本库测试](../../tests/test_learning/test_query_pair_store.py)，对照 [record_query 和读取入口](../../app/api/learning.py) |
| 系统学习面板计数 | [统计接口](../../app/api/learning.py)按当前反馈和规则重算，查询总量为零时尝试读取 MySQL | 已实现并通过验证。分析成功时仅用有查询记录的 MySQL 快照补充查询数、反馈数和平均分，保留最新的候选数、待审数及批准数。平均分按数值返回 | [冷启动统计回归](../../tests/test_api/test_learning_api.py)和[学习专项](full-project-workflows.md) |
| 按日反馈评分 | [趋势接口](../../app/api/learning.py)调用 [daily_ratings](../../app/learning/feedback_collector.py)，从 SQLite `feedback_records` 按本机日历汇总 1 至 5 分 | 已实现并通过验证。默认含今天共 30 天。0 分不计入，超过 500 条自动记录也不截断较早的有效评分。即使当天没有进程内查询，也可从磁盘还原评分行。聚合失败返回 503 | [重开与窗口测试](../../tests/test_api/test_learning_api.py)、[页面呈现](../../frontend_design/workspace/Operations.jsx)。本机重启后 1 次四星反馈显示为 80.0% |
| 趋势中的查询数 | [学习 API](../../app/api/learning.py)先用最多 90 条进程内按日记录，完全为空时才读 MySQL `learning_quality_trends` | 部分实现。按日合并时本地有效评分覆盖同日的评分字段，不累加旧值。未见主应用调用 `save_quality_trend`，无法据评分恢复完整查询量。只有反馈的日期默认查询数为 0 | [学习 API 测试](../../tests/test_api/test_learning_api.py)和 [MySQL 仓储](../../app/storage/mysql_store.py) |

### 索引、本机记录和运维产物

| 业务数据 | 读写入口与介质 | 状态、重启和失败语义 | 验证方式 |
|---|---|---|---|
| 向量和全文检索 | [检索引擎](../../app/rag/engine.py) → [LanceDB](../../app/knowledge/retrieval/lancedb_store.py)和 [SQLite FTS5](../../app/knowledge/retrieval/bm25_index.py)。目录和文件由 `RAG_LANCEDB_DIR`、`RAG_BM25_PATH` 提供 | 已实现并通过验证。`schema_metadata`、`metrics`、`documents` 按命名空间隔离，向量目录保留 `embedding-version.json`。索引对需同步恢复或重建 | [向量库测试](../../tests/test_rag/test_lancedb_store.py)、[BM25](../../tests/test_rag/test_bm25_index.py)、[数据库验收](full-project-database.md) |
| Schema 替换与失效 | [Schema 索引](../../app/knowledge/retrieval/schema_rag.py)持久化 `index-pending-*.json` | 已实现并通过验证。检测到未完成替换时标记需刷新，不能把旧索引直接作为有效检索结果 | [维护测试](../../tests/test_rag/test_schema_maintenance.py)、[刷新测试](../../tests/test_rag/test_schema_refresh_source.py) |
| 文档及指标检索 | [DocumentStore](../../app/knowledge/retrieval/document_store.py)、[MetricRAG](../../app/knowledge/retrieval/metric_rag.py) | 已实现并通过验证。保存分块与指标检索记录，按租户和领域过滤。指标检索数据和严格指标查询的服务端目录分别管理 | [文档测试](../../tests/test_rag/test_document_store.py)、[指标测试](../../tests/test_rag/test_metric_rag.py) |
| 查询缓存 | [QueryPairCache](../../app/cache/query_cache.py)使用内存和可选 `query_cache` 向量空间 | 部分实现。组件自身有测试，主请求未证实使用此缓存直接返回 SQL | [缓存测试](../../tests/test_cache/test_query_cache.py) |
| 浏览器账户和偏好 | [登录表单](../../frontend_design/form.html)、[工作台](../../frontend_design/workspace.html)、[导航](../../frontend_design/workspace/Navigation.jsx)使用 localStorage | 已实现并通过验证。登录态和布局偏好保存在当前浏览器，本地令牌不能替代 API 身份校验 | [页面操作](results/full-project/ui-controls.md)和[联调记录](full-project-acceptance.md) |
| 浏览器历史和连接资料 | [历史面板](../../frontend_design/workspace/History.jsx)、[连接面板](../../frontend_design/workspace/Connections.jsx)、[公开字段筛选](../../frontend_design/workspace/connections.mjs) | 已实现并通过验证。当前历史和旧键分开处理，保存的连接资料按租户和用户区分且过滤密码。浏览器清理不会自动删除业务库或审计库记录 | [控件清单](results/full-project/ui-controls.md)和[请求映射](full-project-interface-matrix.md) |
| 评估产物 | [评估文件](../../app/evaluation/artifacts.py)和[各 CLI](full-project-inventory-cli.csv)写运行输出及清单 | 已实现并通过验证。离线生成的报告和采集文件由操作者管理，不能视为可恢复生产状态 | [产物检查](../../tests/test_evaluation/test_artifact_inventory.py) |
| 备份和恢复 | [脚本 sources](../../scripts/state_backup.py)与[快照实现](../../app/recovery.py)处理 LanceDB 树、BM25 库和可选用量审计 | 部分实现。快照验证仅覆盖声明的三种来源，不自动包含轨迹、头像、领域 YAML、学习库、计划历史、MCP 停用清单、外部 MySQL、浏览器或发布包 | [恢复测试](../../tests/test_recovery/test_state_recovery.py)。其他状态需按部署分别做保留、重建或独立备份决策 |

### 使用这些清单复核变更

1. 修改配置前，按“类别 + 选项”查[声明、入口与状态](full-project-inventory-config.csv)。在隔离副本中运行“核对位置或验证方式”列对应测试。需要实库的场景用[数据库专项](full-project-database.md)列出的临时夹具。
2. 调整模块边界时，按[模块表](full-project-inventory-modules.csv)查看导入目标、强连通组与测试入边。重启后复查鉴权、租户、会话、模型路由和资源释放。
3. 处理遗留标记时，按“文件 + 行 + 所属符号”定位上下文，再用[异常处理表](full-project-inventory-exceptions.csv)核对调用者能否辨识失败。代码行号会随修改漂移，以符号和实际调用链为准。
4. 涉及持久化时，分别核验写入确认、关停、重开和失败回滚。尤其要区分浏览器、进程内状态、本机文件、外部数据库及共享工作进程。任何一层保存成功都不能自动推断其他副本已同步。
