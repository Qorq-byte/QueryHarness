# QueryHarness 前端验收与设计说明

[返回验收](full-project-acceptance.md) · [入口和控件](results/full-project/ui-controls.md) · [逐项控件表](results/full-project/ui-controls.csv) · [前后端映射](full-project-interface-matrix.md) · [性能测量](full-project-performance.md)

## 验证范围

使用 gstack /browse 检查 DOM、网络、控制台、截图和键盘操作。三份构建入口提供首页、登录与注册、工作台。工作台共 12 个面板，访问权限依角色和发布状态裁剪。静态检查 342 个控件与输入，包括 159 个按钮。各分支和事件都做了映射，未声称人工点击了所有可能状态。浏览器覆盖两套环境。

- 独立登录站点使用临时 MySQL、真实 SQLite、临时领域与本地索引。工作台显示模拟模式，未调用付费提供商。
- `scripts/browser_qa_server.py` 受控夹具限定在本机，使用 SQLite 与确定性模型响应。可稳定触发空结果、错误、慢响应、取消、重试及限权，适合验证浏览器协议。注册拒绝另有一次前端拦截测试；成功注册由独立站点验证。

## 关键截图

下列文件均为原始截图。不同批次的账号、查询和视口可能不同，用于核对入口和布局。移动响应数据单独记录。

| 场景 | 优化前 | 优化后 |
|---|---|---|
| 首页 | [旧版](results/full-project/before-home.png) | [新版](results/full-project/after-home.png) · [窄屏](results/full-project/after-home-mobile.png) |
| 注册 | [旧版](results/full-project/before-register.png) | [新版](results/full-project/after-register.png) · [窄屏](results/full-project/after-register-mobile.png) |
| 工作台 | [旧版](results/full-project/before-workspace.png) | [新版](results/full-project/after-workspace.png) · [1440](results/full-project/workspace-1440x900.png) · [768](results/full-project/workspace-768x1024.png) |
| 手机查询 | [建议被裁切](results/full-project/before-mobile.png) | [390 × 844](results/full-project/workspace-390x844.png) · [手机指标](results/full-project/metric-mobile.png) |
| 查询结果 | [旧版](results/full-project/before-result.png) | [新版](results/full-project/after-result.png) · [最终运行版本](results/full-project/final-result.png) |
| SQL 编辑与执行 | [旧版](results/full-project/before-workbench.png) | [SQLite 真实三行](results/full-project/after-workbench.png) |
| MCP | [旧版](results/full-project/before-mcp.png) | [绑定工具返回表名](results/full-project/after-mcp.png) |

## 操作路径与结果

下表的工作台入口均从 `/workspace` 开始。浏览器实测、函数测试、后端回归和外部待验分开标明。没有独立页面的功能按所属面板列出。

| 功能与入口 | 原状或风险 | 现有行为及本轮处理 | 验证结果 |
|---|---|---|---|
| 1 首页 `/` | 注册跳往登录，演示文案和真实操作不符 | 保留机器人和品牌，明确使用条件，修正入口、图标、动效与资源 | 页面、链接目标和截图通过，外站只核对地址 |
| 2 登录 `/login` | 错误含糊、隐藏表单可能可交互 | 标签、提交互斥、隐藏区 inert、字节限制及明确错误 | 注册后登录、刷新、退出与再次登录通过 |
| 3 注册 `/register` | 邀请状态说明不足 | 独立入口，确认密码，邀请码随注册请求发送 | 拒绝路径及真实 201 通过 |
| 4 主工作台 | 入口层级混杂 | 分组侧栏、折叠、当前项和角色可见性 | 桌面、平板和手机访问通过 |
| 5 自然语言 `#query` | 写死计划、范围不清 | 计划、目标、执行开关和输入辅助，展示步骤与来源 | 元数据与脚本模型通过，真实模型待验 |
| 6 多轮智能对话 | 取消或切换后可能串结果 | 请求隔离、取消、失败重试、Enter 发送、Shift+Enter 换行与输入法保护 | 浏览器连续请求与函数测试通过 |
| 7 SQL 工作台 `#workbench` | 数据源和方言不一致 | 显示连接名、真实方言、行限 | 真实 SQLite 和错误表名通过 |
| 8 编辑器 | 工具输出与输入难区分 | 格式化、结构分析、校验、翻译、复制、快捷执行 | SQL 工具回执与目标方言核对通过 |
| 9 执行结果 | 列顺序、NULL、长表和截断含糊 | 共用固定表头与局部滚动，按列映射，分页、复制本页、CSV 导出 | React 和 CSV 函数回归，实际三行及零行通过 |
| 10 数据源 `#connect` | 句柄和配置容易混淆 | 测试、连接、断开、重连分别反馈 | [连接页面](results/full-project/after-connect.png)，真实重连通过 |
| 11 连接配置 | 刷新需重新输入 | 只保存本机非密钥字段，按需填入 | 本机保存和重新填入通过，凭据仍需用户输入 |
| 12 结构 `#schema` | 切换或离线时状态过期 | 取消过时读取，刷新快照，失败回退本机搜索 | [实表刷新](results/full-project/after-schema.png)，断开后无假数据 |
| 13 表结构 | 行数静态化、长表字段缺失 | 估算值按行展示，未知值不伪造，展开全部字段 | 电商 3 张表和目录回归通过 |
| 14 领域 `#domain` | 写入冲突和返回状态不清 | 保留映射，显示写入结果和冲突 | [临时领域](results/full-project/after-domain.png)，增改删通过 |
| 15 业务术语 | 改名可覆盖现有键 | 重名 409，映射随领域进入选表 | 浏览器和 API 回归通过 |
| 16 业务规则 | 名称冲突和同步歧义 | 校验写入，保留旧规则与业务语义 | 创建、改动、删除和冲突测试通过 |
| 17 指标 `#metrics` | 只有 API 入口 | 按目录选择范围、预览 SQL 或只读执行 | 手机菜单真实执行 order_count=3，目标业务口径待验 |
| 18 工作流 `#workflow` | 模拟与运行有差异 | 计划选择对齐，列表、统计、轨迹与详情 | 页面读取和 8 个计划回归通过，预览保持受限 |
| 19 模型 `#settings` | 保存和激活易混淆 | 展示真实运行模型、模拟状态、上限、持久性及不匹配警告 | [设置页](results/full-project/after-settings.png)，无密钥回退通过，外部调用待验 |
| 20 RAG 配置 | 刷新成功与引擎状态混淆 | 读取运行值、按库刷新与受控清理 | [按库维护](results/full-project/after-rag.png)，已隔离断开库并恢复当前库 |
| 21 文档 `#documents` | 仅有上传 | 列出、搜索、显式替换、删除并检查索引 | [检索](results/full-project/after-documents.png)和[查询引用](results/full-project/after-citations.png)通过 |
| 22 MCP `#mcp` | 登记被显示为远端在线 | 明示目录、已绑定能力与参数，显示实际回执 | 错参拒绝，list_tables 返回 3 张表；独立传输另测 |
| 23 Agent 与子 Agent | 角色和范围受限 | 查询入口沿用授权实例，限定目标与能力 | 页面入口、租户、HTTP 与 MCP 回归，业务效果待验 |
| 24 历史 | 切换易污染并保存过多内容 | 本地按身份区分，最多 50 个会话、每个最近 10 轮摘要，保留旧版只读记录 | [历史面板](results/full-project/stage48-desktop-history.png)，选择、重开、窄屏通过 |
| 25 用户反馈 | 落库和进入队列难区分 | 显示实际持久性，支持修改 SQL 反馈 | 真实写入，重启后[单条四星评分](results/full-project/after-trend.png)显示 80% |
| 26 规则审批 `#learning` | 格式变化误判和计数陈旧 | 按条件及上下文挖掘，复核后提示 | [审批结果](results/full-project/after-learning.png)与[再次查询](results/full-project/after-applied.png)一致 |
| 27 个人设置 `#user` | 密码错误回执不明确 | 真实账号信息、密码和头像校验 | 浏览器改密还原、头像边界用例通过 |
| 28 多租户 | 共享模式操作入口未禁用 | 角色与不可变配置控制维护动作，服务端再次鉴权 | 同名租户与拒绝测试通过，跨主机未验 |
| 29 系统设置 | 未接通的偏好易误解 | 明确只读策略、驱动实际能力，禁用无效写入 | UI 契约和后端拒绝回归通过 |
| 30 文档与诊断 `/docs`、`/health` | 页面与机器就绪含义不同 | 保留机器判定，显示测试模式和原因 | Swagger UI 96 个操作，健康 200、离线就绪 503 |

## 设计与工程规则

- [工作台主题](../../frontend_design/workspace/theme.css)定义文字、次要文字、边界、背景、强调、警告、失败和焦点。查询为主要行动，工具采用低强调按钮，危险操作需说明影响范围。代码用 JetBrains Mono，界面沿用本地 Barlow 和系统中文字体。深色跟随系统。[深色预览](results/full-project/after-theme.png)在测试标签页临时启用深色 CSS 规则，仅供视觉复核，没有切换操作系统或进行全面 WCAG 认证。
- [工作台模块](../../frontend_design/workspace/)按连接、结构、文档、领域、指标、对话、结果、历史、设置和维护等职责拆分。共用传输和异步读取逻辑，处理空响应、业务失败、中断和重试。切换会话取消原请求，SSE 不自动回放 JSON。窗口事件监听在卸载时解绑。历史持久化失败不影响当前结果，跨标签用 storage 事件重读。导出功能有函数回归，未逐浏览器验证剪贴板策略。
- [视口样本](results/full-project/viewports.json)涵盖 1920×1080、1440×900、1366×768、1280×720、1024×768、768×1024 和 390×844。84 个面板状态均无根或面板横向溢出，未发现可见输入缺少标签、按钮缺名或查询发送区越界。另测 375×812、对话框初始焦点、Tab 循环与 Escape。未全量检查每个动态弹窗、辅助设备或其它浏览器内核。
- `browser_qa.ps1` 完成 17 处 PASS，`browser_qa_main_path.ps1` 完成 14 处 PASS 和终态成功标志，`browser_qa_views.ps1` 完成 84 项与一条真实指标查询。四次 SSE 无 JSON 重放。验收日志包含无页面图标的健康地址所触发的 favicon 404、模拟模式下 readiness 503、浏览器表单启发式提示。所测主路径没有未捕获脚本异常。前端页面使用同源图标，框架 Swagger UI 的公网资源仍依赖所在环境网络。
