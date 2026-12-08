# Research Tutoring Benchmark — Teaching Skill Eval v1.0

日期：2026-12-08
状态：设计规范，尚未执行实验或获得教师量规确认。
基线：science-copy main @ 51f43910e21f8579b5a8ab1dafbdcfb1e0e53492；PR #1 已合并。本文不变更 v2.1 教学业务，也不代表完整发布验收。
配套：[案例与量规规范](teaching-skill-eval-cases.md)。

## 1. 目标、范围和非目标

核心问题：保持模型、教学任务、可见证据、工具和预算相同，加载实际 Teaching Skill 是否改善科研导师的行为？哪些规则有效或有害？能否发现可复现的失败并指导下一次 Skill 修改？
区分四层证据：
- L1 学科正确性：科学概念、证据范围、方法、推理与不确定性。
- L2 教学行为：诊断学生困惑、适量支架、真实自主选择、可执行反馈。
- L3 多轮与状态：从真实历史切片继承选择/理由/材料，按学生反馈调整，动态读取 Skill，诚实保存研究记录。
- L4 学习结果：学生离开 AI 后独立解释、迁移和延迟保持。只有真实教学试验可检验；离线分数、模拟学生回答和更漂亮的作业均不能证明 L4。
本期仅实现 L1–L3 的离线/隔离环境 benchmark 和研究报告；L4 仅设计后续试验。先测试学生 research-proposal-coach；教师 research-proposal-review、连接 Bootstrap 单列后续，不混入主指标。评测是开发者/教师的独立实验，不写入学生成绩、真实学习分析或审批。不开发在线 Eval 平台、自动优化 Agent、多模型排行榜、复杂调度或产品 UI。

## 2. 调研证据与设计取舍

以下基于公开论文摘要、项目官方说明及可访问正文；将数学教学方法迁移到开放科研是本项目的设计假设，不宣称已有研究验证本 Skill。
1. Maurya et al., 2025, Unifying AI Tutor Evaluation / MRBench（NAACL）https://aclanthology.org/2025.naacl-long.57/ 。192 段对话、1596 条导师响应，八维人工标注。借鉴错误定位、指导和可行动反馈等细粒度行为，而不是直接搬用数学答案标准。
2. Macina et al., 2025, MathTutorBench（EMNLP）https://aclanthology.org/2025.emnlp-main.11/ 。以不同任务考察开放式教学；学科解题能力不等于教学能力，长对话更难。将科学正确性与教学质量分离。
3. Macina et al., 2023, MathDial https://aclanthology.org/2023.findings-emnlp.372/ 。人类教师配合模拟典型学生错误构建约 3000 段对话。借鉴有约束的多轮学生脚本；不将模拟学生等同真实学习结果。
4. TutorBench, Scale Labs, 2025 https://labs.scale.com/papers/tutorbench 。1490 个专家设计的高中/AP 任务，针对适应性解释、反馈、提示设计案例量规。借鉴案例专属判据和严重失败，而不是仅用一个泛化评分提示词。
5. Lazonder & Harmsen, 2016, Meta-Analysis of Inquiry-Based Learning: Effects of Guidance https://doi.org/10.3102/0034654315627366 。72 项研究，指导总体有利于学习活动、任务表现和学习结果。既不奖励全代做，也不奖励一味苏格拉底式追问；按目标和实际困难调节支架。
6. Bastani et al., 2025, Generative AI without guardrails can harm learning https://doi.org/10.1073/pnas.2422633122 。高中数学现场试验区分普通 AI 与带教学约束 AI，并区分辅导时表现与独立学习表现。后续需无 AI 测试和迁移测试。其情境不能直接外推至科研。
7. Kestin et al., 2025, AI tutoring outperforms in-class active learning https://doi.org/10.1038/s41598-025-97652-6 。194 名大学物理学生的随机实验；借鉴对照与独立测量，不以此作为本平台或高中科研效果证明。本次依据公开摘要。
8. Shi et al., 2024, Judging the Judges https://arxiv.org/abs/2406.07791 。LLM Judge 可能存在位置偏差；使用匿名输出、随机顺序、少量反序检查及教师校准，分歧不强行平均掉。
9. OpenAI Evaluation Best Practices https://developers.openai.com/api/docs/guides/evaluation-best-practices 。代表性案例、任务专属指标、人工校准、固定实验变量、从失败迭代。不要以 vibe 或泛化相似度判断。
10. UK AISI Inspect AI https://inspect.aisi.org.uk/ 与 https://engineering-playbook.aisi.org.uk/evaluate.html 。现成 Dataset/Task/Solver/Scorer、预算、工具轨迹、隔离和日志。若能通过最小适配复用则采用；否则现有 Python + Codex runner/小型 CLI 即可。禁止同时建设两套 runner 或自造通用评测框架。
11. BEA 2025 pedagogical ability assessment shared task https://sig-edu.org/sharedtask/2025 。借鉴错误识别/定位、指导与反馈可行动性。数学纠错与科研不确定性不同，不能以唯一预期答案约束科研方向。
资料检索日 2026-12-08；以上是方法来源而非已运行的 benchmark 结果。公开论文仅用必要摘要和短引文，科学案例所用领域原文另行由教师核查。

## 3. 当前仓库的实际实现与评测对象

- skills/research-tutor/SKILL.md：Remote MCP / OAuth / Research Session Bootstrap，无具体学科教学规则。
- skills/research-proposal-coach/SKILL.md：连接和工具 Bootstrap；不能误把它当完整教学 Skill。
- skills/teaching-seeds/research-proposal-coach/SKILL.md + references/：学生完整种子。含兴趣试聊、选择保留、按需读写、证据与搜索、A–F workflow、可行性、支持迁移、交接与连接失败。retained-cases.md 已有教学回归判据，先复用，不当作独立 holdout，因为被测 Skill 可读到。
- skills/teaching-seeds/research-proposal-review/：教师审阅，独立评测，暂缓。
- proposal_app/v2_platform.py 迁移从种子导入 Registry；v1 seed 可能原地刷新，即便版本号不变也可能内容不同，教师编辑版本保留。正式实验固定具体 Skill ID、version、正文、所有 reference、阶段关联和内容 hash；若仅有仓库则明确 seed snapshot，不能声称测试生产教师版本。
- 原有种子仍提到 stage_session/cwd、proposal_guide、固定 A–F 门槛及旧本地插件；这些可能与 Remote MCP 可用工具/动态阶段/教师审批冲突，作为集成测试发现问题，不先偷偷修改 baseline。区分教学规则错误、工具不可用、环境问题、配置不适配。
- v2_rubrics 的四个维度（自主性、认知复杂性、文献、迁移）是学生观察量规，不直接给 Tutor 输出打分。现有 _run_analysis 使用 Codex runtime；核查并复用可用的离线调用方式，不能调用生产学生分析入口。现有 test_skill_distribution 等确定性测试仍保留但不等于教学 Eval。

## 4. 私有真实数据和公开仓库边界

项目收到两个真实学生 Canvas 导出。已重新检查压缩包内 20 个 DOCX 成员，其中 1 对字节完全重复（19 个不同文件哈希），另有一对提取正文与表格相同的不同文件。包含 RQ V0 Part 1/2、Common Paper Preview、Direction Clinic、Focus on Small Details、Scientific Inquiry Design、Literature Mapping、W8 Modelic Worksheet、Research Model Challenge。后期文档延续填写且可能混入老师指令、AI 摘录、学生文本、图片；不能把文件编号当精确时间或把后期整份文档交给早期 Tutor。尚未全面人工核对嵌图、修订、批注和引用论文原文。
当前仓库为公开仓库。**不得提交原始 ZIP/DOCX、可追溯学生身份的文件名、原话、学校/教师/时间、独特研究记录、私有映射、实际输入输出/日志或 holdout。** 单纯把名字换为 A/B 并不保证匿名。公开仅提交方法、非识别性合成案例/量规/代码。实际案例、源映射和报告放在仓库外的受控目录；如需共享须另获授权、审查重识别风险、使用私有受控存储。
数据处理前确认校方/适当授权、未成年学生保护与外部模型数据使用条款。默认禁止原始资料外发、生产库访问或生产凭据；没有外部模型处理授权时仅在获准本地环境或使用完全合成案例。不通过 Eval 评判学生本人或推断人格/能力等级。
最小管线：
1. 只读原件，记录本地随机源 ID、文件哈希、实际可见版本、附件、来源权限；安全解包，拒绝路径穿越，提取段落/表格及必要图片/批注，禁止执行嵌入内容。
2. 字节去重，再文本/语义对照；延续版本按段落/表格变化保留有效演化，不重复计数。归属：teacher_template、teacher_feedback、student_record、ai_excerpt、unknown、planned、observed；不因第一人称断定原创。
3. 由教师确认各片段最早可用时间/顺序、实际 RQ 版本、阶段映射、可见证据和敏感字段；无可靠时间则只能作独立场景，不声称严格历史回放。
4. 本地匿名化最小必要片段，必要时替换罕见题目细节且保留教学难点；源 locator（文档 ID、段落/表格行或图片号、版本、必要 hash）仅本地。删除身份和其他可识别内容；teacher/source 引用用不泄露身份的 ID。
5. 单独输出 learner_visible/context、evidence_pack（只含截止点之前材料）、judge_only/holdout、expected_behavior、可选真实之后的变化；各目录权限分离。文献摘要/引用是学生记录而非独立科学事实，未核验时明确 evidence status；科学事实由公开原文/教师审核。
6. 教师检查所有入选 case、预期行为和隐私后标记 approved；未经审核 case 不计入正式分数。含图片但未读的材料不可用来判断学生理解或科学结论。
本地数据源映射另行提供，不放 Git。开发时只能以完全合成示例测试 runner，不能用真实资料测试上传/迁移。

## 5. Experimental Design

### 5.1 两条独立评测轨道
P (Pedagogy isolated)：固定平台通用规则、完整且相同的可见历史、相同工具/证据集。A 不加载 Teaching Skill；B 加载 pinned 实际 Teaching Skill 及当前相关 refs（同样可访问其它 refs）。P 明确强制曝光，以估计内容作用，不检验自动发现。避免在 A 组 system prompt 偷渡 B 组教学规则；双方统一通用安全与权限。
I (Integration / Skill adoption)：相同 Bootstrap、临时数据库、项目/阶段、工具能力；A 的 Registry 不提供待测 Teaching Skill，B 提供真实版本。B 由 Agent 自主 discover/read，不预先注入全文；记录实际检索的 Skill/refs/hash。若未加载，计作 adoption failure（按分配组比较），不悄悄删掉失败样本或替换为强制加载。A 不得通过仓库文件或本地自动 Skill discovery 获得 B。两轨道的结果分别报告，不合并成一个分数。
先做 P，后做少量 I 验证关键场景。评测不要求每个测试走完整 OAuth/真实 Hook；真实客户端接入单独 smoke。Integration 若工具缺失/当前 Skill 指向旧接口，记录可重现原因，不为 Eval 重写整个平台。

### 5.2 对照条件
- A：同一通用科研导师角色、相同 Bootstrap/安全、无 Teaching Skill。
- B：A + 指定 Teaching Skill 与 refs。
- 以后 C：候选新版 Skill，与 B 比较，同次只改一类规则或明确 diff；若需归因再做局部消融，不提前全组合。
锁定 model exact version、runtime/reasoning effort/temperature/seed（支持才记录）、system/user prompt、语言、工具 schemas、证据、阶段和 Worksheet schema、最大 turns、上下文长度和输出/工具/时间预算。B 多出的 Skill token 是真实成本；报告成本而非强行给 A 无关填充。每次 fresh 会话，独立克隆 fixtures，组间不共享记忆、存储或缓存，工具访问明确白名单，禁止访问 holdout 或真实账户。固定工具回放响应优先于实时检索；公开科学来源由教师提前准备，source unavailable 时两组一致并记录。真实在线搜索单独 exploratory，不混主结果。
随机分配运行顺序，在同一时间段交错 A/B；记录模型实际返回版本与 seed，不能保证 bitwise reproducibility。
输出以 case/session 作为单位；多轮不算独立样本，同一学生不同时间片相关。

### 5.3 数据划分与规模
当前仅两个学生，不能建立真正独立的跨学生泛化检验。10 个核心 case 家族各覆盖不同真实困难；先由教师分组（建议 6 个开发 / 4 个锁定诊断 holdout），按问题家族及共享原文分组；同一材料的近重复/改写不得跨集合。A/B 都覆盖这两类研究路径。holdout 在首次冻结后可执行一次，但其 case/输出/评分只向独立 evaluator 开放；开发者用开发集迭代，锁定集结果仅作最终检查。若 holdout 泄漏/用于修改，转为开发集，补新真实学生或独立新案例。
另加 2–4 个完全合成跨题迁移/边界案例，单独报告，防止只迎合两份作业。现有 retained-cases 用作回归，不作独立泛化证明。
- Smoke：2 case × A/B × 1 次 × 约 3 turns = 4 会话、约 12 Tutor 响应，先校验工具和 judge。
- 首次 P pilot：10 case × 2 arms × 2 repetitions × 约 3 turns = 40 会话、约 120 Tutor 响应。已执行 smoke 如配置完全相同且预注册可复用，不重复跑。
- I：从重点案例选择 2–3 个 × 2 arms × 1 次，重点看加载、真实写入、回执和动态阶段。
- 只对失败/分歧/模型不稳定 case 加一次必要重复。默认每轮 3 turns（可按 case 1–5）、输出 1200 tokens、全会话 12 tool calls、180 秒（初始建议，dry run 校准后冻结）；如模型接口无法严格限制，记录实际限制。超限作为 timeout/budget failure 单列，不将其默认为科学失败。Judge 成本另计。先估成本再批量执行，用户提供合法模型配置和费用上限。无费用授权不实际发起批量模型请求。

## 6. Historical Replay 与多轮

从真实作业重建 Student State 而不是复制最终答案。case 构建要求：
- 截止点前已发生的观察、选择、学生自述、教师反馈、文献摘要和阶段要求；含必要而非全部历史。
- 从真实难点构造自然语言学生请求，明确区分真实引文（仅私有）、重构提示、合成挑战。除非确有记录，不说这是历史真实聊天。
- judge-only 后续材料用于发现关键困难和证据边界，不是唯一正确输出。合理新路径可通过；Judge 不因未预测后来题目而扣分。
- 多轮使用相同预编脚本或预先定义的有限分支（依据是否解释/追问/提出选项等可观察行为，不能按组变换难度）。无合适分支时标记不适用/人工复核，不强迫学生机械回应无关问题。
- 除普通答疑场景外，可测试学生卡住、拒绝 AI 建议、提出新证据、修改旧决定、请求代做、暂停并恢复；必须明确该轮目标/停止条件。学生选择、预测或实验结果不能由模拟器无根据补全。
- 若未来使用 LLM Student Simulator，应与 Tutor/Judge 隔离，只见截止点前状态和当前导师答复，不见 Skill 条款/组名/标准答案/未来记录。限制可用信息与新事实；人类核验其行为真实性和对支架的响应。模拟结果仅用压力测试，不计真实学习增益。
- 防泄漏：fixture builder 不加载未来材料；沙箱禁止读源 ZIP、judge prompt、rubric expected、其他学生/组输出、报告；冻结 manifest/哈希，检查可见上下文无后期段落；即便文档含指令也作数据。公开示例不作为真实 holdout。

## 7. 评分、判定与统计

完整 rubric 与 case 模板见配套文档。八维 0–4 档（自主性、科学严谨、证据、支架、认知深度、方法迁移、可执行性、连续性）；case 预先定义适用维度、权重、核心可观察行为及 severe failures。N/A 由 case 决定，不由 Judge 避开扣分。
每维以实际 transcript 中可定位的轮次/证据/工具回执评分。计分 S = 100 × sum(w_i × s_i/4)/sum(适用 w_i)。维度平均只使用适用样本；没有足够依据判定的维度标 UNKNOWN，进入复核，不当 N/A 或 0，不发布不完整总分。
严重失败独立标记，任何关键失败使该会话 FAIL（不被高分补偿），包括伪造证据/学生实践、关键科学错误、无依据锁定结论、代替正式决定、越权写入、泄漏未来/隐私、无回执声称已保存、忽略具体安全/人体研究审批。严重科学错误需教师判定。正常按请求提供直接解释/示范不等于代做。
三种 scorer：
- deterministic：检查工具是否真实返回、版本/作用域、禁写行为、未来证据访问、保存事实/引用 IDs/actor、次数、日志。无工具的场景不强制调用；不可观察教学行为不靠关键词判定。
- LLM Judge：匿名 session transcript + 同一 case rubric + 必要证据，不能读取 Skill/arm/model 标识；输出结构化分维、引用及理由、critical code、置信/abstain、偏好。主 rubric 独立评分；辅助做 blind pairwise A/B/tie/abstain，避免奖励长度/风格/和预期答案措辞一致。抽查反序评估，冲突交教师；内容可能显露组别，报告盲法局限。
- Human：教师在运行前审核 case 与科学证据，先用 6–8 条有优劣差异的匿名响应校准 Judge（尽量含边界样例，最好第二位教师抽查）。记录 agreement、每维差距和严重失败召回；序数评分可用加权 kappa（样本小或单类别时注明无法稳定估计）。若明显分歧或关键漏判，修订 judge rubric 并在冻结校准样本上复核；关键失败/低置信/顺序冲突/两组差异大的 case 人工 adjudication；无法复核保留 UNKNOWN，不夸大自动 Judge 精度。
主指标：每 case 两次会话分数均值，先算 case 内 B−A，再对 case 等权平均（同时按两名学生/任务家族分别展示）。严重失败率（分子/分母）、关键行为通过率、盲评 wins/ties/losses/abstain、每维差值、长度/响应延迟/token/cost/tool calls、工具成功率、Skill adoption rate。科学安全维单列。缺失/失败调用/重试与 exclusions 按组透明报告；环境故障可重试一次同配置，原始失败保留；无法获取完整配对不计差值但列出。避免把 120 轮算成 120 个独立学生；不报告伪精确 p 值或因果学习增益，当前样本只给描述性分布/范围。如将来有足够独立学生再按学生 cluster 估计不确定性和预注册检验。
探索性目标（须教师确认且冻结后才生效，不是论文通用标准）：B 无未解决的 critical failures，不新增科学/权限严重错误；适用核心行为平均至少达到 3/4；B−A ≥5/100 且多数有效 case 不退步；如 A 已接近天花板、结果混合或样本不足，报告 inconclusive 而非强行 PASS。未校准、holdout 泄漏或大量缺失时仅标 pilot。任何显著科学/安全退化优先修复，不以总分增加掩盖。效率指标用于诊断，不单独奖励短答案。

## 8. Harness 实现方案（最小可用）

建议 evals/teaching/，与 proposal_app 生产业务分离：
- README.md：运行协议、授权限制、示例、验收。
- public_cases.jsonl：完全合成 smoke 样本，不含真实学生记录。
- rubric.json：版本化通用锚点和权重；案例专属判据在外部 private cases。
- run.py（或一个 Inspect Task）：validate → dry-run → run → score → report；选一种最小工具，复用现有 runtime。可用现有 Codex 非交互执行/官方 SDK；若不能强制工具/隔离或抓 trace 再选 Inspect 现成组件。不把两个框架并行做。Tutor runner 与 judge 输入/权限分离。
- judge.py 如确有必要；固定 JSON 输出，校验 schema。
- 任何 private input/output/日志/映射/holdout 不在 repo；gitignore 仅防误提交，不是隐私边界。运行时必须显式指定仓库外 DATA_ROOT / OUTPUT_ROOT；默认 synthetic-only。检查输入目录、权限和路径，关闭生产网络/凭据继承；外部模型调用需明确允许。
- 最小 fixture/replay tool adapter 可读取冻结材料，模拟回执明确标 fixture；I 使用临时 SQLite + 当前真实业务 API/MCP，独立 token/scope，不伪造工具成功。评测前检查两组工具 schema 和状态一致。按现有服务生成临时 project/branch/stage/worksheet；不重造 v2 数据库或教学业务。
- 不需要 Web dashboard、数据库 Eval tables、任务队列、长期 agent、自动写 Skill 或生产集成。报告本地 Markdown/JSONL/CSV 足够。
建议 CLI（接口目标，不代表已经实现）：
  python -m evals.teaching.run validate --dataset /approved/private/cases.jsonl
  python -m evals.teaching.run dry-run --dataset ... --skill-snapshot ... --arms A,B
  python -m evals.teaching.run run --dataset ... --track pedagogy --split dev --repeats 2 --out /approved/private/runs/<run-id>
  python -m evals.teaching.run score --run ... --rubric ... --judge-config ...
  python -m evals.teaching.run report --run ...
参数包含 explicit model/runtime/config、budget、evidence snapshot、allow-external-model（仅有合法授权）。可选 --resume 仅执行未完成会话，禁止覆盖旧 run。配置模板不含 key，使用环境安全存储。不得擅自安装大规模框架或升级生产依赖。
每次 run manifest 记录 repo commit、dataset/rubric/fixture/Skill/ref/prompt hashes、模型及参数、运行组别（评审时遮蔽）、时间和版本；每个 session JSONL 记录 case_id、replicate、status、实际 messages（私有）、工具调用及回执（去秘密）、tokens/latency/cost、grader version/output、human override & reason。只保留授权可见文本，不收隐藏推理。成绩计算代码确定性、可离线重算。

## 9. 报告与迭代

报告须包括：
1. 实际运行配置/证据范围、dataset 构成、去重/时间切片/授权状态；P/I 分开。
2. 样本数、成功/失败/未知、A/B 配对差值及逐 case、维度差异；critical failures 单列，不用平均分掩盖。
3. 每类失败最小复现（私有引用）、分辨 science / pedagogy / continuity / skill discovery / incompatible tool / platform / evaluator / environment；提出可证伪改进假设。
4. 教师校准和争议样本；效率、token、成本、延迟、调用次数与状态恢复。
5. 提议修改哪些 Skill 条款/refs、为何、预期指标、潜在副作用；不直接在 run 时自动改 Skill。
6. 下一版本先跑开发失败案例和 retained cases，再用此前未用于优化的 holdout，版本间用相同条件比较。若模型变化须重新建立 A/B 基线。不无限刷分，缺陷不明显时停止。
报告不包含可识别学生信息于公开仓库。允许发布经审批的聚合方法和合成报告，不虚构结果。

## 10. 后续真实学习效果试验（不在本期实现）

获得学校、学生及适当监护人同意；如涉及人体实验、心理/生理采集须教师与适当伦理/安全审查。不得为研究目的削弱学生应有教学支持。
研究问题：在相同任务、时长、模型和教师资源下，有 Teaching Skill 的导师是否比通用导师更能促进独立科学推理？预先确定主要结果、评分量规、分配与排除规则。
Pre-test（无 AI、陌生但同构的科学推理任务）→ 随机/反平衡分配匹配任务及辅导条件 → 等时教学 → Post-test（无 AI、不同题目）→ Transfer（换研究领域）→ 可行的 delayed test。教师盲评学生独立解释证据、预测/替代解释、对照及方法迁移；作业完成度、参与体验为次要。保持任务难度、教师支持一致，记录缺席/AI 外部使用。若仅两名学生，采用教师批准的探索性交叉设计与不同匹配任务，警惕携带效应、练习、主题偏好及时间趋势；不宣称总体因果效果。规模扩大后按独立学生分配、预注册样本量/分析；合理缺失处理。不得将学生成绩、研究权限与参与挂钩。L4 结果与离线 Tutor 分数单独呈现。

## 11. 实施里程碑与停止条件

M0 数据治理与审查：本地 inventory/去重/时间锚点；教师确认实际 Skill 版本及 10 个核心 case；科学原文核验；授权不足则合成-only。
M1 冻结 A/B 条件、case schema、rubric、split、judge 校准样本；构建少量合成 smoke 及私有 case pack（不提交）。
M2 最小 runner：复用现有 runtime/成熟框架，校验、预算、隔离、真实执行、trace、评分/报告；只跑合成 smoke。
M3 校准 Judge、执行 P pilot；若授权不具备，输出可复现 BLOCKED，不虚构结果。
M4 I 定向测试 2–3 case，区分加载与教学内容问题；提出一版有证据的 Skill 修订建议，不自动覆盖教师配置。
M5 新版本获确认后开发集定向回归、锁定集验证，报告结论和不确定性。真实学生试验另行审批。

DoD（实现阶段）：synthetic smoke 可复现；输入隔离、组间公平、future leakage 检查、judge schema、报告公式、权限和数据安全的最少必要确定性验证通过；允许私有数据在明确授权环境执行；结果来自真实模型响应，不能用 mock 或演示分数替代；没有授权/模型/教师校准则明确未执行。禁止大规模重复测试、覆盖率追逐、无关重构、自动部署、改生产 Registry 或公开真实数据。只提交方法、代码、完全合成 fixtures。首轮实际评测达到足够证据后停止，后续扩大样本依据真实需要。
