# 前端控件与操作清单

[下载 CSV 清单](ui-controls.csv)。按[三个构建入口](../../../../scripts/build-frontend.cjs)及其组件扫描到 **259 个控件源码位置**。合并公共字段实现并排除隐藏输入后保留 **255 个位置**。固定菜单和复用分支展开为 **342 条操作与字段记录**，其中有 159 项按钮、30 项链接及菜单链接。

## 使用方法

- 按页面或入口筛选，按源码位置和列号定位同一行的不同控件。编号小数点后的序号表示同一源码位置展开的不同用途。关联接口编号可在[双向映射表](../../full-project-interface-matrix.md)中查阅请求、返回、授权与异常。导航进入页面后自动拉取的接口按页面索引列出，切换面板本身不记为直接网络调用。
- 关联编号覆盖页面直接使用的 76 个后端操作。源码约束列记录控件或上层字段组声明的 disabled、readOnly、取值范围等。该列为空时仍可能存在业务校验、条件渲染或服务端限制。
- 静态检查核对了 JSX、React.createElement、普通 HTML 和共用组件的事件、提交路径、原生行为、路由或锚点。浏览器实测单列，未逐项核验的记录不能据此认定点击、布局或网络请求成功。具体浏览器场景由主验收报告记录。唯一外链只检查地址格式，没有访问站外页面。
- [工作区导航](../../../../frontend_design/workspace/Navigation.jsx)按已授权面板过滤，展开三个分组中的 11 个菜单目标及独立用户设置入口。页面权限和共享发布限制以 API 鉴权结果为准。列表行、已连接数据源、模型、工作流和历史记录按操作模板记录，运行时数量随数据变化。
- [账号表单](../../../../frontend_design/form.html)的底层 Field 输入由各调用处代表。[领域弹窗](../../../../frontend_design/workspace/Domains.jsx)的单行、多行输入按字段清单展开。上面合并的三个底层实现不会重复计入，另排除用户设置中供密码管理器识别账号的隐藏用户名字段。工作台复制、下载和本机历史均单独记录，不推断存在保存到服务器的操作。

## 按控件类型

| 类型 | 记录数 |
|---|---:|
| 下拉选择 | 25 |
| 复选框 | 5 |
| 多行输入 | 13 |
| 密码输入 | 10 |
| 对话框 | 5 |
| 折叠项 | 11 |
| 按钮 | 159 |
| 数字输入 | 4 |
| 文件选择 | 3 |
| 滑块 | 2 |
| 编辑表单 | 6 |
| 菜单链接 | 11 |
| 表单 | 10 |
| 输入框 | 44 |
| 链接 | 19 |
| 页签 | 15 |

## 按声明文件

| 文件 | 展开记录数 |
|---|---:|
| [frontend_design/form.html](../../../../frontend_design/form.html) | 15 |
| [frontend_design/landing_page.html](../../../../frontend_design/landing_page.html) | 15 |
| [frontend_design/workspace.html](../../../../frontend_design/workspace.html) | 46 |
| [frontend_design/workspace/Account.jsx](../../../../frontend_design/workspace/Account.jsx) | 15 |
| [frontend_design/workspace/Chat.jsx](../../../../frontend_design/workspace/Chat.jsx) | 15 |
| [frontend_design/workspace/Connections.jsx](../../../../frontend_design/workspace/Connections.jsx) | 25 |
| [frontend_design/workspace/Documents.jsx](../../../../frontend_design/workspace/Documents.jsx) | 22 |
| [frontend_design/workspace/Domains.jsx](../../../../frontend_design/workspace/Domains.jsx) | 42 |
| [frontend_design/workspace/History.jsx](../../../../frontend_design/workspace/History.jsx) | 5 |
| [frontend_design/workspace/Mcp.jsx](../../../../frontend_design/workspace/Mcp.jsx) | 20 |
| [frontend_design/workspace/Metrics.jsx](../../../../frontend_design/workspace/Metrics.jsx) | 15 |
| [frontend_design/workspace/Navigation.jsx](../../../../frontend_design/workspace/Navigation.jsx) | 20 |
| [frontend_design/workspace/Operations.jsx](../../../../frontend_design/workspace/Operations.jsx) | 22 |
| [frontend_design/workspace/QueryAnswer.jsx](../../../../frontend_design/workspace/QueryAnswer.jsx) | 11 |
| [frontend_design/workspace/QueryControls.jsx](../../../../frontend_design/workspace/QueryControls.jsx) | 21 |
| [frontend_design/workspace/Results.jsx](../../../../frontend_design/workspace/Results.jsx) | 9 |
| [frontend_design/workspace/Schema.jsx](../../../../frontend_design/workspace/Schema.jsx) | 8 |
| [frontend_design/workspace/Workbench.jsx](../../../../frontend_design/workspace/Workbench.jsx) | 16 |
