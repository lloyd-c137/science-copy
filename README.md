# 开题手记 v2.0

面向高中科研开题的师生工作台。学生在 Codex 与 AI 教练讨论，在网页核对阶段成果并提交开题稿。老师可以在网页手工审阅，也可以请 Codex 辅助整理建议，再发布正式决定。

项目组新成员先读[上手指南](docs/team-onboarding.md)，按软件开发者、网站部署者或测试反馈者的角色开始。

## 本地启动

在仓库根目录运行，需 Python 3.12（网站最低支持 3.10）。

```powershell
python -B -m proposal_app.server --db proposal_app/local_data/demo.sqlite3 --port 8767
```

打开 [本地演示站](http://127.0.0.1:8767/)。新建演示库生成学生 `student`、`student2` 和老师 `teacher`，密码均为 `yanjiu123`。如需体验从网页打开 Codex、安装 Research Coach 插件或创建课堂账号，见[运行与打包](proposal_app/README.md)。

## 从哪里开始

| 要做什么 | 入口 |
| --- | --- |
| 了解网站、Codex 和插件如何配合 | [系统架构简介](docs/开题手记-系统架构简介.md) |
| 了解师生怎么用 | [师生使用指南](docs/开题手记-设计思路与师生使用指南.md) · [插件安装与排查](docs/开题手记-插件安装与使用.md) |
| 开发和验收 | [应用流程与数据边界](docs/current-application-flow.md) · [运行、打包及测试](proposal_app/README.md) |
| 修改教学规则 | [学生 Skill](skills/research-proposal-coach/SKILL.md) · [老师 Skill](skills/research-proposal-review/SKILL.md) |

网页资源位于 `proposal_app/static/`。学生、教师和管理员共用 [动态工作台](http://127.0.0.1:8767/manage.html)：学生管理分支、阶段申请和 Worksheet；教师配置 Stage、Worksheet、Skill 与量规，审查申请、写反馈并按需生成学习分析；管理员维护账号与活动分配。

## v2 数据迁移

启动时会在 SQLite 中自动运行可重复的增量迁移。旧项目生成 Main Branch，原研究对象、版本、关系、引用快照、Proposal 和文件保留原 ID 与内容；旧的学生自确认只作为未验证的迁移来源，不会变成教师批准。迁移前备份数据库文件；可先复制数据库到临时路径，用下述本地启动命令验证后再启动正式实例。
