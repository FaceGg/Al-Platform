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
