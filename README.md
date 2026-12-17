# 开题手记 v2.1

面向高中科研开题的师生工作台。学生可从自己使用的 Agent 原生连接 Remote MCP，在网页核对阶段成果并提交申请；教师配置动态 Stage、Worksheet 与 Teaching Skill，并作出正式审查决定。

项目组新成员先读[上手指南](docs/team-onboarding.md)，按软件开发者、网站部署者或测试反馈者的角色开始。

学生登录后，点击 **在 Codex 中开始**，发送预填消息，按提示确认授权。已接入的学生可从研究分支直接继续。参见[首次使用与连接恢复](docs/codex-start.md)。

## 本地启动

在仓库根目录运行，需 Python 3.12（网站最低支持 3.10）。

```powershell
python -m pip install -r proposal_app/requirements-agent.txt
python -B -m proposal_app.server --db proposal_app/local_data/demo.sqlite3 --port 8767
```

打开 [本地演示站](http://127.0.0.1:8767/)。新建演示库生成学生 `student`、`student2` 和老师 `teacher`，密码均为 `yanjiu123`。如需连接 Remote MCP 或准备远程实例，见[运行与部署准备](proposal_app/README.md)。

## 从哪里开始

| 要做什么 | 入口 |
| --- | --- |
| 了解 Agent 原生接入 | [官方 Agent 指南](docs/agent.md) · [运行与部署准备](proposal_app/README.md) |
| 了解师生怎么用 | [师生使用指南](docs/开题手记-设计思路与师生使用指南.md) · [官方 Agent 指南](docs/agent.md) |
| 开发和验收 | [应用流程与数据边界](docs/current-application-flow.md) · [运行、打包及测试](proposal_app/README.md) |
| 修改教学规则 | 在教师工作台更新 Teaching Skill Registry；仓库种子仅用于新活动的初始内容 |

网页资源位于 `proposal_app/static/`。学生、教师和管理员共用 [动态工作台](http://127.0.0.1:8767/manage.html)：学生管理分支、阶段申请和 Worksheet；教师配置 Stage、Worksheet、Skill 与量规，审查申请、写反馈并按需生成学习分析；管理员维护账号与活动分配。

## Agent 原生接入（v2.1）

从 `proposal_app/requirements-agent.txt` 安装官方 MCP Python SDK 依赖。启动本地服务后访问 `/agent.md` 查看客户端原生 Remote MCP 接入步骤；Codex MCP endpoint 为 `/mcp`，Bootstrap Skill 为 `/skills/research-tutor/SKILL.md`。远程部署必须明确设置规范公开 origin：

```sh
python -m pip install -r proposal_app/requirements-agent.txt
AGENT_PUBLIC_ORIGIN=https://research.example.edu python -m proposal_app.server --db /srv/research.sqlite3 --host 0.0.0.0 --port 8767 --no-demo --agent-origin "$AGENT_PUBLIC_ORIGIN"
```

OAuth issuer/resource 以 `--agent-origin` 为准，不信任 Host 或转发头。TLS 应由受信任的反向代理提供，并将 `/mcp`、OAuth discovery/authorization/token 路径代理到同一个应用端口。学生在官方授权页同意后，可从学生工作台的 **首次使用与连接管理** 查看、管理或撤销授权。数据库启动迁移只增加 Agent/OAuth/Research Session 表，不转换旧绑定为 Agent 身份，也不改动研究记录及历史对话。

## v2 数据迁移

启动时会在 SQLite 中自动运行可重复的增量迁移。旧项目生成 Main Branch，原研究对象、版本、关系、引用快照、Proposal 和文件保留原 ID 与内容；旧的学生自确认只作为未验证的迁移来源，不会变成教师批准。迁移前备份数据库文件；可先复制数据库到临时路径，用下述本地启动命令验证后再启动正式实例。
