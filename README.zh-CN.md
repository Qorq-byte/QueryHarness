# QueryHarness

[![MVP checks](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/Qorq-byte/QueryHarness/actions/workflows/checks.yml)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/License-MIT-3DA639.svg)](LICENSE)

[English](README.md) · **简体中文** · [繁體中文](README.zh-TW.md) · [日本語](README.ja.md)

**用自然语言提问，先看 SQL，再决定是否执行。**
QueryHarness 会展示引用的表和校验结果。网页工作台和 API 都通过固定工作流执行只读检查，限制返回行数。

[快速开始](#快速开始) · [配置与 API 示例](docs/guides/setup.zh-CN.md) · [支持的数据库](docs/support-matrix.md)

![QueryHarness 展示了查询 SQLite 表名的 SQL 和返回的 orders、products、users 三张表](docs/optimization/results/full-project/final-result.png)

## 快速开始

准备 **Python 3.12+**、**Node.js 22+** 和 **MySQL 8**。在 MySQL 中分别为账号和应用数据建库。以下命令使用 Bash，也可参考 [PowerShell 步骤](docs/optimization/full-project-operations.md)。

```bash
git clone https://github.com/Qorq-byte/QueryHarness.git
cd QueryHarness
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]" -c constraints.txt
npm ci --ignore-scripts && npm run build:frontend
[ -e .env ] || cp .env.example .env
```

启动本地演示前，编辑 `.env`。

- 用 `AUTH_MYSQL_*` 配置账号库，用 `MYSQL_*` 配置应用库。
- 将 `JWT_SECRET` 设为至少 32 个字符的随机值，另设 `REGISTRATION_TOKEN` 作为注册邀请码。
- 核对 `ADMIN_USER_IDS`。在全新账号库中，默认值 `[1]` 会将管理员权限授予首个注册用户。

```bash
LITELLM_LOCAL_MODEL_COST_MAP=True LLM_MOCK_MODE=1 RAG_EMBEDDING_PROVIDER=mock python main.py
```

演示使用模拟语言模型和模拟向量。要根据自己的业务问题生成 SQL，请先[接入真实模型](docs/guides/setup.zh-CN.md#接入真实模型)。

## 试一次只读查询

1. 打开第二个终端，在项目根目录[创建 SQLite 示例库](docs/guides/setup.zh-CN.md#创建-sqlite-示例库)。
2. 使用邀请码[注册](http://127.0.0.1:8001/register)，以管理员身份[登录](http://127.0.0.1:8001/login)。在[数据库连接](http://127.0.0.1:8001/workspace#connect)中选择 SQLite，连接 `qh-demo.sqlite3`。
3. 在[智能查询](http://127.0.0.1:8001/workspace#query)勾选「只读执行」，输入 `列出当前数据库中的所有表名`，即可复现截图中的结果。查询表名无需调用模型。
4. 在 [SQL 工作台](http://127.0.0.1:8001/workspace#workbench)选择同一个库，按状态统计订单数量。

```sql
SELECT status, COUNT(*) AS order_count
FROM orders
GROUP BY status
ORDER BY status;
```

```text
status     order_count
cancelled  1
completed  4
```

## 文档

[API 与 MCP](docs/usage.md) · [工作流图](docs/runtime-flow.md) · [部署指南](docs/optimization/full-project-operations.md) · [常见问题](docs/guides/setup.zh-CN.md#常见问题)

[参与贡献](CONTRIBUTING.md) · [安全政策](SECURITY.md) · [MIT 许可证](LICENSE)
