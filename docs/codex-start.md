# 在 Codex 中开始科研讨论

登录开题手记学生账号，从教学工作台的研究分支点击 **在 Codex 中开始**。个人设置中也有 **连接 Codex 与管理授权**。校内网站的教程在 `/agent-connections.html#setup`，本机演示可打开[接入教程](http://127.0.0.1:8767/agent-connections.html#setup)。

![学生接入页，合成演示数据](codex-start/first.png)

## 第一次使用

1. **打开 Codex**。点击按钮，出现浏览器确认框时允许打开应用。部分版本会显示“打开 ChatGPT”。还没有应用时，从 [OpenAI 官方页面](https://learn.chatgpt.com/docs/app) 选择适合 Mac 或 Windows 的版本，安装、登录，进入 Codex，再回网站点击。
2. **发送预填消息**。核对其中的学校网址，点击发送。无需选择课题文件夹。应用可能要求你确认配置变更，只允许与学校接入有关的操作。
3. **确认授权**。在学校页面核对学生账号、客户端和权限。需要保存草稿时保留写入选项。本人点击授权，等待返回客户端。没有自动跳转时点击“返回 Codex”。

回到开题手记，看到“已连接”表示这个学生账号已有经过核验的有效授权。核对 Codex 中的账号和研究任务再继续。保存草稿和正式提交是两件事，申请由学生提交，审批由教师完成。

## 继续研究和恢复连接

- **之前用过**。在工作台选中项目，点击所需分支的按钮。Codex 会根据服务器保存的进度继续，新对话不含未保存的本地聊天。若只读，仍可讨论。
- **没有打开、点了取消或没有预填**。点击“复制接入指令”，手动打开 Codex，新建对话，粘贴并发送。浏览器不允许复制时，可选中页面显示的消息。不要粘贴密码或授权码。
- **连接中断或拒绝授权**。想继续时重新点击入口，发送消息。不要重复使用过期的授权页。刚完成配置但对话还没识别时，按提示新建对话再发一次，必要时重启应用。
- **换电脑或换账号**。网站显示的是账号授权，不能确认每台电脑。检查当前学生身份。账号不符时先停止，回到原账号的“授权记录与可选的对话同步”撤销对应授权，再登录正确账号连接。撤销不会删除已经保存的成果。
- **找不到任务**。在工作台核对项目和分支，未分配时联系教师。服务暂时不可用时，稍后点击“重新检查”。对话同步需单独选择和授权。

![可展开的首次使用教程](codex-start/tutorial.png)

## 验收记录与复现

以下均使用合成演示数据和本机回环地址。网页操作、桌面预填和隔离客户端调用分段验证。未在个人会话发送消息。

| 环节 | 观察 |
| --- | --- |
| Chrome 159、macOS 26.2、桌面 26.1212.42035 | 网页点击后 Chrome 提示“打开 ChatGPT”。确认后 Codex 新对话显示完整中文预填和发送按钮。应用沿用已有工作区，未要求选择文件夹。取消打开后可复制，页面保持尚未连接。 |
| 授权与首次连接 | 隔离 HOME、CODEX_HOME 和凭据文件，真实 CLI 0.178.0-alpha.5。读取官方脚本并核验哈希，执行首次配置。用独立 Chrome 测试上下文打开 CLI 同一授权请求，通过演示学生授权，自动回调并成功换取凭据。初测仅发现读取范围，修正资源发现后复测可选读取和草稿写入。 |
| 教学上下文 | Codex app-server 的 skills/list 发现已启用的 research-tutor。mcpServerStatus/list 发现 22 个工具。经 mcpServer/tool/call 核验学生身份，列项目、查分支、打开研究会话、列出并读取适用的版本 1 教学 Skill 和 8 份引用，读取教师反馈和工作簿列表。未启用同步。 |
| 再次进入 | 同一配置再次运行返回 unchanged、reuse、o_auth。第二次启动独立 Codex 进程，在同一学生、项目、分支及阶段实例打开新研究会话。测试库共 1 个已核验身份和 2 个研究会话，授权批准与令牌交换各一次。另在只读隔离账号验证了网页撤销。 |
| 边界 | 工具调用由测试端驱动，未让模型自主执行预填内容，未验证第一句实际教学回复。Windows 仅核对官方资料和协议构造。未卸载客户端，未连接学校线上环境。 |

![已连接的合成账号](codex-start/connected.png)
![取消打开并复制后仍未连接](codex-start/cancel-copy.png)

### 工程复现

使用独立演示库，按[运行说明](../proposal_app/README.md)安装依赖。浏览器测试需要 Chrome、Playwright 和全新数据库，测试会修改合成记录。Bootstrap 测试使用已安装的 Codex CLI 和 Node，在临时目录中验证同地址别名复用、更新、保留本地编辑和冲突保护。

```sh
python -m proposal_app.server --db /tmp/coach-demo.sqlite3 --port 8876
# 另开终端
npm ci --ignore-scripts
node proposal_app/test_codex_bootstrap.cjs
mkdir -p output/playwright
DEMO_PASSWORD=yanjiu123 SCREEN_DIR="$PWD/output/playwright" node proposal_app/test_teaching_flow.cjs
python -m unittest proposal_app.test_agent_connection.AgentConnection proposal_app.test_v2_platform -v
```

按 [OpenAI Deep Links 文档](https://learn.chatgpt.com/docs/app/commands#deep-links)，入口为 `codex://new?prompt=` 加 `encodeURIComponent` 编码的消息，省略 path。旧版 `plugin-path.js` 的本地目录流程不参与。已有会话链接需要客户端可定位的真实对话编号，服务器只有可选的同步登记信息，无法证明对应当前设备，因此新开对话从平台恢复。项目和分支编号只用于选择，权限和阶段以服务器重新核对为准。

发布时固定学校 HTTPS 地址，访问网站的地址须完全一致。指南中的脚本哈希用于检测版本错配，信任依赖已核实的学校站点和 HTTPS。仅本地开发允许回环 HTTP。首次安装可能受客户端网络、写入或工具刷新策略限制。已有同名非受管文件、不同来源或无回执时保留原件。没有适用本机运行时时可直接读官方 Bootstrap，无法使用原生连接功能时停止并请学校支持处理。
