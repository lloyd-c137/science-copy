# 运行、部署准备与验证

本地服务复用 Python、SQLite 和现有师生登录系统。安装 Python 3.12 后，在仓库根目录安装 Remote MCP 依赖并启动：

```sh
python -m pip install -r proposal_app/requirements-agent.txt
python -m proposal_app.server --db proposal_app/local_data/demo.sqlite3 --port 8767
```

访问 `/agent.md` 获取客户端接入说明；学生从 `/manage.html` 的 **首次使用与连接管理** 管理授权。正式远程实例需使用独立教学数据库和 HTTPS 反向代理，按根目录 [README](../README.md) 设置固定 `AGENT_PUBLIC_ORIGIN`。部署前先备份 SQLite 文件，并在临时副本上启动验证自动迁移；不会把历史插件设备、阶段绑定或本地对话自动转成 Agent Identity。

## Codex Remote MCP

学生在工作台点击 **在 Codex 中开始**，确认打开应用并发送消息。参阅[学生教程与验收记录](../docs/codex-start.md)。部署应同时发布同源的 `/agent.md`、`/codex-bootstrap.mjs`、`/skills/research-tutor/SKILL.md` 和 `/mcp`。请保留文件原始字节，脚本内容经过哈希核对。更新版本时一并刷新代理缓存。

只在官方授权页由学生本人登录并同意范围。之后 Agent 用 `proposal_agent_status` 验证身份、先读取项目上下文，再为选定的项目/分支/当前阶段开启 Research Session。研究阶段或分支变化后读取新上下文并新开会话，不重新 OAuth 授权。不得回退到旧 ZIP、三位码、本地 stdio MCP、强制工作目录或 `/coach` 本机启动路径。

## Codex 对话同步

对话同步不参与 Agent 连接，默认关闭。学生可在“授权记录与可选的对话同步”中单独启用 Hook，再对希望登记的教学聊天发送单独一行 `开题手记同步授权`。学生需回网页选择项目、活动分支和当前阶段并逐个批准后，Hook 才同步该 Codex transcript 中真实可见的用户消息与最终助理文本。`Stop` 按服务端回执游标持续增量同步；阶段结束时冻结已确认范围，离线期间的新消息会先作为待确认范围显示给学生，确认后才补传到原研究阶段。会话结束由 `SessionEnd` 固定在线可见的最终边界。系统/工具/隐藏推理及其他会话不会上传。消息按原始 Codex ID 去重；学生可撤销单条会话或全部同步授权，历史归档保留。

## 核心回归

使用已安装 MCP SDK 的环境运行高信号测试：

```sh
python -m unittest proposal_app.test_agent_connection proposal_app.test_v2_platform -v
node --check proposal_app/static/agent-connections.js
node --check proposal_app/static/manage.js
```

`test_agent_connection` 使用隔离临时数据库及合成演示账号，覆盖真实 HTTP Remote MCP、OAuth PKCE/DCR/refresh/reuse/revoke、Research Session、Worksheet 操作、权限边界及对话同步；不连接真实学生数据。既有特定模块测试仍可单独运行，不要求为无关历史路径重复执行全量回归。

## 代码入口

| 功能 | 文件 |
| --- | --- |
| Web API、账号认证、增量迁移与资源作用域 | `server.py`、`v2_platform.py` |
| MCP SDK OAuth、Remote MCP 与 Agent Identity | `agent_connection.py` |
| 共享教学工具与业务服务适配 | `coach_mcp.py` |
| Codex 可见对话 Hook 与离线补传 | `codex_sync_hook.py`、`pilot_history.py` |
| Agent Connection 管理页 | `static/agent-connections.html`、`static/agent-connections.js` |
| Bootstrap Skill 与接入指南 | `../skills/research-tutor/SKILL.md`、`../docs/agent.md` |
