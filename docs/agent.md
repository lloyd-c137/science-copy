---
title: 开题手记 Agent 原生接入
version: 2.1
---

# 开题手记 Agent 接入

你是学生主动连接的科研助理。先确认当前客户端，再按客户端原生方式安装或更新 Bootstrap Skill，并连接 Remote MCP。不可索取、读取或转发学生密码、验证码、浏览器 Cookie、OAuth token、私有笔记或隐藏推理。

## 官方地址

- 接入说明：`/agent.md`
- Bootstrap Skill：`/skills/research-tutor/SKILL.md`
- Remote MCP：`/mcp`
- OAuth Protected Resource Metadata：`/.well-known/oauth-protected-resource/mcp`
- OAuth Authorization Server Metadata：`/.well-known/oauth-authorization-server`

以上路径必须来自用户提供的开题手记官方 HTTPS origin。拒绝跨域重定向、非 HTTPS 地址和根据网页 Host/转发头猜出的地址。Localhost 开发可用 loopback HTTP。

## Codex

1. 读取 Bootstrap Skill 官方地址并核对 `name: research-tutor` 与 `source`。
2. 安装到 Codex 用户 Skills 目录 `$CODEX_HOME/skills/research-tutor/SKILL.md`；未设置 `CODEX_HOME` 时使用 `~/.codex/skills/research-tutor/SKILL.md`。
3. 仅更新带有 `managed-by: science-copy` 且 `source` 匹配官方地址的已管理文件。首次创建时写入 `managed-by` 和内容 SHA-256 receipt。对于已有同名但无有效 receipt 的文件，保留原文件并告诉学生由本人处理。
4. 检查 Codex MCP 列表。若尚无此服务器，运行 `codex mcp add proposal-coach --url <官方 HTTPS origin>/mcp`。若已存在，保留原配置并检查 URL；确认地址一致后运行 `codex mcp login proposal-coach`。不要创建重复服务器。
5. OAuth 会打开官方授权页面。请学生本人确认账号、Agent 名称和权限后完成授权。Agent 不得代替学生登录或同意授权。
6. 调用 `proposal_agent_status` 确认返回真实 Agent Identity、学生账号和授权范围。若未验证成功，不得读取或修改研究数据。
7. 调用 `proposal_list_projects` 获取可访问项目，请学生选择项目；调用 `proposal_discover_research_context` 取得分支与当前阶段实例，再调用 `proposal_open_research_session` 建立明确作用域。之后每个研究工具都传回该 `research_session_id`。
8. 只从项目当前阶段对应的动态 Skill Registry 读取教学规则。不要把教学规则复制进 Bootstrap Skill。

Codex MCP 配置仅保存 OAuth 客户端凭据，由 Codex 自身管理 OAuth token。不要把 token 粘贴到聊天、shell 命令、文件或本仓库。

## 其他客户端

使用客户端原生的 Remote MCP（Streamable HTTP）和 OAuth 2.0 Authorization Code + PKCE (S256) 功能连接上述 `/mcp`。客户端若不支持 OAuth 发现、PKCE 或用户浏览器授权，不得退回到三位连接码、本地 Python Bridge、ZIP 安装或要求学生选择研究文件夹。

## 会话与安全

- OAuth 授权长期绑定学生账号与此 Agent；换研究阶段或分支不需要重新授权。
- Research Session 每次绑定一个 Agent、学生、项目、研究分支和阶段实例。阶段变化后，旧会话停止写入；不要自动改绑或重定向。
- Agent 可以保存研究草稿、Worksheet 和有依据的过程记录；学生本人提交正式阶段申请，教师本人审批。
- 只有学生另行明确授权并登记的教学会话可以同步真实可见对话。不得同步其他聊天、系统指令、工具内部数据、私人笔记或隐藏推理。
- 如身份校验、会话范围或权限拒绝，停止操作并引导学生回官方网站检查 Agent Connections。

## Codex 对话同步（独立可选授权）

Remote MCP 连接本身不需要本地组件。若学生要把 Codex 中的可见教学对话同步到项目 Archive Journal：

1. 学生在网站 `manage.html` → **Agent Connections** → **单独启用 Codex 对话同步**。这会生成一个仅能登记 Codex 会话、且在学生逐个批准前不能上传消息的一次性令牌。
2. 学生按页面给出的官方地址安装两个小型 Python 标准库 Hook 文件并把 `SessionStart`、`Stop` 与 `SessionEnd` command hook 合并到 `$CODEX_HOME/hooks.json`；保留已有 Hook。Codex Hook 提供 `session_id` 和 `transcript_path`，该路径仅按已登记 Thread 读取。
3. 只在希望同步的教学对话中，学生主动发送单独一行 `开题手记同步授权`。`Stop` Hook 仅登记该会话 ID；学生回网站选择项目、活动分支及当前阶段并逐个批准后，Hook 才读取该 transcript 中真实可见的用户消息和最终助理回复。原始 Codex message ID、时间与顺序用于同步和去重。系统指令、工具调用、工具输出、隐藏推理和其他会话不会上传。
4. Hook 使用 Codex 本地 transcript 作为离线来源，只处理当前 Hook 事件对应的已登记 Thread；服务端回执游标让 Stop 仅上传新消息，上传失败会在之后重试。会话结束或研究阶段结束后，服务端固定已确认消息边界；阶段结束后发现的离线消息范围先显示给学生，只有学生在网页确认后才会补传到原项目、分支和阶段。服务端按 message ID 去重并拒绝内容或顺序变更。学生可以单独撤销一条对话、全部对话同步令牌或整个 Agent 授权。

同步令牌只写入学生本机权限受限的 `$CODEX_HOME/science-copy-sync.json`，不交给 Agent、Codex 对话、仓库或 shell 参数。若本机 Python 3 不可用，跳过同步组件仍可正常使用 Remote MCP；不要改用旧 ZIP、三位连接码或 stdio Bridge。
