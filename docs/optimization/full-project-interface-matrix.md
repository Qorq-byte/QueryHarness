# QueryHarness 前后端接口双向映射

前端共找到 **77 处请求构造位置**。展开登录与注册、文档列表与搜索、MCP 目录动作等分支后得到 **81 条请求变体**，对应 **76 个不同的后端操作**。这些变体的方法、路径、查询参数名与请求体有无均能匹配 FastAPI 注册记录。反查全部 **96 个操作、85 个 OpenAPI 路径**，有 **20 项没有直接页面调用**。具体原因见下表。

## 从页面找接口

[按钮、链接、表单与菜单清单](results/full-project/ui-controls.md)按控件记录动作、输入约束、可见角色和关联接口。下表按页面汇总同一批请求。

工作台页面入口为 `/workspace`，表中 `#` 开头的片段拼接在其后。每个编号链接到对应的请求行，再由“回执”跳到响应字段、异常、现状和测试。一个操作可被多个页面调用。

| 页面 | 入口 | 操作数 | 调用的后端操作 |
|---|---|---|---|
| 登录 | `/login` | 2 | [I02](#i02)、[I04](#i04) |
| 注册 | `/register` | 2 | [I01](#i01)、[I04](#i04) |
| 工作区入口 | `/workspace` | 1 | [I04](#i04) |
| 用户设置 | `#user` | 4 | [I03](#i03)、[I05](#i05)、[I06](#i06)、[I07](#i07) |
| 智能查询 | `#query` | 10 | [I12](#i12)、[I24](#i24)、[I25](#i25)、[I29](#i29)、[I55](#i55)、[I64](#i64)、[I77](#i77)、[I78](#i78)、[I80](#i80)、[I95](#i95) |
| 数据表结构 | `#schema` | 4 | [I64](#i64)、[I67](#i67)、[I68](#i68)、[I69](#i69) |
| 数据库连接 | `#connect` | 7 | [I64](#i64)、[I65](#i65)、[I66](#i66)、[I67](#i67)、[I70](#i70)、[I71](#i71)、[I91](#i91) |
| 指标查询 | `#metrics` | 4 | [I12](#i12)、[I51](#i51)、[I52](#i52)、[I64](#i64) |
| 知识库文档 | `#documents` | 5 | [I08](#i08)、[I09](#i09)、[I10](#i10)、[I11](#i11)、[I12](#i12) |
| 领域知识 | `#domain` | 12 | [I12](#i12)、[I13](#i13)、[I14](#i14)、[I15](#i15)、[I16](#i16)、[I17](#i17)、[I18](#i18)、[I19](#i19)、[I20](#i20)、[I21](#i21)、[I22](#i22)、[I23](#i23) |
| SQL 工作台 | `#workbench` | 6 | [I53](#i53)、[I64](#i64)、[I73](#i73)、[I74](#i74)、[I75](#i75)、[I76](#i76) |
| MCP 服务 | `#mcp` | 9 | [I40](#i40)、[I41](#i41)、[I42](#i42)、[I43](#i43)、[I44](#i44)、[I45](#i45)、[I48](#i48)、[I49](#i49)、[I50](#i50) |
| 工作流 | `#workflow` | 4 | [I80](#i80)、[I81](#i81)、[I82](#i82)、[I85](#i85) |
| 持续学习 | `#learning` | 5 | [I27](#i27)、[I30](#i30)、[I32](#i32)、[I33](#i33)、[I34](#i34) |
| 系统设置或租户模型设置 | `#settings` | 17 | [I08](#i08)、[I28](#i28)、[I35](#i35)、[I36](#i36)、[I37](#i37)、[I38](#i38)、[I39](#i39)、[I64](#i64)、[I68](#i68)、[I87](#i87)、[I88](#i88)、[I89](#i89)、[I91](#i91)、[I93](#i93)、[I94](#i94)、[I95](#i95)、[I96](#i96) |

### 没有直接页面调用的操作

有些页面通过其他接口取得所需数据，兼容接口仍有独立的参数语义和授权要求。下表也列明仅在 API 可用的功能和按设计拒绝的写入操作。

| 编号 | 操作 | 原因及现有入口 |
|---|---|---|
| [I26](#i26) | 汇总评分 | 持续学习采用 [I30](#i30) 综合统计，未单独展示评分分布和近七日数量 |
| [I31](#i31) | 查询历史问句与 SQL | 页面按最近反馈、候选规则和趋势组织。无问答对明细页 |
| [I46](#i46) | 发现工具及输入定义 | 展开详情 [I41](#i41) 已返回 tools 数组，无需额外请求 |
| [I47](#i47) | 发现资源和模板 | 展开详情 [I41](#i41) 已返回 resources 数组，无需额外请求 |
| [I54](#i54) | 仅生成候选 SQL | 对话通过 [I55](#i55) 关闭执行可只生成 SQL，但仍可能关联和校验。本简化入口只供接口调用 |
| [I56](#i56) | 读取会话详情 | 对话传递 session_id 并从本机恢复历史摘要。尚无服务端会话详情页 |
| [I57](#i57) | 查看会话 SQL 版本 | 浏览器历史按会话存摘要，尚未接入服务端版本时间线 |
| [I58](#i58) | 追加回滚版本 | 工作台撤销只还原本地文本。服务端回滚没有页面按钮 |
| [I59](#i59) | 比较两个 SQL 版本 | 未提供 SQL 历史版本差异页。表结构跨库比较不使用此接口 |
| [I60](#i60) | 从既有版本分支 | 从结果送入工作台只复制 SQL，未在服务端创建版本分支 |
| [I61](#i61) | 分析 SQL 结构的兼容入口 | 兼容别名。系统工作台用 [I73](#i73)。租户可访问此别名，当前没有对应分析面板 |
| [I62](#i62) | 生成候选的兼容入口 | 兼容生成入口。多候选展示使用 [I55](#i55) 的 candidates 数组 |
| [I63](#i63) | 按查询 ID 读取用量审计 | 工作流详情展示本次查询 ID 和模型调用数。无单独的审计记录查看器 |
| [I72](#i72) | 汇总敏感字段标记 | 数据表结构直接展示 [I67](#i67) 的列级敏感标记，尚无按类型汇总视图 |
| [I79](#i79) | 查看子代理公开详情 | [I78](#i78) 已提供选项和执行所需信息。未提供独立子 Agent 详情或投递设置页 |
| [I83](#i83) | 按计划前缀读取历史 | 使用 [I82](#i82) 聚合最近记录，尚无按工作流单独翻页的页面 |
| [I84](#i84) | 登记进程内自定义模板 | 自定义条目仅在当前进程登记且 query_executable=false。未提供可执行计划编辑器 |
| [I86](#i86) | 读取脱敏配置总览 | 设置页并行读取各分类，单项失败可分别恢复。不额外获取聚合配置 |
| [I90](#i90) | 拒绝未接线的约束写入 | 只读策略明确拒绝写入，页面不发送 PUT。部署端通过配置文件管理 |
| [I92](#i92) | 拒绝未接线的数据库偏好写入 | 连接生命周期为只读快照。新建与断开通过 [I66](#i66)、[I70](#i70) 完成 |

## 范围与复核方法

- 2026-12-20 核对 [前端源码](../../frontend_design) 中 25 个 HTML、JSX、MJS 等文件的语法树。扫描 HTML 内联脚本、组件和传输层，展开基础地址、字符串拼接、模板变量、URLSearchParams、条件分支及 SQL 工具分发表。动态路径段按位置与服务端变量匹配，保留实际路由的 `:path` 转换器。未把注释、检查脚本、构建副本、面板导航或图片地址计为业务请求。
- 反向以隔离副本 `create_app().openapi()` 和各 APIRouter 的方法与路径集合为准。每一项均对照处理函数、请求模型、页面取值与验证节点。手工核读传入对象、数组、枚举、默认值、可选字段和错误分支，动态变量的运行值仍需专项验证。独立 FastMCP 传输、静态页面与公开头像下载见[后端接口清单](full-project-api.md)。
- 请求行的前端链接同时列出页面或共享 Hook 的发起处、封装函数与最终 URL 构造处。路径参数默认是必填字符串，整数另标。问号表示可省略。“页面”列出的字段是实际发送的子集或补充项。模型名链接到文末字段表。相同操作多处调用时合并字段，斜杠表示同层字段。
- 响应行仅列主要结构。回执默认 HTTP 200，创建类操作另标 201。读取列列出页面消费的字段，不假定每次回包均包含可选值。验证编号链接到实际测试函数，可在[后端接口清单](full-project-api.md)查找完整 pytest 节点。专项通过仅指相应测试覆盖的分支。页面对应关系由源码复核，浏览器操作和 MySQL 实库结果另见[集成进度](full-project-progress.md)。

### 身份、共享发布和失败处理

- 公开操作不要求登录。邀请注册要求部署开启，并用 `X-Registration-Token` 传入正确邀请码。其余操作使用 Bearer 令牌。“本人”为当前账号，“系统”为默认租户中获授权的系统管理员，“租户”为已开通且获授权的租户管理员。子 Agent 还检查访问名单。权限由[后端依赖](../../app/auth/access.py)执行，[全量拒绝用例](../../tests/test_security/test_route_permissions.py)覆盖缺少凭据、普通账号和越权租户。
- 身份下方单列共享发布策略。“允许”仍需满足授权和业务条件。“维护”表示共享发布期间会返回 409 `OFFLINE_MAINTENANCE_REQUIRED`。“租户例外”指领域探测对租户管理员例外开放。“账号”走账号专用校验。
- [工作区权限回归](../../tests/test_api/test_workspace_access.py)使用签名测试身份，对共享发布下系统管理员受限的 34 个操作逐一确认 409 和维护提示，并验证系统和租户管理员的只读标记、账号字段兼容性、401、403 与可用的只读 SQL 校验。
- [统一传输](../../frontend_design/workspace/transport.mjs)提取错误码、detail、message 和字段校验错误。业务接口 401 退出失效会话，403 显示权限错误，422 显示输入错误，503 可能表示服务不可用。网络、超时、解析、主动取消分开处理。普通请求默认 30 秒，查询 180 秒，知识库文档表单上传 120 秒。[资源加载](../../frontend_design/workspace/useResource.jsx)取消过期请求并提供重试。各行补充业务异常，不重复列出所有通用状态。

### 复用字段与状态

- **查询结果字段组**由[结果组件](../../frontend_design/workspace/QueryAnswer.jsx)和[查询转换函数](../../frontend_design/workspace/query.mjs)读取。主要为 `query_id, session_id, status, primary_sql, candidates, execution, validation, linked_tables, warnings, errors, plan_id, plan_output, llm_calls, applied_rules, plan_selection.reason, source_note`。候选区读取 `sql_text, dialect, database_name, db_id, evidence, validation, execution`，结果表读 `columns, rows, row_count, truncated, elapsed`。对话历史按租户和用户分区，只保存查询摘要，不保存结果行或密钥。
- **查询流**从 POST 返回的事件流读取 event 与 JSON data。按计划可能收到 `workflow_start, stage, sql` 等中间事件，界面用其更新阶段与预览。最终查询即使回传 `done`，仍按 `status` 判断业务结果。单独的 `error` 事件或流提前结束不能当作完成。解析、读取和关闭逻辑见[传输模块](../../frontend_design/workspace/transport.mjs)。
- **模型配置字段组**包含 `status, configuration_source, default_model, fallback_model, max_tokens, routing_policy, temperature_policy, unsupported_fields`。每个提供商读取 `enabled, api_key_configured, models, base_url`，运行时读取 `available, active_model, mock_mode, max_output_tokens`。写请求未传入新密钥时保留原密钥。配置生效与真实提供商调用成功需要分别验证。
- **检索配置字段组**包含 `status, configuration_source, configuration_valid, bm25_weight, vector_weight`，另读 `runtime.available, runtime.matches_configured, runtime.weights, runtime.embedding`。核对三组索引权重、嵌入提供商、模型与维数。
- **连接表单**由[连接参数模块](../../frontend_design/workspace/connections.mjs)按驱动组装。文件型数据源使用 path，网络型按驱动选择 host、port、user、password、database 或 account、warehouse、schema 等字段。连接测试与注册是两个操作。本机保存配置、会话摘要、复制和导出也不会额外请求服务端。

## 从接口找页面、字段与验证

### 身份和账号

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i01"></a>**I01** 注册默认租户账号<br>[回执](#r01) | 注册<br>[form.html L128](../../frontend_design/form.html#L128) | POST `/api/v1/auth/register` | 请求头 `X-Registration-Token string`，注册时必填<br>JSON [RegisterRequest](#model-registerrequest)<br>页面 `email, password, username` | 邀请码<br>账号 | [auth.py · register](../../app/api/auth.py#L210) |
| <a id="i02"></a>**I02** 邮箱密码登录<br>[回执](#r02) | 登录<br>[form.html L128](../../frontend_design/form.html#L128) | POST `/api/v1/auth/login` | JSON [LoginRequest](#model-loginrequest) | 公开<br>账号 | [auth.py · login](../../app/api/auth.py#L268) |
| <a id="i03"></a>**I03** 读取本人资料<br>[回执](#r03) | 用户设置<br>[Account.jsx L8](../../frontend_design/workspace/Account.jsx#L8) | GET `/api/v1/auth/me` | — | 本人<br>账号 | [auth.py · me](../../app/api/auth.py#L295) |
| <a id="i04"></a>**I04** 获取工作区身份<br>[回执](#r04) | 登录、注册、工作区入口<br>[form.html L69](../../frontend_design/form.html#L69)<br>[workspace.html L1695](../../frontend_design/workspace.html#L1695)<br>[workspace.html L70](../../frontend_design/workspace.html#L70) | GET `/api/v1/auth/workspace` | — | 本人<br>账号 | [auth.py · workspace](../../app/api/auth.py#L318) |
| <a id="i05"></a>**I05** 修改本人密码<br>[回执](#r05) | 用户设置<br>[Account.jsx L25](../../frontend_design/workspace/Account.jsx#L25)<br>[workspace.html L72](../../frontend_design/workspace.html#L72) | PUT `/api/v1/auth/password` | JSON [ChangePasswordRequest](#model-changepasswordrequest) | 本人<br>账号 | [auth.py · change_password](../../app/api/auth.py#L338) |
| <a id="i06"></a>**I06** 上传栅格头像<br>[回执](#r06) | 用户设置<br>[Account.jsx L32](../../frontend_design/workspace/Account.jsx#L32)<br>[workspace.html L80](../../frontend_design/workspace.html#L80) | POST `/api/v1/auth/avatar` | multipart/form-data `file binary` | 本人<br>账号 | [auth.py · upload_avatar](../../app/api/auth.py#L380) |
| <a id="i07"></a>**I07** 删除本人账号<br>[回执](#r07) | 用户设置<br>[Account.jsx L39](../../frontend_design/workspace/Account.jsx#L39)<br>[workspace.html L83](../../frontend_design/workspace.html#L83) | DELETE `/api/v1/auth/account` | JSON [DeleteAccountRequest](#model-deleteaccountrequest) | 本人<br>账号 | [auth.py · delete_account](../../app/api/auth.py#L423) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r01"></a>[I01](#i01) | 201 [TokenResponse](#model-tokenresponse) | access_token, user.id | 403 邀请码错误，409 用户冲突，422 密码或字段错误，503 库不可用。表单原位提示 | 先检查令牌和账号 ID，再引导登录。注册成功不自动进入工作台 | [T01](../../tests/test_security/test_execution_boundary.py#L92) 已验邀请码/超长拒绝 |
| <a id="r02"></a>[I02](#i02) | [TokenResponse](#model-tokenresponse) | access_token, user.id, user | 401 登录失败，422 输入不合规，503 账号库不可用。原位提示 | 仅在本地令牌未被其他标签页替换时写入身份并跳转 | [T02](../../tests/real_db/test_tenant_auth_mysql.py#L85) MySQL 专项另计 |
| <a id="r03"></a>[I03](#i03) | [UserResponse](#model-userresponse) | email, tenant_id, avatar_url | 资料加载失败可重试，头像回退为已有图片或默认图 | 用户名取自工作区身份，邮箱和头像取自本人资料 | [T02](../../tests/real_db/test_tenant_auth_mysql.py#L85) MySQL 专项另计 |
| <a id="r04"></a>[I04](#i04) | id, tenant_id, username, access, configuration_read_only? | id, tenant_id, username, access, configuration_read_only? | 401 退出失效会话。其他异常或不完整身份显示重试 | 登录页仅用 id 判断跳转。共享发布对系统与租户管理员返回 configuration_read_only=true，普通账号及非共享发布省略该字段 | [T03](../../tests/test_api/test_workspace_access.py#L26) 专项通过 |
| <a id="r05"></a>[I05](#i05) | status, message | status | 400 当前密码不符，401 会话变更，422 超过 72 字节。表单提示 | 仅 status=ok 后重置表单。旧令牌后续使用受账号版本控制 | [T04](../../tests/real_db/test_tenant_auth_mysql.py#L176) MySQL 专项另计 |
| <a id="r06"></a>[I06](#i06) | status, avatar_url, message | status, avatar_url | 400 超过 5 MiB 或格式不符，503 写入失败。保留旧头像 | 仅接受 /avatars/ 地址，更新当前账号并重新拉取资料 | [T05](../../tests/test_security/test_account_boundaries.py#L157) 已验拒绝和回收 |
| <a id="r07"></a>[I07](#i07) | status, message | status | 400 密码不符，401 会话失效。失败保留表单 | 两次确认后才发送。按 status=ok 退出登录 | [T04](../../tests/real_db/test_tenant_auth_mysql.py#L176) MySQL 专项另计 |

### 文档与索引

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i08"></a>**I08** 写入或替换文档<br>[回执](#r08) | 知识库文档、系统设置或租户模型设置<br>[workspace.html L978](../../frontend_design/workspace.html#L978)<br>[Documents.jsx L31](../../frontend_design/workspace/Documents.jsx#L31) | POST `/api/v1/documents/upload` | JSON [DocumentUploadRequest](#model-documentuploadrequest)<br>页面 `title, content, content_type, domain?, doc_id?` | 系统<br>维护 | [documents.py · upload_document](../../app/api/documents.py#L74) |
| <a id="i09"></a>**I09** 按域分页列举文档<br>[回执](#r09) | 知识库文档<br>[Documents.jsx L106](../../frontend_design/workspace/Documents.jsx#L106) | GET `/api/v1/documents` | 查询 `domain? string 或 null`<br>查询 `limit? integer`<br>查询 `offset? integer` | 系统<br>允许 | [documents.py · list_documents](../../app/api/documents.py#L97) |
| <a id="i10"></a>**I10** 按关键词检索文档<br>[回执](#r10) | 知识库文档<br>[Documents.jsx L106](../../frontend_design/workspace/Documents.jsx#L106) | GET `/api/v1/documents/search` | 查询 `q string`<br>查询 `domain? string 或 null`<br>查询 `top_k? integer` | 系统<br>允许 | [documents.py · search_documents](../../app/api/documents.py#L112) |
| <a id="i11"></a>**I11** 按父文档 ID 删除<br>[回执](#r11) | 知识库文档<br>[Documents.jsx L125](../../frontend_design/workspace/Documents.jsx#L125) | DELETE `/api/v1/documents/{doc_id:path}` | — | 系统<br>维护 | [documents.py · delete_document](../../app/api/documents.py#L139) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r08"></a>[I08](#i08) | 201 status, doc_id, title, domain, content_type, chunks_indexed, uploaded_at | status, doc_id, title, domain, chunks_indexed | 400 类型无效，409 同名冲突或跨域，422 正文无效。弹窗或设置区反馈 | 两处均核对 indexed、文档 ID 和正分块数。知识库替换沿用父 ID，设置快捷上传不带领域 | [T06](../../tests/test_api/test_document_consistency.py#L45) 专项通过 |
| <a id="r09"></a>[I09](#i09) | status, documents[], total, stats, limit, offset | documents[].doc_id/title/domain/content_type/source/chunks_indexed, total | 格式缺失或 503 显示重试 | 每页 15 条。只为 source=uploaded 的条目提供替换和删除 | [T06](../../tests/test_api/test_document_consistency.py#L45) 专项通过 |
| <a id="r10"></a>[I10](#i10) | results[], total | results[].doc_id/chunk_id/title/domain/content_type/chunk_index/content, total | 空检索词不提交。422 或结构错误可重试 | 取前 20 个片段。total 为本次命中条数 | [T06](../../tests/test_api/test_document_consistency.py#L45) 专项通过 |
| <a id="r11"></a>[I11](#i11) | status, doc_id | status, doc_id | 404 已删除或冲突时提示并允许刷新 | 确认 deleted 与原 ID 一致再刷新，删除末行后回退一页 | [T06](../../tests/test_api/test_document_consistency.py#L45) 专项通过 |

### 领域与规则

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i12"></a>**I12** 列出可用领域<br>[回执](#r12) | 智能查询、知识库文档、指标查询、领域知识<br>[QueryControls.jsx L13](../../frontend_design/workspace/QueryControls.jsx#L13)<br>[Metrics.jsx L86](../../frontend_design/workspace/Metrics.jsx#L86)<br>[Domains.jsx L49](../../frontend_design/workspace/Domains.jsx#L49)<br>[Documents.jsx L102](../../frontend_design/workspace/Documents.jsx#L102)<br>[workspace.html L132](../../frontend_design/workspace.html#L132) | GET `/api/v1/domains` | — | 系统、租户<br>允许 | [domains.py · list_domains](../../app/api/domains.py#L237) |
| <a id="i13"></a>**I13** 创建领域<br>[回执](#r13) | 领域知识<br>[Domains.jsx L77](../../frontend_design/workspace/Domains.jsx#L77)<br>[workspace.html L142](../../frontend_design/workspace.html#L142) | POST `/api/v1/domains` | JSON [DomainCreateRequest](#model-domaincreaterequest)<br>页面 `name, label_zh, label_en, description_zh, description_en, keywords, timezone, currency` | 系统、租户<br>维护 | [domains.py · create_domain](../../app/api/domains.py#L269) |
| <a id="i14"></a>**I14** 更新领域配置<br>[回执](#r14) | 领域知识<br>[Domains.jsx L77](../../frontend_design/workspace/Domains.jsx#L77)<br>[workspace.html L153](../../frontend_design/workspace.html#L153) | PUT `/api/v1/domains/{domain_id}` | JSON [DomainUpdateRequest](#model-domainupdaterequest)<br>页面 `label_zh, label_en, description_zh, description_en, keywords, timezone, currency` | 系统、租户<br>维护 | [domains.py · update_domain](../../app/api/domains.py#L294) |
| <a id="i15"></a>**I15** 移除领域<br>[回执](#r15) | 领域知识<br>[Domains.jsx L77](../../frontend_design/workspace/Domains.jsx#L77)<br>[workspace.html L148](../../frontend_design/workspace.html#L148) | DELETE `/api/v1/domains/{domain_id}` | — | 系统、租户<br>维护 | [domains.py · delete_domain](../../app/api/domains.py#L317) |
| <a id="i16"></a>**I16** 获取领域术语表<br>[回执](#r16) | 领域知识<br>[Domains.jsx L53](../../frontend_design/workspace/Domains.jsx#L53)<br>[workspace.html L139](../../frontend_design/workspace.html#L139) | GET `/api/v1/domains/{domain_id}/glossary` | — | 系统、租户<br>允许 | [domains.py · list_glossary](../../app/api/domains.py#L405) |
| <a id="i17"></a>**I17** 获取业务规则<br>[回执](#r17) | 领域知识<br>[Domains.jsx L53](../../frontend_design/workspace/Domains.jsx#L53)<br>[workspace.html L140](../../frontend_design/workspace.html#L140) | GET `/api/v1/domains/{domain_id}/rules` | — | 系统、租户<br>允许 | [domains.py · list_rules](../../app/api/domains.py#L414) |
| <a id="i18"></a>**I18** 新增术语<br>[回执](#r18) | 领域知识<br>[Domains.jsx L78](../../frontend_design/workspace/Domains.jsx#L78)<br>[workspace.html L159](../../frontend_design/workspace.html#L159) | POST `/api/v1/domains/{domain_id}/glossary` | JSON [TermAddRequest](#model-termaddrequest) | 系统、租户<br>维护 | [domains.py · add_glossary_term](../../app/api/domains.py#L426) |
| <a id="i19"></a>**I19** 更新或重命名术语<br>[回执](#r19) | 领域知识<br>[Domains.jsx L78](../../frontend_design/workspace/Domains.jsx#L78)<br>[workspace.html L170](../../frontend_design/workspace.html#L170) | PUT `/api/v1/domains/{domain_id}/glossary/{term}` | JSON [TermAddRequest](#model-termaddrequest) | 系统、租户<br>维护 | [domains.py · update_glossary_term](../../app/api/domains.py#L431) |
| <a id="i20"></a>**I20** 删除术语<br>[回执](#r20) | 领域知识<br>[Domains.jsx L78](../../frontend_design/workspace/Domains.jsx#L78)<br>[workspace.html L165](../../frontend_design/workspace.html#L165) | DELETE `/api/v1/domains/{domain_id}/glossary/{term}` | — | 系统、租户<br>维护 | [domains.py · delete_glossary_term](../../app/api/domains.py#L436) |
| <a id="i21"></a>**I21** 新增业务规则<br>[回执](#r21) | 领域知识<br>[Domains.jsx L79](../../frontend_design/workspace/Domains.jsx#L79)<br>[workspace.html L176](../../frontend_design/workspace.html#L176) | POST `/api/v1/domains/{domain_id}/rules` | JSON [RuleAddRequest](#model-ruleaddrequest) | 系统、租户<br>维护 | [domains.py · add_rule](../../app/api/domains.py#L441) |
| <a id="i22"></a>**I22** 更新或重命名规则<br>[回执](#r22) | 领域知识<br>[Domains.jsx L79](../../frontend_design/workspace/Domains.jsx#L79)<br>[workspace.html L187](../../frontend_design/workspace.html#L187) | PUT `/api/v1/domains/{domain_id}/rules/{rule_id}` | JSON [RuleAddRequest](#model-ruleaddrequest) | 系统、租户<br>维护 | [domains.py · update_rule](../../app/api/domains.py#L446) |
| <a id="i23"></a>**I23** 删除业务规则<br>[回执](#r23) | 领域知识<br>[Domains.jsx L79](../../frontend_design/workspace/Domains.jsx#L79)<br>[workspace.html L182](../../frontend_design/workspace.html#L182) | DELETE `/api/v1/domains/{domain_id}/rules/{rule_id}` | — | 系统、租户<br>维护 | [domains.py · delete_rule](../../app/api/domains.py#L451) |
| <a id="i24"></a>**I24** 识别输入匹配的领域<br>[回执](#r24) | 智能查询<br>[Chat.jsx L129](../../frontend_design/workspace/Chat.jsx#L129)<br>[workspace.html L134](../../frontend_design/workspace.html#L134) | POST `/api/v1/domains/detect` | JSON [DetectRequest](#model-detectrequest) | 系统、租户<br>租户例外 | [domains.py · detect_domain](../../app/api/domains.py#L456) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r12"></a>[I12](#i12) | domains, active, total | domains[].name/label/description/keywords/is_active/timezone/currency/glossary_count/rules_count | 读取失败提供重试，空目录显示空态 | 智能查询和两类筛选只取名称与标签。编辑器读取其余元数据 | [T07](../../tests/test_api/test_domains_api.py#L68) 专项通过 |
| <a id="r13"></a>[I13](#i13) | 201 status, name, path?, persistence?, warnings?, rag_indexed? | status, name, persistence?, warnings?, rag_indexed? | 409 重名，422 标识错误。表单保留草稿 | 按 created 选中新领域并重读。表单不写 databases 绑定 | [T08](../../tests/test_api/test_domains_api.py#L112) 已验本地创建 |
| <a id="r14"></a>[I14](#i14) | status, name, label, persistence?, warnings?, rag_indexed? | status, name, persistence?, warnings?, rag_indexed? | 404 领域不存在，409 配置不一致。表单内提示 | 按 updated 刷新。标识固定，保留原有数据库绑定 | [T09](../../tests/test_api/test_domains_api.py#L181) 专项通过 |
| <a id="r15"></a>[I15](#i15) | status, domain, persistence?, warnings?, rag_indexed? | status, persistence?, warnings?, rag_indexed? | 404 未找到，500 存储失败。提示并保留原选择 | 确认删除后重读列表，索引更新异常单独警告 | [T10](../../tests/test_api/test_document_consistency.py#L120) 已验本地目录与索引联动 |
| <a id="r16"></a>[I16](#i16) | terms, total, domain | terms[].term/term_en/description/mapping/tags | 404 或缺少 terms 数组显示重试 | mapping 读取 type、table、expression、condition、precision。筛选在浏览器执行 | [T11](../../tests/test_api/test_domains_api.py#L242) 专项通过 |
| <a id="r17"></a>[I17](#i17) | rules, total, domain | rules[].id/description/pattern/enforce/sql_template | 404 或缺少 rules 数组显示重试 | 强制约束按行编辑并转换为字符串数组 | [T12](../../tests/test_api/test_domains_api.py#L362) 专项通过 |
| <a id="r18"></a>[I18](#i18) | 201 status, term, domain, persistence?, warnings?, rag_indexed? | status, persistence?, warnings?, rag_indexed? | 409 重名，422 标识或映射错误。保留草稿 | 按 created 重读术语。precision 为空时传 null，标签转换为数组 | [T13](../../tests/test_api/test_domains_api.py#L292) 专项通过 |
| <a id="r19"></a>[I19](#i19) | status, term, domain, persistence?, warnings?, rag_indexed? | status, persistence?, warnings?, rag_indexed? | 404 原词缺失，409 新词重名。保留草稿 | 路径取原词，正文取新词。按 updated 重读 | [T14](../../tests/test_api/test_domain_consistency.py#L22) 已验冲突保护 |
| <a id="r20"></a>[I20](#i20) | status, term, domain, persistence?, warnings?, rag_indexed? | status, persistence?, warnings?, rag_indexed? | 404 已移除或存储失败显示提示 | 用户确认后删除，按 deleted 重读术语 | [T15](../../tests/test_api/test_domain_consistency.py#L48) 专项通过 |
| <a id="r21"></a>[I21](#i21) | 201 status, rule_id, domain, persistence?, warnings?, rag_indexed? | status, persistence?, warnings?, rag_indexed? | 409 重名，422 标识或规则错误。保留草稿 | 按 created 刷新。pattern 与 sql_template 分开提交 | [T16](../../tests/test_api/test_domains_api.py#L412) 专项通过 |
| <a id="r22"></a>[I22](#i22) | status, rule_id, domain, persistence?, warnings?, rag_indexed? | status, persistence?, warnings?, rag_indexed? | 404 原规则缺失，409 新规则冲突。保留草稿 | 路径为旧 ID，正文为新 ID。按 updated 重读 | [T14](../../tests/test_api/test_domain_consistency.py#L22) 已验冲突保护 |
| <a id="r23"></a>[I23](#i23) | status, rule_id, domain, persistence?, warnings?, rag_indexed? | status, persistence?, warnings?, rag_indexed? | 404 已移除或存储失败显示提示 | 用户确认后删除，按 deleted 重读规则 | [T15](../../tests/test_api/test_domain_consistency.py#L48) 专项通过 |
| <a id="r24"></a>[I24](#i24) | matches, best, recommendation | recommendation | 识别失败保留警告并改用默认范围。取消请求时停止 | 仅未指定领域的通用查询触发。共享发布的系统工作区跳过探测，租户管理员可继续使用 | [T17](../../tests/test_api/test_domains_api.py#L496) 专项通过 |

### 反馈和健康检查

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i25"></a>**I25** 提交查询反馈<br>[回执](#r25) | 智能查询<br>[QueryAnswer.jsx L20](../../frontend_design/workspace/QueryAnswer.jsx#L20)<br>[workspace.html L195](../../frontend_design/workspace.html#L195) | POST `/api/v1/feedback` | JSON [FeedbackRequest](#model-feedbackrequest)<br>页面 `query_id, session_id, nl_input, sql_generated, sql_final, rating, domain` | 系统<br>维护 | [feedback.py · submit_feedback](../../app/api/feedback.py#L33) |
| <a id="i26"></a>**I26** 汇总评分<br>[回执](#r26) | 无直接调用 | GET `/api/v1/feedback/stats` | — | 系统<br>允许 | [feedback.py · feedback_stats](../../app/api/feedback.py#L81) |
| <a id="i27"></a>**I27** 列出最近反馈<br>[回执](#r27) | 持续学习<br>[Operations.jsx L97](../../frontend_design/workspace/Operations.jsx#L97) | GET `/api/v1/feedback/recent` | 查询 `limit? integer` | 系统<br>允许 | [feedback.py · recent_feedback](../../app/api/feedback.py#L103) |
| <a id="i28"></a>**I28** 进程存活检查<br>[回执](#r28) | 系统设置或租户模型设置<br>[workspace.html L611](../../frontend_design/workspace.html#L611)<br>[workspace.html L68](../../frontend_design/workspace.html#L68) | GET `/health` | — | 公开<br>允许 | [health.py · health_check](../../app/api/health.py#L9) |
| <a id="i29"></a>**I29** 服务就绪检查<br>[回执](#r29) | 智能查询<br>[QueryControls.jsx L20](../../frontend_design/workspace/QueryControls.jsx#L20) | GET `/health/ready` | — | 公开<br>允许 | [health.py · readiness](../../app/api/health.py#L19) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r25"></a>[I25](#i25) | status, feedback_id, persisted, storage, learning, message | status, persisted, learning | 未返回 recorded 或布尔值时报告失败。仅进程保留或学习队列失败时警告 | 系统管理员对当前结果评分或提交修正。历史摘要和指标结果不显示按钮 | [T18](../../tests/test_api/test_feedback_api.py#L53) 已验进程回退 |
| <a id="r26"></a>[I26](#i26) | total, avg_rating, ratings_distribution, recent_count_7d | — | 读取持久库失败时回退到当前进程记录 | 持续学习采用 I30 综合统计，未单独展示评分分布和近七日数量 | [T19](../../tests/test_api/test_api_surface.py#L72) 已验进程回退 |
| <a id="r27"></a>[I27](#i27) | records, total | records[].id/query_id/nl_input/rating/domain/sql_generated/sql_final | 请求失败显示重试，空记录单独呈现 | 取最近 20 条。存储回退时可能仅显示本进程记录 | [T19](../../tests/test_api/test_api_surface.py#L72) 已验进程回退 |
| <a id="r28"></a>[I28](#i28) | status, version, service | version | 健康检查失败显示读取警告，可重新加载 | 仅表示 API 存活。模型和数据源就绪由 I29 单独判断 | [T20](../../tests/test_api/test_frontend_delivery.py#L62) 专项通过 |
| <a id="r29"></a>[I29](#i29) | 200/503 status, initialized, components, connected_database_count, database_probe, rag | status, components.llm, connected_database_count | 503 且 not_ready 为可识别降级，其他请求失败显示状态未知 | 只在系统工作区检查。租户通过可用模型列表判断 | [T21](../../tests/test_api/test_llm_startup_readiness.py#L130) 专项通过 |

### 学习和检索维护

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i30"></a>**I30** 汇总学习状态<br>[回执](#r30) | 持续学习<br>[Operations.jsx L93](../../frontend_design/workspace/Operations.jsx#L93) | GET `/api/v1/learning/stats` | — | 系统<br>允许 | [learning.py · learning_stats](../../app/api/learning.py#L205) |
| <a id="i31"></a>**I31** 查询历史问句与 SQL<br>[回执](#r31) | 无直接调用 | GET `/api/v1/learning/query-pairs` | 查询 `limit? integer`<br>查询 `domain? string` | 系统<br>允许 | [learning.py · query_pairs](../../app/api/learning.py#L273) |
| <a id="i32"></a>**I32** 列出候选规则<br>[回执](#r32) | 持续学习<br>[Operations.jsx L95](../../frontend_design/workspace/Operations.jsx#L95) | GET `/api/v1/learning/rule-candidates` | 查询 `status? string` | 系统<br>允许 | [learning.py · rule_candidates](../../app/api/learning.py#L314) |
| <a id="i33"></a>**I33** 审批或拒绝候选规则<br>[回执](#r33) | 持续学习<br>[Operations.jsx L104](../../frontend_design/workspace/Operations.jsx#L104)<br>[workspace.html L244](../../frontend_design/workspace.html#L244) | POST `/api/v1/learning/rule-candidates/review` | 查询 `rule_id string`<br>查询 `action? string` | 系统<br>维护 | [learning.py · review_rule_candidate](../../app/api/learning.py#L359) |
| <a id="i34"></a>**I34** 获取质量趋势<br>[回执](#r34) | 持续学习<br>[Operations.jsx L99](../../frontend_design/workspace/Operations.jsx#L99) | GET `/api/v1/learning/quality` | 查询 `days? integer` | 系统<br>允许 | [learning.py · quality_trends](../../app/api/learning.py#L428) |
| <a id="i35"></a>**I35** 触发 Schema 索引刷新<br>[回执](#r35) | 系统设置或租户模型设置<br>[workspace.html L840](../../frontend_design/workspace.html#L840) | POST `/api/v1/learning/rag/refresh` | 查询 `db_id? string 或 null` | 系统<br>维护 | [learning.py · refresh_rag_index](../../app/api/learning.py#L475) |
| <a id="i36"></a>**I36** 查看索引统计<br>[回执](#r36) | 系统设置或租户模型设置<br>[workspace.html L754](../../frontend_design/workspace.html#L754) | GET `/api/v1/learning/rag/stats` | — | 系统<br>允许 | [learning.py · rag_stats](../../app/api/learning.py#L505) |
| <a id="i37"></a>**I37** 查看索引刷新与信任状态<br>[回执](#r37) | 系统设置或租户模型设置<br>[workspace.html L755](../../frontend_design/workspace.html#L755) | GET `/api/v1/learning/rag/status` | — | 系统<br>允许 | [learning.py · rag_status](../../app/api/learning.py#L524) |
| <a id="i38"></a>**I38** 按范围清除索引<br>[回执](#r38) | 系统设置或租户模型设置<br>[workspace.html L894](../../frontend_design/workspace.html#L894) | POST `/api/v1/learning/rag/clear` | 可选 JSON `scope? string` | 系统<br>维护 | [learning.py · clear_rag_index](../../app/api/learning.py#L541) |
| <a id="i39"></a>**I39** 仅清除指定数据库的 Schema 索引<br>[回执](#r39) | 系统设置或租户模型设置<br>[workspace.html L935](../../frontend_design/workspace.html#L935) | POST `/api/v1/learning/rag/schema/{db_id}/clear` | — | 系统<br>维护 | [learning.py · clear_schema_database_index](../../app/api/learning.py#L627) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r30"></a>[I30](#i30) | status, total_queries, total_feedback, avg_rating, rule_candidates_count, pending_review_count, approved_rules_count 等 | total_feedback, avg_rating, pending_review_count, approved_rules_count | 失败可重试，零反馈时不展示平均分 | 计数为当前统计来源的快照 | [T22](../../tests/test_api/test_learning_api.py#L13) 专项通过 |
| <a id="r31"></a>[I31](#i31) | status, pairs[], total | — | 优先从进程读取，缺失时尝试 MySQL。持久库不可用时可返回空数组 | 页面按最近反馈、候选规则和趋势组织。无问答对明细页 | [T19](../../tests/test_api/test_api_surface.py#L72) 已验进程回退 |
| <a id="r32"></a>[I32](#i32) | candidates, total | candidates[].id/suggested_rule_name/domain/source_count/description/pattern/sql_template/supporting_query_ids | 读取失败可重试，空队列显示空态 | 按 pending_review、approved、rejected 筛选 | [T23](../../tests/test_api/test_query_rules.py#L241) 专项通过 |
| <a id="r33"></a>[I33](#i33) | status, persisted, message, rule? | status, persisted, message | 200 也可能携带 error。未持久化不宣告成功，保留提示 | 提交 approve 或 reject。成功后刷新统计与列表。查询端另看 applied_rules | [T24](../../tests/test_api/test_query_rules.py#L136) 已验本地规则持久化 |
| <a id="r34"></a>[I34](#i34) | trends, days, summary | trends[].date/feedback_count/accuracy | 天数无效 422，评分读取错误 503 可重试，零反馈单独呈现 | [近 30 天按日归一化的有效评分](../../tests/test_api/test_learning_api.py)，不能证明 SQL 准确率 | [T19](../../tests/test_api/test_api_surface.py#L72) 已验进程回退 |
| <a id="r35"></a>[I35](#i35) | 指定库返回 status, db_id, refreshed, refreshed_at。批量返回 status, databases_refreshed, count, failed, refreshed_at | refreshed | 422 数据源 ID 无效，503 不可用。按库汇总已拒绝请求与未完成结果 | 逐库传 db_id。省略参数的整批刷新未在页面直接调用 | [T25](../../tests/test_rag/test_effective_settings.py#L435) 已验故障降级 |
| <a id="r36"></a>[I36](#i36) | status, schema, metrics, documents | status, schema/metrics/documents 下的 lancedb_count 与 bm25_count | 业务 error 或统计格式无效时限制维护并显示读取错误 | 与 I37、I64 一并获取，区分索引统计和可用性 | [T19](../../tests/test_api/test_api_surface.py#L72) 已验缺少引擎 |
| <a id="r37"></a>[I37](#i37) | status, schema_index | status, schema_index.refresh_required_databases/recovery_failed_databases | error 与 degraded 分开处理。异常可重新读取 | 连接列表之外仍保留需修复或清理的数据库 ID | [T26](../../tests/test_rag/test_engine_startup.py#L257) 专项通过 |
| <a id="r38"></a>[I38](#i38) | status, scope, cleared, cleared_at 或 status, message | status, cleared.*.before_lancedb/after_lancedb, message | 422 范围无效或业务 error 时提示，不假定已清空 | 页面确认后传 scope=all，显示分组计数并重读。其他范围保留给接口调用 | [T27](../../tests/test_rag/test_schema_maintenance.py#L387) 专项通过 |
| <a id="r39"></a>[I39](#i39) | status, scope, db_id, removed, cleared_at | status, scope, db_id, removed.lancedb_count/bm25_count, detail.restored | 503 检查 SCHEMA_INDEX_CLEAR_FAILED 和 restored。权限与冲突单独提示 | 确认清理结果属于原数据源并检查计数，再读维护面板 | [T28](../../tests/test_rag/test_schema_maintenance.py#L39) 专项通过 |

### MCP 本地目录

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i40"></a>**I40** 列出本地服务目录<br>[回执](#r40) | MCP 服务<br>[Mcp.jsx L88](../../frontend_design/workspace/Mcp.jsx#L88) | GET `/api/v1/mcp/servers` | — | 系统<br>允许 | [mcp_api.py · list_mcp_servers](../../app/api/mcp_api.py#L136) |
| <a id="i41"></a>**I41** 查看登记详情<br>[回执](#r41) | MCP 服务<br>[Mcp.jsx L58](../../frontend_design/workspace/Mcp.jsx#L58) | GET `/api/v1/mcp/servers/{name}` | — | 系统<br>允许 | [mcp_api.py · get_mcp_server](../../app/api/mcp_api.py#L148) |
| <a id="i42"></a>**I42** 登记外部服务元数据<br>[回执](#r42) | MCP 服务<br>[Mcp.jsx L99](../../frontend_design/workspace/Mcp.jsx#L99) | POST `/api/v1/mcp/servers/register` | JSON [RegisterServerRequest](#model-registerserverrequest)<br>页面 `name, transport, host, port` | 系统<br>维护 | [mcp_api.py · register_mcp_server](../../app/api/mcp_api.py#L160) |
| <a id="i43"></a>**I43** 移除外部登记<br>[回执](#r43) | MCP 服务<br>[Mcp.jsx L101](../../frontend_design/workspace/Mcp.jsx#L101) | DELETE `/api/v1/mcp/servers/{name}` | — | 系统<br>维护 | [mcp_api.py · remove_mcp_server](../../app/api/mcp_api.py#L181) |
| <a id="i44"></a>**I44** 停用本地能力<br>[回执](#r44) | MCP 服务<br>[Mcp.jsx L102](../../frontend_design/workspace/Mcp.jsx#L102) | POST `/api/v1/mcp/servers/{name}/stop` | — | 系统<br>维护 | [mcp_api.py · stop_mcp_server](../../app/api/mcp_api.py#L210) |
| <a id="i45"></a>**I45** 启用本地能力<br>[回执](#r45) | MCP 服务<br>[Mcp.jsx L102](../../frontend_design/workspace/Mcp.jsx#L102) | POST `/api/v1/mcp/servers/{name}/start` | — | 系统<br>维护 | [mcp_api.py · start_mcp_server](../../app/api/mcp_api.py#L215) |
| <a id="i46"></a>**I46** 发现工具及输入定义<br>[回执](#r46) | 无直接调用 | GET `/api/v1/mcp/servers/{name}/tools` | — | 系统<br>允许 | [mcp_api.py · list_mcp_server_tools](../../app/api/mcp_api.py#L220) |
| <a id="i47"></a>**I47** 发现资源和模板<br>[回执](#r47) | 无直接调用 | GET `/api/v1/mcp/servers/{name}/resources` | — | 系统<br>允许 | [mcp_api.py · list_mcp_server_resources](../../app/api/mcp_api.py#L226) |
| <a id="i48"></a>**I48** 调用已绑定的本地工具<br>[回执](#r48) | MCP 服务<br>[Mcp.jsx L28](../../frontend_design/workspace/Mcp.jsx#L28) | POST `/api/v1/mcp/tools/{tool_id}/call` | JSON [CallToolRequest](#model-calltoolrequest) | 系统<br>维护 | [mcp_api.py · call_mcp_tool](../../app/api/mcp_api.py#L251) |
| <a id="i49"></a>**I49** 读取本地资源<br>[回执](#r49) | MCP 服务<br>[Mcp.jsx L24](../../frontend_design/workspace/Mcp.jsx#L24) | GET `/api/v1/mcp/resources/{resource_uri:path}` | — | 系统<br>允许 | [mcp_api.py · read_mcp_resource](../../app/api/mcp_api.py#L286) |
| <a id="i50"></a>**I50** 检查本地依赖<br>[回执](#r50) | MCP 服务<br>[Mcp.jsx L102](../../frontend_design/workspace/Mcp.jsx#L102) | POST `/api/v1/mcp/servers/{name}/health` | — | 系统<br>维护 | [mcp_api.py · check_mcp_server_health](../../app/api/mcp_api.py#L306) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r40"></a>[I40](#i40) | servers, total, scope, configuration_read_only | configuration_read_only, servers[].name/server_type/transport/host/port/description/enabled/kind/tool_count/resource_count | 读取异常可手动刷新，空列表显示无匹配服务 | 对接本地目录，enabled 不代表远端在线 | [T29](../../tests/test_api/test_mcp_catalog.py#L36) 专项通过 |
| <a id="r41"></a>[I41](#i41) | 服务信息、enabled、kind、tools[]、resources[] | enabled, tools[].name/input_schema/implemented/description, resources[].uri/implemented/description | 404 未登记。详情失败可单独重试 | 展开时按名称获取，未绑定项只展示定义 | [T30](../../tests/test_api/test_mcp_catalog.py#L81) 专项通过 |
| <a id="r42"></a>[I42](#i42) | 201 status, name, registered_at, registration_scope | status | 409 重名或保留名称，422 元数据错误。保留表单 | 按 registered 刷新列表。仅当前进程有效，不创建远程连接 | [T29](../../tests/test_api/test_mcp_catalog.py#L36) 已验进程登记 |
| <a id="r43"></a>[I43](#i43) | status, name | status | 404 未登记，409 内置不可移除。提示并保留原状态 | 只显示外部登记的移除操作，按 removed 重读 | [T29](../../tests/test_api/test_mcp_catalog.py#L36) 专项通过 |
| <a id="r44"></a>[I44](#i44) | status, name, enabled, stopped_at | status | 404 未登记，503 保存失败。保留原状态 | 确认后按 stopped 重读。控制本地目录，不终止远端进程 | [T30](../../tests/test_api/test_mcp_catalog.py#L81) 专项通过 |
| <a id="r45"></a>[I45](#i45) | status, name, enabled, started_at | status | 404 未登记，503 保存失败。保留原状态 | 按 started 重读。启用目录项不代表远端健康 | [T30](../../tests/test_api/test_mcp_catalog.py#L81) 专项通过 |
| <a id="r46"></a>[I46](#i46) | name, tools[], total | — | 404 未登记 | 展开详情 I41 已返回 tools 数组，无需额外请求 | [T30](../../tests/test_api/test_mcp_catalog.py#L81) 专项通过 |
| <a id="r47"></a>[I47](#i47) | name, resources[], total | — | 404 未登记 | 展开详情 I41 已返回 resources 数组，无需额外请求 | [T30](../../tests/test_api/test_mcp_catalog.py#L81) 专项通过 |
| <a id="r48"></a>[I48](#i48) | status, tool, server, result | status, result, result.message/errors | 无效 JSON 不发送。404 未登记，409 停用或歧义，422 参数错误，501 未绑定，503 依赖不可用。业务 error 也显示错误 | 只面向已绑定本地工具。直接 SQL 还受只读权限和执行限额约束 | [T31](../../tests/test_api/test_mcp_catalog.py#L125) 部分实现，已验已绑定能力 |
| <a id="r49"></a>[I49](#i49) | status, uri, server, description, content | status, content | 占位符未替换时不发送。404 未匹配，409 停用或歧义，501 未绑定，503 依赖不可用 | 输入完整 URI 并整体编码。允许包含多段路径，仅读取已绑定资源 | [T31](../../tests/test_api/test_mcp_catalog.py#L125) 部分实现，已验已绑定能力 |
| <a id="r50"></a>[I50](#i50) | name, status, check_scope, message, remote_checked, checked_at | check_scope, remote_checked, status, message | 404 未登记，范围异常或 status=error 视为失败 | 必须同时收到 local_catalog 和 remote_checked=false。此处没有网络连通性结论 | [T31](../../tests/test_api/test_mcp_catalog.py#L125) 已验未探测远程 |

### 指标、查询与会话

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i51"></a>**I51** 发现已配置的业务指标<br>[回执](#r51) | 指标查询<br>[Metrics.jsx L90](../../frontend_design/workspace/Metrics.jsx#L90) | GET `/api/v1/metrics` | 查询 `domain string`<br>查询 `database string` | 系统、租户<br>允许 | [metrics.py · list_metrics](../../app/api/metrics.py#L13) |
| <a id="i52"></a>**I52** 提交自然语言或指标查询<br>[回执](#r52) | 指标查询<br>[Metrics.jsx L32](../../frontend_design/workspace/Metrics.jsx#L32)<br>[workspace.html L97](../../frontend_design/workspace.html#L97) | POST `/api/v1/query` | JSON [QueryRequest](#model-queryrequest)<br>页面 `nl_text, domain, database, plan_id, num_candidates, execute, metrics, metric_catalog_version, metric_dimensions, metric_filters, metric_grain` | 系统、租户<br>允许 | [query.py · submit_query](../../app/api/query.py#L427) |
| <a id="i53"></a>**I53** 按只读策略直接执行 SQL<br>[回执](#r53) | SQL 工作台<br>[Workbench.jsx L83](../../frontend_design/workspace/Workbench.jsx#L83)<br>[workspace.html L202](../../frontend_design/workspace.html#L202) | POST `/api/v1/execute` | JSON [ExecuteRequest](#model-executerequest) | 系统<br>允许 | [query.py · execute_sql_direct](../../app/api/query.py#L463) |
| <a id="i54"></a>**I54** 仅生成候选 SQL<br>[回执](#r54) | 无直接调用 | POST `/api/v1/query/generate` | JSON [QueryRequest](#model-queryrequest) | 系统、租户<br>允许 | [query.py · generate_only](../../app/api/query.py#L528) |
| <a id="i55"></a>**I55** 流式执行固定计划<br>[回执](#r55) | 智能查询<br>[Chat.jsx L140](../../frontend_design/workspace/Chat.jsx#L140)<br>[workspace.html L102](../../frontend_design/workspace.html#L102)<br>[transport.mjs L98](../../frontend_design/workspace/transport.mjs#L98) | POST `/api/v1/query/stream` | JSON [QueryRequest](#model-queryrequest)<br>页面 `nl_text, session_id?, domain, database, dialect, schema_ddl, schema_notes, num_candidates, execute, model?, plan_id, auto_plan` | 系统、租户<br>允许 | [query.py · submit_query_stream](../../app/api/query.py#L557) |
| <a id="i56"></a>**I56** 读取会话详情<br>[回执](#r56) | 无直接调用 | GET `/api/v1/sessions/{session_id}` | — | 系统、租户<br>允许 | [query.py · get_session](../../app/api/query.py#L750) |
| <a id="i57"></a>**I57** 查看会话 SQL 版本<br>[回执](#r57) | 无直接调用 | GET `/api/v1/sessions/{session_id}/versions` | — | 系统、租户<br>允许 | [query.py · get_session_versions](../../app/api/query.py#L763) |
| <a id="i58"></a>**I58** 追加回滚版本<br>[回执](#r58) | 无直接调用 | POST `/api/v1/sessions/{session_id}/versions/{version_number}/rollback` | 路径 `version_number integer` | 系统<br>允许 | [query.py · rollback_to_version](../../app/api/query.py#L817) |
| <a id="i59"></a>**I59** 比较两个 SQL 版本<br>[回执](#r59) | 无直接调用 | GET `/api/v1/sessions/{session_id}/versions/diff` | 查询 `v1 integer`<br>查询 `v2 integer` | 系统、租户<br>允许 | [query.py · diff_versions](../../app/api/query.py#L868) |
| <a id="i60"></a>**I60** 从既有版本分支<br>[回执](#r60) | 无直接调用 | POST `/api/v1/sessions/{session_id}/versions/{version_number}/branch` | 路径 `version_number integer`<br>可选 JSON `edited_sql? string` | 系统<br>允许 | [query.py · branch_from_version](../../app/api/query.py#L945) |
| <a id="i61"></a>**I61** 分析 SQL 结构的兼容入口<br>[回执](#r61) | 无直接调用 | POST `/api/v1/query/explain` | JSON [SQLRequest](#model-sqlrequest) | 系统、租户<br>允许 | [query.py · explain_sql_alias](../../app/api/query.py#L1013) |
| <a id="i62"></a>**I62** 生成候选的兼容入口<br>[回执](#r62) | 无直接调用 | POST `/api/v1/query/candidates` | JSON [QueryRequest](#model-queryrequest) | 系统、租户<br>允许 | [query.py · candidates_alias](../../app/api/query.py#L1019) |
| <a id="i63"></a>**I63** 按查询 ID 读取用量审计<br>[回执](#r63) | 无直接调用 | GET `/api/v1/usage-audits/{query_id}` | — | 系统<br>允许 | [query.py · read_usage_audit](../../app/api/query.py#L1025) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r51"></a>[I51](#i51) | domain, database, version, metrics[] | domain, database, version, metrics[].name/table/aggregation/column/date_column/dimensions/grains | 范围或版本不匹配拒绝使用。失败可重读，空列表单列 | 必须先选领域和数据库。按部署端配置发现目录 | [T32](../../tests/test_api/test_metric_discovery.py#L20) 专项通过 |
| <a id="r52"></a>[I52](#i52) | [QueryResponse](#model-queryresponse) | 查询结果字段组 | 校验目录版本和结果结构，业务 failed 与传输失败分别呈现 | 页面使用 metric_query，单指标、单候选。可选只读执行。常规自然语言查询使用 I55 | [T33](../../tests/test_api/test_query_api.py#L21) 已验离线查询协议 |
| <a id="r53"></a>[I53](#i53) | status, database, dialect, elapsed, columns[], rows[], row_count, truncated, warnings[] 或 errors[] | status, database, dialect, elapsed, columns, rows, row_count, truncated, warnings, errors | 403 SQL_PERMISSION_DENIED，404 数据源缺失。200 且 status=error 也提示错误 | 必须选中数据源并通过方言检查。取消等待不能确认数据库已停止执行 | [T34](../../tests/test_security/test_direct_entrypoints.py#L45) 专项通过 |
| <a id="r54"></a>[I54](#i54) | [QueryResponse](#model-queryresponse) | — | 同 I52，固定关闭执行、校验及 Schema 关联 | 对话通过 I55 关闭执行可只生成 SQL，但仍可能关联和校验。本简化入口只供接口调用 | [T35](../../tests/test_api/test_query_api.py#L156) 已验离线生成协议 |
| <a id="r55"></a>[I55](#i55) | text/event-stream，done 载荷为 [QueryResponse](#model-queryresponse) | workflow_start.stages/plan_id, stage.stage/status/skipped/db_id, sql.primary_sql, error.message, done 查询结果字段组 | 首帧前按 HTTP 错误处理。事件 error、格式错误或缺失 done 走失败分支，可主动重试 | 阶段只作预览，done 才记入历史。API 缺省 execute=false，对话页面默认勾选只读执行并显式传值，探索关闭执行。默认 3 候选，复核为 1 | [T36](../../tests/test_api/test_session_stream_boundaries.py#L102) 已验断流与准入释放 |
| <a id="r56"></a>[I56](#i56) | status, session，含 turns[] | — | 404 会话不存在或过期 | 对话传递 session_id 并从本机恢复历史摘要。尚无服务端会话详情页 | [T37](../../tests/test_api/test_api_surface.py#L39) 专项通过 |
| <a id="r57"></a>[I57](#i57) | status, session_id, versions[], total | — | 404 会话不存在或过期 | 浏览器历史按会话存摘要，尚未接入服务端版本时间线 | [T37](../../tests/test_api/test_api_surface.py#L39) 已验生成后读取 |
| <a id="r58"></a>[I58](#i58) | status, session_id, rolled_back_to, new_version, total_versions | — | 404 会话或版本缺失，409 历史容量或并发冲突 | 工作台撤销只还原本地文本。服务端回滚没有页面按钮 | [T38](../../tests/test_api/test_session_stream_boundaries.py#L73) 专项通过 |
| <a id="r59"></a>[I59](#i59) | status, session_id, v1, v2, similarity, unified_diff, structured_diff, lines_added, lines_removed | — | 422 版本号无效，404 版本缺失 | 未提供 SQL 历史版本差异页。表结构跨库比较不使用此接口 | [T38](../../tests/test_api/test_session_stream_boundaries.py#L73) 专项通过 |
| <a id="r60"></a>[I60](#i60) | status, session_id, branched_from, new_version, total_versions | — | 404 版本缺失，409 历史容量或冲突，422 edited_sql 无效 | 从结果送入工作台只复制 SQL，未在服务端创建版本分支 | [T38](../../tests/test_api/test_session_stream_boundaries.py#L73) 专项通过 |
| <a id="r61"></a>[I61](#i61) | 同 I73 | — | 400 单句或解析失败，422 请求结构错误 | 兼容别名。系统工作台用 I73。租户可访问此别名，当前没有对应分析面板 | [T39](../../tests/test_api/test_sql_utility_boundaries.py#L56) 已验请求校验 |
| <a id="r62"></a>[I62](#i62) | [QueryResponse](#model-queryresponse) | — | 同 I54 | 兼容生成入口。多候选展示使用 I55 的 candidates 数组 | [T37](../../tests/test_api/test_api_surface.py#L39) 已验离线生成和会话记录 |
| <a id="r63"></a>[I63](#i63) | 按 query_id 返回 UsageAuditStore 中的一条审计记录 | — | 422 ID 格式错误，404 未找到或过期，503 未启用或不可读 | 工作流详情展示本次查询 ID 和模型调用数。无单独的审计记录查看器 | [T40](../../tests/test_llm/test_usage_audit.py#L297) 已验授权和错误分支 |

### 数据源和结构

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i64"></a>**I64** 列出当前作用域的连接<br>[回执](#r64) | 智能查询、数据表结构、数据库连接、指标查询、SQL 工作台、系统设置或租户模型设置<br>[useResource.jsx L29](../../frontend_design/workspace/useResource.jsx#L29)<br>[workspace.html L831](../../frontend_design/workspace.html#L831)<br>[workspace.html L788](../../frontend_design/workspace.html#L788)<br>[workspace.html L756](../../frontend_design/workspace.html#L756)<br>[workspace.html L108](../../frontend_design/workspace.html#L108) | GET `/api/v1/databases` | — | 系统、租户<br>允许 | [schema.py · list_databases](../../app/api/schema.py#L33) |
| <a id="i65"></a>**I65** 临时测试指定驱动<br>[回执](#r65) | 数据库连接<br>[Connections.jsx L76](../../frontend_design/workspace/Connections.jsx#L76)<br>[workspace.html L119](../../frontend_design/workspace.html#L119) | POST `/api/v1/databases/test` | JSON `db_type string, config object`<br>页面 `db_type, alias, config` | 系统<br>维护 | [schema.py · test_connection](../../app/api/schema.py#L52) |
| <a id="i66"></a>**I66** 建立查询连接并调度索引<br>[回执](#r66) | 数据库连接<br>[Connections.jsx L81](../../frontend_design/workspace/Connections.jsx#L81)<br>[workspace.html L113](../../frontend_design/workspace.html#L113) | POST `/api/v1/databases/connect` | JSON `db_type string, config object, alias? string` | 系统<br>维护 | [schema.py · connect_database](../../app/api/schema.py#L107) |
| <a id="i67"></a>**I67** 提取 Schema 快照<br>[回执](#r67) | 数据库连接、数据表结构<br>[Schema.jsx L94](../../frontend_design/workspace/Schema.jsx#L94)<br>[Connections.jsx L7](../../frontend_design/workspace/Connections.jsx#L7)<br>[workspace.html L109](../../frontend_design/workspace.html#L109) | GET `/api/v1/schema/{db_id}` | — | 系统、租户<br>允许 | [schema.py · get_schema](../../app/api/schema.py#L174) |
| <a id="i68"></a>**I68** 刷新快照与索引<br>[回执](#r68) | 数据表结构、系统设置或租户模型设置<br>[Schema.jsx L106](../../frontend_design/workspace/Schema.jsx#L106)<br>[workspace.html L945](../../frontend_design/workspace.html#L945)<br>[workspace.html L798](../../frontend_design/workspace.html#L798)<br>[workspace.html L110](../../frontend_design/workspace.html#L110) | POST `/api/v1/schema/{db_id}/refresh` | — | 系统<br>维护 | [schema.py · refresh_schema](../../app/api/schema.py#L222) |
| <a id="i69"></a>**I69** 搜索表名和字段<br>[回执](#r69) | 数据表结构<br>[Schema.jsx L55](../../frontend_design/workspace/Schema.jsx#L55)<br>[workspace.html L111](../../frontend_design/workspace.html#L111) | GET `/api/v1/schema/{db_id}/search` | 查询 `q string`<br>查询 `search_tables? boolean`<br>查询 `search_columns? boolean`<br>查询 `search_comments? boolean`<br>查询 `limit? integer`<br>页面只传 `q` | 系统<br>允许 | [schema.py · search_schema](../../app/api/schema.py#L274) |
| <a id="i70"></a>**I70** 断开连接并报告索引状态<br>[回执](#r70) | 数据库连接<br>[Connections.jsx L63](../../frontend_design/workspace/Connections.jsx#L63)<br>[workspace.html L125](../../frontend_design/workspace.html#L125) | DELETE `/api/v1/databases/{db_id}` | — | 系统<br>维护 | [schema.py · disconnect_database](../../app/api/schema.py#L348) |
| <a id="i71"></a>**I71** 列出数据库目录<br>[回执](#r71) | 数据库连接<br>[Connections.jsx L8](../../frontend_design/workspace/Connections.jsx#L8)<br>[workspace.html L129](../../frontend_design/workspace.html#L129) | GET `/api/v1/databases/{db_id}/catalogs` | — | 系统<br>允许 | [schema.py · list_catalogs](../../app/api/schema.py#L397) |
| <a id="i72"></a>**I72** 汇总敏感字段标记<br>[回执](#r72) | 无直接调用 | GET `/api/v1/schema/{db_id}/pii-summary` | — | 系统<br>允许 | [schema.py · get_pii_summary](../../app/api/schema.py#L448) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r64"></a>[I64](#i64) | databases[] | databases[].db_id/db_type/alias/database_name | 非数组或请求异常时提示。空列表引导配置或联系管理员 | 查询、结构、连接、指标、SQL 工作台通过 useDatabases 复用。维护操作另取最新列表 | [T41](../../tests/test_api/test_api_surface.py#L12) SQLite 通过 |
| <a id="r65"></a>[I65](#i65) | status, message, catalogs? | status, catalogs?, message | 400 连接失败，501 驱动不支持，status 不为 ok 时显示错误 | 测试不注册连接。与连接共用表单，额外传入的 alias 不影响测试 | [T41](../../tests/test_api/test_api_surface.py#L12) SQLite 通过 |
| <a id="r66"></a>[I66](#i66) | status, db_id, db_type, alias, database_name | status, db_id | 400 连接失败，501 不支持。未收到 connected 或 ID 时不刷新为成功 | 连接存于当前服务进程。API 可省略别名，页面要求填写。另行保存的浏览器配置不含密码 | [T41](../../tests/test_api/test_api_surface.py#L12) SQLite 通过 |
| <a id="r67"></a>[I67](#i67) | db_id, database_type, database_name, table_count, tables{} | db_id, database_name, table_count, tables.*.name/column_count/columns/comment/row_count_estimate | 404 不存在，409 连接变化，500 提取失败，501 驱动不支持。支持重试 | 读取列类型、主外键、可空性、引用、注释和敏感标记。行数为估算值 | [T42](../../tests/test_api/test_schema_api.py#L256) SQLite 通过 |
| <a id="r68"></a>[I68](#i68) | status, db_id, database_type, database_name, table_count, tables, total_columns, refreshed_at, rag_indexed, warnings | status, db_id, rag_indexed, warnings, table_count | 409 连接变化，500 或 501 提取失败。刷新成功但索引异常时告警 | 系统管理员操作。面板刷新与按库索引重建检查同一份回执 | [T43](../../tests/test_api/test_schema_api.py#L52) SQLite 通过 |
| <a id="r69"></a>[I69](#i69) | db_id, query, total_matches, truncated, results[] | db_id, results[].table_name, truncated | 422 关键词为空。远端失败时警告并改用本机快照，可重试 | 仅系统工作区发起远程检索。租户在已授权的快照内本地筛选 | [T44](../../tests/test_api/test_schema_api.py#L106) SQLite 通过 |
| <a id="r70"></a>[I70](#i70) | status, db_id, db_type, alias, rag_index_cleared, warnings | status, db_id, rag_index_cleared, warnings | 404 连接不存在。清理不完整时给出按库修复入口 | 确认断开并重读连接。不会删除数据库文件或浏览器配置 | [T41](../../tests/test_api/test_api_surface.py#L12) SQLite 通过 |
| <a id="r71"></a>[I71](#i71) | db_id, db_type, current_database, catalogs[], count | catalogs | 404 不存在，409 已变更，500 目录失败。可单独重试 | 只在展开连接时读取。部分驱动可返回空目录 | [T41](../../tests/test_api/test_api_surface.py#L12) SQLite 通过 |
| <a id="r72"></a>[I72](#i72) | db_id, database_name, total_pii_columns, by_type, tables | — | 同 I67 的快照错误 | 数据表结构直接展示 I67 的列级敏感标记，尚无按类型汇总视图 | [T41](../../tests/test_api/test_api_surface.py#L12) SQLite 通过 |

### SQL 工作台

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i73"></a>**I73** 静态分析语句结构<br>[回执](#r73) | SQL 工作台<br>[Workbench.jsx L83](../../frontend_design/workspace/Workbench.jsx#L83)<br>[workspace.html L210](../../frontend_design/workspace.html#L210) | POST `/api/v1/sql/explain` | JSON [SQLRequest](#model-sqlrequest)<br>页面 `sql, dialect` | 系统<br>允许 | [sql_utils.py · explain_sql](../../app/api/sql_utils.py#L52) |
| <a id="i74"></a>**I74** 跨方言翻译<br>[回执](#r74) | SQL 工作台<br>[Workbench.jsx L83](../../frontend_design/workspace/Workbench.jsx#L83)<br>[workspace.html L216](../../frontend_design/workspace.html#L216) | POST `/api/v1/sql/translate` | JSON [SQLRequest](#model-sqlrequest)<br>页面 `sql, dialect, target_dialect` | 系统<br>允许 | [sql_utils.py · translate_sql](../../app/api/sql_utils.py#L110) |
| <a id="i75"></a>**I75** 格式化单条语句<br>[回执](#r75) | SQL 工作台<br>[Workbench.jsx L83](../../frontend_design/workspace/Workbench.jsx#L83)<br>[workspace.html L222](../../frontend_design/workspace.html#L222) | POST `/api/v1/sql/format` | JSON [SQLRequest](#model-sqlrequest)<br>页面 `sql, dialect` | 系统<br>允许 | [sql_utils.py · format_sql](../../app/api/sql_utils.py#L134) |
| <a id="i76"></a>**I76** 校验语法和只读策略<br>[回执](#r76) | SQL 工作台<br>[Workbench.jsx L83](../../frontend_design/workspace/Workbench.jsx#L83)<br>[workspace.html L228](../../frontend_design/workspace.html#L228) | POST `/api/v1/sql/validate` | JSON [SQLRequest](#model-sqlrequest)<br>页面 `sql, dialect` | 系统<br>允许 | [sql_utils.py · validate_sql](../../app/api/sql_utils.py#L150) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r73"></a>[I73](#i73) | status, dialect, tables, joins, join_count, where_conditions, order_by, has_aggregation, has_subquery, has_cte, statement_count, warnings, plan_text | status, plan_text, warnings | 400 非法或多条语句，非 analyzed 时提示错误 | 静态结构分析，不向目标库发出 EXPLAIN | [T45](../../tests/test_api/test_sql_utility_boundaries.py#L42) 专项通过 |
| <a id="r74"></a>[I74](#i74) | status, source_dialect, target_dialect, source_sql, translated_sql | status, translated_sql, target_dialect | 400 缺失目标方言或翻译失败。空译文不替换输入 | 仅按“使用译文”才覆盖编辑器内容，可本地撤销 | [T45](../../tests/test_api/test_sql_utility_boundaries.py#L42) 专项通过 |
| <a id="r75"></a>[I75](#i75) | status, dialect, source_sql, formatted_sql | status, formatted_sql | 400 解析或格式化失败。无有效结果保留原文 | 收到 formatted 与非空 SQL 后更新，可撤销 | [T45](../../tests/test_api/test_sql_utility_boundaries.py#L42) 专项通过 |
| <a id="r76"></a>[I76](#i76) | status, syntax_ok, read_only, errors[], warnings[], dialect | status, syntax_ok, read_only, errors, warnings | 业务 invalid 显示错误列表。HTTP 422 走通用错误处理 | 语法与只读策略分开显示，校验通过不能证明目标库可执行 | [T46](../../tests/test_api/test_sql_utility_boundaries.py#L33) 专项通过 |

### 子 Agent 和工作流

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i77"></a>**I77** 运行有作用域的子代理查询<br>[回执](#r77) | 智能查询<br>[Chat.jsx L120](../../frontend_design/workspace/Chat.jsx#L120)<br>[workspace.html L92](../../frontend_design/workspace.html#L92) | POST `/api/v1/subagents/{name}/query` | JSON [SubagentQueryRequest](#model-subagentqueryrequest)<br>页面 `nl_text, database, execute` | 系统、租户<br>允许 | [subagents.py · query_subagent](../../app/api/subagents.py#L78) |
| <a id="i78"></a>**I78** 列出可访问的子代理<br>[回执](#r78) | 智能查询<br>[QueryControls.jsx L11](../../frontend_design/workspace/QueryControls.jsx#L11)<br>[workspace.html L90](../../frontend_design/workspace.html#L90) | GET `/api/v1/subagents` | — | 系统、租户<br>允许 | [subagents.py · list_subagents](../../app/api/subagents.py#L127) |
| <a id="i79"></a>**I79** 查看子代理公开详情<br>[回执](#r79) | 无直接调用 | GET `/api/v1/subagents/{name}` | — | 系统、租户<br>允许 | [subagents.py · get_subagent](../../app/api/subagents.py#L154) |
| <a id="i80"></a>**I80** 列出计划及可执行性<br>[回执](#r80) | 智能查询、工作流<br>[Operations.jsx L23](../../frontend_design/workspace/Operations.jsx#L23)<br>[QueryControls.jsx L17](../../frontend_design/workspace/QueryControls.jsx#L17) | GET `/api/v1/workflows` | — | 系统<br>允许 | [workflows.py · list_workflows](../../app/api/workflows.py#L105) |
| <a id="i81"></a>**I81** 汇总近期工作流运行<br>[回执](#r81) | 工作流<br>[Operations.jsx L25](../../frontend_design/workspace/Operations.jsx#L25) | GET `/api/v1/workflows/stats` | — | 系统<br>允许 | [workflows.py · workflow_stats](../../app/api/workflows.py#L123) |
| <a id="i82"></a>**I82** 读取近期工作流记录<br>[回执](#r82) | 工作流<br>[Operations.jsx L24](../../frontend_design/workspace/Operations.jsx#L24) | GET `/api/v1/workflows/traces` | 查询 `limit? integer`<br>查询 `plan? string`<br>页面只传 `limit` | 系统<br>允许 | [workflows.py · workflow_traces](../../app/api/workflows.py#L144) |
| <a id="i83"></a>**I83** 按计划前缀读取历史<br>[回执](#r83) | 无直接调用 | GET `/api/v1/workflows/{workflow_id}/history` | 查询 `limit? integer` | 系统<br>允许 | [workflows.py · workflow_history](../../app/api/workflows.py#L152) |
| <a id="i84"></a>**I84** 登记进程内自定义模板<br>[回执](#r84) | 无直接调用 | POST `/api/v1/workflows/custom` | JSON `id string, name? string, description? string, node_order? string[], category? string` | 系统<br>维护 | [workflows.py · create_custom_workflow](../../app/api/workflows.py#L166) |
| <a id="i85"></a>**I85** 模拟计划选择<br>[回执](#r85) | 工作流<br>[Operations.jsx L32](../../frontend_design/workspace/Operations.jsx#L32)<br>[workspace.html L236](../../frontend_design/workspace.html#L236) | POST `/api/v1/workflows/simulate` | JSON `nl_text string, domain? string` | 系统<br>维护 | [workflows.py · simulate_routing](../../app/api/workflows.py#L200) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r77"></a>[I77](#i77) | status, data=[QueryResponse](#model-queryresponse), errors[], trace_id, execution_backend | data 查询结果字段组, errors | 400 非法请求，403 超出授权，409 未就绪。缺失 data 或 data.status=failed 时显示失败 | 子 Agent 走 JSON，按绑定领域和数据源约束查询，无通用 SSE 进度 | [T47](../../tests/test_api/test_subagent_workflow.py#L56) 专项通过 |
| <a id="r78"></a>[I78](#i78) | subagents, total | subagents[].name/label/domain/status/capabilities/database_ids/enable_execution | 加载失败可重试，无可用项时保留通用查询 | 仅展示可见、active、声明 nl_query 且绑定数据库的 Agent | [T48](../../tests/test_api/test_subagent_workflow.py#L127) 专项通过 |
| <a id="r79"></a>[I79](#i79) | status, subagent | — | 404 未找到，另检查访问名单 | I78 已提供选项和执行所需信息。未提供独立子 Agent 详情或投递设置页 | [T48](../../tests/test_api/test_subagent_workflow.py#L127) 专项通过 |
| <a id="r80"></a>[I80](#i80) | plans, total, categories | plans[].id/name/description/nodes[].name/query_executable/blocker | 读取失败提供重试，不可执行计划展示原因 | 对话只选可执行计划，指标另有 I51 和 I52。工作流页展示全目录 | [T49](../../tests/test_api/test_api_surface.py#L54) 专项通过 |
| <a id="r81"></a>[I81](#i81) | total_executions, success_rate, avg_duration_ms, failed_count, plans_used | total_executions, success_rate, avg_duration_ms | 读取失败可重试，无执行记录时不计算占比 | 进程保留范围的统计，不代表跨进程长期记录 | [T49](../../tests/test_api/test_api_surface.py#L54) 专项通过 |
| <a id="r82"></a>[I82](#i82) | traces[], total | traces[].id/time/plan/status/duration_ms/nl_input/nodes_executed/sql_generated/error | 失败可重试，空记录显示空态 | 当前取最近 20 条，不传 plan 过滤条件 | [T49](../../tests/test_api/test_api_surface.py#L54) 专项通过 |
| <a id="r83"></a>[I83](#i83) | workflow_id, traces[], total | — | 404 指定计划无历史 | 使用 I82 聚合最近记录，尚无按工作流单独翻页的页面 | [T49](../../tests/test_api/test_api_surface.py#L54) 专项通过 |
| <a id="r84"></a>[I84](#i84) | 201 status, workflow，含 query_executable=false | — | 400 缺少 ID，409 重名 | 自定义条目仅在当前进程登记且 query_executable=false。未提供可执行计划编辑器 | [T49](../../tests/test_api/test_api_surface.py#L54) 部分实现，已验仅在进程内登记 |
| <a id="r85"></a>[I85](#i85) | status, actual_query_plan, selected_workflow, estimated_nodes, reason, query_executable, execution_note 等 | status, actual_query_plan, estimated_nodes, reason | 422 输入无效。缺少 simulation 或计划标识时提示不完整 | 只预览。实际执行仍由服务端固定计划控制 | [T50](../../tests/test_api/test_plan_execution.py#L395) 专项通过 |

### 配置

**请求与权限**

| 操作 | 页面与调用位置 | 方法与路径 | 请求参数和正文 | 身份与共享发布 | 后端入口 |
|---|---|---|---|---|---|
| <a id="i86"></a>**I86** 读取脱敏配置总览<br>[回执](#r86) | 无直接调用 | GET `/api/v1/settings` | — | 系统<br>允许 | [settings.py · get_all_settings](../../app/api/settings.py#L235) |
| <a id="i87"></a>**I87** 读取模型配置<br>[回执](#r87) | 系统设置或租户模型设置<br>[workspace.html L557](../../frontend_design/workspace.html#L557) | GET `/api/v1/settings/llm` | — | 系统、租户<br>允许 | [settings.py · get_llm_settings](../../app/api/settings.py#L518) |
| <a id="i88"></a>**I88** 更新模型配置<br>[回执](#r88) | 系统设置或租户模型设置<br>[workspace.html L641](../../frontend_design/workspace.html#L641) | PUT `/api/v1/settings/llm` | JSON [LLMSettingsUpdate](#model-llmsettingsupdate) | 系统、租户<br>维护 | [settings.py · update_llm_settings](../../app/api/settings.py#L529) |
| <a id="i89"></a>**I89** 读取生效的 Harness 约束<br>[回执](#r89) | 系统设置或租户模型设置<br>[workspace.html L593](../../frontend_design/workspace.html#L593) | GET `/api/v1/settings/harness` | — | 系统<br>允许 | [settings.py · get_harness_settings](../../app/api/settings.py#L550) |
| <a id="i90"></a>**I90** 拒绝未接线的约束写入<br>[回执](#r90) | 无直接调用 | PUT `/api/v1/settings/harness` | — | 系统<br>维护 | [settings.py · update_harness_settings](../../app/api/settings.py#L575) |
| <a id="i91"></a>**I91** 读取数据库能力快照<br>[回执](#r91) | 系统设置或租户模型设置、数据库连接<br>[workspace.html L575](../../frontend_design/workspace.html#L575)<br>[Connections.jsx L40](../../frontend_design/workspace/Connections.jsx#L40) | GET `/api/v1/settings/database` | — | 系统<br>允许 | [settings.py · get_database_settings](../../app/api/settings.py#L587) |
| <a id="i92"></a>**I92** 拒绝未接线的数据库偏好写入<br>[回执](#r92) | 无直接调用 | PUT `/api/v1/settings/database` | — | 系统<br>维护 | [settings.py · update_database_settings](../../app/api/settings.py#L612) |
| <a id="i93"></a>**I93** 读取 RAG 配置与运行状态<br>[回执](#r93) | 系统设置或租户模型设置<br>[workspace.html L537](../../frontend_design/workspace.html#L537)<br>[workspace.html L248](../../frontend_design/workspace.html#L248) | GET `/api/v1/settings/rag` | — | 系统<br>允许 | [settings.py · get_rag_settings](../../app/api/settings.py#L624) |
| <a id="i94"></a>**I94** 更新融合权重<br>[回执](#r94) | 系统设置或租户模型设置<br>[workspace.html L724](../../frontend_design/workspace.html#L724)<br>[workspace.html L250](../../frontend_design/workspace.html#L250) | PUT `/api/v1/settings/rag` | JSON [RagSettingsUpdate](#model-ragsettingsupdate) | 系统<br>维护 | [settings.py · update_rag_settings](../../app/api/settings.py#L635) |
| <a id="i95"></a>**I95** 列出模型及可用标记<br>[回执](#r95) | 智能查询、系统设置或租户模型设置<br>[workspace.html L612](../../frontend_design/workspace.html#L612)<br>[QueryControls.jsx L15](../../frontend_design/workspace/QueryControls.jsx#L15) | GET `/api/v1/settings/available-models` | — | 系统、租户<br>允许 | [settings.py · get_available_models](../../app/api/settings.py#L729) |
| <a id="i96"></a>**I96** 删除指定模型提供商<br>[回执](#r96) | 系统设置或租户模型设置<br>[workspace.html L642](../../frontend_design/workspace.html#L642)<br>[workspace.html L256](../../frontend_design/workspace.html#L256) | DELETE `/api/v1/settings/llm/providers/{provider_name}` | — | 系统、租户<br>维护 | [settings.py · delete_llm_provider](../../app/api/settings.py#L804) |

**响应与验证**

| 操作 | 后端主要返回 | 页面读取字段 | 异常及处理 | 当前行为与限制 | 后端专项 |
|---|---|---|---|---|---|
| <a id="r86"></a>[I86](#i86) | status, settings，含 llm、harness、database、rag | — | 聚合读取失败时由调用方处理，未提供页面级错误组件 | 设置页并行读取各分类，单项失败可分别恢复。不额外获取聚合配置 | [T51](../../tests/test_api/test_database_settings.py#L162) 专项通过 |
| <a id="r87"></a>[I87](#i87) | 模型配置字段组 | 模型配置字段组 | 503 或配置结构不完整时提示重新读取并限制保存 | 租户只接收本租户配置。仅读 api_key_configured，不显示密钥 | [T52](../../tests/test_api/test_settings_llm.py#L73) 专项通过 |
| <a id="r88"></a>[I88](#i88) | 模型配置字段组, persistence, runtime_applied, active_model, mock_mode | 模型配置字段组, persistence, runtime_applied, active_model, mock_mode | 400 模型配置错误，422 参数无效，503 持久化失败。回执不一致时要求重读 | 核对默认和回退模型、上限及提供商变更。memory_only 仅当前进程有效 | [T53](../../tests/test_api/test_settings_llm.py#L44) 专项通过 |
| <a id="r89"></a>[I89](#i89) | status, mode, editable_fields, workflow, limits, scope, candidate_policy, direct_sql_scope, snapshot_scope, legacy_stored_settings_applied | status, mode, editable_fields, legacy_stored_settings_applied, scope, workflow, limits, candidate_policy, direct_sql_scope, snapshot_scope | 503 或结构不完整时保留只读错误状态，可重新读取 | 核对固定计划和约束来源。只有查看入口 | [T54](../../tests/test_api/test_harness_settings.py#L107) 专项通过 |
| <a id="r90"></a>[I90](#i90) | 409 detail.code, detail.message | — | 409 HARNESS_SETTINGS_READ_ONLY | 只读策略明确拒绝写入，页面不发送 PUT。部署端通过配置文件管理 | [T55](../../tests/test_api/test_harness_settings.py#L34) 已验只读 |
| <a id="r91"></a>[I91](#i91) | status, mode, editable_fields, connectors[], connection_pool_size, connection_timeout_s, configuration_source, scope 等 | status, mode, editable_fields, legacy_stored_settings_applied, scope, configuration_source, connectors, connection_pool_size, connection_timeout_s | 503 或缺少预期结构时提示，连接页不将未知驱动识别为可用 | 区分 implemented、module_discoverable、registered_connections 和 management。安装驱动不代表测试连接成功 | [T56](../../tests/test_api/test_database_settings.py#L95) 专项通过 |
| <a id="r92"></a>[I92](#i92) | 409 detail.code, detail.message | — | 409 DATABASE_SETTINGS_READ_ONLY | 连接生命周期为只读快照。新建与断开通过 I66、I70 完成 | [T57](../../tests/test_api/test_database_settings.py#L24) 已验只读 |
| <a id="r93"></a>[I93](#i93) | 检索配置字段组 | 检索配置字段组 | 503 或配置结构不合法时要求重读。configuration_valid=false 警告旧配置无效 | 分别显示配置值和引擎实际值，方便判断是否需要重新应用 | [T58](../../tests/test_rag/test_effective_settings.py#L137) 专项通过 |
| <a id="r94"></a>[I94](#i94) | 检索配置字段组, runtime_applied, persistence | 检索配置字段组, runtime_applied, persistence | 422 权重无效，503 持久化未确认。回执不一致时停用编辑并要求重读 | 权重之和应为 1。分别提示持久化和运行时生效状态，未自动重放写请求 | [T59](../../tests/test_rag/test_effective_settings.py#L38) 专项通过 |
| <a id="r95"></a>[I95](#i95) | status, models[], total, default | models[].model/provider/available | 请求失败或非数组时提示重读，空目录单列 | 对话和租户只取 available=true 的项目。系统设置允许查看已登记候选 | [T37](../../tests/test_api/test_api_surface.py#L39) 专项通过 |
| <a id="r96"></a>[I96](#i96) | provider, 模型配置字段组, persistence, runtime_applied, active_model, mock_mode | provider, 模型配置字段组, persistence, runtime_applied, active_model, mock_mode | 400 内置项受限，404 提供商不存在，503 读写失败。结果不确定时重读 | 仅自定义提供商显示删除按钮。确认后核对 deleted、provider 和新快照，区分内存与持久化 | [T60](../../tests/test_api/test_llm_persistence.py#L69) 专项通过 |

## 请求模型与常用响应类型

字段按 OpenAPI 中的对外名称列出，未标问号的字段为必填。`null` 表示可以显式传空值，`[]` 表示数组。非空默认值按模式列出，服务端还可能依据计划、租户和数据库施加额外约束。通用字典和 multipart 已在各请求行直接展开。

| 模型 | 字段、类型和默认值 |
|---|---|
| <a id="model-calltoolrequest"></a>`CallToolRequest` | `arguments? object` |
| <a id="model-candidateresult"></a>`CandidateResult` | `id string`，`sql_text string`，`confidence number`，`evidence? object`，`generation_mode string`，`dialect? string 或 null`，`database_name? string`，`db_id? string`，`validation? object 或 null`，`execution? object 或 null`，`generation_source? model_response/model_stream/prepared/stream_text/unknown="unknown"`，`finish_reason? string 或 null` |
| <a id="model-changepasswordrequest"></a>`ChangePasswordRequest` | `old_password string`，`new_password string` |
| <a id="model-deleteaccountrequest"></a>`DeleteAccountRequest` | `password string` |
| <a id="model-detectrequest"></a>`DetectRequest` | `query_text string` |
| <a id="model-documentuploadrequest"></a>`DocumentUploadRequest` | `doc_id? string 或 null`，`title string`，`content string`，`content_type? string="user_guide"`，`domain? string 或 null`，`language? string="zh"`，`keywords? string[]` |
| <a id="model-domaincreaterequest"></a>`DomainCreateRequest` | `name string`，`label_zh? string`，`label_en? string`，`description_zh? string`，`description_en? string`，`databases? object[]`，`keywords? string[]`，`timezone? string="UTC"`，`currency? string="USD"` |
| <a id="model-domainupdaterequest"></a>`DomainUpdateRequest` | `label_zh? string 或 null`，`label_en? string 或 null`，`description_zh? string 或 null`，`description_en? string 或 null`，`databases? object[] 或 null`，`keywords? string[] 或 null`，`timezone? string 或 null`，`currency? string 或 null` |
| <a id="model-executerequest"></a>`ExecuteRequest` | `sql string`，`database? string`，`dialect? string="ansi"`，`max_rows? integer=100` |
| <a id="model-feedbackrequest"></a>`FeedbackRequest` | `query_id? string`，`session_id? string`，`nl_input? string`，`sql_generated? string`，`sql_final? string`，`rating? integer=0`，`feedback_text? string`，`domain? string` |
| <a id="model-llmproviderupdate"></a>`LLMProviderUpdate` | `enabled? boolean 或 null`，`api_key? string 或 null`，`base_url? string 或 null`，`models? string[] 或 null` |
| <a id="model-llmsettingsupdate"></a>`LLMSettingsUpdate` | `default_model? string 或 null`，`fallback_model? string 或 null`，`max_tokens? integer 或 null`，`providers? map<LLMProviderUpdate> 或 null` |
| <a id="model-loginrequest"></a>`LoginRequest` | `email string`，`password string` |
| <a id="model-queryrequest"></a>`QueryRequest` | `nl_text string`，`session_id? string`，`domain? string="default"`，`database? string`，`dialect? string="ansi"`，`schema_ddl? string`，`schema_notes? string`，`num_candidates? integer=3`，`execute? boolean=false`，`validate? boolean=true`，`link_schema? boolean=true`，`model? string 或 null`，`plan_id? string="request_query"`，`auto_plan? boolean=false`，`metrics? string[]`，`metric_catalog_version? string`，`metric_dimensions? string[]`，`metric_filters? map<string>`，`metric_grain? ""/day/week/month` |
| <a id="model-queryresponse"></a>`QueryResponse` | `query_id string`，`session_id? string`，`status? completed/failed="completed"`，`plan_id? string="request_query"`，`workflow_ids? string[]`，`llm_calls? integer=0`，`llm_usage? object`，`llm_audit? object`，`nl_text string`，`language? string`，`intent? string`，`confidence? number=0.0`，`candidates? CandidateResult[]`，`primary_sql? string 或 null`，`validation? object 或 null`，`linked_tables? string[]`，`linked_columns? object[]`，`execution? object 或 null`，`plan_output? object`，`plan_selection? object`，`applied_rules? object[]`，`errors? string[]`，`warnings? string[]`，`source? string="database"`，`source_note? string` |
| <a id="model-ragsettingsupdate"></a>`RagSettingsUpdate` | `bm25_weight? number 或 null`，`vector_weight? number 或 null` |
| <a id="model-registerrequest"></a>`RegisterRequest` | `username string`，`email string`，`password string` |
| <a id="model-registerserverrequest"></a>`RegisterServerRequest` | `name string`，`server_type? database/knowledge/vector/learning/external="external"`，`transport? sse/stdio="sse"`，`host? string="127.0.0.1"`，`port? integer=8080`，`description? string` |
| <a id="model-ruleaddrequest"></a>`RuleAddRequest` | `id string`，`description? string`，`pattern? string`，`enforce? string[]`，`sql_template? string` |
| <a id="model-sqlrequest"></a>`SQLRequest` | `sql string`，`dialect? string="ansi"`，`target_dialect? string` |
| <a id="model-subagentqueryrequest"></a>`SubagentQueryRequest` | `nl_text string`，`domain? string`，`database? string`，`context? object 或 null`，`execute? boolean=false`，`num_candidates? integer=1`，`metrics? string[]`，`metric_catalog_version? string`，`metric_dimensions? string[]`，`metric_filters? map<string>`，`metric_grain? ""/day/week/month` |
| <a id="model-termaddrequest"></a>`TermAddRequest` | `term string`，`term_en? string`，`description? string`，`expression? string`，`mapping_type? derived_column/filter_condition/table_ref="derived_column"`，`table? string 或 null`，`condition? string 或 null`，`precision? integer 或 null`，`tags? string[]` |
| <a id="model-tokenresponse"></a>`TokenResponse` | `access_token string`，`token_type? string="bearer"`，`user UserResponse` |
| <a id="model-userresponse"></a>`UserResponse` | `id integer`，`username string`，`email string`，`tenant_id? integer=1`，`avatar_url? string`，`created_at string` |
