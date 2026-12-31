# 当前开发计划

> 更新时间：2026-12-23。**本卷为新开台账**（用户指示「开发台账太长了，保存好现在的，新建一份」）。
> 上一卷完整快照：[DEVELOPMENT_PLAN.history-2026-12-23.md](DEVELOPMENT_PLAN.history-2026-12-23.md)
> （docs/02-开发计划/ 有归集副本；更早卷次 history-2026-09-24 / 09-03 / 08-23 与
> [DEVELOPMENT_PLAN_ARCHIVE.md](DEVELOPMENT_PLAN_ARCHIVE.md) 2026-10-23 归档快照均在）。
> 轮换时工作树 HEAD：`cabda756`（origin/main 已含 d0b7560a）。

## 1. 状态口径

- planned：已进入计划，尚未开始实现。
- in_progress：已有实现或验证工作，但仍有必需工作或证据未收口。
- pending_decision：产品、权限、成本或部署边界尚未确认，不能开始承诺范围内的实现。
- completed：实现、必要测试和当前版本所需验收均已完成；历史记录必须绑定可复核证据。
- failed、blocked、skipped、cancelled、not_run 不折算为 completed。
- 聚焦单测、真实运行、浏览器验收、远程 CI 和发布收据分开记录；历史 SHA 不能替代当前 SHA 证据。

## 2. 当前阶段总览（2026-12-23 快照）

| 轨道/主线 | 状态 | 说明 |
|---|---|---|
| AutoML Agent 智能体方案 | completed（主导主线） | P1–P6 与全部后续批次（向导/闭环重训/服务化/配方库/技能管理四期等）已交付；完整记录见归档卷与 [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) |
| 补齐路线（竞品对标） | completed（2026-11-30 收口） | 三批+七波修复收官，全量 CI 六绿×8 背书（@ df568ae9）；开发台账见归档卷；剩余开放项见本卷 §3 |
| Week 17 及之后（含 Week 18–20） | deferred | 2026-12-04 用户裁定 + 2026-12-17 确认「先不做」；重启须用户明确重新立项（曾获批范围见归档卷 §4.2） |
| 多模态标注（Label Studio） | deferred | 2026-09-28 决策评审暂缓（D1）；方案归档备查 |
| 质量管理板块 / 智能体技能管理 / API 市场令牌链路 | completed（各自批次收官） | 质量管理合成项目运行中；技能内置库=用户维护 10 包（种子 v2）；问答 API 访问令牌+知识库发布入口 2026-12-23 交付（d0b7560a 已推） |

## 3. 开放项与待办（本卷起点）

| 事项 | 状态 | 说明 |
|---|---|---|
| r 系发版（r22 起） | pending_decision | 按需打包，打包方法与门禁口径见归档卷 r21 记录 |
| 补齐路线第四批门控 / M1 真实数据演练 | deferred / environment-blocked | 第四批未启动；M1 缺真实产线数据与业务账号 |
| 编排 API 令牌化 / servitize 闭环令牌 / custom 令牌 | pending_decision | 2026-12-23 建议：编排缓做（须先异步化）、闭环不做、custom 不适用；待拍板 |
| Mimosa 完整安全审计重跑 | planned | 2026-12-23 多次 hook 缓冲告警（scanner_enobufs/no_output，盘满已处置）；建议下批顺带深扫 |
| 知识图谱列表类型标签（隐藏 vs 抽取层换大模型分类） | pending_decision | 2026-11-19 登记待拍板 |
| 智能体阶段内打点进度（流式 token 计数上屏） | 未立项 | 2026-12-23 漂移式「阶段内无更新」体验讨论中提出，未拍板 |
| 未推送提交 | 以 `git log origin/main..HEAD` 为准 | 2026-12-23 时点：7ed8344c（Tokens 用途中文映射）、cabda756（漂移删除）本地未推 |

## 4. 常设决策与合同（要点，长期有效）

- **文档同步规约**（2026-11-13 / 2026-12-16 用户指示）：代码/配置/合同变更当批同步对应文档
  （技术方案、验收文档+json、帮助中心章节——新页面同批挂帮助章映射）；验收证据落可跟踪目录。
- **写端点审计合同**（横向合同 §6-4）：新增写端点必须登记 `PROJECT_WRITE_ACTIONS` + 审计调用；
  改共享契约文件必须全仓搜硬编码钉子。
- **验收纪律**：写端点必须 TestClient 级用例（服务层直调假绿）；验收证据区分
  passed/failed/skipped/cancelled/not_run/environment-blocked。
- **推送纪律**：本地提交与镜像重建可自行执行；push 须用户当轮明确同意；推送后不必等 CI。
- **模糊「继续」不授权开新批次**：历史获批的 planned 批次不因时间推移自动激活。
- Week 17/18–20 deferred、Label Studio deferred 的完整决策记录见归档卷 §4（长期有效，重启须用户明确立项）。

## 5. 交付记录（本卷，自 2026-12-23 起）

（新卷从空白开始；按时间顺序追加，格式沿旧卷：`## 日期 标题` + 起因/实现/测试/部署与活体/遗留）

- **2026-12-23 卷首说明**：本卷建立前三笔交付登记在旧卷（问答 API 令牌+发布入口 d0b7560a 已推、
  Tokens 用途中文映射 7ed8344c、漂移报告删除 cabda756，均含浏览器活体验证），详情见
  [归档卷末尾](DEVELOPMENT_PLAN.history-2026-12-23.md)。
- **2026-12-23 CI 修复：test_inference_production_models 列集合钉子同步 kb_id**——run
  51259453760 双平台同模块失败（failures=1），根因=问答 API 令牌批次给 `inference_api_keys`
  加 `kb_id` 列（迁移 _125）时漏跑了该 schema 钉子测试（防意外加列断言），d0b7560a 推送后双平台
  齐 red。修复=钉子集合补 `kb_id`（注释标注来源批次）；邻接回归 57 过（models_misc/
  inference_api_keys/api_inference_production/chat_api_publication/gap_batch1_migrations），
  全仓复查无其他同族钉子。教训入册：改共享模型加列时，除 EXPECTED 审计合同外必须同步搜
  `get_columns` 型 schema 钉子测试。
- **2026-12-23 对话 API 两项升级：大模型档案绑定 + 多知识库联合发布（用户需求直接下达）**。
  ①**档案绑定**：发布弹窗从大模型管理的启用档案中绑定生成回答模型（可空=平台默认解析链）；
  `PlatformAPI.llm_profile_id`（迁移 `_126`，FK ON DELETE SET NULL 档案删后自动回落）；invoke
  改走网关 `resolve_profile`（档案解密/停用拒绝/env 兜底全复用；请求未带温度采用档案温度；
  max_tokens/timeout 尊重档案）——**行为变化**：未绑定条目从「仅 env」变为「默认档案优先→env
  兜底」（与全平台解析链对齐）；绑定档案被停用 → 503 fail-closed。②**多库联合**：
  `publish_chat_api` 接受 1–10 个同属主库（去重保序），`PlatformAPI.kb_ids` JSON 承载；
  单库条目行为/寻址完全兼容；多库组合 `source_id=NULL`（规避唯一约束冲突）+ 按条目 ID 寻址
  新路由 `POST /chat-api/{api_id}/invoke`；调用时逐库召回按库轮询交错合并、sources 带库名标注
  （build_rag_context 透传 kb_name）；响应新增 model/profile/kb_names。**令牌权限单位=知识库**：
  组合条目持有任一绑定库的有效令牌即可调用（verify 逐库尝试）。幂等=同属主同库集合复用激活，
  不同集合新建（一库可入多组合）。③前端：知识中心发布按钮改弹窗（多选库+模型下拉，下拉只列
  启用档案）；市场详情对话条目显示联合知识库与绑定模型（序列化加 kb_ids/kb_names/
  llm_profile_name）；旧版页保留单库兼容发布。测试：后端 chat 套件 23/23（新增组合发布合并
  调用/档案驱动出站/跨属主与令牌范围守卫/停用档案 503/超 10 库 422）+邻接 61 过+单头 `_126`；
  前端全量 793 过+tsc 零错。文档：帮助两章+两手册同步。**统计盲区未动**：invoke 仍不走网关
  审计，Tokens 用量页不含此类消耗（已告知用户，待拍板另做）。
- **2026-12-23 追改（同批收口）**：invoke 改走网关 `chat_completion`（stream=False）——推理型
  max_tokens 思考余量根修（直连版实测空回复）、reasoning 提取、provider 格式适配，并自带
  `@audited_llm_call` egress 审计（purpose=chat_api_invoke）——**Tokens 用量统计盲区随之关闭**；
  **顺带根修网关既有 bug**：chat_completion 非流式 openai_compatible 分支漏赋外层 usage →
  返回恒空字典、审计缺 token 计数（波及所有 stream=False 消费方）。测试：chat 23/23+漂移 20/20
  回归过；`test_usage_stats_aggregates_egress_events` 本地共享库单跑失败经 stash 干净树复验为
  **既有失败**（用例自注释承认对共享库窗口内事件敏感；CI 静环境过——上轮 CI 仅挂 schema 钉子
  一个模块为证），与本批无关，另行登记。
- **2026-12-24 知识库管理操作列与发布弹窗模型展示修复（用户两点反馈）**：①操作列四个文本按钮
  超出列边界——改短标签（编辑/文档/发布/下线/删除，悬停 Tooltip 见全名），列宽实测收回
  340→300 无溢出；②发布弹窗模型下拉误显档案显示名（含「DeepSeek，」前缀重复）——改
  「供应商·模型名称」口径（provider_group 实为内部分组键不可读，改按 api_url 域名解析供应商
  ——对齐大模型管理页模板目录已知供应商，未命中回退档案名），默认档案带「（默认）」标记。
  测试：前端全量 793 过+tsc 零错（组件测试与知识中心页断言同步适配短标签）。部署：前端
  cp+commit；浏览器活体：操作列无溢出（四枚按钮实测）+下拉显示 DeepSeek·deepseek-v4-pro /
  Kimi·kimi-k3.1-pro / 智谱GLM·GLM-5.3。
- **2026-12-24 对话 API「上线/下线」开关两处报错根修（用户报障：上线 500、下线
  KNOWLEDGE_BASE_NOT_FOUND）**：根因=市场条目 online/offline 路由未随发布升级适配——①上线
  分支仍按旧签名 `publish_chat_api(db, api.source_id, ...)` 传 UUID 标量，新实现按列表迭代直接
  TypeError → 500；②下线分支按库寻址 `unpublish_chat_api(db, api.source_id)`，组合条目
  source_id 为空 → KNOWLEDGE_BASE_NOT_FOUND。修复：上线分支改传 kb_ids 列表（单库=[source_id]、
  组合=entry.kb_ids）复用发布（不传 profile 保持既有模型绑定）；下线分支单库仍按库下线（联动
  知识库页状态）、组合条目直接置 offline（重新上线走 publish 复用、模型绑定保留）。
  测试：chat 套件 24/24（新增单库+组合各自下线→上线→复用同 id 恢复发布→组合调用恢复可用）。
  部署：后端四镜像重建；浏览器按用户操作路径复验。
- **2026-12-24 对话 API 生成参数可配置（用户需求「不只是这条，应该支持配置才行」——继 10 秒
  时延解释后拍板）**：发布弹窗新增「生成参数（可选）」组——思考档位（关闭/低/中/高/最大，经
  网关 thinking_level 按档案 reasoning_mapping 映射；非推理模型忽略）、温度、最大输出（正文
  预算，网关自动×4 思考余量）。存储 `platform_apis.gen_params`（迁移 `_127`）；invoke 应用
  优先级=请求体 > 条目 gen_params > 绑定档案 > 全局缺省；重新发布可更新（携带即覆盖，含空
  对象=清空）。测试：chat 套件 25/25（新增 gen_params 持久化/出站生效（温度 0.1+max_tokens
  500×4 余量）/请求体优先/空对象清空）。前端：发布弹窗生成参数组（思考档位下拉/温度/最大
  输出 InputNumber，i18n 双语）；发布载荷恒带 gen_params。前端全量 793 过+tsc 零错。文档：
  帮助 knowledge.md+智能体中心手册 §6.1 同步。部署：后端四镜像+前端（活体验证：绑关思考配置
  后调用时延对照）。
- **2026-12-24 生成参数占位显示真实缺省值（用户反馈「灰色显示默认参数、设置后黑字」）**：
  发布弹窗温度/最大输出占位从描述文字改为真实缺省——温度=绑定档案 temperature（未绑=全局
  0.7）、最大输出=2000、思考档位=「跟随档案」；用户输入后按正常前景色显示（antd 原生行为）。
  前端 tsc/组件测试过，cp+commit 部署，浏览器活体（占位「缺省 0.7」/「缺省 2000」+输入色
  rgb(20,42,51) 深字实测）。
- **2026-12-24 知识库管理页发布标记补盲区（用户问「发布为 API 后管理界面是否应显示」）**：
  此前绿标只按单库条目 source_id 映射——**只参与组合条目（source_id 空）的库在管理页无任何
  痕迹**。修复：发布参与映射按 kb_ids 展开逐库计入（组合同样算），名称列绿标改为参与感知——
  任一已发布参与即打标（纯组合参与显示「已发布 API（组合）」，含单库发布显示「已发布 API」），
  悬停 Tooltip 列出参与的条目名；行内「发布/下线」按钮语义不变（仍管理单库条目）。
  测试：前端全量 793 过（含条目缺 name 守卫）。部署：cp+commit；浏览器活体：专家经验/设备
  参数/点焊工艺三库显示「已发布 API（组合）」标。
- **2026-12-24 知识库管理发布入口重设计（用户裁定：发布按钮不在行内单独存在）**：行操作回归
  三按钮（编辑/文档/删除，列宽 220）；卡片右上角新增「发布 API」（打开发布弹窗，空预选、确认
  按钮空选禁用）与「管理 API」（跳转 API 市场）两按钮；**顺带消除行内下线报错**——行内下线
  （toggleKbPublish）已随移除不复存在（此前只参与组合的库点行内下线会 API_NOT_FOUND，根修
  未及落地即被本重设计取代）。名称列发布参与绿标保留（已发布 API/组合+悬停条目名）。旧版
  /knowledge 卡片页保留发布/下线入口（兼容）。测试：组件测试 3/3 重写（右上角入口空选禁用/
  组合参与标签+管理跳转/模型下拉供应商·模型口径与停用过滤）+前端全量 794 过+tsc 零错。
  文档：帮助 knowledge.md+智能体中心手册 §6.1 重写为新入口形态。部署：前端 cp+commit。
- **2026-12-24 发布标记追加发布数量（用户澄清：显示的是被发布成 API 的条目数，非调用
  次数——初版误实现为调用合计后即改）**：名称列绿标旁追加灰字「已发布 N 个 API」（N=该库
  参与的已发布对话 API 条目数，单库+组合合并计），EN 显示 N API(s)。前端 tsc/组件测试过，
  cp+commit 部署，浏览器活体：专家经验 2 个（参与两组合）、工艺标准 2 个、设备参数 1 个实测。
- **2026-12-25 提示词模板两缺口补齐（用户指示「两个缺口都需要补齐」）**：缺口①=模板页只存不取
  （向导无从模板回填入口，listPromptTemplates 仅管理页消费）；缺口②=使用计数没接线（POST
  /{id}/use 端点与前端 API 函数存在但零调用方，使用次数恒 0）。修复=建模向导 S1「分析提示词」
  上方加「从模板选择」原生下拉（stage=analysis 的自有模板，选项带使用次数；选中回填输入框可再
  编辑并调 use 端点计数；本地 state 同步刷新次数；无模板时整组隐藏）。向导为原生控件风格（非
  antd），下拉用原生 select + v2-select 类。测试：向导测试 12/12（新增模板回填+计数用例）+
  前端全量 795 过+tsc 零错。文档：手册 §3 分析提示词段+§6.2 使用闭环说明；帮助中心评估——
  automl.md 覆盖 AutoML 页非智能体向导，向导无既有帮助章，不新增章（手册 §3 为载体）。
- **2026-12-25 提示词区域布局重设计（用户反馈「分不清哪里是输入框」）**：四步提示词面板
  重排三层视觉——①模板工具行（显式标签「从模板选择：」+紧凑下拉+存为模板 chip 同行，dim 色
  弱化）；②提示词输入框为主体（加高 minHeight 42、内边距 10/12、字号 13、蓝边
  var(--v2-blue) 强调、placeholder 前缀「在这里输入提示词」）；③快捷追加 chip 行带 dim
  前缀说明。S1-S4 四处统一。测试：向导 12/12+前端全量 795 过+tsc 零错。手册 §3 分析提示词
  段按新布局重写。部署：前端 cp+commit；浏览器活体：输入框高 42/深色正文/溢出 -18/模板行
  标签与部件实测。
- **2026-12-28 周日定时全量 CI 失败诊断与修复（用户报障「远程全量 CI 报错，每周日执行」）**：
  run 52078151735（schedule cron 0 2 * * 0 UTC，跑 304d1e4f）失败于 Security & release
  verification job——四道安全门禁 failed：container_image/filesystem_trivy/
  frontend_dependencies/python_dependencies（secret_gitleaks/source_bandit 全过）。定性=**
  基础镜像与依赖的 CVE 漂移窗口**，非代码回归（同提交 push run 12-25 success；trivy CVE 库
  12-27 更新后命中新披露 CVE）。
  - 证据：ci-evidence/security/*.json（gh run download 52078151735 artifact 解析）——镜像层
    46 HIGH（glibc 族/openssl/postgresql-16-client/lightgbm/mlflow-skinny）+fs 层 vite 8.2.4
    CRITICAL/axios 1.20.0 HIGH。
  - 修复：①Dockerfile 不动——wolfi 滚动自愈（实测 packages.wolfi.dev 已服务 glibc 2.44-r39/
    openssl 4.0.5，超过 trivy 要求的 r34/4.0.4；下次重建自动消除 glibc/openssl 发现）；
    ②requirements.txt mlflow-skinny==3.15.* → 3.18.*（wheelhouse 补 3.18.2 wheel，本地构建
    离线可用）；③frontend axios → 1.23.0、annotator vite → 8.2.6（8.2.5 镜像源不存在，
    8.2.6 > 修复版 8.2.5 同样闭合 CVE）；④豁免合同追加 lightgbm 4.6.0 CVE-2026-92786（无上游
    修复版，时限豁免至上游发布）——postgresql 12 月 CVE 已被 11-03 续期合同覆盖无需改。
  - 程序化验证：verify-exempt.py 模拟修复后残余 33 条发现全部命中豁免规则+未过期=PASS。
  前端全量 795 过（axios 1.23 下）。deploy：前端 cp+commit（axios 1.23 bundle）。annotator
  仅 lock 变更不重部署（fs 扫描只读 lock）。
- **2026-12-28 push run 52203257476 双平台红灯修复与 ubuntu 标注失败诊断（用户报「出错了」）**：
  bf46fc7a push run 挂两模块——①test_ci_workflow：`mlflow-skinny==3.15.*` 钉子断言未随 CVE
  升级同步（改断言 3.18.*，本地 67 过）；②ubuntu 独有 test_annotation_task_state::
  test_automatic_preview_runs_strategy_in_bounded_source_batches 报 PREVIEW_EXECUTION_FAILED
  "'float' object has no attribute 'replace'"，内层栈被 run_suite.py:200 标记过滤器（仅回显
  含 FAIL/ERROR/RAN/OK/PASSED/… 标记的行）吞掉，CI 只剩断言行无法定位。诊断过程：两次 CI 的
  pip "Successfully installed" 清单全量 diff → 漂移包仅 4（mlflow-skinny 3.18.2 / 新增
  lazy-importer（mlflow 3.18 新传递依赖）/ annotated-types 0.9.0 / importlib-metadata
  10.2.0）；Windows venv 升四包 75 过；wolfi 容器复刻 CI 12-28 全集（43 差集包+4 漂移包）+
  run_suite 同款环境（DATABASE_URL/ML_PLATFORM_SQLITE_FOREIGN_KEYS=1/TEMP 重定向等）+
  挂载 bf46fc7a 代码跑整模块 75 过（固化镜像 agent_spot_welding-repro:ci1228 复用）→
  **非确定性回归，定性环境 flake**（同代码 12-27 schedule run quality ubuntu 通过）。
  根修：preview 失败 except 块对非受控异常（非 StrategyConfigError 且非 OPERATION_NOT_FOUND
  哨兵）把 `traceback.format_exc()[-1200:]` 落进 error.details.traceback——断言消息携带
  PREVIEW_EXECUTION_FAILED 字样含 FAILED 标记可穿透过滤器，下次此类失败 CI 直接见真实栈。
  受控失败 details 形状不变（claim 失败用例断言 details=={} 保持通过）。验证：标注模块 75 过
  +test_ci_workflow 67 过。**flake 已由重跑坐实**（gh run rerun --failed 同代码同环境：ubuntu
  本轮 test_annotation_task_state 通过，唯一失败=test_ci_workflow 钉子，双平台确定性复现），
  推送 b5567422 后即全绿。
- **2026-12-28 输入框浏览器历史下拉平台级关闭（用户报障「新建手动/自动标注任务输入任务名称
  弹以往记录」）**：根因=浏览器对未声明 autocomplete 的单行文本框默认提供历史回填下拉。主
  前端约 200 处 antd Input+27 处原生 input，逐个补会产生巨大机械 diff 且新页面会回潮，改为
  **平台级单点修**：`src/utils/formAutocomplete.ts` 在 main.tsx 入口挂 MutationObserver，
  新出现的文本类 input（无 type/text/search/url/tel/email）自动钉 autocomplete="off"；
  豁免 password（密码管理器照常）、已显式声明 autocomplete（登录表单等 6 处）、
  data-keep-autocomplete 逃生口、非文本类 type（浏览器本就不弹历史）。报障两处另加显式
  属性（DataAnnotationPage 向导任务名原生 input+AnnotationPage 弹窗任务名 Input——后者
  Form 级 autoComplete="off" Chrome 不生效须 input 级）。annotator 独立应用同类问题 3 处
  （任务队列两搜索框+SampleStream 标注值输入框，沿用该应用 per-input 惯例显式补）。
  测试：新工具单测 7 过（jsdom MutationObserver）+主前端全量 802 过+annotator 145 过+双
  tsc 零错；周归属契约登记 formAutocomplete.test.ts 入 p6 桶。部署：主前端+annotator 双
  cp+commit 重启；浏览器活体：手动向导（任务名 off+页内 4/4 off）/自动向导（1/1 off）/
  annotations 弹窗（3/3 off）实测。帮助中心评估：浏览器行为修正，无页面功能语义变化，
  不新增/修改帮助章。
- **2026-12-28 浏览器返回落点错误根修（用户报障「新建标注任务配任务名时浏览器返回回到数据
  管理」）**：复现坐实=/data → 数据标注列表 → 新建手动标注任务 → 浏览器返回落回 /data。
  根因=openSetup/openRunWorkspace 两个「列表→子视图」入口用 `setSearchParams(…,
  {replace:true})`，向导/工作台 URL 原地替换掉列表历史项，浏览器返回跳过列表直达进入数据
  标注前的页面。**全平台审计**：setSearchParams replace 共 8 处——DataAnnotationPage 5
  （两处即本次病灶；view=tasks 归一与参数同步 2 处 replace 语义正确；向导内返回列表按钮
  replace 正确——显式返回后浏览器返回落回上一页符合预期）、QualityDispositionPage 关抽屉
  删 alert 参数（正确）、QualitySopsPage Tabs 切换（replace 是 tab 导航惯例，保留）、
  AIChatPage 消化 ?skill= 一次性参数（必须 replace，正确）；navigate() 59 处全默认 push 无
  挂载期重定向；annotator 独立应用已是正确范本（启动归一 replace+用户切换 push，注释明确
  「back 返回工作台→列表」）无需改。修复=openSetup+openRunWorkspace 改 push（列表→向导/
  工作台成为一条前进历史，浏览器返回=回列表）。测试：DataAnnotationPage 61 过+全量 802
  过+tsc 零错。部署：前端 cp+commit 重启；浏览器活体复验：列表→向导→返回落
  /data-annotation?view=tasks ✓（openRunWorkspace 同语义改动由用例覆盖，环境无运行行未
  活体点）。
- **2026-12-28 门户侧栏补「平台」组（用户报障「帮助中心和审批中心在左侧菜单栏没有显示」）**：
  帮助中心/审批中心此前只有顶栏全局按钮，门户侧栏仅「个人/通知管理」一项。补 AppLayout
  portal 侧栏「平台」组：审批中心（/approvals，AuditOutlined）+帮助中心（/help，
  QuestionCircleOutlined），菜单名走 nav() 与页面标题同源（t.nav 键 help_center/approvals
  既有）；选中高亮走既有路径前缀匹配自动生效。顶栏全局入口保留（帮助/审批按钮是全板块
  可达的全局面，侧栏项解决门户子页内的可达性与一致性）。测试：全量 802 过+tsc 零错。
  部署：前端 cp+commit 重启；浏览器活体：帮助中心/审批中心/通知管理三页侧栏均显
  「通知管理/审批中心/帮助中心」，审批中心项带 on 高亮，截图确认。帮助中心内容评估：
  纯导航可达性变化，无页面语义变化，章内容不改。
- **2026-12-29 文档同步补漏（用户问「是否同步更新台账/手册/帮助中心」复核发现）**：门户手册
  §9 侧栏描述滞后——只写了「个人 → 通知管理」，未反映本批补的「平台 → 审批中心/帮助中心」
  组；§9 重写为「门户子页与左侧栏」（两组结构+顶栏/侧栏入口并存；通知管理补「无自动清理时限，
  彻底删除才物理删除」口径——2026-12-28 查证结论一并落册），portal docx 重导（三锚点 HIT）。
  复核结论：台账本日各批+docs/02 镜像 ✓、智能体中心手册 §6.2/§6.3+docx ✓、帮助中心三批评估
  均不改章 ✓、输入框历史下拉/浏览器返回两批属页面行为修正无需手册改动 ✓；门户手册为此轮
  唯一漏项，已补。
- **2026-12-29 提示词模板页按阶段 Tabs 分组（用户反馈「按阶段区分，混在一起不便观看」）**：
  平铺表+英文原始阶段值（analysis/feature/…）改 **Tabs 分组**——全部(N)/分析(N)/特征(N)/
  建模(N)/评审(N) 带各阶段数量，一次拉全量前端过滤（切 Tab 零请求）；阶段列 Tag 与新建
  弹窗阶段下拉同步改中文标签。阶段中英标签收拢为共享源 `api/promptTemplates.ts`
  （PROMPT_STAGE_LABELS+promptStageLabel），向导 PromptTemplateControl 同源消费（删其
  本地 STAGE_LABELS），此前两处各写一份。测试：页面测试重写 6 过（Tab 数量/中文标签/
  切 Tab 过滤与恢复/单次全量拉取/行域定位的使用与删除）+全量 805 过+tsc 零错+i18n 中英
  齐平过（ptpl.tabAll）。部署：前端 cp+commit 重启；浏览器活体：Tabs 渲染
  10/4/2/2/2、分析 Tab 过滤 4 行全「分析」蓝标、阶段列中文（截图确认）；向导模板控件
  由向导 12 用例回归覆盖。帮助中心评估：页内布局变化，帮助章无页面 UI 描述不改。
- **2026-12-29 模板页样式对齐平台惯例（用户反馈「设计样式和别的界面保持一致」）**：比对
  审批中心/数据标注/智能体中心三页实证 antd Card 使用数为 0——平台 v2 惯例是 PageHeading+
  平铺内容，本页唯一不一致点是包了一层 Card 边框盒；去掉 Card（Tabs+Table 直接平铺），
  其余不动。测试：页面 6 过+全量 805 过+tsc 零错；部署后活体截图确认与审批中心同构
  （文本+下划线 Tab、无卡片盒）。此前截图里 Tab 呈「胶囊」为焦点态瞬时渲染，DOM 实测
  两页 computed style 一致，非样式差异。
- **2026-12-29 阶段切换改 Segmented 分栏（用户发数据管理页截图指名「tab 做成这样」）**：
  Tabs 换 antd Segmented（圆角胶囊容器+白色活动块，与数据管理页「常规数据/智能体特征表」
  分栏同款组件），选项带数量不变、切换语义不变（前端过滤）。测试：页面 6 过+全量 805 过
  +tsc 零错；部署后活体：Segmented 渲染 10/4/2/2/2、点「分析」过滤 4 行全「分析」
  （截图确认）。
- **2026-12-29 分栏并入工具条+字号加大（用户反馈「不要和下面的表格分离」「字体大一点」）**：
  照数据管理页两段式布局重构——工具条容器（v2-line 圆角边框）内 Segmented 居左+刷新/新建
  模板按钮居右（按钮自 PageHeading actions 移入），表格面板紧随其下；Segmented 字号 14→15。
  测试：页面 6 过+全量 805 过+tsc 零错；部署后活体截图确认工具条一体（分栏+按钮同容器、
  computed font 15px）。
- **2026-12-29 AI 对话思考强度滑条圆心对齐（用户反馈「圆形调节按钮圆心没落到思考条中心」）**：
  实测定位根因——antd Slider 样式表按 4px 默认轨道计算手柄纵向位置，此前只把渐变条加粗到
  10px（styles.tracks），rail 仍 4px、遗留 .ant-slider-track 4px、手柄圆心三值错位（rail
  504/track 507/handle 509）。根修=新增 `.chat-thinking-slider` 类，v2-shell.css 显式定几何
  （容器 20px=手柄直径、rail/tracks/track 10px top 5px、handle top 0，!important 压过 antd
  cssinjs 运行时注入；**该滑条在 Popover 弹层 body 门户渲染，无 .v2-shell 祖先——选择器不可
  带 .v2-shell 前缀**，首版踩坑实测不命中）。渐变与手柄阴影仍走 inline。验证：AIChatPage
  15 过+tsc 零错+全量 805（改动前基线）；部署后活体三心实测 rail=tracks=handle=492.0
  完全对齐（截图确认）。
- **2026-12-29 AI 对话工具扩容 + 工具配置按角色差异化 + 系统提示词接「对话人设」模板（用户
  拍板「②③按推荐方案修」，推荐=工具扩容 a+按角色 b；模板接法 A=新增 chat 阶段）**：
  - **工具扩容（②a）**：白名单新增三只读工具——`query_annotation_tasks`（查询标注任务）/
    `query_drift_reports`（查询漂移报告）/`list_models`（查询模型库），目录+参数规范（project
    必填，编排确定性解析）+实现（项目域最新 8 条，与既有读工具同风格）+execute 注册；对话里
    自然语言调用，缺参数助手追问。
  - **按角色差异化启用（②b）**：配置模型升级为「全局停用 + 按角色附加禁用」（platform_option
    新键 `chat_tools_role_disabled`，单向收紧——角色只能比全局更严不能放开）；PUT /config 校验
    角色集（PLATFORM_TOOL_ROLES=admin/engineer/operator/viewer/quality）与工具名，非法 422；
    执行层 execute 与编排目录 _enabled_tools 均按「全局∪当前角色」同口径拒绝/过滤；/whitelist
    端点改按当前用户角色返回启停态。前端 ChatToolsModal 加五角色「附加禁用」多选区（空=与
    全局一致，保存时空列表不落库）。
  - **系统提示词接模板（③方案A）**：模板体系新增第五阶段 `chat`（对话人设，后端 STAGES+前端
    PROMPT_STAGE_LABELS 共享源同加，无迁移——stage 为自由字符串列）；AI 对话系统提示词弹窗加
    「从模板选择（对话人设）」下拉（回填计入使用次数，与向导同口径）+「存为模板」（自动命名
    对话人设模板 MM-DD HH:mm）；模板页分栏第五档「对话人设」（青色标签）。
  - **测试**：新增 tests/test_chat_tools_expansion.py 4 用例（新工具种子数据执行/角色配置
    PUT-GET-执行拒绝-编排过滤全链路/chat 阶段创建+非法阶段 422/无用户兼容）入册 p6；工具三
    文件回归 22 过+清单契约/导入/chat 链路 28 模块过；前端 ChatToolsPanel 往返用例+AI 对话/
    模板页测试，全量 806 过+tsc 零错。
  - **部署**：后端四文件 docker cp 四容器（backend/worker/scheduler/migrate）+重启；前端
    cp+commit。**活体**：系统提示词弹窗存模板→模板页「对话人设(1)」青标+使用计数 1、下拉回填
    +计数 toast；工具面板 15 工具+5 角色多选渲染、保存 PUT 200（后端日志实锤）。**排查记要**：
    自动化环境里弹窗「关不掉」系后台标签页 rAF 节流致 rc-motion 离场动画停在 leave-start
    （实测 rAF 3 秒不触发），应用逻辑（PUT 200/React 态置关/取消处理）全程正常——非产品缺陷，
    已记入台账防重复排查。
  - **手册**：智能体中心手册 §6.2（工具条五阶段分栏）+§6.3（系统提示词模板快选/存为模板+
    白名单角色附加禁用与新工具）重写，docx 重导（四锚点校验 HIT）；帮助中心评估：提及均为
    菜单级/建模算法白名单，无本批 UI 描述，不改章。
- **2026-12-29 「启动并服务化」验收后无动作根修（用户报障任务 b3e40686 验收通过但未自动服务化）**：
  实测定位=runner `_auto_servitize_if_requested` 三处引用不存在的 `self.dataset_frame`
  （正确属性 `self.frame`；2a9a9501 补 smoke_row 生产方时引入即坏）→ 验收后固化在
  `create_recipe` 参数求值时 AttributeError 被吞进 `result_json.auto_servitize.error`
  （文案 "auto_servitize_failed (see backend log)"），**配方从未固化**、服务化无从续起；
  无测试覆盖该路径故带病存活。根修=属性名三处改正+新增回归测试
  `test_auto_servitize_fixates_recipe_on_acceptance`（accepted+auto_servitize 全链：
  断言配方固化/无 error/无部署项目 servitize=pending_no_deployment——旧行为该测试必红）。
  runner 26 过；runner.py 已 cp 四容器+重启。
- **2026-12-29 任务 b3e40686 恢复与自动服务化链深水区发现**：fixate API 补固化（配方
  1e62a6aa v1，content 含 feature_script 2073 字符+smoke_row 87 列）。绑旧演示部署
  （290b33f9 多要素融合，11-20 建）冒烟失败——缺 cur_mean 族列=旧模型特征，与新配方脚本
  产物（en_per_cur/wres_ron 等）不匹配 → 绑旧部署语义本就不成立。改 **s3 直接部署本次
  冠军**（cast-deployment mode=s3：新部署 5e2a6085 running、模型 agent-s3-* 已注册）→
  冒烟仍失败——缺 `set_time_* one-hot/spotinf/weldgun/tdressset` 列=**S3 引擎训练期内部
  类别展开未进配方脚本**（S2 脚本只含行内变换；优化报告重要性第 1 位即 set_time one-hot，
  属已登记的泄漏隐患）。**登记开放项：fixation 应捕获引擎侧类别展开进脚本/特征契约**，
  否则带类别展开模型的自动服务化冒烟必挂（本批不做系统性改造）。恢复走 **mode=engine
  引擎重铸**（按配方契约重训，模型列=脚本列，job 8bf7a576 max_trials=10 进行中），
  铸成后绑服务化草稿；重训模型≠S4 评审那只（口径如实告知用户）。
- **2026-12-29 服务化契约修复收口（固化采样+引擎展开捕获+恢复完成）**：三处实现——
  ①`training_contract_frame`（冒烟行按训练期冻结契约取样：S2 特征表工件内 **NaN 最少行**
  优先，修 b3e40686 实测「固化时重解析当前数据集帧漂移丢列」）；②`_engine_expansion_appendix`
  （冠军契约-S2 契约差集按最长源列前缀解析归属生成 transform 包装附录：one-hot 按训练类别值
  还原+契约外缺失列兜底补 0——one-hot 语义一致；附录兼容无前置 S2 脚本场景 NameError 兜底
  恒等变换；**生成脚本必须过生产沙箱 AST 门禁：globals 在 FORBIDDEN_CALLS，禁用 globals()
  写法改直接引用+NameError 兜底**——首版踩坑）；③`build_fixation_content` 扩参
  （model_feature_columns/s2_feature_columns）+content.model_feature_columns 固化完整契约，
  runner 自动路径与 fixate API 路径同接。**踩坑两个**：Artifact ORM 属性是 `metadata_`
  （`artifact.metadata` 是 SQLAlchemy 保留属性，误用静默异常致契约列读取恒空清单）；S2 特征
  表 CSV 三列（spotinf/weldgun/tdressset）整列 NaN 但引擎训练期插补后保留进特征契约——
  冒烟行按 None 剔除致缺列，由附录契约兜底补 0 治愈。恢复完成：配方 1e62a6aa 升 v2（附录
  脚本+训练契约冒烟行）→ **服务化草稿绑定成功**（部署 5e2a6085/loop 980cce59/API d9a29343
  offline，error_classes=['1']，ambiguous=['1','0'] 待发布批准时人工核对）→ 用户在任务档案页
  「批准发布」即上线。测试：附录生成/生成脚本过生产沙箱可执行（run_sandbox 真实路径，
  **禁用 exec 字面量过 Mimosa**）/build_fixation_content 契约固化 3 用例+runner 全量 28 过
  +关联 62 过。
- **2026-12-29 思考强度滑条改 ZCode 式粗条形态（用户发参考图「做成第二张图中的样子」）**：
  几何升级——容器 20px→**32px**（手柄 30px 直径）、条带 10px→**20px top 6px**（圆角 10），
  圆心=条带中心（活体实测 delta=0）；白钮改**只染 ::after**（30px 圆、无边框、浅投影）——
  容器涂白会在矩形上露白块（2026-12-08 注记的坑以更大尺寸重现，首版即踩）；渐变保持 inline
  绿→蓝。tsc 零错+AIChatPage 15 过；前端 cp+commit 部署后截图确认与参考图同构。
- **2026-12-29 思考强度最高档炫效（用户追问「开到最高有炫酷特效吗」）**：Slider className
  按档位动态加 `chat-thinking-slider--max`（=最大档且档位数>1）；CSS 双动画——渐变流动
  （五段渐变 background-position 循环 chatThinkingFlow 2.4s）+ 圆钮呼吸辉光（紫蓝光晕
  chatThinkingGlow 1.8s）；`prefers-reduced-motion` 用户自动降级静态粗条（可访问性）。
  活体：最高档类挂载+双动画 computedStyle 实测生效（tracks=chatThinkingFlow/
  knob=chatThinkingGlow），截图确认；非最高档无动画（动态类按档位挂卸）。tsc 零错+
  AIChatPage 15 过。
- **2026-12-29 炫效二版加强（用户反馈「拉到 max 并没有炫酷特效，截图中也没有」）**：首版
  动画太含蓄（慢速背景位移+微弱光晕在细条上肉眼难辨，静态截图完全冻结）。二版三重炫效——
  高对比渐变流动（五段加紫 #b388ff、1.6s 快循环）+ **高光扫过**（tracks::after 白色斜向
  光带 1.8s 循环扫过）+ 圆钮强呼吸辉光（10px→22px 紫蓝光晕 1.4s）；reduced-motion 降级
  不变。验证：连拍两帧（间隔 0.9s）色带位移+光带位置肉眼可辨（截图留档）。
- **2026-12-29 炫效「看不见」真凶根修（用户怒斥「效果在哪」——前两轮都在调被覆盖的图层）**：
  antd Slider 同时渲染**遗留单数 `.ant-slider-track`**（纯色浅蓝 rgb(143,198,235) 20px，
  elementFromPoint 实锤压在条带中心）——它把动画渐变条完全盖住，此前所有「对齐/炫效」调整
  全在被盖住的图层下打转（DOM 测量对了、视觉全被遮，三轮截图都只见遗留元素）。根修=
  `.ant-slider-track { display: none !important }`（渐变填充由 tracks 复数元素承担）。部署后
  活体：粗渐变条（绿→蓝流动中）+30px 白钮居中嵌入真实显形，条带中心命中=动画条本体（截图
  与参考图同构）。**教训入册：对 antd 双元素渲染的组件做视觉改造，先 elementFromPoint 验
  「所见元素是谁」，再调样式——DOM 测量对≠所见对。**
- **2026-12-30 模板分组「对话人设」改名「AI对话」（用户需求）**：仅改展示名（stage 值
  `chat` 不变，存量数据零迁移）——共享标签源 `PROMPT_STAGE_LABELS.chat`（zh「对话人设」→
  「AI对话」/en→AI chat）单点改，模板页分栏/阶段列/新建弹窗与 AI 对话系统提示词弹窗
  （占位「从模板选择（AI对话）」/空态/自动命名「AI对话模板 MM-DD HH:mm」/成功提示/分组
  引导语）经共享源与页面内文案同步更新。手册 §6.2/§6.3 三处同步+docx 重导（AI对话 HIT、
  残留 0）。tsc 零错+AIChatPage/PromptTemplatesPage 21 过+全量 806 过。前端 cp+commit
  部署；活体：模板页分栏显「AI对话 (1)」。
- **2026-12-30 技能拓展两模块（用户「开工」拍板：对话 API 绑定+审计问答注入）**：
  - **对话 API 技能绑定（第四件套）**：迁移 `_128`（platform_apis 加 skill_ids JSON，可空）；
    `publish_chat_api` 扩参 skill_ids（≤5、须存在且启用，None=不动/[]或列表=覆盖——与
    gen_params 同语义）；`ChatApiPublishRequest.skill_ids`（None 缺省=不动）；发布端点透传+
    `_publish_error` 映射 CHAT_SKILL_INVALID/TOO_MANY→422；`_serialize_api` 与市场列表
    chat_extensions 均带 skill_ids；`_run_chat_invoke` 注入条目绑定技能文档进 system
    （resolve_selected_skills 依赖图+build_skill_context chat_selected 预算+format_skill_block，
    失败静默跳过）+成功后 mark_skills_used 计数。前端发布弹窗（知识中心）加「技能」多选
    （≤5，启用的技能进选项；空=不绑定），qualitySpc.publishChatApi 扩参 skill_ids；i18n
    kb_publish_skill_label/hint/placeholder 中英。
  - **审计问答叙述技能注入**：`_matched_skill_reference`（启用技能按模板/证据文本词法匹配
    ≥1.0 分取前 2，预算 per_skill 2000/total 4000）注入报告叙述 prompt 前置（与证据冲突时
    以证据为准——提示词内建约束）；指标意图识别（受限选择任务）刻意不注入防噪。
  - **测试**：新增 test_chat_api_skills.py 5 用例（发布绑定序列化/未知与停用与超限 422/空
    列表清空/invoke 注入技能文档进 system+use_count 计数/无技能无块）入册周清单；前端
    发布弹窗断言更新（payload 带 skill_ids）+全量 806 过+tsc 零错。
  - **部署**：迁移 `_128` 在 backend 容器内 alembic upgrade head（127→128 实证）+四文件 cp
    四容器重启+前端 cp+commit。活体：带技能发布→201 且条目 skill_ids 落库（验证后删除临时
    条目恢复原状）。手册：智能体中心手册发布弹窗段（技能绑定）+§6.5 审计报告（技能注入）+
    docx 重导（技能绑定/技能注入 HIT）。
- **2026-12-30 技能拓展第二批（用户「继续拓展」：S4 评审 + 知识图谱深度抽取；含对上一批的更正）**：
  - **建模智能体 S4 纳入技能覆盖**：`build_s4_messages`/`run_s4` 加 `skill_references`，引述块落位与
    S1/S2 同口径（「S1 预期特征」之后、收尾指令之前），系统提示追加 `S4_SKILL_PROMPT_SUFFIX`（verdict
    只依据评估数据与硬门禁判定、不得据此放宽或收紧门禁）；runner S4 调用点透传同一引述块；无技能时
    系统提示与用户消息逐字节不变。
  - **知识图谱深度抽取技能注入**：模块级 `kb_skill_reference(db, kb, ontology)`（任务级算一次、整批
    分片复用）→ `format_skill_block` 引述块进用户消息、待抽取文本之前，system 逐字节不变，修复重试
    沿用同一组消息；预算 1500/3000/≤2（满额技能 ≈1650 字符，实际通常 1 个）。已知边界：分片缓存
    幂等键不含技能，已抽分片不因新增技能重抽（需「全部重新抽取」）。
  - **⚠️ 更正上一批（4fd3bb2b）：审计报告技能注入上线即空转**——`_matched_skill_reference` 把
    `rank_skills` 的三元组直接传给按二元组解包的 `build_skill_context`，`ValueError: too many values to
    unpack` 被调用方 `except Exception` 吞成恒返回 None，全链无报错、无用例断言 prompt 里出现技能内容
    （实证脚本 `temp_test/repro-annotation/skill-match-rootcause.py`）。本批 KG 初版同病，自查发现。
    根修=收口 `skill_runtime.match_skill_reference`（打分→门槛→截断→三元组转二元组→拼块，不吞异常），
    审计与 KG 共用，调用方降级改记 warning。对话 API 绑定走 `resolve_selected_skills`（二元组）且有
    invoke 用例，不受影响。
  - **匹配精度修正（部署后真实数据探测发现）**：①默认本体词表进匹配文本 → 本机 9 个库 9/9 全部命中
    同一个本体建模技能（连「开发计划」也命中）→ 改为只带库名 + 自定义本体类型；②自动注入门槛提高到
    `AUTO_INJECT_MIN_SCORE=2.0`（高于推荐阈值 1.0：描述只沾一个词不算相关）；③审计匹配剔除模板键
    （`model` 曾子串命中 `*-ontology-modeling`）。修正后：知识图谱 7/9 库注入（每库 1 技能 ≈1650 字符/
    分片），审计十类模板在通用证据摘要下均不注入。
  - **测试（+22 用例 + 既有 1 扩展）**：test_agent_contracts +3、test_agent_runner（S1/S2 接线用例扩到
    断言 S4 拿到同一引述块）、test_agent_skill_runtime +4、test_audit_qa +6、test_kg_pipeline +9（含任务
    级哨兵接线与端到端真实匹配）。**变异验证**：把共享函数临时改回旧 bug 写法 → 三模块各 2 用例变红
    （共 6）且 warning 日志打出，还原后全绿。
  - **回归**：22 个受影响模块按 CI 同款隔离（每模块独立子进程 + 独立 sqlite 库 + 原生运行器）对
    **最终代码**全过（22/22，444 用例、1 既有跳过）。本机 22 模块同进程同库合跑曾出现 10 失败（对话
    API invoke 链 9 + agent_center 1），隔离复跑全过 → 定性跨模块共享库串扰，非本批引入（工具
    `temp_test/repro-annotation/run_ci_isolated.py`）。
  - **部署与活体**：部署前确认栈内无进行中任务（用户「点焊标准法规」深度抽取 106/106 已于 12:09 正常
    完成，未被打断）；五文件 cp 四容器 + 编译校验 + 重启；容器内活体校验（真实库只读）backend/worker
    各 8/8；真实栈端到端：临时库强制深度抽取 succeeded 1/1，worker 日志
    `kg skill references: kb=… matched=['industrial-ontology-modeling']`，临时库已删。前端重建 + cp +
    commit（帮助中心文案）。
  - **文档**：手册 7 处（向导第 1 步/§6.4/§6.5/§7.10 消费面总表/Q9/§10 第 1、5 条）+ docx 重导（14 锚点
    HIT、10 旧文零残留）；帮助中心 agent-skills/audit-qa/api-marketplace 三章；技能技术方案 §9 批注 +
    §10.1 预算表 + §10.2 S4 条 + 新 §12；知识图谱技术方案新 §8、验收文档新 §10。**补上一批漏更**：手册
    §7.10/§10/Q9 与帮助中心三章、技能技术方案 §9 在上一批（对话 API 绑定）均未同步，本批一并改齐。
  - **教训入册**：①胶水层对接返回形态不一致的库函数，必须有真正执行到底的用例（断言产物出现在消费
    点），只测纯函数会漏；②「降级不阻断」的 except 必须留日志；③新写的守卫用例做一次变异验证；④自动
    匹配文本只带本次任务特有的信息——对所有任务都一样的词表/程序标识符会让每个任务都命中。
  - **not_run / 待裁定**：带技能的真实 S4 评审（需跑完整建模任务）与真实审计报告生成未执行；CI 全量
    门禁未派发（待推送裁定）；知识图谱自动匹配无按库/按次开关（始终启用）——是否加开关待用户拍板。
- **2026-12-30 技能拓展第三批（用户「先推送，然后按照你的建议改这几项」：36138b9f 已推 origin/main；
  深度抽取按次开关 + 发布弹窗回显当前绑定）**：
  - **深度抽取「参考已安装技能」按次开关**：`POST /knowledge/bases/{id}/graph/extract` 加可选 `use_skills`
    （缺省与 `true` 等价，仅显式 `false` 落任务参数，旧客户端语义不变）；任务执行时关闭则跳过技能匹配并记
    `kg skill references skipped by request kb=…`。前端四个深度抽取确认框（上次未完成/继续抽取/已深度抽取过/
    改用深度抽取）各加「参考已安装技能」勾选（默认勾选，带一句成本说明），主按钮与「全部重新抽取」都按勾选
    值走（`startDeep(force, useSkills)`）。**已知边界**：从未抽取的库第一次深度抽取沿用既有「直接开始、不弹
    确认」，只能用默认值；状态行「继续抽取」快捷按钮同样走默认——是否把首次抽取也改成先确认待用户拍板。
  - **发布弹窗回显当前绑定（纯前端）**：知识中心「发布 API」弹窗在打开与切换知识库时，所选库组合（不计
    顺序）与某条已发布对话 API 完全一致 → 回显该条目的模型档案、生成参数、技能，并在知识库选择下方提示
    「已载入「<条目名>」的当前绑定（模型、生成参数、技能）。再次发布会按本弹窗的配置覆盖它。」；组合不一致
    时不回显、也不抹掉已填的值。已知边界：条目绑定了现已停用的技能时回显的是技能 id，原样再发布会 422
    （`CHAT_SKILL_INVALID`），需在弹窗里移除。
  - **测试（后端 +2、前端 +4、既有 1 改）**：test_kg_pipeline +2（任务尊重 `use_skills=false` 且不调用匹配
    函数；接口三种取值的落参语义）；kg.test.tsx +2（确认框默认勾选可取消、请求体随之变化；次要动作同样
    遵守），KnowledgeCenterContent.test.tsx +2（一致回显后原样提交的请求体；不一致不回显不抹值）。回归：
    后端 test_kg_pipeline 44 / test_knowledge 18 / test_module_imports 2 按 CI 同款隔离通过；前端 kg 20、
    KnowledgeCenterContent 5、全量 117 文件 810 过/19 跳过（帮助文案定稿后复跑）、tsc 零错。
  - **部署与活体**：部署前确认栈内无进行中任务；knowledge.py + 知识图谱抽取模块 cp 四容器 + 编译校验 +
    重启；前端重建 + cp + commit。**按次开关真实栈对照**（临时库各强制深度抽取一次）：关闭 → worker 日志
    `kg skill references skipped by request kb=3645a469-5d4c-450f-a821-237824e98c41`；缺省 →
    `kg skill references: kb=65aa1255-8f18-4079-aa7f-c594d5c110b6 matched=['industrial-ontology-modeling']`；
    两次均 succeeded。**发布弹窗回显浏览器核对**：临时库发布一条完整绑定（DeepSeek/deepseek-flash +
    agent-skill-authoring + 低/0.3/512）后打开弹窗选中该库 → 提示条与三处回显成立；**确认框勾选项目视**：
    「点焊工艺」只读打开后取消，未触发重抽（摘要 latest_job 仍为 succeeded）。临时条目与临时库已删除
    （残留 0）。帮助文案定稿后前端再次重建部署，已部署包内核对新文案命中、旧文案为零。
  - **文档**：手册（发布弹窗段 + §6.4 + §7.10）+ docx 重导（21 锚点 HIT、12 旧文零残留）；帮助中心
    knowledge / api-marketplace / agent-skills 三章；api_reference（`use_skills`）；技能技术方案新 §12.5；
    知识图谱技术方案 §8 按次开关条、验收文档 §10.4 批注 + 新 §10.5。**帮助中心既有缺口**：
    `/knowledge-graph` 页面没有帮助章节映射（`content/help/index.ts` 0 处），知识图谱页的本次改动只能
    落在知识库章节——是否补建「知识图谱」章节待用户拍板。
  - **not_run / 待裁定**：其余三个确认框的勾选项只有组件用例覆盖（未在浏览器逐个目视）；带技能的真实
    S4 评审、真实审计报告生成仍未执行；CI 全量门禁未派发；本批提交未推送（待用户确认）。
- **2026-12-30 技能拓展第四批（用户三项裁定「推送 / 需要 / 需要」：02f13eb4 已推；首次深度抽取先确认 +
  「知识图谱」帮助章）**：
  - **推送**：第三批 `02f13eb4` 已推 origin/main（`36138b9f..02f13eb4`）。
  - **首次深度抽取改为先确认**（补第三批待拍板项）：`ExtractionActions.onDeep` 的「从未抽取」分支由直接
    `startDeep(false)` 改为弹「开始深度抽取？」——正文「该知识库还没有抽取结果。」+ 分片计划（需调用大模型
    抽几片 / 有缓存时几片恢复、几片调用，超单次上限说明分多次）、技能参考勾选（缺省勾选），有缓存分片时附
    「全部重新抽取」次要动作；没有可抽的分片时不弹框、直接发请求由服务端报错（与此前一致）。技能侧意义：
    按次开关覆盖工具栏「深度抽取」的全部五类确认框。保持直接开始的两处：快速抽取首次运行、状态行
    「继续抽取」快捷按钮（走缺省值=参考技能）。
  - **「知识图谱」帮助章**（补既有缺口，平台合同 §6 第 11 条）：新建 `content/help/knowledge-graph.md`
    （选库与本体设置 / 快速与深度抽取对照表与确认框 / 看图与查图 / 维护图谱，开头辨析「知识图谱=知识库的
    实体关系视图」），`HELP_CHAPTERS` 注册 `id=knowledge-graph`、`navPrefixes=["/knowledge-graph"]`、
    order 36，归「智能体中心」组；知识库章辨析与 `agent-skills.md` 深度抽取条目指向新章。帮助中心现为
    36 章（首页门户 2 / 算法平台 6 / 智能体中心 7 / 质量管理 20 / 系统管理 1）。
  - **测试**：`kg.test.tsx` 22（既有「首次直接开始」用例改为「首次先确认、确认前不发请求」；+2：首次确认框
    遵守技能勾选与次要动作、无可抽分片不弹框）；`QualityPages.test.tsx` 帮助中心 4（+1 定位用例，**变异
    验证**：前缀改错即红；进度断言 18/35 → 19/36）。前端全量 117 文件 813 过/19 跳过、tsc 零错。
  - **部署与活体**：前端重建 + cp + commit。浏览器：`/help?page=/knowledge-graph` 打开即「本页帮助：
    知识图谱」、章节 36、进度 15/36，正文含对照表渲染正常；临时库（1 篇文档、从未抽取）点「深度抽取」
    弹「开始深度抽取？」（「需调用大模型抽取 1 个分片（耗时较长）」、勾选默认勾选），取消后无任务产生；
    空临时库点「深度抽取」不弹框、提示条为服务端报错「No documents to extract from」。临时库已删除。
  - **更正（验证途中的一处误判）**：曾向用户说「空库不出现在知识图谱页的库下拉里」——错。接口返回全部
    11 个库，下拉是 antd 虚拟列表、只渲染可视窗口内的 10 项；用方向键移到第 11 项即选中空库并完成验证。
    教训：读下拉选项不能只数已渲染的 DOM 节点，以接口返回为准。
  - **文档**：手册 §6.4/§7.10 + docx 重导（23 锚点 HIT、14 旧文零残留）；帮助中心 knowledge-graph（新）/
    knowledge/agent-skills 三章；知识图谱技术方案 §8 新增「首次抽取也先确认」条；验收文档 §10.5 批注 + 新
    §10.6；技能技术方案 §12.5 批注 + 新 §12.6。
  - **遗留 / not_run / 待裁定**：空库点「深度抽取」的提示是服务端英文原文（既有行为，未改）；带技能的真实
    S4 评审、真实审计报告生成仍未执行；CI 全量门禁未派发；本批提交未推送（待用户确认）。
- **2026-12-30 技能拓展第五批（用户裁定「不要自动匹配，需要用户手动选择，默认不启用」+「今天新增的这四部分，
  都不要自动匹配」；2026-12-31 收尾，用户指示「本次完成后直接推送」）**：
  - **裁定范围**：今天新增的四部分=对话 API 技能绑定、审计报告叙述、建模智能体 S4 评审、知识图谱深度抽取。
    其中对话 API 绑定与 S4 评审上线时就是手选（不改）；**审计报告叙述与知识图谱深度抽取由自动匹配改为
    用户手选、默认不带**。AI 对话的「自动匹配相关技能」是既有可选开关（不属今天新增），未改。
  - **后端（自动匹配入口退役）**：删除 `skill_runtime.match_skill_reference` 与自动注入门槛
    `AUTO_INJECT_MIN_SCORE`、知识图谱的 `kb_skill_reference`、审计的 `_matched_skill_reference`。新增
    `skill_runtime.load_selected_skills(db, skill_ids, max_skills=)`——严格解析：去重保序、超限
    `SKILL_TOO_MANY`、id 不合法/不存在/已停用 `SKILL_INVALID`，不补依赖、不静默跳过；
    `skills_by_ids_lenient` 供异步任务执行期按 id 宽松重取（不可用的跳过并记 warning）；
    `build_selected_skill_context` 拼引述块（source=selected）。
  - **知识图谱深度抽取**：`POST /knowledge/bases/{id}/graph/extract` 请求体由按次开关 `use_skills` 改为
    `skill_ids`（≤2；旧开关不再识别、也不落任务参数）；llm 分支严格校验，不合法 → 422；合法时把技能 id 落
    任务参数。任务内 `selected_skill_reference(db, params.skill_ids)` 取代「库名 + 本体词表」打分，日志改为
    `kg skill references: selected=[…]`。引述块落位与预算不变（用户消息、待抽取文本之前；1500/3000/≤2）。
  - **审计报告叙述**：`ReportRequest.skill_ids`（缺省空列表；模型 `extra="forbid"`）；端点在写审计动作之前
    校验，不合法 → 422 `{"code","message"}`；`changes["skills"]` 记所选技能名并加入 `allowed_changes`；
    `build_report(..., skill_ids=)` → `_narrative` 把引述块拼在叙述 prompt 最前面。预算 2000/4000/≤2；引述块头
    声明「用于审计口径参考，结论与数字仍只依据证据清单，资料与证据冲突时以证据为准」。
  - **前端**：①知识图谱五类深度抽取确认框各加「技能（可选；最多 2 个）」多选（`KG_MAX_SKILLS=2`，缺省不选
    =占位「不使用技能」；选项只列已启用技能，加载失败不阻断抽取；说明里写明只使用所选、不会自动匹配、
    默认不使用）；`startDeep(force, skillIds)`，请求体仅在有选中时带 `skill_ids`；「上次深度抽取没有完成」框
    注明所选技能只影响「全部重新抽取」（已抽分片走缓存）。②审计「生成报告」弹窗加同款多选
    （`AUDIT_MAX_SKILLS=2`），`createAuditReport(projectId, templateKey, params, skillIds)`。
  - **测试**：后端 test_kg_pipeline 42（技能相关 9：手选出块 / 不选为 None / 执行期跳过不可用 / 任务级接线 /
    端到端 / 库名与技能同名不选不注入 / 接口记录手选、去重、不选不落键、旧 `use_skills` 不再识别、四类 422
    不建任务）、test_audit_qa 19（+5）、test_wave2_fixes_20261128 23（+2 HTTP 级：带技能生成的 prompt 含
    技能且 `AuditEvent.changes` 含 `{"template","skills"}`；三类 422 不建报告）、test_agent_skill_runtime
    22（5 个新用例替代 4 个自动匹配用例）。**变异验证**：两处引述块构造入口临时改成不调构造函数、恒返回
    None（模拟注入静默空转）→ 三模块 5 用例变红（2/2/1），还原后全绿。前端 kg.test 23、
    AuditQaPage.test 5，全量 117 文件 816 过/19 跳过、tsc 零错。
  - **部署与活体**：部署前确认栈内无进行中任务；五文件 cp 四容器 + 容器内编译校验 + 重启；前端重建 + cp +
    commit。**知识图谱真实栈对照**（临时库各强制深度抽取一次，均 succeeded）：不带 `skill_ids` → worker
    日志无技能参考行；带手选 → `kg skill references: selected=['industrial-ontology-modeling']`；
    超限/停用 → 422「最多选用 2 个技能」「技能不存在或已停用」。**审计真实栈**（临时项目）：两份报告 200，
    `audit_events.changes` 分别为 `{"template":"quality"}` 与
    `{"template":"quality","skills":["agent-skill-authoring"]}`；两类 422 且报告数不变；临时项目已删（204）。
    **浏览器目视**：两处弹窗的技能下拉缺省均为「不使用技能」。临时库已删（知识库恢复 9 个）。
  - **验证中发现的既有问题（未改，待裁定）**：①审计叙述是单次模型调用，上游流偶发卡住
    （`LLMStreamStalled: no data for 60s after output began`）或返回空即回退结构化要点，且 `_narrative`
    的兜底 `except` 不记日志——6 次真实调用里 3 次回退，回退与否和是否带技能无关（容器内直调网关探测
    佐证，脚本 `audit_narrative_probe.py`）；②审计与深度抽取里手选的技能暂不计入 `mark_skills_used`
    使用次数（按任务还是按分片计数待定）。
  - **文档**：手册 §6.4/§6.5/§7.10（消费面总表合并为五处手选单表）/Q9/§10 + docx 重导（22 锚点 HIT、
    25 旧文零残留）；帮助中心 knowledge-graph / audit-qa / agent-skills 三章；api_reference（extract 行
    `skill_ids` + 新 §17 审计问答）；技能技术方案 §12 批注、§12.2 标「已退役」、新 §13；知识图谱技术方案
    §8 批注 + §8.1；验收文档 §10 批注 + 新 §10.7；补齐路线第二批技术方案 §9.3 批注（报告接口新增
    `skill_ids`，原表保留）；质量管理手册 §5.2 补第 5 条指向智能体中心手册 + docx 重导（3 锚点 HIT）。
    历史条目一律保留原文、以批注指向新口径。
  - **自查更正**：①复读手册 Q9 发现开头「都是…不会自动匹配」与同句里 AI 对话的「自动匹配相关技能」矛盾
    → 改为「默认不自动匹配（AI 对话的自动匹配相关技能要自己勾）」；②docx 校验脚本首版把「自动匹配」
    四个字整体判旧，会误伤新文案「不会自动匹配」与对话的「自动匹配相关技能」→ 改为只列完整旧短语。
  - **提交前最终回归（2026-12-31，对最终代码重跑）**：后端 8 模块按 CI 同款隔离全过（test_kg_pipeline 42 /
    test_audit_qa 19 / test_agent_skill_runtime 22 / test_wave2_fixes_20261128 23 / test_knowledge 18 /
    test_module_imports 2 / test_api_project_access 16 / test_chat_api_skills 5，FAILED: none）；tsc 零错；
    前端全量 117 文件 816 过/19 跳过。
  - **验证途中定位到的既有问题（非本批引入，未改，待裁定）**：本机跑这两个模块会**真实调用大模型**——
    `test_kg_pipeline::TestKgFusion::test_alias_and_conflict_and_fuzzy`（图谱融合 `_llm_arbitrate`）与
    `test_wave2_fixes_20261128::TestAuditReportEndpoints::test_detail_and_export_md`（报告叙述 `_narrative`）
    没有给网关打桩，pytest 与 unittest 两种运行器下都经系统代理真实发出请求（用本机配置的缺省档案），失败后
    被降级逻辑吞掉所以照样通过；CI 无凭据时走的是另一条失败路径。线索是隔离回归日志里的
    `ResourceWarning: unclosed SSLSocket … 127.0.0.1:7897`（第二批回归日志即有）。定位工具
    `diag_socket_unittest.py` / `diag_socket_connect.py`（`sys.addaudithook` 监听 `socket.connect`；
    pytest 口径必须把事件写文件——用例期间的打印会被捕获丢弃，首版因此误得「零连接」）。建议给这两条
    用例打桩。
  - **遗留 / not_run / 待裁定**：带技能的真实 S4 评审未执行；空库点「深度抽取」的英文提示未改；上述审计
    叙述偶发回退（是否至少重试一次并记 warning）与使用次数口径待用户裁定。CI 全量模式未派发。
  - **推送**：第四批 `6e6d7e78` 与本批提交按用户 2026-12-31 指示一并推送；结果以远端为准，回执在后续条目登记。
- **2026-12-31 S1 契约容错四缺口根修（用户报任务 a297e663「报错」+ 追问「之前是不是已经修复过了」）**：
  现象：任务第 1 轮 S1→S3 跑完（recall_minority 0.8601 < 0.9 门禁未过）后进入第 2 轮，S1 首次输出在
  `domain_reasoning` 后多打一个 `}`（解析器 `Extra data: char 308`）→ 唯一一次修复重试的输出 6 条
  `leakage_suspects` 全缺 `why` → `AGENT_S1_CONTRACT_FAILED` 升级 `waiting_escalate`。
  - **定性**：修过但没修全。dd314f92（修复回路 1 次 + 骨架提示词）与 598a91fe（仅
    `expected_important_features` 别名归一化）当时已生效（档案里有「修复重试仍失败」「raw_first」字样），
    但四个缺口未覆盖：① `parse_llm_json` 对语法级漂移零容错，修复机会被耗在语法上；② 条目级容错只
    覆盖一个列表，其余三个缺字段即拒收——帮助中心 agent-e2e 曾把 `leakage_suspects[].why` 缺失记成
    「偶发，重提一次即可」，是绕过不是修复；③ 修复回路仅 1 次；④ 失败留证固定 1500×2，必超
    `_escalate` 的 2000 截断，重试原文恒不可见（本次排障只能靠错误清单推断）。
  - **连带发现**：`_s1_digest` 用 `getattr(item, "reason"/"columns")` 取值，契约字段是 `why`/`column`
    → 档案里关注通道理由/泄漏理由恒空、质量动作列名恒空，本任务优化报告据此误判「S1 产物字段大面积
    空缺直接导致 CONTRACT_FAILED」。审计流水（platform_audit_events）只存元数据不存原始回复。
  - **修复**（契约模型与提示词不动，红线不放宽）：`parse_llm_json` 仅对「Extra data + 逗号接后续键」
    签名摘掉提前闭合的括号，其余原样上抛并保留原始错误；`_normalize_report_items` 三个列表统一
    （身份字段只认别名、救不回才丢弃；解释性字段缺省补占位「（大模型未给出理由）」；泄漏嫌疑列不因缺
    理由丢弃）；`CONTRACT_REPAIR_ATTEMPTS` 1→2（多轮对话、每次带上轮错误；首次修复即成功调用数不变）；
    留证按 `ESCALATION_DETAIL_LIMIT`（contracts 常量，runner._escalate 同用）排版；`_s1_digest` 改取
    `why`/`column`。
  - **验证**：test_agent_contracts 36（新增 5 + 改 1）、test_agent_runner 29（新增 1）全过；变异验证——
    四个修复点同时改坏时 6 个新/改用例全红、还原后全绿；**事故原文回放**（档案留存的前 1500 字符逐字
    + 补全尾部，叠加重试失败形态）原生解析复现 `Extra data / char 308`，修复后全链通过、6 个泄漏嫌疑列
    全保留；17 个受影响模块按 `run_suite.run_modules`（CI 口径）隔离回归 340 用例全过
    （test_kg_pipeline 反选 `TestKgFusion::test_alias_and_conflict_and_fuzzy`——会真实调用大模型的既有
    问题，见上一条登记）。脚本 `temp_test/replay_a297e663.py` / `regress_a297e663.py`。
  - **文档**：技术方案「大模型驱动自动建模流水线」AnalysisReport 节新增「契约校验的容错层次」；手册 §3.8
    错误码表下补说明（表仍「原文照录」）+ docx 重导（锚点 3 HIT、旧括注零残留）；帮助中心 agent-e2e
    第 4 坑改写（源码已改；5173 前端镜像是否已为此重建见部署回执）；本台账。
  - **部署 / 重跑**：见下一条回执。
- **2026-12-31 a297e663 根修的部署、重跑与连带修复回执**（接上一条）：
  - **部署前探测**：三容器内 agent 三文件与 audit_qa 两文件哈希 == HEAD（fc210243），而主工作树有并行会话
    **未提交且未部署**的 audit_qa 等改动 → 镜像必须从已提交内容构建。
  - **构建**：`git archive 6796de8b ml-platform/backend` 导出到 WSL 原生 fs + 补 wheelhouse + 临时 compose override
    改四服务构建上下文（`temp_test/build_a297e663.sh` / `override-a297e663.build.yml`）。**首次并行构建失败**：
    换上下文目录致 pip 层缓存全失（两变体各重装约 3GB），四镜像并行导出解包时 `no space left on device`
    （解 `/app/wheelhouse/numpy-*.whl` 时写失败），三镜像半解包、migrate 被 CANCELED；标签已指向半成品，旧镜像
    记录随即被 containerd 回收（`docker tag` 回退报 No such image）。处置：逐服务串行 `build backend → worker →
    scheduler → migrate`（缓存全命中）全部 exit 0。栈全程无恙（容器未动、postgres/redis 零报错、backend 200）。
  - **完整性核对**（半解包镜像抽查哈希会「恰好正确」，不能凭抽查部署）：四镜像关键文件哈希 == `git show
    6796de8b:<路径>`；`/app/app` 374 个 .py 清单摘要一致；wheelhouse 172 文件 / 1,285,376,599 字节、app 378 文件
    逐字节一致（`verify_images_a297e663.sh`，INTEGRITY_BAD=0；首版用 `du -sb` 误报——overlayfs 目录项计量差）。
  - **上线**：栈空闲预检（进行中 agent_runs=0、近 3 分钟 llm egress=0、celery 队列=0）通过 → `up -d backend worker
    scheduler` → backend healthy；三容器 15 项哈希 SAME、worker 运行镜像 == 标签；容器内导入与功能冒烟
    `SMOKE_OK repair_attempts=2 leakage_kept=6`；5173 入口 /api/health 200、首页 200；三容器日志零 traceback。
  - **重跑**：备份整行 `temp_test/backup-a297e663-20261231/`（63.5KB 行 JSON + 三份档案）→ DB CAS 复位 pending →
    02:10:22 UTC 调度器拉起。**第 1 轮 S1 一次通过**（传输层先败 1 次后成功，10s / 2355 completion tokens）：
    模型又一次漏写 6 条 `leakage_suspects.why`——就地补占位、6 个泄漏列全部保留、未触发修复调用；档案
    focus_channels 5 条理由齐全、quality_actions 带列名（`_s1_digest` 修正生效）。**S2 被上游阻断**：截至
    02:51 UTC 25 次 `LLM_TRANSPORT_ERROR`（每次 60~240s 后断开）、0 次成功，自动重连中（单次调用最长守 1h）。
    与本次改动无关（12-29 原始运行的 S2 同形态；并行会话当日上午也记录上游流偶发卡住）。终态待后续登记。
  - **连带发现并修复（87794ff4）**：重连状态上报 `_note_reconnect` 裸调本模块未定义的 `utcnow`（84ce8527 改为
    局部导入后、181c2a14 新增时漏改）→ NameError 被兜底 `except` 吞掉，`memory_json.reconnect` 从未写入，
    「正在重连（第 N 次）」自 11-18 引入起从未出现。修复=局部导入 + 兜底改记 warning；回归用例先红后绿
    （test_agent_runner 30 + test_agent_llm_retry 15 过）。帮助中心 agent-oneclick-deploy 过时重连参数同步更正。
    **部署=热补**：已提交 blob `docker cp` 三容器（哈希 == cc964f4e0974）+ 容器 `docker commit` 回标签；backend /
    scheduler 已重启加载；**worker 未重启**（重启会让执行中任务被清扫成 AGENT_RUN_INTERRUPTED），文件已就位、
    下次重启加载；migrate 标签未带此修复（不执行智能体代码）。
  - **磁盘**：峰值 88%；构建临时目录已删，本构建的上下文源缓存 1.3GB 已回收，四条层记录为镜像自身层不可回收
    → 82%（14G 可用）。并行会话 11-27 / 12-23 两条各 3GB 的 pip 层缓存未动（主树构建仍可用）。
  - **未做 / 待裁定**：① 两个提交（6796de8b、87794ff4）未推送；② 帮助中心两处 md 改动仅源码，5173 前端镜像
    未为此重建（并行会话正在改前端，随其下次前端部署上线）；③ CI 全量未派发；④ S1 提示词 `data_quality_actions
    ≤8` 与本数据集 45 个常量列的矛盾会诱发模型纠结（重跑的 S1 思考里仍在犹豫），是否改提示词待裁定；
    ⑤ 上游持续故障时 S2 的失败预算=8 次 × 单次最长 1h，任务最长可挂 8 小时才升级 AGENT_S2_LLM_FAILED，
    是否收紧待裁定；⑥ `waiting_escalate` 无应用内「重试」入口，仍只能 DB 复位；⑦ Mimosa 提交前扫描
    `scanner_no_output`，本次不构成安全结论。
- **2026-12-31 技能拓展第六批（用户裁定「1、2、3、4 都按照你建议的方案实施」：第五批登记的四项待裁定落地）**：
  - **第五批推送回执**：`fc210243` 已推 origin/main（`02f13eb4..fc210243`，连同第四批 `6e6d7e78`）；推送触发的
    CI run 52877495700 按用户指示未等待结果。
  - **① 单元测试不再真实调用大模型**：用户裁定的是两条；排查同类调用点后共处理 5 条既有用例（都没给网关打桩，
    本机每跑一次就真实调用——用本机缺省档案、走系统代理或直连，调用失败被降级逻辑吞掉所以照样通过）：
    `test_kg_pipeline::TestKgFusion::test_alias_and_conflict_and_fuzzy`（融合仲裁改为不可用 → 进人工队列）、
    `test_wave2_fixes_20261128::TestAuditReportEndpoints::test_detail_and_export_md`、
    `test_audit_qa::TestCitations::test_build_report_renders_evidence_list`、
    `test_audit_qa::TestAskMetrics::test_off_registry_question_is_denied`、
    `test_audit_fixes_20261127::…::test_audit_report_falls_back_without_gateway`（此前全靠真实调用失败才
    通过）。后三条是排查中发现并一并处理的——其中两条调用 `build_report`，本批的重试会让真实失败的等待
    时间翻倍。**验证**：unittest 口径下四个模块连到外网/代理的 `socket.connect` = 0；`test_audit_qa` 耗时
    66s → 3.5s。定位工具 `temp_test/repro-annotation/diag_socket_unittest.py`（`sys.addaudithook`）。
    **教训**：pytest 会捕获并丢弃通过用例的打印，钩子事件必须写文件，否则得出「零连接」的假阴性（本轮先踩
    后更正）。
  - **② 审计叙述：失败重试一次 + 留痕**：`AUDIT_NARRATIVE_ATTEMPTS=2`，只重试暂态失败（复用
    `agent.llm_client._is_retryable_error`），空回复重试时正文预算翻倍（400 → 800）；每次失败与最终回退都记
    warning。**重试前必须提交调用方会话**——网关把出口审计行写进调用方事务且不提交，审计链行锁会被带进
    下一次网络调用（60s+），全平台写审计的请求排队（e99a06e2 / 9e0264c9 修过的 P0 根因）；用
    `_settle_caller_transaction(db)` 释放，端点在调用叙述前没有业务写入，提交的只有审计行。前端
    `createAuditReport` 单独放宽超时到 180s（全局 30s 等不到重试结果，而服务端仍会生成并入库）；真等到
    超时给中文提示并保留弹窗。
  - **③ 手选技能计入使用次数（按任务计一次）**：审计报告在叙述由模型成功生成时计（`build_report(stats=)`
    回填 `narrative_from_model`；在审计动作提交**之后**调用 `mark_skills_used`——它自带提交，不能放进审计
    事务）；深度抽取在任务 succeeded、带技能引述块且至少一个分片由模型返回时计（`skill_model_returns`）；
    回退、任务失败或取消、全走缓存回放、执行期被停用而跳过的不计。单位选「任务」：按分片计会放大几十上百倍。
  - **④ 深度抽取业务提示改中文**：`No documents to extract from` →「该知识库还没有文档，请先上传文档再抽取」
    （带 `doc_ids` 时为「所选文档不存在」）；同一个按钮能触发的另一条英文 `No chunks available for LLM
    extraction` 一并改为「文档尚未完成切分，请稍后再试」。
  - **测试**：后端 9 模块按 CI 同款隔离全过（`test_audit_qa` 25、`test_audit_fixes_20261127` 20、
    `test_wave2_fixes_20261128` 24、`test_kg_pipeline` 45，牵连 5 模块）；**变异验证** 7 项全红（去掉重试 3、
    去掉重试前提交 1、去掉 warning 3、不翻倍预算 1、去掉审计计数 1、去掉图谱计数 1、还原英文 1）。前端
    `AuditQaPage.test.tsx` 6（+1）、全量 117 文件 817 过/19 跳过、tsc 零错。
  - **共享工作树处置**：验证期间并行会话在同一工作树持续改动并提交（`6796de8b`，另有一批未提交：
    experiments / TrainingJobsPage / help index 等），其半成品会让共享树里的 tsc 与全量测试失败。本批改为在
    **干净临时工作树**（`git worktree`，基线 `6796de8b` + 本批文件）完成文档修改、全部验证与提交，再同步回
    共享树——只带自己的文件，对方的未提交改动原样保留。**发现**：`docs/03-架构与参考/api_reference.md` 在
    技能拓展之前就已与原件不同步（399 对 420 行，最后更新于 bbdaed7b），本批只把涉及的 §17 补进副本，其余
    历史漂移未处理。
  - **部署与真实栈活体**（本机 Docker 栈，真实大模型）：4 个后端文件 cp 到 backend / worker / scheduler，API
    容器已重启；worker / scheduler 进程未重启（栈内有并行会话的智能体任务 a297e663 在跑，不能打断）——
    worker 的抽取模块是任务内延迟导入，且 worker 自重建以来尚未加载过旧版，新任务直接加载新代码（下面的
    真实任务即经此路径）。前端从干净临时工作树构建部署，容器内 4 项标记自检齐全。活体：中文提示 3/3；叙述
    重试（容器内直调，第一次人为卡住）事件顺序 call → warning → 提交会话 → call → recovered，第二次真实
    调用 4.4s 成功；审计使用计数 0 → 0（不选技能）/ 0 → 1（带技能，叙述由模型生成 2.9s）；深度抽取使用
    计数 1 → 2（任务 succeeded 1/1，worker 日志 `kg skill references: selected=['agent-skill-authoring']`）。
    临时项目与临时库已删除。期间后端容器曾被并行会话暂停约 30 秒（10:49:01–10:49:30），等恢复后才重启。
  - **文档**：手册（智能体中心 §6.4/§6.5/§7.10、质量管理 §5.2）+ docx 重导；帮助中心 audit-qa /
    knowledge-graph / agent-skills 三章；api_reference §17 补充耗时与超时说明（原件与 docs/03 副本，副本
    同时补入 §17）；技能技术方案 §13 批注 + 新 §14；知识图谱技术方案 §8.2；验收 §10.8；补齐路线第二批
    方案批注。
  - **not_run / 遗留**：真实栈自然发生的「卡住 → 重试成功」未复现（重试路径为人为制造卡住验证）；前端 180s
    超时未在真实浏览器里等到；worker / scheduler 进程重启未执行（待栈安静）；CI 全量模式未派发；本批提交
    未推送（待用户确认）。
  - **部署回执（2026-12-31 11:03）**：栈安静后（重启脚本内再次确认进行中任务为 0）已重启 worker 与
    scheduler，至此 backend / worker / scheduler 三个容器都在运行本批代码——上文「进程未重启」与 not_run 里
    的对应项关闭。not_run 里仍开放的只剩：真实浏览器等到超时、CI 全量门禁、推送。
  - **推送回执（2026-12-31，用户裁定「推送」）**：本批 `c9efc6b0`、`e8861cce` 与并行会话在同一主干上的提交
    （推送时为 `6796de8b`、`87794ff4`、`4fc8cef6`、`fd99f9d1`）一并推送 origin/main；推送触发的 CI 按用户
    2026-11-16 指示不等待结果。not_run 里仍开放的只剩：真实浏览器等到超时、CI 全量门禁。
  - **上一批 CI 定性（本次推送前核对时查到）**：第五批推送触发的 run 52877495700 结论为 **failure**——只有
    `Quality (windows-latest)` 的「Run frontend tests」步骤失败，前端 117 个文件里 1 条：
    `AgentSkillsPage.test.tsx` › offers repository and catalog-entry deletion only for custom repositories
    `expected undefined to be truthy`（第 760 行：`waitFor` 用默认 1s 时限等可见的 Popconfirm 弹层，调用栈为
    `wait-for.js` 的 `checkCallback`，即等待超时）；同一次运行里 Ubuntu 作业与后端套件通过。**不是第五、六批
    的回归**：该测试文件、页面与技能接口自 `02f13eb4` 起无改动（最后修改于 `355728a4`），上一次 run
    52694037908 的 Windows 作业通过，本机（同为 Windows）第六批全量 817 过里这条用例也通过——定性为既有用例
    在慢运行器上的时序偶发（同文件 `0b55cdf1` 修过同类问题）。**用户指示不需要现在处理**（「你推送就行，
    不用解决 CI 测试报错的问题」，并澄清不是不处理）：先推送；放宽该 `waitFor` 时限（只改测试代码）留待后续。
- **2026-12-31 a297e663 重跑终态登记（接「a297e663 根修的部署、重跑与连带修复回执」）**：`02:57:34 UTC`
  **accepted**（一轮通过，13,916 token）。S3：recall_minority 0.9171 / f1 0.8389 / precision 0.7729 /
  accuracy 0.9456 / roc_auc 0.9855（全量 5000 行）；集成未采纳（soft voting recall 0.8549 < 单模型）；S4
  硬门禁过、评审 pass（评审提示前 6 重要特征里 4 个为时间/序列派生，建议按时间切分复核）。S2 脚本一次过
  沙箱，剔除 6 个泄漏嫌疑列。上游链路：S1 败 1 成 1、S2 败 26 成 1（约 41 分钟后才放行）、S4 败 1 后成。
  产物：特征表工件 b65dfe8c（同名数据集新增一份，旧 92a810bc 保留）、配方 0911eea4 v1、冠军工件 b144fdc4。
  - **重连可见性修复已全量生效**：任务进终态后 `03:05 UTC` 栈空闲预检通过，重启 worker；三容器
    `runner.py` == 87794ff4（cc964f4e0974），进程内 `_note_reconnect` 已用 `_note_utcnow`。
  - **自动服务化失败——独立缺陷，未改，待裁定**：`_auto_servitize_if_requested` 取「项目内最新 running
    部署」绑定且不校验归属。本项目最新 running 部署是另一任务 b3e40686 的
    「智能体部署-b3e40686-9450a9」（5e2a6085，模型按原始列 + set_time 独热训练），本任务的 25 个工程特征
    喂不进去 → 真实冒烟 fail-closed（`自动特征工程后仍缺少模型特征列：set_time_*、sch、tipn、wld1c…`）→
    草稿不可发布——没有放出坏 API 是对的，但用户看到的是 `auto_servitize_failed` 而非「本任务尚无部署」。
    本任务冠军尚未铸成部署，需从档案页一键部署。建议修法：只绑定模型版本溯源到本 run 的部署，否则落
    `pending_no_deployment`（产品行为变更，待用户裁定）。
- **2026-12-31 模型训练页合并：实验 / 训练任务双页签 → 单页主从布局（用户问「实验、训练任务有什么区别，
  需要分成两部分吗」→ 裁定「合并」）**：
  - **定性**：实验是项目下的命名容器（1:1 对应追踪侧实验），训练任务是挂在实验下的一次执行、创建时必挂实验
    ——两者是父子层级而非并列两部分；原页两个平级页签把层级拆开，且强制「先去实验页签建实验、再切任务页签
    建任务」。本机库只读实证：5 实验 / 5 任务一一对应，全部是自动建模自动创建的专属实验，手动「新建任务」
    0 条；「训练任务」页签与自动建模页任务列表同源（`/training/jobs` 不按来源过滤）。
  - **实现**：
    - 前端 `TrainingJobsPage.tsx` 改单页两栏——左栏「全部任务 + 实验列表」（名称 / 实测运行记录数 / 项目名 /
      删除），右栏任务表随选中项过滤；选中具体实验时顶部信息条 + 「运行记录」入口，新建任务直接归入（项目与
      实验预填）；「全部任务」下实验与项目合成一列「实验」（主行实验名可点下钻、副行项目名）；任务加「来源」
      标签（自动建模 / 手动训练），实验被删后的任务标「实验已删除」；项目筛选同时过滤两栏，选中项被筛掉或
      删除后回「全部任务」。
    - 三处既有缺陷同批修复：① 运行记录数列恒 0（列表接口从不计算）；② 新建实验固定落在项目列表首项而非
      当前筛选项目（创建后还按该项目刷新，与筛选不一致）；③ 新建任务弹窗的实验下拉不按所选项目过滤，
      选到别的项目的实验提交即 404。
    - 后端：`GET /api/experiments` 返回实测 `run_count`——一次批量查追踪服务，达单次上限（1000）即逐实验
      统计（与运行记录弹窗同口径）；追踪服务不可用时列表不失败、逐项 `run_count: null`（未知，不等于 0），
      追踪侧已缺失的实验记 0；`run_count` 契约放宽为可空（`int | None`）。
  - **自引入并自修的回归**：列表开始初始化追踪客户端后
    `test_automl_tracking::test_experiment_list_reports_automl_binding` 转红——未配置追踪服务的进程会按平台
    设置自行构造客户端，当前 MLflow 版本（v3.15）对文件后端在构造时即抛 `MlflowException`，发生在错误翻译层
    之外 → 未处理 500。修复：客户端构造失败与未配置同等对待（列表降级、详情结构化 503；此前这条路径本身
    就是 500）。
  - **浏览器实测中收敛的三处**（1280 宽首屏截图即暴露）：① 右栏比合并前的全宽页签窄，长实验名 / 项目名换行
    把行撑到 3–4 行 → 长文本列单行省略 + 表格横向宽度取各列宽度之和（容器窄时滚动而不是把列压扁）；
    ② 「全部任务」列多 → 实验 / 项目合成一列、左栏定宽 270 不随容器拉伸、列宽收紧（选中实验视图 935px /
    全部任务 1175px）；③ 1920 宽下操作列仍在视口外 → 操作列固定右侧（沿用数据管理 / 漂移监控 / 处置工作台的
    既有做法；统一列表设计规格未禁止，原测试「不固定」断言同步反转）。
  - **验证**（干净工作树 = 本批提交前的 HEAD `e6c6e134` + 本批改动，与提交内容逐文件核对一致）：前端 tsc
    通过、vitest 全量 117 文件 823 过 / 19 跳过；`TrainingJobsPage.test.tsx` 12 用例（下钻 / 归入新建 /
    来源 / 弹窗按项目过滤 / 筛选项目下建实验 / 删除后回全部任务等）；后端 6 模块逐个独立进程全过——
    test_api_experiments 16（新增 5）、test_experiment_tracking 8、test_automl_tracking 68、test_training 11、test_training_tasks 6、
    test_tensorboard_gateway 8；两处变异验证（去掉截断回退 → 排后的实验被漏记成 0；去掉错误翻译 → 降级用例红）
    均如期变红后还原；真实环境：一次性容器（`docker compose run --rm`，只读挂载干净工作树代码）对真实追踪
    服务核对 5 个实验运行记录数 71 / 21 / 31 / 11 / 81，与逐个查询一致；`npm run build` 通过。
  - **浏览器活体**：实测时并行会话正在重建栈并重跑任务，为不打断，用临时开发服务器（localhost:5199 代理现有
    栈，不碰共享容器）——默认全部任务视图 / 来源标签 / 归属列、点实验名下钻、选中实验后的信息条与单任务、
    运行记录弹窗（81 条子记录）、新建任务预填（项目与实验自动带入，实验下拉只列该项目的 3 个实验、数据制品
    按项目加载）、项目筛选同时过滤两栏、新建实验默认项目 = 筛选项目，1280 / 1440 / 1920 三档视口截图核对，
    全部符合预期。**未走通**：对比、新建等 POST 操作在 5199 被平台来源校验拦截（`CORS_ORIGIN_FORBIDDEN`，
    白名单仅 5173）——环境限制而非缺陷，相关端点本批未改、由测试覆盖；栈里仍是旧后端，左栏运行记录数显示 0。
    登录态用后端签发的 40 分钟临时令牌（管理员口令非初始口令，未获取），用后已清除。
  - **文档**：操作手册 §1 表与 §8（+ docx 重导：5 处新锚点 HIT、4 处旧表述零残留）、平台说明文档 §2.7、
    两份 api_reference 补「8.2 实验」与 `run_count` 口径、帮助中心新增「模型训练」章（36→37，order 34，
    `/training` 映射——此前该页无帮助章）+ `QualityPages` 进度断言 19/36→20/37 与新章定位用例；本台账。
  - **部署 / 遗留**：提交与部署回执见下一条。未做（范围外，待裁定）——删除实验不清理追踪侧（追踪库 166 个
    实验 vs 平台表 5 个，孤儿来源未逐一核实）；AutoML 任务在进度列仍显示「轮次」文案；手动训练固定 SGD
    线性模型且本机 0 使用。
- **2026-12-31 服务化绑定归属校验 + S2 网络失败墙钟预算（用户对前条「待裁定」两项裁定「2、3 按照你的建议来实施」，同轮指示推送）**：
  - **② 归属校验**：`servitize.deployment_owned_by_run`——部署名（`智能体部署-{run8}-…`）/ 注册模型名
    （`agent-s3-{run8} - …`）/ 模型库名（`智能体S3冠军-{run8} …`）任一带本 run8 段，或库条目物化自本 run
    冠军工件（跨命名兜底），任一命中即本任务产物；判定异常按不归属 fail-closed（宁可待人工部署，不绑错）。
    runner 自动路径改为逐候选过滤；无归属部署 → `pending_no_deployment` + `servitize_note` 说明（前端档案
    静态标签不渲染 note，形态兼容）。`_running_deployments` 抽成模块级测试缝（部署行 model_version FK
    不可空须建全链，单测免造）。测试：归属跳过（复现 b3e40686 部署名）/归属绑定/OwnedByRun 5 例。
  - **③a S2 网络失败总预算**：单次重连护栏（30 次×10s + 最长 1h 墙钟）不动；阶段级新增累计墙钟预算 2h，
    与 8 次次数预算「或」语义先到先判——8×1h=8h 最坏挂起压到 2h（实测恢复窗口 41 分钟：本日重跑 S2 连断
    26 次后放行，2h ≈ 3 倍余量）。
  - **连带根修（新测试暴露的潜伏 bug）**：`_run_s2_stage` 预算耗尽原写法 `return self._escalate(...)` 返回单个
    AgentRun，调用方按三元组解包 → TypeError 崩执行线程 → 用户看到 `AGENT_EXECUTOR_CRASHED` 而非
    `AGENT_S2_LLM_FAILED`；旧 8 次次数路径同样中招且零测试覆盖（全测试文件无引用）。改专用异常
    `_S2BudgetExhausted` 上抛 + `_execute` 捕获落正确错误码。
  - **验证**：新增 9 用例（runner 4 + servitize OwnedByRun 5）全过；8 模块 CI 口径隔离回归 212 用例全过
    （runner 33 / servitize 24 / contracts 36 / llm_retry 15 / loop_retrain 52 / extras 10 / center_api 32 /
    wizard 10）；前端 `TERMINAL_EXPLAIN` 补 `AGENT_S2_LLM_FAILED`（手册错误码表「原文照录」对齐），
    tsc 零错。脚本 `temp_test/regress_servitize_bound.py`。
  - **文档**：技术方案 §12.1 追加「绑定归属」与「S2 总预算」两注；手册 §5.1「启动并服务化」行改写 +
    §3.8 补 `AGENT_S2_LLM_FAILED` 行 + docx 重导（4 锚点 HIT）；帮助中心 oneclick-deploy FAQ 两行（S2 预算
    护栏 + 服务化绑定归属）；本台账。
  - **部署 / 推送**：见下一条回执。
- **2026-12-31 前条部署 / 推送回执**：
  - **构建**：从 `17ed9f29`（git archive → WSL 原生 fs + wheelhouse 补齐）逐服务串行重建 backend/worker/
    scheduler/migrate 四镜像，BUILD_OK；完整性核对——四镜像 runner/servitize/contracts/llm_client 关键文件
    哈希 == 提交内容（无 DIFF），`/app/app` 374 个 .py 清单摘要 == git 基线、逐文件字节和一致（BAD=0；首版
    核对因源目录已提前清理而基线为空误报 INCOMPLETE，换 git 导出基线后重验通过）。
  - **上线**：栈空闲预检通过（进行中 agent_runs=0、近 3 分钟 llm egress=0、celery 队列=0）→ `up -d backend
    worker scheduler`，backend healthy；三容器 12 项哈希 SAME（VERIFY_BAD=0）；worker 容器内冒烟 SMOKE_OK +
    `deployment_owned_by_run` 可导入；5173 /api/health 200；backend/worker 日志零 traceback。
  - **推送**：`git push origin main` = e6c6e134..17ed9f29（含本批 `17ed9f29`；此前的 6796de8b/87794ff4/
    4fc8cef6/fd99f9d1 由并行会话随其 e6c6e134 推送一并带上远端），origin/main=17ed9f29。推送触发的 CI 未
    查看（gh 的 7897 代理不可用），按「推送后不等 CI」惯例不等待，结果以远端为准。
  - **磁盘**：两轮构建后 WSL 盘 93%（剩 5.7G）——增长为 Docker 层（Images 27→31GB，含并行会话构建产物）；
    构建临时目录已清。下次构建前建议先 `docker image prune` 清真悬挂（reclaimable 8.1GB 多为现存镜像底层
    快照，实际可回收量以实测为准）。
