# QueryHarness 后端接口、角色与验证清单

本清单按 2026-12-19 的隔离源码生成。比对 [FastAPI 工厂](../../app/api/__init__.py)、各模块的 `APIRouter` 和 `app.openapi()` 后，共有 **85 个 OpenAPI 路径、96 个方法与路径组合**。其中一项返回 SSE。页面、框架资源和独立 FastMCP 传输另列，均未计入这 96 项。前端调用映射由前端报告维护。

## 如何阅读与复验

- “方法与路径”使用服务实际注册的完整路径。`{doc_id:path}` 和 `{resource_uri:path}` 是接收多段路径的路由变量，OpenAPI 中会去掉 `:path`。
- 点击处理函数可定位到源文件。请求栏给出 JSON 模型名、字段或查询参数。问号表示可省略。未标注响应码时，常规返回为 200，调用方还须检查业务状态和错误字段。模型字段见文末。
- 每条路由的验证编号对应文末可单独运行的 pytest 节点。标为“已验”的操作只覆盖列明的测试范围。离线模型、SQLite、进程回退和拒绝路径均明确标出。实库行只在本轮本地专项验证了权限，业务成功路径由独立的 MySQL 验收覆盖。
- 在隔离副本中使用 Python 3.12、合成签名配置、离线价格表、模拟模型和模拟嵌入。运行时发现没有调用付费提供商。权限用例不启动外部服务。共享工作进程和真实网络传输另有验收，不从单进程结果推断通过。

## 身份与权限

| 矩阵记号 | 身份和适用范围 | 操作数 |
|---|---|---:|
| 公开 | 无需 Bearer 令牌的健康检查和登录 | 3 |
| 邀请 | 注册需部署端开启，且 `X-Registration-Token` 必须匹配 | 1 |
| 本人 | 已登录账号只管理本人的资料、工作区身份、密码、头像和注销 | 5 |
| 系统 | 默认租户且用户 ID 在 `admin_user_ids` 内 | 56 |
| 系统、租户 | 上述系统管理员，或已开通租户内 `tenant_admin_user_ids` 授权的管理员 | 31 |

[账号验证](../../app/api/auth.py) 要求签名、时效、账号、租户和令牌版本有效。`GET /api/v1/auth/workspace` 返回 `account`、`system` 或 `tenant`。普通账号可以调用本人接口。业务路由由 [require_operator](../../app/auth/access.py) 保护，租户还受逐方法白名单和当前作用域约束，子代理继续检查自身访问名单。未提供或失效的凭证返回 401，权限不足返回 403，无法确认账号状态返回 503。

表内“共享”按 [共享发布限制](../../app/harness/worker_bootstrap.py) 和 [权限依赖](../../app/auth/access.py) 联合判定。“允许”仍要求通过身份和配置检查。“维护”表示共享发布期间此操作返回 409 `OFFLINE_MAINTENANCE_REQUIRED`。“租户例外”只允许白名单内的租户管理员执行领域探测。“账号”表示未挂载业务权限依赖，采用账号接口自身的检查。未启用共享发布时依照身份列和操作本身的规则执行。

[全量路由权限测试](../../tests/test_security/test_route_permissions.py) 用进程内 ASGI 请求验证了 92 个受保护操作的匿名拒绝、87 个业务操作的普通账号拒绝以及 56 个系统专属操作的租户管理员拒绝。共 235 个拒绝结果符合预期。通过这些检查只说明授权边界符合预期，具体业务结果由各行测试验证。

## REST 与查询流

### 账号

处理模块 [app/api/auth.py](../../app/api/auth.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| POST `/api/v1/auth/register` | [register](../../app/api/auth.py#L211) | 邀请 | 账号 | `RegisterRequest`<br>请求头 `X-Registration-Token?` | 注册默认租户账号<br>`201 access_token, user` | 已验邀请码/超长拒绝 [T01](../../tests/test_security/test_execution_boundary.py) |
| POST `/api/v1/auth/login` | [login](../../app/api/auth.py#L269) | 公开 | 账号 | `LoginRequest` | 邮箱密码登录<br>`access_token, user` | 实库另验 [T02](../../tests/real_db/test_tenant_auth_mysql.py) |
| GET `/api/v1/auth/me` | [me](../../app/api/auth.py#L296) | 本人 | 账号 | — | 读取本人资料<br>`UserResponse` | 实库另验 [T02](../../tests/real_db/test_tenant_auth_mysql.py) |
| GET `/api/v1/auth/workspace` | [workspace](../../app/api/auth.py#L319) | 本人 | 账号 | — | 获取工作区身份<br>`id, tenant_id, username, access, configuration_read_only?` | 已验身份与共享发布只读标记 [T03](../../tests/test_api/test_workspace_access.py) |
| PUT `/api/v1/auth/password` | [change_password](../../app/api/auth.py#L339) | 本人 | 账号 | `ChangePasswordRequest` | 修改本人密码<br>`status, message` | 实库另验 [T04](../../tests/real_db/test_tenant_auth_mysql.py) |
| POST `/api/v1/auth/avatar` | [upload_avatar](../../app/api/auth.py#L381) | 本人 | 账号 | 表单 `file` | 上传栅格头像<br>`status, avatar_url` | 已验拒绝和回收 [T05](../../tests/test_security/test_account_boundaries.py) |
| DELETE `/api/v1/auth/account` | [delete_account](../../app/api/auth.py#L424) | 本人 | 账号 | `DeleteAccountRequest` | 删除本人账号<br>`status, message` | 实库另验 [T04](../../tests/real_db/test_tenant_auth_mysql.py) |

### 上传文档

处理模块 [app/api/documents.py](../../app/api/documents.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| POST `/api/v1/documents/upload` | [upload_document](../../app/api/documents.py#L75) | 系统 | 维护 | `DocumentUploadRequest` | 写入或替换文档<br>`201 doc_id, chunks_indexed` | 已验 [T06](../../tests/test_api/test_document_consistency.py) |
| GET `/api/v1/documents` | [list_documents](../../app/api/documents.py#L98) | 系统 | 允许 | 查询 `domain?, limit?, offset?` | 按域分页列举文档<br>`documents, total, stats` | 已验 [T06](../../tests/test_api/test_document_consistency.py) |
| GET `/api/v1/documents/search` | [search_documents](../../app/api/documents.py#L113) | 系统 | 允许 | 查询 `q, domain?, top_k?` | 按关键词检索文档<br>`results, total` | 已验 [T06](../../tests/test_api/test_document_consistency.py) |
| DELETE `/api/v1/documents/{doc_id:path}` | [delete_document](../../app/api/documents.py#L140) | 系统 | 维护 | — | 按父文档 ID 删除<br>`status, doc_id` | 已验 [T06](../../tests/test_api/test_document_consistency.py) |

### 领域、术语与业务规则

处理模块 [app/api/domains.py](../../app/api/domains.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/api/v1/domains` | [list_domains](../../app/api/domains.py#L238) | 系统、租户 | 允许 | — | 列出可用领域<br>`domains, active, total` | 已验 [T07](../../tests/test_api/test_domains_api.py) |
| POST `/api/v1/domains` | [create_domain](../../app/api/domains.py#L270) | 系统、租户 | 维护 | `DomainCreateRequest` | 创建领域<br>`201 status, name` | 已验本地创建 [T08](../../tests/test_api/test_domains_api.py) |
| PUT `/api/v1/domains/{domain_id}` | [update_domain](../../app/api/domains.py#L295) | 系统、租户 | 维护 | `DomainUpdateRequest` | 更新领域配置<br>`status, name, label` | 已验 [T09](../../tests/test_api/test_domains_api.py) |
| DELETE `/api/v1/domains/{domain_id}` | [delete_domain](../../app/api/domains.py#L318) | 系统、租户 | 维护 | — | 移除领域<br>`status, domain` | 已验本地目录与索引联动 [T10](../../tests/test_api/test_document_consistency.py) |
| GET `/api/v1/domains/{domain_id}/glossary` | [list_glossary](../../app/api/domains.py#L406) | 系统、租户 | 允许 | — | 获取领域术语表<br>`terms, total, domain` | 已验 [T11](../../tests/test_api/test_domains_api.py) |
| GET `/api/v1/domains/{domain_id}/rules` | [list_rules](../../app/api/domains.py#L415) | 系统、租户 | 允许 | — | 获取业务规则<br>`rules, total, domain` | 已验 [T12](../../tests/test_api/test_domains_api.py) |
| POST `/api/v1/domains/{domain_id}/glossary` | [add_glossary_term](../../app/api/domains.py#L427) | 系统、租户 | 维护 | `TermAddRequest` | 新增术语<br>`201 status, term` | 已验 [T13](../../tests/test_api/test_domains_api.py) |
| PUT `/api/v1/domains/{domain_id}/glossary/{term}` | [update_glossary_term](../../app/api/domains.py#L432) | 系统、租户 | 维护 | `TermAddRequest` | 更新或重命名术语<br>`status, term` | 已验冲突保护 [T14](../../tests/test_api/test_domain_consistency.py) |
| DELETE `/api/v1/domains/{domain_id}/glossary/{term}` | [delete_glossary_term](../../app/api/domains.py#L437) | 系统、租户 | 维护 | — | 删除术语<br>`status, term` | 已验 [T15](../../tests/test_api/test_domain_consistency.py) |
| POST `/api/v1/domains/{domain_id}/rules` | [add_rule](../../app/api/domains.py#L442) | 系统、租户 | 维护 | `RuleAddRequest` | 新增业务规则<br>`201 status, rule_id` | 已验 [T16](../../tests/test_api/test_domains_api.py) |
| PUT `/api/v1/domains/{domain_id}/rules/{rule_id}` | [update_rule](../../app/api/domains.py#L447) | 系统、租户 | 维护 | `RuleAddRequest` | 更新或重命名规则<br>`status, rule_id` | 已验冲突保护 [T14](../../tests/test_api/test_domain_consistency.py) |
| DELETE `/api/v1/domains/{domain_id}/rules/{rule_id}` | [delete_rule](../../app/api/domains.py#L452) | 系统、租户 | 维护 | — | 删除业务规则<br>`status, rule_id` | 已验 [T15](../../tests/test_api/test_domain_consistency.py) |
| POST `/api/v1/domains/detect` | [detect_domain](../../app/api/domains.py#L457) | 系统、租户 | 租户例外 | `DetectRequest` | 识别输入匹配的领域<br>`matches, best, recommendation` | 已验 [T17](../../tests/test_api/test_domains_api.py) |

### 反馈

处理模块 [app/api/feedback.py](../../app/api/feedback.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| POST `/api/v1/feedback` | [submit_feedback](../../app/api/feedback.py#L34) | 系统 | 维护 | `FeedbackRequest` | 提交查询反馈<br>`feedback_id, persisted, storage, learning` | 已验进程回退 [T18](../../tests/test_api/test_feedback_api.py) |
| GET `/api/v1/feedback/stats` | [feedback_stats](../../app/api/feedback.py#L82) | 系统 | 允许 | — | 汇总评分<br>`total, avg_rating` | 已验进程回退 [T19](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/feedback/recent` | [recent_feedback](../../app/api/feedback.py#L104) | 系统 | 允许 | 查询 `limit?` | 列出最近反馈<br>`records, total` | 已验进程回退 [T19](../../tests/test_api/test_api_surface.py) |

### 进程健康

处理模块 [app/api/health.py](../../app/api/health.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/health` | [health_check](../../app/api/health.py#L10) | 公开 | 允许 | — | 进程存活检查<br>`status, version, service` | 已验 [T20](../../tests/test_api/test_frontend_delivery.py) |
| GET `/health/ready` | [readiness](../../app/api/health.py#L20) | 公开 | 允许 | — | 服务就绪检查<br>`200/503 components, rag, initialized` | 已验 [T21](../../tests/test_api/test_llm_startup_readiness.py) |

### 学习与检索索引

处理模块 [app/api/learning.py](../../app/api/learning.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/api/v1/learning/stats` | [learning_stats](../../app/api/learning.py#L206) | 系统 | 允许 | — | 汇总学习状态<br>`total_queries, total_feedback, avg_rating` | 已验 [T22](../../tests/test_api/test_learning_api.py) |
| GET `/api/v1/learning/query-pairs` | [query_pairs](../../app/api/learning.py#L274) | 系统 | 允许 | 查询 `limit?, domain?` | 查询历史问句与 SQL<br>`pairs, total` | 已验进程回退 [T19](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/learning/rule-candidates` | [rule_candidates](../../app/api/learning.py#L315) | 系统 | 允许 | 查询 `status?` | 列出候选规则<br>`candidates, total` | 已验 [T23](../../tests/test_api/test_query_rules.py) |
| POST `/api/v1/learning/rule-candidates/review` | [review_rule_candidate](../../app/api/learning.py#L360) | 系统 | 维护 | 查询 `rule_id, action?` | 审批或拒绝候选规则<br>`status, persisted, message` | 已验本地规则持久化 [T24](../../tests/test_api/test_query_rules.py) |
| GET `/api/v1/learning/quality` | [quality_trends](../../app/api/learning.py#L429) | 系统 | 允许 | 查询 `days?` | 按本机日历日获取评分趋势，非法天数 422，评分读取失败 503<br>`trends, days, summary` | [冷启动与窗口回归](../../tests/test_api/test_learning_api.py)及进程回退 [T19](../../tests/test_api/test_api_surface.py) |
| POST `/api/v1/learning/rag/refresh` | [refresh_rag_index](../../app/api/learning.py#L476) | 系统 | 维护 | 查询 `db_id?` | 触发 Schema 索引刷新<br>`status, count 或 db_id, failed` | 已验故障降级 [T25](../../tests/test_rag/test_effective_settings.py) |
| GET `/api/v1/learning/rag/stats` | [rag_stats](../../app/api/learning.py#L506) | 系统 | 允许 | — | 查看索引统计<br>`status, schema, metrics, documents` | 已验缺少引擎 [T19](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/learning/rag/status` | [rag_status](../../app/api/learning.py#L525) | 系统 | 允许 | — | 查看索引刷新与信任状态<br>`status, schema_index` | 已验 [T26](../../tests/test_rag/test_engine_startup.py) |
| POST `/api/v1/learning/rag/clear` | [clear_rag_index](../../app/api/learning.py#L542) | 系统 | 维护 | 对象 `scope?` | 按范围清除索引<br>`status, scope, cleared` | 已验 [T27](../../tests/test_rag/test_schema_maintenance.py) |
| POST `/api/v1/learning/rag/schema/{db_id}/clear` | [clear_schema_database_index](../../app/api/learning.py#L628) | 系统 | 维护 | — | 仅清除指定数据库的 Schema 索引<br>`status, db_id, removed` | 已验 [T28](../../tests/test_rag/test_schema_maintenance.py) |

### MCP 本地服务管理

处理模块 [app/api/mcp_api.py](../../app/api/mcp_api.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/api/v1/mcp/servers` | [list_mcp_servers](../../app/api/mcp_api.py#L137) | 系统 | 允许 | — | 列出本地服务目录<br>`servers, total, scope, configuration_read_only` | 已验 [T29](../../tests/test_api/test_mcp_catalog.py) |
| GET `/api/v1/mcp/servers/{name}` | [get_mcp_server](../../app/api/mcp_api.py#L149) | 系统 | 允许 | — | 查看登记详情<br>`enabled, kind, tools, resources` | 已验 [T30](../../tests/test_api/test_mcp_catalog.py) |
| POST `/api/v1/mcp/servers/register` | [register_mcp_server](../../app/api/mcp_api.py#L161) | 系统 | 维护 | `RegisterServerRequest` | 登记外部服务元数据<br>`201 name, registration_scope` | 已验进程登记 [T29](../../tests/test_api/test_mcp_catalog.py) |
| DELETE `/api/v1/mcp/servers/{name}` | [remove_mcp_server](../../app/api/mcp_api.py#L182) | 系统 | 维护 | — | 移除外部登记<br>`status, name` | 已验 [T29](../../tests/test_api/test_mcp_catalog.py) |
| POST `/api/v1/mcp/servers/{name}/stop` | [stop_mcp_server](../../app/api/mcp_api.py#L211) | 系统 | 维护 | — | 停用本地能力<br>`status, enabled, stopped_at` | 已验 [T30](../../tests/test_api/test_mcp_catalog.py) |
| POST `/api/v1/mcp/servers/{name}/start` | [start_mcp_server](../../app/api/mcp_api.py#L216) | 系统 | 维护 | — | 启用本地能力<br>`status, enabled, started_at` | 已验 [T30](../../tests/test_api/test_mcp_catalog.py) |
| GET `/api/v1/mcp/servers/{name}/tools` | [list_mcp_server_tools](../../app/api/mcp_api.py#L221) | 系统 | 允许 | — | 发现工具及输入定义<br>`tools, total` | 已验 [T30](../../tests/test_api/test_mcp_catalog.py) |
| GET `/api/v1/mcp/servers/{name}/resources` | [list_mcp_server_resources](../../app/api/mcp_api.py#L227) | 系统 | 允许 | — | 发现资源和模板<br>`resources, total` | 已验 [T30](../../tests/test_api/test_mcp_catalog.py) |
| POST `/api/v1/mcp/tools/{tool_id}/call` | [call_mcp_tool](../../app/api/mcp_api.py#L252) | 系统 | 维护 | `CallToolRequest` | 调用已绑定的本地工具<br>`status, tool, result` | 部分实现，已验已绑定能力 [T31](../../tests/test_api/test_mcp_catalog.py) |
| GET `/api/v1/mcp/resources/{resource_uri:path}` | [read_mcp_resource](../../app/api/mcp_api.py#L287) | 系统 | 允许 | — | 读取本地资源<br>`status, uri, content` | 部分实现，已验已绑定能力 [T31](../../tests/test_api/test_mcp_catalog.py) |
| POST `/api/v1/mcp/servers/{name}/health` | [check_mcp_server_health](../../app/api/mcp_api.py#L307) | 系统 | 维护 | — | 检查本地依赖<br>`status, check_scope, message, remote_checked` | 已验未探测远程 [T31](../../tests/test_api/test_mcp_catalog.py) |

### 确定性指标目录

处理模块 [app/api/metrics.py](../../app/api/metrics.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/api/v1/metrics` | [list_metrics](../../app/api/metrics.py#L14) | 系统、租户 | 允许 | 查询 `domain, database` | 发现已配置的业务指标<br>`version, metrics` | 已验 [T32](../../tests/test_api/test_metric_discovery.py) |

### 自然语言查询、直接执行、会话与审计

处理模块 [app/api/query.py](../../app/api/query.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| POST `/api/v1/query` | [submit_query](../../app/api/query.py#L428) | 系统、租户 | 允许 | `QueryRequest` | 提交自然语言或指标查询<br>`QueryResponse` | 已验离线查询协议 [T33](../../tests/test_api/test_query_api.py) |
| POST `/api/v1/execute` | [execute_sql_direct](../../app/api/query.py#L464) | 系统 | 允许 | `ExecuteRequest` | 按只读策略直接执行 SQL<br>`status, dialect, columns, rows, truncated 或 errors` | 已验 [T34](../../tests/test_security/test_direct_entrypoints.py) |
| POST `/api/v1/query/generate` | [generate_only](../../app/api/query.py#L529) | 系统、租户 | 允许 | `QueryRequest` | 仅生成候选 SQL<br>`QueryResponse` | 已验离线生成协议 [T35](../../tests/test_api/test_query_api.py) |
| POST `/api/v1/query/stream` | [submit_query_stream](../../app/api/query.py#L558) | 系统、租户 | 允许 | `QueryRequest` | 流式执行固定计划<br>`text/event-stream` | 已验断流与准入释放 [T36](../../tests/test_api/test_session_stream_boundaries.py) |
| GET `/api/v1/sessions/{session_id}` | [get_session](../../app/api/query.py#L751) | 系统、租户 | 允许 | — | 读取会话详情<br>`session, session.turns` | 已验 [T37](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/sessions/{session_id}/versions` | [get_session_versions](../../app/api/query.py#L764) | 系统、租户 | 允许 | — | 查看会话 SQL 版本<br>`versions, total` | 已验生成后读取 [T37](../../tests/test_api/test_api_surface.py) |
| POST `/api/v1/sessions/{session_id}/versions/{version_number}/rollback` | [rollback_to_version](../../app/api/query.py#L818) | 系统 | 允许 | — | 追加回滚版本<br>`rolled_back_to, new_version` | 已验 [T38](../../tests/test_api/test_session_stream_boundaries.py) |
| GET `/api/v1/sessions/{session_id}/versions/diff` | [diff_versions](../../app/api/query.py#L869) | 系统、租户 | 允许 | 查询 `v1, v2` | 比较两个 SQL 版本<br>`similarity, unified_diff, structured_diff` | 已验 [T38](../../tests/test_api/test_session_stream_boundaries.py) |
| POST `/api/v1/sessions/{session_id}/versions/{version_number}/branch` | [branch_from_version](../../app/api/query.py#L946) | 系统 | 允许 | 对象 `edited_sql?` | 从既有版本分支<br>`branched_from, new_version` | 已验 [T38](../../tests/test_api/test_session_stream_boundaries.py) |
| POST `/api/v1/query/explain` | [explain_sql_alias](../../app/api/query.py#L1014) | 系统、租户 | 允许 | `SQLRequest` | 分析 SQL 结构的兼容入口<br>`tables, joins, plan_text` | 已验请求校验 [T39](../../tests/test_api/test_sql_utility_boundaries.py) |
| POST `/api/v1/query/candidates` | [candidates_alias](../../app/api/query.py#L1020) | 系统、租户 | 允许 | `QueryRequest` | 生成候选的兼容入口<br>`QueryResponse` | 已验离线生成和会话记录 [T37](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/usage-audits/{query_id}` | [read_usage_audit](../../app/api/query.py#L1026) | 系统 | 允许 | — | 按查询 ID 读取用量审计<br>`审计记录或 404/503` | 已验授权和错误分支 [T40](../../tests/test_llm/test_usage_audit.py) |

### 数据库与 Schema

处理模块 [app/api/schema.py](../../app/api/schema.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/api/v1/databases` | [list_databases](../../app/api/schema.py#L34) | 系统、租户 | 允许 | — | 列出当前作用域的连接<br>`databases` | 已验SQLite [T41](../../tests/test_api/test_api_surface.py) |
| POST `/api/v1/databases/test` | [test_connection](../../app/api/schema.py#L53) | 系统 | 维护 | 对象 `db_type, config` | 临时测试指定驱动<br>`status, message, catalogs 可选` | 已验SQLite [T41](../../tests/test_api/test_api_surface.py) |
| POST `/api/v1/databases/connect` | [connect_database](../../app/api/schema.py#L108) | 系统 | 维护 | 对象 `db_type, config, alias?` | 建立查询连接并调度索引<br>`status, db_id, database_name` | 已验SQLite [T41](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/schema/{db_id}` | [get_schema](../../app/api/schema.py#L175) | 系统、租户 | 允许 | — | 提取 Schema 快照<br>`tables, table_count` | 已验SQLite [T42](../../tests/test_api/test_schema_api.py) |
| POST `/api/v1/schema/{db_id}/refresh` | [refresh_schema](../../app/api/schema.py#L223) | 系统 | 维护 | — | 刷新快照与索引<br>`tables, rag_indexed, warnings` | 已验SQLite [T43](../../tests/test_api/test_schema_api.py) |
| GET `/api/v1/schema/{db_id}/search` | [search_schema](../../app/api/schema.py#L275) | 系统 | 允许 | 查询 `q, search_tables?, search_columns?, search_comments?, limit?` | 搜索表名和字段<br>`results, total_matches, truncated` | 已验SQLite [T44](../../tests/test_api/test_schema_api.py) |
| DELETE `/api/v1/databases/{db_id}` | [disconnect_database](../../app/api/schema.py#L349) | 系统 | 维护 | — | 断开连接并报告索引状态<br>`db_id, rag_index_cleared, warnings` | 已验SQLite [T41](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/databases/{db_id}/catalogs` | [list_catalogs](../../app/api/schema.py#L398) | 系统 | 允许 | — | 列出数据库目录<br>`catalogs, current_database, count` | 已验SQLite [T41](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/schema/{db_id}/pii-summary` | [get_pii_summary](../../app/api/schema.py#L449) | 系统 | 允许 | — | 汇总敏感字段标记<br>`total_pii_columns, by_type, tables` | 已验SQLite [T41](../../tests/test_api/test_api_surface.py) |

### SQL 工具

处理模块 [app/api/sql_utils.py](../../app/api/sql_utils.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| POST `/api/v1/sql/explain` | [explain_sql](../../app/api/sql_utils.py#L53) | 系统 | 允许 | `SQLRequest` | 静态分析语句结构<br>`tables, joins, plan_text` | 已验 [T45](../../tests/test_api/test_sql_utility_boundaries.py) |
| POST `/api/v1/sql/translate` | [translate_sql](../../app/api/sql_utils.py#L111) | 系统 | 允许 | `SQLRequest` | 跨方言翻译<br>`translated_sql, source_dialect, target_dialect` | 已验 [T45](../../tests/test_api/test_sql_utility_boundaries.py) |
| POST `/api/v1/sql/format` | [format_sql](../../app/api/sql_utils.py#L135) | 系统 | 允许 | `SQLRequest` | 格式化单条语句<br>`formatted_sql, source_sql` | 已验 [T45](../../tests/test_api/test_sql_utility_boundaries.py) |
| POST `/api/v1/sql/validate` | [validate_sql](../../app/api/sql_utils.py#L151) | 系统 | 允许 | `SQLRequest` | 校验语法和只读策略<br>`status, syntax_ok, read_only, errors` | 已验 [T46](../../tests/test_api/test_sql_utility_boundaries.py) |

### 子代理

处理模块 [app/api/subagents.py](../../app/api/subagents.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| POST `/api/v1/subagents/{name}/query` | [query_subagent](../../app/api/subagents.py#L79) | 系统、租户 | 允许 | `SubagentQueryRequest` | 运行有作用域的子代理查询<br>`data, trace_id, execution_backend` | 已验 [T47](../../tests/test_api/test_subagent_workflow.py) |
| GET `/api/v1/subagents` | [list_subagents](../../app/api/subagents.py#L128) | 系统、租户 | 允许 | — | 列出可访问的子代理<br>`subagents, total` | 已验 [T48](../../tests/test_api/test_subagent_workflow.py) |
| GET `/api/v1/subagents/{name}` | [get_subagent](../../app/api/subagents.py#L155) | 系统、租户 | 允许 | — | 查看子代理公开详情<br>`subagent` | 已验 [T48](../../tests/test_api/test_subagent_workflow.py) |

### 工作流管理

处理模块 [app/api/workflows.py](../../app/api/workflows.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/api/v1/workflows` | [list_workflows](../../app/api/workflows.py#L106) | 系统 | 允许 | — | 列出计划及可执行性<br>`plans, total, categories` | 已验 [T49](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/workflows/stats` | [workflow_stats](../../app/api/workflows.py#L124) | 系统 | 允许 | — | 汇总近期工作流运行<br>`total_executions, success_rate` | 已验 [T49](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/workflows/traces` | [workflow_traces](../../app/api/workflows.py#L145) | 系统 | 允许 | 查询 `limit?, plan?` | 读取近期工作流记录<br>`traces, total` | 已验 [T49](../../tests/test_api/test_api_surface.py) |
| GET `/api/v1/workflows/{workflow_id}/history` | [workflow_history](../../app/api/workflows.py#L153) | 系统 | 允许 | 查询 `limit?` | 按计划前缀读取历史<br>`workflow_id, traces, total` | 已验 [T49](../../tests/test_api/test_api_surface.py) |
| POST `/api/v1/workflows/custom` | [create_custom_workflow](../../app/api/workflows.py#L167) | 系统 | 维护 | 对象 `id, name?, description?, node_order?, category?` | 登记进程内自定义模板<br>`201 workflow.query_executable=false` | 部分实现，已验仅在进程内登记 [T49](../../tests/test_api/test_api_surface.py) |
| POST `/api/v1/workflows/simulate` | [simulate_routing](../../app/api/workflows.py#L201) | 系统 | 维护 | 对象 `nl_text, domain?` | 模拟计划选择<br>`selected_workflow, actual_query_plan, reason` | 已验 [T50](../../tests/test_api/test_plan_execution.py) |

### 设置

处理模块 [app/api/settings.py](../../app/api/settings.py)。

| 方法与路径 | 处理函数 | 身份 | 共享 | 请求 | 功能与主要返回 | 专项验证 |
|---|---|---|---|---|---|---|
| GET `/api/v1/settings` | [get_all_settings](../../app/api/settings.py#L236) | 系统 | 允许 | — | 读取脱敏配置总览<br>`llm, harness, database, rag` | 已验 [T51](../../tests/test_api/test_database_settings.py) |
| GET `/api/v1/settings/llm` | [get_llm_settings](../../app/api/settings.py#L519) | 系统、租户 | 允许 | — | 读取模型配置<br>`providers, default_model` | 已验 [T52](../../tests/test_api/test_settings_llm.py) |
| PUT `/api/v1/settings/llm` | [update_llm_settings](../../app/api/settings.py#L530) | 系统、租户 | 维护 | `LLMSettingsUpdate` | 更新模型配置<br>`配置、持久化和运行时状态` | 已验 [T53](../../tests/test_api/test_settings_llm.py) |
| GET `/api/v1/settings/harness` | [get_harness_settings](../../app/api/settings.py#L551) | 系统 | 允许 | — | 读取生效的 Harness 约束<br>`mode, editable_fields, limits` | 已验 [T54](../../tests/test_api/test_harness_settings.py) |
| PUT `/api/v1/settings/harness` | [update_harness_settings](../../app/api/settings.py#L576) | 系统 | 维护 | — | 拒绝未接线的约束写入<br>`409 HARNESS_SETTINGS_READ_ONLY` | 已验只读 [T55](../../tests/test_api/test_harness_settings.py) |
| GET `/api/v1/settings/database` | [get_database_settings](../../app/api/settings.py#L588) | 系统 | 允许 | — | 读取数据库能力快照<br>`mode, editable_fields, connectors` | 已验 [T56](../../tests/test_api/test_database_settings.py) |
| PUT `/api/v1/settings/database` | [update_database_settings](../../app/api/settings.py#L613) | 系统 | 维护 | — | 拒绝未接线的数据库偏好写入<br>`409 DATABASE_SETTINGS_READ_ONLY` | 已验只读 [T57](../../tests/test_api/test_database_settings.py) |
| GET `/api/v1/settings/rag` | [get_rag_settings](../../app/api/settings.py#L625) | 系统 | 允许 | — | 读取 RAG 配置与运行状态<br>`status, 配置来源和生效值` | 已验 [T58](../../tests/test_rag/test_effective_settings.py) |
| PUT `/api/v1/settings/rag` | [update_rag_settings](../../app/api/settings.py#L636) | 系统 | 维护 | `RagSettingsUpdate` | 更新融合权重<br>`runtime_applied, persistence` | 已验 [T59](../../tests/test_rag/test_effective_settings.py) |
| GET `/api/v1/settings/available-models` | [get_available_models](../../app/api/settings.py#L730) | 系统、租户 | 允许 | — | 列出模型及可用标记<br>`models, total, default` | 已验 [T37](../../tests/test_api/test_api_surface.py) |
| DELETE `/api/v1/settings/llm/providers/{provider_name}` | [delete_llm_provider](../../app/api/settings.py#L805) | 系统、租户 | 维护 | — | 删除指定模型提供商<br>`provider, 配置与持久化状态` | 已验 [T60](../../tests/test_api/test_llm_persistence.py) |

## 查询与 SSE 约定

`POST /api/v1/query/stream` 接收与 `POST /api/v1/query` 相同的 `QueryRequest`。客户端通过支持 POST 和 Bearer 请求头的流式客户端读取 `text/event-stream`。每帧包含 `event` 行和 JSON 格式的 `data` 行，以空行结束。事件由[查询服务](../../app/workflow/query_service.py)和[响应处理器](../../app/api/query.py)产生。阶段是否出现取决于固定计划和跳过条件，多数据库或重试可能重复某一阶段。

| 事件 | 主要字段和含义 |
|---|---|
| `workflow_start` | `query_id`、`session_id`、`workflow_id`、`plan_id`、`stages` 标识已选计划 |
| `stage` | `stage`、`status`、`skipped`、`db_id`、`duration_ms`、`attempt` 记录节点生命周期 |
| `parse` | `language`、`intent`、`confidence` |
| `schema` | Schema Linking 输出。没有可用目标时查看告警和降级状态 |
| `sql` | `primary_sql`、`db_id`。表示候选产出，仍需检查校验和执行结果 |
| `validation` | 校验节点的结构化报告 |
| `execution` | `db_id` 和执行节点结果。仅在执行成功且未跳过时产生 |
| `error` | `code` 与 `message`。工作流失败可先发 `WORKFLOW_FAILED` 再发 `done`，超时和基础设施异常可能只有错误帧 |
| `done` | 完整 `QueryResponse`。依据 `status`、`errors`、`execution` 判断是否已执行成功 |

- 默认计划 `request_query`，`execute=false`。`plan_id` 或 `auto_plan` 选择受支持的固定模板。`num_candidates` 限 1 到 5。`validate` 同时兼容 `run_validation`。`generate` 与 `candidates` 路径关闭执行、校验和 Schema Linking。
- 请求体校验和授权失败可在开流前返回普通 HTTP 错误。开流后的失败通过事件报告。JSON 查询的超时返回 504，容量不足返回 503，会话版本冲突返回 409。自动重试可能重复执行，客户端应等待用户明确操作。
- [断流回归](../../tests/test_api/test_session_stream_boundaries.py) 覆盖 ASGI 2.3 的 `http.disconnect` 和 2.4 的写出异常，包括队列积压。生产任务被取消并等待完成，准入和会话锁随之释放。[协议测试](../../tests/test_api/test_query_contract.py) 检查 JSON、SSE 与 MCP 的一致性。
- `POST /api/v1/execute` 是直接只读入口，行数取请求、部署和当前权限配置的最小值。`POST /api/v1/sql/explain` 与 `POST /api/v1/query/explain` 仅分析语法树。FastMCP 的 `explain_sql` 会在已连接数据库运行非 ANALYZE 的 EXPLAIN，沿用直接执行权限。

## 页面和框架入口

以下 10 个路径位于 OpenAPI 操作表之外。页面壳和公开头像可匿名读取，业务数据仍受上文授权检查。

| 方法与路径 | 实现 | 验证和边界 |
|---|---|---|
| GET、HEAD `/openapi.json` | [create_app](../../app/api/__init__.py) 的 FastAPI 默认处理器 | [模式检查](../../tests/test_api/test_query_api.py) |
| GET、HEAD `/docs` | FastAPI Swagger UI | [文档请求](../../tests/test_api/test_query_api.py)，不包含在线脚本加载验收 |
| GET、HEAD `/docs/oauth2-redirect` | FastAPI 自动挂载的文档辅助页 | 路由已核对，未启用独立 OAuth 登录流程 |
| GET、HEAD `/redoc` | FastAPI ReDoc | 路由已核对 |
| GET `/` | [landing_page](../../app/api/frontend.py) | 首页 |
| GET `/login` | [login_page](../../app/api/frontend.py) | 账户表单页 |
| GET `/register` | [login_page](../../app/api/frontend.py) | 账户表单页的注册入口 |
| GET `/workspace` | [workspace_page](../../app/api/frontend.py) | 工作区页面 |
| GET、HEAD `/assets/{filename:path}` | [FrontendAssets](../../app/api/frontend.py) | 有构建时挂载静态目录。缺失时仅注册 GET 兜底并返回 404 |
| GET `/avatars/{filename}` | [avatar_file](../../app/api/__init__.py) 和 [load_avatar](../../app/auth/avatars.py) | 合法旧头像可读，非法名称、越界路径和异常内容返回 404 |

[页面资源回归](../../tests/test_api/test_frontend_delivery.py) 验证已构建与未构建分支。页面缺少资源或清单返回 503 `FRONTEND_NOT_BUILT`。静态指纹资源可长期缓存，稳定文件名要求重新验证。公开头像由独立路由返回实际 MIME、`nosniff` 与沙箱内容安全策略。

## 独立 FastMCP 服务

[create_nl2sql_server](../../app/mcp/fastmcp_server.py) 实例的 `list_tools()`、`list_resources()`、`list_resource_templates()` 分别发现 **9 个工具、3 个固定资源、1 个资源模板**。工厂默认绑定回环地址和端口 8090。仅创建 FastAPI 应用不会启动这个独立监听器。

| 传输 | 入口 | 授权与验证 |
|---|---|---|
| Streamable HTTP | 默认 `/mcp`，通过 SDK 进行初始化、调用与会话管理 | [OperatorHTTPMiddleware](../../app/mcp/access.py) 在派发前检查 Bearer 和账号当前状态，绑定租户、用户与令牌版本 |
| 旧版 SSE | GET `/sse` 建立流，向 SDK 下发的 `/messages/` 地址 POST JSON-RPC | 与 Streamable HTTP 使用同一鉴权与启动检查。这里的消息属于 MCP 协议，与查询 SSE 的事件格式分开 |
| stdio | 宿主启动的受信任本地进程，通过标准输入输出交换协议消息 | 常规工具沿用进程权限，指标工具要求显式本地信任，子代理仅接受已鉴权 HTTP 请求 |

[HTTP 协议回归](../../tests/test_mcp/test_fastmcp_server.py) 检查匿名、账号、跨租户访问、实际 SQLite 查询与资源读取。[本地指标进程回归](../../tests/test_mcp/test_metric_stdio.py) 及 [网络验收](../../tests/real_db/test_metric_mcp_network.py) 是独立验证入口。实际端口与会话生命周期受 SDK 启动参数控制。

### 对外工具

表内“管理员”指通过 MCP 的系统或已开通租户管理员身份检查。HTTP 上下文设置当前租户。MCP 独立派发采用工具自身的约束，REST 路径白名单只在 REST 路由上应用。表中“本地”指受信任宿主进程，用户提交的服务地址不会自动获得这项权限。

| 工具 | 输入要点 | 处理入口、结果与限制 | 验证入口 |
|---|---|---|---|
| `nl_query` | `nl_text, domain?, db_id?` | [nl_query](../../app/mcp/fastmcp_server.py) 复用查询服务，申请执行一个候选。返回 SQL、列、行和审计摘要，传输投影最多 100 行 | [脚本模型与 SQLite](../../tests/test_mcp/test_fastmcp_server.py) |
| `explain_sql` | `sql, db_id?` | [explain_sql](../../app/mcp/fastmcp_server.py) 返回 `raw_plan, analysis, truncated`。读授权拒绝返回 `SQL_PERMISSION_DENIED` 和 403 语义 | [权限、截断](../../tests/test_security/test_direct_entrypoints.py) |
| `translate_sql` | `sql, source_dialect?, target_dialect` | [translate_sql](../../app/mcp/fastmcp_server.py) 自动推断或指定源方言。缺少目标、解析失败和多语句返回错误 | [单语句检查](../../tests/test_api/test_sql_utility_boundaries.py) |
| `validate_sql` | `sql, db_id?` | [validate_sql](../../app/mcp/fastmcp_server.py) 检查只读策略和语法。传入数据库后检查 Schema。返回 `valid, errors, error_count` | [未知库与表](../../tests/test_mcp/test_fastmcp_server.py) |
| `search_schema` | `keywords, db_id?` | [search_schema](../../app/mcp/fastmcp_server.py) 匹配表名和列名，返回 `tables, columns, total_matches` | [关键词检索](../../tests/test_mcp/test_fastmcp_server.py) |
| `list_metrics` | `domain, db_id` | [list_metrics](../../app/mcp/metric_tools.py) 仅返回指定绑定的指标与目录版本。管理员或显式信任的本地宿主 | [指标授权](../../tests/test_mcp/test_metric_tools.py) |
| `metric_query` | `domain, db_id, metrics, metric_catalog_version`，可选维度、过滤、粒度和 `execute` | [metric_query](../../app/mcp/metric_tools.py) 走固定指标计划，无模型调用。默认不执行。管理员或显式信任的本地宿主 | [指标目录和实际执行](../../tests/test_mcp/test_metric_stdio.py) |
| `list_subagents` | 无 | [list_scoped](../../app/mcp/subagent_tools.py) 仅列出当前管理员可见的子代理，要求 HTTP | [授权过滤](../../tests/test_api/test_subagent_workflow.py) |
| `subagent_query` | `name, nl_text`，可选数据库、执行标志和指标参数 | [query_scoped](../../app/mcp/subagent_tools.py) 复用 REST 子代理范围限制和工作流，要求 HTTP | [租户隔离和工作流](../../tests/test_api/test_subagent_workflow.py) |

常规工具和资源在 HTTP 上要求管理员身份，在本地进程中可直接调用。`trust_local_metric_tools=True` 只影响指标工具的本地调用。它不会放宽 HTTP 身份检查，也不会开启本地子代理工具。

### 对外资源

| URI 或模板 | 实现与返回 | 验证和限制 |
|---|---|---|
| `nlsql://schema/{db_id}` | [get_schema](../../app/mcp/fastmcp_server.py) 返回指定已连接数据库的表名、列名和类型 | [SQLite 资源读取](../../tests/test_mcp/test_fastmcp_server.py) |
| `nlsql://domains/` | [get_domains](../../app/mcp/fastmcp_server.py) 根据作用域返回租户目录或本地 YAML 名称、相对路径 | 已验证注册与 HTTP 授权。默认目录不返回整份规则文件 |
| `nlsql://nodes/` | [get_nodes](../../app/mcp/fastmcp_server.py) 返回当前进程已注册节点名、说明和类型 | 已验证注册与 HTTP 授权，内容取决于宿主初始化 |
| `nlsql://workflows/` | [get_workflows](../../app/mcp/fastmcp_server.py) 返回可加载计划与节点定义 | [节点序列化](../../tests/test_mcp/test_fastmcp_server.py)。计划可加载仍需另查查询可执行性 |

## 工作台 MCP 本地目录

[目录初始化](../../app/bootstrap.py) 注册下列 4 组描述，端口是登记元数据。核对 [本地绑定](../../app/mcp/local_catalog.py) 后，16 个工具中 7 个有处理器，8 个资源模板中 7 个有处理器。其中的 `search_schema` 等工具与独立 FastMCP 工具属于不同入口。工作台通过 [mcp_api.py](../../app/api/mcp_api.py) 直接调用受信任的本地处理器。

- 只有系统管理员可访问这一组 REST 操作。`GET /mcp/servers` 在 API 前缀下返回 `scope=local_catalog` 和 `configuration_read_only`。空目录返回空数组。`kind`、`enabled` 和 `catalog_status` 分别表示来源、启停和登记状态。旧列表字段 `running/stopped` 仅供兼容。
- `POST /mcp/servers/{name}/health` 可在 HTTP 200 响应中返回 `active`、`inactive` 或 `error`。判断时读取 `message`、`check_scope=local_catalog` 与 `remote_checked=false`。这个检查不拨号、不触发嵌入推理，也不探测远端数据库。
- 外部登记只保留当前进程的元数据。启停通过同目录临时文件原子替换 `data/mcp_stopped_servers.json`。状态损坏或无法保存返回 503。停用的服务拒绝调用，返回 409。未注册的能力返回 404。已声明但无本地绑定返回 501。重复匹配的工具或资源返回 409。停用和启用只影响此目录。
- 工具调用使用 `POST /api/v1/mcp/tools/{tool_id}/call` 和 `{"arguments":{...}}`。资源通过 `GET /api/v1/mcp/resources/{resource_uri:path}` 读取，替换模板中的每个变量，完整匹配 URI。外部登记即使使用相同的服务类型也无法取得内置处理器。

| 内置登记和定义 | 本地依赖检查 | 验证范围 |
|---|---|---|
| [Database MCP Server](../../app/mcp/servers/db_server.py) 8081 | 当前作用域已登记数据库连接 | [SQLite 工具、资源、读权限和启停](../../tests/test_api/test_mcp_catalog.py) |
| [Knowledge MCP Server](../../app/mcp/servers/knowledge_server.py) 8082 | 当前领域目录非空 | [术语表与查词](../../tests/test_api/test_mcp_catalog.py) |
| [Vector MCP Server](../../app/mcp/servers/vector_server.py) 8083 | 本地 RAG 引擎已初始化 | [引擎不可用与未绑定操作](../../tests/test_api/test_mcp_catalog.py) |
| [Learning MCP Server](../../app/mcp/servers/learning_server.py) 8084 | 本地反馈库可以读取 | [隔离 SQLite 学习库的分域读取和参数边界](../../tests/test_api/test_mcp_catalog.py) |

### 内置工具逐项核对

| 登记 | 工具 | 主要输入 | 真实能力与状态 |
|---|---|---|---|
| 数据库 | `execute_read_query` | `sql, db_id?, max_rows?` | 已绑定 `_execute`，复用直接 SQL 只读校验与限额 |
| 数据库 | `list_tables` | `db_id?` | 已绑定 `_tables`，返回表名清单 |
| 数据库 | `describe_table` | `table_name, db_id?` | 已绑定 `_table`，返回指定表的实际元数据 |
| 数据库 | `search_schema` | `keywords, db_id?, mode?` | 已绑定 `_search`，仅支持 `keyword` |
| 知识 | `lookup_term` | `term, domain?` | 已绑定 `_lookup`，按中文或英文词条名称匹配 |
| 知识 | `search_terms` | `query_text, domain?, threshold?` | 已声明，未绑定 |
| 知识 | `match_rules` | `query_text, domain?, threshold?` | 已声明，未绑定 |
| 向量 | `hybrid_search` | `query_text` 和检索范围、融合参数 | 已声明，未绑定 |
| 向量 | `knn_search` | `query_text, namespace?, top_k?, filter_expr?` | 已声明，未绑定 |
| 向量 | `refresh_index` | `namespace?, full_rebuild?` | 已声明，未绑定。索引维护使用受控 REST 入口 |
| 学习 | `list_feedback` | `domain?, min_rating?, limit?` | 已绑定 `_feedback`，最多 100 条本地反馈 |
| 学习 | `get_feedback_stats` | `domain?` | 已绑定 `handle_get_feedback_stats` |
| 学习 | `extract_rules` | `domain?, window_days?` | 已声明，未绑定 |
| 学习 | `list_candidate_rules` | `domain?, status?` | 已声明，未绑定 |
| 学习 | `approve_rule` | `rule_id` | 已声明，未绑定。实际审核通过 REST 学习入口 |
| 学习 | `get_evolution_stats` | 无 | 已声明，未绑定 |

### 内置资源逐项核对

| 登记 | 资源模板 | 处理入口与状态 |
|---|---|---|
| 数据库 | `schemas://{db_id}/tables` | `_tables` 返回真实表名 |
| 数据库 | `schemas://{db_id}/tables/{table}` | `_table_resource` 返回指定表详情 |
| 知识 | `glossary://{domain}/terms` | `_terms` 读取领域术语 |
| 知识 | `rules://{domain}/` | `_rules` 读取领域业务规则 |
| 向量 | `embeddings://{store}/` | `_stats` 读取 `schema`、`metrics` 或 `documents` 的索引统计 |
| 学习 | `feedback://{domain}/recent` | `_feedback` 读取最近反馈 |
| 学习 | `feedback://{domain}/stats` | `handle_get_feedback_stats` 读取领域反馈统计 |
| 学习 | `rules://{domain}/candidates` | 已声明，未绑定 |

### 作为 MCP 客户端

可信宿主使用 [MCPClientManager](../../app/mcp/fastmcp_client.py) 注册配置，[传输工厂](../../app/mcp/transport.py) 支持 SSE 和 stdio。`connect` 等待协议初始化，成功后可以发现工具、读取资源、调用工具或取得提示。连接期间由同一任务持有传输与会话上下文。调用失败不会自动重放。替换或移除活动连接前先执行 `disconnect`，应用关闭时调用 `disconnect_all`。

[客户端生命周期测试](../../tests/test_mcp/test_client_lifetime.py) 使用独立本地进程完成两轮发现、调用、无效输入、资源、提示和释放，另测连接超时、异常脱敏与取消。此验证不包含第三方服务连通性。

## 请求与响应字段索引

以下字段由 OpenAPI 模型导出。问号表示在模式中非必填。指标、子代理和提供商配置还会执行依赖上下文的校验，不能仅依据字段是否可省略判断请求能否执行。通用字典体已在路由表直接列出。头像使用 `multipart/form-data` 的 `file` 部件，注册额外要求邀请码请求头。

| 模型 | 字段 |
|---|---|
| `CallToolRequest` | `arguments?` |
| `CandidateResult` | `id`、`sql_text`、`confidence`、`evidence?`、`generation_mode`、`dialect?`、`database_name?`、`db_id?`、`validation?`、`execution?`、`generation_source?`、`finish_reason?` |
| `ChangePasswordRequest` | `old_password`、`new_password` |
| `DeleteAccountRequest` | `password` |
| `DetectRequest` | `query_text` |
| `DocumentUploadRequest` | `doc_id?`、`title`、`content`、`content_type?`、`domain?`、`language?`、`keywords?` |
| `DomainCreateRequest` | `name`、`label_zh?`、`label_en?`、`description_zh?`、`description_en?`、`databases?`、`keywords?`、`timezone?`、`currency?` |
| `DomainUpdateRequest` | `label_zh?`、`label_en?`、`description_zh?`、`description_en?`、`databases?`、`keywords?`、`timezone?`、`currency?` |
| `ExecuteRequest` | `sql`、`database?`、`dialect?`、`max_rows?` |
| `FeedbackRequest` | `query_id?`、`session_id?`、`nl_input?`、`sql_generated?`、`sql_final?`、`rating?`、`feedback_text?`、`domain?` |
| `LLMProviderUpdate` | `enabled?`、`api_key?`、`base_url?`、`models?` |
| `LLMSettingsUpdate` | `default_model?`、`fallback_model?`、`max_tokens?`、`providers?` |
| `LoginRequest` | `email`、`password` |
| `QueryRequest` | `nl_text`、`session_id?`、`domain?`、`database?`、`dialect?`、`schema_ddl?`、`schema_notes?`、`num_candidates?`、`execute?`、`validate?`、`link_schema?`、`model?`、`plan_id?`、`auto_plan?`、`metrics?`、`metric_catalog_version?`、`metric_dimensions?`、`metric_filters?`、`metric_grain?` |
| `QueryResponse` | `query_id`、`session_id?`、`status?`、`plan_id?`、`workflow_ids?`、`llm_calls?`、`llm_usage?`、`llm_audit?`、`nl_text`、`language?`、`intent?`、`confidence?`、`candidates?`、`primary_sql?`、`validation?`、`linked_tables?`、`linked_columns?`、`execution?`、`plan_output?`、`plan_selection?`、`applied_rules?`、`errors?`、`warnings?`、`source?`、`source_note?` |
| `RagSettingsUpdate` | `bm25_weight?`、`vector_weight?` |
| `RegisterRequest` | `username`、`email`、`password` |
| `RegisterServerRequest` | `name`、`server_type?`、`transport?`、`host?`、`port?`、`description?` |
| `RuleAddRequest` | `id`、`description?`、`pattern?`、`enforce?`、`sql_template?` |
| `SQLRequest` | `sql`、`dialect?`、`target_dialect?` |
| `SubagentQueryRequest` | `nl_text`、`domain?`、`database?`、`context?`、`execute?`、`num_candidates?`、`metrics?`、`metric_catalog_version?`、`metric_dimensions?`、`metric_filters?`、`metric_grain?` |
| `TermAddRequest` | `term`、`term_en?`、`description?`、`expression?`、`mapping_type?`、`table?`、`condition?`、`precision?`、`tags?` |
| `TokenResponse` | `access_token`、`token_type?`、`user` |
| `UserResponse` | `id`、`username`、`email`、`tenant_id?`、`avatar_url?`、`created_at` |

## 本轮后端变更与兼容边界

| 审查项 | 实现与验证 |
|---|---|
| SEC-001 | [栅格头像](../../app/auth/avatars.py) 限制请求体和单文件读取，文件上限 5 MiB，表单另留 64 KiB。按 PNG、JPEG、GIF、WebP 文件结构和声明尺寸检查，不解压像素。声明面积上限 3200 万像素。客户端文件名不参与存储，旧格式合法文件名继续读取。[边界测试](../../tests/test_security/test_account_boundaries.py) 覆盖格式错配、截断、超限和账号冲突清理 |
| SEC-002 | [签名配置校验](../../app/auth/security.py) 要求去除两端空白后至少 32 字符且有效期为正。REST 与两种 FastMCP HTTP 入口使用同一校验。可信 stdio 不依赖 HTTP 签名配置 |
| AUTH-001 | [账号接口](../../app/api/auth.py) 对注册、登录、改密和注销统一检查 bcrypt 的 72 字节 UTF-8 边界。超限返回 422，验证错误不回显原始请求，散列和校验在线程中运行。认证池不可用和连接中断返回 503 |
| SEC-003 | [统一直接读取](../../app/harness/direct_sql.py) 检查 `execute_read_query` 及配置声明工具，只接受明确允许，缺项、`ask`、`deny` 和异常配置均拒绝。返回真实数据库方言。直接 SQL 复用底层单语句只读策略与行数、超时约束 |
| BE-001、BE-002 | [会话键与锁](../../app/harness/session_keys.py) 绑定租户。过期记录不对外返回。所有槽位均在使用时返回 503。版本比较不再改写会话。分支、回滚与查询串行，显式历史会保留后续生成版本，达到上限后返回 409 |
| BE-003 | [存储初始化](../../app/storage/mysql_store.py) 在建表和种子数据成功后发布，失败和取消回收临时连接和候选池。保留低层 `MySQLStore.create` 供独立调用。[应用生命周期](../../app/api/__init__.py) 在启动阶段中断时也会清理后台、客户端和存储。[生命周期测试](../../tests/test_api/test_storage_lifespan.py) 覆盖失败、取消和重入 |
| SSE-001 | [响应和生产任务](../../app/api/query.py) 在正常结束、发送失败或断开连接时均会关闭迭代器并等待取消完成，无自动 SQL 重放。OpenAPI 标明成功响应为 `text/event-stream`。JSON 与 SSE 入口只在计划需要语言模型时初始化模型路由 |
| SQL-001 | [SQL 工具](../../app/api/sql_utils.py) 检查单条完整语句。解释、格式化和翻译对空白、纯注释或多语句返回 400，结构校验失败返回 422。校验接口分开报告 `syntax_ok` 和 `read_only`，语法正确的写操作仍是 `status=invalid`。静态检查不能替代目标数据库执行验证 |
| MCP-001、MCP-002 | [本地目录](../../app/mcp/local_catalog.py) 只绑定实际处理器。远端服务未探测就保留未探测标识。[客户端](../../app/mcp/fastmcp_client.py) 并发连接共享会话，关闭由持有者完成 |

### 验证编号

在安装开发依赖的隔离副本中，以 `python -m pytest -q` 后接下表节点标识运行。编号仅代表该项的验证入口，单个用例可能覆盖多个接口。`tests/real_db/` 下的节点依赖隔离的真实数据库和项目验收工具，不应直接指向用户数据库。

| 编号 | pytest 节点 |
|---|---|
| T01 | `tests/test_security/test_execution_boundary.py::test_registration_rejection` |
| T02 | `tests/real_db/test_tenant_auth_mysql.py::test_tenant_auth_mysql_migrates_and_preserves_legacy_jwt` |
| T03 | `tests/test_api/test_workspace_access.py::test_workspace_access_matches_operator_gate` |
| T04 | `tests/real_db/test_tenant_auth_mysql.py::test_tenant_auth_mysql_revokes_rest_and_existing_mcp_sessions` |
| T05 | `tests/test_security/test_account_boundaries.py::test_conflicting_account_does_not_leave_new_avatar` |
| T06 | `tests/test_api/test_document_consistency.py::test_distinct_titles_explicit_replacement_and_delete` |
| T07 | `tests/test_api/test_domains_api.py::TestListDomains::test_domains_have_required_fields` |
| T08 | `tests/test_api/test_domains_api.py::TestCreateDomain::test_create_simple_domain` |
| T09 | `tests/test_api/test_domains_api.py::TestUpdateDomain::test_update_keywords` |
| T10 | `tests/test_api/test_document_consistency.py::test_domain_index_rename_quotes_delete_and_late_embed` |
| T11 | `tests/test_api/test_domains_api.py::TestListGlossary::test_list_ecommerce_glossary` |
| T12 | `tests/test_api/test_domains_api.py::TestListRules::test_list_ecommerce_rules` |
| T13 | `tests/test_api/test_domains_api.py::TestAddGlossaryTerm::test_add_simple_term` |
| T14 | `tests/test_api/test_domain_consistency.py::test_rename_conflict` |
| T15 | `tests/test_api/test_domain_consistency.py::test_mutations_visible_to_query_and_reload` |
| T16 | `tests/test_api/test_domains_api.py::TestAddRule::test_add_simple_rule` |
| T17 | `tests/test_api/test_domains_api.py::TestDetectDomain::test_detect_ecommerce_by_keywords` |
| T18 | `tests/test_api/test_feedback_api.py::test_response_reports_process_memory_when_no_store` |
| T19 | `tests/test_api/test_api_surface.py::test_learning_projections_report_memory_and_missing_index` |
| T20 | `tests/test_api/test_frontend_delivery.py::test_real_app_mounts_frontend_but_preserves_api_when_unbuilt` |
| T21 | `tests/test_api/test_llm_startup_readiness.py::test_successful_configuration_recovers_live_readiness` |
| T22 | `tests/test_api/test_learning_api.py::test_learning_stats_normalizes_string_average_rating` |
| T23 | `tests/test_api/test_query_rules.py::test_real_feedback_approval_survives_reopen_and_stays_advisory` |
| T24 | `tests/test_api/test_query_rules.py::test_review_endpoint_persists_to_the_learned_store` |
| T25 | `tests/test_rag/test_effective_settings.py::test_manual_refresh_bypasses_ttl_and_reports_partial_failure` |
| T26 | `tests/test_rag/test_engine_startup.py::test_operator_status_and_public_readiness_have_distinct_scope` |
| T27 | `tests/test_rag/test_schema_maintenance.py::test_valid_legacy_schema_clear_remains_supported` |
| T28 | `tests/test_rag/test_schema_maintenance.py::test_operator_can_clear_only_persisted_orphan` |
| T29 | `tests/test_api/test_mcp_catalog.py::test_empty_catalog_and_metadata_registration_never_probe_remote_hosts` |
| T30 | `tests/test_api/test_mcp_catalog.py::test_durable_stop_and_start_controls_metadata_health_and_execution` |
| T31 | `tests/test_api/test_mcp_catalog.py::test_local_database_tools_and_resources_use_sqlite_and_read_policy` |
| T32 | `tests/test_api/test_metric_discovery.py::test_discover_then_execute_is_one_versioned_contract` |
| T33 | `tests/test_api/test_query_api.py::TestQueryEndpoint::test_basic_query_returns_200` |
| T34 | `tests/test_security/test_direct_entrypoints.py::test_direct_sql_and_mcp_explain_share_policy_limit` |
| T35 | `tests/test_api/test_query_api.py::TestGenerateOnlyEndpoint::test_generate_only_returns_200` |
| T36 | `tests/test_api/test_session_stream_boundaries.py::test_disconnect_drains_producer_and_releases_admission` |
| T37 | `tests/test_api/test_api_surface.py::test_candidate_alias_and_session_history_are_visible` |
| T38 | `tests/test_api/test_session_stream_boundaries.py::test_version_changes_wait_for_queries_and_preserve_following_turns` |
| T39 | `tests/test_api/test_sql_utility_boundaries.py::test_explain_alias_uses_request_schema` |
| T40 | `tests/test_llm/test_usage_audit.py::test_read_endpoint_auth_and_errors` |
| T41 | `tests/test_api/test_api_surface.py::test_registered_sqlite_catalog_and_pii_projection` |
| T42 | `tests/test_api/test_schema_api.py::TestGetSchema::test_get_schema_returns_200` |
| T43 | `tests/test_api/test_schema_api.py::TestRefreshSchema::test_refresh_returns_200` |
| T44 | `tests/test_api/test_schema_api.py::TestSearchSchema::test_search_table_name_exact` |
| T45 | `tests/test_api/test_sql_utility_boundaries.py::test_literal_semicolon_comment_and_parentheses_are_single_valid_statement` |
| T46 | `tests/test_api/test_sql_utility_boundaries.py::test_syntax_success_and_read_only_policy_are_separate` |
| T47 | `tests/test_api/test_subagent_workflow.py::test_fixed_workflow_reads_real_rows_and_persists_trace` |
| T48 | `tests/test_api/test_subagent_workflow.py::test_acl_filters_listing_details_and_execution` |
| T49 | `tests/test_api/test_api_surface.py::test_local_trace_history_and_custom_template_boundaries` |
| T50 | `tests/test_api/test_plan_execution.py::test_simulation_and_query_share_default_domain_history` |
| T51 | `tests/test_api/test_database_settings.py::test_aggregate_cannot_reintroduce_stored_values` |
| T52 | `tests/test_api/test_settings_llm.py::TestLLMSettingsSwitch::test_api_key_never_returned_in_get` |
| T53 | `tests/test_api/test_settings_llm.py::TestLLMSettingsSwitch::test_put_default_model_switches_runtime_router` |
| T54 | `tests/test_api/test_harness_settings.py::test_same_loaders_reread_config_and_plan` |
| T55 | `tests/test_api/test_harness_settings.py::test_unwired_harness_write_is_rejected` |
| T56 | `tests/test_api/test_database_settings.py::test_real_native_lifecycle_reported_without_identifiers` |
| T57 | `tests/test_api/test_database_settings.py::test_unwired_database_write_rejected` |
| T58 | `tests/test_rag/test_effective_settings.py::test_real_settings_persist_and_reload_without_reapplying_on_get` |
| T59 | `tests/test_rag/test_effective_settings.py::test_existing_engine_changes_after_acknowledged_save` |
| T60 | `tests/test_api/test_llm_persistence.py::test_real_encrypted_write_cold_restore_and_delete` |
