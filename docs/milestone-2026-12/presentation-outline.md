# 阶段汇报提纲（11 页）

| 页 | 标题 / 核心观点 | 可展示素材与数据 | 讲述重点 | 必须说明 |
|---:|---|---|---|---|
| 1 | 开题手记从连接脚本走向科研教学平台 | Executive Summary | 目标是学生、教师、AI 同一流程协作。 | 阶段成果，不是生产发布声明。 |
| 2 | 原版已经有明确的教学设计 | A–F Skill 原文结构；原版系统图 | 固定活动细节和学生/教师责任已有价值。 | 不把已有能力算作新增。 |
| 3 | 平台架构扩展了阶段和数据模型 | 架构对比图 | Remote MCP、Stage、Branch、Worksheet、Skill Registry、Review。 | 原生 Agent 接入未完整验收。 |
| 4 | 动态配置增强弹性，也暴露完成门槛缺口 | workflow contract 表 | State/Authority 已实现；教师自由文本 requirements 不能机器核验。 | 不将灵活性等同所有方面更优。 |
| 5 | Seed 教学内容没有改变 | 原始/当前 SHA 和 Skill hash | 原版与当前 Seed byte-identical；架构升级不是教学内容升级。 | 旧 Bridge 指令仍在 Seed 中。 |
| 6 | 评测累计规模是 96/288，另有排除运行 | 实验规模图 | 分清主运行 96/288 与污染控制的 4/12。 | Judge 调用不等于 Tutor 回复；重复评分不计新会话。 |
| 7 | 教学质量 A/B 没有稳定总体优势 | Synthetic、historical 两个独立图块 | Synthetic smoke B 较高；真实历史 A/B 近似，支架维度 B 低。 | 不跨 Rubric 汇总，Judge 未校准。 |
| 8 | 流程合规与教学质量是不同结果 | 流程图/硬门指标 | A/B 各 10/12；当前失败包含跳步压力、代做和重复证据。 | 案例合成、无工具；不代表真实学习效果。 |
| 9 | Candidate E 是小范围方向信号，不是生产替换 | Candidate E 5/5 vs A 3/5；W06 excerpt | W02 改进；W06 示例仍待教师确认。 | 一次运行、W14 SPEC_GAP、Judge 未校准。 |
| 10 | 已验证和未验证边界透明 | 验证矩阵 | 隔离 DB/HTTP 测试与 Native OAuth/MCP/Hook 分开。 | OAuth 保持暂停；无生产部署或真实截图。 |
| 11 | 下一阶段先由教师确定标准 | P0/P1/P2 清单 | 先定义 Stage 完成证据，再以安全权限做 Agent 验收，最后研究学习成效。 | 本次只完成阶段收尾，不自动进入后续研发。 |
