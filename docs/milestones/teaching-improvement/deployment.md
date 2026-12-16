# 部署与恢复

**LOCAL_READY**。已构建发布包并解压启动。STAGING_READY、PRODUCTION_DEPLOYMENT_READY、PRODUCTION_DEPLOYED 均未达到。未经校方决定未部署真实站点。使用 Python 3.12、SQLite、静态页面和官方 MCP SDK 2.3.0，前端无需打包器。Node/Chrome 用于测试，模型访问由客户端管理，离线评测需另有已登录的 Codex。服务启动和网页审批不需模型密钥。不要把本机 Codex 登录状态复制到服务器。

```sh
out=$(mktemp -d)
mkdir "$out/app"
sh deploy/build.sh "$out/app.tar.gz"
tar xzf "$out/app.tar.gz" -C "$out/app"
.venv/bin/python -m compileall -q "$out/app/proposal_app"
for f in "$out"/app/proposal_app/static/*.js; do node --check "$f" || exit 1; done
.venv/bin/python deploy/smoke.py "$out/app"
```

实测 d1bf316 包 SHA256 `e9cd8ba7bd67e7fee81a6300cfbc521f8442be78249d3592b6ef57d22e46c01f`，后续只改评测与文档。构建取已提交文件，排除测试与评测候选。冒烟包括拒绝无 HTTPS 的共享启动、临时空库初始化、就绪 503 后 200、工作台、指南、Bootstrap、OAuth 两个发现入口及未登录状态、SQLite backup 后恢复、完整性与外键检查、重复迁移 schema 2。仅验证空库，未用生产数据做演练。

## 候选环境和启动

建议先在学校管理的单台虚拟机上试用，内网 DNS 和客户端须可访问同一可信 HTTPS 域名，服务自身也要能回访规范地址。校方运维负责证书、账号、加密备份和监控。可从 2 vCPU、4 GiB 内存和独立持久盘起测，按材料和归档实际增长扩容，未经容量测试。若改用托管云主机，需先审批存储地域、数据处理、费用及访问控制。SQLite 与本地附件要求持久盘和单写服务，不适用无状态 Worker 直接部署。

1. 只读代码目录与私有数据目录分开。服务账号可写数据目录，权限 0700。按 [环境示例](../../../deploy/classroom.env.example) 设置 COACH_DB 和 AGENT_PUBLIC_ORIGIN，示例域名须替换。由服务管理器注入，不提交凭据。确认非演示独立数据库、可用磁盘与备份目标。
2. 在解压目录安装依赖，交互创建首个管理员。首次初始化及每次版本更新均先用副本验证迁移，服务启动自动迁移。禁止使用演示库改名上线。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r proposal_app/requirements-agent.txt
.venv/bin/python proposal_app/classroom.py --db "$COACH_DB" --role administrator --username school-admin --name 管理员
.venv/bin/python -B -m proposal_app.server --db "$COACH_DB" --host 127.0.0.1 --port 8767 --no-demo --agent-origin "$AGENT_PUBLIC_ORIGIN"
```

3. 反向代理终止 TLS，保留 Host、Origin、Authorization、MCP-Session-Id、协议版本及必要安全头。允许流式响应，禁用缓存和缓冲，限制请求大小与登录频率。只公开 HTTPS，保护内部回环端口。核对出站网络、校园浏览器回调及更新依赖。每分钟探测 /healthz 与 /readyz，连续失败、5xx、空间不足、备份失败告警。就绪仅表示数据库版本可读及 MCP 进程线程已启动，不能证明外网登录成功。
4. 发布前停写，做 SQLite 在线 backup 或停机一致性复制，同时备份同目录 .coaching、.reviews、.workspaces.json 以及外置附件和运行配置。加密、限权并离机保留。副本执行 integrity_check 与 foreign_key_check，核对项目、修订与审查数量。保留旧构建与对应依赖。切换后跑就绪和合成审批；若失败先停新服务，隔离新写入，恢复同一时间点数据、文件和旧包，再核对。不得让旧代码直接写入迁移后的库。
5. 校方确认站点和数据政策后才能执行外部 TLS、真实客户端授权、撤销和有数据恢复验收。服务管理器、告警与备份尚未在目标机器配置。
