# 运行证据与权限边界

|验收层|状态|复核依据|
|---|---|---|
|本地评测|PASS|[逐会话判定](outcomes.csv)和评测 self-check。是否适合课堂另行判断|
|动态阶段、分支、权限、迁移|PASS|[test_v2_platform.py](../../../proposal_app/test_v2_platform.py) 测试启用顺序、插入任意阶段、停用、更新说明和要求、待审失效、回退及旧成果保留、成员移除、模板与版本、分析权限、教师修改保留|
|实际浏览器|PASS|[test_teaching_flow.cjs](../../../proposal_app/test_teaching_flow.cjs) 两个独立 Chrome 上下文，合成师生，工作簿 v1→驳回→v2→重新申请→批准→阶段改变，无 pageerror。另核对首页侧栏“审阅与学情 → 审批队列”和教学管理页都能打开对应版本|
|首次引导与恢复|PARTIAL|错误密码、正常登录、初访、刷新、师生分流和进入工作台用实际服务。断网与服务 503 后重试、待核验、只读、撤销、重连、已连接重访用受控接口响应。另在相同演示服务用 Chrome 实测展开 CodeHS 提示，调用退出接口、刷新、登录后回到原项目。账号和授权状态取自服务端，不依赖浏览器保存令牌|
|HTTP OAuth / MCP|PASS|[test_agent_connection.py](../../../proposal_app/test_agent_connection.py) 隔离测试账号、真实 SDK 服务，合成授权请求、令牌、身份、会话、Skill、模板、工作簿、刷新和撤销。未连接个人账号|
|自主找工具、真实登录、教学对话|NOT_RUN|本轮未重启用户 OAuth 与原生 Hook。仅做同步边界、历史保留及合成事件测试。离线 Tutor 工具调用为零|
|CodeHS|BLOCKED|未确认产品对象和接入契约，无校方测试账号，详见下节|
|安全|PARTIAL|本地角色、作用域、过期和文件隔离回归通过。未对外部服务测试，未认证所有历史接口|
|发布包与恢复|PASS|[部署说明](deployment.md) 针对空白教学库。校方环境尚未演练|
|教师校准与试用|AWAITING_TEACHER_DECISION|合成场景只支持教师复核，不是学生学习效果证据|

## CodeHS 与 Codex

本仓库对接的是学生授权的 Codex 等 Remote MCP 客户端。未找到 12 月 10 日会议原文核实名称。[CodeHS 官方集成说明](https://help.codehs.com/en/articles/6421413-breakdown-of-integrations-on-codehs)和[学校接入目录](https://codehs.com/integrations)列有学校排课、登录或 LMS 集成方案，不能据此确认本站有 API、Webhook、令牌或成绩写入权限。接入页已提供课程入口核对和求助指引。本站不接收 CodeHS 密码、不持有其凭据、没有数据交换或连接标志。

若确需 CodeHS，由校方先确认产品、租户、测试课和最小权限。在校方指定的 LMS 测试课程入口分别用授权教师和合成学生启动 CodeHS，核对身份、课程及作业是否匹配，再由管理员移除测试分配核对拒绝路径。记录脱敏时间与错误类别。当前 `BLOCKED_MISSING_CREDENTIALS`，协议、凭据期限、撤销方式及与本站交换范围均为 SPEC_GAP。上述入口只能验证校方接入，无法证明本站已集成。

## 隔离复现

在本分支根目录，Python 3.12、Chrome、Node 与已有 npm 锁文件。以下命令使用全新临时库，不要对已有班级执行。演示服务默认生成公开演示账号，仅可在回环地址使用。另开终端从项目 README 的演示说明取得演示密码，通过本地环境变量 DEMO_PASSWORD 传给测试。勿提交或记录密码。

```sh
uv venv --python 3.12
uv pip install -r proposal_app/requirements-agent.txt
npm ci --ignore-scripts --no-audit --no-fund
.venv/bin/python -m unittest proposal_app.test_v2_platform proposal_app.test_agent_connection proposal_app.test_service.ServiceFlow.test_project_files_are_read_only_and_account_scoped proposal_app.test_service.ServiceFlow.test_personal_access_and_stale_writes proposal_app.test_coach_mcp -v
python3 -m evals.teaching.run self-check
.venv/bin/python -B -m proposal_app.server --db "$(mktemp -d)/demo.sqlite3" --port 8876
# 另开终端，先提供演示口令
SCREEN_DIR="$(mktemp -d)" node proposal_app/test_teaching_flow.cjs
```

15 项核心回归通过。浏览器测试要求空白演示库，教师通过会话 API 建观察模板，再从学生页面填报。状态异常注入后恢复真实服务器再操作，五张截图均来自真实服务。演示库已走过一次流程，请勿对相同库重复运行脚本。

## 安全审查

- 新增 HTTP Agent 允许列表，限制旧网页操作、教师和管理入口。工具列表与调用端同步排除旧提交等操作。重新核对资源 audience、范围、有效身份与项目成员资格，停用账号或改变角色时撤销凭据，刷新只能缩小范围。工作簿使用期望版本和请求号，教师审查显示当时修订。当前研究上下文必须重新发现，不跟随其他分支写入。
- 浏览器登录使用 HttpOnly Cookie，普通浏览器请求不再返回登录令牌。授权页沿用 CSRF、PKCE，访问日志去掉参数、路径标识和文件名。一次性同步配置仅在学生主动请求后显示，应在个人环境保管并及时撤销，严禁截图分享。反向代理同样需移除查询串与认证头。
- 非演示环境限制本机目录和桌面操作。核对账号范围、历史版本与跨项目文件拒绝。对话中伪造教师批准、资料夹带指令等通过合成文本测试，仍以服务端拒绝为准。未对任意上传格式做内容安全认证。资料不得执行为指令。
- 撤销授权不删除既有审查和对话历史。校方须先确定最短必要保存期、访问人、导出与到期删除责任，包括备份轮转。当前没有自动清除承诺。不要把教学数据放在静态目录或公开仓库。
