# QueryHarness 数据库、领域与 RAG 专项验收

2026-12-19 至 2026-12-20，Windows 11，Python 3.12.13。本文覆盖 [全项目审查](full-project-audit.md) 中的 DATA-001、DATA-002、TEST-001、DB-001 至 DB-006、PERF-001、RAG-001 至 RAG-005、DOM-001 和 WF-008 的术语解析。跨进程、外部服务及整站验收以 [总进度](full-project-progress.md) 和主验收报告为准。

## 结论与支持范围

本地在隔离副本运行了 1112 个用例，1111 个通过，Windows 不支持的 uvloop 用例跳过。统一实库回归中 162 项通过、13 项跳过，其中 PostgreSQL 和 MySQL 的 `tests/real_db/test_acceptance.py` 各 21 项通过。另启动 ClickHouse、Trino 与 StarRocks 独立夹具，补跑其中 9 项并全部通过。其余 4 项需要 Snowflake 专用账号。不同批次独立统计。本次没有使用用户的业务数据、索引或真实模型凭据，也没有验证生产负载、云端账单和灾备切换。

连接能力以 [ConnectionFactory](../../app/db/connections.py)、[SchemaExtractor](../../app/db/schema_extractor.py) 和 [ExecuteSQLNode](../../app/nodes/execute_sql.py) 为准。[DialectAdapter](../../app/db/dialect_adapter.py) 提供方言、函数、类型与 SQL 转写规则。检测到驱动模块只说明本机能加载它。

| 数据库 | 本报告确认的层级 | 连接、内省与边界 |
|---|---|---|
| SQLite | 本地测试通过 | 原生连接，覆盖内存及临时文件、主库限定、生成列、视图、主键、复合外键、索引、只读、超时、取消、替换和租户隔离。默认通过连接工厂创建的句柄可在线程中执行。 |
| DuckDB | 本地测试通过 | 原生连接，工厂禁用外部访问。内省只读取当前 catalog 的 main，批量提取表、视图、列、主外键。已验证切换 catalog、重挂同名 catalog、临时对象和 DDL 失效。请求绑定的执行要求可确认原始来源。 |
| PostgreSQL | 实库测试通过，限临时夹具 | asyncpg 单连接，限定 public，覆盖可见列、注释、主键、复合外键、索引与估算行数。临时库验证锁等待、只读、超时、结果上限、并发、重连与关闭。详见 [实库说明](real-database-acceptance.md)。 |
| MySQL | 实库测试通过，限临时夹具 | 从 aiomysql 池持有原生连接，按实际 DATABASE() 批读表、视图、列、主外键与索引，排除跨库引用。覆盖与 PostgreSQL 相同的连接器验收，另验证池回收。业务存储升级与恢复有 [独立步骤](tenant-mysql-migration.md)。 |
| ClickHouse | 实库测试通过，限临时夹具 | HTTP 客户端，限定数据库，读取 system.columns 和主键标志，约束 SELECT、LIMIT 和响应体。服务端允许同账号替换查询时，按请求随机 ID 处理取消。参见 [实库入口](clickhouse-acceptance.md)。 |
| Trino | 实库测试通过，限临时夹具 | HTTP 客户端，连接时核对 catalog 和 schema，读取 information_schema.columns。保留来源限定、轮询、取消和行数边界。参见 [实库入口](trino-acceptance.md)。 |
| StarRocks | 实库测试通过，限临时夹具 | MySQL 协议的独立适配器，核对选中库，远程要求 TLS，限制池大小并处理取消。参见 [实库入口](starrocks-acceptance.md)。 |
| Snowflake | 已实现连接器，本地仅策略测试通过 | 驱动操作在线程执行，限制数据库、schema、超时和结果。已做 AST 范围与限制测试，尚未验证真实账号、仓库、权限或计费。参见 [云端验收条件](snowflake-acceptance.md)。 |
| BigQuery | 仅声明方言 | 工厂没有连接实现。 |
| Redshift | 仅声明方言 | 工厂没有连接实现。 |
| Databricks | 仅声明方言 | 工厂没有连接实现。 |

连接器验收中的断线处理指显式重连和拒绝使用已替换句柄。本轮未验证透明故障转移。测试通过不替代数据库端只读账号、限流、网络访问控制与生产容量评估。

## 数据库与 Schema

- **DB-001**　`POST /api/v1/databases/test` 临时创建未注册句柄，在取消、探测失败和成功时均等待关闭。已有名为 `test_probe` 的连接保持可用。`POST /api/v1/databases/connect` 的服务端标识包含独立随机后缀，同时连接同别名不会覆盖。调用方保存接口返回的 `db_id`。
- **DB-002、PERF-001**　目录读取、SQL 执行、内省及异步关闭共享原生连接租约。等待后重新核对连接身份，已被替换时返回 409。按数据库、连接、Schema 刷新任务分配的临时信号量在持有者和等待者全部离开后移除，取消等待者不会拆分同一把锁。注册表按租户和数据库标识分区。
- **DB-003**　`GET /api/v1/schema/{db_id}`、`/search`、`/pii-summary` 使用同一快照缓存并返回独立副本。搜索去除空白，空查询返回 422，额外读取一项判断截断，`total_matches` 仍表示本页数量。接口不再回传底层异常内容。
- **DB-004**　SQLite 通过明确指定 main 的表值 PRAGMA 批读列、索引和外键，纳入生成列，跳过虚拟表内部隐藏列和 `sqlite_` 内部对象。复合隐式引用按父表主键序号配对。基础表行数仍逐表读取，视图不会为统计而执行。DuckDB 从目录读取大小估算，避免逐个扫描用户表和视图。PG 和 MySQL 从逐表往返改为整库批读，驱动错误会中止本次快照，减少不完整快照进入缓存的风险。
- **DB-005**　SQLite 使用 `main.schema_version`。DuckDB 在 catalog、schema、search_path 和临时对象外，加入 main 下表定义、标识及视图标识的修订信息。验证了 ALTER 加列、视图同名替换、仅插入数据时缓存仍可用。旧模型构造仍可省略修订字段。不能证实来源一致的旧证据需要重新取快照。该修订信息用于缓存和绑定检查，不提供全量 DDL 审计。PG/MySQL 等其他来源依赖 TTL 或显式刷新。
- **WF-008**　领域术语解析支持中英文名称、映射表、表达式与条件，以及旧式 `resolve(term)` 返回的 `table.column`。只接受当前快照中存在的表列，非限定且歧义的列不盲选第一张表。表达式只解析标识符。12 张干扰表加 1 张目标表的用例覆盖了无向量索引时的解析。

## 领域、一致性与文档 API

默认租户以提交后的 YAML 快照为领域读取来源。管理列表、计数、检测和新查询都读取同一份 DomainConfig。非默认租户沿用自己的 MySQL 目录或封存快照。下列管理接口仍受原有身份与权限限制。

| 问题 | 行为与验证 |
|---|---|
| DATA-001、DOM-001 | 术语或规则改名先检查目标，已有键冲突返回 409。默认租户先验证候选内容，再同步刷写同目录临时文件。新建时不覆盖已存在但解析失败的文件，更新时原子替换，成功后才发布快照。写入失败保留原文件和内存。表、条件、精度 0、标签和规则均覆盖重载验证。 |
| DOM-001 | 默认租户按领域串行同步可选 MySQL 镜像，返回 `persistence` 和 `warnings`。术语直接写入在同租户的父领域行上持锁，判断插入或更新，发现已有重复记录时拒绝盲目合并。镜像失败不会把已成功落盘的 YAML 报成镜像成功。 |
| TEST-001 | 删除会按前缀清理源码目录的测试收尾逻辑。测试只写 pytest 临时副本，并对源码领域文件名与内容摘要做前后比对。 |
| RAG-001 | 术语和规则按真实 doc_id 同步，改名时同一批次清理旧键。重启按快照重建术语和规则，清理仍存在领域的过时目录键。删除领域时保留手动录入的无关指标。索引刷新失败返回 `rag_indexed=false` 和 `warnings`。 |
| DATA-002 | 新文档使用独立父 ID。未传 ID 时按完整的领域和标题匹配已有上传，沿用旧 ID。跨域同名、相同前 80 个字符和标题带斜杠均有回归。更新和删除在租户写锁内完成，包括等待嵌入的时间。 |

### 文档操作

| 方法和接口 | 约定 |
|---|---|
| `POST /api/v1/documents/upload` | 传 `title`、`content`，可传 `domain`、`content_type`、`language`、`keywords` 和 `doc_id`。显式 ID 只能更新同域已有上传，未知 ID 为 404，跨域或标题冲突为 409。成功仍为 201，返回父 ID 与块数。 |
| `GET /api/v1/documents` | `domain` 可选，`limit` 默认 20，范围 1 至 100，`offset` 默认 0。返回 `documents`、`total`、`limit`、`offset` 和兼容字段 `stats`。列表按父文档聚合，统计按当前租户的块计数。 |
| `GET /api/v1/documents/search` | 传 `q`，可传 `domain` 和 `top_k`，默认 10，范围 1 至 50。返回父 `doc_id`、`chunk_id`、标题、领域、类型、块序号、片段与 RRF 分数。API 省略或空领域时搜索当前租户全部可见领域，内部检索传空字符串时仅匹配无域文档。 |
| `DELETE /api/v1/documents/{doc_id}` | 使用 URL 编码的父 ID，路径转换器兼容旧键内的斜杠。块 ID 不会被用作其他父文档的删除条件。 |

文档和指标写入在准备好向量后暂存 SQLite FTS5 事务，再写入 LanceDB。失败时回滚稀疏记录，并尝试按受影响键恢复原始向量和时间戳。测试覆盖更新后块数减少、写入失败补偿、迟到更新与删除并发。文件提交、MySQL 和两个索引之间没有分布式事务。进程崩溃、磁盘损坏、补偿失败或外部直接修改目录仍可能需要人工核对。索引不可用时文档接口返回 503，避免将失败误判为空列表。

## RAG 生命周期和恢复

**RAG-002**　`embedding-version.json` 包含模型标识、向量维度和格式版本。缺少版本文件时先检查已识别的默认与租户表。只有可读、空表、列结构和维度兼容的旧目录才允许补写。版本不符、缺失版本但已有记录、表打不开、坏 JSON 或维度冲突时，保留原目录并停止当前引擎初始化。只读部署缺失版本时直接拒绝。验证使用临时真实 LanceDB，覆盖 4 维旧表被 8 维提供商打开、旧表不可读、同维度不同模型以及空租户表。

**RAG-003**　Schema、指标和文档先限定命名空间和调用方提供的数据库、领域或内容类型，再分别召回。RRF 按 `doc_id` 合并，同分按 ID 排序。向量权重为 0 时完全跳过嵌入与稠密召回，为 1 时跳过 BM25。非默认租户不能将检索词发给共享 HTTP 嵌入服务，混合模式可保留本地关键词命中，纯向量模式在没有可用向量时返回空结果。稀疏命中保留文档正文、关键词和指标元数据。

**RAG-004**　OpenAI 的用量同时支持对象和字典，按返回索引恢复输入顺序，检查索引、维度与数值。Ollama 每次批量请求最多创建 8 个工作任务，异常与取消均等待同组任务退出。引擎启动失败、启动取消和正常异步关闭时释放自有客户端，注入的 Ollama 客户端仍由调用方关闭。测试只使用本地替身，不代表真实模型可用。

**RAG-005**　单进程启动在发布引擎前读取持久化融合权重，封存 worker 只读原有快照。`POST /api/v1/learning/rag/refresh` 手动刷新时忽略 TTL，省略 `db_id` 遍历当前租户已连接数据库，返回逐库结果、成功数和失败列表，状态为 `ok`、`partial` 或 `error`。后台刷新仍检查 TTL。该操作重建数据库 Schema 索引，不会恢复丢失的上传文档。配置与运行时差异可查看 `GET /api/v1/settings/rag`。详见 [RAG 配置](rag-settings.md)。

### 旧索引恢复步骤

1. 停止向目标目录写入，记录现有模型、维度、版本标识、租户范围与索引路径。制作 LanceDB 目录、BM25 数据库及其 SQLite 日志的同一时间点备份，保存原始 Markdown、领域 YAML 和可重建的 Schema 来源。
2. 为新模型选择独立空目录和独立 BM25 文件，成对设置 `RAG_LANCEDB_DIR` 与 `RAG_BM25_PATH`。保留旧目录和旧版本文件。不要通过修改旧版本标识绕过兼容性检查。
3. 在隔离环境启动，按实际可用模型验证嵌入维度。重新连接数据源并刷新 Schema，核对领域与规则的启动索引，按保存的原文重新上传知识文档。没有原文时先确认可恢复来源。服务没有承诺从损坏的向量文件无损还原全文。
4. 按租户核对 `GET /api/v1/learning/rag/status`、`/learning/rag/stats`、代表性命中、无命中及删除后的空结果。确认无误后再切换到新路径。需要回退时恢复对应版本的模型与成对备份，再启动并重新校验。不要将批量清空接口用作兼容迁移工具。

## 配置项清单

以下为本子系统涉及的 [Settings](../../app/config/settings.py) 与管理 API。环境或部署配置可能覆盖代码默认值。本次未写入用户的环境文件。

| 项目 | 默认或来源 | 生效范围 |
|---|---|---|
| `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_DATABASE` | 本机 3306，库名 nl2sql_engine | 业务存储、可选镜像和持久化 RAG 权重。实际目标数据库取连接配置。 |
| `AUTH_MYSQL_HOST`、`AUTH_MYSQL_PORT`、`AUTH_MYSQL_USER`、`AUTH_MYSQL_PASSWORD`、`AUTH_MYSQL_DATABASE` | 本机 3306，库名 nl2sql_auth | 认证存储，独立于查询连接。 |
| `TENANT_QUERY_PROFILES_PATH`、`TENANT_ADMIN_USER_IDS` | 空 | 单进程非默认租户查询源及管理授权。部署文件需使用绝对路径。 |
| `SHARED_WORKER_RELEASE`、`SHARED_WORKER_NAMESPACE` | 空 | 封存 worker 发布与隔离命名空间。可变管理操作仍受现有发布限制。 |
| `SCHEMA_CACHE_SECONDS` | 30 秒 | 快照 TTL。SQLite 和 DuckDB 仍校验来源变化。 |
| `MAX_RESULT_ROWS`、`STATEMENT_TIMEOUT_MS` | 1000 行、30000 毫秒 | 还要与计划及 agent.yml 上限取更严格值。`READ_ONLY` 默认为 true，执行节点强制只读。 |
| `QUERY_TIMEOUT_SECONDS`、`MAX_CONCURRENT_QUERIES` | 120 秒、8 | API 请求时限和并发控制，不代表数据库连接池大小。 |
| `AGENT_CONFIG_PATH`、`METRIC_CATALOG_PATH` | app/config/agent.yml、空 | 声明式约束与服务端可信指标目录。显式指标查询和领域检索是两条独立路径。 |
| `RAG_EMBEDDING_PROVIDER` | ollama | 可选 ollama、openai、bge、mock。明确选择 openai 缺密钥或名称未知时报告配置错误。mock 默认 256 维，测试可指定其他维度。 |
| `OLLAMA_BASE_URL`、`OLLAMA_EMBEDDING_MODEL`、`OLLAMA_EMBEDDING_DIM` | `http://127.0.0.1:11434`、embeddinggemma、768 | 需要本地模型与实际返回维度一致。 |
| `OPENAI_API_KEY` | 未配置 | 仅显式选择 OpenAI 后使用。嵌入默认 text-embedding-3-small、1536 维。BGE 路径依赖可选 sentence-transformers 与本地模型，默认 1024 维。 |
| `RAG_LANCEDB_DIR`、`RAG_BM25_PATH` | data/lancedb、data/bm25.db | 成对指定持久化位置。测试使用临时独立目录或内存。 |
| `vector_weight`、`bm25_weight` | 0.7、0.3 | `PUT /api/v1/settings/rag` 可修改，权重和应为 1。没有全局生效的 top_k、similarity_threshold 或 embedding_model 写入项。Top-K 由每次调用指定。 |
| `LLM_MOCK_MODE`、`LITELLM_LOCAL_MODEL_COST_MAP` | 测试设为 1、True | 隔离生成模型和成本表联网行为。嵌入必须另外配置 `RAG_EMBEDDING_PROVIDER=mock`。 |

## 同条件性能测量

环境为 Windows 11、Python 3.12.13、SQLite 3.50.4、DuckDB 2.0.0 和 LanceDB 0.41.0。前后实现复制为两个独立包，只改包导入前缀。各自预热 2 次，再在同一进程按 AB、BA 交替计时。使用 `perf_counter_ns`，以毫秒展示。表格为优化前 → 优化后，每项的样本数按单个版本计算。分位数采用最近秩，30 或 50 个样本的 P99 就是样本最大值。主机仍有其他工作负载，微小差值不能证明稳定收益。

| 场景 | 样本 | 平均 | P50 | P95 | P99 |
|---|---:|---:|---:|---:|---:|
| SQLite 完整提取 | 30 | 6.877 → 6.932 | 6.218 → 5.931 | 11.078 → 13.222 | 11.080 → 13.948 |
| SQLite 缓存命中 | 100 | 1.762 → 1.559 | 1.521 → 1.572 | 2.068 → 2.030 | 2.877 → 2.082 |
| DuckDB 完整提取 | 30 | 960.894 → 38.474 | 914.869 → 37.394 | 1239.592 → 59.143 | 1420.876 → 60.980 |
| DuckDB 缓存命中 | 100 | 8.724 → 10.713 | 8.600 → 10.403 | 11.266 → 14.053 | 12.255 → 15.980 |
| 文档仅关键词命中 | 50 | 10.497 → 0.307 | 10.158 → 0.258 | 13.980 → 0.622 | 14.568 → 1.080 |
| 文档仅关键词未命中 | 50 | 15.752 → 0.154 | 15.477 → 0.134 | 20.043 → 0.274 | 20.910 → 0.379 |
| 文档混合检索命中 | 50 | 12.683 → 12.198 | 12.470 → 12.456 | 18.424 → 16.553 | 19.723 → 17.260 |
| 文档仅向量命中 | 50 | 10.316 → 9.688 | 9.903 → 9.094 | 12.179 → 12.287 | 18.345 → 16.260 |

**内省条件**　两个版本轮流使用同一个内存数据库连接。每个库建 100 张空表，每表 4 列含单列主键，再建 1 个视图。DuckDB 使用 1 个执行线程。完整提取计入 `SchemaExtractor.extract`，缓存命中计入来源校验及快照复制。建库、预热与断言不计时。基准把缓存 TTL 设为 600 秒，逐次断言命中。SQLite 旧版只返回 100 张表，新版还返回视图。DuckDB 两边都读取 101 个对象，新版还填充键关系。

- DuckDB 全量提取均值降低约 96.0%。新增主库 DDL 校验使热路径平均多 1.988 毫秒，增加约 22.8%。这是当前仍存在的成本。SQLite 全量均值高 0.8%，P50 下降，P95 与 P99 上升。SQLite 缓存均值下降约 11.5%，P50 略升。
- 第一轮尚未采用 SQLite 表值 PRAGMA 和 DuckDB 视图标识优化，SQLite 完整提取均值 5.193 → 5.569，热路径 0.809 → 0.967。DuckDB 完整提取 869.261 → 37.046，热路径 10.619 → 14.414。两轮主机负载不同，不直接比较绝对耗时。第一轮原始样本与当时源码一并保留。
- 每个版本在新事件循环内创建、读取快照和关闭 100 个 SQLite 连接。两边最终注册表与快照缓存均为 0。旧版遗留 104 个闲置信号量，新版回到初始值 0。旧值随原生连接对象地址复用变化，审查阶段曾测得 102。
- 在临时 PostgreSQL 和 MySQL 五表夹具上统计实际驱动调用，整库目录读取分别为 4 和 5 次。按旧代码正常完整路径推算，N 张表分别为 1 + 5N 和 2 + 3N 次。五表旧值 26 和 17 是静态推算，未当作实测延迟。

**检索条件**　每个版本各用独立临时 LanceDB 和内存 FTS5，100 份英文单块文档、同一 sales 领域、10 份包含目标词。Top-K 为 10，使用 32 维确定性 MockEmbeddingProvider。仅计 `DocumentStore.search`，不计初次建索引、网络或真实模型。纯关键词、混合及纯向量的向量权重分别为 0、0.7、1。

- 纯关键词每组 50 次的嵌入和稠密召回调用均从 50 降到 0。未命中旧版返回 10 条零分结果，新版返回 0 条。
- 纯向量模式的 BM25 调用从 50 降到 0，P95 仍从 12.179 升到 12.287 毫秒。混合检索均值下降约 3.8%，P50 变化很小。速度数据不能说明模型语义质量。

### 本地证据和复测

本机工作区 `.verify_tmp_full_20261219/database/` 保存了可复测的最小源码快照、脚本和原始样本。该目录是本次隔离验收产物，不随源码仓库分发。最终样本在 `measurement.json` 与 `retrieval.json`，第一轮在 `first/measurement-first.json`。已逐组从原始样本重新核对数量、均值和三个分位数。`checks.json` 列出专项检查命令、入口清单与日志路径。在本机项目根目录运行以下命令，默认写入新的 replay 文件，保留正式测量记录。

```powershell
$python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$bench = '.verify_tmp_full_20261219/database'
& $python "$bench/measure.py"
& $python "$bench/measure_retrieval.py"
```

### 独立回归

以下命令在隔离副本根目录执行，沿用上一节的 Python 路径。在不包含用户 `.env`、数据库与旧索引的 `.verify_tmp_database_new` 副本中，`PYTHONPATH` 指向副本，`PYTHONUTF8=1`，使用上表的离线测试设置。Windows 沙箱阻止本地 LanceDB 事务提交和测试回环，因此对应测试在同一隔离目录获准运行。各轮用例有重叠，以下只计最后一次联合运行。

```powershell
& $python -m pytest -q -ra --tb=short --strict-markers `
    tests/test_db tests/test_rag `
    tests/test_knowledge/test_domain_manager.py tests/test_knowledge/test_domain_schema_link.py `
    tests/test_knowledge/test_glossary.py tests/test_knowledge/test_schema_linking_boundaries.py `
    tests/test_knowledge/test_schema_name_index.py tests/test_knowledge/test_schema_retriever.py `
    tests/test_api/test_document_consistency.py tests/test_api/test_domain_consistency.py `
    tests/test_api/test_domains_api.py tests/test_api/test_learning_api.py `
    tests/test_api/test_schema_api.py tests/test_api/test_storage_lifespan.py
```

- **联合回归**　82.78 秒，1111 通过、1 跳过。pytest 记录第三方 Pydantic 对 TypedDict ReadOnly 的一条警告。pytest-asyncio 启动还提示未显式指定默认 fixture 事件循环作用域。早期一轮中两项失败分别来自隔离副本未更新测试脚本和 DDL 测试仍等待旧内省语句。同步脚本并更新注入时机后原有断言通过。
- **质量门禁**　Ruff 检查本专项 34 个 Python 文件，`mypy --follow-imports=silent` 使用项目 strict 设置检查 24 个源码入口，均无错误。此处只报告指定入口。更大范围的类型检查见整体验收。
- **临时实库**　统一运行的 `.verify_tmp_full_20261219/logs/realafter2/report.pytest.txt` 记录 162 项通过、13 项跳过、113 条警告，用时 956.25 秒。PostgreSQL 与 MySQL 的 `test_acceptance.py` 共 42 项通过，包括计数、并发目录、命名空间、联合键、只读、超时、重连和关闭。MySQL 在无唯一索引时串行化术语更新的用例通过。前一轮 `realafter1` 的缺表就绪检查失败在本轮复测通过。

### 固定向量评估回归

全仓离线运行 `after2.log` 中的 6 项失败出自同一条计划加载路径。评估夹具文件名为 `schema_prompt.yml`，内部仍声明旧标识 `stage43_schema_prompt`。将 [评估计划](../../tests/fixtures/embedding_acceptance/schema_prompt.yml) 的 ID 对齐到 `schema_prompt`，保留加载器对文件名、节点顺序、依赖和预算的验证。未改动历史清单与旧执行记录。新一轮评估须重新生成包含当前文件指纹的清单。

在独立副本运行 `tests/test_evaluation` 下的 `test_embedding_prompt.py`、`test_embedding_rankings.py`、`test_embedding_acceptance.py` 和 `test_embedding_runtime.py`，56 项全部通过，用时 19.95 秒。原六项验证真实检索结果是否进入生成提示、是否阻止覆盖既有成果目录、能否拒绝空召回、错误命名空间及无关表命中，以及合成向量排名流程。该组使用本地合成向量和确定性路由，无法评价真实嵌入模型的语义质量。日志见 `.verify_tmp_full_20261219/database/evaluation.log`。

### 三种独立回环实库

2026-12-20 在 Windows 11、Python 3.12.13 和 Docker Desktop Linux 引擎 29.6.2 上逐个启动一次性服务。每个容器分配 2 个 CPU，使用独立网络、唯一归属标签和随机的 `127.0.0.1` 映射端口。通过完整容器 ID 与标签核实归属后才加载夹具或停止服务。容器设置 `--rm`，停止后检查容器和对应网络均已移除。使用仓库的合成账号与固定 SQL，模型路由使用确定性响应。以下用时仅统计 pytest，不含镜像下载、启动和清理。

| 引擎 | 数据与资源 | 用例 | 本机证据子目录 |
|---|---|---|---|
| Trino 484 | memory catalog，5 条订单和 10 万行长查询数据，2500 MiB | [3 项通过](../../tests/real_db/test_trino.py)，11.27 秒 | `qh-trino-15db498319924fe2` |
| ClickHouse 25.8.9.20 | Memory 表，5 条订单和 5 万行长查询数据，1200 MiB | [3 项通过](../../tests/real_db/test_clickhouse.py)，9.75 秒 | `qh-clickhouse-cf39be7626a544ee` |
| StarRocks 4.1.7-b81ff9c | default_catalog，5 条订单和 5 万行长查询数据，2800 MiB | [3 项通过](../../tests/real_db/test_starrocks.py)，10.02 秒 | `qh-starrocks-e3db70e5fc734452` |

上述目录位于 `.verify_tmp_full_20261219/database/real/`，总览见 `summary.json`，通过的三组分别保留 `report.json`、`pytest.log` 和 `junit.xml`。报告包含实际版本、完整镜像摘要、映射端口、夹具行数、源码摘要、测试命令和清理结果。同目录的 `verify_services.py` 供这台机器上的隔离副本复跑。`summarize.py` 检查通过记录的 JUnit、连接器与测试源码摘要、夹具文件是否一致，以及每个临时实例的清理标志。跨环境复现可按各数据库实库入口加载仓库夹具，设置 `DE_REAL_DB_TESTS=1` 及对应的 `DE_REAL_TRINO_PORT`、`DE_REAL_CLICKHOUSE_PORT` 或 `DE_REAL_STARROCKS_PORT`，仅指定自有临时实例的非默认回环端口。

每个服务均验证了列与命名空间、直接只读查询、原生拒写、应用拒绝越界语句、返回行数与截断标记、固定 Harness 查询、超时、任务取消后在服务端观察到查询退出，以及后续连接复用。三种数据库的测试条件并不相同，不能用整组 pytest 时间比较引擎快慢。未覆盖外部 catalog、远程 TLS、生产并发容量和故障转移。

#### ClickHouse 取消路径

首次运行 `qh-clickhouse-ff42adda52cd448d` 为 2 项通过、1 项失败。客户端取消后，服务端进程表中该查询仍持续超过 5 秒。原账号执行 `KILL QUERY` 会要求读取 `system.processes` 中的查询文本，按请求设置 `replace_running_query` 也会被原生只读模式拒绝。未增加这些权限。保留 5 万行的单块数据和 5 秒观察窗口。容器部署仅在临时配置中将容器内监听地址改为可接收网桥连接，并允许该独立网桥的网关 IP 访问，主机只发布回环端口。

[连接器](../../app/db/clickhouse_source.py) 握手仍校验 `readonly=1`、`cancel_http_readonly_queries_on_client_close=1` 和正数的 `max_execution_time`。它同时读取服务端用户配置中的 `replace_running_query`。每次请求使用单独生成的 UUID。开启替换时，超时或取消会由同一 HTTP 客户端、同一只读账号使用本次请求 ID 发出固定的 `SELECT 1`，清理额外最多等待 2 秒。清理失败保留原超时或取消信号。调用者无法通过 SQL 设置这些 ID 或启用替换。未开启时沿用断连与服务端时限，无法保证经过代理后在 5 秒内退出。

仓库 [只读夹具](../../tests/fixtures/clickhouse/users.xml) 已在原有 SELECT 授权下启用替换，[Linux 验收脚本](../../scripts/run_clickhouse_acceptance.sh) 直接引用该文件。实库重测三项全部通过。[离线测试](../../tests/test_db/test_clickhouse_cancellation.py) 覆盖开启与关闭两种配置、超时与主动取消、清理返回 403、禁止外部取消语句和下一条请求使用新 ID，4 项通过，用时 1.08 秒。单独对本次变更的三个 Python 文件运行 Ruff、对连接器运行 strict mypy，均通过。

在 `qh-clickhouse-305fe64ecfa64206` 的临时配置中移除新增设置后，修复后的驱动仍能连接，确认替换功能关闭。实测表元数据可读，查询上限为 3 时返回三行并标记截断，拒绝 DELETE 后同一连接可再次查询两行且没有截断。该兼容性探测单独记录，不计入上述 9 项 pytest。

下表为定位问题的短对照。使用本地只读账号运行相同的交叉连接。自然完成组从首次观测到查询进入服务端开始计时，取消组从客户端确认取消后开始计时。耗时包含替换调用和管理员轮询。先立即检查，若仍在运行则约每 250 毫秒检查一次。表格列出全部可比观察值，不作为延迟分布估计。

| 证据子目录 | 条件 | 观察到服务端空闲的秒数 |
|---|---|---|
| `qh-clickhouse-075a6f84620944b3` | 默认断开、Connection close、客户端覆盖替换设置被拒绝 | 5.547、5.828、5.296 |
| `qh-clickhouse-aa7d8a59c9cf4e69` | 原始数据自然完成、取消 | 6.641、5.297 |
| 同上 | 仅调整物理数据块，自然完成、两次取消 | 3.454、0.266、3.984 |
| `qh-clickhouse-bc150239e4f6424e` | 原始数据、服务端允许替换。仅断开一次，再按随机 ID 替换三次 | 5.016、0.016、0.016、0.047 |

旧方案的实际失败与诊断结果一并保留。`qh-clickhouse-daf6162d585d42d7` 为独立副本中测试按 ID 直接终止的失败实验，服务端返回权限错误。最终代码只执行固定查询替换。对照仅能说明这台机器和这组夹具下的表现。

### 后续验证条件

实库套件需要隔离数据库、最小权限读账号和对应容器环境。Snowflake 需要专用测试账号、仓库和成本授权。Ollama、BGE 与 OpenAI 的实模型质量和耗时需要预置模型或明确授权的外部调用。Linux uvloop、跨主机故障与长时间生产流量仍需单独验证。当前基准未涵盖百万行 SQLite 统计、外部网络往返和磁盘损坏时的跨存储强一致性。
