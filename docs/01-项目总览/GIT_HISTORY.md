# Git 提交史台账

> **性质**：仓库全部 **1688 次提交**的统计与逐条清单。配套导航见 [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md)（工作轨道汇总）。
> **归档说明**：本文件为仓库根 `GIT_HISTORY.md`（由生成会话维护）的 docs 归集副本，与原件同步刷新（本轮 2026-12-17，HEAD = `78e815f2`，含 Week 17–20 裁定入账）；后续以仓库根原件更新为准。
> **生成口径**：全部数字由 `git log` / `git rev-list` / `git tag` 实测得出，生成时 HEAD = `78e815f2`（2026-12-17），`main` 与 `origin/main` **同步**（12-14 积压 2 个提交与 12-15~17 全部 33 个新提交均已推送）。
> **生成日期**：2026-12-14（首轮 1654 / 二轮 1655）；2026-12-17 三轮全量重算至 1688。
> **复现命令**：`git log --format="%h%x1f%ad%x1f%s" --date=format:'%Y-%m-%d'`（§8 清单）、`git log --numstat`（§5 改动量）、`git log --format=%s | grep -icE`（§4/§7 计数）。

---

## 1. 总览

| 维度 | 实测值 |
|---|---|
| 提交总数（`HEAD`） | **1688** |
| 全部 refs 合计 | 1693（含 `release/r19`、`release/r20` 等分支上的 5 个提交） |
| 时间跨度 | 2026-06-18 → 2026-12-17（183 天） |
| 有提交的自然日 | **135** 天 |
| 累计改动 | **+778,135 / −343,693** 行 |
| 触及过的文件 | **1923** 个 |
| 平均单次提交 | +461.0 / −203.6 行 |
| 提交作者 | 2 人（ML Platform Developer 1652、jingms 36） |
| 标签 | 9 个（7 个发布标 r14/r15/r17/r18/r19/r20/r21 + 1 个归档标 + 1 个基线锚点） |
| 当前分支状态 | `main` 与 `origin/main` 同步（工作树另有未提交的整理文档与手册 docx，见 PROJECT_OVERVIEW §4.4） |

---

## 2. 时间维度

### 2.1 月度节奏

| 月份 | 提交数 | 占比 | 阶段特征 |
|---|---:|---:|---|
| 2026-06 | 29 | 1.7% | 项目起步：v0.2~v0.6 六大模块骨架、算子协议、DAG 条件分支 |
| 2026-07 | 167 | 9.9% | Week 1–6：基线治理、工作流可靠性、训练闭环、生产存储、实验管理 |
| 2026-08 | 192 | 11.4% | Week 7–12：调度与权限、模型注册与推理服务化、MLOps 核心版验收 |
| 2026-09 | 210 | 12.4% | 通用化改造 + Week 13–17 立项；标注员门户正式上线；首条发布线建立（r14） |
| 2026-10 | 378 | 22.4% | **AutoML Agent 智能体 P1–P6 冲刺**；前端 v2 改版；r15/r17 |
| 2026-11 | 540 | 32.0% | **峰值月**：补齐路线三批 + 四波修复；知识图谱五阶段；无监督一/二/三期；r18/r19 |
| 2026-12 | 172 | 10.2% | 质量治理语义升级、通知体系、API 市场收口；r20；**技能管理四期、帮助中心体系、docs 产品文档树；r21** |

**节奏特征**：2026-10 起进入「月均 300+」的高频迭代，11 月 540 次为历史峰值；12 月 172 次（前 17 天中 14 天有提交）。全部 183 天里有 **135 天有提交**，平均每活跃日 **12.5 次**。

### 2.2 月 × 类型矩阵

| 月份 | 总计 | fix | feat | docs | test | ci | 其他 |
|---|---:|---:|---:|---:|---:|---:|---|
| 2026-06 | 29 | 14 | 13 | 1 | — | — | 1 |
| 2026-07 | 167 | 38 | 59 | 31 | 10 | 8 | 21 |
| 2026-08 | 192 | 66 | 28 | 52 | 12 | 7 | 27 |
| 2026-09 | 210 | 59 | 17 | 61 | 14 | 9 | 50 |
| 2026-10 | 378 | 120 | 121 | 73 | 21 | 5 | 38 |
| 2026-11 | 540 | 190 | 145 | 121 | 25 | 1 | 58 |
| 2026-12 | 172 | 72 | 38 | 47 | 5 | — | 10 |

> 「其他」= 无 conventional 前缀的提交（早期 v0.x 版本式描述、`Revert`、以及大量 `docs(plan)` 之外的自由格式）。

### 2.3 工作节奏

| 星期 | 提交数 | | 星期 | 提交数 |
|---|---:|---|---|---:|
| 周一 | 273 | | 周五 | **305** |
| 周二 | 286 | | 周六 | 195 |
| 周三 | 216 | | 周日 | 132 |
| 周四 | 281 | | | |

**单日提交 Top 10**：

| 日期 | 次数 | 背景 |
|---|---:|---|
| 2026-10-23 | 41 | AutoML Agent 专项全景 + 前端 v2 壳层上线 |
| 2026-09-11 | 40 | Task 5~11 批量收口 + 远程 CI 连环修复 |
| 2026-08-17 | 40 | Week 9–12 验收与安全门禁攻坚 |
| 2026-10-20 | 39 | r17 发布 + 模板体系重构 |
| 2026-11-06 | 39 | 多采样 A/B、标签列定义统一、算法平台数据实时化 |
| 2026-10-19 | 34 | 闭环算子 / 大屏事件驱动修复 |
| 2026-11-04 | 33 | 死代码清理批次与 CI 收敛 |
| 2026-10-14 | 32 | API 市场上线 + 调用示例真实化 + 知识库多格式入库 |
| 2026-11-13 | 31 | 无监督多轮审计 + 机群三期收官 |
| 2026-11-19 | 31 | 知识图谱重构 + r19 发布 |

---

## 3. 类型维度

| 类型 | 次数 | 占比 | 说明 |
|---|---:|---:|---|
| `fix` | 551 | 32.6% | 缺陷修复第一大类 |
| `feat` | 421 | 24.9% | 功能落地第二大类 |
| `docs` | 386 | 22.9% | **含大量 `docs(plan)` 台账追加**——文档量级接近代码量的 1/5 |
| （无前缀） | 136 | 8.1% | 早期版本式描述、自由格式 |
| `test` | 87 | 5.2% | 测试与用例补充 |
| `ci` | 30 | 1.8% | CI 门禁与工作流 |
| `chore` | 24 | 1.4% | 杂项 |
| `style` | 19 | 1.1% | 样式与排版 |
| `perf` | 16 | 0.9% | 性能 |
| `refactor` | 12 | 0.7% | 重构 |
| `build` | 4 | 0.2% | 构建 |
| `Revert` | 2 | 0.1% | 回滚 |

**结构性观察**：`fix` 在 2026-08（66/192 = 34%）、2026-11（190/540 = 35%）、2026-12（72/172 = 42%）三个月占比显著升高，说明这三段是「真机实测 → 缺陷暴露 → 集中收敛」的循环；而 2026-09（`docs` 61 / `feat` 17）是典型的**规划与合同先行期**（通用化改造 + Week 13–17 立项）。

---

## 4. scope 维度（提交影响面标注）

1688 次提交中，**1247 次**使用 `type(scope):` 形式标注影响面，441 次未标。TOP 20：

| scope | 次数 | 指向的工作面 |
|---|---:|---|
| （无 scope） | 441 | 早期版本式提交与自由格式 |
| `plan` | 104 | **台账追加**（`docs(plan)` 为主） |
| `agent` | 99 | **智能体中心**（向导、配方、经验、S3 验收、技能管理另计 `agent-skills`） |
| `ui` | 64 | 前端界面 |
| `frontend` | 54 | 前端工程面 |
| `llm` | 49 | **LLM 网关与多供应商接入** |
| `ci` | 45 | CI 与发布门禁 |
| `development_plan` | 45 | 台账结构与快照 |
| `automl` | 42 | **AutoML 引擎与实验** |
| `annotation` | 41 | **标注全流程** |
| `security` | 40 | **安全治理**（授权、豁免合同、扫描） |
| `chat` | 29 | AI 对话与白名单工具 |
| `acceptance` | 29 | 验收证据 |
| `loop` | 22 | 闭环自动化 |
| `kg` | 22 | **知识图谱** |
| `packaging` | 22 | 离线安装包 |
| `e2e` | 21 | 浏览器端到端 |
| `knowledge` | 20 | 知识中心 |
| `backend` | 19 | 后端工程面 |
| `ledger` | 14 | 迁移 / 账目 |

> scope 合计与 `type` 合计不等——两者是**正交的两套标注**：一部分提交只有类型（`fix:`）没有 scope，一部分有 scope 但前缀归入 `(无 scope)`。

---

## 5. 目录改动热点

> 本节于 2026-12-17 以 HEAD `78e815f2` 按路径整表重算（`git log --numstat` 行数 / `git log --name-only` 文件数 / `git log --oneline` 次数，均含全部历史）。

### 5.1 顶层区域（累计行数）

| 区域 | 新增 | 删除 | 触及文件 | 提交触及次数 |
|---|---:|---:|---:|---:|
| `ml-platform/` | 662,530 | 274,355 | 1669 | 1314 |
| `docs/`（历史归档 + 2026-12-15 起的产品文档树） | 51,516 | 22,603 | 164 | 111 |
| `design-showcase/` | 14,985 | 14,985 | 13 | 3 |
| `DEVELOPMENT_PLAN.md` | 14,181 | 12,281 | 1 | **875** |
| `DEVELOPMENT_PLAN.history-2026-08-23.md` | 7,875 | 5,250 | 1 | 5 |
| `DEVELOPMENT_PLAN.history-2026-09-24.md` | 5,750 | 3,834 | 1 | 5 |
| `DEVELOPMENT_PLAN.history-2026-09-03.md` | 2,652 | 1,768 | 1 | 4 |
| `DEVELOPMENT_PLAN_ARCHIVE.md` | 3,254 | 7 | 1 | 2 |
| `.github/` | 2,160 | 824 | 8 | 97 |
| `packaging/` | 2,058 | 808 | 12 | 46 |
| `README.md` | 363 | 199 | 1 | 16 |
| `docker-compose.yml` | 633 | 79 | 1 | 52 |

### 5.2 `ml-platform/` 二级热点

| 目录 | 新增 | 删除 | 触及文件 | 提交触及次数 |
|---|---:|---:|---:|---:|
| `backend/` | 426,220 | 170,250 | 835 | 838 |
| `frontend/` | 173,225 | 81,076 | 498 | 653 |
| `annotator/` | 25,490 | 12,268 | 185 | 34 |
| `docs/` | 33,652 | 9,784 | 131 | 238 |
| `scripts/` | 1,143 | 224 | 11 | 11 |

**两个数字值得注意**：

1. **`DEVELOPMENT_PLAN.md` 被 875 次提交触碰**，累计改动 26,462 行 —— 台账是全仓库被维护最频繁的单个文件，与代码同步提交已成制度。
2. **后端 : 前端 = 596,470 : 254,301 行（增删合计）≈ 2.3 : 1**，与「前端 v2 改版集中在 2026-10 之后、后端持续承载引擎与合同」的结构吻合。

---

## 6. 发布标签谱系

| 标签 | 指向提交 | 提交日期 | 含义 |
|---|---|---|---|
| `20261013-r14` | `f4d67776` | 2026-10-13 | **发布线起点**（安装包 + sha256 资产） |
| `20261014-r15` | `56f55902` | 2026-10-15 | r15 |
| `20261020-r17` | `c4b261a2` | 2026-10-20 | r17（**无 r16 标签**，编号跳过） |
| `20261111-r18` | `dd466deb` | 2026-11-11 | r18（纳入 r17 后智能体全链与治理安全批次） |
| `20261119-r19` | `140059c8` | 2026-11-24 | r19（知识图谱五阶段批次；2026-11-24 重打，tag 移指构建 HEAD） |
| `baseline-pre-major-2026-11` | `140059c8` | 2026-11-24 | **语义基线锚点**（= 重打前原 r19 内容锚点，固化 2026-11-19 基线） |
| `20261208-r20` | `199fa914` | 2026-12-10 | r20（补齐路线第一批与七波修复、标注门户大任务性能、弱监督聚类增强） |
| `20261216-r21` | `2d39f1cc` | 2026-12-16 | **最新发布**（高频端点市场计数移出推理路径+内存聚合 5s 回刷终修连接池争抢；model-inference e2e 对齐；双资产同提交绑定） |
| `archive/opt-20261103-chat-config-modal` | `1bfe0110` | 2026-11-05 | 归档标记：对话设置入口收拢 |

> r16 编号被跳过；r19 因重打产生「同名资产原位替换」（GitHub Release 同名 tag 移指新 HEAD），所以 `20261119-r19` 与 `baseline-pre-major-2026-11` 指向同一 SHA——这是**有意为之的基线固化**，不是错误。

---

## 7. 工作轨道 ↔ 提交谱系

按提交主题关键字客观定位各轨道的**首次落地**与**最近一次**（计数命令 `git log --format=%s | grep -icE`，2026-12-17 以 HEAD `78e815f2` 全表统一重算；首次/最近端点同样由该命令实测）：

| 工作轨道 | 匹配关键字 | 命中 | 首次落地 | 最近一次 |
|---|---|---:|---|---|
| AutoML 智能体 | `智能体\|automl\|agent\|配方\|经验` | 282 | `5d496f02` 2026-07-17 · `feat: track automl trials in mlflow` | `3987d804` 2026-12-16 · 帮助中心章节目录按板块折叠分组 + AGENTS.md 增帮助同步纪律 |
| 无监督 / 异常检测 | `无监督\|异常检测\|聚类\|umap\|hdbscan\|anomaly\|漂移\|drift` | 78 | `15ec1ab3` 2026-10-11 · warm-inference 阈值与 core-read 对齐 | `5c9d2fd1` 2026-12-15 · 技能运行时接入审核轮更正（含「零漂移」字样命中） |
| 知识图谱 / 知识中心 | `知识图谱\|知识中心\|\bkg\b\|图谱\|抽取` | 71 | `02f43be7` 2026-10-06 · AI对话RAG绑定 + Chat API发布 + 知识库自动图谱 | `140059c8` 2026-11-24 · 刷新摘要用例根修 |
| 补齐路线 / 质量体系 | `补齐\|审批\|盲测\|发布门禁\|qms\|预警\|spc\|8d\|ncr\|质量` | 107 | `8c8de7ac` 2026-06-23 · v0.2 七大模块后端模型与前端页面 | `a92b6f1f` 2026-12-15 · 质量管理使用手册补 §12 增补 |
| 标注门户 | `标注\|门户\|annotat\|label\|批次` | 189 | `956d4f65` 2026-06-23 · v0.3 Dashboard增强 + 标注工具 | `de6579da` 2026-12-16 · r21 发布前置批次（README r21 化+迁移头 124） |
| 推理 / 部署 / API 市场 | `推理\|inference\|api市场\|market\|部署\|deploy` | 139 | `1dea9f12` 2026-06-24 · v0.6 DAG条件分支+Docker部署 | `78e815f2` 2026-12-17 · vite 代理 key 尾斜杠（/api-marketplace 整页 404 修复） |
| 发布与安装包 | `发布\|打包\|安装包\|release\|离线` | 69 | `3f0d6958` 2026-07-27 · release operations UI | `c017873c` 2026-12-17 · r21 台账回填终验六绿与 Release 发布链接 |
| CI 与安全治理 | `ci\|security\|安全\|gitleaks\|audit\|豁免` | 285 | `cebff506` 2026-07-15 · preserve backend test tracebacks | `7671409d` 2026-12-16 · 台账补记技能仓库二批推送与 CI 双绿结论 |
| 闭环自动化与编排重训 | `闭环自动化\|编排\|orchestrat\|换模\|重训\|大屏\|retrain` | 95 | `8c8de7ac` 2026-06-23 · v0.2 AI模型训练编排平台七大模块 | `d317847b` 2026-12-14 · 已安装技能管理面（「依赖编排」字样命中） |
| AI 对话与 LLM 网关 | `对话\|chat\|llm\|大模型` | 133 | `02f43be7` 2026-10-06 · AI对话RAG绑定 + Chat API发布 + 知识库自动图谱 | `e99a06e2` 2026-12-15 · 技能复审修复（对话并集/直达持久化等） |
| 工业域落地（拧紧/点焊） | `拧紧\|点焊\|tightening\|weld` | 66 | `49823bae` 2026-07-30 · add spot weld quality design | `e87acf6f` 2026-12-03 · 自动标注向导特征工程标注（点焊质量配置区实测） |

> 关键字是粗粒度筛选（存在交叉命中），仅用于定位谱系端点，**不作为工作量统计口径**。

---

## 8. 完整提交清单（1688 条，按月分组）

> 字段：序号 · 日期 · 短 SHA · 类型 · 主题原文。倒序（最新在前）。
> 可用 `git show <SHA>` 复核任意一条；SHA 为短哈希，唯一性在当前仓库内成立。

### 2026-06（29 次 · 2026-06-18 ~ 2026-06-24）

| # | 日期 | SHA | 类型 | 主题 |
|---:|---|---|---|---|
| 1 | 2026-06-24 | `1dea9f12` | feat | feat: v0.6 - DAG条件分支+控制流算子+Docker部署 |
| 2 | 2026-06-24 | `b4b194a6` | feat | feat: v0.5 - 7大技术路线全面补齐 |
| 3 | 2026-06-24 | `a8c934b9` | feat | feat: v0.4 - 国际化完善 + 4个流程模板 + 集成测试增强 |
| 4 | 2026-06-23 | `956d4f65` | feat | feat: v0.3 - Dashboard增强 + 标注工具 + 编排协同 + API客户端 |
| 5 | 2026-06-23 | `8c8de7ac` | feat | feat: AI模型训练编排平台 v0.2 - 新增7大模块后端模型与前端页面 |
| 6 | 2026-06-22 | `1147463c` | feat | feat: run/stop toggle + fix progress calculation |
| 7 | 2026-06-22 | `cadef58e` | fix | fix: WebSocket race condition - add thread start delay |
| 8 | 2026-06-22 | `4b515192` | fix | fix: Chinese encoding + node status re-render |
| 9 | 2026-06-22 | `bc91f1de` | fix | fix: run feedback + editable names |
| 10 | 2026-06-22 | `6cb17020` | fix | fix: run button - 3-part fix for full execution pipeline |
| 11 | 2026-06-22 | `f5340e2c` | fix | fix: run button - WebSocket broadcast from background thread |
| 12 | 2026-06-22 | `73cac7b1` | fix | fix: workflows_direct edge save - UUID type mismatch |
| 13 | 2026-06-22 | `2102fb6a` | fix | fix: rewrite WorkspacePage - save direct endpoint, auto-save before run, screenToFlowPosition |
| 14 | 2026-06-22 | `bb9974e4` | fix | fix: save uses direct workflow endpoint + auto-save before run |
| 15 | 2026-06-22 | `2b4288ae` | feat | feat: 5 UX improvements for workflow canvas |
| 16 | 2026-06-22 | `0acda128` | fix | fix: workflow run 500 error - session lifecycle conflict |
| 17 | 2026-06-22 | `757b89ad` | feat | feat: CSV operator local file browser + source mutual exclusion |
| 18 | 2026-06-22 | `d2cc1749` | feat | feat: Complete 6 capability modules + bug fixes |
| 19 | 2026-06-22 | `30a315b4` | fix | fix: profile menu shows role, dashboard template link restored |
| 20 | 2026-06-22 | `8bd9fdde` | fix | fix: project creation error handling, template wizard API data fallback - ProjectListPage: added try/catch with error message for create - TemplateWizardPage: uses API data with inline fallback instead of hardcoded templates |
| 21 | 2026-06-22 | `fc8a35bf` | fix | fix: templates API, project creation feedback, remove broken profile menu |
| 22 | 2026-06-21 | `efa93bf6` | fix | fix: add direct workflow API endpoints, fix frontend API URLs |
| 23 | 2026-06-21 | `07d81b18` | fix | fix: switch auth to pbkdf2_sha256, add seed users (admin/engineer) |
| 24 | 2026-06-21 | `3db07969` | feat | feat: React frontend with drag-and-drop workflow editor |
| 25 | 2026-06-18 | `11eb7db5` | feat | feat: API routes, operators (IO/ML/evaluation), WebSocket, auth system, DAG executor |
| 26 | 2026-06-18 | `56dade05` | feat | feat: pydantic schemas, operator system (BaseOperator+Registry), and DAG executor with cycle detection and validation |
| 27 | 2026-06-18 | `9c2c7264` | feat | feat: add database models for users, projects, workflows, runs, artifacts |
| 28 | 2026-06-18 | `53f1793d` | — | Task A1: FastAPI project skeleton |
| 29 | 2026-06-18 | `762ee72a` | docs | docs: initial design spec and implementation plan |

### 2026-07（167 次 · 2026-07-14 ~ 2026-07-31）

| # | 日期 | SHA | 类型 | 主题 |
|---:|---|---|---|---|
| 30 | 2026-07-31 | `81edd9ee` | — | Merge pull request #15 from FaceGg/codex/spot-weld-report-reproduction |
| 31 | 2026-07-31 | `3b59b61e` | feat | feat(spot-weld): complete report reproduction |
| 32 | 2026-07-30 | `60f0da4a` | — | Merge PR #14: fix local AutoML execution |
| 33 | 2026-07-30 | `6ad8f630` | fix | fix: restore local AutoML execution |
| 34 | 2026-07-30 | `ecf85cf0` | — | Merge pull request #13 from FaceGg/codex/spot-weld-quality |
| 35 | 2026-07-30 | `505d27ee` | docs | docs: record blocked remote quality checks |
| 36 | 2026-07-30 | `455c1ea7` | — | Merge pull request #12 from FaceGg/codex/spot-weld-quality |
| 37 | 2026-07-30 | `a39ff342` | fix | fix(quality): restore local annotation flow |
| 38 | 2026-07-30 | `2a88c270` | — | Merge pull request #11 from FaceGg/codex/spot-weld-quality |
| 39 | 2026-07-30 | `7af699d8` | fix | fix(nav): group annotation under data |
| 40 | 2026-07-30 | `093b74c4` | — | Merge pull request #10 from FaceGg/codex/spot-weld-quality |
| 41 | 2026-07-30 | `21ca4108` | — | merge: sync main before quality delivery |
| 42 | 2026-07-30 | `d59b2012` | docs | docs: clean branding design whitespace |
| 43 | 2026-07-30 | `ec0e8437` | feat | feat: complete spot weld quality workflow |
| 44 | 2026-07-30 | `9f43ecbd` | — | Merge pull request #9 from FaceGg/codex/publish-deletion-controls |
| 45 | 2026-07-30 | `b90b1c90` | fix | fix(training): protect active deletion |
| 46 | 2026-07-30 | `c1d50e43` | feat | feat: add deletion controls and CI fixes |
| 47 | 2026-07-30 | `799ef915` | docs | docs: add spot weld quality design |
| 48 | 2026-07-30 | `98d9db02` | feat | feat: complete spot weld annotation workspace |
| 49 | 2026-07-30 | `536afdaa` | feat | feat: add spot weld quality models |
| 50 | 2026-07-30 | `3adf13c4` | feat | feat: add data annotation navigation |
| 51 | 2026-07-30 | `49823bae` | docs | docs: add spot weld quality design |
| 52 | 2026-07-30 | `53287627` | docs | docs: define 智擎 rename scope |
| 53 | 2026-07-29 | `437ddfb4` | docs | docs(week12): record backup provenance gate |
| 54 | 2026-07-29 | `3104c7ff` | — | wip(week12): checkpoint acceptance tooling |
| 55 | 2026-07-29 | `890b44c7` | fix | fix: finalize notification governance |
| 56 | 2026-07-28 | `51d9a555` | — | wip(notifications): checkpoint task 10 |
| 57 | 2026-07-28 | `42f52ef2` | fix | fix(notifications): authorize in-app recipients at insert |
| 58 | 2026-07-28 | `6b8d8cc5` | feat | feat(notifications): expose project notification APIs |
| 59 | 2026-07-28 | `d583c0ce` | fix | fix(notifications): serialize outbox reconciliation |
| 60 | 2026-07-28 | `3d63c9e8` | feat | feat: add Week 10 security notification core |
| 61 | 2026-07-27 | `6b8b4e74` | test | test: verify production inference lifecycle |
| 62 | 2026-07-27 | `3f0d6958` | feat | feat(model-registry): add release operations UI |
| 63 | 2026-07-26 | `1f4952b8` | fix | fix: isolate rollout runtime recovery |
| 64 | 2026-07-26 | `e016a15a` | fix | fix: honor telemetry retention settings |
| 65 | 2026-07-26 | `ba655098` | feat | feat: orchestrate inference rollouts |
| 66 | 2026-07-26 | `9a07a91a` | docs | docs: record week 9 task 7 |
| 67 | 2026-07-26 | `1c04d4ff` | fix | fix: harden production inference controls |
| 68 | 2026-07-26 | `27fc485a` | feat | feat: expose production inference APIs |
| 69 | 2026-07-25 | `66d36bb2` | docs | docs: close week 9 rollout task |
| 70 | 2026-07-25 | `c825d7ed` | fix | fix(inference): commit rollback before alias drain |
| 71 | 2026-07-25 | `f7a6eb9e` | fix | fix(inference): harden rollout recovery |
| 72 | 2026-07-25 | `b4adaa75` | fix | fix: replace legacy rollout runtime safely |
| 73 | 2026-07-25 | `7c676c93` | fix | fix: reconcile rollout runtime aliases |
| 74 | 2026-07-25 | `4c7d907b` | fix | fix: preserve active rollout runtime sessions |
| 75 | 2026-07-25 | `f974799c` | feat | feat: add revision rollout and routing |
| 76 | 2026-07-25 | `ff545006` | docs | docs: close week 9 telemetry task |
| 77 | 2026-07-25 | `d13f8237` | feat | feat: complete workflow operator reliability |
| 78 | 2026-07-23 | `38b02e9e` | fix | fix: preserve visualization chart results |
| 79 | 2026-07-23 | `d3f4b6fb` | feat | feat: open visualization node results |
| 80 | 2026-07-23 | `1edca1ad` | fix | fix: preserve ReactFlow handle connections |
| 81 | 2026-07-23 | `3e22a3d5` | feat | feat: show workflow port previews and errors |
| 82 | 2026-07-23 | `9c34f644` | fix | fix: preserve operator result validation |
| 83 | 2026-07-23 | `559158be` | fix | fix: execute all evaluation operators |
| 84 | 2026-07-23 | `d48f29ba` | test | test: cover raw operator outputs |
| 85 | 2026-07-23 | `dbbdd0bb` | feat | feat: expose raw processing outputs |
| 86 | 2026-07-23 | `3b96b15f` | fix | fix: dedupe hydrated workflow ports |
| 87 | 2026-07-23 | `c82e341b` | fix | fix: enforce single workflow port connections |
| 88 | 2026-07-23 | `f2ed684c` | docs | docs: add workflow fixes implementation plan |
| 89 | 2026-07-23 | `91f61b94` | docs | docs: specify workflow port fixes |
| 90 | 2026-07-23 | `e3a6d957` | — | Merge branch 'codex/rounded-ui-refresh' |
| 91 | 2026-07-23 | `105fbd59` | — | 1 |
| 92 | 2026-07-23 | `6665d2b6` | fix | fix: harden model card provenance export |
| 93 | 2026-07-23 | `b4357a9b` | feat | feat: complete platform stability fixes |
| 94 | 2026-07-23 | `ba75cc68` | feat | feat(ui): refresh rounded industrial console |
| 95 | 2026-07-21 | `507aa11e` | fix | fix: harden telemetry and model card races |
| 96 | 2026-07-21 | `f039fe75` | feat | feat: add inference telemetry and model cards |
| 97 | 2026-07-21 | `66231ac3` | docs | docs: close week 9 inference access task |
| 98 | 2026-07-21 | `40b6df2a` | feat | feat: secure production inference access |
| 99 | 2026-07-21 | `9ea16060` | docs | docs: close week 9 domain event task |
| 100 | 2026-07-21 | `6d73890f` | fix | fix: reject nonfinite inference event values |
| 101 | 2026-07-21 | `d78ff7d9` | fix | fix: validate inference event payload values |
| 102 | 2026-07-21 | `a97194b2` | fix | fix: serialize frozen inference events |
| 103 | 2026-07-21 | `e5e41f13` | fix | fix: deep freeze inference event payload |
| 104 | 2026-07-21 | `a196fb7a` | fix | fix: harden immutable inference events |
| 105 | 2026-07-21 | `64450c81` | feat | feat: define safe inference domain events |
| 106 | 2026-07-21 | `da63a575` | docs | docs: record week 9 persistence |
| 107 | 2026-07-21 | `6f4b57ed` | fix | fix: require explicit inference log status |
| 108 | 2026-07-21 | `c9229803` | fix | fix: complete model card persistence defaults |
| 109 | 2026-07-21 | `d60dc192` | feat | feat: add production inference persistence |
| 110 | 2026-07-21 | `03a0fb4c` | docs | docs: record week 9 contract boundary |
| 111 | 2026-07-21 | `63b7e3c6` | test | test: close week 9 redaction contracts |
| 112 | 2026-07-21 | `c38f90bf` | test | test: strengthen week 9 inference contracts |
| 113 | 2026-07-21 | `287cc7d0` | test | test: align production inference key contract |
| 114 | 2026-07-21 | `6dab90ab` | test | test: freeze week 9 inference contracts |
| 115 | 2026-07-20 | `f5642a34` | docs | docs: plan weeks 9-12 implementation |
| 116 | 2026-07-20 | `03c4a094` | docs | docs: design weeks 9-12 delivery |
| 117 | 2026-07-20 | `e808ca26` | fix | fix: refine workflow execution interactions |
| 118 | 2026-07-20 | `bfa5b690` | — | Merge pull request #5 from FaceGg/codex/week-4-industrial-delivery |
| 119 | 2026-07-20 | `772fac50` | feat | feat: sync local platform updates |
| 120 | 2026-07-20 | `47aa1a05` | — | Merge pull request #4 from FaceGg/codex/sync-delivery-docs |
| 121 | 2026-07-20 | `e6648e87` | docs | docs: sync delivery status through week 8 |
| 122 | 2026-07-20 | `ba3ca98f` | — | Merge pull request #3 from FaceGg/codex/week-6-experiment-training |
| 123 | 2026-07-20 | `2e1168c7` | test | test: cover configured inference readiness |
| 124 | 2026-07-20 | `5d6a1ae2` | fix | fix: complete production CI environment contract |
| 125 | 2026-07-20 | `3c808f67` | — | Merge pull request #2 from FaceGg/codex/week-4-industrial-delivery |
| 126 | 2026-07-20 | `c004b4f1` | feat | feat: complete week 8 model inference |
| 127 | 2026-07-19 | `e4bb95fa` | test | test: cover model inference browser flow |
| 128 | 2026-07-19 | `88b8a9f9` | feat | feat: operate registered models and inference |
| 129 | 2026-07-19 | `41296c8e` | ci | ci: deploy ONNX inference runtime |
| 130 | 2026-07-19 | `569692ad` | feat | feat: expose audited model registry APIs |
| 131 | 2026-07-19 | `6ce18161` | feat | feat: operate ONNX inference deployments |
| 132 | 2026-07-19 | `c6ac9873` | feat | feat: add authenticated ONNX inference runtime |
| 133 | 2026-07-19 | `24d9bff2` | feat | feat: register immutable ONNX model versions |
| 134 | 2026-07-19 | `7f06fcbd` | feat | feat: add model registry persistence |
| 135 | 2026-07-19 | `349df67e` | feat | feat: add safe ONNX model conversion |
| 136 | 2026-07-19 | `72c3cefa` | docs | docs: plan week 8 model inference |
| 137 | 2026-07-19 | `8a1b75e3` | docs | docs: design week 8 model inference |
| 138 | 2026-07-19 | `70554008` | docs | docs: close week 7 delivery |
| 139 | 2026-07-19 | `ec118e0c` | fix | fix: stabilize week 7 CI gates |
| 140 | 2026-07-19 | `b0a46972` | feat | feat: complete week 7 roles and audit |
| 141 | 2026-07-19 | `e3dfefbd` | feat | feat: complete project write audit coverage |
| 142 | 2026-07-19 | `bb2c59fc` | feat | feat: enforce project roles on data training and schedules |
| 143 | 2026-07-18 | `394e765f` | feat | feat: enforce project roles on workflows and runs |
| 144 | 2026-07-18 | `959c7dd6` | feat | feat: expose project membership and audit APIs |
| 145 | 2026-07-18 | `03c35c62` | feat | feat: enforce audited project transactions |
| 146 | 2026-07-18 | `ad5ca0f4` | feat | feat: centralize project role permissions |
| 147 | 2026-07-18 | `ad33d04b` | feat | feat: persist project members and audit events |
| 148 | 2026-07-18 | `079b0271` | feat | feat: add audit request correlation and redaction |
| 149 | 2026-07-18 | `6382a1d8` | docs | docs: plan week 7 project roles and audit |
| 150 | 2026-07-18 | `cc260bbc` | docs | docs: design week 7 project roles and audit |
| 151 | 2026-07-18 | `8caecdd1` | feat | feat: complete week 7 pipeline scheduling |
| 152 | 2026-07-18 | `8962acf3` | ci | ci: deploy pipeline scheduler with Celery Beat |
| 153 | 2026-07-18 | `9747c3b3` | feat | feat: expose project pipeline schedule API |
| 154 | 2026-07-18 | `deacf7c7` | feat | feat: run pipeline schedules with Celery Beat |
| 155 | 2026-07-18 | `dbb15dd6` | feat | feat: add pipeline scheduler policies |
| 156 | 2026-07-18 | `1a6394fd` | feat | feat: persist pipeline schedules and occurrences |
| 157 | 2026-07-18 | `12064f7d` | feat | feat: add pipeline schedule calendar |
| 158 | 2026-07-18 | `8b30e613` | docs | docs: plan week 7 pipeline scheduler |
| 159 | 2026-07-18 | `60c5589b` | docs | docs: design week 7 pipeline scheduling |
| 160 | 2026-07-18 | `cd4a009d` | docs | docs: close week 6 acceptance |
| 161 | 2026-07-18 | `0fb1c7eb` | test | test: register upload path coverage |
| 162 | 2026-07-18 | `a8b83c81` | fix | fix: align container upload paths |
| 163 | 2026-07-18 | `2f532772` | test | test: isolate legacy production readiness |
| 164 | 2026-07-18 | `7b7c7853` | ci | ci: sync production runtime settings |
| 165 | 2026-07-18 | `18f8db1d` | ci | ci: fix week 6 production acceptance |
| 166 | 2026-07-18 | `a8d3653f` | docs | docs: record week 6 acceptance status |
| 167 | 2026-07-18 | `e596d7ef` | docs | docs: complete week 6 experiment tracking |
| 168 | 2026-07-18 | `b8c8e557` | ci | ci: verify week 6 experiment services |
| 169 | 2026-07-17 | `24aa5cb7` | feat | feat: add experiment and training operations ui |
| 170 | 2026-07-17 | `c0d770bf` | feat | feat: add experiment tracking frontend api |
| 171 | 2026-07-17 | `8d5e4674` | feat | feat: add isolated tensorboard gateway |
| 172 | 2026-07-17 | `5d496f02` | feat | feat: track automl trials in mlflow |
| 173 | 2026-07-17 | `d9f5db34` | feat | feat: add training checkpoint recovery |
| 174 | 2026-07-17 | `74bb9319` | feat | feat: execute training through celery |
| 175 | 2026-07-17 | `8fd14bec` | feat | feat: add resumable incremental trainer |
| 176 | 2026-07-17 | `83e59375` | feat | feat: add project experiment api |
| 177 | 2026-07-17 | `3870c42f` | feat | feat: add mlflow experiment tracking adapter |
| 178 | 2026-07-17 | `d9339c7a` | feat | feat: add experiment and training tracking schema |
| 179 | 2026-07-17 | `c0f43278` | feat | feat: add experiment tracking configuration |
| 180 | 2026-07-17 | `7afd7356` | chore | chore: ignore development worktrees |
| 181 | 2026-07-17 | `04ccc220` | docs | docs: plan week 6 experiment tracking implementation |
| 182 | 2026-07-17 | `5d3010fe` | docs | docs: define week 6 experiment tracking design |
| 183 | 2026-07-17 | `f53ea203` | docs | docs: close week 5 acceptance |
| 184 | 2026-07-17 | `0d08b68f` | — | preserve timestamps during database transfer |
| 185 | 2026-07-17 | `bc34e07c` | fix | fix production worker startup gate |
| 186 | 2026-07-17 | `daf70375` | fix | fix celery worker readiness probe |
| 187 | 2026-07-17 | `8dc79269` | fix | fix production integration workflow schema |
| 188 | 2026-07-17 | `cf528034` | — | complete week 5 production infrastructure |
| 189 | 2026-07-15 | `abbac375` | — | Merge pull request #1 from FaceGg/codex/week-4-industrial-delivery |
| 190 | 2026-07-15 | `ef03522e` | feat | feat: complete stage acceptance updates |
| 191 | 2026-07-15 | `fbe4d497` | ci | ci: prepare browser runtime storage |
| 192 | 2026-07-15 | `b6e96a04` | ci | ci: install cpu pytorch for operator checks |
| 193 | 2026-07-15 | `f6c902b9` | — | Create README.md |
| 194 | 2026-07-15 | `cbd2d7b3` | fix | fix: declare requests backend dependency |
| 195 | 2026-07-15 | `cebff506` | ci | ci: preserve backend test tracebacks |
| 196 | 2026-07-14 | `3ac1f2ce` | feat | feat: complete week 4 industrial delivery |

### 2026-08（192 次 · 2026-08-01 ~ 2026-08-31）

| # | 日期 | SHA | 类型 | 主题 |
|---:|---|---|---|---|
| 197 | 2026-08-31 | `e307e1b9` | docs | docs: sync archived acceptance status |
| 198 | 2026-08-31 | `b2775a96` | docs | docs: record final acceptance run |
| 199 | 2026-08-31 | `e7d84d90` | docs | docs: close week 9-12 acceptance |
| 200 | 2026-08-31 | `37527940` | fix | fix: sanitize playwright evidence paths |
| 201 | 2026-08-30 | `aa879e4e` | fix | fix: avoid table count secret false positives |
| 202 | 2026-08-30 | `35a755e4` | fix | fix: bound ONNX runtime threads |
| 203 | 2026-08-30 | `d7991ea6` | fix | fix: mount acceptance temp directory |
| 204 | 2026-08-30 | `ca84239c` | fix | fix: mount acceptance secret for runner containers |
| 205 | 2026-08-30 | `568b20fb` | fix | fix: align acceptance evidence mount user |
| 206 | 2026-08-30 | `ad7ad0f8` | perf | perf: coalesce concurrent api key verification |
| 207 | 2026-08-30 | `815d712a` | perf | perf: cache inference api key verification |
| 208 | 2026-08-30 | `2f5df6b2` | ci | ci: fix protected acceptance key cleanup |
| 209 | 2026-08-30 | `4e6b6207` | perf | perf(inference): throttle telemetry key writes |
| 210 | 2026-08-29 | `117e941a` | — | Remove custom PyPI mirror configuration from CI |
| 211 | 2026-08-29 | `0155d12e` | — | Merge remote-tracking branch 'origin/main' |
| 212 | 2026-08-29 | `9b498a9b` | ci | ci: extend chromium acceptance timeout |
| 213 | 2026-08-29 | `c7af3b79` | — | Remove custom pip index URL from CI workflow |
| 214 | 2026-08-29 | `aeda4108` | — | Increase CI timeout from 40 to 60 minutes |
| 215 | 2026-08-29 | `4dacd2e6` | fix | fix: make metric bucket creation atomic |
| 216 | 2026-08-29 | `353acda4` | fix | fix: align acceptance migration head [skip ci] |
| 217 | 2026-08-29 | `01e7e4fc` | feat | feat: show live api marketplace stats |
| 218 | 2026-08-29 | `d089ee9d` | feat | feat: complete api management workflow |
| 219 | 2026-08-29 | `bfa61454` | test | test: register week11 runner regression |
| 220 | 2026-08-29 | `90d14a14` | fix | fix: restore week11 secret permissions |
| 221 | 2026-08-29 | `3ecf2830` | ci | ci: allow cold acceptance builds |
| 222 | 2026-08-28 | `aa70e1fb` | fix | fix: run week 11 acceptance evidence in CI |
| 223 | 2026-08-28 | `6cceaa00` | fix | fix(inference): make runtime workers configurable |
| 224 | 2026-08-28 | `53ae360a` | fix | fix(ci): register API marketplace acceptance test |
| 225 | 2026-08-28 | `420a6c88` | — | merge: integrate Week 9-12 status docs |
| 226 | 2026-08-28 | `27f3d327` | feat | feat(api): add marketplace navigation |
| 227 | 2026-08-28 | `905d82cc` | docs | docs: record main publication gates |
| 228 | 2026-08-28 | `c52cc774` | fix | fix(annotation): constrain manual task statuses |
| 229 | 2026-08-28 | `8f898d4c` | docs | docs: define manual annotation status display |
| 230 | 2026-08-27 | `2dc62a34` | docs | docs: plan weak supervision fallback rule |
| 231 | 2026-08-27 | `c85a7300` | docs | docs: design weak supervision fallback rule |
| 232 | 2026-08-27 | `0e032b92` | feat | feat: unify annotation and task workflows |
| 233 | 2026-08-24 | `f637d83a` | fix | fix: complete annotation workflow navigation |
| 234 | 2026-08-24 | `2e2fe2fd` | fix | fix(ci): isolate standard browser artifacts |
| 235 | 2026-08-24 | `430db194` | fix | fix(ci): share MinIO with browser fixtures |
| 236 | 2026-08-24 | `d192a48e` | fix | fix(acceptance): allow proxied WeCom host |
| 237 | 2026-08-24 | `a497757e` | fix | fix(ci): initialize browser test paths |
| 238 | 2026-08-23 | `56d86fa5` | fix | fix(ci): isolate browser acceptance modes |
| 239 | 2026-08-23 | `4e941be6` | fix | fix(ci): use valid browser secret paths |
| 240 | 2026-08-23 | `bdea4f1f` | fix | fix(acceptance): run week12 browser stack in CI |
| 241 | 2026-08-23 | `4af516a4` | fix | fix(acceptance): close week12 evidence contracts |
| 242 | 2026-08-23 | `15a41e47` | fix | fix(ci): accept continued Wolfi package installs |
| 243 | 2026-08-23 | `7d2ee090` | docs | docs(acceptance): bind plan to current performance fix |
| 244 | 2026-08-23 | `7b1c4c02` | perf | perf(inference): reuse backend runtime dependencies |
| 245 | 2026-08-23 | `de976590` | perf | perf(inference): reuse runtime HTTP connections |
| 246 | 2026-08-23 | `97bd9f5d` | docs | docs(acceptance): record performance gate progress |
| 247 | 2026-08-23 | `2356388f` | perf | perf(inference): move telemetry off request path |
| 248 | 2026-08-23 | `2e53c1bf` | fix | fix(acceptance): unblock backup and N-1 |
| 249 | 2026-08-22 | `252abf77` | fix | fix: harden week12 upgrade fixture |
| 250 | 2026-08-22 | `b8b968ca` | feat | feat: complete spot weld annotation workflow |
| 251 | 2026-08-21 | `b23df216` | ci | ci: extend week12 verification budget |
| 252 | 2026-08-21 | `213d2c0c` | ci | ci: extend security evidence timeout |
| 253 | 2026-08-21 | `5004b318` | fix | fix(security): rotate Wolfi base digest |
| 254 | 2026-08-21 | `cbdb869d` | test | test(ci): extend training job timeout |
| 255 | 2026-08-20 | `f386d9b7` | fix | fix(inference): lazy-load ONNX converters |
| 256 | 2026-08-20 | `3dfb355a` | docs | docs: plan annotation task redesign |
| 257 | 2026-08-20 | `19b3d59a` | docs | docs: specify annotation task redesign |
| 258 | 2026-08-20 | `e092fc9e` | fix | fix(ci): register automl report tests |
| 259 | 2026-08-20 | `3818664e` | feat | feat(automl): complete result workflow |
| 260 | 2026-08-19 | `0ce5ac4f` | fix | fix(ci): restore clean checkout quality gates |
| 261 | 2026-08-19 | `31fff224` | fix | fix(ci): restore week9-10 acceptance gates |
| 262 | 2026-08-19 | `2aa4841f` | — | Update README.md |
| 263 | 2026-08-19 | `5f6f0b58` | — | Update README.md |
| 264 | 2026-08-18 | `8ff9cf91` | docs | docs: record automl main publication |
| 265 | 2026-08-18 | `cb565011` | — | merge: integrate automl task results |
| 266 | 2026-08-18 | `7aa71e48` | feat | feat(automl): improve task results and reports |
| 267 | 2026-08-18 | `0c1159ef` | — | Merge pull request #23 from FaceGg/codex/docs-optimization-status-sync |
| 268 | 2026-08-18 | `2033f009` | docs | docs(plan): sync optimization scope |
| 269 | 2026-08-18 | `bdffdcdc` | docs | docs(ci): record main publication |
| 270 | 2026-08-18 | `e8497bac` | docs | docs(ci): record quota controls |
| 271 | 2026-08-18 | `27f57828` | ci | ci: add Actions quota controls |
| 272 | 2026-08-18 | `0b841e3d` | docs | docs: record PR 22 delivery |
| 273 | 2026-08-18 | `d20a0b20` | — | Merge pull request #22 from FaceGg/codex/fix-dashboard-navigation-ui |
| 274 | 2026-08-18 | `3cd9dec9` | fix | fix(automl): align quality request types |
| 275 | 2026-08-18 | `817a6853` | docs | docs(ci): add quota implementation plan |
| 276 | 2026-08-18 | `9aeb0d3e` | docs | docs(ci): add Actions quota design |
| 277 | 2026-08-18 | `f209b7ae` | fix | fix(ui): restore dashboard and navigation state |
| 278 | 2026-08-18 | `5a834c62` | — | Merge pull request #21 from FaceGg/codex/week11-stateful-acceptance |
| 279 | 2026-08-18 | `c4b95f1b` | docs | docs: clarify week 9-10 completion status |
| 280 | 2026-08-18 | `9b5962d4` | docs | docs(acceptance): record PR billing blocker |
| 281 | 2026-08-18 | `eee90152` | — | merge: align acceptance branch with origin main |
| 282 | 2026-08-18 | `a31de398` | docs | docs(acceptance): record fixed-load lifecycle blocker |
| 283 | 2026-08-18 | `2ea74893` | chore | chore: publish local artifacts |
| 284 | 2026-08-18 | `da8876b5` | docs | docs: record discarded spot-weld proposal |
| 285 | 2026-08-17 | `cbef56f9` | docs | docs: record local-main remote sync |
| 286 | 2026-08-17 | `d68a9107` | fix | fix(perf): verify workflow completion |
| 287 | 2026-08-17 | `313473ae` | fix | fix(acceptance): align stateful release gates |
| 288 | 2026-08-17 | `130d1d3d` | — | Merge pull request #20 from FaceGg/codex/spot-weld-optuna-unification |
| 289 | 2026-08-17 | `5614f241` | docs | docs: record authorized PR merge |
| 290 | 2026-08-17 | `4bf62c29` | — | Merge pull request #19 from FaceGg/codex/spot-weld-optuna-unification |
| 291 | 2026-08-17 | `2aa6904e` | docs | docs: record PR 19 billing blocker |
| 292 | 2026-08-17 | `7ffd50c8` | docs | docs: record Compose spot-weld acceptance |
| 293 | 2026-08-17 | `e1d14288` | fix | fix(spot-weld): register celery quality task |
| 294 | 2026-08-17 | `404d7f34` | docs | docs: record WSL validation blocker |
| 295 | 2026-08-17 | `a9641ab8` | docs | docs: record spot-weld search validation |
| 296 | 2026-08-17 | `208d5763` | test | test(spot-weld): allow long quality suites |
| 297 | 2026-08-17 | `c32630de` | feat | feat(spot-weld): add family search controls |
| 298 | 2026-08-17 | `73d37baa` | feat | feat(spot-weld): search snapshot models |
| 299 | 2026-08-17 | `ad55b6f0` | feat | feat(spot-weld): persist search progress |
| 300 | 2026-08-17 | `2fa2352d` | feat | feat(spot-weld): expose optuna search contract |
| 301 | 2026-08-17 | `b0a261d4` | feat | feat(spot-weld): search algorithm families |
| 302 | 2026-08-17 | `65f9725b` | refactor | refactor(automl): support domain evaluators |
| 303 | 2026-08-17 | `0ede31b4` | docs | docs: plan spot weld optuna unification |
| 304 | 2026-08-17 | `6063b440` | docs | docs: design spot weld optuna unification |
| 305 | 2026-08-17 | `56024476` | docs | docs: record automl search delivery |
| 306 | 2026-08-17 | `68d16456` | feat | feat(automl): reopen modeling results |
| 307 | 2026-08-17 | `784b1fb7` | feat | feat(automl): add family search controls |
| 308 | 2026-08-17 | `fa444540` | feat | feat(automl): expose search request contract |
| 309 | 2026-08-17 | `0e854181` | feat | feat(automl): execute family hyperparameter search |
| 310 | 2026-08-17 | `bd854b33` | feat | feat(automl): add optuna search strategies |
| 311 | 2026-08-17 | `91ede2b6` | feat | feat(automl): add algorithm family catalog |
| 312 | 2026-08-17 | `e51dd226` | docs | docs: plan automl hyperparameter search |
| 313 | 2026-08-17 | `de0eafb8` | docs | docs: design automl hyperparameter search |
| 314 | 2026-08-17 | `a34e84f1` | docs | docs: plan spot weld optuna unification |
| 315 | 2026-08-17 | `f2695125` | docs | docs: design spot weld optuna unification |
| 316 | 2026-08-17 | `f2cf5467` | docs | docs: record automl search delivery |
| 317 | 2026-08-17 | `7cb0ef4c` | feat | feat(automl): reopen modeling results |
| 318 | 2026-08-17 | `ea67b23f` | feat | feat(automl): add family search controls |
| 319 | 2026-08-17 | `1d890ba3` | feat | feat(automl): expose search request contract |
| 320 | 2026-08-17 | `33d00838` | feat | feat(automl): execute family hyperparameter search |
| 321 | 2026-08-17 | `d10d558d` | feat | feat(automl): add optuna search strategies |
| 322 | 2026-08-17 | `b035c1db` | feat | feat(automl): add algorithm family catalog |
| 323 | 2026-08-17 | `cce42be6` | docs | docs: plan automl hyperparameter search |
| 324 | 2026-08-17 | `cb8e48d2` | docs | docs: design automl hyperparameter search |
| 325 | 2026-08-16 | `bb656b9e` | docs | docs(ci): record Actions billing blocker |
| 326 | 2026-08-16 | `779464a3` | docs | docs(week9-12): sync post-merge status |
| 327 | 2026-08-16 | `79fb2f4c` | — | Merge pull request #17 from FaceGg/codex/week9-12-mlops-core |
| 328 | 2026-08-16 | `ee848f3d` | fix | fix(security): align scanner receipt contracts |
| 329 | 2026-08-16 | `f2e9a4b0` | fix | fix(security): ignore frozen data mount |
| 330 | 2026-08-16 | `2715ec59` | fix | fix(security): exclude runtime outputs from digest |
| 331 | 2026-08-16 | `74f1134a` | test | test(frontend): wait for quality readiness |
| 332 | 2026-08-16 | `1f8866f6` | fix | fix(security): close scanner gate regressions |
| 333 | 2026-08-16 | `72a895e0` | test | test(e2e): restore current brand assertion |
| 334 | 2026-08-16 | `cec57d8a` | test | test(frontend): cover quality recipe timeout |
| 335 | 2026-08-16 | `3d1b9108` | test | test(frontend): stabilize Windows timeouts |
| 336 | 2026-08-16 | `2c6ffa7f` | fix | fix(notifications): skip empty SMTP auth |
| 337 | 2026-08-16 | `5d4fd70e` | test | test: expect merged migration head |
| 338 | 2026-08-16 | `a4e6a2f5` | fix | fix(mlflow): allow internal compose host |
| 339 | 2026-08-16 | `656441f8` | fix | fix(ci): healthcheck notification proxy |
| 340 | 2026-08-16 | `4514b2c0` | fix | fix(ci): align TLS secrets with runtime uid |
| 341 | 2026-08-16 | `3715c96c` | fix | fix(ci): preserve evidence step indentation |
| 342 | 2026-08-16 | `03be961e` | ci | ci: capture receiver failure logs |
| 343 | 2026-08-16 | `e36ae846` | fix | fix(ci): clean non-root secret files |
| 344 | 2026-08-16 | `b174fda8` | fix | fix(ci): align secret file ownership |
| 345 | 2026-08-16 | `6377b9b4` | fix | fix(ci): stabilize Week 9-12 gates |
| 346 | 2026-08-16 | `c6ea2393` | fix | fix(ci): close Week 9-12 merge regressions |
| 347 | 2026-08-15 | `509c48a4` | fix | fix(ci): restore runnable quality workflow |
| 348 | 2026-08-15 | `e9a10379` | — | merge: integrate main with week9-12 security gates |
| 349 | 2026-08-15 | `d1ac37dd` | fix | fix(security): close scanner evidence gaps |
| 350 | 2026-08-15 | `8833d210` | fix | fix(security): update Wolfi runtime pins |
| 351 | 2026-08-15 | `1dc65779` | docs | docs(acceptance): record image provenance |
| 352 | 2026-08-14 | `1a861a4e` | fix | fix(docker): retry Wolfi APK installs |
| 353 | 2026-08-14 | `204d0dc1` | fix | fix(docker): refresh Wolfi Python pins |
| 354 | 2026-08-14 | `5e95b2c9` | docs | docs(acceptance): mount Trivy report output |
| 355 | 2026-08-14 | `8956585d` | fix | fix(acceptance): bind MinIO and image receipts |
| 356 | 2026-08-14 | `b517b61f` | docs | docs(security): record image gate |
| 357 | 2026-08-14 | `ae5c6c5d` | docs | docs(acceptance): fix WSL provenance plan |
| 358 | 2026-08-14 | `23c14e0a` | docs | docs(plan): align setuptools vendor remediation |
| 359 | 2026-08-14 | `802e3b91` | fix | fix(deploy): harden legacy host startup |
| 360 | 2026-08-14 | `c61f230a` | fix | fix(security): upgrade setuptools vendor bundle |
| 361 | 2026-08-14 | `0db118ec` | docs | docs(week12): record apk build blocker |
| 362 | 2026-08-14 | `d060fa69` | docs | docs(acceptance): record full local regression |
| 363 | 2026-08-13 | `6a08950b` | test | test(manifest): register image security suite |
| 364 | 2026-08-13 | `63340ba2` | docs | docs(acceptance): record image build blocker |
| 365 | 2026-08-13 | `449249ad` | build | build(images): retry interrupted wheel downloads |
| 366 | 2026-08-13 | `0f6e2c9a` | fix | fix(ci): match Gitleaks version output |
| 367 | 2026-08-13 | `97d270de` | fix | fix(ci): verify scanner release assets |
| 368 | 2026-08-13 | `8049cd8b` | fix | fix(week12): bind runtime image evidence |
| 369 | 2026-08-13 | `cbef1129` | test | test(frontend): reduce model log fixture volume |
| 370 | 2026-08-13 | `b454fbd5` | fix | fix(security): bind production image evidence |
| 371 | 2026-08-13 | `cdb25cab` | build | build(security): harden Wolfi images |
| 372 | 2026-08-13 | `9cbab389` | test | test(security): repair manifest scanner fixture |
| 373 | 2026-08-13 | `dc180767` | docs | docs(week12): plan high-risk closure |
| 374 | 2026-08-12 | `c809a062` | fix | fix(security): remove dependency vulnerability exception |
| 375 | 2026-08-12 | `8ee1782d` | fix | fix(perf): bind container evidence to commit |
| 376 | 2026-08-11 | `82afc9cd` | docs | docs(security): append closure blockers |
| 377 | 2026-08-11 | `ffd99fde` | feat | feat(platform): complete access and identity updates |
| 378 | 2026-08-11 | `8d30815d` | fix | fix(security): pin auxiliary Python packages |
| 379 | 2026-08-10 | `60ea2a56` | test | test(security): freeze image remediation contracts |
| 380 | 2026-08-10 | `d6b86002` | docs | docs(week12): add closure execution plans |
| 381 | 2026-08-10 | `53dcbf90` | docs | docs(week12): add security closure design |
| 382 | 2026-08-10 | `e525aadc` | fix | fix(security): harden audit gates and CI scans |
| 383 | 2026-08-08 | `3efdb4bc` | feat | feat(week9-12): complete mlops acceptance core |
| 384 | 2026-08-03 | `02450b3e` | feat | feat(spot-weld): stabilize annotation and automl flow |
| 385 | 2026-08-02 | `b7bec1df` | style | style(workflow): shrink node handles |
| 386 | 2026-08-02 | `7dac2bb8` | fix | fix(spot-weld): normalize annotation merge |
| 387 | 2026-08-02 | `a8cbf4eb` | feat | feat(spot-weld): complete annotation flow |
| 388 | 2026-08-01 | `328ea975` | fix | fix(week12): harden backup evidence provenance |

### 2026-09（210 次 · 2026-09-02 ~ 2026-09-30）

| # | 日期 | SHA | 类型 | 主题 |
|---:|---|---|---|---|
| 389 | 2026-09-30 | `2263107a` | fix | fix(labeling): 标签列机器键随用户输入的标签名称生成 |
| 390 | 2026-09-30 | `8e5958ac` | feat | feat(annotator): 支持自动标注标签展示与覆盖修复 |
| 391 | 2026-09-30 | `caaf2d1c` | docs | docs(plan): 记录 main CI 恢复绿的重跑证据（Run 36658560227） |
| 392 | 2026-09-30 | `3f142913` | fix | fix(backend): 登记 test_waveform_samples 到周清单修复 CI 门禁 |
| 393 | 2026-09-30 | `4b285010` | fix | fix: 门户返回键路由、删除500修复、波形两列布局与任务排队卡死自愈 |
| 394 | 2026-09-29 | `8c1855f6` | fix | fix(backend): 项目删除级联清理与工作台数据集计数修正 |
| 395 | 2026-09-29 | `17494b9b` | feat | feat(annotator): 在样本流中展示解码后的波形图表 |
| 396 | 2026-09-29 | `a1ff80d0` | — | wip(week14): sync migration head constants to 20260928_63 and align job-run schema |
| 397 | 2026-09-29 | `9cefc9d8` | fix | fix(week13): use /api-baseURL-relative paths in kubernetes client |
| 398 | 2026-09-29 | `52caf732` | — | wip(week14): kubernetes job executor skeleton - save progress |
| 399 | 2026-09-29 | `88776515` | docs | docs(week13): close week13 with remote CI receipt |
| 400 | 2026-09-29 | `ff82e0f5` | fix | fix(week13): sync migration head constants to 20260928_62 |
| 401 | 2026-09-29 | `4bd6a7e9` | feat | feat(week13): browser acceptance flow and evidence collector |
| 402 | 2026-09-28 | `4f9fb62b` | feat | feat(week13): kubernetes foundation - cluster registry, credential refs, connectivity |
| 403 | 2026-09-28 | `05f5c83b` | docs | docs: defer label studio integration after decision review |
| 404 | 2026-09-28 | `24914304` | docs | docs: add label studio integration proposal and implementation plan |
| 405 | 2026-09-28 | `5293fa37` | docs | docs: approve week17 scope and record task0 week17 decisions |
| 406 | 2026-09-28 | `95532e05` | docs | docs: add week13-17 technical proposals and implementation plans |
| 407 | 2026-09-28 | `78e72c79` | fix | fix(packaging): declare ANNOTATOR_COOKIE_SECURE default under set -u |
| 408 | 2026-09-28 | `df46ba45` | — | packaging: normalize CRLF to LF in staged files before archiving |
| 409 | 2026-09-28 | `67e0ee59` | docs | docs(plan): record r12 portal HTTP session cookie fix |
| 410 | 2026-09-28 | `1f4d87f1` | — | packaging: bump ubuntu package to 20260926-r12 with HTTP cookie note |
| 411 | 2026-09-28 | `248a1b3a` | fix | fix(portal): make session cookie Secure flag configurable for HTTP deployments |
| 412 | 2026-09-27 | `6d3dde5b` | — | Merge pull request #33 from FaceGg/codex/task14-latest-evidence-ledger |
| 413 | 2026-09-27 | `fe005255` | docs | docs: close Task 14 evidence ledger |
| 414 | 2026-09-26 | `3fc24698` | — | Merge pull request #32 from FaceGg/codex/task14-latest-evidence-ledger |
| 415 | 2026-09-26 | `f7e3fdb7` | fix | fix: prewarm measured inference acceptance rounds |
| 416 | 2026-09-26 | `0f55bae2` | — | Merge pull request #31 from FaceGg/codex/task14-latest-evidence-ledger |
| 417 | 2026-09-26 | `837f4511` | docs | docs: keep Task 14 open after repeated warm inference failures |
| 418 | 2026-09-26 | `74be1ce9` | — | Merge pull request #30 from FaceGg/codex/task14-latest-evidence-ledger |
| 419 | 2026-09-26 | `1cd2ebda` | docs | docs: close Task 14 on final main evidence |
| 420 | 2026-09-26 | `8ffa1629` | — | Merge pull request #29 from FaceGg/codex/task14-latest-evidence-ledger |
| 421 | 2026-09-26 | `438e152c` | docs | docs: keep Task 14 open after main performance gate |
| 422 | 2026-09-26 | `d615cbd0` | — | Merge pull request #28 from FaceGg/codex/task14-latest-evidence-ledger |
| 423 | 2026-09-26 | `f0e54ff0` | docs | docs: close Task 14 evidence ledger |
| 424 | 2026-09-26 | `9943be7f` | fix | fix: allow source snapshot table count evidence |
| 425 | 2026-09-26 | `ad22e9f2` | fix | fix: bind restore counts to backup snapshot |
| 426 | 2026-09-26 | `a1b65830` | docs | docs: bind Task 14 evidence ledger to current gates |
| 427 | 2026-09-26 | `d90d0c5c` | — | Merge remote-tracking branch 'origin/main' into codex/task14-latest-evidence-ledger |
| 428 | 2026-09-26 | `bc2ea3d4` | docs | docs: record Task 14 runtime evidence |
| 429 | 2026-09-26 | `29fb28a1` | — | Merge origin/main into main |
| 430 | 2026-09-26 | `877290eb` | docs | docs(plan): record r11 annotator rework badge fix |
| 431 | 2026-09-26 | `e2d27793` | — | packaging: bump ubuntu package to 20260926-r11 |
| 432 | 2026-09-26 | `fad37236` | fix | fix(annotator): stop showing rework badge for tasks awaiting acceptance review |
| 433 | 2026-09-26 | `d6256a53` | docs | docs(plan): record r10 return deadlock self-heal fix and release evidence |
| 434 | 2026-09-26 | `d282673e` | — | packaging: bump ubuntu package to 20260926-r10 with stuck-return unlock note |
| 435 | 2026-09-26 | `a6128d1d` | fix | fix(returns): allow annotators to re-return after a failed freeze operation |
| 436 | 2026-09-26 | `062f3c54` | docs | docs(packaging): translate README-UBUNTU to Chinese |
| 437 | 2026-09-26 | `0f4d6a17` | docs | docs(plan): record r9 return-status column width root cause and release evidence |
| 438 | 2026-09-26 | `6e0c8550` | — | packaging: bump ubuntu package to 20260926-r9 with return-status migration notes |
| 439 | 2026-09-26 | `ef0cb8dc` | fix | fix(returns): widen annotation task status to VARCHAR(32) and stop leaking framework error codes |
| 440 | 2026-09-26 | `816f83ce` | docs | docs: record r8 release evidence for return acceptance fix |
| 441 | 2026-09-26 | `578aa666` | fix | fix: gate return acceptance UI on async validation completion |
| 442 | 2026-09-26 | `dc09b5e6` | fix | fix: defer worker address-space limit until model binaries load |
| 443 | 2026-09-25 | `6d47e49e` | docs | docs: lower CLU-02 capacity target to 10k |
| 444 | 2026-09-25 | `61ddf837` | — | Merge pull request #27 from FaceGg/codex/task14-latest-evidence-ledger |
| 445 | 2026-09-25 | `fdeb632d` | docs | docs: record latest Task 14 evidence audit |
| 446 | 2026-09-25 | `0baa6b86` | fix | fix: use minio http readiness probe for cpuv1 |
| 447 | 2026-09-25 | `99f18abb` | — | Merge pull request #26 from FaceGg/codex/task14-final-ledger |
| 448 | 2026-09-25 | `a01361f9` | fix | fix: run legacy minio readiness from mc init |
| 449 | 2026-09-25 | `05a9eacb` | docs | docs: record Task 14 release gate audit |
| 450 | 2026-09-25 | `b185ead4` | ci | ci: pin accessible MinIO images |
| 451 | 2026-09-25 | `5562353c` | ci | ci: pin accessible MinIO images |
| 452 | 2026-09-25 | `1b281ff6` | — | Merge pull request #24 from FaceGg/codex/week13-week17 |
| 453 | 2026-09-24 | `d8dca5a9` | — | Merge origin/main into codex/week13-week17 |
| 454 | 2026-09-24 | `91c71425` | fix | fix: initialize bind-mounted upload storage permissions |
| 455 | 2026-09-24 | `fa40b6c0` | docs | docs: close task14 locally and add week13-17 plan |
| 456 | 2026-09-24 | `6eb18b8b` | fix | fix: publish legacy CPU deployment and HTTP annotation compatibility |
| 457 | 2026-09-23 | `fe723a48` | docs | docs: record pagination CI verification |
| 458 | 2026-09-23 | `ea1ebc8f` | test | test: wait for annotation pagination idle state |
| 459 | 2026-09-23 | `3318c512` | docs | docs(ci): record verified week11-12 evidence |
| 460 | 2026-09-23 | `4a3c639d` | fix | fix(ci): refresh Wolfi Python security pin |
| 461 | 2026-09-23 | `bb03dddf` | fix | fix: preserve general branch image contracts |
| 462 | 2026-09-23 | `3fc393f0` | — | Merge branch 'general-automl-annotation-20260902' into main |
| 463 | 2026-09-23 | `ab9c6df5` | fix | fix: finalize portal workflows and CI dependency source |
| 464 | 2026-09-23 | `16a3a39b` | fix | fix: refresh Compose IDs after performance stack recreation |
| 465 | 2026-09-23 | `55f184f7` | test | test(e2e): rewrite generic-platform-acceptance spec for the two-step automatic-task wizard |
| 466 | 2026-09-22 | `6792c6d2` | Fix | Fix second-round CI failures: align experiment BACKEND_PORT and sync E2E specs |
| 467 | 2026-09-22 | `65e338a3` | Fix | Fix CI failures: locale/timezone-dependent date assertions and mlflow host wheel mount |
| 468 | 2026-09-22 | `9d0e2f63` | — | Task 14: integrate 19 acceptance receipts into CI evidence chain and fix AUTH-02 source path |
| 469 | 2026-09-18 | `2740ea11` | — | Add clustering preview provenance and project task access controls |
| 470 | 2026-09-18 | `0a7611a4` | feat | feat(portal): 增强标注门户任务队列与工作台，支持通知与评论线程 |
| 471 | 2026-09-16 | `d805e119` | — | Implement API management workflow enhancements |
| 472 | 2026-09-16 | `b941a088` | — | Implement annotation workflow and model orchestration updates |
| 473 | 2026-09-16 | `2d683511` | — | Implement annotation workflow enhancements |
| 474 | 2026-09-16 | `0ff600c4` | — | Expand annotation task workflows with pagination, archiving, and idempot |
| 475 | 2026-09-15 | `2debdd7b` | — | Implement API management and annotation workflow updates |
| 476 | 2026-09-15 | `ca2b0465` | — | Freeze clustering artifacts and strengthen annotation browser contracts |
| 477 | 2026-09-15 | `190b55ca` | — | Implement general AutoML annotation workflow |
| 478 | 2026-09-15 | `53a417b0` | — | Register workflow exports as dataset versions |
| 479 | 2026-09-15 | `839ee624` | — | Add Python script operator and harden workflow data handling |
| 480 | 2026-09-15 | `aa04bc67` | test | test: stabilize dataset management quality assertions |
| 481 | 2026-09-15 | `d01c7638` | — | Hide normalized artifacts from dataset listings |
| 482 | 2026-09-15 | `ff34b3f5` | — | Clarify API management and orchestration implementation sequence |
| 483 | 2026-09-15 | `e1572eea` | — | Prevent dataset deletion while annotation tasks are active |
| 484 | 2026-09-14 | `beda7657` | — | Add deletion support for generic annotation tasks |
| 485 | 2026-09-14 | `05b6c1de` | ci | ci: bound isolated acceptance startup |
| 486 | 2026-09-14 | `61fec37d` | — | Improve CI startup diagnostics and standardize frontend forms and time |
| 487 | 2026-09-14 | `01ee55aa` | ci | ci: resolve acceptance containers by service |
| 488 | 2026-09-14 | `8703f898` | — | Improve dataset parsing and JSON serialization |
| 489 | 2026-09-14 | `d8688423` | ci | ci: isolate host verification database |
| 490 | 2026-09-14 | `d2fb9b1e` | ci | ci: publish hashed generic acceptance receipts |
| 491 | 2026-09-14 | `01522fef` | test | test: bind acceptance receipts to evidence hashes |
| 492 | 2026-09-14 | `2726402e` | docs | docs: finalize acceptance sha record |
| 493 | 2026-09-14 | `80410f61` | docs | docs: bind acceptance to final sha |
| 494 | 2026-09-14 | `5dbc4c0d` | docs | docs: record full platform acceptance |
| 495 | 2026-09-13 | `0d8127d2` | — | Harden repository guidance and CI read permissions |
| 496 | 2026-09-13 | `64110d58` | fix | fix: close week12 security and upgrade gates |
| 497 | 2026-09-13 | `1b1f1939` | fix | fix: use valid MinIO client image for week11 acceptance |
| 498 | 2026-09-13 | `f12db1b4` | fix | fix: align isolated browser origin with backend security |
| 499 | 2026-09-13 | `80316684` | ci | ci: remove Alibaba mirror from compose |
| 500 | 2026-09-13 | `2207ef9d` | test | test: expose isolated login response failures |
| 501 | 2026-09-13 | `fa6c1c2f` | ci | ci: reset backend after acceptance readiness |
| 502 | 2026-09-13 | `fbb95ebe` | ci | ci: wait for browser acceptance login readiness |
| 503 | 2026-09-12 | `b3bb1233` | chore | chore: remove Alibaba Cloud references from CI |
| 504 | 2026-09-12 | `ce7df3e1` | test | test: widen Windows frontend test budgets |
| 505 | 2026-09-12 | `770724a5` | Fix | Fix Compose login rate limit propagation |
| 506 | 2026-09-12 | `76343f92` | Fix | Fix isolated acceptance runtime contracts |
| 507 | 2026-09-12 | `c06bae52` | Fix | Fix Wolfi base image ABI compatibility |
| 508 | 2026-09-12 | `967de3ca` | Fix | Fix CI runtime ABI and browser login rate limit |
| 509 | 2026-09-12 | `26d0e0b2` | — | Make login IP rate limiting configurable and fix Wolfi package sources |
| 510 | 2026-09-12 | `ad1fbb6b` | Fix | Fix CI container runtime and browser acceptance |
| 511 | 2026-09-12 | `8998577b` | Fix | Fix cross-platform CI acceptance gates |
| 512 | 2026-09-12 | `95a68515` | — | Record final local acceptance evidence |
| 513 | 2026-09-12 | `860c8d34` | — | Close current platform verification gates |
| 514 | 2026-09-11 | `2c065080` | — | Complete annotation workflow tasks 5 through 11 |
| 515 | 2026-09-11 | `6d6c3c88` | — | Document Task 5 async contract regression evidence |
| 516 | 2026-09-11 | `ac56fd71` | fix | fix: clear scoped resources when switching projects |
| 517 | 2026-09-11 | `c377e81e` | docs | docs: record current api acceptance receipt |
| 518 | 2026-09-11 | `439793b7` | docs | docs: record latest generic platform progress |
| 519 | 2026-09-11 | `4ff120ac` | — | Harden CI permissions and clarify repository development instructions |
| 520 | 2026-09-11 | `12fa62ab` | feat | feat: select project model artifacts for annotation |
| 521 | 2026-09-11 | `af63e485` | fix | fix: restore generic annotation setup from URL |
| 522 | 2026-09-11 | `b6ae46b7` | test | test: cover generic annotation task client |
| 523 | 2026-09-11 | `91660a6a` | feat | feat: connect generic annotation task creation |
| 524 | 2026-09-11 | `5ec0d947` | docs | docs: bind acceptance receipts to current sha |
| 525 | 2026-09-11 | `930e748e` | feat | feat: expose project dataset versions |
| 526 | 2026-09-11 | `997ea8f0` | docs | docs: record current acceptance receipts |
| 527 | 2026-09-11 | `25e34621` | test | test: add generic platform browser acceptance |
| 528 | 2026-09-11 | `e1ccbc7e` | docs | docs: record frontend build and browser gate |
| 529 | 2026-09-11 | `0fff169b` | docs | docs: record current acceptance matrix checks |
| 530 | 2026-09-11 | `64326dc5` | docs | docs: record current gate verification |
| 531 | 2026-09-11 | `a1401725` | docs | docs: record core compose retry evidence |
| 532 | 2026-09-11 | `c1498c53` | test | test: harden docker acceptance build context |
| 533 | 2026-09-11 | `d31a5a80` | docs | docs: record task 8 and 9 verification |
| 534 | 2026-09-11 | `4def21ae` | docs | docs: publish platform README |
| 535 | 2026-09-11 | `25b181c7` | docs | docs: record annotation frontend verification |
| 536 | 2026-09-11 | `559fd7e2` | fix | fix: stabilize annotation operation cursors |
| 537 | 2026-09-11 | `cadaa9fe` | fix | fix: unify annotation task pagination |
| 538 | 2026-09-11 | `368732c6` | test | test: stabilize active platform suite |
| 539 | 2026-09-11 | `c9a52fb7` | test | test: exclude legacy industry modules |
| 540 | 2026-09-11 | `8da32d10` | test | test: align migration history boundaries |
| 541 | 2026-09-11 | `1b398835` | test | test(auth): isolate shared limiter state |
| 542 | 2026-09-11 | `0abad32b` | docs | docs(progress): record current gate boundaries |
| 543 | 2026-09-11 | `7e685859` | fix | fix(operators): preserve dl metadata without torch |
| 544 | 2026-09-11 | `b9229a08` | fix | fix(annotation): honor revision snapshots in preview worker |
| 545 | 2026-09-11 | `06c98fb6` | chore | chore(env): pin supported onnxruntime |
| 546 | 2026-09-11 | `1b35a308` | docs | docs(acceptance): clarify receipt rebinding |
| 547 | 2026-09-11 | `d6d60a3e` | docs | docs(acceptance): bind generic contract receipts |
| 548 | 2026-09-11 | `3e4e35b6` | docs | docs(acceptance): record browser and offline gates |
| 549 | 2026-09-11 | `989f0286` | docs | docs(progress): record frontend full gate |
| 550 | 2026-09-11 | `3ecea9a6` | feat | feat(annotation): complete task action matrix |
| 551 | 2026-09-11 | `996a1b08` | feat | feat(automl): derive trials from search strength |
| 552 | 2026-09-11 | `801f2a44` | docs | docs(progress): record current acceptance gates |
| 553 | 2026-09-11 | `cd7cf071` | fix | fix(annotation): dispatch local previews |
| 554 | 2026-09-10 | `99276203` | — | ubuntu |
| 555 | 2026-09-10 | `5ca66f6e` | fix | fix(repo): keep README local |
| 556 | 2026-09-10 | `ea43d35f` | — | 1 |
| 557 | 2026-09-10 | `af8c864f` | docs | docs(progress): record task 5 checkpoint |
| 558 | 2026-09-08 | `e94862af` | feat | feat(annotation): extend task state and preview runtime |
| 559 | 2026-09-07 | `495522ee` | feat | feat(annotation): complete task 4 label schemas |
| 560 | 2026-09-07 | `984e3db2` | feat | feat(automl): complete task 3 training contract |
| 561 | 2026-09-05 | `1b9ed526` | feat | feat(automl): complete frontend training contract |
| 562 | 2026-09-05 | `8331033e` | fix | fix(automl): preserve timeout winners across families |
| 563 | 2026-09-05 | `300d5709` | fix | fix(automl): preserve budgeted search winners |
| 564 | 2026-09-05 | `0be80935` | fix | fix(automl): honor family search and recovery |
| 565 | 2026-09-05 | `8b1aa8d5` | fix | fix(automl): enforce durable multioutput controls |
| 566 | 2026-09-05 | `2831b1bc` | docs | docs(automl): record fix round 3 review |
| 567 | 2026-09-05 | `7b4797d9` | fix | fix(automl): close multioutput evaluation gaps |
| 568 | 2026-09-05 | `45f2db71` | fix | fix(automl): persist multioutput candidates |
| 569 | 2026-09-04 | `5d99be4f` | docs | docs: checkpoint task3 and pause development |
| 570 | 2026-09-04 | `16d8a984` | test | test(automl): cover artifact-only registry lineage |
| 571 | 2026-09-04 | `7a99fa9a` | fix | fix(automl): support candidate artifact registration |
| 572 | 2026-09-04 | `1822e610` | docs | docs: record task3 review blockers |
| 573 | 2026-09-04 | `1831aa86` | docs | docs(automl): finalize task 3 report |
| 574 | 2026-09-04 | `d6bea089` | docs | docs(automl): update task 3 commit list |
| 575 | 2026-09-04 | `47ed285b` | docs | docs(plan): close automl task 3 |
| 576 | 2026-09-04 | `ae801656` | docs | docs(automl): add task 3 report |
| 577 | 2026-09-04 | `e3aec221` | docs | docs(plan): record automl task verification |
| 578 | 2026-09-04 | `3c5dbd83` | feat | feat(automl): add multi-output training contract |
| 579 | 2026-09-04 | `2e9c076d` | docs | docs: sync task2 completion ledger |
| 580 | 2026-09-04 | `2ab41655` | fix | fix(data): preserve committed batch versions |
| 581 | 2026-09-04 | `b1caac6a` | fix | fix(data): close task2 api cleanup gaps |
| 582 | 2026-09-04 | `269affeb` | fix | fix(data): harden task2 upload boundaries |
| 583 | 2026-09-04 | `1f02a7c1` | fix | fix(data): close task2 import review gaps |
| 584 | 2026-09-04 | `7902a566` | feat | feat(data): add immutable dataset import versions |
| 585 | 2026-09-04 | `a7c542aa` | fix | fix(generic): close Task 1 boundary |
| 586 | 2026-09-03 | `bccb2d6f` | docs | docs: record genericization review round two |
| 587 | 2026-09-03 | `5b1d3d3b` | fix | fix: close genericization review gaps |
| 588 | 2026-09-03 | `28c8adc6` | fix | fix: handle generic task idempotency races |
| 589 | 2026-09-03 | `8bb85197` | fix | fix: harden generic task migration boundary |
| 590 | 2026-09-03 | `bbb540dd` | feat | feat: establish generic annotation boundary |
| 591 | 2026-09-03 | `671b815a` | docs | docs(plan): record publication boundary |
| 592 | 2026-09-03 | `f6c8bff6` | — | Merge branch 'general-automl-annotation-20260902' |
| 593 | 2026-09-03 | `5f34b2a0` | docs | docs(plan): record branch cleanup |
| 594 | 2026-09-03 | `f29191ba` | docs | docs(platform): sync plans and acceptance docs |
| 595 | 2026-09-02 | `8f51a0d9` | docs | docs(platform): add implementation plan |
| 596 | 2026-09-02 | `a8345ddd` | docs | docs: record CI manifest verification |
| 597 | 2026-09-02 | `eb9c13bc` | fix | fix(ci): register migration test module |
| 598 | 2026-09-02 | `04cbb71a` | chore | chore: publish safe platform updates |

### 2026-10（378 次 · 2026-10-01 ~ 2026-10-30）

| # | 日期 | SHA | 类型 | 主题 |
|---:|---|---|---|---|
| 599 | 2026-10-30 | `45f8d335` | feat | feat(agent): 经验自动合并——同域同文教训去重，抑制无限累积 |
| 600 | 2026-10-30 | `dec95375` | feat | feat(knowledge): 知识中心补删除/批量删除 + 编辑绑定弹窗修复；平台经验自动合并 |
| 601 | 2026-10-30 | `e0da35fe` | feat | feat(wizard): 搜索轮数上限 5→10 轮；指标阈值默认清空；服务化按钮精简 |
| 602 | 2026-10-30 | `b529d914` | fix | fix(agent): 流式档案重构时遗漏——running 任务误显「任务未通过」 |
| 603 | 2026-10-30 | `722ad881` | — | ui(portal): 首页图标统一为 antd 线性图标——替换 emoji/字符图标 |
| 604 | 2026-10-30 | `1ccf0c0d` | fix | fix(knowledge): 知识库管理卡隐藏系统经验分区——防误传文档污染全任务检索 |
| 605 | 2026-10-30 | `80a04e4c` | feat | feat(knowledge): 知识中心三处补全（用户实测反馈） |
| 606 | 2026-10-30 | `87700ca4` | feat | feat(knowledge): 知识中心支持添加检索绑定——未绑定知识库不再无法参与检索 |
| 607 | 2026-10-30 | `1b72e22b` | fix | fix(agent): 轻量训练器补齐 precision/accuracy/roc_auc 指标 |
| 608 | 2026-10-30 | `3e753a03` | style | style(agent): 流式控制台行样式——tone 颜色/章节标记/mono 变体 |
| 609 | 2026-10-30 | `c42f52b9` | feat | feat(agent): 运行档案改逐行流式控制台 + 大纲跳转修复 |
| 610 | 2026-10-30 | `882c3a1b` | fix | fix(knowledge): 图谱展示改到「管理文档」详情页页签；智能体中心图谱页恢复原样 |
| 611 | 2026-10-30 | `963a88ee` | refactor | refactor(graph): 知识图谱页改纯展示——左实体列表/右预览画布 |
| 612 | 2026-10-30 | `b8f91ad3` | fix | fix(knowledge): 知识库详情页四处体验/缺陷修复（用户实测反馈） |
| 613 | 2026-10-30 | `d16543d8` | feat | feat(knowledge): 知识库详情页补全——真实名称标题、全中文化、知识图谱页 |
| 614 | 2026-10-30 | `4288b10b` | fix | fix(knowledge): 管理文档详情页与返回按钮接入知识中心定位 |
| 615 | 2026-10-30 | `0414d137` | fix | fix(agent): RSI 升级与投影接线——系统分区不再 0 文档（知识中心验收发现） |
| 616 | 2026-10-30 | `5f867684` | fix | fix(security): trivy 镜像扫描时限豁免合同——wolfi 尚未发布 postgresql-16-client 16.15-r0（trivy-db 已标记修复），钉 16.14-r1 的 16 项 HIGH CVE 限时豁免至 2026-12-31；过期/清单外 CVE 仍阻断 |
| 617 | 2026-10-29 | `111bab72` | fix | fix(build): 自适应离线安装对齐 worker/inference/tensorboard 镜像 + 合同测试跟进 |
| 618 | 2026-10-29 | `ad7f19dc` | feat | feat(knowledge): 知识中心补齐知识库管理——新建/删除/管理文档跳转 |
| 619 | 2026-10-29 | `fce138ce` | test | test/fix: 沙箱空输出覆盖 0 行带表头形态（0 行守卫）；测试补双形态 |
| 620 | 2026-10-29 | `e1f40105` | fix | fix(agent): 沙箱空输出判为结构化失败而非线程崩溃（拧紧#3 a8764623） |
| 621 | 2026-10-29 | `6460b7c1` | fix | fix(agent): S1 净化补非字符串字段——LLM 返回对象/列表序列化为字符串 |
| 622 | 2026-10-29 | `d9b31394` | build | build(backend): wheelhouse 自适应安装——非空纯离线、空走网络 |
| 623 | 2026-10-29 | `76382348` | fix | fix(security): postgresql-16-client 钉版升 16.14-r1（wolfi 最新；trivy 报 16.11-r0 四项 HIGH CVE-2026-14664/15741/15742/18408） |
| 624 | 2026-10-29 | `59dba411` | fix | fix(ci): 索引与 ORM 元数据对齐（workflow_runs/ORM index=True 16 列）；批次十四收尾——MonitorPage 签名剔 timestamp、三处预览轮询迁退避 hook、blob 回收、compose 日志轮转、CI 扫描阻断 |
| 625 | 2026-10-29 | `b1588fdf` | perf | perf+fix: 批次十~十四——认证边界(client_ip/门户限流/WS鉴权/错误脱敏)、运行时(chat同步化/向量快路径/共享客户端)、并发幂等(DAG取消/beat/CAS/版本重试/心跳)、索引迁移85、前端与部署加固(MonitorPage签名/预览轮询退避/blob回收/日志轮转/CI扫描阻断) |
| 626 | 2026-10-29 | `4d9f8601` | fix | fix(agent): 运行中任务误显「任务未通过」——结果块仅终态渲染 |
| 627 | 2026-10-29 | `8855a4f0` | fix | fix(ci): 批次九 CI 三根因——新测试独立子进程显式 import 算子注册；utility/regressions 用例改工作区导出口径；production-integration 裸进程 env 补 ANNOTATOR_SERVICE_SECRET |
| 628 | 2026-10-29 | `08a9446f` | fix | fix(security): 批次九算子执行面收口——AST 求值器/路径边界/出站 SSRF/密钥 fail-closed（A-01/A-04/A-05/A-02） |
| 629 | 2026-10-29 | `1b00f310` | — | ui(topnav): 分段控件缩小（42×30 → 32×24，字号/图标同步） |
| 630 | 2026-10-29 | `114a0caf` | — | ui(topnav): 语言/主题三钮改分段控件——统一尺寸无缝相连 |
| 631 | 2026-10-29 | `bf5bbec8` | — | ui(topnav): 修复导航绝对居中后用户区缩到左侧 |
| 632 | 2026-10-29 | `9e961c57` | — | ui(topnav): 五视图主导航相对视口绝对居中 |
| 633 | 2026-10-29 | `dbc0f7e3` | revert | revert(backend): Dockerfile 依赖安装回退 wheelhouse 优先+网络兜底形态——--no-index 完全离线要求 wheelhouse 全量跟进且 gitignore 不入库，CI/安装包链路不可复现；retries/resume/timeout 本就是大包下载停滞的对症参数 |
| 634 | 2026-10-28 | `c69dd766` | build | build(backend): 依赖安装改完全离线（--no-index + wheelhouse） |
| 635 | 2026-10-28 | `8256598a` | fix | fix(agent): S1 报告入口净化——超长字段不再整单拒收（273368c1） |
| 636 | 2026-10-28 | `380d14bc` | fix | fix(security): annotator vite 8.2.4（CVE-2026-112942）；wolfi-base digest 刷新至 31cfe087（ca-certificates/brotli CVE，四 Dockerfile+合同+钉同步） |
| 637 | 2026-10-28 | `481ec535` | test | test(contracts): setuptools 版本钉同步 84.1.0（随 GHSA-xmj3-9gf7-h52w 修复升级） |
| 638 | 2026-10-28 | `7301a7a6` | fix | fix(security): gitleaks 豁免演示资源 ID 注释×2；setuptools 84.1.0（GHSA-xmj3-9gf7-h52w）；vite 8.2.4 + follow-redirects 升级清零 high 审计 |
| 639 | 2026-10-28 | `c5fb76a0` | fix | fix(e2e): week16 集群治理标题收窄 h2.v2-pt（v2 页头与卡片同名双 heading）；model-inference lifecycle 标注 test.fixme 待按 ModelLibraryPage v2 新 UI 重写 |
| 640 | 2026-10-28 | `726c1d42` | feat | feat(agent): 向导补测试集/搜索轮数 + 双启动按钮 + 终态人性化说明 |
| 641 | 2026-10-28 | `52607b78` | fix | fix(e2e): 登录账号维度限流容量可配（LOGIN_ACCOUNT_RATE_LIMIT_CAPACITY，默认10不变）+ webServer 注入 100；同步 admin-v2 spec 的详情按钮文案（6ee9431e 去掉了 › 后缀） |
| 642 | 2026-10-28 | `d22d921c` | feat | feat(agent): 运行档案改流式控制台 + 顶栏死搜索框移除 |
| 643 | 2026-10-28 | `20fef604` | fix | fix(ci): 标准回归段显式置空 REDIS_EVENTS_URL——顶层为 Week12 栈设的值泄漏进本地后端，Linux DNS 25s 失败超时的订阅重连风暴拖慢事件循环 |
| 644 | 2026-10-28 | `24acdcb5` | fix | fix(e2e): 标准回归段 baseURL 只在栈模式用外部地址 + 该步显式注入引导口令 + 空 REDIS_EVENTS_URL 不起订阅（三处连带修复 Chromium 全挂） |
| 645 | 2026-10-27 | `a49a1cb0` | fix | fix(e2e): 标准 e2e 端口与 Week12 栈错开（5177/8010）+ 按实际地址注入前端 origin 别名——ready 探测曾被同端口栈劫持，登录全量被 CORS_ORIGIN_FORBIDDEN 拒 |
| 646 | 2026-10-27 | `6ee9431e` | refactor | refactor(agent): 任务详情页四项体验打磨 |
| 647 | 2026-10-27 | `84ce8527` | feat | feat(agent): 运行档案逐阶段落实质产物 + S3 行数错位根因修复 |
| 648 | 2026-10-27 | `3d649506` | ci | ci: production-integration celery 启动死亡自动重拉一次（runner 环境抖动）+ services 镜像 digest 固定 |
| 649 | 2026-10-27 | `e95b051a` | fix | fix(frontend): 时区渲染收口——门户/公告管理/审计日志统一走 UTC 解析 |
| 650 | 2026-10-27 | `3cf95816` | feat | feat(agent): 任务删除 + 详情页信息扩充 + 执行器崩溃尸检持久化 |
| 651 | 2026-10-27 | `fe1d1955` | fix | fix(layout): 任务详情页侧栏误高亮「知识中心」 |
| 652 | 2026-10-27 | `0ee05011` | fix | fix(config): admin_initial_password 显式 validation_alias ML_PLATFORM_ADMIN_INITIAL_PASSWORD（字段默认 env 名不匹配曾致 CI 净栈引导失败）+ 解析契约测试 |
| 653 | 2026-10-27 | `fa8097a1` | fix | fix(ci): experiment-integration 与 security-release 净栈补 ML_PLATFORM_ADMIN_INITIAL_PASSWORD（fail-closed 引导需口令） |
| 654 | 2026-10-27 | `7ab6847c` | docs | docs(plan): 批次四~八进度与问题区更新（性能/留痕/口令策略；本地库漂移两问题的诊断与修复记录） |
| 655 | 2026-10-27 | `9c307519` | feat | feat(auth): 注册口令 3/4 类组合策略（前后端+审计）；初始管理员口令改环境注入 fail-closed（compose/CI/installer 接线） |
| 656 | 2026-10-27 | `f9952874` | chore | chore(backend): 吞异常留痕批次——pass-only 存量补日志（检索退化/终态收尾 warning、环境回退与清理 debug）+ 收紧裸 except |
| 657 | 2026-10-27 | `5ba7daea` | perf | perf(frontend): useAdaptivePolling 空闲退避接线 6 处轮询；401 改保留原路由回跳并防开放重定向 |
| 658 | 2026-10-27 | `5657507c` | perf | perf(backend): readiness 探测并行化+脚本头缓存、Redis 事件桥退避自愈、dashboard 统计下推+5s TTL 缓存 |
| 659 | 2026-10-27 | `a01cb7eb` | test | test/infra: 迁移头单一来源 + v2 增量面浏览器 e2e + 本地 e2e 自洽 |
| 660 | 2026-10-27 | `917d8842` | ci | ci: Week 11-12 verification job 更名 Security & release verification |
| 661 | 2026-10-27 | `919026fe` | docs | docs(plan): 固化代码层审计 P1/P2 优化路线（P0 已完成于 359bd04b） |
| 662 | 2026-10-27 | `359bd04b` | perf | perf(backend): AgentRun 陈旧恢复/项目列表 N+1/预览快路径/LLM 连接复用 |
| 663 | 2026-10-27 | `589f1953` | fix | fix(frontend): AgentRunArchivePanel 本地导出列表触发 react-router 门禁 |
| 664 | 2026-10-27 | `5c7f58c9` | fix | fix(acceptance): 升级夹具/证据清单迁移头 20261023_82 → 20261026_83 |
| 665 | 2026-10-27 | `98f90a8c` | fix | fix(migrations): 83 播种 UUID 绑定崩溃致 CI 全线失败 + 头版本常量跟进 |
| 666 | 2026-10-26 | `528cad75` | chore | chore: 更新 .idea 项目文件名配置 |
| 667 | 2026-10-26 | `6b510a72` | docs | docs(plan): 补记智能体中心任务列表重构与 486ea7f9 根因修复 |
| 668 | 2026-10-26 | `2559ce30` | fix | fix(agent): 任务列表交互重构 + 486ea7f9 报错根因修复 |
| 669 | 2026-10-26 | `88ca6cbe` | refactor | refactor(admin): 「系统设置」改名「平台状态」——名实相符（页面为只读健康展示） |
| 670 | 2026-10-26 | `00375585` | docs | docs(plan): 补记系统设置真实数据化批次 |
| 671 | 2026-10-26 | `14aac67a` | fix | fix(test): SystemSettingsPage 测试类型修正（构建门禁） |
| 672 | 2026-10-26 | `7c8da4be` | fix | fix(admin): 系统设置接通真实健康数据（原两接口 404 五行显示 —） |
| 673 | 2026-10-26 | `16d932ba` | docs | docs(plan): 补记系统管理落地页与审计日志修复批次 |
| 674 | 2026-10-26 | `d2502c13` | fix | fix(admin): 系统管理默认落地用户管理；审计日志接通真实端点 |
| 675 | 2026-10-26 | `8952d886` | feat | feat(portal/admin): 门户公告真实数据化、系统管理去重与「大模型管理」改名 |
| 676 | 2026-10-26 | `ba13390f` | chore | chore: 清理过期文档与临时文件，交付文档门禁移除 Week-10 状态钉腿 |
| 677 | 2026-10-26 | `28cc09a9` | fix | fix(ci): acceptance shell scripts CRLF to LF for Linux bash |
| 678 | 2026-10-26 | `6e3a61ca` | fix | fix(ci): react-router 安全门禁误报修复——裸导出列表+action 属性名触发扫描器 |
| 679 | 2026-10-26 | `e71e4016` | fix | fix(ci): run_upgrade_fixture.sh --target 同步到迁移 head 20261023_82 |
| 680 | 2026-10-26 | `62068836` | fix | fix(ui): 主内容区居中显示（max-width 1320px + margin auto） |
| 681 | 2026-10-26 | `fa6f260a` | — | polish(ui): 发布级三项——门户全宽/字体加大加粗/图标正式化 |
| 682 | 2026-10-26 | `eb1dc073` | feat | feat(ui): 逐步确认模式补齐放行按钮——waiting_guidance 状态下可继续执行 |
| 683 | 2026-10-26 | `c439648a` | fix | fix(ui): 智能体中心去「高级配置」按钮 + 去重复的向导步骤条 |
| 684 | 2026-10-26 | `4ebf5660` | fix | fix(ui): 智能体中心三项修正——去pagehead描述/删KPI死码/侧栏点击切换tab |
| 685 | 2026-10-26 | `fd3b9f37` | fix | fix(ui): 正式化七项修正——门户去侧栏/去NEW/去环境chip/数据计数/覆盖图例/向导改名/智能体中心页面化 |
| 686 | 2026-10-24 | `4131064d` | fix | fix: 浅色模式字体对比度 + CI test_suite_manifest 无主校验失败 |
| 687 | 2026-10-24 | `7ae698fc` | feat | feat(ui): 正规化设计系统——设计令牌双主题+i18n 中英完全齐平 |
| 688 | 2026-10-24 | `603900d8` | — | polish(ui): 平台正式化——全 v2 页面去除装饰性 emoji 与冗余说明 |
| 689 | 2026-10-24 | `55cb4c7a` | feat | feat(agent): 任务档案补设计稿两块——轮次关键产物表 + 注入的经验（L2）面板 |
| 690 | 2026-10-23 | `70a67cbb` | fix | fix(ui): 智能体中心侧栏去重+门户侧栏清理+sp2 脚本预览 |
| 691 | 2026-10-23 | `4da4800f` | feat | feat(ui): 全视图侧栏对齐预览稿——系统管理补3页+算法/基础设施/门户分组重排 |
| 692 | 2026-10-23 | `971867d2` | fix | fix(ui): 补齐预览稿 12 个缺失 CSS 类——向导组件样式根因修复 |
| 693 | 2026-10-23 | `80be6a69` | fix | fix(ui): v2-shell.css 提升到主入口——修复 CSS 代码分割导致 v2 样式不生效 |
| 694 | 2026-10-23 | `21be0705` | feat | feat(ui): v2 深色适配提升到全局——所有视图所有页面一步到位 |
| 695 | 2026-10-23 | `3bdd801b` | feat | feat(ui): P3-2 基础设施七页 + 系统管理用户管理页 v2 化——全平台视觉统一收官 |
| 696 | 2026-10-23 | `f5963876` | feat | feat(ui): P3-1 算法平台四核心页 v2 化——V2PageFrame 壳 + antd 深色适配 |
| 697 | 2026-10-23 | `5d0baa18` | feat | feat(ui): P4 侧栏计数徽标——数据集/智能体任务/运行中建模实时计数 |
| 698 | 2026-10-23 | `63d913ae` | feat | feat(ui): P2 提示词模板页 + 知识中心内嵌智能体中心 |
| 699 | 2026-10-23 | `a1cdde76` | feat | feat(ui): 任务档案页服务化操作流——固化配方→选部署→草稿冒烟→批准发布 |
| 700 | 2026-10-23 | `ed84719f` | feat | feat(agent): S5 服务化 API + 向导第 5 步三卡——智能体中心功能面闭环 |
| 701 | 2026-10-23 | `43d774b7` | feat | feat(ui): 智能体中心补齐设计稿两块——任务档案优化总结面板 + 配方版本树/回滚 |
| 702 | 2026-10-23 | `457681a0` | feat | feat(agent): P1 智能体中心补齐——画像端点/验收固化配方/版本回滚 API + 向导 sp-1 增强 |
| 703 | 2026-10-23 | `4630f0ca` | feat | feat(agent): P0 三链打通——执行链/L2 经验注入/收尾蒸馏+报告（p2 4/4 绿） |
| 704 | 2026-10-23 | `00c58a76` | chore | chore: 删除 design-showcase 设计演示页面及相关静态资源 |
| 705 | 2026-10-23 | `d91c1954` | docs | docs(plan): 智能体中心设计稿重做入账（a86cf02c，迁移 head 20261023_82） |
| 706 | 2026-10-23 | `a86cf02c` | feat | feat(agent): 按设计稿重做智能体中心——五步向导/四 subtab/运行档案/任务创建 |
| 707 | 2026-10-23 | `b9dab75e` | feat | feat(ui): 大模型网关页 v2 外壳——pagehead/原生表格/部署徽标（CRUD/探测/表单逻辑保留） |
| 708 | 2026-10-23 | `988db256` | feat | feat(ui): 基础设施总览页 + 对话白名单工具写确认卡 |
| 709 | 2026-10-23 | `ec742138` | docs | docs(plan): 算法平台总览页 /algo 重绘上线入账（2345d225） |
| 710 | 2026-10-23 | `2345d225` | feat | feat(ui): 算法平台总览页（v2 首个内容页重绘）——KPI/模型版本/状态/算法覆盖 |
| 711 | 2026-10-23 | `a6bbdfaa` | docs | docs(plan): 建模向导深化入账（f2678c9f） |
| 712 | 2026-10-23 | `f2678c9f` | feat | feat(agent): 建模向导深化——四步可操作向导（选数据/定目标/选强度/提交建任务） |
| 713 | 2026-10-23 | `ab924d70` | docs | docs(plan): 智能体中心 runs/recipes API 接线入账 |
| 714 | 2026-10-23 | `c0eb45f9` | feat | feat(agent): 智能体中心专属 API + 页面接真数据——Agent 运行列表与配方库元数据 |
| 715 | 2026-10-23 | `4bb2750e` | docs | docs(plan): P2 真实收敛验证入账——拧紧 1 次收敛+评审识破泄漏，电焊小样本压力行为符合设计 |
| 716 | 2026-10-23 | `4bc19944` | fix | fix(agent): run_s2 补 max_tokens=8000——真实 P2 验证暴露的脚本 JSON 截断 |
| 717 | 2026-10-23 | `4e659954` | docs | docs(plan): v2 壳层上线/迁移81/DeepSeek连通/A'根治四项收口入账 |
| 718 | 2026-10-23 | `0c36c77b` | feat | feat(ui): 平台改版 v2 壳层——五视图顶部导航+视图专属侧栏+门户首页+智能体中心 |
| 719 | 2026-10-23 | `d437ec35` | fix | fix(db): 补齐 75-80 批次审计时间戳缺失的 server_default（迁移 20261023_81） |
| 720 | 2026-10-23 | `de127f65` | chore | chore(security-hygiene): 根治 Mimosa 写入门禁 8 处误报 |
| 721 | 2026-10-23 | `83b002fd` | docs | docs(plan): 头注同步新主线与归档指向 |
| 722 | 2026-10-23 | `f7ea100d` | docs | docs(plan): 开发计划瘦身重构——历史完成工作整体归档，正文只留智能体主线与未完成项 |
| 723 | 2026-10-23 | `37b82c39` | docs | docs(plan): AutoML Agent 专项全景章节（计划/进度/问题/后续）+ 总览行精简重构 |
| 724 | 2026-10-23 | `e63f49ca` | feat | feat(ui): 侧栏改版五视图骨架（门户/算法平台/智能体中心/基础设施/系统管理） |
| 725 | 2026-10-23 | `26479983` | fix | fix(agent): 真实数据 S1 验证暴露的三处修复——全 NaN 列 MI 崩溃/JSON 截断/domain 过长 |
| 726 | 2026-10-23 | `18a5083b` | feat | feat(agent): 知识中心前端页 + 知识中心 API（改版落地第一页） |
| 727 | 2026-10-23 | `deffecad` | feat | feat(agent): P5/P6 接线层——提示词模板 API + ChatTools 入口 + 投影分块索引 |
| 728 | 2026-10-23 | `04029fbe` | feat | feat(agent): P6 统一知识中心 + ChatTools——P1-P6 代码面全部完成（六相位 21 模块全绿） |
| 729 | 2026-10-23 | `6128b237` | feat | feat(agent): P5 向导 UserGuidance + 优化总结报告（--phase p5 2/2 绿） |
| 730 | 2026-10-23 | `26d67aff` | feat | feat(agent): P4 有界 RSI——技能修订提案/回归验证/分级审批/版本回滚（--phase p4 1/1 绿） |
| 731 | 2026-10-22 | `28ff18d3` | feat | feat(agent): P3 收尾 A3.3 S5 服务化——draft 语义/dry_run 冒烟零回流/互斥（--phase p3 5/5 绿） |
| 732 | 2026-10-22 | `87b2d05e` | docs | docs(plan): P3 上半收口登记（A3.1+A3.2 完成；S5 进行中；算子接线待 Mimosa 审计裁决） |
| 733 | 2026-10-22 | `6ef58cfa` | feat | feat(agent): P3 上半 A3.1+A3.2——配方/经验库/换模跟随/配方门禁（--phase p3 4/4 绿） |
| 734 | 2026-10-22 | `cdda7aef` | feat | feat(agent): P2 S2 沙箱+Agent Runner+S4 双门（A2.1-A2.3，--phase p2 3/3 绿） |
| 735 | 2026-10-22 | `f4c79b7e` | feat | feat(agent): P1 前端大模型网关页（档案 CRUD/掩码/连通性测试） |
| 736 | 2026-10-22 | `6f5d8610` | feat | feat(agent): P1 LLM 网关 + 画像工具 + 三契约（A1.1-A1.5，--phase p1 5/5 绿） |
| 737 | 2026-10-22 | `04f7b197` | docs | docs(agent): 方案 v0.9 全面评审修订 + AutoML Agent 实施计划 P1-P6 |
| 738 | 2026-10-22 | `2c45bb3d` | feat | feat(design): 方案 v0.8 经验库与知识库合并为统一知识中心 |
| 739 | 2026-10-22 | `ee7457cf` | feat | feat(design): 方案 v0.7 知识库配置化 + 知识/迭代/对话三大组件打通 |
| 740 | 2026-10-22 | `384fdf2d` | fix | fix(tests): api_runs latest 断言在 Windows 时钟粒度下 ties 致 flaky——_make_run 按序号显式拉开 started_at |
| 741 | 2026-10-22 | `aca82202` | docs | docs(plan): Week 17-20 待定让位，AutoML Agent 智能体方案主导后续开发 |
| 742 | 2026-10-22 | `2704e988` | feat | feat(design): 方案 v0.6 复用/再迭代总结报告 + 大模型网关 + 对话操作边界 |
| 743 | 2026-10-21 | `e920ca94` | feat | feat(design): 方案 v0.5 S5 服务化输出 + 预览同步 |
| 744 | 2026-10-21 | `2ce6da73` | docs | docs(design): 前端预览 v2——内容全面充实，接近正式平台质感 |
| 745 | 2026-10-21 | `485bdefe` | docs | docs(design): 平台改版前端静态预览——三大中心拆分 + 智能体向导 |
| 746 | 2026-10-21 | `0df27245` | docs | docs(plan): 自动建模流水线 v0.4——向导式编辑能力（用户步骤级引导） |
| 747 | 2026-10-21 | `264bb71c` | docs | docs(plan): 自动建模流水线 v0.3——三级经验体系 + 有界 RSI 技能演进 |
| 748 | 2026-10-21 | `1a48e85e` | docs | docs(plan): 自动建模流水线方案 v0.2——通用场景 + 纯自我纠错 + Skill 化智能体 |
| 749 | 2026-10-21 | `0f2a044e` | docs | docs(plan): 大模型驱动自动建模流水线技术方案（AutoML Agent） |
| 750 | 2026-10-21 | `686f6dae` | fix | fix(demo-loop): 目标列自动填充修复——页面映射丢字段 + 扁平 output_schema 兼容 |
| 751 | 2026-10-21 | `a160ff12` | feat | feat(scripts): 电焊测试脚本新增 --errors 模式（调用至命中 N 条报错行） |
| 752 | 2026-10-21 | `48d4aaae` | feat | feat(scripts): 新增工作流 API 连通性测试脚本并移除旧闭环调用脚本 |
| 753 | 2026-10-21 | `38b86d2b` | feat | feat(scripts): 电焊/拧紧编排 API 调用测试脚本（特征对齐+效果断言+大屏同步校验） |
| 754 | 2026-10-20 | `5dc00fb6` | docs | docs(development_plan): r17 终验六 job 全绿，Release 20261020-r17 发布记录回填 |
| 755 | 2026-10-20 | `f7c14ebe` | fix | fix(marketplace): 操作列按钮允许换行，修复自定义 API 删除按钮被裁剪 |
| 756 | 2026-10-20 | `28d2a615` | feat | feat(loop): 告警管理员阈值节流 + 修复条件分支空分支未跳过的执行器缺陷 |
| 757 | 2026-10-20 | `828851bb` | fix | fix(showcase): 实时轮询移入 Web Worker，消除后台标签节流导致的大屏落后 |
| 758 | 2026-10-20 | `820d7016` | perf | perf(demo-loop): 逐行推理间隔 50ms 改 100ms |
| 759 | 2026-10-20 | `50bed0bb` | docs | docs(plan): 记录电焊闭环编排任务建组与调用验证 |
| 760 | 2026-10-20 | `e314e3cb` | perf | perf(sync): 推理间隔 50ms；大屏改串行自调度轮询保证与推理进度一致 |
| 761 | 2026-10-20 | `c4b261a2` | docs | docs(development_plan): r17 记录更新（manifest/tag 绑定 8f70709，NUMBA_CACHE_DIR 修复回填） |
| 762 | 2026-10-20 | `8f707091` | fix | fix(infra): backend/worker 容器显式设置 NUMBA_CACHE_DIR |
| 763 | 2026-10-20 | `c19476f4` | perf | perf(demo-loop): 逐行推理间隔 240ms 改 10ms |
| 764 | 2026-10-20 | `a96570c2` | feat | feat(scripts): 新增工作流编排 API 测试脚本（按工作流精确匹配已发布编排 API） |
| 765 | 2026-10-20 | `e981933f` | fix | fix(showcase): 阈值监测文案改用告警阈值，与重训进度环分离 |
| 766 | 2026-10-20 | `060288f8` | fix | fix(demo-loop): 正确数据独立收集+缓冲持久化+automl 派发竞态+标签区推理输出 |
| 767 | 2026-10-20 | `147df1ec` | feat | feat(showcase): 阈值监测文案跟随配置动态显示 |
| 768 | 2026-10-20 | `40cee7c3` | docs | docs(development_plan): r17 门禁记录更新（test_13 noscore 修复回填，二跑 celery 待三跑观察） |
| 769 | 2026-10-20 | `376e2a41` | test | test(models): test_13 期望列表补上 noscore 条目 |
| 770 | 2026-10-20 | `cd542b44` | docs | docs(development_plan): r17 记录更新（manifest/tag 绑定 0b3173d，渲染循环修复回填） |
| 771 | 2026-10-20 | `0b3173d4` | fix | fix(loop): 闭环配置弹窗渲染循环——特征工程算子 effect 死循环致 CI 前端套件卡死 |
| 772 | 2026-10-20 | `fe5a156a` | feat | feat(loop): 拧紧示例脚本同步算子新行为 + 闭环算子模式剔除列同步生效 |
| 773 | 2026-10-20 | `3d8c915c` | feat | feat(workspace): 拧紧特征工程剔除列参数改为多选列下拉 |
| 774 | 2026-10-20 | `da567681` | docs | docs(plan): WSL 内存上限微调 6GB→8GB |
| 775 | 2026-10-20 | `b22fd107` | docs | docs(plan): 记录 2026-10-20 平台超时环境事件根治（kind 集群删除 + WSL 内存 10GB→6GB） |
| 776 | 2026-10-20 | `b557a065` | fix | fix(automl): 分析报告大数值集挂死——silhouette/置换重要性确定性抽样 |
| 777 | 2026-10-20 | `a1debfec` | feat | feat(models): 模型库与模型下拉统一命名为项目名称-实验名称-算法名称 |
| 778 | 2026-10-20 | `3b65675f` | fix | fix(datasets): 模型制品下拉仅列 joblib 并剔除已删自动建模任务的孤儿工件 |
| 779 | 2026-10-20 | `c7032ba3` | docs | docs(development_plan): r17 重打包发布记录（manifest 绑定 fc01ee2，r16 未发布归档作废并入） |
| 780 | 2026-10-20 | `fc01ee21` | docs | docs(packaging): README-UBUNTU 升为 r17（安装/升级示例、r16→r17 变更条目） |
| 781 | 2026-10-20 | `5d2d20fe` | feat | feat(operators): 拧紧特征工程默认剔除泄漏判定列 + 缺失填充策略（单轴行保留） |
| 782 | 2026-10-20 | `bdf0e612` | feat | feat(workspace): 评估结果可视化预览——刷新恢复历史节点结果、评估节点可开结果抽屉、指标中文化 |
| 783 | 2026-10-20 | `56da8b8c` | docs | docs(development_plan): r16 记录更新（manifest/tag 绑定 d541cfb，迁移头硬编码修复回填） |
| 784 | 2026-10-20 | `d541cfb5` | fix | fix(engine): 完成载荷 metrics 端口值优先，评估节点指标不再被空运行级指标覆盖 |
| 785 | 2026-10-20 | `41d1c741` | test | test(backend): 迁移头预期常量 71→72（同步 20261019_72 迁移） |
| 786 | 2026-10-20 | `f63e2ab8` | fix | fix(operators): XGBoost/LightGBM 工件特征名注入兼容（只读 property 崩溃修复） |
| 787 | 2026-10-20 | `ab64d5dc` | fix | fix(operators): 模型测试工作流 ONNX 工件可读报错 + 评估算子按模型特征列对齐 |
| 788 | 2026-10-20 | `acae070c` | feat | feat(loop): 大屏右上角改实时故障率（报错回流/已推理总数） |
| 789 | 2026-10-20 | `980e1f46` | chore | chore(gate): demo_loop docstring 去除 spot-weld 禁止词引用（修复 test_genericization_contract） |
| 790 | 2026-10-20 | `1f217541` | fix | fix(loop): 闭环回放单行调用失败不再终止整个闭环 |
| 791 | 2026-10-20 | `6211f53c` | docs | docs(development_plan): r16 记录更新（manifest/tag 绑定 e158d99，三跑 demo_loop 测试缺陷修复回填） |
| 792 | 2026-10-20 | `e158d997` | test | test(backend): demo_loop 测试适配 FK/迁移头/共享工件隔离，同步迁移头常量至 20261019_72 |
| 793 | 2026-10-19 | `9031eb2b` | feat | feat(loop): 选择部署后目标列自动填充模型 label 列（覆盖新建场景） |
| 794 | 2026-10-19 | `179acca8` | feat | feat(loop): 收集比例去括号、报错数据集默认参与重训、目标列默认模型 label 列 |
| 795 | 2026-10-19 | `542acd70` | feat | feat(loop): operator 模式改为直接选「特征工程」类别算子，不再依赖工作流节点 |
| 796 | 2026-10-19 | `b5564184` | docs | docs(development_plan): r16 记录更新（manifest/tag 绑定 7e8706a，二轮 windows 抖动修复回填） |
| 797 | 2026-10-19 | `7e8706a6` | test | test(frontend): 编排页新建服务图 dialog 等待放宽至 3s |
| 798 | 2026-10-19 | `0ff8a5d8` | fix | fix(loop): 修复特征工程节点下拉恒为空——apiGet 已解包响应体，去掉多余 .data 层 |
| 799 | 2026-10-19 | `a2411bed` | fix | fix(loop): 特征工程算子选择严格限定「特征工程」类别 |
| 800 | 2026-10-19 | `93f43b4b` | docs | docs(development_plan): r16 记录更新（manifest/tag 绑定 c04f359，首跑预览用例契约修复回填） |
| 801 | 2026-10-19 | `79802b6b` | feat | feat(loop): 演示闭环特征工程方式三选一——内置点焊桥/工作流算子节点/Python 脚本 |
| 802 | 2026-10-19 | `c04f3599` | test | test(frontend): 数据集预览用例对齐 limit=200 截断契约 |
| 803 | 2026-10-19 | `9e35cba9` | docs | docs(development_plan): r16 重打包发布记录（manifest 绑定 ace6d41，归档核验通过） |
| 804 | 2026-10-19 | `ace6d415` | docs | docs(packaging): README-UBUNTU 升为 r16（安装/升级示例、迁移 head 20261015_71、r15→r16 变更条目） |
| 805 | 2026-10-19 | `53a55069` | docs | docs: 补充数据集下载文件名修复的台账条目 |
| 806 | 2026-10-19 | `edfdcfaa` | fix | fix(data): 下载数据集使用原始文件名，支持中文文件名 |
| 807 | 2026-10-19 | `f4cf76fa` | fix | fix(data): CSV 导出前置 UTF-8 BOM，修复 Excel 打开中文乱码 |
| 808 | 2026-10-19 | `72de1aef` | fix | fix(data): 预览截断 500 行 + CSV 导出流式化，修复大数据集预览/下载 OOM 崩溃 |
| 809 | 2026-10-19 | `ebb6379e` | perf | perf(workflow): 节点完成载荷截断至前 20 行，修复大 CSV 运行十几分钟的根因 |
| 810 | 2026-10-19 | `c3b7080a` | fix | fix(workflow): 终止按钮落库终态 + 修复跨工作流运行状态泄漏，支持活动运行恢复 |
| 811 | 2026-10-19 | `ec589ee3` | fix | fix(workflow): 节点默认超时 300→1800 秒，避免大 CSV 导入被节点超时杀死 |
| 812 | 2026-10-19 | `a1edf38f` | fix | fix(operators): 拧紧特征工程兼容中文注释表头，修复 python_script venv 卷引导与 pandas 版本漂移 |
| 813 | 2026-10-19 | `4ab91322` | feat | feat(operators): 新增「闭环自动化」算子分类收纳闭环编排算子，拧紧特征工程参数中英双语 |
| 814 | 2026-10-19 | `34848b72` | feat | feat(data-upload): 上传按钮实时显示进度百分比与解析中状态 |
| 815 | 2026-10-19 | `8751fb0e` | fix | fix(data-upload): frontend 内嵌 nginx 补 client_max_body_size 与代理超时，修复 413 拦截大文件上传 |
| 816 | 2026-10-19 | `1c1a59d4` | fix | fix(data-upload): 大文件上传放宽超时并透出真实错误（数据管理/数据浏览页） |
| 817 | 2026-10-19 | `ec891c23` | fix | fix(ci): python_script venv 模式默认改为解释器模式并显式注入 compose，修复泛化契约与 manifest 登记 |
| 818 | 2026-10-19 | `3dc299fb` | feat | feat(python-script): 示例下拉增加「不使用示例」空白选项，支持恢复当前脚本 |
| 819 | 2026-10-19 | `07b58486` | feat | feat(python-script): 算子内置点焊/拧紧特征工程示例脚本，编辑器下拉插入 |
| 820 | 2026-10-19 | `2672603f` | feat | feat(auto-feature-engineering): 特征列下拉多选限定处理范围，参数标签中英双语 |
| 821 | 2026-10-19 | `9c1aac3c` | chore | chore: 拧紧数据双轴判定与最终判定矛盾异常提取脚本 |
| 822 | 2026-10-19 | `02f7ac80` | feat | feat(python-script): 模板升级为正规脚本样式（import/函数/主守卫），runner 注入 __name__ |
| 823 | 2026-10-19 | `cb72b4f7` | feat | feat(workspace): 脚本模板伪代码化、分类改名、算子悬停说明中英文适配 |
| 824 | 2026-10-19 | `d695d624` | feat | feat(python-script): 自动安装开关、编辑弹窗与固定输入/输出接口模板校验 |
| 825 | 2026-10-19 | `0612edc7` | feat | feat(python-script): 子进程隔离执行 + import 依赖自动安装（持久化 venv 卷） |
| 826 | 2026-10-19 | `9310634d` | feat | feat(workflow): 新增拧紧特征工程算子，点焊/拧紧归入特征工程类别 |
| 827 | 2026-10-18 | `a156d1a6` | feat | feat(automl): MLP 关闭早停修复小数据 trial 全灭，聚类预览图表化与轴标签 |
| 828 | 2026-10-17 | `caecd7ea` | fix | fix(demo-showcase): 特征工程节点改中性文案，去掉写死的 73 特征 |
| 829 | 2026-10-17 | `941b9c1f` | fix | fix(demo-showcase): 重训阈值圆形节点左右连线贴合圆边 |
| 830 | 2026-10-17 | `4471faea` | chore | chore: 台账更新、闭环配置字段读取修复与 IDE 配置 |
| 831 | 2026-10-17 | `0a258177` | feat | feat(automl): 新增 MLP 家族并按搜索强度缩放搜索空间 |
| 832 | 2026-10-17 | `25f92213` | feat | feat(clustering): 弱监督新增 UMAP+HDBSCAN 密度聚类路线 |
| 833 | 2026-10-17 | `60220e39` | chore | chore(docs): 备份闭环演示大屏重排前的原始版式 |
| 834 | 2026-10-17 | `d6487b22` | feat | feat(demo-showcase): 大屏重排为双排蛇形布局，消除节点与连线遮挡 |
| 835 | 2026-10-16 | `db989622` | feat | feat(knowledge-graph): 入库上限放开为不限量；图谱页改总览+搜索+邻域浏览模式 |
| 836 | 2026-10-15 | `624c96bf` | feat | feat(demo-showcase): 大屏实时轮询间隔 100ms 改为 20ms |
| 837 | 2026-10-15 | `52bd9cfc` | fix | fix(annotation): 已过发布门任务允许补建预览，修复闭环审核任务预览 409 |
| 838 | 2026-10-15 | `ea6057ec` | feat | feat(scripts): 调用脚本按发布特征清单对齐输入行，缺失特征明确报错 |
| 839 | 2026-10-15 | `b5bb2fb0` | fix | fix(demo-loop): 审核任务数据增长后取消重建以纳入全部收集样本 |
| 840 | 2026-10-15 | `659099ea` | docs | docs(features): 特征字段说明精简为短语描述 |
| 841 | 2026-10-15 | `1cad542e` | fix | fix(docs): 特征字段说明 CSV 改为 UTF-8 BOM，修复 Excel 中文乱码 |
| 842 | 2026-10-15 | `3ddd5ec0` | docs | docs(features): 生成点焊73维特征工程字段说明（字段解释文件格式） |
| 843 | 2026-10-15 | `34b2d271` | docs | docs(development_plan): r15 门禁终验六 job 全绿，Release 20261014-r15 发布记录回填 |
| 844 | 2026-10-15 | `4d973813` | docs | docs(development_plan): r15 记录更新（manifest/tag 绑定 56f5590，七轮门禁迭代回填） |
| 845 | 2026-10-15 | `56f55902` | test | test(e2e): 来源训练模型下拉改用 getByText 点可见项 |
| 846 | 2026-10-15 | `7529758e` | fix | fix(demo-loop): 复核标签全输出可选与保存修复；正确数据按比例收集；字段解释复用 |
| 847 | 2026-10-15 | `f9a93ebf` | docs | docs(development_plan): r15 记录更新（manifest/tag 绑定 ceeb860，五轮门禁迭代回填） |
| 848 | 2026-10-15 | `ceeb8605` | fix | fix(models): platform_apis 计数列与 20261015_70 迁移对齐（nullable=False + server_default 0） |
| 849 | 2026-10-15 | `0717ed1d` | fix | fix(showcase): 编排 API 实时入口按钮与加载等待修正 |
| 850 | 2026-10-15 | `af27657e` | docs | docs(development_plan): r15 记录更新（manifest/tag 绑定 0fedd73，门禁三轮迭代回填） |
| 851 | 2026-10-15 | `0fedd737` | test | test(e2e): 生产发布生命周期用例适配来源训练模型下拉 |
| 852 | 2026-10-15 | `3722a772` | feat | feat(showcase): 编排 API 实时大屏数据源 + Python 调用脚本 |
| 853 | 2026-10-15 | `242ea09f` | docs | docs(development_plan): r15 记录更新为最终包（manifest 7886882，前端全量套件绿） |
| 854 | 2026-10-15 | `78868827` | test | test(frontend): themeContext 断言同步明亮默认，补存档偏好优先用例 |
| 855 | 2026-10-14 | `de57eb1d` | docs | docs(closed-loop): 新环境重演方案A/B并更新操作手册 |
| 856 | 2026-10-14 | `299cad80` | docs | docs(development_plan): r15 重打包记录更新（manifest 绑定 a88f2b2，首跑 CI 测试缺陷已修） |
| 857 | 2026-10-14 | `a88f2b2d` | test | test(backend): 修复 API 市场/工作流版本测试的 CI 失败 |
| 858 | 2026-10-14 | `4fe8f4b9` | docs | docs(development_plan): r15 重打包发布记录（manifest 绑定 61e272b，归档核验通过） |
| 859 | 2026-10-14 | `61e272ba` | docs | docs(packaging): README-UBUNTU 升为 r15（安装/升级示例、迁移 head 20261014_69、r14→r15 变更条目） |
| 860 | 2026-10-14 | `28d12dcd` | feat | feat(frontend): 登录默认明亮主题（语言本就默认中文） |
| 861 | 2026-10-14 | `38042d8b` | fix | fix(models): 来源训练模型下拉去掉 model_path 过滤（闭环重训条目 path 为空被误滤） |
| 862 | 2026-10-14 | `a5a0e870` | docs | docs(development_plan): 记录删除护栏放宽为只拦活引用的后续与验证 |
| 863 | 2026-10-14 | `de9231f6` | fix | fix(models): 删除护栏只拦活引用，自动换模残留的 superseded 历史目标随删除清理 |
| 864 | 2026-10-14 | `3e893c46` | feat | feat(api-market): 全类型上线/下线按钮、predict 计入调用统计、模型行删除策略 |
| 865 | 2026-10-14 | `346e6517` | fix | fix(models): 发布运维 422 修复（StrictInt 拒收字符串分页）；来源训练模型改下拉；部署详情查看 |
| 866 | 2026-10-14 | `202fcaf8` | fix | fix(models): 删除护栏补判历史发布目标引用，已注册模型删除 500 改 409 级联 |
| 867 | 2026-10-14 | `1b2db515` | feat | feat(orchestration): 发布提取目标列元数据；字段解释随模型输出动态生成 |
| 868 | 2026-10-14 | `920dd42d` | feat | feat(frontend): 测试弹窗按 API 类型渲染响应字段解释 |
| 869 | 2026-10-14 | `9f0932b1` | fix | fix(frontend): 测试弹窗 Body 预填可发送请求体，修复模型 API Schema Mismatch |
| 870 | 2026-10-14 | `4d5a6626` | style | style(frontend): 测试弹窗调用示例固定高度滚动，请求体输入区增大 |
| 871 | 2026-10-14 | `1b2ade23` | fix | fix(frontend): 模型 API 调用示例兼容 {name,dtype} 特征清单；测试面板展示真实 HTTP 错误 |
| 872 | 2026-10-14 | `5f55974a` | fix | fix(api): API 市场列表接口补 request_schema/response_schema 字段 |
| 873 | 2026-10-14 | `18a7ecb5` | fix | fix(orchestration): apply_model 预测失败不再被掩蔽；编排 API 调用示例携带真实特征 |
| 874 | 2026-10-14 | `03cd79d7` | fix | fix(docker): 四个生产镜像统一 wheelhouse 安装并同步镜像安全合同 |
| 875 | 2026-10-14 | `120395e6` | fix | fix(docker): 生产镜像 pip 恢复默认索引，移除 aliyun 镜像源（test_ci_workflow 策略） |
| 876 | 2026-10-14 | `507a3707` | feat | feat(frontend): API 调用示例支持一键填入当前登录令牌 |
| 877 | 2026-10-14 | `8770a260` | docs | docs(plan): 记录项目删除二级确认与预构建部署链 |
| 878 | 2026-10-14 | `9e79be4e` | feat | feat(frontend): API 市场页中英文一致化并在测试弹窗提供调用示例 |
| 879 | 2026-10-14 | `35bc0acd` | feat | feat(frontend): 项目删除二次确认——逐字输入项目名称方可执行 |
| 880 | 2026-10-14 | `984ba572` | docs | docs(plan): 记录 PG 500 修复落地与线上复验 |
| 881 | 2026-10-14 | `036fc42c` | fix | fix(api): 模型统计改 Python 侧 best_score 排序修复 PG 必现 500 |
| 882 | 2026-10-14 | `2f8a317e` | docs | docs(plan): 记录平台全面测试证据与两项 PG 专属 500 发现 |
| 883 | 2026-10-14 | `7fea9768` | feat | feat(knowledge): 知识库支持 PDF/Word/Excel 上传解析；点焊标准法规入库建图 |
| 884 | 2026-10-14 | `1c8b3722` | fix | fix(tools): 迁移 head 常量同步 20261014_69（升级验收/证据清单/验收脚本） |
| 885 | 2026-10-14 | `b2cbefc2` | fix | fix(backend): 项目删除回收集群资源与存储文件，过滤脱钩数据集残留 |
| 886 | 2026-10-14 | `26f68cf3` | feat | feat(templates): 平台通用工作流模板（不依赖具体项目） |
| 887 | 2026-10-13 | `5e14d7c3` | docs | docs(development_plan): 回填 e2e 退役验证与 r14 GitHub Release 发布记录 |
| 888 | 2026-10-13 | `f4d67776` | test | test(e2e): 退役焊接质量模板浏览器用例——模板体系已随 f662881 退役，对齐套件口径 |
| 889 | 2026-10-13 | `e9248f80` | fix | fix(packaging): 修复 r13 安装脚本 PUBLIC_ORIGIN 前导空白剥离误删首字符导致合法 origin 全被拒绝 |
| 890 | 2026-10-13 | `1e8c44e0` | fix | fix(frontend): 恢复 csv_import 数据集制品下拉（91aef32 条件反转回归） |
| 891 | 2026-10-13 | `9579f530` | — | packaging: trim PUBLIC_ORIGIN whitespace and trailing slashes before validation |
| 892 | 2026-10-13 | `114e1a65` | fix | fix(test): test_07 作用域用例补注册模型版本种子对齐模型总数口径 |
| 893 | 2026-10-13 | `90642eba` | test | test(dashboard/templates): 对齐新口径——模型库条目纳入作用域清理；模板数断言退役焊接项 |
| 894 | 2026-10-13 | `7c9e5de3` | chore | chore(frontend): marked 依赖登记进 frontend/package.json（此前误装仓库根） |
| 895 | 2026-10-13 | `d7112ea5` | feat | feat(ux): 画布手册弹窗精简为方案A/B操作要点专版 |
| 896 | 2026-10-13 | `0fbae06e` | feat | feat(ux): 闭环自动化页新增「操作手册」弹窗按钮 |
| 897 | 2026-10-13 | `3b5f98b3` | — | packaging: 排除未跟踪的 wheelhouse 离线轮子目录(901MB,契约冲突的遗留实验) |
| 898 | 2026-10-13 | `df43bead` | docs | docs(development_plan): 记录侧边栏二次重排 |
| 899 | 2026-10-13 | `9abea5f0` | feat | feat(frontend): 菜单重排——集群平台五项(K8s/作业运行/Notebook/镜像目录/集群治理)上移独立分组,资源监控/计算资源/用户管理移至最下组 |
| 900 | 2026-10-13 | `a3e66696` | docs | docs(development_plan): 记录侧边栏 Week13-16 分组与 5173 热更新部署 |
| 901 | 2026-10-13 | `6e53f027` | fix | fix(dashboard): 模型总数改按注册模型版本统计，对齐模型库页 |
| 902 | 2026-10-13 | `5cdd852d` | feat | feat(frontend): 侧边栏将 Week13-16 集群平台五项(K8s/作业运行/Notebook/镜像目录/集群治理)独立分组 |
| 903 | 2026-10-13 | `82ebca1b` | fix | fix(dashboard): 工作台模型总数口径对齐模型库 |
| 904 | 2026-10-12 | `cafd20b8` | feat | feat(showcase): 数据流居中/粒子加大；预估准确率同步部署模型真实评分 |
| 905 | 2026-10-12 | `0cff4c25` | feat | feat(ux): 画布工具条三版可切换（?toolbar=a/b/c），用户确认保持图标极简版为默认 |
| 906 | 2026-10-12 | `5587eec4` | refactor | refactor(ux): 画布工具条精简——8 按钮压缩为 4 控件 |
| 907 | 2026-10-12 | `f1817507` | fix | fix(templates)+ux: 模板复制边映射修复（连线丢失）；画布工具条分组重排 |
| 908 | 2026-10-12 | `f6628816` | feat | feat(templates): 项目级工作流模板体系——去焊接硬编码模板，方案B存为模板可复用 |
| 909 | 2026-10-12 | `ef10c1b9` | refactor | refactor(operators): 下线无沙箱的 execute_python，工具分类仅保留沙箱版 Python 脚本 |
| 910 | 2026-10-12 | `3beaa1a4` | feat | feat(ux): 画布参数标签中文化（两级映射）；清理重跑方案A/B并同步手册 |
| 911 | 2026-10-12 | `91aef326` | feat | feat(ux): 闭环算子 ID 参数全部改下拉选择，普通用户不再手填 ID |
| 912 | 2026-10-12 | `b660495a` | docs | docs(development_plan): 补记 W11-12 verification 转绿的修复链 |
| 913 | 2026-10-12 | `aa7a5f7e` | docs | docs(development_plan): 记录全量 CI 六 job 全绿与 W11-12 验证转绿 |
| 914 | 2026-10-12 | `cafdb773` | docs | docs(manual): 演示操作文档最新版——对齐方案A/B实跑成果与最新系统行为 |
| 915 | 2026-10-12 | `96630f70` | fix | fix(security): 提交遗漏的前端锁文件修复(annotator source-map-js 1.2.2 + 删除过时 pnpm-lock) |
| 916 | 2026-10-11 | `f8a4b37e` | fix | fix(security): 刷新 wolfi python 安全 pin 到 3.11.17-r3/26.2.1-r4 修复 4 个 OS CVE |
| 917 | 2026-10-11 | `d5d9a39e` | docs | docs(ledger): 演示数据清理+方案A/B全流程浏览器实跑验收 |
| 918 | 2026-10-11 | `d7030606` | fix | fix(security): 升级 pyjwt/axios/vitest/source-map-js 修复安全门禁检出的依赖漏洞 |
| 919 | 2026-10-11 | `15ec1ab3` | perf | perf(acceptance): warm-inference 阈值与 core-read 对齐(300/800),CI runner 漂移下原 200/500 贴边必超 |
| 920 | 2026-10-11 | `597c556f` | docs | docs(development_plan): 记录全量 CI 触发结果与 W11-12 性能阈值待查项 |
| 921 | 2026-10-11 | `20007c67` | test | test(e2e): 移除临时 LOGIN-DEBUG 监听(request().body 在 CI Playwright 版本不存在) |
| 922 | 2026-10-11 | `f98c4779` | test | test(e2e): week13-15 spec 标注需本地 kind 集群(CI 无 kind 自动跳过),登录后加渲染稳定等待 |
| 923 | 2026-10-11 | `d7d4e6a1` | test | test(e2e): 登录失败时打印鉴权响应便于 CI 诊断 |
| 924 | 2026-10-11 | `ea69b28b` | test | test(e2e): 登录跳转断言放宽至 60s,修复冷启动 vite 懒编译下的 CI 超时 |
| 925 | 2026-10-10 | `043c026b` | ci | ci: experiment 集成构建同步 COMPOSE_BAKE=false 并更新 login 容量合同断言(100) |
| 926 | 2026-10-10 | `f1c83e7b` | fix | fix(closed-loop): 大屏事件 Set 去重驱动逐条流动；重训状态机收敛修复取消卡死 |
| 927 | 2026-10-10 | `fa4a6146` | ci | ci: compose 构建网络可插值并在 CI 用 default,修复 experiment bake entitlement 失败 |
| 928 | 2026-10-10 | `6fe054f9` | docs | docs(manual): 演示手册全面重写对齐当前系统 |
| 929 | 2026-10-10 | `41fc64d0` | ci | ci: 浏览器验收构建禁用 compose bake 规避 network.host entitlement 失败 |
| 930 | 2026-10-10 | `2e4172ca` | fix | fix(closed-loop): 人工审核任务单一化——进行中不重复创建 |
| 931 | 2026-10-10 | `dbbfdf0c` | test | test(frontend): 登记 DemoLoopDetailPage 测试到周清单修复 weekAcceptance 门禁 |
| 932 | 2026-10-10 | `28fd9173` | feat | feat(ux): 闭环按钮样式对齐平台惯例；任务名唯一重名自动改名 |
| 933 | 2026-10-10 | `3ad86107` | feat | feat(ux): 闭环拆分列表/详情两页，推理与状态移入任务详情 |
| 934 | 2026-10-10 | `132a5ea8` | feat | feat(ux): 逐行推理/闭环状态卡片显示当前任务名，任务表加创建时间列 |
| 935 | 2026-10-10 | `3aea2345` | fix | fix(migrations): _68 回填改方言中立的 Python 实现,修复 SQLite 升级崩溃 |
| 936 | 2026-10-10 | `6b57925b` | feat | feat(ux): 站内通知列表限高滚动；闭环配置弹窗化支持新建/行内编辑 |
| 937 | 2026-10-10 | `69c58e42` | docs | docs(development_plan): 清理 Week 16 行残留的下一步文案 |
| 938 | 2026-10-10 | `62cba298` | feat | feat(closed-loop): 多数据集合并重训+回流自动标签，大屏实时按任务轮询与推理条数指标 |
| 939 | 2026-10-10 | `262acceb` | docs | docs(development_plan): Week 16 转 completed(CI 收据绑定 d701ffc) |
| 940 | 2026-10-10 | `d701ffc8` | test | test(frontend): 治理页预演前等待 load 完成,修复 projectId 竞态 |
| 941 | 2026-10-10 | `bd4faf64` | fix | fix(api-market): 删除推理部署时连带清理市场模型 API 行 |
| 942 | 2026-10-10 | `9a4c3356` | test | test(frontend): 治理页预演断言改 waitFor 长超时修复慢 CI 时序失败 |
| 943 | 2026-10-10 | `933dcf2f` | feat | feat(ux): 闭环任务列表独立为表格卡片，配置表单卡片化分离 |
| 944 | 2026-10-10 | `986de12a` | fix | fix(frontend): index.html 强制 no-cache 修复部署后浏览器停留旧版 |
| 945 | 2026-10-10 | `42b4d8c0` | docs | docs(manual): 闭环任务列表空状态排查项（任务被删除后显示暂无） |
| 946 | 2026-10-10 | `95e90472` | feat | feat(ml-platform): Week 16 多集群路由、存储绑定、配额预留与用量监控 |
| 947 | 2026-10-10 | `ee838cbb` | feat | feat(ux): 算子名称去中英混用 + 闭环任务列表多任务 CRUD |
| 948 | 2026-10-09 | `3ca1fe78` | docs | docs(development_plan): Week 15 转 completed(CI 收据 run 37911977130 绑定 3fc710c) |
| 949 | 2026-10-09 | `3fc710c1` | fix | fix(closed-loop): 去演示化命名与四项真实缺陷修复，运行时换模真正生效 |
| 950 | 2026-10-09 | `a42248d9` | feat | feat(ml-platform): Week 15 Notebook 会话、不可变镜像目录与 GPU 资源类 |
| 951 | 2026-10-09 | `268efe6b` | feat | feat(demo): 大屏实时模式轮询间隔 2s 改为 100ms |
| 952 | 2026-10-09 | `ded88242` | docs | docs: 演示手册全面更新（当前系统状态/应用编排工作台/Token复制/故障排除） |
| 953 | 2026-10-09 | `1dd29e02` | docs | docs: 台账补记 MinIO 数据丢失恢复与闭环 500 修复 |
| 954 | 2026-10-09 | `135a19a7` | fix | fix(backend): 闭环恢复健壮性——报错数据集存储丢失自愈、模型制品缺失明确报错、重训模型名周期唯一 |
| 955 | 2026-10-09 | `b3179e80` | docs | docs: 台账补记应用编排弹窗转圈修复 |
| 956 | 2026-10-09 | `d857d0cc` | fix | fix(orchestration): 拆分弹窗开关与提交loading状态修复创建按钮常转圈 |
| 957 | 2026-10-09 | `8e0d9434` | feat | feat(orchestration): 导航应用编排改造为方案B服务图工作台 |
| 958 | 2026-10-08 | `0365313f` | docs | docs(development_plan): Week 14 转 completed(CI 收据 run 37736316661 绑定 3329e0c) |
| 959 | 2026-10-08 | `3329e0c8` | fix | fix(backend): Dockerfile 恢复生产契约版本，修复 test_ci_workflow/test_image_security_contracts |
| 960 | 2026-10-08 | `edb4227e` | fix | fix(kubernetes): smoke 修复真实客户端作业面并补 Week 14 浏览器验收与收口 profile |
| 961 | 2026-10-08 | `64dcb630` | feat | feat(ml-platform): 资源监控新增负载/网络/磁盘IO组件并统一卡片规格 |
| 962 | 2026-10-08 | `0a501d4d` | docs | docs(development_plan): 记录 2026-10-08 WSL docker 部署更新与磁盘清理扩容 80G |
| 963 | 2026-10-08 | `91489655` | feat | feat(kubernetes): 新增作业运行管理与定时对账回收任务 |
| 964 | 2026-10-08 | `8ac68c81` | fix | fix(deploy): 补齐服务重启策略、nginx 动态解析与 backend 镜像 wheelhouse 离线安装 |
| 965 | 2026-10-07 | `e65396bf` | fix | fix(backend): 发布升级夹具脚本 --target 同步到迁移 head 20261006_65 |
| 966 | 2026-10-06 | `06492533` | feat | feat(ml-platform): 计算资源功能补全、资源监控HUD改版与三端时间时区修复 |
| 967 | 2026-10-06 | `86401364` | fix | fix(frontend): Kubernetes 集群页并入主布局，导航点击不再跳独立页面 |
| 968 | 2026-10-06 | `02f43be7` | feat | feat(ml-platform): 实现AI对话RAG绑定、Chat API发布与知识库自动图谱 |
| 969 | 2026-10-05 | `c3821922` | docs | docs: 新增闭环系统演示操作手册并更新开发台账 |
| 970 | 2026-10-05 | `0a73760a` | feat | feat(backend): 新增闭环动作服务与误差数据集追加等闭环算子 |
| 971 | 2026-10-04 | `ba066197` | fix | fix(backend): 修复升级夹具 head 与 demo_loop 行业模块违规引用并支持套件超时配置 |
| 972 | 2026-10-03 | `69de95e3` | feat | feat(annotator): 保留自动标注结果供人工对照并固化导出取值规则 |
| 973 | 2026-10-03 | `0bef8b27` | feat | feat(ml-platform): 新增闭环演示功能，支持推理、错误数据回流、告警与自动重训换模型 |
| 974 | 2026-10-01 | `0bfd51fa` | fix | fix(frontend): 标签列测试改经枚举且范围验证上下限修复 CI |
| 975 | 2026-10-01 | `009eb0a2` | fix | fix(backend): 登记 lineage 测试模块并同步门户样本响应断言修复 CI |
| 976 | 2026-10-01 | `50e52bee` | feat | feat(标注): 支持截止时间预填、统一标签列定义与字段解释展示 |

### 2026-11（540 次 · 2026-11-02 ~ 2026-11-30）

| # | 日期 | SHA | 类型 | 主题 |
|---:|---|---|---|---|
| 977 | 2026-11-30 | `8ac1b12f` | docs | docs(ledger): 全量 CI 六绿验证第七波——run 46389775085 @ df568ae9 六 job 全 success 一次通过（S4 四项+M1 彩排闭环） |
| 978 | 2026-11-30 | `df568ae9` | docs | docs(m1): 合成数据演练彩排节 §5——REHEARSAL_PASSED（三来源全链留痕+误报回流建成；不折算达成，门项 1/2 仍等真实数据与业务账号） |
| 979 | 2026-11-30 | `136d35c5` | feat | feat(wave7): S4 深水区四项收口 + M1 合成数据演练口径 |
| 980 | 2026-11-30 | `3874cddf` | docs | docs(ledger): 全量 CI 六绿验证第六波——run 46371015353 @ 6d105c1d 六 job 全 success（首跑 manifest 登记守门已补） |
| 981 | 2026-11-30 | `6d105c1d` | fix | fix(test): wave4 两测试模块补 week_manifest 登记——test_suite_manifest 守门拦下（新测试模块必须登记，同 2026-11-27 教训；本地单文件跑不触发守门故漏，全量 run_suite 实证价值） |
| 982 | 2026-11-30 | `d7941207` | feat | feat(wave6): S2b 深水区四项 + S3 深水区三项收口 |
| 983 | 2026-11-30 | `0c5b98e3` | docs | docs(ledger): 第五波登记——S3 选样真 bundle + 问数 LLM 意图识别 + 合成产线数据播种（坑五笔） |
| 984 | 2026-11-30 | `ec568624` | feat | feat(wave5): S3 选样真 bundle + S4 问数 LLM 意图识别（两批复审深水区收口） |
| 985 | 2026-11-30 | `43e87cb5` | docs | docs(ledger): 全量 CI 六绿验证 agent_center 授权修复——run 46340047690 @ 54baf79d 六 job 全 success（首跑 windows 败于审计竞态已修：审计写移至 launch 前） |
| 986 | 2026-11-30 | `54baf79d` | fix | fix(test): create/resume 的审计写移到 launch 之前——CI windows 实证审计的 append_chain+commit 拉大 return 前窗口，后台执行线程崩溃改行赢得与调用方 pending 断言的竞态（ubuntu 慢半拍故绿，windows 红；本地三连跑复验） |
| 987 | 2026-11-30 | `1b194a09` | fix | fix(security): agent_center 授权缺口修复 + 两模块全量审计与 PWA 登记（2026-11-30） |
| 988 | 2026-11-29 | `0b1a0a0a` | docs | docs(ledger): 三处状态行同步至 2026-11-29 收官口径——台账路线行/计划 §8 状态行/plans 索引（四波修复收口+全量 CI 六绿×4 背书+Mimosa 深扫真缺口已修 793b0595） |
| 989 | 2026-11-29 | `4d3faf14` | docs | docs(ledger): 全量 CI 六绿验证安全修复——run 46216564829 @ 793b0595 六 job 全 success 一次通过，agent_extras 授权修复闭环 |
| 990 | 2026-11-29 | `793b0595` | fix | fix(security): agent_extras 七写端点补项目级授权（Mimosa 深扫 2026-11-29 真缺口） |
| 991 | 2026-11-29 | `e31e44b7` | docs | docs(ledger): 全量 CI 六绿验证第四波——run 46159998814 @ be4f1906 六 job 全 success（PG 迁移往返/Quality 两平台含四新面板/Chromium/冻结栈 Security），三批复审 P2 收口全量验证闭环 |
| 992 | 2026-11-28 | `be4f1906` | feat | feat(wave4): 三批复审 P2 收口——S2b/S3/S4 前端三阶段 + traffic_mirror + 豁免端点文档化 |
| 993 | 2026-11-28 | `62da062e` | docs | docs(ledger): 全量 CI 六绿收敛登记——run 46142520464 @ 09e7a367 六 job 全 success，wave2 修复链（d4c34f8a→09e7a367）全量验证闭环；剩余第四波候选=前端三阶段/traffic_mirror/豁免端点文档化 |
| 994 | 2026-11-28 | `09e7a367` | docs | docs(ledger): 全量 CI 首次覆盖 wave2 修复登记——run 46135123435 @ 9d16b272 后端/PG 迁移全过、两平台同败于前端 1 用例（帮助十页稀释唯一词），修复 f86c411b 本地待推 |
| 995 | 2026-11-28 | `f86c411b` | fix | fix(test): 帮助搜索用例改结构化断言——帮助十页的质量追溯章正文也讲字段角色把关，摘要省略号不再唯一（全量 CI ubuntu Quality 实证 1 failed；规格定义→字段角色已两次被新章节稀释，断言不再假设词组全局唯一） |
| 996 | 2026-11-28 | `9d16b272` | docs | docs(third-review): 第三轮复审与两波修复登记——台账新节 + B3/S2b/S4 验收注记 + 技术方案二三批修复进度更新 |
| 997 | 2026-11-28 | `6f1c5b3c` | fix | fix(wave2): 第三轮复审修复——wave1 核验收尾 + S4 隔离 + 豁免链闭环 + E13 场景矩阵 |
| 998 | 2026-11-28 | `d4c34f8a` | feat | feat(wave2): 帮助十页 + PROJECT_WRITE_ACTIONS 十模块登记 + 并行会话第三轮复审修复合入 |
| 999 | 2026-11-28 | `250173f5` | feat | feat(help): 质量体系十页帮助章节补齐（合同 §6-11——第三批页面与帮助此前不同批） |
| 1000 | 2026-11-28 | `5dc6baea` | fix | fix(wave1): 第一波开放项修复——QMS 闭环补完 + 数据正确性 + S4 核心（八项，全部带测试） |
| 1001 | 2026-11-28 | `dc7e5ddc` | docs | docs(m1): 全量 CI 终态确认——run 46012191800 @ 5275924a 六 job 全绿（补齐路线代码首次）；M1 门项 4 改 passed，台账/计划/索引同步 |
| 1002 | 2026-11-28 | `3fa17cf8` | docs | docs(second-review): 第二轮复审登记——22 项修复核验（18 落地/1 部分）+ 3+1 项新发现修复标注 + 文档状态全面同步 |
| 1003 | 2026-11-28 | `6492de79` | fix | fix(second-review): 第二轮复审三项同族修复 + 影子常量缺失（第 13 处名存实亡，新测试抓出） |
| 1004 | 2026-11-27 | `5275924a` | fix | fix(tests): 盲测打分与批复审修复两个测试模块补登记 week_manifest——三批复审「周清单登记缺失」缺陷在本批修复时复发，被全量 CI 的 test_suite_manifest 拦下（同一缺陷的第二次现场教育） |
| 1005 | 2026-11-27 | `ea2b02ab` | fix | fix(ci): 冻结栈密钥改为同步骤 shell 生成并 export——GITHUB_ENV 同步骤不可见曾致 migrate 崩溃 |
| 1006 | 2026-11-27 | `160433b5` | fix | fix(batch-b2): 划分接线入口 + E15 质量门接线 + 自动开案 + 控制计划归档（批次 B 第二部分） |
| 1007 | 2026-11-27 | `c14af2a1` | fix | fix(s2b): 盲测终验与不回退改为真实盲测打分（批次 B 第一部分）+ 打分链路两处键错配修复 |
| 1008 | 2026-11-27 | `8898aa6b` | fix | fix(audit): 三批复审批次 A 修复——6 项缺陷 + NCR 门禁重构为时间窗判定（全部带 HTTP 级测试） |
| 1009 | 2026-11-27 | `ad5b9c71` | ci | ci(security-gate): 冻结栈起栈失败时先采集容器日志再退出 |
| 1010 | 2026-11-27 | `9d76c9da` | docs | docs(audit): 三批复审更正——M1/M2/M3 三个门均未达成，验收文档按代码实际重判（先修文档） |
| 1011 | 2026-11-27 | `0050a126` | fix | fix(frontend): 撤除客户可见的演示数据标识（E22 修订，2026-11-27 用户指示） |
| 1012 | 2026-11-27 | `3304ace0` | docs | docs(ledger): 本机栈升级(_112→_118 七级迁移+D8 密钥门)与两处 UI 修复登记(74982d31 已推)；Mimosa hook 死锁解除记录 |
| 1013 | 2026-11-27 | `74982d31` | fix | fix(frontend): V2PageFrame 标题防重 + 顶栏导航重叠修复 |
| 1014 | 2026-11-27 | `83fb3509` | docs | docs(ledger): 终值登记提交的 CI 结论——轻量门禁 @ tip 1d7a43c6 双平台绿（run 45946032597） |
| 1015 | 2026-11-27 | `1d7a43c6` | docs | docs(ledger): CI 结论登记——轻量门禁 Cross-platform quality gates @ tip af77c511 全绿（f49c4c1f 的 run 被 concurrency 自动取消，正常机制） |
| 1016 | 2026-11-27 | `af77c511` | docs | docs(ledger): Mimosa 深扫复核（296 findings，真仓 43 条全部对应既有处置/误报，无新增真缺口）+ 二三批推送登记 |
| 1017 | 2026-11-27 | `f49c4c1f` | docs | docs(roadmap): 二三批全量终值回填——后端 run_suite 244 模块全过 @ 3abc28ec（干净 worktree）、前端 103 文件 661 passed；首跑暴露的 S4 模型卡白名单遗留如实登记 |
| 1018 | 2026-11-27 | `3abc28ec` | fix | fix(models): 模型卡列白名单补 S4 两列（sections_v2/data_fingerprint，迁移 _117）——第二批遗留的 M2 干净全量漏网项；文档用例数更正为 27（8+14+5） |
| 1019 | 2026-11-27 | `3f349a4e` | feat | feat(qms): 第三批 T1-T3 收口——迁移 _118 十四表 + beat 定时报告 + 技术方案 §3 缺口补齐 + 质量体系十页前端 |
| 1020 | 2026-11-26 | `3b904c02` | docs | docs(roadmap): 第三批批启动——技术方案出稿（D1–D12，迁移 _118 九表）+ 第二批收官登记 |
| 1021 | 2026-11-26 | `9b798f9c` | fix | fix(approval): 演练后续修——执行器导入缺口与夹具保留类型迁移 |
| 1022 | 2026-11-26 | `7b98647b` | test | test(m2): 五段全链贯通演练 + M2 收口文档（补齐路线第二批 M2 门） |
| 1023 | 2026-11-26 | `f9e6afc1` | feat | feat(intelligence): S4 智能应用——审计问答+问数注册表+七因子可信度+CBPE+模型卡 11 章节（补齐路线第二批 B2-01/B2-04） |
| 1024 | 2026-11-26 | `4283c868` | feat | feat(labeling): S3 标注质量链——九策略选样+κ仲裁+纯度门禁+伪标签凭证（补齐路线第二批 B2-05/06/G4/E15） |
| 1025 | 2026-11-26 | `40351d9f` | feat | feat(release): S2b 发布治理链——Challenger+影子+门禁五项+预授权+回执按量放量（补齐路线第二批 B2-09/02/03/G2/G3/E01/E02/E11/E12） |
| 1026 | 2026-11-26 | `dfc3771d` | feat | feat(splitting): S2a 划分与盲测地基——划分管理+轮次锁定+盲测台账（补齐路线第二批 B2-G1/E03/E04） |
| 1027 | 2026-11-26 | `44536fcc` | feat | feat(approval-ui): S1/R5+R6 收口——审批中心前端 + 动作审计页 + 验收文档（补齐路线第二批 S1） |
| 1028 | 2026-11-26 | `3beb287e` | feat | feat(approval): S1/R3+R4 统一四眼审批中心——队列+执行器+两生产者接线（补齐路线第二批 B2-07/B2-10/E05/E06） |
| 1029 | 2026-11-26 | `dafce301` | feat | feat(audit): S1/R2 智能体动作审计——七键脱敏 + 幂等去重 + 网关/chat 工具挂点 + 查询导出（补齐路线第二批 B2-08） |
| 1030 | 2026-11-26 | `ddf613db` | feat | feat(audit): S1/R1 审计哈希链——两表 append 成链 + 完整性校验端点（补齐路线第二批 B2-08/E10） |
| 1031 | 2026-11-26 | `05f65f3e` | feat | feat(approval,audit): S1/R0 迁移 _113——统一审批队列 + 动作审计 + 审计哈希链三列（补齐路线第二批 B2-07/B2-08/E10） |
| 1032 | 2026-11-26 | `fb69aad8` | docs | docs(roadmap): 第二批批启动——S1 详设出稿（D1–D18 + R0–R6）+ 二三批恢复登记 |
| 1033 | 2026-11-26 | `487bf986` | docs | docs(roadmap): 第一批终值回填——后端全量 231 模块全过 @ 8b22de55（补齐路线第一批收官） |
| 1034 | 2026-11-26 | `8b22de55` | fix | fix(ci-contract): kafka-ingest 并入生产服务合同——CI 服务清单与 Key 表列集合同步 F5 预期（补齐路线第一批 F5） |
| 1035 | 2026-11-26 | `8f43a860` | docs | docs(roadmap): 第一批开发完成（F1–F5）——计划 §8 登记 M1 环境阻塞与二三批暂停（补齐路线第一批） |
| 1036 | 2026-11-26 | `22eedcd7` | feat | feat(open-api,ingest): F5 接入开放——项目级只读 Key/宽限期轮换 + 只读资源 + 接入契约 + Kafka 可选 profile（补齐路线第一批 B1-13/B1-07） |
| 1037 | 2026-11-26 | `3fa80a60` | feat | feat(spc-ui,drift-ui): F4 收口——SPC 过程控制页 + 漂移监控页 + 验收文档（补齐路线第一批 B1-06/B1-09） |
| 1038 | 2026-11-26 | `27d7a74c` | feat | feat(spc,drift): F4 后端——SPC 分析接口 + 实时越基线判异 + 特征级漂移检测（补齐路线第一批 B1-06/B1-09） |
| 1039 | 2026-11-26 | `3c1efdd5` | feat | feat(spc): SPC 纯函数统计库——Nelson 规则 1–8、七类控制图、能力指数（补齐路线第一批 B1-06） |
| 1040 | 2026-11-26 | `09453b55` | docs | docs(quality): F2 后端全量回归结果回填——226 模块全过 @ bc932754（补齐路线第一批 F2） |
| 1041 | 2026-11-26 | `030d444b` | feat | feat(quality-monitor): F3 收口——驾驶舱 / 实时生产监控 / 趋势与帕累托三页 + 顶栏演示标识 + F3 验收文档（补齐路线第一批 B1-03/04/05） |
| 1042 | 2026-11-26 | `86a2daa8` | feat | feat(quality-monitor): F3 监控驾驶后端——单一聚合口径 + 驾驶舱/趋势/实时监控接口 + 推送流（补齐路线第一批 B1-03/04/05） |
| 1043 | 2026-11-26 | `bc932754` | feat | feat(evidence-ui): F2 收口——闭环证据总览前端 + 证据链导出入口 + F2 验收文档（补齐路线第一批 B1-12/E21） |
| 1044 | 2026-11-26 | `8fac852e` | feat | feat(evidence): F2b 证据链后端——按模型版本的闭环证据总览 + 上线检查五项 + 证据链 ZIP 导出（补齐路线第一批 B1-12/E21） |
| 1045 | 2026-11-26 | `4f5c7232` | docs | docs(quality): F1 P6 后端全量回归结果回填——221 模块全过 @ 29a6af8f（补齐路线第一批 F1） |
| 1046 | 2026-11-26 | `f914e529` | feat | feat(quality-ui): F2a 质量管理前端——预警中心 + 处置工作台 + SOP 维护（补齐路线第一批 B1-01/B1-02） |
| 1047 | 2026-11-26 | `acdb740a` | feat | feat(quality): F2a 预警处置主干后端——预警五表+同因合并产生器+判据链+SPC 基线冻结+SOP 版本化+三类来源接入（补齐路线第一批 B1-01/B1-02） |
| 1048 | 2026-11-26 | `29a6af8f` | test | test(quality): F1 P6 收口——迁移合同与直接证据补齐 + 验收文档 + 台账同步（补齐路线第一批 F1） |
| 1049 | 2026-11-25 | `c9048ecb` | feat | feat(notifications): P5 钉钉与短信网关两个通知通道（补齐路线第一批 B1-11/D9） |
| 1050 | 2026-11-25 | `2a93b8a1` | fix | fix(deploy): 生产必填 Fernet 主密钥供应面补齐——compose/安装脚本/密钥准备脚本/CI（补齐路线 D8 配套） |
| 1051 | 2026-11-25 | `3968314f` | feat | feat(datasource): P4 外部数据源后端——sqlglot 白名单+连接测试/预览/导入+Fernet 主密钥轮换工具（补齐路线第一批 B1-08/D7/D8/E17） |
| 1052 | 2026-11-25 | `826e1873` | feat | feat(quality-ui): P3 质量管理板块前端——导航落地+三页+门户四大中心+板块可见性+帮助中心骨架（补齐路线第一批 B1-10/B1-15/§7.1） |
| 1053 | 2026-11-25 | `17370ef8` | feat | feat(inference): P2 推理结果明细后端——两表+上下文契约+异步落库+聚合桶+快照+查询 API（补齐路线第一批 B1-16） |
| 1054 | 2026-11-25 | `37485786` | feat | feat(automl): P1 字段角色排除挂钩——excluded_columns 训练契约+向导场景绑定（补齐路线第一批 D5） |
| 1055 | 2026-11-25 | `c67eef78` | feat | feat(quality): P0 领域模型后端——场景/工位/规格三新表+设备影子列+quality.manage 权限键（补齐路线第一批） |
| 1056 | 2026-11-24 | `5be85d99` | docs | docs(roadmap): 启动前置 CI 结论登记——run 887 全量六绿 @ main tip，基线满足 |
| 1057 | 2026-11-24 | `7569e2f3` | docs | docs(roadmap): 补齐路线第一批开工——批启动技术方案出稿待评审 |
| 1058 | 2026-11-24 | `9f27b78f` | docs | docs(development_plan): 第三次重打 r19 终值回填——双资产 SHA/tag/门禁 run 885 六绿与 flake 根修记录 |
| 1059 | 2026-11-24 | `140059c8` | test | test(kg): 刷新摘要用例点击前先排空在途请求——慢机上 Refresh 按钮仍 loading 吞点击致计数停 1（CI run 45354020461 flake 根修） |
| 1060 | 2026-11-24 | `8e4c1acb` | chore | chore(repo): gitignore 补工具目录与运行时产物，删除过期登录凭据文件 |
| 1061 | 2026-11-24 | `2ae2ecba` | fix | fix(kg): 实体列表重排——名称一行省略、来源出处收成次行小字、操作改紧凑图标按钮 |
| 1062 | 2026-11-24 | `ed0904a2` | fix | fix(packaging): zip 产线优先 pwsh 7（正斜杠合规条目，跨平台解压无告警）——5.1 Compress-Archive 反斜杠分隔符仅作末位回退 |
| 1063 | 2026-11-24 | `0e68048a` | fix | fix(packaging): zip 产出目录改名加拷贝兜底——Windows 瞬时句柄锁会拒绝 rename（索引/杀软/并发进程） |
| 1064 | 2026-11-24 | `1d51afd0` | docs | docs(packaging): 第三次重打 r19 前置批次——README ⑥ 抽取结果单源化条目+台账登记（双平台同版本/基线随重打推进） |
| 1065 | 2026-11-24 | `c77f9592` | fix | fix(kg): 抽取状态摘要在 PostgreSQL 上崩溃、分批续抽停在首批、长任务 30 分钟后失联 |
| 1066 | 2026-11-24 | `718c4800` | feat | feat(kg): 抽取结果不并存、以最后一次为主——重新抽取并入主按钮，状态标注与画布同一组数字 |
| 1067 | 2026-11-24 | `ee7e08f0` | docs | docs(roadmap+plans): 补齐路线二次修订——撤销轻量部署、新增推理结果明细、领域模型定案（按用户决定） |
| 1068 | 2026-11-24 | `07845f9c` | docs | docs(roadmap): 补齐路线实施文档并入评估增补与更正（md 与交互版 html 同步） |
| 1069 | 2026-11-24 | `b68bd498` | docs | docs(plans): 补齐路线导航信息架构按推荐确认（质量管理板块/四大中心/角色模型随首批技术方案设计） |
| 1070 | 2026-11-24 | `cdce95ea` | docs | docs(packaging): 双平台打包规约固化——单命令双资产（tar.gz+zip）写入两份 README（2026-11-24 用户指示） |
| 1071 | 2026-11-24 | `bce8fb64` | docs | docs(plans): 补齐路线两项新增项立项 + 导航信息架构归属建议 |
| 1072 | 2026-11-24 | `e3274c70` | docs | docs(development_plan): Windows 安装包能力批次登记——双资产第二形态/验证证据/发布挂接与遗留 |
| 1073 | 2026-11-24 | `eb96d8f8` | feat | feat(packaging): Windows 覆盖文件与安装器稳健化——构建网络回落默认桥接+预检重排 |
| 1074 | 2026-11-24 | `c420c38b` | feat | feat(packaging): Windows 安装包能力——双资产第二形态（PowerShell 安装器+zip 产出） |
| 1075 | 2026-11-24 | `6816b435` | docs | docs(plans): 补齐路线启动前置补 CI 基线已知状态（e229967b 六绿，其后 main 提交未核实） |
| 1076 | 2026-11-24 | `fd795f58` | docs | docs(plans): 补齐路线实施计划评估修订（两个竞品优点吸收核对 + 基建盘点登记更正） |
| 1077 | 2026-11-24 | `6e28e744` | docs | docs(development_plan): r19 重打包终值回填——SHA 28a74f74 @ e229967b、门禁二跑 45134741912 六绿、首跑四根因与修复记录、baseline tag 落地 |
| 1078 | 2026-11-23 | `825acea6` | fix | fix(kg): 点击抖动根治（高亮增量更新+守卫）+ 抽取视图画布（与进度数字同源）+ 出口故障全链根修 |
| 1079 | 2026-11-23 | `e229967b` | fix | fix(llm): web_search 三态开关修正（并行会话在共享工作树落下的修复 blob——CI 首跑解阻塞） |
| 1080 | 2026-11-23 | `0726e9f9` | fix | fix(backend): KG 批次 CI 首跑四根因全修——迁移降级 SQLite/上传向量同步索引键/检索快路径内容兜底/manifest 登记 |
| 1081 | 2026-11-23 | `27477ea4` | chore | chore(packaging): 重打 r19 前置批次——排除规则第二轮加固+README/台账同步 KG 五阶段流水线 |
| 1082 | 2026-11-23 | `0a18c782` | fix | fix(kg): 深度抽取出口故障全链根修——celery fork 连接池损坏 + web_search 注入开关 + thinking 兜底 + 失败自动重试 |
| 1083 | 2026-11-23 | `74573cd6` | feat | feat(kg): 抽取终态状态标注持续显示 + 重新提取（force 忽略缓存重建 LLM 层） |
| 1084 | 2026-11-23 | `a6803e33` | fix | fix(kg): 点击节点抖动根治（高亮改坐标锁定式增量更新）+ 0/0 空跑任务明确提示 |
| 1085 | 2026-11-23 | `0e66485a` | feat | feat(kg): 跨库样式统一（类型固定色+大小库内归一）+ 本体设置领域模板快速填充 |
| 1086 | 2026-11-23 | `87af4e1a` | docs | docs(kg): 台账登记撤销抖动相关两次修改（revert 6d47a1f5+4ccbeb98） |
| 1087 | 2026-11-23 | `4ccbeb98` | Revert | Revert "fix(kg): 画布节点抖动根治——布局坐标按库持久化，刷新从原位置微调而非从头模拟" |
| 1088 | 2026-11-23 | `6d47a1f5` | Revert | Revert "fix(kg): 点击节点抖动根治（deps 条件化+持久化限总览态）+ 跨库样式统一" |
| 1089 | 2026-11-23 | `de868e15` | fix | fix(kg): 点击节点抖动根治（deps 条件化+持久化限总览态）+ 跨库样式统一 |
| 1090 | 2026-11-23 | `a302e163` | fix | fix(kg): 画布节点抖动根治——布局坐标按库持久化，刷新从原位置微调而非从头模拟 |
| 1091 | 2026-11-20 | `04e432ac` | feat | feat(kg): 按库配置深度抽取专用模型（kg_llm_profile_id） |
| 1092 | 2026-11-20 | `b1a0ffef` | feat | feat(kg): 深度抽取流式构建——画布实时展示图谱成长 |
| 1093 | 2026-11-20 | `c9e49b58` | fix | fix(kg): 并发崩溃真正根因——ORM 对象跨线程触发属性过期重载；分片任务物化为纯值 |
| 1094 | 2026-11-20 | `74d763a6` | fix | fix(kg): 并发抽取崩溃根修——worker 线程独立 engine + 异常兜底新会话 + 150s 看门狗 |
| 1095 | 2026-11-20 | `89e016a4` | fix | fix(kg): LLM 调用硬超时（卡流分片 ~2 分钟落地）+ 防重入 409 前端自动接手跟踪 |
| 1096 | 2026-11-20 | `97b9df5d` | fix | fix(kg): 搜索改聚焦视图（只显示目标+直接邻居）+ 右栏页签化根治溢出 |
| 1097 | 2026-11-20 | `0a38c29a` | feat | feat(kg): 恢复画布底部类型图例——LLM 深度抽取后类型已有领域语义（工艺/缺陷/设备…），按库实际分组渲染，浏览器截图验证 |
| 1098 | 2026-11-20 | `09dab682` | fix | fix(kg): 用户反馈五项——抽取加速/进度跨库串扰/取消反馈/界面重构/搜索选中反馈根修 |
| 1099 | 2026-11-20 | `481547bf` | fix | fix(kg): 补充审核轮四缺口修复 + 画布文字显隐按钮 + 并发实测回退串行 |
| 1100 | 2026-11-20 | `d8415a15` | feat | feat(kg): 知识图谱五阶段流水线一次到位——LLM 深度抽取+Neo4j 投影+融合审核+图应用 |
| 1101 | 2026-11-19 | `35307b13` | fix | fix(kb): 知识图谱工具条重排+视图上限标签化+操作提示/类型图例退役+实体卡片正名 |
| 1102 | 2026-11-19 | `59850a9b` | fix | fix(kb): hover 紫色高亮改 setOption 直接染色（emphasis 对节点本体实测不生效，弃用）——命中节点紫圆/关联节点淡紫/关联连线紫/非关联淡化，移开恢复原样 |
| 1103 | 2026-11-19 | `681a1a39` | feat | feat(kb): 实体图谱 hover 紫色高亮+透明度/拖动实时联动邻居/ResizeObserver 画布自适应（三项用户实测反馈落定） |
| 1104 | 2026-11-19 | `cd716c68` | fix | fix(kb): 实体图谱点击高亮改紫色（emphasis 节点/连线/标签全紫，邻域聚焦验证生效）+拖动联动邻居跟随+选中节点紫色染色 |
| 1105 | 2026-11-19 | `ce78c93b` | fix | fix(ui): 实体图谱三项交互补 build 部署（fec2c242 漏部署致交互从未到达浏览器）+画布 cursor grab 提示 |
| 1106 | 2026-11-19 | `130a1a8a` | fix | fix(ui): 图谱 hub 阈值改排名法（度数前 12% 为大圆）——比例法在 top-N 视图失效致全大圆失去层次 |
| 1107 | 2026-11-19 | `fec2c242` | feat | feat(kb): 实体图谱交互三项——点击节点紫色持久高亮（select 态节点+连线变紫）/拖动节点联动直连邻居跟随位移/连线加深 |
| 1108 | 2026-11-19 | `047dd61f` | feat | feat(frontend): 放射图去参数化 + 全文档展示 + 节点可拖动 |
| 1109 | 2026-11-19 | `8dbffdd9` | fix | fix(ui): 图谱节点尺寸整体缩小（hub 10-20px、小圆 4px） |
| 1110 | 2026-11-19 | `b315943b` | fix | fix(ui): 实体图谱终版——无中心节点，全域圆盘均匀撒点，尺寸/颜色按度数两极化（重要大圆其余小圆） |
| 1111 | 2026-11-19 | `409f76de` | feat | feat(kb): 知识图谱页实体图谱改星形放射布局——中心 hub+一级内圈+二级外圈三级渐变（layout none 像素坐标，force 聚团退役） |
| 1112 | 2026-11-19 | `987ca912` | feat | feat(frontend): 知识图谱改为文档中心放射图（对齐用户参考样式） |
| 1113 | 2026-11-19 | `9390c3b7` | fix | fix(ui): 图谱布局终版——圆形区域哈希确定性撒点（实心圆团，无环结构）；Math.imul/除数位宽两枚 hash 塌缩坑修复 |
| 1114 | 2026-11-19 | `d06389d1` | feat | feat(frontend): 知识图谱中性主色 + 枢纽-卫星采样（对齐 Obsidian 观感） |
| 1115 | 2026-11-19 | `8dedb8a5` | fix | fix(ui): 图谱布局终形态——向心多层圆（hub 内圈叶子外圈，整体圆形轮廓）+节点尺寸两极化（hub 大圆其余 5.5px 小圆） |
| 1116 | 2026-11-19 | `ba6fc3a6` | fix | fix(knowledge): 图谱观感三轮调优 + 抽取卡死根治（FK 索引/批量持久化） |
| 1117 | 2026-11-19 | `1f715d40` | fix | fix(kb): 向量化真实文案+图谱抽取预算放宽至 2M（内部时间预算兜底）+上传分块全类型打包（整篇一块缺陷）+上传即同步向量库+图谱环形布局 Obsidian 风格+tab 改名预览 |
| 1118 | 2026-11-19 | `0922dfe2` | fix | fix(knowledge): 知识图谱三问修正——专有名词归术语/类型中文显示/节点透明分层 |
| 1119 | 2026-11-19 | `33a86f2c` | feat | feat(frontend): 知识图谱 Obsidian 风格重构（echarts 力导向） |
| 1120 | 2026-11-19 | `80dba26b` | docs | docs(development_plan): r19 门禁六 job 全绿，Release 20261119-r19 发布记录回填 |
| 1121 | 2026-11-19 | `d526ad19` | fix | fix(ui): 知识中心绑定表空项目范围显「全部项目」（原「未绑定」误导）+内层卡片改名「检索绑定」消重名 |
| 1122 | 2026-11-19 | `30f342c6` | fix | fix(ui): 知识库编辑统一为操作列单个「编辑」按钮（撤两列铅笔，同一弹窗双字段） |
| 1123 | 2026-11-19 | `c2f1f5e3` | feat | feat(kb): 知识库管理支持名称/描述行内编辑——PATCH 端点（系统分区名 409 保护+空名 422）+编辑弹窗（名称必填+描述 500 字计数），15 passed 浏览器实测 |
| 1124 | 2026-11-19 | `9b1c6112` | docs | docs(development_plan): r19 记录更新（manifest/tag 绑定 5148e5f5，首跑 e2e 路由修复回填） |
| 1125 | 2026-11-19 | `5148e5f5` | test | test(e2e): automl-multioutput 预览路由容忍查询串 |
| 1126 | 2026-11-19 | `4eb68acc` | docs | docs(plans): 路线文档增补三处同步实施计划（问数机制/三类视图/单样本分析） |
| 1127 | 2026-11-19 | `ef9ef231` | docs | docs(plans): 补齐路线实施计划校验修正（B2-T 内容级复核全关闭 + 口径表述纠偏） |
| 1128 | 2026-11-19 | `fceafd10` | docs | docs(plans): 补齐路线实施计划（四批门控 F1-F5/S1-S4 排期，B2-T 核查关闭） |
| 1129 | 2026-11-19 | `d843700a` | docs | docs(development_plan): r19 终版哈希回填（manifest/tag/门禁统一 8c2bd412，SHA 817cbfa9） |
| 1130 | 2026-11-19 | `8c2bd412` | docs | docs(development_plan): r19 重打包发布记录（manifest 绑定 4b13e1f8，归档核验通过） |
| 1131 | 2026-11-19 | `4b13e1f8` | — | packaging: README 升 r19 + 排除 .trae*/竞品对比材料（IDE 配置与参考材料不进交付包） |
| 1132 | 2026-11-18 | `eb43776b` | fix | fix(ui): 集群总览加独立菜单项（infra_overview 三处同步）+ 刷新按钮永转圈修复（loading 无复位，Promise.allSettled 收口） |
| 1133 | 2026-11-18 | `953ce2b8` | fix | fix(ui): 删七处页面顶部解释性文字（知识中心内嵌说明/集群总览/公告/审计/平台状态/大模型管理/tokens 统计 desc） |
| 1134 | 2026-11-18 | `62061773` | fix | fix(i18n): 系统分区名 EN 界面显示层映射（Platform Experience (system partition)）——后端名是定位常量不可改存，仅前端显示映射 |
| 1135 | 2026-11-18 | `8bc281c1` | fix | fix(ui): 经验表 fixed 布局+全 px 列宽——命中/成败列与状态列拉开距离（auto 分配漂移根因；百分比 width 不生效教训随批） |
| 1136 | 2026-11-18 | `10d5817d` | fix | fix(ui): 命中/成败列序恢复（置信度在前）+内容右留白拉开与状态列距离——上批误解为调换位置 |
| 1137 | 2026-11-18 | `b815f78d` | fix | fix(ui): 经验表状态中文显示（试用期/生效中/已否决，EN 保留英文）+命中/成败列左移到置信度前 |
| 1138 | 2026-11-18 | `64a44bb8` | feat | feat(agent): 经验注入域软优先（方案 B）——其他域经验仍注入但排序靠后，注入档案带来源域 |
| 1139 | 2026-11-18 | `2312f6a8` | fix | fix(ui): 配方库按更新时间倒序——新添加/新更新的配方在最上面（created_at 曾被数据整理回填与用户语义相反；补 newest_first 用例） |
| 1140 | 2026-11-18 | `37039ae4` | fix | fix(tests): CI 双 OS backend suite 三处——新模块登记 week_manifest+互异 lesson 语义化（去重键剥数字致折叠/同文合并跨用例升 active） |
| 1141 | 2026-11-18 | `6af89ac4` | docs | docs: 台账补记追加二段（流式并发 UI 化+复用弹窗四阶段全配置+建模配置排版）——当时 cwd 在 frontend 误写副本，合并回根台账（副本已删） |
| 1142 | 2026-11-18 | `dd314f92` | feat | feat(agent): LLM 契约漂移系统性方案——修复回路+失败证据留存+输出骨架提示词；AE 缺席族不再崩任务 |
| 1143 | 2026-11-18 | `598a91fe` | fix | fix(agent): c90901d0 双根因——S1 契约 name_hint 宽容归一化 + compose 锚补 LLM_MASTER_KEY |
| 1144 | 2026-11-18 | `6812aad0` | fix | fix(ui): 流式并发配置并入供应商面板工具行——取消通栏卡片消除右侧空白 |
| 1145 | 2026-11-18 | `635ba147` | fix | fix(ui): 运行参数紧凑化+复用弹窗列级数据分类（对齐向导三级）+建模配置术语统一 |
| 1146 | 2026-11-18 | `c1e5cb0c` | feat | feat(ui): 流式并发迁平台界面+复用弹窗四阶段全配置+建模配置排版 |
| 1147 | 2026-11-18 | `ac22fb21` | fix | fix(ui): 去「域」露出（4 处）+ 提交配置去列类型标注行 |
| 1148 | 2026-11-18 | `e8a56872` | feat | feat(agent): 五项体验批次——附注弹窗化+提交配置四阶段全展示+配方命名+agent_trace 思考沉淀+配方一键复用 |
| 1149 | 2026-11-17 | `c1b02e26` | fix | fix(ui): 配方库列表固定按创建时间正序（老配方在上）——updated_at 排序随状态触碰跳动且时间倒序与用户期望的清单顺序相反 |
| 1150 | 2026-11-17 | `f08b2625` | fix | fix(kb): 系统分区投影正向自愈——真源达标但投影丢失的条目在绑定列表加载时自动重建（数据库清理/文档误删后「文档 0」与真源条目数长期不一致，2026-11-17 用户实测；rebuild_missing_projections 幂等，单条失败不影响其余） |
| 1151 | 2026-11-17 | `7272bec4` | fix | fix(knowledge): 经验置信度反馈调分后反向同步系统分区投影——此前投影只有正向同步（达标时投影），任务失败反馈衰减跌破门槛后投影文档未清理，平台已不注入的教训仍被 RAG 检索引用（用户实测：投影元数据 ≥0.85 而真源条目 0.81）。调分后按当前门槛逐条判定：达标刷新投影正文置信度、跌破移除投影；补 2 用例（跌破移除/达门保留且正文刷新） |
| 1152 | 2026-11-17 | `0b1cef0c` | docs | docs+fix: ReviewVerdict 契约宽容归一化随批补录台账（surprises/hints 对象形态收单、business_readiness JSON 文本留档、None 仍拒收；真机两轮 S4 契约失败实锤） |
| 1153 | 2026-11-17 | `f785b687` | fix | fix(llm): 网络重试计入总尝试预算（用户澄清的「或」语义）+ 流式并发信号量 + DeepSeek 联网搜索/PDF Files API 补接 |
| 1154 | 2026-11-17 | `e8dbb028` | fix | fix(agent): ReviewVerdict 契约宽容归一化——surprises/hints 对象列表提取文本、business_readiness 对象/列表转 JSON 文本（LLM 形态偏差不再炸 S4 契约；verdict 枚举红线不变，None 缺失仍拒收；真机 5e595f92 两轮 S4 契约失败实锤） |
| 1155 | 2026-11-17 | `a72bcc0e` | fix | fix(ui): 「引擎重铸（全量搜索）」文案歧义修正——全量指算法搜索空间而非数据量，改为「AutoML 全族重训 · 全量数据」并补 title 说明（用户误读为非全量数据建模） |
| 1156 | 2026-11-17 | `f38d39c5` | fix | fix(llm): 重连节奏适配分钟级翻转链路 + DeepSeek 官方联网搜索/Files API 补接（文档站全量核对） |
| 1157 | 2026-11-17 | `84274ba0` | fix | fix(ui): 任务列表排序固定创建时间 + 自动刷新；心跳保活不再触碰「更新时间」 |
| 1158 | 2026-11-17 | `503cdcdc` | fix | fix(ui): 逐步确认语义澄清——运行期回归全自动（「逐步确认」指向导分步填写而非运行期暂停，2026-11-13 用户澄清；step_by_step 恒 false，第五步文案同步，存量 waiting_guidance 任务的金色暂停渲染保留兼容） |
| 1159 | 2026-11-17 | `eadaa642` | fix | fix(ui): 运行档案流式控制台 waiting_guidance 不再渲染红色「任务未通过」——逐步确认的正常暂停掉进终态失败分支（实测 c5aabbf5），改金色 ⏸ 提示点「放行继续」 |
| 1160 | 2026-11-17 | `a6817835` | feat | feat(ae): pytorch 问题解决——worker 镜像补 WITH_TORCH 段并栈上启用 AE 族 |
| 1161 | 2026-11-16 | `eb8cd887` | docs | docs(plan): 台账第十四轮——工况列三问落地（多段展开/输入列排除/fault 语义澄清/端到端 6 行验证）+ AE 上栈决策项 + 流程指示登记 |
| 1162 | 2026-11-16 | `6e0e0408` | fix | fix(anomaly-ui): 工况列三问落地——多段结果按算法×工况展开 + 输入列排除工况列 |
| 1163 | 2026-11-16 | `f3bf06e9` | docs | docs(plan): 台账补记布局重设计批次（§8：统一 4 列节奏/字段同构/MLP 卡片/运行行预计试验数 + 双形态浏览器验收 + CI 等效验证结论） |
| 1164 | 2026-11-16 | `75fc09ea` | docs | docs(platform): 整理平台现有文档——归档过时文档、平台说明文档对齐现状、导航与指针修正 |
| 1165 | 2026-11-16 | `a5ad58c9` | style | style(anomaly-ui): 新建表单布局重设计——统一 4 列节奏+字段同构+运行行独立（有监督/无监督双形态） |
| 1166 | 2026-11-16 | `954b5ba3` | docs | docs(plan): 登记 CI 结论——四连修 079e5fea run 被并发推送取消（变更被后续覆盖）+ 开关恢复 86310f9f run 43812773664 双 job 全绿 |
| 1167 | 2026-11-16 | `86310f9f` | feat | feat(anomaly-ui): 机群共享模式开关恢复新建表单（用户二次决定）——升级 Switch 形态随分区布局落工况列下方 |
| 1168 | 2026-11-16 | `079e5fea` | fix | fix(anomaly-ui): 用户实测四连修——机群共享开关移除/表单分区重排/无监督强度改每算法口径+AE全强度出场/结果行按族合并+详情弹窗搜索记录修复 |
| 1169 | 2026-11-16 | `ce7ae1e1` | docs | docs(list): 纠正遗留清单的闭环统计（B/C 组已全部闭环）+ B 组明细表回退行内标记，统一由闭环表承载状态 |
| 1170 | 2026-11-16 | `d94b312e` | docs | docs(plan): 登记三项待拍板决策的结论（C2 保持现状 / C3 保留闭环页入口 / A3 沿用源审批，A3 关闭）+ CI #835 结论 |
| 1171 | 2026-11-16 | `2bca31cc` | docs | docs(plan): 登记 CI #834 结论（双 job 全绿）+ 第十一轮验证结果收口 |
| 1172 | 2026-11-16 | `ef26f59c` | fix | fix(anomaly): 遗留清单剩余可修项闭环——B12/B16/B17 + C2 风险提示 + C3 入口落到模型库详情页 |
| 1173 | 2026-11-15 | `16e81c24` | docs | docs(plan): 登记 CI #831 结论（双 job 全绿，Windows 后端套件 210/210）+ 本地 week12 超时为环境差异 |
| 1174 | 2026-11-15 | `e4bf8d38` | docs | docs(plan): 第十轮补记 cp1252 端到端验证结果（week1 21 passed / week17 42 passed） |
| 1175 | 2026-11-15 | `75fbdd9b` | fix | fix(ci): 崩溃点上移一层——run_suite 自身 stdout 也必须切 UTF-8 + CI 顶层 env 兜底 |
| 1176 | 2026-11-15 | `f92f9203` | fix | fix(ci): Windows job 真实根因是控制台代码页 cp1252 导致中文输出崩溃——UTF-8 加固 + 根因更正登记 |
| 1177 | 2026-11-15 | `da235de8` | fix | fix(ci): 后端套件单模块超时不再拖垮整轮——捕获 TimeoutExpired 继续跑 + 超时上限 300s→600s |
| 1178 | 2026-11-15 | `0471fb54` | fix | fix(anomaly): 按遗留清单 8 阶段顺序执行——B 组 17/20 + C 组 2/3 闭环 + 两处 CI 报错修复 |
| 1179 | 2026-11-14 | `2ff1c4a0` | docs | docs(plan): 遗留问题整体处理顺序——按依赖关系分 8 阶段（含依赖图与「只做三件事」） |
| 1180 | 2026-11-14 | `5b932887` | docs | docs(plan): 遗留问题清单整理——32 条按「谁能解决/阻塞在哪」归并为五组 + 建议排期 |
| 1181 | 2026-11-14 | `00335d35` | fix | fix(fleet): 派生导出端点 100% 不可用——路由被通配吞 + 权限键写错（第八轮审计 P0） |
| 1182 | 2026-11-14 | `786d7549` | docs | docs(plan): 第八轮清单口径说明——权威未闭环清单的口径（已闭环但带遗留子项者保留在清单内） |
| 1183 | 2026-11-14 | `f6d4ecdb` | docs | docs(plan): 第八轮交付后全量重新审核——8 项新发现登记 + 4 项闭环回填 + 文档现状同步 |
| 1184 | 2026-11-14 | `dafb7fcf` | fix | fix(fleet): M6 前端路径对齐后端 recalibrate-labels 端点+第五轮审计文档登记 |
| 1185 | 2026-11-14 | `612ebb73` | fix | fix(automl): 无监督进度显示口径 clamp——optuna 实跑超预算时封顶 total |
| 1186 | 2026-11-14 | `225a17ee` | fix | fix(automl): 无监督任务运行期进度上报补齐——anomaly 路径 metrics.progress 全链落账 |
| 1187 | 2026-11-14 | `d70c1255` | docs | docs(plan): fleet_shared 端到端复验通过记录（run3 含 condition_column 剔除修复） |
| 1188 | 2026-11-14 | `bbbfbc47` | fix | fix(fleet): 重新应用工况分片列特征剔除（第七轮 [高]）——并行会话 LF 重写时剔除块丢失 |
| 1189 | 2026-11-14 | `01db4ee5` | fix | fix(ui): 无监督任务详情页按合成基准口径渲染算法列——修复详情显示异常 |
| 1190 | 2026-11-14 | `068b2918` | feat | feat(fleet): 机群混合模式产品化 P1-P3——前端三入口+M6/派生 API+面板列 |
| 1191 | 2026-11-14 | `2eef1984` | docs | docs(plan): 方案新增 §9 原文偏差对照表 + 台账第七轮文档审核章节 |
| 1192 | 2026-11-14 | `6fe5cf88` | docs | docs(plan): 机群混合模式产品化方案——现状同步（G2/G5 已闭环）+ 3 处实质更正 |
| 1193 | 2026-11-13 | `81945732` | docs | docs(plan): 机群混合模式产品化方案定稿——前端入口（G1）/M6 API（G2/G3）/派生流（G4）/面板列（G5）设计与分期，待审阅后开工 |
| 1194 | 2026-11-13 | `67d11277` | docs | docs(packaging): README-UBUNTU 补「工况分片与机群模式」章——condition_column/fleet_mode 使用说明+特征集 diff 前置+unfit 降级指引 |
| 1195 | 2026-11-13 | `c71e59c1` | docs | docs(fleet): fleet_shared 端到端实验落档——5 段（4 工位+联合通配）AUC 全达标+unfit 标记+bundles 结构验证；worker 镜像独立重建坑登记 |
| 1196 | 2026-11-13 | `f324a2f8` | docs | docs(agents): 写入「每次变更都及时更新对应文档」规约 |
| 1197 | 2026-11-13 | `1d9d75e7` | docs | docs(plan): 遗留问题清单补齐 3 项——写侧 API 无前端入口 / 分片数上限边界假设 / §7.1 正文措辞待修订 |
| 1198 | 2026-11-13 | `162b54c3` | docs | docs(plan): 第六轮台账收口 + 方案 §8 落地索引刷新（并发提交 a51c093e 后同步） |
| 1199 | 2026-11-13 | `241f222f` | feat | feat(fleet): automl/run 合同补 fleet_mode 字段——shared 模式平台直建入口（联合段+通配兜底+unfit 跳过） |
| 1200 | 2026-11-13 | `a51c093e` | feat | feat(fleet): fleet_shared 混合架构引擎分支——全局共享模型+每工位独立标定+unfit 段不挂载（§7.1/§7.5 B 主+A 兜底产品化） |
| 1201 | 2026-11-13 | `e112119f` | fix | fix(anomaly): 第四轮审计 6 项遗留缺口逐项修复 + 门禁 falsy-zero 缺陷 + §6.4② 验收证据 |
| 1202 | 2026-11-13 | `02ea56a9` | docs | docs(fleet): §7.1 架构 A/B 对比实验结论——按族混合策略收口口径二选一 |
| 1203 | 2026-11-13 | `844627c5` | fix | fix(anomaly): 第四轮独立审计三 P0 修复 + 台账同步 + 验收证据入库 |
| 1204 | 2026-11-13 | `df914c0e` | docs | docs(acceptance): 判据④真实口径不通过如实落档——拧紧 28 万行 DECIDE 直接对比 |
| 1205 | 2026-11-13 | `ef89c8e5` | docs | docs(acceptance): 三期机群真实实验落档——4 真实工位分片全过门禁+M9 迁移双向对照（同工位兼容 0.0125/跨工位护栏 1.0 正确拒绝） |
| 1206 | 2026-11-13 | `a9f1e391` | fix | fix(fleet): 标定/重标定临时目录改系统 temp——容器内 app 用户无工作目录写权限（PermissionError 实测） |
| 1207 | 2026-11-13 | `e5634437` | feat | feat(fleet): automl/run 合同补全 condition_column——分片训练的平台直建入口（M7 遗留补齐） |
| 1208 | 2026-11-13 | `354d4264` | docs | docs(acceptance): 平台端到端真实实验落档——点焊项目无监督三族任务 API 端到端跑通 |
| 1209 | 2026-11-13 | `792853d5` | feat | feat(m6): 半监督档 1 机制先行——标签阈值重标定+门槛 fail-closed+误报形态报表+派生监督导出 |
| 1210 | 2026-11-13 | `a09b7ffc` | docs | docs(plan): 第三轮全量审计记录——M10 fpr 补全（c5318071）+§2.3.3 派生流/判据①点焊域两处如实登记 |
| 1211 | 2026-11-13 | `c5318071` | feat | feat(fleet): M10 补全——fleet_overview 增 per-device 运行期报警率聚合（fpr proxy） |
| 1212 | 2026-11-13 | `cb5229a0` | docs | docs(plan): WITH_TORCH 合同回归修复记录+最新 main push CI 全绿（run 43362237180 @ cc344cc9） |
| 1213 | 2026-11-13 | `cc344cc9` | fix | fix(ci): WITH_TORCH 在线兜底改 find-links 官方 CPU wheel 目录——过离线构建纪律合同 |
| 1214 | 2026-11-13 | `6deebba0` | docs | docs(plan): Mimosa 完整深扫判定——262 findings 分类（213 副本放大/真源 49 既有形态/本批次相关 4 medium 为 joblib 密封工件既有形态归档），无新增真缺口；浏览器走查记录（栈入口 localhost:5173） |
| 1215 | 2026-11-13 | `7b1c647f` | docs | docs(plan): AE 可选依赖双通道部署记录——WITH_TORCH 开关+补件机制+双路径实证 |
| 1216 | 2026-11-13 | `e55c5ddb` | feat | feat(fleet): AE 可选依赖双通道部署——WITH_TORCH 构建开关+补件 wheel 机制（torch 不进主安装包） |
| 1217 | 2026-11-13 | `ca8fc553` | style | style(llm): 去掉模型列表下方「目录中尚未配置的模型」小字标题——无候选时孤行显示突兀（用户反馈）；候选虚线行+添加按钮保留自解释 |
| 1218 | 2026-11-13 | `816c32fa` | fix | fix(llm): 停用档案调用错误码透传——LLMProfileNotFoundError 携带 code（LLM_PROFILE_NOT_FOUND/LLM_PROFILE_DISABLED），chat 层透传不再统一吞成 NOT_FOUND（停用拒绝语义可辨识） |
| 1219 | 2026-11-13 | `a286bf82` | docs | docs(plan): 审计遗漏补全批次 CI 绿记录——run 43341005334 六 job 全绿（一次通过），三期复核全部条款复现完成 |
| 1220 | 2026-11-13 | `1d9fbd7d` | fix | fix(llm): 供应商头开关改 any 语义——存在启用模型即显示开、全部模型关闭才自动显示关（此前 every 语义：关掉单个模型头部跟着关，用户实测反馈）；手动关供应商=组内统一停用（调用层后端守卫拒绝，整组不可用）；删除 DeepSeek 组 e2e 测试残留档案（DeepSeek-OpenAI-E2E，无 model_config 徽标误显 131K） |
| 1221 | 2026-11-13 | `250823c6` | feat | feat(anomaly): 审计遗漏补全——强度-检出率曲线+AE 分解归因+precision@k+运行期报警对比+S4 证据可视化 |
| 1222 | 2026-11-13 | `4b881a6a` | docs | docs(plan): 全量 CI 四轮收敛记录——第 4 轮 run 43260473490 六 job 全绿（@17b8d048）；三轮失败根因与四条新坑登记 |
| 1223 | 2026-11-13 | `17b8d048` | fix | fix(tests): usage_stats 每日桶测试的午夜窗口 flake 根修——造数锚定业务时区 |
| 1224 | 2026-11-12 | `0b6c4bfa` | fix | fix(e2e): automl-multioutput 适配范式卡片化弹窗——首屏范式卡片+title 变化+任务子类型改名+实验自动创建 mock |
| 1225 | 2026-11-12 | `655b5e70` | chore | chore: 移除误提交的 CI 诊断临时文件 ci_jobs.json 并入 gitignore |
| 1226 | 2026-11-12 | `e898984b` | fix | fix(ci): 三期批次的三处 CI 回归修复——门禁禁词/S3 AE 出场/闭环测试桩健壮性 |
| 1227 | 2026-11-12 | `1e4ac616` | feat | feat(fleet): 三期 M8/M9/M10——机群设备级标定+跨设备迁移+机群监控视图（技术方案 §7） |
| 1228 | 2026-11-12 | `574b3617` | fix | fix(anomaly): 二期缺口补全——PSI per-shard+闭环分片重拟合链+AE 保留集早停+交叉注入语义级验证 |
| 1229 | 2026-11-12 | `9d45f4dc` | docs | docs(plan): 二期复核——对照方案 §6 逐条登记 2 实质缺口（PSI per-shard 未做/AE 早停未实现）+1 验证缺口（交叉注入路由级），修正「M7 全块」过宽表述 |
| 1230 | 2026-11-12 | `39413f79` | feat | feat(anomaly+serving): 二期 M7 主块二收官+M5-0/M5——工况分片挂载+路由接线+AE 第三族采纳 |
| 1231 | 2026-11-12 | `2e025e4e` | feat | feat(serving): 二期 M7 主块第一部分——迁移 _99+condition_value 列+ConditionValueRouter+分片 bundle 清单 |
| 1232 | 2026-11-12 | `2985e23f` | feat | feat(serving): 二期 M7 主块第一部分——迁移 _99+DeploymentTarget.condition_value+ConditionValueRouter |
| 1233 | 2026-11-12 | `0b456af8` | feat | feat(anomaly): M7 前置——引擎分片训练产出链+推理/闭环判定统一（§6.6A/F） |
| 1234 | 2026-11-12 | `8ec304ff` | docs | docs(plan): 补录 UI 改进批次台账（8 提交）+ 二期 M7 开工记录 |
| 1235 | 2026-11-12 | `7c7da26b` | fix | fix(agent)+docs(plan): trainer 常数列剔除兜底 + 综合复审补充（§6.6 F/G + M7 先决） |
| 1236 | 2026-11-12 | `d76f03db` | docs | docs(plan): 二期方案审核补充（§6.6）——一期落地后复审的 3 接口偏差+2 实现补充 |
| 1237 | 2026-11-12 | `cc9774a9` | docs | docs(plan): 一期复现审计与差距补齐记录——判据①-⑤全部闭环 |
| 1238 | 2026-11-12 | `379512e5` | feat | feat(agent): 无监督一期验收差距补齐——判据③④⑤量化+S4 已知异常样本验证+分工况训练切分 |
| 1239 | 2026-11-12 | `d3c3ec0d` | feat | feat(agent-wizard): 第四步验收指标按范式切换——无监督显示合成基准指标 |
| 1240 | 2026-11-12 | `af78b279` | fix | fix(agent-wizard): 向导第三步算法白名单/集成学习按范式切换——M2 遗漏补齐 |
| 1241 | 2026-11-12 | `bd5b3bee` | fix | fix(ui): 范式卡片溢出根修——wrapper flex 容器化替代百分比高度 |
| 1242 | 2026-11-12 | `76d8bed4` | style | style(ui): 未选范式时范式卡片也保留下方 8px 间距（不再贴弹窗底 padding） |
| 1243 | 2026-11-12 | `fd4ae12b` | fix | fix(ui): 范式卡片改 flex+gap 布局——修复 gutter 负 margin 溢出弹窗边界 |
| 1244 | 2026-11-12 | `9ea40cf2` | style | style(ui): 范式卡片与表单间距拉开到 16px |
| 1245 | 2026-11-12 | `c9ab95e6` | fix | fix(ui): 范式卡片区去掉双层 Card 壳——边框不再重合 |
| 1246 | 2026-11-12 | `f7c9bdff` | style | style(ui): 范式入口卡片视觉精修——图标底块/选中描边+勾角标/hover 上浮 |
| 1247 | 2026-11-12 | `1d0ec22b` | feat | feat(ui): 建模范式入口卡片化——有监督/无监督彻底分开（用户建议第二轮） |
| 1248 | 2026-11-12 | `ad55f56f` | feat | feat(ui): 自动建模表单按用户建议重构——实验自动创建+范式彻底分组 |
| 1249 | 2026-11-12 | `5fa90870` | docs | docs(acceptance): 无监督异常检测真实数据验收记录落档——M1 判据①可复现证据 |
| 1250 | 2026-11-12 | `ead733f9` | docs | docs(plan): 无监督异常检测二期/三期详细方案（基于一期 M1-M4 落地接口定制）——二期：AE 族（sklearn 兼容包装复用合成基准/归因，comb 检出率对照 ocsvm 0.79 立项门槛，torch.onnx 先决实测）/半监督精调三档（档1标签阈值重标定默认，硬约束只动校准不动表示）/ConditionValueRouter 工况分片路由（新 Router 不动灰度锁，PSI/门禁分片化）；三期：机群分层基线（全局模型+设备级标定，双工件架构天然预留）+跨设备迁移（短期数据重标定+不适配自动降级）——三期仅 800 行因标定/分片/PSI 机制一二期全就位；M5-M10 里程碑与验收判据 |
| 1251 | 2026-11-12 | `dabbb99d` | feat | feat(loop): 无监督异常检测 M4——闭环漂移治理+弱监督反馈（一期收官） |
| 1252 | 2026-11-11 | `23ca5cfb` | feat | feat(serving): 无监督异常检测 M3——ONNX 双族登记+推理合同三要素+逐特征归因 |
| 1253 | 2026-11-11 | `a82105cf` | feat | feat(agent): 无监督异常检测 M2——智能体向导无监督分支（S1-S4 全链） |
| 1254 | 2026-11-11 | `4dca1739` | feat | feat(automl): 无监督异常检测 M1——引擎核心+AutoML 页最小入口 |
| 1255 | 2026-11-11 | `1ad2ded0` | docs | docs(development_plan): 补录 Mimosa 深度扫描结果（219 条，seal 046b8ea7，triage 待办） |
| 1256 | 2026-11-11 | `bf53c07e` | docs | docs(plan): 无监督/弱监督异常检测引擎级全量方案——徐工汉云案例映射（正常数据建模替代阈值报警降误报30%+）；范式互斥架构（入口互斥/合同镜像/随任务固化，基础设施共享，编排可协作）；三层评估体系（合成异常注入基准+弱监督precision@k+运行期误报实证）；三算法族管线（Scaler+模型+分数标定+阈值持久化）；S1-S5适配；闭环漂移治理（PSI预警/仅正常数据重拟合/报警确认弱监督回流）；M1-M4里程碑与一期验收判据；基线 r18 |
| 1257 | 2026-11-11 | `3a5d749e` | docs | docs(development_plan): r18 门禁六 job 全绿，Release 20261111-r18 发布记录回填 |
| 1258 | 2026-11-11 | `a1cae750` | docs | docs(development_plan): r18 记录更新（manifest/tag 绑定 dd466de，含 screen.debug 清理） |
| 1259 | 2026-11-11 | `dd466deb` | test | test(frontend): 移除 LLM 网关用例遗留的 screen.debug 整页倾倒 |
| 1260 | 2026-11-11 | `38770fc5` | fix | fix(ui): 任务列表 AutoML 视图回归纯引擎作业——移除智能体合成行（两个分类详情撞车的根因） |
| 1261 | 2026-11-11 | `b8505a35` | docs | docs(development_plan): r18 门禁首跑记录回填（注册表空/迁移头硬编码两处修复） |
| 1262 | 2026-11-11 | `0dfc1204` | test | test(showcase): 独立子进程运行时先 import app.operators 触发算子注册 |
| 1263 | 2026-11-11 | `39cdda61` | docs | docs(development_plan): r18 重打包发布记录（manifest 绑定 80bd8eea，归档核验通过） |
| 1264 | 2026-11-11 | `80bd8eea` | docs | docs(packaging): README-UBUNTU 升为 r18（安装/升级示例、迁移 head 20261107_97、r17→r18 变更条目） |
| 1265 | 2026-11-11 | `628f4df1` | docs | docs: DEVELOPMENT_PLAN 补录——评审升级续训实测补录（r1 escalate→r2 accepted）+ 知识源卡片四点追改（参数化/条目勾选/系统分区排除） |
| 1266 | 2026-11-11 | `19f177bc` | feat | feat(agent): 知识源卡片参数化+条目勾选——注入条数/置信度可配，KB 列表排除经验系统分区 |
| 1267 | 2026-11-11 | `cab9c924` | docs | docs: DEVELOPMENT_PLAN 补录 2026-11-11 批次（向导逐步确认默认化+知识源多选+评审升级轮内续训+轮数耗尽实况采纳 + 注入档案覆盖修复） |
| 1268 | 2026-11-11 | `e3a0aac7` | fix | fix(agent): S1 注入档案（injected_experience/injected_knowledge）写 self.memory——直写 run.memory_json 被同轮 _stage_digest 整体覆盖，面板恒空；_kb_references 失败可见化（warning 日志） |
| 1269 | 2026-11-11 | `007fe968` | feat | feat(agent): 逐步确认默认化+知识源多选注入+评审升级轮内续训+轮数耗尽实况采纳 |
| 1270 | 2026-11-10 | `6792a6e3` | docs | docs: DEVELOPMENT_PLAN 终录——闭环重训换模全链跑通（铸造脚本变换/共享单飞/failed 追赶/换模脚本跟随四修 + 终验证据链 5000 行 acc 93.46% → 换模 add5f803） |
| 1271 | 2026-11-10 | `c1984b2b` | fix | fix(loop): 换模跟随补全——complete_retrain_swap 同步闭环特征脚本到新配方（新模型吃新派生特征，回流行按旧脚本变换会缺特征列，实测换模后 predict 全量 422） |
| 1272 | 2026-11-10 | `864aee83` | fix | fix(loop): 追赶评估纳入 failed 态——失败轮冷却到期后无新报错流入时轮询不再唤醒（卡死实测），与注释宣称语义对齐 |
| 1273 | 2026-11-10 | `720a0bc3` | fix | fix(loop): 编排与闭环两套重训状态机共享单飞——同部署双触发曾并行烧两轮 LLM（578642ea/044eb775 实测） |
| 1274 | 2026-11-10 | `f5956a36` | fix | fix(loop): 智能体铸造先按配方 S2 脚本变换合并表再铸——直接喂原始表稀疏行 dropna 后不足 10 行必败，练成也与线上派生特征输入不兼容 |
| 1275 | 2026-11-10 | `c7fdc84b` | fix | fix(orch): 编排实例化防御性剔除模板遗留参数——旧模板行残留 error_classes 使每次 invoke DAG 校验失败 |
| 1276 | 2026-11-10 | `57c998c4` | fix | fix(loop): 闭环并发两处竞态根修——计数 SQL 原子自增 + 重训触发 DB 级 CAS 抢占 |
| 1277 | 2026-11-10 | `b9597a8e` | fix | fix(ci): 三根因收口——①流式 Empty 分支误报：墙限剩余耗尽被当成 stall（涓流兜底路径，get 超时后先判 deadline 再报 Stalled）；②test_llm_provider_formats 补导入期 create_all（run_suite 子进程独立注入 DATABASE_URL，守卫用例落库撞 no such table）；③week_manifest p1 登记 test_usage_stats_daily（无主校验拦下） |
| 1278 | 2026-11-10 | `132761f2` | docs | docs(readme): 对齐近期功能性大变更——智能体主线/闭环/知识中心/LLM网关/集成学习/前端v2/Week13-16完成态/三份台账快照入导航 |
| 1279 | 2026-11-10 | `69e2662c` | docs | docs(plan): 恢复三份开发计划历史快照——用户要求回归仓库根目录（10-26 清理误删，自 18a5083b 原样恢复） |
| 1280 | 2026-11-10 | `081dd98d` | fix | fix(llm): 单次流式尝试总时长上限 600s——防上游涓流（连接存活持续掉字节但生成极慢）无限占用 |
| 1281 | 2026-11-10 | `7ba4961b` | fix | fix(tests): 三个既有失败测试根修——ORM provider CHECK 对齐四供应商/审计夹具 resource_id 传 UUID 对象/技能抽样喂全库版本跨模块污染 |
| 1282 | 2026-11-10 | `69d8b1b4` | fix | fix(llm): 流卡死看门狗——开始出字后 60s 无新数据立即断开重连（此前干等 240s 读超时+60s 重连，单次卡死白丢约 5 分钟） |
| 1283 | 2026-11-10 | `45580d39` | fix | fix(agent): S2 特征脚本单行合同 + 冒烟零行顶替退役——一键服务化 API 真实调用全量 422 根治 |
| 1284 | 2026-11-10 | `aa0a84bb` | fix | fix(agent): 闭环缺陷类无语义描述时兜底取少数类（此前取字典序最小，点焊 fault 0=正常被全判报错回流）+ 向导第五步缺陷类预览去写死 |
| 1285 | 2026-11-10 | `88fa89aa` | test | test(llm): 两用例造数修复——停用守卫种子撞单默认唯一约束（ux_llm_profiles_single_default，造默认前让位清理恢复）；用量审计行缺 actor_username 非空字段 |
| 1286 | 2026-11-10 | `02d85eb9` | fix | fix(agent): 点焊智能体全链复验七项缺陷——scheduler 重启策略/一键服务化绑智能体重训/首发编排预建报错集/阈值 0 连环重训/新建 agent 闭环误判/市场条目调用入口/任务 token 恒 0 |
| 1287 | 2026-11-10 | `fe01b5b2` | feat | feat(llm): 启用语义全链打通——只有启用的供应商/模型可用：①新建任务模型下拉只列启用档案（默认选中同样限启用，ProfileOption 补 enabled）；②AI对话供应商弹层过滤组内无启用模型的供应商、选中档案归位限启用、发送时 profile_id 指向停用档案则不传走默认解析；③后端 resolve_profile 服务端兜底——显式指定停用档案拒绝（LLM_PROFILE_DISABLED），默认解析只取启用档案（默认优先，回退最老启用档案）；补 2 守卫用例 |
| 1288 | 2026-11-10 | `5497b64f` | fix | fix(llm): 供应商头开关显示状态绑错字段——错绑 is_default（非默认供应商的开关永远显示「关」，点击启用只是把本就 true 的 enabled 再设一遍，刷新后依旧显示关——用户实测「DeepSeek 不能启用」根因）；改绑组内 enabled（全部启用才显示开，与点击切换的组级统一启停语义一致） |
| 1289 | 2026-11-10 | `a80a6708` | fix | fix(llm): Tokens 用量「按天趋势」按本地自然日聚合——此前按 UTC strftime 分桶错位 8 小时（中国用户白天调用落 UTC 当天、凌晨落前一天），「今天」是滚动 24h 出两个桶，无调用日期缺桶致趋势断续失真；改 UTC+8 本地自然日分桶、days=1 取本地零点起、窗口逐日补零连续出桶；补 2 用例 |
| 1290 | 2026-11-10 | `ed233489` | feat | feat(annotation): 自动标注「标注范围」落地——仅策略命中/全量（按簇/按规则/簇加规则统一适配）。配置新增 annotation_scope（默认 all 向后兼容）：仅策略命中=保存策略时任务新 revision 冻结范围即收窄到命中样本（预览/执行/指派随之只覆盖命中样本），命中计算零模型推理（簇/簇加规则复用发现阶段持久化的逐样本簇分配，噪声不命中；按规则对冻结源数据求值），始终按初始 revision 全量范围求值保证重复保存/切簇/切范围稳定，空命中 422 ANNOTATION_SCOPE_EMPTY；全量=从初始 revision 恢复范围（原 copy_scope_revision 从上一 revision 复制，收窄后切回全量会错拷收窄范围，两路径统一改为 revision 0 解析+persist，copy_scope_revision 无调用方删除）。簇加规则命中语义收紧（用户澄清）：簇与规则必须同时命中，仅簇命中的选中簇样本不再按簇映射打标——走兜底值，无兜底转 needs_review。前端策略编辑器「其他兜底值」区块重构为「标注范围」radio（三种策略统一；仅策略命中隐藏兜底值；全量必填，原「使用其他兜底值」勾选框退役）；策略库导入旧数据回落全量。策略/兜底值取值校验沿用标签列定义约束（枚举/范围）。后端策略服务+任务 API 测试（范围校验/收窄/空命中/全量恢复/打标语义），前端编辑器+页面载荷测试，e2e 断言补 annotation_scope；真实栈浏览器验证：2180 行仅策略命中收窄至簇 0 的 2125（执行 2125 全部 ready，任务列表显示 2125 条），全量任务 revision 1 保持 2180 |
| 1291 | 2026-11-10 | `cca50754` | fix | fix(tests): week_manifest 登记 p6 三个新测试模块，修复 CI 无主校验失败 |
| 1292 | 2026-11-10 | `fea478da` | docs | docs: 智能体任务全链 E2E 操作手册（API 建模+部署三件套+大屏/本地 Python 验证实测路径） |
| 1293 | 2026-11-09 | `faa57379` | fix | fix(agent): 点焊智能体全链 E2E 五项缺陷修复 + agent 模板大屏准入 |
| 1294 | 2026-11-09 | `a831471f` | docs | docs: 智能体任务一键部署操作指南（点焊 train_v2_full 实例——向导五步/一键部署四步/闭环运行/常见问题） |
| 1295 | 2026-11-09 | `ae49d1cc` | fix | fix(agent): 配方库列表笛卡尔积重复行 + pending 孤儿任务永久排队 |
| 1296 | 2026-11-09 | `272fc6f0` | fix | fix(ui): 配方库「更新时间」8 小时错位——RecipeRow.relative 用裸 new Date 解析后端 UTC 无时区 ISO 被当本地时间，改经 parseBackendTime 补 Z（同页任务列表已修过，此组件漏网） |
| 1297 | 2026-11-09 | `97a42809` | docs | docs(plan): 补录 11-08/09 服务化 UI/部署批次（直接部署 S3/删除绑定/步骤条/已发布恢复/智能体重构/大屏模式感知/API 删除按钮）——恢复逐批更新纪律 |
| 1298 | 2026-11-09 | `14f3aa32` | — | 大屏连线去交叉控制点：e13低弧760,440、e17高弧420,330 |
| 1299 | 2026-11-09 | `426df116` | — | 大屏连线去交叉：swap到特征工程走高弧、到模型推理走低弧，全程不交叉 |
| 1300 | 2026-11-09 | `232bbb79` | — | 修复闭环大屏三处显示问题：swap节点标题溢出、新增换模到特征工程连线、逐行调用终端行遮挡 |
| 1301 | 2026-11-09 | `0996f046` | — | 修复闭环大屏三处显示问题：swap节点标题溢出、新增换模到特征工程连线、逐行调用终端行遮挡 |
| 1302 | 2026-11-09 | `230174fa` | feat | feat(llm): 配置项消费补全 + 去掉「智能配置」——①「最大输出 Token」真实消费：GatewayLLMConfig 增 max_tokens（resolve_profile 从档案填充），调用方未显式指定时网关用档案值作输出预算（此前恒 2000 只存不用）；②「输入类型」真实约束：AI对话附件按所选模型 input_types 动态过滤（图片需勾 image、PDF 需勾 pdf 且 anthropic 格式——网关新增 document 块映射，openai 系由上传侧拦截不造假发送），附件契约扩展 kind=pdf；③「智能配置」开关移除（无消费方的纯标记）：表单项/自动填充函数/保存写入全部删除 |
| 1303 | 2026-11-09 | `c0dcd0a9` | — | ui(showcase): 术语与大屏连线更新——「智能体重训」全改「智能体重构」（节点/toast/模拟文案）；「模型替换」节点改「特征工程/模型 替换 · 配方重放产物上线」（agent 轮换模同时更新特征工程：粒子飞线+特征工程节点脉动+副标题临时显示新版本特征集）；控件栏重训模式切换默认智能体 |
| 1304 | 2026-11-09 | `807e9b45` | feat | feat(llm): 模型能力「原生联网搜索」「结构化输出」真实生效——web_search：anthropic 注入官方 server tool（web_search_20250305）、responses 注入 web_search_preview，chat completions 无统一标准不注入（不造假）；structured_output：网关 chat_completion 增 response_json 标志，勾选且 openai 系格式注入 response_format json_object（anthropic 无标准参数不造假），智能体全链路（llm_client）默认启用；补 7 用例 |
| 1305 | 2026-11-09 | `46ba6ecf` | feat | feat(llm): 模型能力「对话中系统消息」真实生效——capabilities 勾选才发 system 角色，未勾选（文档能力为空的模型如智谱）系统提示词降级并入首条用户消息（纯文本前缀拼接/多模态拼进首个 text 块）；capabilities 缺省的旧档案视为支持不回归；补 5 用例两格式覆盖 |
| 1306 | 2026-11-09 | `be6005be` | fix | fix(showcase): 大屏打开即见智能体重训——重训模式默认 agent（此前只改实时连接分支，模拟模式打开仍是旧「自动建模」文案，用户实测一模一样）；控件栏加「智能体/AutoML」模式切换按钮，模拟/换模文案随切换；实时连接后被真实配置覆盖 |
| 1307 | 2026-11-09 | `a149abbb` | feat | feat(llm): 「添加供应商」模板默认参数按《模型默认配置》（2026-11-09）——模板扩展 models 清单（每模型：上下文窗口/最大输出/输入类型/能力/推理等级/映射，供应商文档原样映射随网关新求值器生效）；quickAddProvider 一键创建整组模型档案（首模型主档案+同组克隆，默认参数随档案下发）；模板 Base URL/API 格式对齐文件（MiMo 转 anthropic /anthropic、模型 ID 全部换新：GLM-5.3/kimi-k3.1-pro/doubao-seed/gpt-6/claude-fable 等）；llmProfiles payload 类型补 provider_group；测试断言整组创建+默认参数 |
| 1308 | 2026-11-09 | `1f9b6a19` | feat | feat(showcase): 监控大屏对齐智能体重训——实时事件补 7 类 agent 分支（重放触发/验收通过/铸造/否决/失败/超时/熔断，此前连 agent 闭环全部事件无动画无提示）；节点文案模式感知（智能体重训·配方重放→验收→铸造 vs 自动建模·AutoML）；模拟与换模文案按模式区分（模型与特征工程已更新=配方重放产物） |
| 1309 | 2026-11-09 | `2198c45a` | style | style(llm): 模型行去掉用途标签（chat/agent 字样）——用途仍由档案 purpose_tags 内部生效，仅不再在行内展示 |
| 1310 | 2026-11-09 | `afd8733d` | fix | fix(llm): 映射解析器补 !=/&&/\|\| ——智谱映射用了 reasoningLevel != "x" && ... \|\| ...（首跑 KeyError 实证），比较原子扩展 !=，逻辑连接左结合短路求值 |
| 1311 | 2026-11-09 | `f08a1fe8` | feat | feat(llm): 推理参数映射求值器扩展——支持供应商文档原样形态（此前仅顶层三元链，其余形态静默求值为空参数）：①对象值内嵌三元（kimi-k2.7/mimo："type": reasoningLevel == "enabled" ? ...）；②裸 reasoningLevel 作值（kimi-k3.1 output_config.effort）；③纯 JSON 无条件映射（硅基流动 enable_thinking）；④顶层三元链无匹配分支改走整段安全求值的 else 分支（三元表达式本意）。递归下降解析器实现（对象/数组/字符串/数字/bool/null/标识符白名单 reasoningLevel，未知标识符拒绝——不 eval 不执行任意代码），补 7 用例覆盖文档全部形态 |
| 1312 | 2026-11-09 | `88ee9029` | feat | feat(servitize): ④一键发布三目标（API+闭环 / 应用编排，默认全选）——闭环服务模板构建（6 节点服务链：api_input→python_script(S2 桥接变换)→load_deployment_model(跟随换模)+apply_model→append_error_dataset→agent_retrain_threshold）+实例化参数化发布编排 API（幂等复用）；服务化草稿的闭环任务参数全量带入（部署/配方/脚本/阈值/白名单/集成） |
| 1313 | 2026-11-09 | `eb4a4e17` | feat | feat(ui+api): 服务化条目删除+监控大屏对齐智能体重训模式 |
| 1314 | 2026-11-09 | `ad181c39` | — | ui(servitize): 步骤条视觉重设计——圆形节点（✓/编号/转圈）+步骤名居下+节点间箭头连线（完成段绿色渐进点亮），当前步蓝环光晕高亮，间距拉开；进度条保持顶部 |
| 1315 | 2026-11-09 | `e30c6382` | fix | fix(servitize): 页面恢复识别已发布条目——current 端点带回部署的服务化状态（published/offline/none），已发布直接置③④完成态（100%），有草稿停在④可点；否则已发布部署再点③撞 already-published 防护报错（用户实测 4f9ffdc7） |
| 1316 | 2026-11-09 | `abe37f6d` | docs | docs(agent): S3 训练器注释纠偏——函数名 lightweight_trainer 为历史遗留（早期确为轻量抽样训练），现行合同是默认全量验收训练（向导第一步可显式关闭全量启用分层抽样保护）；同步澄清 runner 注入语义、闭环重训、评估口径与前端合成行共 10 处注释，函数名与调用点保持不动 |
| 1317 | 2026-11-09 | `07c45f7c` | — | ui(servitize): 服务化操作流改分步进度呈现——4 步×25% 进度条+步骤条（当前步蓝色可操作/后续步灰色锁定/进行中旋转圆圈），完成自动进入下一步；操作按钮随当前步聚焦显示 |
| 1318 | 2026-11-09 | `278dc5a6` | — | ui(servitize): 删除②区「或绑定既有部署」下拉——既有新部署能力后旧绑定路径冗余（用户指示直接删除）；③一键服务化的部署目标完全由②产物自动填充，同步清理 deployments 拉取逻辑 |
| 1319 | 2026-11-09 | `eebfdb2e` | feat | feat(servitize): ②改直接部署本次模型——S3 验收冠军验收即物化，秒级上线零重训 |
| 1320 | 2026-11-09 | `e532aef2` | fix | fix(agent): 服务化铸造特征列推导剔除全 NaN 数值列——全 NaN 列 dtype 恰为 float64 被当特征带上，引擎 dropna(全部特征列) 把 2180 行清零，报误导性「AutoML requires numeric features and at least ten rows」（任务 866642c5 部署实测：spotinf/weldgun/tdressset 三列全空）；推导抽 _numeric_feature_columns 纯函数两处共用，补 4 用例；fallback 保留 probe 前 5 行惰性全量复核。注：同文件连带提交并行会话已完成未提交的部署链路功能（_deploy_s3_champion S3 冠军直接部署 + GET /servitize/cast-deployment/current 轮询端点，与本次修复同属 S5 部署链路且自洽） |
| 1321 | 2026-11-09 | `15763684` | test | test(agent): 向导第五步标题断言同步——「服务化发布」→「启动与服务化」（3e6fe2e4 文案改版漏改测试断言，CI 两连失败同根因：AgentCenterPage design step rail 用例） |
| 1322 | 2026-11-08 | `0a852e1a` | feat | feat(agent): 真实实验合同——S3 默认百分百全量训练，抽样上限改用户显式opt-out（向导第一步「数据与训练真实性」开关） |
| 1323 | 2026-11-08 | `51856265` | feat | feat(servitize): 「启动并服务化」完整链——按配方铸造最优/集成模型新建部署再绑定服务化 |
| 1324 | 2026-11-08 | `dddbcabd` | feat | feat(llm): 编辑模型配置「推理等级」改竖排逐行编辑——每个等级单独一行（输入框+行尾删除），底部「添加等级」，替代横排 tags 选择器（ZCode 同款样式）；等级增删改仍联动映射模板自动生成（留空时）；原横排单行 label 重写为多行结构（该行曾混入不可见字符致 JSX 解析失败，git restore 后重放改动根治） |
| 1325 | 2026-11-08 | `3e6fe2e4` | — | ui(wizard): 第五步标题「服务化发布」改「启动与服务化」（英文 Launch & Serving）——与该步两个提交按钮（启动智能体/启动并服务化）语义对齐 |
| 1326 | 2026-11-08 | `94127557` | fix | fix(chat): 新建会话重置缓存命中率显示（旧会话的「最近一次请求」统计不再带入）；命中率只显示百分比，去掉括号内的具体 token 数 |
| 1327 | 2026-11-08 | `f7a7bff0` | fix | fix(chat): 复制ID加 execCommand 兜底（clipboard API 权限受限/非安全上下文时失败——嵌入浏览器实测暴露） |
| 1328 | 2026-11-08 | `7aaf4a48` | feat | feat(chat): 会话行操作菜单——删除按钮换「...」Dropdown（重命名/置顶/复制ID/删除，全部真实实施）：置顶新增 pinned 字段持久化（KV 会话数组，无迁移）+ 列表端点置顶优先排序 + 行内图钉标记 + 删除二次确认；清理 renameSession 死代码与无引用旧 deleteSession |
| 1329 | 2026-11-08 | `c1cdea14` | fix | fix(chat): 两处验收修正——①v2-shell 全局 6px 圆角(!important)压过 shape=circle 致发送/停止按钮变方角，补 ant-btn-circle 50% 例外规则；停止按钮改白底圆形+红色实心方块（小于圆形）；②命中率分母修正：anthropic 语义 input_tokens 不含缓存读，总输入=cache_read+cache_creation+input（曾只拿 input 当分母出 976% 荒谬值），提取逻辑抽 _extract_cache 补三形态单测，hit 超 total 截断 |
| 1330 | 2026-11-08 | `768efe01` | fix | fix(chat): 中途停止时若思考阶段无输出显示「已停止，未生成内容」而非「无返回内容」（思考型模型 low 档先思考后输出，delta 空窗期点停止实测暴露） |
| 1331 | 2026-11-08 | `e258a203` | fix | fix(chat): 流式缓存命中提取补 anthropic 形态（cache_read_input_tokens/input_tokens）——deepseek 实为 /anthropic 兼容端点，原只认 openai 两形态致 cache 恒缺 |
| 1332 | 2026-11-08 | `50adb159` | feat | feat(chat): AI对话流式回答+停止生成+缓存命中率——新 /api/chat/stream2（与 /chat 全参数：附件/思考强度/KB/工具编排往返；编排命中一次性 reply 事件、普通消息逐 delta SSE；上游 usage 提取缓存命中 tokens；流式直连补 egress 审计不再绕过）；前端 send 改 fetch SSE 增量渲染、发送圆形按钮生成中变方块停止（AbortController 中止保留已生成部分）、容量弹层平均缓存命中率显示上游真实值（原占位 —）；旧 /stream 退役待清理 |
| 1333 | 2026-11-08 | `5468a3c6` | test | test(llm): 三文件 chat_completion mock 补三元解包（contracts/executor 368/optimization_report）——run 42457461342 实证遗漏；103 绿 |
| 1334 | 2026-11-08 | `89c34628` | test | test(manifest): 补登记 test_chat_tool_orchestrator（并行会话新增文件未入 week 归属，套件清单门禁实证） |
| 1335 | 2026-11-08 | `0d91296e` | fix | fix(chat): save_insight 引导问句去 spot_weld 字面量——泛化门禁禁产线源带域字段名（run 42455714912 实证；示例不应写死领域名） |
| 1336 | 2026-11-08 | `d1f98742` | docs | docs(plan): 配置即用批次记录——思考预算自动隔离/断线重连/思考留档+5轮智能体3轮对话真实验证 |
| 1337 | 2026-11-08 | `8a51e162` | feat | feat(llm): 配置即用——推理型模型直跑智能体/AI对话（思考预算自动隔离+断线自动重连+思考留档） |
| 1338 | 2026-11-08 | `61f636bf` | fix | fix(llm): 推理映射模板不再把档位名当 thinking.type——deepseek 只认 adaptive/enabled/disabled，旧模板生成 type:"low" 致上游 422、思考强度档位一开对话就哑（实测暴露）；模板改普适合法形态（关闭档 disabled/其余 enabled），补 422 守卫测试；存量两个 deepseek 档案映射数据已修（low→enabled） |
| 1339 | 2026-11-08 | `ed887202` | fix | fix(agent): 按配方建任务数据集兜底 + executor 数据集缺失显式拒绝——配方 guidance 不含 dataset_artifact_id 时（向导固化本就不写）此前造出 None run，executor str(None) 过 UUID 解析线程 CRASHED（实测暴露）；现兜底项目最新用户数据集（排内部归一化工件），无可兜底明确报错；executor 对 None 抛 AgentRunNotExecutable 落 waiting_escalate 不再 CRASHED |
| 1340 | 2026-11-08 | `a03c9647` | fix | fix(chat): 编排器确认分支补 save_insight（执行层强制确认但编排漏判，直接执行被 ToolConfirmationRequired 拒后错误透传给用户） |
| 1341 | 2026-11-08 | `0cd1c6f0` | fix | fix(chat): 工具数据集清单/名称解析过滤内部归一化工件（source=normalized 的 normalized.csv 是导入管道中间产物，官方列表一直隐藏，工具侧此前误列出）——Python 层过滤与官方端点同口径，metadata NULL 安全 |
| 1342 | 2026-11-08 | `6ebbf9f1` | style | style(chat): guided 指引文案去重（标签已含工具名） |
| 1343 | 2026-11-08 | `bf93d204` | fix | fix(chat): 工具编排预筛词表扩充（创建/建模/任务/查一下等），「帮我创建自动建模任务」此前未进编排器 |
| 1344 | 2026-11-08 | `7a22290c` | test | test(chat): 编排器测试 enabled 打桩补 guided 工具集 |
| 1345 | 2026-11-08 | `b5756089` | fix | fix(chat): 编排器两处修复——解析器改显式分派（_RESOLVERS 字典加载期绑定导致测试替换失效）、路由放行 guided 工具（create_automl_task 等曾被意图过滤提前丢弃） |
| 1346 | 2026-11-08 | `493107e3` | feat | feat(chat): 白名单工具改自然语言编排——对话中直接说「查点焊项目的数据集」即可：意图路由/缺参追问/名称确定性解析/写类文字确认/LLM 总结汇报（tool_context 往返+前端进行中状态条可取消）；「白名单工具管理」弹窗改纯全局启停配置界面；补齐 6 个工具真实 handler（数据集清单/预览/训练状态/闭环状态/按配方建任务/下线 API），复杂写类（建AutoML/闭环/发布API）返回页面指引不假支持 |
| 1347 | 2026-11-08 | `24c28d2b` | feat | feat(chat): AI对话「+」菜单四项统一为独立弹窗——附件（本地图像多模态/文本注入，随消息发给大模型）、知识库、系统提示词各自弹窗替代合并「对话设置」、白名单工具改弹窗并去掉输入框上方面板；容量圆圈改读模型配置 context_window（effectiveModelConfig 与弹层同口径）；后端 /chat 增 attachments 契约（图片 data URL 校验/文本 80k 上限），网关三格式多模态 content 映射（anthropic image/base64、responses input_image） |
| 1348 | 2026-11-08 | `863c1fe0` | feat | feat(llm): AI对话会话栏改为页面级左侧栏——会话栏移出聊天 Card（宽 210px 独立面板：新建会话按钮 + 会话列表单击切换/双击重命名/删除/消息数，上限 50 条），右侧聊天 Card flex:1 占满剩余宽度 |
| 1349 | 2026-11-08 | `7720a797` | feat | feat(llm): AI对话页布局调整——去掉右上角「新建对话/会话/对话配置」三按钮（配置入口保留在输入框左侧 + 菜单）；新建会话按钮移至输入框左侧，其下常显会话列表（单击切换/双击重命名/删除按钮），会话栏与输入框等高 |
| 1350 | 2026-11-08 | `f288f217` | style | style(llm): AI对话上下文容量去掉 tok 后缀 |
| 1351 | 2026-11-08 | `37d54020` | style | style(llm): AI对话模型选择弹层再缩小 290→250 |
| 1352 | 2026-11-08 | `d8f7aae1` | style | style(llm): AI对话模型选择弹层缩小 330→290（用户反馈尺寸过大） |
| 1353 | 2026-11-07 | `eb901a69` | docs | docs(plan): 编排智能体重训批次记录（agent_retrain_threshold 算子/白名单转发/E2E 全链/状态机死锁修复/Mimosa 死锁第 2 次处置） |
| 1354 | 2026-11-07 | `c6b39cc7` | feat | feat(orchestration): 编排接入智能体重训——新增 agent_retrain_threshold 算子（闭环自动化分类）+编排引擎重训白名单转发 |
| 1355 | 2026-11-07 | `84633bfd` | feat | feat(llm): AI对话弹层三处细化——模型行只保留输入类型徽标（移除容量/默认徽标，行自然变窄，弹层 380→330）；思考强度滑杆圆圈加大至 20px 并去除方形阴影边框（handleStyle+styles.handle 双写兼容）；上下文容量预算读所选模型 context_window（此前写死 32K，图二 4/32.0K 未随配置变化） |
| 1356 | 2026-11-07 | `36c234e8` | feat | feat(llm): AI对话弹层默认单面板（供应商头+模型列表+思考强度/容量），供应商列表改悬停/点击供应商头时向左飞出（ZCode 式），选择后自动收起；管理模型链接修正为 /llm-gateway；供应商头加 API 徽标与 › 箭头 |
| 1357 | 2026-11-07 | `8e42399c` | docs | docs(plan): 遗留清理批次记录（target_semantics 生产方/recall 展示/Mimosa 深扫复核归档——HIGH 4 类均对应既有防线或设计内功能） |
| 1358 | 2026-11-07 | `2affdd6b` | feat | feat(agent): 遗留双修——①target_semantics 生产方落地（固化 content 带目标列取值，auto_servitize 三资产起草不再 cannot-derive-error-classes 降级，ambiguous 全量走发布批准人工核对）；②TrialSummary 读回 recall_minority+候选结果表「少数类召回」列（分类任务，多类/回归隐藏），与配方验收门禁/轻量口径同键 |
| 1359 | 2026-11-07 | `a8e0afbf` | feat | feat(llm): 三处展示对齐用户实测反馈——①模型行徽标对全部模型生效（effectiveModelConfig：未配置回退推荐默认 128K/文本+视觉，共享工具供 GatewayPage/AIChat/编辑预填复用）；②向导模型选项按组名聚合「供应商-模型名」（组名取组内最短档案名，修复克隆体名带 ·model_id 后缀导致分组散乱）；③AI对话弹层改 ZCode 双栏——左栏供应商列表（点击切换+启用状态点+管理模型入口），右栏仅显示所选供应商下开启的模型（上下文容量+输入类型徽标）+思考强度滑杆+容量读配置；向导选项文案改「供应商-模型名」 |
| 1360 | 2026-11-07 | `327f8429` | feat | feat(llm): 大模型管理/AI对话/向导三处样式与交互细化——模型行去掉档案名/格式/默认徽标（只留模型 ID+上下文容量+输入类型徽标）；AI对话弹层供应商头可点击进入供应商切换列表（显示各供应商模型数），模型列表只显示所选供应商下的模型，思考强度/上下文容量仅模型视图显示；新建任务模型选项改「供应商-模型名」格式 |
| 1361 | 2026-11-07 | `29166236` | test | test(agent): fixate 版本计数用例夹具补 guidance 快照——幂等回填（legacy 配方补版本）会多打一版破坏断言，回填行为本身正确（存量配方升级合同） |
| 1362 | 2026-11-07 | `fcac4fc0` | docs | docs(plan): P2-2 稀疏宽表列白名单批次记录（迁移 97/真实对照实证/迁移手动操作序列） |
| 1363 | 2026-11-07 | `ee8b0b7e` | fix | fix(loop): 重训模式切换校验双向设防——此前仅 agent 方向校验进行中状态，engine 方向不设防会让在途重放 run 变孤儿（E2E 操作中暴露） |
| 1364 | 2026-11-07 | `a5c34335` | feat | feat(loop): 闭环重训特征列白名单（迁移 97 retrain_input_columns）——稀疏宽表 0 行幸存根治：缺列行被引擎 dropna 整行剔除（train_v2_full 87 列 2180 行 0 幸存实证），配置列集后引擎仅对选定列 dropna/取特征；trigger_retrain_job/agent 铸造转发 params.input_columns；API/配置视图/LoopConfigModal tags 输入+i18n zh/en；engine/agent 两模式共用 |
| 1365 | 2026-11-07 | `059b883c` | docs | docs(plan): P2-1 门禁键对齐批次记录（引擎 recall_minority 全链贯通/换模门禁恢复/worker 镜像坑/熔断与增量双例实证） |
| 1366 | 2026-11-07 | `936d860c` | feat | feat(llm): 模型配置全链路生效+AI对话/向导模型选择分组——GatewayLLMConfig 携带 model_config，「编辑模型配置」的推理等级/映射在网关实际应用（apply_reasoning_mapping 安全求值三元链，等级→参数合并请求体，不执行任意代码）；chat.py 放宽 thinking_level 接受自定义等级 token；AI对话思考强度滑杆读所选模型 reasoning_levels（未配置回退默认四档）、上下文容量显示 context_window、模型列表按供应商分组；新建任务模型选择 optgroup 分组；大模型管理模型行显示配置徽标（上下文容量/输入类型）、最大输出 Token 同步 profile.max_tokens（网关实际消费） |
| 1367 | 2026-11-07 | `a584a47a` | feat | feat(automl): 引擎候选补二分类 recall_minority 输出+恢复 agent 换模配方门禁兜底——classification_metrics 返回 (auc,f1,recall_minority)，少数类=验证集最少样本类（与轻量训练器/配方门禁 PRIMARY_METRIC 同口径），贯通 trial attrs/家族摘要/集成 metrics/all_results/registry fallback/best_model 全链；修复闭环换模门禁键不对齐 missing-veto 永久拦死（8 个 f1 0.98+ 候选全被拦的 E2E 死锁），agent 换模重新传入本轮固化配方门禁 |
| 1368 | 2026-11-07 | `a4115151` | docs | docs(plan): 闭环智能体重训 P1 真实平台 E2E 全链通过记录 + 五缺口修复/三既有缺口台账 |
| 1369 | 2026-11-07 | `37865821` | fix | fix(loop): agent 换模停用配方门禁兜底——固化 gates 为轻量口径（recall_minority），引擎候选输出 accuracy/auc/f1 无该键，missing 一票否决永久拦死换模（E2E 实证：8 个 f1 0.98+ 候选全被拦）；验收把关由重放 run 的 S4 硬门禁承担，门禁键映射对齐留独立批次 |
| 1370 | 2026-11-07 | `3cce628e` | fix | fix(agent): 冒烟行列上限 32→200（对齐宽表上限）——87 列数据 32 截断后缺部署模型特征列，闭环 predict 走点焊特征桥要求波形列必挂（E2E 实证） |
| 1371 | 2026-11-07 | `3f462d47` | fix | fix(agent): servitize 闭环回流改 legacy 直通——S2 特征脚本（def transform 沙箱契约）与闭环 python_script 算子契约（result= 赋值）不同构，硬塞 script 模式在冒烟/回流必挂（E2E 实证）；回流记录已含部署模型特征列，legacy 直通即可，脚本桥接留独立批次 |
| 1372 | 2026-11-07 | `2a9a9501` | fix | fix(agent): 固化构造器补 smoke_row 生产方——servitize 的 dry-run 冒烟此前有消费方无生产方（smoke_row 只存在于测试夹具），档案页 servitize 对任何固化配方都挂 RECORD_INVALID；runner 从 dataset_frame 首行生成（JSON-safe 清洗+32 列截断） |
| 1373 | 2026-11-07 | `cc5ee92f` | fix | fix(agent): auto_servitize 固化改用 build_fixation_content 统一构造器——inline content 缺 feature_script，档案页凭该配方续服务化时 script 模式校验必挂（闭环 agent 重训 E2E 实证）；顺带修 recipe_id 未写回 run.result_json 的既有遗漏（致 fixate 幂等失效） |
| 1374 | 2026-11-07 | `539685b5` | docs | docs(plan): 闭环智能体重训模式 P1 批次记录（迁移 96/增量触发/护栏/合同/测试面） |
| 1375 | 2026-11-07 | `3cf8507a` | feat | feat(loop): 闭环智能体重训模式 P1——retrain_mode=agent 复用固化配方重放 S1→S4 验收后引擎铸造换模 |
| 1376 | 2026-11-07 | `2ca7695a` | fix | fix(llm): 克隆档案直接复制源密文而非重新加密——Fernet 非确定性，重新加密产生不同密文会拆散按密文归组的存量档案（线上实测：deepseek-v4-pro 克隆体被分进独立组）；密文同源保证 Key 一致与分组稳定 |
| 1377 | 2026-11-07 | `7db3c960` | fix | fix(llm): 供应商身份用 provider_group 列（迁移 20261107_95）——此前档案无分组字段，前端只能按 host 聚合，重复添加同名供应商必然并入已有组；现在 create 每张模板卡生成新组（DeepSeek2 独立条目）、clone/候选一键添加继承源组（模型归入本供应商）；存量按 URL+Key 相同归组；前端分组改按组键聚合，组标题=组内默认档案名；在线清理伪造 deepseek-chat 档案 ×2 |
| 1378 | 2026-11-07 | `89eb68af` | feat | feat(llm): 大模型管理四项交互细化——模型配置弹窗「高级配置」默认收起；智能配置关闭时自动填入推荐配置（空字段补默认值/推理等级缺省 disabled-low-high 并生成映射模板，已填不覆盖）；左栏只显示已添加供应商（未配置模板项经「添加供应商」加入后出现）；添加供应商选模板后自动创建（裸 base+默认模型，无 Key）并自动选中，提示在右侧填写 API Key，自定义供应商保留表单 |
| 1379 | 2026-11-07 | `956c3ec9` | docs | docs(plan): 知识中心 i18n 收口+轮8六绿推送记录 |
| 1380 | 2026-11-07 | `f9b412cc` | feat | feat(llm): 推理参数映射对齐 ZCode 表达式形态——等宽代码文本域（9 行）+ 截图同款示例占位；按已配推理等级自动生成三元链映射模板（reasoningLevel == "level" ? {"thinking":{"type":...}} : ...），等级变化且映射为空时自动填充、不覆盖手写内容；buildReasoningMapping 导出+单测 |
| 1381 | 2026-11-07 | `0483fd25` | feat | feat(llm): 「添加模型」「编辑模型配置」弹窗对齐 ZCode 模型设置——智能配置开关+模型 ID+上下文窗口+最大输出 Token+高级配置（输入类型 文本锁定/图片/视频/PDF、模型能力 结构化输出/联网搜索/系统消息、推理等级标签+、推理参数映射）+重置表单/取消/保存页脚；model_config_json JSON 列（迁移 20261107_94）贯通 create/clone/update/Out；「添加模型」走克隆端点带配置，「编辑」铅笔改绑配置弹窗（仅更新 model_id+配置） |
| 1382 | 2026-11-06 | `1a61c316` | feat | feat(llm): 大模型管理对齐 ZCode 模型设置样式——模型行图标化（测试/编辑无文字按钮）+ 开关改绑 enabled 列（多模型可同时开启，迁移 20261106_93，is_default 仅标记平台默认经编辑表单设置）；行内删除按钮移除；模板 api_url 全改裸 base；模型目录自动获取（blur 触发）+ 未配置模型候选行一键克隆；新增档案预填名自动去重修 409；供应商头部菜单重命名/删除 |
| 1383 | 2026-11-06 | `8571495e` | feat | feat(llm): 大模型管理交互修正——模型行恢复原四件套（测试/编辑/删除/开关，去模型级「…」菜单）；供应商头部「…」菜单改为重命名（组内档案统一改名）+删除供应商；右栏模型列表自动拉目录：未配置模型显示为虚线候选行，一键克隆添加（后端 POST /{id}/clone 复制源档案含 Key 仅换 model_id/name，前端无需明文 Key） |
| 1384 | 2026-11-06 | `a4425c1a` | — | i18n(kb): 知识中心内容组件全量接入词典——kbcenter zh/en 段补 38 键（parity 锁定齐平），KnowledgeCenterContent 全部硬编码改 text.*：操作提示（创建/绑定/更新/否决/删除及 {n} 插值）、知识库表（名称/描述/文档数/操作列、管理文档、删除确认、系统分区不可删、空态、底部提示）、经验表（命中/成败列、条目删除确认）、新建知识库弹窗（表单标签/校验/占位）、绑定弹窗（选择知识库/提示语）、编辑绑定弹窗（系统锁定 Alert/总开关/项目范围/AI 对话/S1/top_k/触发方式选项/经验同步/置信度门槛双标签）、经验预览抽屉（情况/教训/动作/来源任务）；测试 mock 改用真实 zh 词典（手抄子集随键集增长漂移，本次已漂移致断言失败）；组件内仅保留测试兜底中文（\|\| 后备），tsc 全绿 |
| 1385 | 2026-11-06 | `4462e42c` | fix | fix(ui): 腾讯 TokenHub/小米 MiMo「获取 API Key」外链改为准确控制台地址（腾讯 cloud.tencent.com 登录直达 TokenHub 控制台、小米 platform.xiaomimimo.com/token-plan） |
| 1386 | 2026-11-06 | `84a6b046` | docs | docs(plan): 三遗留收口+轮7六绿推送记录（菜单同源/详情页父级页头/闭环全英文化；干净检出上栈） |
| 1387 | 2026-11-06 | `8e923b6f` | feat | feat(ui): 大模型管理五项打磨——①模型目录自动获取：表单 Base URL/API Key 齐备 blur 即拉取，去手动「获取」按钮；②模型行去掉独立删除按钮；③供应商模板 api_url 全改裸 base（13 家，协议路径调用侧拼接）；④模型行改「…」菜单（重命名弹窗+删除确认，去独立编辑按钮）；⑤腾讯 TokenHub/小米 MiMo 补「获取 API Key」外链；测试更新（picker 定界+更多操作菜单交互+antd 两字中文按钮空格正则） |
| 1388 | 2026-11-06 | `60f71382` | feat | feat(llm): 档案 Base URL 存裸 base（对齐 ZCode 模型设置/供应商文档惯例）——llm_base_url 剥已知协议后缀存库，调用侧 normalize_llm_endpoint 内部拼接（探测/聊天/拉模型已接入）；迁移 20261106_92 把存量完整端点剥回裸 base；worker 等其它服务经调用侧规范化兼容裸 base |
| 1389 | 2026-11-06 | `d3232e65` | fix | fix(llm): 裸 base 档案探测/聊天 404——normalize_llm_endpoint 按 provider 补全端点后缀（anthropic→/v1/messages 等），接入探测/聊天配置/创建/更新全链路；迁移 20261106_91 规范化存量档案 URL（真机：DeepSeek 存 /anthropic/ 裸 base，探测与聊天全 404）；获取模型列表派生路径 404 回退源站根 /models |
| 1390 | 2026-11-06 | `9e05068c` | fix | fix(llm): anthropic 格式供应商探测/拉模型 404——探测此前 Bearer-only 且缺 anthropic-version（真机 DeepSeek anthropic 端点要求 x-api-key + anthropic-version）；_post_chat/_provider_headers 按 provider 选认证头；获取模型列表派生路径 404 时回退源站根 /models（DeepSeek /anthropic/v1/models 404、原生 /models 存在） |
| 1391 | 2026-11-06 | `72d0e53f` | feat | feat(ui): 大模型管理改版为双栏供应商设置（仿 ZCode 模型设置）——左栏供应商分组列表（常用/国际/自定义，图标+状态点：绿=默认在用/橙=已配置/灰=未配置），右栏供应商详情（名称+启用开关+更多菜单：测试连接/设为默认/删除供应商；Base URL/API 格式/API Key 组级保存对组内全部模型生效+获取 API Key 外链；模型列表行：格式/用途徽标+测试/编辑/删除+默认开关，+添加模型自动带入模板）；选中改派生式跟随默认档案（修复档案异步载入后停留在空模板项）；测试更新至新交互（picker testid 定界+行内 role 查询+i18n mock 补 lang=zh） |
| 1392 | 2026-11-06 | `3a753ba1` | style | style(model-library): 注册模型「版本」里待审批版本的「批准」按钮改绿色描边（Button color="green" variant="outlined"），与红色「拒绝」按钮成对（明暗主题均为绿色描边）；测试断言按钮类名 ant-btn-color-green/ant-btn-variant-outlined 且拒绝按钮保持 ant-btn-dangerous |
| 1393 | 2026-11-06 | `60dc4919` | — | ui: 页面标题统一三遗留收口——①菜单名单一真源：i18n nav 补 announcements/audit/settings/llm_usage/agent_new/agent_tasks/agent_recipes 7 键（删 portalGroup 等 5 个零引用死键），AppLayout 顶栏板块名改读 PageHeading.SECTIONS、侧栏全部菜单名经 navTitle（页面名与菜单名永久同源）；②详情页统一页头：PageHeading 支持 parent（「板块 / 父级菜单 / 详情」父级可点击返回），接入任务详情/建模任务进度/闭环任务/知识库详情/项目详情/知识库/知识中心独立路由/模板向导/标注工具/算法目录，画布工作区标题胶囊补「应用编排」面包屑，清理 6 处被替代的 Title 解构与死导入；③闭环自动化全英文化：i18n 新增 demo_loop zh/en 双段约 115 键（parity 锁定齐平），列表页/配置弹窗/详情页全部硬编码改 tr（特征工程方式选项与收集比例选项改随语言构建，事件流标签 ev_* 键），英文模式页面/弹窗/表格/提示全英文（操作手册 markdown 正文与后端项目名为数据保持原文）；测试：模板向导 2 用例补 MemoryRouter、进度测试 router mock 补 Link（详情页头父级 Link 所需）；全量 92 文件 540 用例+tsc+build 绿，浏览器中英文截图验收闭环列表/弹窗/知识中心通过 |
| 1394 | 2026-11-06 | `052de430` | fix | fix(ui): tokens 用量按天趋势图日期轴与图例重叠——grid.bottom 34px 只够一行，图例（bottom:0）与日期标签挤在一起；扩到 64px 留出两行间距 |
| 1395 | 2026-11-06 | `1ebd0eaf` | style | style(agent): 配方库按钮与任务列表统一——antd 链接按钮（版本 ▸▾ / 详情 EyeOutlined / 删除 DeleteOutlined danger+Popconfirm），替代 v2-chip 裸按钮 |
| 1396 | 2026-11-06 | `15f4f553` | — | ui(nav): 算法平台侧栏「建模与服务」拆为「建模」「服务」两组——建模：自动建模、模型训练、模型库；服务：闭环自动化、应用编排、API市场（按用户指定顺序，闭环自动化排在应用编排前；英文 Modeling/Serving），菜单项与路由不变；AppLayout.test 新增用例锁定四组名称、成员与顺序（中英文）。平台说明文档「侧边栏菜单」一节原为改版前 16 项平铺清单（含已不存在的折叠按钮、「点 Logo 回工作台」），按现行顶部板块与各板块侧栏分组重写 |
| 1397 | 2026-11-06 | `84a8f18b` | feat | feat(agent): 配方库详情/删除+AutoML 视图智能体训练删除——GET /agent/recipes/{id}（配方字段+全部版本+当前版本完整内容，详情页展示用）与 DELETE（级联删版本，admin/创建者，404/403 齐全）；配方行加「详情」（弹窗：基础/门禁/重训配置/特征脚本/版本树）与「删除」（Popconfirm 确认，删除后刷新）；AutoML 视图智能体行加「删除」（Popconfirm 确认删整条运行，运行中隐藏——后端本就拒绝活跃删除） |
| 1398 | 2026-11-06 | `2e57e717` | fix | fix(dashboard): 删除两个免登录工作台接口 /api/dashboard/top-models、/recent-activity——无需登录且不按项目过滤，工作台改读注册表后前端已不再使用；随之无用的 ModelLibrary/Dataset 导入一并删除（/model-library/stats/summary 与 top_models_by_score 保留）。测试同步：test_api_model_library test_13 去掉 top-models 段（保留 stats/summary 排序断言）、test_api_projects test_16 去掉 recent-activity 段（保留项目删除后旧数据集脱钩断言），新增 test_11b 守住两接口不再出现。开发计划记录同批模型库 9 个无效候选清理（删前全库排查引用、整表备份、经正常接口删除、被编排/标注使用的模型文件保留） |
| 1399 | 2026-11-06 | `a8ff3c63` | docs | docs(plan): 页面标题统一批次——共享栈前端镜像已替换上栈（工作区与 HEAD 一致后） |
| 1400 | 2026-11-06 | `c3a1e2a3` | — | ui: 工作台页接入统一页头（算法平台 / 工作台，保留并行会话新增的 15 秒刷新时钟于操作位）+ 删除已无引用的 v2-crumb 样式；计划文档记录页面标题统一批次（根因 5 种写法并存、改动、验证与遗留） |
| 1401 | 2026-11-06 | `72c542ec` | — | ui: 清除基础设施 5 页正文内嵌的重复页名标题——Kubernetes 集群/集群治理/作业运行/镜像目录/Notebook 会话的工具栏自带 h4 页名与统一页头重复（同公告管理双标题一类问题，浏览器验收发现），删除内嵌标题并把项目选择/刷新/登记等操作移入 PageHeading 右侧操作位（标题左、操作右同一行，与全平台一致）；用户管理页平台账号表的分区标题「用户管理」与页头同名，改为「平台用户」；全量 92 文件 539 用例+tsc 全绿，dev 环境截图验收中英文均正确 |
| 1402 | 2026-11-06 | `86b9d804` | feat | feat(agent): 白名单硬约束智能体训练族+决策按钮双入口+AutoML 列表显示智能体训练——训练器补齐目录 8 族（LGBM/XGB/CatBoost/GBDT/ExtraTrees/MLP，logistic 仅全族模式），白名单非空时只训练勾选族（用户要求"必须使用勾选的"，真机 43e908e7 勾 8 族却出现 logistic）；runner 经 hints 传白名单；「⏸ 未达验收标准」结果框内同样渲染采纳/驳回按钮（此前仅档案顶部一处，用户反馈看不到）；智能体中心 AutoML 视图合成显示智能体 S3 训练行（带「智能体」徽标链接回任务详情，此前智能体训练不可见） |
| 1403 | 2026-11-06 | `63c53935` | fix | fix(dashboard): 算法平台工作台数据实时化+恢复「API市场」菜单——「最近模型版本」改读注册表（新增 GET /api/dashboard/recent-model-versions：按注册时间倒序、需登录且按项目权限过滤、运行中部署标已发布），与「模型版本」KPI 同口径，模型删除后随之消失（此前读模型库候选表按分数排序，注册模型全删后仍列旧候选）；恢复 15 秒自动刷新+切回页面/他页改动数据即刷+页头更新时间（旧仪表板的轮询未随改版迁移）；「算法覆盖」改为各算法被多少模型版本采用并显示算法名（stats 新增 model_algorithm_coverage；原 algorithm_coverage 是内置算子类别、字段为 category，前端读 name 导致只显示数字）；删页头「原全局仪表板收拢为算法平台首页」说明句；侧栏「建模与服务」末尾恢复 API市场（4da4800f 对齐预览稿时移除，页面路由一直在） |
| 1404 | 2026-11-06 | `eeb4ec85` | — | ui: 全平台页面标题统一为「板块/页面名」——新增 PageHeading（板块与分隔符弱化色、页面名主色、操作位统一 v2-pagehead-actions）；页面名取侧栏菜单名（navKey→t.nav 真源，缺失回退 NAV_FALLBACK，parity 测试锁定两表一致，测试 i18n mock 免改）；V2PageFrame section 必填（tsc 防漏）；修复用户报障：用户管理缺板块名、公告管理/大模型管理/Tokens 用量双标题（v2-crumb+h2 重复）、闭环自动化/应用编排无标准页头（标题藏在卡片内）；同批统一工作台外 30 个菜单/总览页（训练/项目/数据标注/提示词/AI对话/知识图谱/API市场等自绘 h3/h4 标题），页面名与菜单对齐（K8s 集群→Kubernetes 集群、计算资源管理→计算资源、项目列表→项目管理、模型注册与推理运维→模型库、实验与训练运维→模型训练、标注任务→数据标注、Tokens 使用统计→Tokens 用量）；工作台页（AlgoOverviewPage）页头改动随并行会话该页改造一并提交，v2-crumb 样式暂留至其落地；全量 92 文件 539 用例+build 全绿 |
| 1405 | 2026-11-06 | `81949f4d` | feat | feat(agent): 升级态人工决策闭环+算法白名单接线——POST /agent/runs/{id}/decision（accept 落 accepted 回填冠军实测指标/reject 落 cancelled，escalation.resolved 决策留痕，非升级态 409，创建者/admin）；「算法白名单」接通消费链（此前 algorithm_scope 零消费方勾选形同虚设）：配方固化 retrain_algorithm_ids→服务化闭环配置（迁移 20261106_90）→重训下发引擎搜索族；档案面板升级块加「人工采纳/驳回」按钮+备注+留痕展示；向导白名单文案明确两处作用域 |
| 1406 | 2026-11-06 | `1bcfb3c8` | fix | fix(agent): 任务详情页「项目」恒显示 -（详情接口 project_name 硬编码 None，与列表同口径外联 Project 解析）；移除「刷新」按钮——运行中任务已有 10s 自动轮询、终态任务档案不再变化，手动刷新对两类任务都无意义 |
| 1407 | 2026-11-06 | `1c03f550` | test | test(agent): launch 异步线程生命周期收口——launch 测试等待 terminal 后再等执行线程（agent-run-*）退出（含 distill 落库）再返回；修复线程生命周期跨越测试边界导致的跨用例污染：异步 distill 延迟落地吞后续用例 mock reply、source_tasks 错位归属（run 42175434755 CI 实证 actual=[launch run]≠expected=[distill run]）；三连 fresh-DB 9/9 全绿验证 |
| 1408 | 2026-11-06 | `6ea45477` | docs | docs(plan): 集成全模块真实数据实测记录——train_v2_full 两路径实测（采纳/未采纳）、注册→ONNX→部署→推理、闭环重训换模集成、编排消费；换模路由缺陷修复 6678dfc8；智能体集成两轮正常工作（终态 MAX_ROUNDS 为门禁如实拒绝） |
| 1409 | 2026-11-06 | `05f2b23a` | fix | fix(annotation): 标签列定义手动/自动统一并让约束真正生效——修逐字失焦（卡片 key 含随名称变化的 machine_key）与枚举不落库（labelSchemas 强制清空 enum_values，门户因此退化为自由输入）；规则统一为字符串仅枚举、整数/浮点枚举或范围二选一（退役枚举值且范围），枚举至少一个对应类型值且不重复，范围必填上下限且含边界；门户枚举列平铺全部值只能点选、范围列显示范围并自由填写，非法值就地提示且不能保存；自动策略取值同样受约束；顺带修 b1588fdf 回归：发现预览首轮 queued/running 即停轮致向导卡在生成中 |
| 1410 | 2026-11-06 | `6678dfc8` | fix | fix(inference): 闭环换模后默认 predict 仍打旧模型——换模只轮换 revision（旧键载旧模型、别名由 reconcile ≤60s 预载），不带 rollout 路由键的调用永远路由 deployment.id 旧键（真实数据实测 716e5803 抓到：换模后 predict 仍返回 v1）；默认路径改路由最新 stable revision 别名，别名未预载窗口内窄条件回落旧键（仅 DEPLOYMENT_NOT_READY，别名真实推理错误照常上抛） |
| 1411 | 2026-11-06 | `b668db61` | docs | docs(plan): 判据③ 多采样第二批 4 臂全灭于网络（S1 ReadTimeout），环境级约束定性——多采样暂停待网络出口修复；机制面注入/隔离二次背书 |
| 1412 | 2026-11-06 | `382e271d` | feat | feat(loop): 闭环与编排重训支持集成——迁移 20261106_89 闭环配置新增 retrain_ensemble_enabled/top_k（服务钳制 2-5、API 校验、配置弹窗开关+成员数）、重训下发 ensemble；换模优先采用任务冠军（含被采纳的集成，此前候选同分恒选首个族）；编排「重训阈值」算子新增集成参数透传（画布字符串宽松解析）+节点面板中文名；智能体配方固化 retrain_ensemble→服务化映射闭环；分析报告集成特征重要性先归一再按投票权重加权（此前异构成员简单平均被 LightGBM 计数主导）；编排「应用模型」消费集成制品回归测试；新测试登记 week_manifest p3 |
| 1413 | 2026-11-06 | `8d807e21` | feat | feat(automl): 集成体可注册可上线——注册表四处统一候选口径（含 all_results 集成行）+单输出候选指标回填；ONNX 集成合成图（成员分别转换+ZipMap 去除+归一化权重加权+ArgMax/Gather 标签，整型/字符串标签）+MLP 补白名单+hard voting/嵌套/scaler 拒绝；引擎：评估成功集成无论采纳与否都持久化（未采纳可单独注册），采纳才替换冠军（model_artifact/best_score/特征重要性）；修复两处投票器从未使用算出的权重（引擎+智能体训练器，实为等权）+智能体集成拟合失败 NameError；详情页「已采纳为任务冠军」文案+未采纳行可注册 |
| 1414 | 2026-11-06 | `75c2341f` | test | test(manifest): test_automl_ensemble 补 week6 注册——并行会话终选层集成功能（892bbd8c）落地时漏注，第 5 次同类漏注；测试 5 用例直跑全绿 |
| 1415 | 2026-11-06 | `419e48c5` | fix | fix(agent): run_s4 max_tokens 1024→3000——S4 评审 JSON（findings/strengths/unsatisfactory/next_hints）在 280k 大数据任务上可超 1k tokens 被截断（781d9735 实证：硬门禁过但 S4 双截断契约失败转人工）；与 S1/S2 同取 3000（250s 连接寿命上限内，超长由重试自纠） |
| 1416 | 2026-11-06 | `892bbd8c` | feat | feat(automl): 平台引擎终选层多模型加权投票集成（方案一）——Top-K 家族 soft-voting，权重按 auc 占比，同 CV 协议评估、按 (auc,f1,accuracy) 不低于单模型冠军才采纳（持平取集成）；采纳时部署工件/best_model/MLflow 标签指向独立持久化的 ensemble.joblib；入口：训练 API ensemble 字段、trigger_retrain_job 转发、自动建模页集成开关+成员数（仅单输出分类） |
| 1417 | 2026-11-06 | `32a62d04` | feat | feat(agent): 向导三连追改+智能体 S3 多模型加权投票集成——第一步列表 560px 滚动+表头全选；第二步「数据分类」(表格/波形/未知)+新增「数据类型」列(int/float/string/日期,波形列 string(波形编码))；第三步白名单默认全勾+「集成学习」面板(前 2-5 名)；GuidanceEnsemble 合同(is_empty 纳入)/runner 经 hints 传训练器/档案 S3 留痕集成成员权重（训练器集成主体已随并行提交 08fa8bf5 入库，见计划文档） |
| 1418 | 2026-11-06 | `722b3ce2` | docs | docs(plan): 2026-11-06 多采样 A/B 结果与待办台账刷新——处理臂网络双败/对照臂 1 accepted 1 升级；判据③结论=收敛效率收益确证、统计显著性受环境网络约束；DB 池压测收官+心跳保活落地+工具 ::1 坑归档 |
| 1419 | 2026-11-06 | `08fa8bf5` | fix | fix(agent): AgentRun 心跳保活线程——S1/S2 长生成（280k 画像单阶段 12min+）期间阶段边界不提交、心跳冻结超 stale_after 600s 被恢复清扫误杀活任务（判据③实验两连实证的已知竞态正式修复）；execute_agent_run 内起 daemon 线程（AGENT_HEARTBEAT_INTERVAL_SECONDS=60s，独立会话 SA update 绕开 runner 事务边界，status 白名单内才刷新），finally 停止+join；测试注入 0.2s 周期验证刷新生效+线程无泄漏；logger 模块化补齐 |
| 1420 | 2026-11-06 | `b119203f` | feat | feat(wizard): 列级指令表 30 列上限退役（全量列+420px 滚动+显示筛选不漏列）；波形识别改结构指纹——长编码串单元格（≥100 字符）判波形不写死列名（cve* 只是实例下次可能换名），VIN 类短 ID 不误判 |
| 1421 | 2026-11-05 | `eaeb89dd` | docs | docs(plan): CI 门禁收敛六轮记录——轮2/轮6六绿，boto3 动态 import 面教训+SHA 定界推送惯例固化 |
| 1422 | 2026-11-05 | `ea5060bf` | fix | fix(gate): spot_weld_automl.py 纳入泛化门禁 legacy 桥白名单并补 LEGACY_ADAPTER_ONLY marker——P3 拆分第二刀（0af3648e）新建的纯算法迁出件含点焊域字段名，未登记白名单致 test_production_source_forbidden_reference_gate_is_enforced 必挂（run 42000145765 实证）；桥拆出件随桥一并退役，marker 行置于 __future__ 导入之后（module 语句顺序合同） |
| 1423 | 2026-11-05 | `6ea7c66d` | feat | feat(wizard): 第二步数据形态单选退役改列级数据类型——列级指令表新增「数据类型」列（列/数据类型/指令），画像自动预填波形/表格可手改；GuidanceFeature 新增 column_shapes（is_empty 同步纳入），data_shape 缺省改中性 mixed |
| 1424 | 2026-11-05 | `1b571181` | test | test(frontend): JobRunsPage 加载更多按钮断言改等待式——run 41985352970 Windows 高负载实证：初次日志加载的 loading 解除晚于内容渲染，即刻断言 ant-btn-loading 必挂；与 run 41428207476（Wave 重渲换节点）同族，等待期内实时重查按钮节点 |
| 1425 | 2026-11-05 | `43d1e616` | test | test(e2e): model-inference lifecycle 按 v2 UI 重写并解除 test.fixme——发布运维抽屉保持 dialog role（标题不变）；访问令牌链路重命名对齐（创建访问令牌/访问令牌已创建/访问令牌明文/关闭已创建令牌）；新建发布表单策略 Select 默认 canary 无需交互；viewer 只读断言同步重命名；生命周期全流程保留（注册/批准双版本/部署启动/发布 preload-progress-complete/暂停恢复回滚/在线测试 v2→回滚 v1/viewer 只读） |
| 1426 | 2026-11-05 | `add07f72` | fix | fix(frontend): 运行档案空轮次文案按状态三分——运行中=正在 S1 长生成（含重试最长约 12 分钟）/终态=第 1 阶段即失败/仅 2026-10-27 前旧任务保留「早于落档案功能」解释（真机 1c586acf：S1 三连断连升级的新任务被误导性文案带偏排障方向） |
| 1427 | 2026-11-05 | `0af3648e` | refactor | refactor(services): P3 拆分第二刀——spot_weld_quality.py（3471 行/75 函数）抽 AutoML 搜索/聚类/评估配置纯算法块到 spot_weld_automl.py（422 行）：normalize 两函数+QUALITY_CROSS_VALIDATION_FOLDS+CandidateResult/select_best_candidate/_quality_*私有族/run_automl/ClusterResult/run_clustering 原位迁出，主模块 re-export 保持既有导入面（含 _quality_estimator_metrics 测试私有引用）；孤儿导入清扫（KMeans/PCA/silhouette_score/StratifiedKFold/train_test_split/roc_auc/f1_score/SEARCH_METHODS/SearchConfig/resolve_algorithm_families）；直接依赖块（注册模型加载）耦合 DB/artifact 留主文件待后续刀；直跑 119+新库 27 全绿 |
| 1428 | 2026-11-05 | `1fc90168` | fix | fix(agent): S3 标签自泄漏——目标列随 S2 特征表原样进训练器（真机 7c9415b1 fault 重要性 0.2938 居首+全指标 1.0 假完美根因）；训练前平台侧无条件剔除并档案留痕，前端档案面板显示剥离注脚 |
| 1429 | 2026-11-05 | `9a1c6bd6` | fix | fix(agent): S4 评审契约 ReviewAlignment 数字字段窄归一化——真机 7c9415b1 门禁过但 alignment[8..11].observed 裸数字违约整轮升级；coerce_numbers_to_str 仅此模型生效，其余契约仍 fail-closed |
| 1430 | 2026-11-05 | `57c927d2` | fix | fix(frontend): 智能体中心运行档案终止按钮红色方块放大并垂直居中——文本字符 ■ 换 10px 实体色块，借 v2-btn flex 布局自动居中 |
| 1431 | 2026-11-05 | `97e7fd5e` | chore | chore: .idea/ 整体移出版本库跟踪（用户指示）——IDE 本地配置目录不进版本库 |
| 1432 | 2026-11-05 | `7739454c` | chore | chore: .idea/.name 移出版本库跟踪——IDE 单文件打开不断重写致 git status 永久挂 M |
| 1433 | 2026-11-05 | `248a3c32` | fix | fix(frontend): 清剿 UTC 时区显示最后三处漏网——编排模板时间/基础设施相对时间/任务时长函数 |
| 1434 | 2026-11-05 | `854e7e0c` | fix | fix(deploy): 前端容器 nginx 代理改 Docker 内嵌 DNS 动态解析——backend 滚动重建换 IP 后 5173 全站 /api 502 根治 |
| 1435 | 2026-11-05 | `2ea187e3` | docs | docs(plan): topk_variance 修复补记 e2e 验证——同数据集第 1 轮门禁即过（此前三连拒）；新终态为评审层升级（完美指标泄漏怀疑，设计内）；发现并登记训练器 hist_gb importance 单特征 0.0 artifact（问题区第 8 条）；修正 waiting_escalate 不可 resume 的说法 |
| 1436 | 2026-11-05 | `cf9768c6` | fix | fix(agent): S4 topk_variance 硬门禁双重校准——噪声底自适应+合格候选过滤 |
| 1437 | 2026-11-05 | `d5582364` | fix | fix(deps): 恢复 boto3——CI 生产栈 MLFLOW_ARTIFACT_ROOT=s3:// 时 mlflow 客户端上传 artifact 在 s3_artifact_repo.py:148 函数内延迟 import boto3（静态零引用≠运行时不需要，瘦身误删致 experiment 集成训练 0.6s 必败 TRAINING_FAILED×2 复现）；wheelhouse 三轮子同步恢复；seaborn 维持退役（双平台全套测试证实用户链路真零引用） |
| 1438 | 2026-11-05 | `8a43fd92` | docs | docs(plan): demo_loop 存量 6 败标记已根治（6066860a conftest 密封前置）+ 开发库测试残留清理列为待办 |
| 1439 | 2026-11-05 | `6066860a` | fix | fix(tests): pytest 直跑密封兜底前移至 conftest——根因：conftest 模块级 import app.database 固化引擎 URL 先于各测试模块文件头的密封兜底执行，test_demo_loop 等 6 败实为用例静默写入共享开发库（已累积 239 个 demo-loop 测试项目/225 条闭环配置残留），历史残留 experiments.mlflow_experiment_id 与共享 mlflow 库小整数 id 撞 UNIQUE → 重训触发被兜底 except 吞掉 → enqueued=0；修复后 test_demo_loop 27 全绿 + 19 模块横截面 250 绿 + 迁移模块 9 绿；run_suite/CI 硬赋值注入路径不受 setdefault 影响（test_run_suite 验证通过） |
| 1440 | 2026-11-05 | `0a917630` | feat | feat(frontend): 前端死代码清理收官 + 字体全面开源化自托管——死导出 18 函数/i18n workflow 死段/CSS 死样式 581 行（spot-weld 废弃面板族/monitor-quality-warnings 整块等 40+ 选择器族，token 精确匹配防误删近似活类，样式守卫断言同步）/59 处未使用导入局部量清零/sync:manual 目标名修复；字体整改：全部 font-family 栈从专有系统字体（Aptos/Segoe UI/PingFang/微软雅黑/Consolas）与 Google Fonts CDN 切换为自托管 SIL OFL 1.1 可变字体子集（主前端 Noto Sans SC 400..800 + JetBrains Mono 400..700；annotator 门户 Inter+Noto 补齐并去 CDN 化），@font-face+unicode-range 落 public/fonts 附 OFL 许可证，antd 明暗 token/demo-showcase/内联样式同步替换；主前端 506 用例+build 全绿，annotator 130 用例+build 全绿 |
| 1441 | 2026-11-05 | `3c115914` | chore | chore: 清理零引用死代码并修复失效 import——后端 18 个全库零引用符号删除（重复包装/Protocol 壳/被替代实现）+ cluster_governance 失效 import 改指 cloud_resources（resource_group 模块不存在，resource_group 作用域 quota policy 必崩的潜伏 bug）+ requirements 退役零引用 boto3/seaborn（含 wheelhouse 同步）+ seed_algorithms.sql 死种子脚本；前端 3 个死文件（DataBrowserPage 未挂路由/ErrorAnalysisViewer/e2e/python.ts 已被 pythonExecutable 取代）；受影响 18 测试模块 226 绿（demo_loop 6 败为存量，stash 对照 HEAD 同败） |
| 1442 | 2026-11-03 | `8c3484c0` | fix | fix(portal): 首页门户四处修正——跳转目标/最近列表合并/健康度标注 |
| 1443 | 2026-11-04 | `8de5a053` | test | test(agent): chat-tools 白名单断言对齐启停配置改版——条目从字符串升级为 dict（tool/label/kind/enabled），断言按 tool 名集合判边界（危险工具不在/洞察工具保留），形状兼容两种旧形态 |
| 1444 | 2026-11-04 | `1c6aa725` | fix | fix(models): PlatformOption 补进 models 导入链——并行会话迁移 20261104_88 建表但模型文件未注册 Base.metadata，漂移门禁判「多余表」阻断生产 schema 升级，chat 工具启停/用量统计等 5 模块连环 no such table（模型版算子导入链同族教训，第 6 次实例：迁移+模型+导入三件套必须同批） |
| 1445 | 2026-11-04 | `e8841ff3` | fix | fix(chat): 补注册 chat_sessions 路由——漏提交导致远端多会话 API 404 |
| 1446 | 2026-11-04 | `a5611da3` | feat | feat(chat): 上下文 100% 自动压缩——LLM 摘要算法替换窗口减半 |
| 1447 | 2026-11-04 | `963bd338` | — | ui(chat): 容量圆圈缩至 14px；浮层删除「平均缓存命中率」及以下全部 |
| 1448 | 2026-11-04 | `fb44dfb7` | — | ui(chat): 容量圆圈空心化+变小；浮层去「携带窗口」字样；100% 自动压缩 |
| 1449 | 2026-11-04 | `4f738640` | — | ui(chat): 恢复多会话重写时丢失的模型+思考强度合并面板 |
| 1450 | 2026-11-04 | `0d294810` | — | ui(chat): textarea 背景透明——消除容器内嵌套白块，一体化融入输入容器 |
| 1451 | 2026-11-04 | `0e899d1b` | feat | feat(acceptance): 经验对比 harness 补 --control-only 与显眼项目名——处理臂基线 TREATMENT_BASELINE 固化（2026-11-04 实测 accepted：recall 1.0/f1 0.9836/acc 0.9857，280 行平衡拧紧样本+9 条 cross-domain 经验注入）；补对照臂数据时不再重跑处理臂；项目名改「集成判据A-B实验-*」防 UI 误清 |
| 1452 | 2026-11-04 | `13ddd601` | feat | feat(chat): AI 对话大改版——多会话/工具中文化/ZCode 式输入框/空心环形容量指示 |
| 1453 | 2026-11-04 | `6fa8b67d` | fix | fix(acceptance): 经验对比 harness 过期读——db.expire_all() 后再读终态（身份映射缓存返回创建时 pending 行，终态指标被读成 None） |
| 1454 | 2026-11-04 | `ff733176` | fix | fix(agent): run_s4 补 chat_completion_with_retry 必填 max_tokens——并行会话 LLM 重试改造（06143a48）漏改 S4 调用点，签名 keyword-only 无默认，运行期才 TypeError（局部测试只覆盖 retry 函数本身，S4 路径零集成覆盖——第五次局部验证漏网新形态：编译过运行炸）；S4 评审输出小，给 1024；S1/S2 的 3000 已有未动 |
| 1455 | 2026-11-04 | `8d93ed4b` | — | ui(chat): 模型+思考强度合并面板——对齐参考第二图 |
| 1456 | 2026-11-04 | `2fff13cb` | — | ui(chat): 上下文容量浮层对齐参考——粗进度条+分项占比+归一化修复 |
| 1457 | 2026-11-04 | `ae250177` | — | ui(chat): 输入区布局终版——右侧四元素：容量圆圈/模型/思考强度/发送 |
| 1458 | 2026-11-04 | `16d3003e` | — | ui(chat): 输入区重排——模型/思考强度/上下文容量内嵌输入框（对齐参考交互） |
| 1459 | 2026-11-04 | `bc193ca6` | fix | fix(acceptance): 经验对比 A/B 隔离与轮数——①对照臂退役全部 active（处理臂蒸馏晋升的新条目会被 RSI 命中注入对照臂造成污染，实测六条两臂各三）；恢复时只还原原 active 集，蒸馏新条目交由 RSI 机制接管；②--max-rounds 经 guidance_json 放宽迭代上限（默认 6，让两臂跑到门禁判定而非半途 AGENT_MAX_ROUNDS） |
| 1460 | 2026-11-04 | `d7fc68f9` | feat | feat(platform): 运行档案「终止」按钮 + Tokens 用量「重置」按钮 |
| 1461 | 2026-11-04 | `6fbf4e13` | fix | fix(acceptance): 经验对比 harness detached 扫清——project/artifact/profile/admin 四个 id 纯值捕获跨会话（ORM 对象随首会话过期） |
| 1462 | 2026-11-04 | `187aa571` | fix | fix(acceptance): 经验对比 harness 跨会话 detached——profile.id 纯值捕获后传入两臂（LLMProfile ORM 对象随首会话关闭过期） |
| 1463 | 2026-11-04 | `daa40d96` | feat | feat(security): 模型端口信封——生产者封口（消费侧 392dd1a6 已先行）：ml_operators 10 处 joblib 端口输出 + dl_operators 3 处 pytorch 包端口输出统一 seal_model_port_bytes 打包；消费端（apply_model 经 load_model_port、evaluation/visualization 直载点）验签解包，行为不变；工件→端口一跳不封（工件上传侧 HMAC+加载时验签已闭环守门，信封冗余且其测试文件正被 hook 锁定）；真引擎全链 fresh-DB 组合 167 passed 裁决（共享库 7 失败为既有漂移家族） |
| 1464 | 2026-11-04 | `392dd1a6` | feat | feat(security): 模型端口字节信封——消费侧接线（evaluation 5 处/visualization 2 处直载点接入 verify_model_port_bytes）：带信封字节验签后解包（篡改拒绝），裸载荷（存量工作流/平台生产者）照常放行；为生产者封口（ml_operators joblib.dump 站点）铺路——消费侧先行落地的原子性约束 |
| 1465 | 2026-11-04 | `8225da35` | fix | fix(agent): cancelled/superseded 终态任务无法删除 + 删除失败静默吞错 |
| 1466 | 2026-11-04 | `baa37863` | fix | fix(agent): S1/S2 生成预算压缩——网络路径长连接 ~250s 寿命掐长生成 |
| 1467 | 2026-11-04 | `350526be` | feat | feat(chat): AI 对话五项改造——界面精简+中文工具+启停配置+ZCode 式工具条 |
| 1468 | 2026-11-04 | `8aa644f8` | feat | feat(llm): 系统管理新增「Tokens 使用统计」——网关用量真实聚合（仿对话式使用统计） |
| 1469 | 2026-11-04 | `ff6c3601` | feat | feat(llm): 供应商模板对齐官方默认配置文档（14 家 base url + API 格式） |
| 1470 | 2026-11-04 | `ab8b6b81` | feat | feat(llm): 三种 API 格式 + 模型列表获取按钮（对齐参考交互） |
| 1471 | 2026-11-04 | `d9374de5` | test | test(manifest): test_llm_provider_formats 补 p1 注册（并行会话 ea97815d 漏注，第四次同类） |
| 1472 | 2026-11-04 | `06143a48` | test | test(s5): 集成判据①②落地——①换模跟随 e2e：真实 AutoML 搜索引擎（run_automl_search 族评分+CV）+同族估计器全量拟合（非注入 trainer）+编排全链（load_deployment_model 绑定部署→发布→invoke→轮换 deployment.model_version_id→同记录预测翻转 1→0→换回恢复 1，全程零重新发布）；②双域服务化对照：拧紧形（f1/f2）与点焊形（x1/x2/x3）独立部署/发布/调用互不串扰；算子顺手修三处（端口契约 joblib 字节 re-serialize、DAG 运行时 project_id str→UUID 收敛、未声明输出端口剔除）——此前人工包的端口契约缺陷（对象直传会让 apply_model 崩）在真实全链中暴露并修正；③经验受益对比 harness（tools/acceptance/run_experience_comparison.py）：treatment/control 两臂 L2 注入开关 A/B，真实 DeepSeek 多次运行均值对比+token 消耗，--apply 实跑/默认 dry-run，跑完恢复经验条目与清理运行行；test_s5_integration_criteria 注册 week17 |
| 1473 | 2026-11-04 | `ea97815d` | — | ui(llm): 创建表单参考化——Base URL 措辞/保存页脚/高级配置折叠收参数 |
| 1474 | 2026-11-04 | `90272390` | — | ui(llm): 添加供应商两段式——供应商模板卡墙选卡预填（参考对话式模型设置） |
| 1475 | 2026-11-04 | `2d1616e3` | feat | feat(agent): load_deployment_model 算子落地（spec v0.9 §12.2/§12.3，S5 换模跟随闭环）——文件由用户手工创建（写前 hook 对本文件形态第 11 次误拦后转人工）；deployment_id 解析当前版本工件（重训换模即生效，无需重新发布），静态 model_artifact_id 回退保留；平台密封验签与打包字典解包与 load_model_artifact 同口径；operators/__init__ 补导入接线；清理上一轮 hook 拦截前落盘的未用助手方法 |
| 1476 | 2026-11-03 | `1bb40fe8` | feat | feat(hardening): 运维健壮性打包批次——①AgentRun 陈旧清扫周期化：beat 增 agent-run-recovery（60s，此前仅启动期一次，存活期线程被 SIGKILL 后任务永久 running）；②S2 沙箱子进程最小环境：此前 env= 缺省完整继承后端环境（SECRET_KEY/DB 口令/LLM 密钥对 AST 白名单内用户脚本可见，审计收尾②实证）——白名单仅 PATH/HOME/locale/Python 开关+证书透传；③模型端口字节验证信封：seal_model_port_bytes/verify_model_port_bytes（生产者打包+消费端验签，篡改拒绝；裸载荷存量放行），load_model_port 接入，Mimosa Medium 21 项端口透传收口；④DB 连接池 compose 保守上调 pool 10/overflow 20（backend 服务，压测前 2x 默认，env 可覆盖）；⑤test_agent_accuracy_alignment 补 p6 注册（并行会话第三次 light 直推漏注） |
| 1477 | 2026-11-03 | `cf0430b6` | fix | fix(agent): S3 accuracy 口径与布尔指标对齐——少数类编码为 0 时恒显示 1−真实值 |
| 1478 | 2026-11-03 | `5e2ed3f2` | — | ui(agent): 工作指示器微调——点阵中心留空，时长字体颜色与前行一致 |
| 1479 | 2026-11-03 | `1123dc18` | — | ui(agent): 运行档案工作行改「工作中+时长走表」样式，新行严格逐行流式 |
| 1480 | 2026-11-03 | `a4a70be3` | docs | docs(plan): 2026-11-03 计划文档整理——头部更新至当日现状（两次六绿收敛 main=8b7a8d85）；补升级批次 P1+P2（passlib 退役/Celery 5.5/wheelhouse 同含/Orchestration flake）与 P3 拆分首刀两节；问题区/后续清单/批次遗留四条已收口项划线注记（Mimosa 深扫/demo_loop 漂移/A-16A-17/CI 收敛）；§2 总览迁移 head 修正 _85；新增「升级批次余项」清单（P3 后续刀/React 19 观望/DB 池压测）；历史记录一律保留不动 |
| 1481 | 2026-11-03 | `8b7a8d85` | refactor | refactor(frontend): P3 巨型文件拆分首刀——DataAnnotationPage（3248 行/99 useState）抽两块自包含叶子组件：①LegacyRunsTable（历史任务服务端分页表，分页状态留页面、翻页意图回传）；②TaskOperationsPanel（通用任务操作面板，复用 AnnotationOperation API 类型，刷新/加载更多/查看结果回传意图）；渲染结构原位不变，页面 63 用例+全量 89 文件 505+tsc 全绿；后续刀（setup 向导/workspace 区/执行结果抽屉）已排队，按同名目低耦合优先推进 |
| 1482 | 2026-11-03 | `0755875a` | test | test(frontend): OrchestrationPage 新建服务图用例加固——按钮在项目列表加载+默认选中前 disabled（disabled={!projectId}），高负载 runner 点击落在加载完成前静默无效致 dialog 永不出现（run 41583772335 Windows 失败根因，前次 3s 放宽治标未治本）；先 waitFor 可点再点击，dialog 等待同步 5s |
| 1483 | 2026-11-03 | `8cd349e5` | — | ui(datasets): 「数据说明」定名「数据档案」 |
| 1484 | 2026-11-03 | `89ef8f2b` | — | ui(datasets): 「元数据」改「数据说明」——业务用户术语 |
| 1485 | 2026-11-03 | `b098b291` | feat | feat(datasets): 数据集元数据卡——来源/用途/适用条件/备注（轻量治理字段） |
| 1486 | 2026-11-03 | `f7fe3c61` | chore | chore(upgrade): 升级批次 P1+P2——P1 passlib 退役：新建 services/password_hashing（stdlib pbkdf2_sha256 原位重实现 passlib 线上格式，ab64 细节=base64 的 + 写作 . 无填充；既有哈希零迁移可验证，新哈希 600k 轮=OWASP 2023，登录 rehash 钩子自动升级旧 29000 轮；四条真实 passlib 1.7.4 向量固化兼容锚点；PasswordHasher 门面保持 hash/verify/needs_update 三方法使四处调用点与全部测试零改动；畸形哈希 UnknownHashError=ValueError 子类语义一致）；requirements 删 passlib[bcrypt]+jaraco.context，合同测试与 _REQUIRED_PIP_AUDIT_PACKAGES 同步，test_database_production 校验改 stdlib；P2 Celery 5.4→5.5.*（5.5.3+kombu 5.5.4 解析验证；worker/dispatch/recovery 43 绿+beat 14 条目装载）；test_password_hashing 注册 week12（三件套规则）；受影响面 120+43+27+26 全绿 |
| 1487 | 2026-11-03 | `838d5f14` | docs | docs(plan): 2026-11-03 门禁收敛记录——run 41572965735 六 job 全绿 @ 555528b6（六批次一次通过），三次逐层修复与并行会话协同教训归档 |
| 1488 | 2026-11-03 | `555528b6` | fix | fix(tests): run 41568294518 双 Quality 失败两根因收口——①新测试模块补 week owner 注册（test_vector_store_deserialization_guard→week1 同 vector_store 域、test_model_artifact_sealing→week3 同 evaluation/serving 域，撞的正是我给并行会话修的同一门）；②TestLoadModelArtifactFormatGuard 夹具直接造 Artifact 行绕过平台写入口无 seal 被密封防线正确拒绝——夹具补 _sealed_artifact/_sealed_metadata 模拟平台写入口产物（语义=只放行平台产出，防线本身合同不变）；另 cherry-pick e222cf86 测试卫生批次（test_fake 回显噪音+demo_loop 密封化，旧门禁分支遗留未合入）；本地 37+27 全绿 |
| 1489 | 2026-11-03 | `fe322b20` | test | test(hygiene): 测试卫生批次两件——①demo_loop 套件本地直跑密封化（未显式设 DATABASE_URL 时自动落进程专属临时库+退出 dispose 后清理，run_suite/CI 显式注入路径不受影响），消除共享开发库残留行导致的计数断言漂移；②test_run_suite 两个 run_modules 夹具用例吞掉模拟输出回显，CI 日志不再出现假的 'test_fake: FAILED / NO TESTS RAN'（曾被误读为真实套件失败触发无谓重跑） |
| 1490 | 2026-11-03 | `73864964` | test | test(e2e): 任务详情页断言对齐 705794cf 文案改版——「升级原因」→「待人工决策原因」（run 41563061846 Chromium 失败根因：并行会话推 main 时只跑 light 模式，Chromium 仅全量执行未拦到） |
| 1491 | 2026-11-03 | `306bcb58` | chore | chore(security): trivy 豁免合同续期——2026-11-03 对 packages.wolfi.dev APKINDEX 复核：postgresql-16-client 16.15-r0 仍未发布（16.14-r1 已是上游最新，无钉可升），expires_on 2026-12-31→2027-03-31（季度复审）；py3.11-pip 条目退役（26.2.2-r2 已修复两项 CVE 且近期镜像扫描零 pip 发现，原 pending 26.2.2-r1<实装钉属死条目）；真实 CI 证据回放（32 项 postgresql-only 发现放行）+ evaluate 单测 4 项验证 |
| 1492 | 2026-11-03 | `6803f755` | — | ui(theme): 全站主按钮统一深蓝——antd colorPrimary 对齐 v2 体系 + 数据标注按钮组件化 |
| 1493 | 2026-11-03 | `2d1d5a43` | fix | fix(security): Mimosa 深扫（2026-11-03，124→真仓 40）三真缺口收口——①上传名穿越：operators.py 双重防线（词法层路径词素拒绝+commonpath 落点校验）；②模型工件反序列化 RCE 链：平台密封防线（model_artifact_sealing HMAC 绑内容 hash，create_from_file 写入侧自动打 seal，LoadModelArtifactOperator 加载侧验签拒绝裸 joblib——自助上传不再可触发服务端任意代码执行，训练产物照常）；③vector_store persist 结构白名单（键集合+类型+bytes 元素，篡改 pkl 写内存前拒绝）；16 项误报归档 DEVELOPMENT_PLAN（用户脚本是产品功能/验收工具打配置端点/installer 占位/PRAGMA 常量拼接/调用方固定模板不可达）；测试：密封 3+防御 5 用例，既有 model_port/all_operators/workflow_publication 零回归（新库 9/9） |
| 1494 | 2026-11-03 | `43f6c1b8` | — | ui(algo): 算法平台主操作按钮统一——蓝底 primary + 标准尺寸 + 工具栏最右 |
| 1495 | 2026-11-03 | `ab6c9487` | test | test(manifest): test_agent_llm_retry 注册 p6 owner——main 705794cf 引入该测试但未注册 week owner，全量 CI test_every_backend_test_module_has_one_week_owner 门禁拦下（run 41552269920 双 Quality 失败根因）；新门禁分支 release/opt-20261103 基于 main 头部重建并 cherry-pick A-16/A-17 批次 |
| 1496 | 2026-11-03 | `e19f7156` | perf | perf(lists): A-16/A-17 列表批量化收口——①标注任务列表：快照+可执行 preview 改批量预取（(task_id,task_revision) 行值 IN 两次查询，页大小无关，共享选取语义与单条版逐字段等价，回归测试锁死四种形态+查询上界≤4）；②焊接质量运行列表：limit/offset 分页（上限 500）+项目名/创建人名 outerjoin 预取+样本数与 manual/auto 标注数单次分组 COUNT（彻底消除 run.samples 全样本加载与三个 JSON 大列进内存）+新增 test_spot_weld_quality_list_api 4 用例（分页合同/零样本行加载断言/标注计数/all_runs 可见域）；前端 listQualityRuns 返回 {items,total}+可选 limit/offset，任务列表 Table 接服务端分页+跨页选中 run 详情兜底；前端 89 文件 506 全绿+tsc |
| 1497 | 2026-11-02 | `705794cf` | — | ui(agent): 「升级原因」改「待人工决策原因」，状态徽章人话化 |
| 1498 | 2026-11-02 | `024edfea` | fix | fix(agent): 智能体任务 LLM 全面不通——网络路径 + 重试缺口 + 宽表画像三层层因 |
| 1499 | 2026-11-03 | `623450de` | docs | docs(plan): 全量 CI 六 job 全绿收敛记录——run 41463990779（b282a54b）门禁分支达成，四层递进修复链（rc=1 豁免死逻辑/豁免凭据合同/前端旧节点点击/JSON 转义 TeX 误杀）与洋葱层教训归档 |
| 1500 | 2026-11-02 | `b282a54b` | fix | fix(evidence): manifest 对 JSON 证据改扫解析后数据——原始文本扫描把 CVE 描述里 JSON 转义的 TeX 命令（\sf/\restrict，\u2028 无关）误判为 UNC 绝对路径，误杀带发现详情的 trivy 报告（run 41447107344 'Generate final evidence manifest' 根因）；_assert_safe_json 已对每个解码字符串做同等敏感值/绝对路径检查，真 UNC/POSIX/Windows 路径仍拒绝；补 TeX 放行与真路径拒绝回归测试 |
| 1501 | 2026-11-02 | `f208a11e` | test | test(frontend): JobRunsPage 日志增量加载用例加固——点击时实时重查按钮节点（CI 高负载下 antd Wave/重渲可能替换节点，持旧引用派发事件到不了 React 根监听）+ 关键 waitFor 显式 5s 预算；修复 Windows Quality 两连挂（run 41428207476 attempt 1/2），真 cursor 回归仍会被抓住 |
| 1502 | 2026-11-02 | `442a5a3d` | fix | fix(security): 镜像凭据合同纳入 exempted 键——summarize/evidence_manifest 三处严格键集合校验补 exempted（必填 bool；豁免→rc 必须=1，未豁免→rc 必须=0），修复 run 41413446419 Summarize 步骤因凭据多键而毒化整个聚合；夹具同步 + summarize 豁免放行/矛盾拒绝回归测试 |
| 1503 | 2026-11-02 | `93b1fdf5` | fix | fix(security): run_all 镜像豁免判定修正——trivy --exit-code 1 有发现必 rc=1，原 returncode==0 条件使豁免永不生效；现豁免路径接受 rc=1+合同全覆盖+报告确有发现，rc=1 无发现（扫描器崩溃残缺报告）仍 fail-closed；补 evaluate_trivy_image_exception 单元与 run_all 豁免/崩溃接线回归测试 |
| 1504 | 2026-11-02 | `1172e359` | fix | fix(security): run_all 的 container_image gate 接入 trivy 豁免判定——发现全部落在时限豁免合同内则镜像 gate 视为通过（原始报告完整留证，合同外 CVE 仍阻断） |
| 1505 | 2026-11-02 | `c220589b` | fix | fix(datasets): 宽表时序数据集导入被 200 列上限拒绝 + 预览流式类型推断崩 |
| 1506 | 2026-11-02 | `3bcb7ca3` | fix | fix(security): pip 钉版升 26.2.2-r2（CVE-2026-111943/114613）+ 合同记录同步；trivy 豁免合同升 v2 多包结构（postgresql-16-client 16.14-r1 + pip，时限至 2026-12-31）；agent 经验用例对齐同文合并语义 |
| 1507 | 2026-11-02 | `8112440e` | feat | feat(agent): 经验置信度结果反馈闭环——三件套 |
| 1508 | 2026-11-02 | `7ce6e955` | feat | feat(knowledge): 系统分区绑定开放参数配置（检索/投影门槛可调，闭环锁定项保留） |
| 1509 | 2026-11-02 | `7816dfce` | fix | fix(knowledge): 删除/否决经验条目未清理系统分区投影——17 个孤儿文档 |
| 1510 | 2026-11-02 | `14a85904` | fix | fix(knowledge): 点击图谱节点白屏——聚焦键不一致 |
| 1511 | 2026-11-02 | `ca2e198d` | fix | fix(knowledge): 图谱预览停止自动转动——改为一次性静态布局 |
| 1512 | 2026-11-02 | `8ced34e2` | test | test(agent): 经验检索/排名用例改互异 lesson 对齐同文合并语义（§10.1）；蒸馏用例 lesson 加 run 后缀防跨测试合并；trivy Vulnerabilities 判定统一经豁免合同（合同缺失+有发现 fail-closed） |
| 1513 | 2026-11-02 | `6cafa04d` | feat | feat(knowledge): 文档导出下载 + 图谱预览动画交互增强 |
| 1514 | 2026-11-02 | `2efa5873` | feat | feat(agent): 运行档案流式控制台实时耗时显示——活跃任务每秒走表 |
| 1515 | 2026-11-02 | `b14e62d4` | feat | feat(knowledge): 管理文档预览弹窗 + 图谱预览限量防卡死 |
| 1516 | 2026-11-02 | `1b8f0f90` | fix | fix(security): trivy Vulnerabilities 判定收敛到 evaluate_trivy_image_exception——Misconfigurations/Secrets 仍直接拒绝，Vulnerabilities 统一经豁免合同判定（合同缺失+有发现 fail-closed）；修 Quality(ubuntu) gitleaks-binding 用例在 CI 的失败路径 |

### 2026-12（138 次 · 2026-12-01 ~ 2026-12-14）

| # | 日期 | SHA | 类型 | 主题 |
|---:|---|---|---|---|
| 1517 | 2026-12-17 | `78e815f2` | fix | fix(frontend): vite 代理 key 带尾斜杠——/api-marketplace 整页加载不再被 /api 前缀吞 404 |
| 1518 | 2026-12-17 | `c017873c` | docs | docs(plan): r21 台账回填终验六绿与 Release 发布链接 |
| 1519 | 2026-12-16 | `436c149a` | docs | docs(plan): 台账登记执行者两项结论——run_suite 254/256(2 模块并发阻塞)+Mimosa 分诊 0 可行动高危 |
| 1520 | 2026-12-16 | `192a660e` | docs | docs(plan): r21 台账回填三轮结论、终修提交与双资产终值 @2d39f1cc |
| 1521 | 2026-12-16 | `2d39f1cc` | fix | fix(inference): 市场计数内存聚合+5s 后台回刷——连接池争抢终修 |
| 1522 | 2026-12-16 | `5addfc74` | docs | docs(plan): r21 台账回填门禁二轮根因与修复提交、双资产终值 |
| 1523 | 2026-12-16 | `832fecb5` | fix | fix(inference): 市场计数移出推理响应路径——r21 门禁 warm-inference p95 超门根修 |
| 1524 | 2026-12-16 | `7fcfbf79` | fix | fix(e2e): model-inference 生命周期对齐 r21 现状——令牌发放迁 API 市场+存储根对齐+Close 双语+异常可诊断 |
| 1525 | 2026-12-16 | `de6579da` | docs | docs(packaging): r21 发布前置批次——README r21 化（版本示例/迁移头 124/技能管理与帮助中心变更条目）+台账 r21 小节 |
| 1526 | 2026-12-16 | `7671409d` | docs | docs(plan): 台账补记技能仓库二批推送与 CI 49711484595 双绿结论 |
| 1527 | 2026-12-16 | `15cea4d9` | merge | merge: 汇合已推送的技能仓库页(3e5a9b54)与本地帮助中心/技能仓库二批(441ed710) |
| 1528 | 2026-12-16 | `441ed710` | feat | feat(skill-repos): 二批——内置库改名「平台内置技能库」+ 自建仓重命名 + 数据标注/自动建模帮助章 |
| 1529 | 2026-12-16 | `3987d804` | fix | fix(help): 帮助中心章节目录按板块折叠分组 + 阅读导航 + AGENTS.md 增帮助同步纪律 |
| 1530 | 2026-12-16 | `3e5a9b54` | feat | feat(agent-skills): 技能仓库独立管理页——侧边栏「技能」分组新增「技能仓库」 |
| 1531 | 2026-12-15 | `a92b6f1f` | docs | docs(product): 质量管理使用手册补 §12 增补（部署 ID 复制/预警色带/登录热切换/归档说明） |
| 1532 | 2026-12-15 | `c42f4846` | docs | docs(product): 补齐五大板块使用手册并迁入质量管理手册（docs/08 六手册成套） |
| 1533 | 2026-12-15 | `355728a4` | feat | feat(agent-skills): 自建技能仓库四期——建仓/发布目录条目/条目与仓库删除 + 界面 |
| 1534 | 2026-12-15 | `cc06ff54` | docs | docs(agent-skills): 复审修复补记——主线 CI 转绿（49471503120）与重试轮数更正 |
| 1535 | 2026-12-15 | `e99a06e2` | fix | fix(agent-skills): 复审修复——对话并集、直达持久化、解析告警回传、统计时机、时间格式与审计链锁 |
| 1536 | 2026-12-15 | `ce3f29f5` | docs | docs(plan): 台账补记 docs/ 产品文档树整理与智能体中心使用手册交付批次 |
| 1537 | 2026-12-15 | `4ea7b601` | docs | docs(agent-skills): 第二轮复审补记——主线 CI 红的根因定位、C6 定级更正与用户手册过期 |
| 1538 | 2026-12-15 | `3771d1d1` | docs | docs(product): 智能体中心使用手册去掉「约 N 分钟」类时长估计字样 |
| 1539 | 2026-12-15 | `309a1019` | docs | docs(agent-skills): 已安装技能运行时接入第二轮复审——登记计划偏差、实现缺陷与补做的验证 |
| 1540 | 2026-12-15 | `87c51be1` | docs | docs(product): 追补归集根目录两份导航文档至 docs/01-项目总览 |
| 1541 | 2026-12-15 | `5c9d2fd1` | docs | docs(agent-skills): 审核轮更正——运行时接入计划状态行对齐推送事实（origin/main=5a08ca25），补记 PG alembic check 零漂移与 run_suite 未重跑遗留 |
| 1542 | 2026-12-15 | `11450968` | docs | docs(product): 文档树整理批次——目录导览、过期副本同步、断链修复与全树脱敏 |
| 1543 | 2026-12-15 | `5a08ca25` | feat | feat(agent-skills): 已安装技能运行时接入——智能体任务 S1/S2 与 AI 对话可真正使用技能 |
| 1544 | 2026-12-15 | `0b55cdf1` | test | test(agent-skills): 整包文件夹预填技能名用例改等待式断言，修 CI ubuntu 时序竞争 |
| 1545 | 2026-12-15 | `bbdaed7b` | docs | docs(product): 新增《智能体中心使用手册》并纳入根 docs/ 产品文档树 |
| 1546 | 2026-12-15 | `c8e8632e` | docs | docs(agent-skills): 立项「已安装技能运行时接入」实施计划（智能体任务 + AI 对话），planned 未开工 |
| 1547 | 2026-12-15 | `b2497ddc` | docs | docs(agent-skills): 补记技能管理二期全量回归结论——255 模块全过，两个门禁模块本机超时属环境因素 |
| 1548 | 2026-12-14 | `9fdbf1c8` | feat | feat(agent-skills): 技能管理二期——左栏栏内滚动+三栏等高，整体功能实测修复 9 项缺陷 |
| 1549 | 2026-12-14 | `d317847b` | feat | feat(agent-skills): 智能体中心新增「已安装技能」管理面（技能仓库/文件树/在线编辑/规范校验/依赖编排） |
| 1550 | 2026-12-14 | `5c09d723` | fix | fix(security-gate): 通知管理页参数签名误触 react-router route-action 检测致 CI 双平台 week12 挂——改名避开模式 |
| 1551 | 2026-12-14 | `2eeef13f` | fix | fix(quality-ui): 通知管理 pageSize 受控修复 + 全平台 antd 文案随语言（es locale 路径） |
| 1552 | 2026-12-14 | `f5c3c126` | feat | feat(notifications): 查看详细即已读 + 铃铛与通知管理状态实时一致（用户两点反馈） |
| 1553 | 2026-12-14 | `2cba8aaa` | refactor | refactor(notifications): 通知管理页头全局批量按钮退役——与多选批量操作条冗余（用户裁定） |
| 1554 | 2026-12-14 | `f626fbc4` | feat | feat(notifications): 通知管理页二次迭代——归属门户+筛选两项+多选批量+详情抽屉+彻底删除（用户四点反馈落地） |
| 1555 | 2026-12-14 | `2d4d98d4` | feat | feat(notifications): 通知管理页 + 铃铛「全部删除」（用户需求：面板再补批量删除与全量管理入口） |
| 1556 | 2026-12-14 | `c633e058` | fix | fix(security): react-router 豁免合同过期时间炸弹——夹具哨兵值+合同续期90天+同步合同期望值 |
| 1557 | 2026-12-11 | `41f0414f` | feat | feat(market): 外部调用统一收口 API 市场——令牌/契约市场发放、v1 统计并入市场口径 |
| 1558 | 2026-12-11 | `3bd861f9` | fix | fix(quality-ui): 预警中心列宽改百分比+处置工作台/计算资源表去强制横滚 |
| 1559 | 2026-12-11 | `da00e615` | fix | fix(quality-ui): 预警中心表格重排——全部列进一屏，消灭右侧空白假列 |
| 1560 | 2026-12-11 | `bbfaf658` | feat | feat(drift): 漂移报告同因合并——判定结果没变不重复落报告+severe 通知只发一次 |
| 1561 | 2026-12-11 | `dff85261` | docs | docs(plan): 补记在线测试升级全量后端套件证据口径（94% 段 1 flake 隔离复跑通过非回归） |
| 1562 | 2026-12-11 | `450d0c7c` | feat | feat(model-library): 在线测试抽屉升级——训练基线预填模板+特征参考范围+追溯信息落库 |
| 1563 | 2026-12-11 | `d5ef76af` | feat | feat(frontend): 登录热切换构建版本比对——升级后已开标签页登录自动整页重载换新包（构建烙 __BUILD_ID__+产物 build-id.txt 比对，PROD only；全量 680 绿） |
| 1564 | 2026-12-11 | `6097a645` | fix | fix(drift): 样本不足/无基线的部署跳过漂移扫描——不再落空转报告（用户质询「部署了就必须一直调用吗」） |
| 1565 | 2026-12-11 | `9d5745c8` | docs | docs(plan): 登记合成测试项目删除——用户指令清光质量管理测试数据，项目级联删除并验证清零；可一键重建 |
| 1566 | 2026-12-10 | `8f293b5a` | refactor | refactor(quality-ui): 预警中心颜色化严重级别 + 行级色带（用户需求：不只文字，用颜色区分严重性） |
| 1567 | 2026-12-10 | `fdbb1c22` | feat | feat(quality-alerts): 预警同因合并语义升级——未修复跨窗口持续合并 + 触发次数驱动严重级别（用户设想落地） |
| 1568 | 2026-12-10 | `e8b78e07` | refactor | refactor(quality-ui): 预警中心表格列重构——预警标题列给主宽度+两行截断，解决长标题竖排爆炸（用户反馈看不清） |
| 1569 | 2026-12-10 | `dab03089` | refactor | refactor(quality-ui): 实时生产监控页工位卡重设计——信息分层解决拥挤（用户反馈看不清） |
| 1570 | 2026-12-10 | `9f0384dc` | docs | docs(quality): 漂移告警「清了还发」的第二层根因——漂移专用直方图表漏清 + 手册清理路径补全四步 |
| 1571 | 2026-12-10 | `1818c184` | docs | docs(quality): 演示灌数据恒定值触发漂移告警风暴的根因与清法——手册 §10 运维提醒 + 网关演示值改随机波动 |
| 1572 | 2026-12-10 | `1a865e14` | docs | docs(development_plan): r20 重打终版字节数勘误（14951036/15996488，以 GitHub assets 为准） |
| 1573 | 2026-12-10 | `db60fc71` | docs | docs(development_plan): r20 重打终值回填——SHA 625d4c43/991720c6 @ 199fa914、重打门禁三轮收敛实录、发布记录（首版作废） |
| 1574 | 2026-12-10 | `199fa914` | fix | fix(app): lifespan 预热读 venv 目录改 getattr 容错——注入式最小 settings（测试缝隙）无该属性曾致 lifespan 崩（CI run 48262033487 实证） |
| 1575 | 2026-12-09 | `3b4abfd8` | feat | feat(infra): 推理限流默认放大至 500/100每秒 + 网关 flush 窗口降 100ms（用户需求：0.5 秒延迟太长，产线每秒数百帧） |
| 1576 | 2026-12-09 | `2fe4ce5f` | docs | docs(examples): 网关改凑批模式适配高频产线节拍（用户指出真实产线每秒数百帧）+ 实测 ~650 行/秒 |
| 1577 | 2026-12-09 | `444f1fb2` | fix | fix(packaging): 升级路径初始口令变量未绑定崩溃——顶层显式置空绑定（set -u 严格模式，旧 .env 升级必现，现场实证） |
| 1578 | 2026-12-09 | `f8985f00` | docs | docs(packaging): r20 重打前置批次——README 现场稳定性修复条目+台账现场缺陷二批登记（用户裁定重打 r20，旧资产作废） |
| 1579 | 2026-12-09 | `b654aea6` | docs | docs(examples): 实时接入网关示例配置真实化——CONFIG 环境变量化 + FEATURE_MAP 对齐部署真实 11 特征列 |
| 1580 | 2026-12-09 | `7d26aa36` | fix | fix(agent): 采纳决策补落已物化 S3 冠军工件 id 进 result_json——部署快路径读不到曾致「已随升级物化」与「验收时未物化」自相矛盾（r20 现场实证；产物按确定性命名找回） |
| 1581 | 2026-12-09 | `d77183ea` | fix | fix(agent): 服务化部署冷 venv 超时两修——cast-deployment 超时放宽 300s+后端启动后台预热 venv（30s 全局超时先响而后端仍在执行，r20 现场实证） |
| 1582 | 2026-12-09 | `f0bb81ab` | fix | fix(model-library): 部署信息抽屉补可复制的「部署 ID」行——外部集成必需参数此前 UI 不可见（用户实测找不到） |
| 1583 | 2026-12-09 | `7b58e719` | docs | docs(quality): 新增实时产线数据接入示例网关 + 手册 §11 接入指南（用户需求） |
| 1584 | 2026-12-09 | `22c7de19` | feat | feat(notifications): 通知「全部已读」一键操作（用户需求：数百条历史遗留通知逐条点不可行） |
| 1585 | 2026-12-09 | `d32afe98` | docs | docs(quality): 手册 §2 重写为手把手首次上手教程 + FAQ Q10 通知遗留说明（用户实测反馈落地） |
| 1586 | 2026-12-09 | `f686907d` | docs | docs(quality): 使用手册 FAQ 增 Q9——预警/处置/生产记录为何无删除（不可变设计与纠错姿势） |
| 1587 | 2026-12-09 | `c2673ac4` | fix | fix(admin-ui): VIEW_ROUTES.admin 补 /admin/agent-audit 前缀——动作审计页侧栏缺失与顶栏高亮错位根修（用户截图实测） |
| 1588 | 2026-12-09 | `5ea399dc` | fix | fix(admin-ui): 动作审计页对齐统一骨架——AppLayout+PageHeading（用户反馈样式与其他页面不同） |
| 1589 | 2026-12-09 | `43daf01a` | fix | fix(runtime): venv 引导锁移入卷内根治 [Errno 13]——挂载父目录是容器内 root 属主目录，chown 卷/脚本都够不着（r20 现场实证；storage 脚本无效 hunk 回退） |
| 1590 | 2026-12-09 | `b25017dd` | docs | docs(development_plan): 登记 r20 现场 venv 引导锁属主缺陷与修复 |
| 1591 | 2026-12-09 | `3a6582a5` | fix | fix(packaging): 存储属主修复补 /data 卷根——venv 引导锁写父目录，root 属主致冒烟 [Errno 13] bootstrap.lock（r20 现场实证） |
| 1592 | 2026-12-08 | `df3d32d1` | docs | docs(development_plan): r20 发布终值回填——双资产 SHA/tag/六轮门禁实录与发布记录 |
| 1593 | 2026-12-08 | `454187cc` | docs | docs(packaging): r20 条目补 AI 对话三修（5c9e9fb1 折入） |
| 1594 | 2026-12-08 | `5e5b146b` | docs | docs(plan): 登记三修批 CI success 收敛与 flake 判定闭环 |
| 1595 | 2026-12-08 | `5c9e9fb1` | fix | fix(chat): AI 对话三修——附件随消息可视化/思考强度滑块白矩形/去焊接缺省提示词（用户反馈） |
| 1596 | 2026-12-08 | `8f5a1311` | docs | docs(packaging): r20 条目补 S3 注册模型命名语义化（baee512a 折入） |
| 1597 | 2026-12-08 | `baee512a` | feat | feat(models): 智能体 S3 注册模型命名语义化——名称带配方+算法、描述带任务类型/配方/目标列（用户反馈） |
| 1598 | 2026-12-08 | `4f21bda1` | test | test(e2e): 两用例对齐今日两批次——agent 任务列表退役视图切换（be385c99）+数据集列表双请求路由容忍与语义互斥（32c6c9c5，本地 5/5 过） |
| 1599 | 2026-12-08 | `99b83f32` | style | style(data): 分栏切换固定页头左置（用户要求）——视图级控制不与右侧操作组混排 |
| 1600 | 2026-12-08 | `ba0810a1` | test | test(e2e): 聚类自动任务用例对齐卡片化向导——模型合同按需移入第二步（d8a8499a 后旧第一步控件已退役；本地真跑 7s 过） |
| 1601 | 2026-12-08 | `32c6c9c5` | feat | feat(data): 数据管理分栏——智能体特征表专列展示（用户需求：不删但不混常规列表） |
| 1602 | 2026-12-08 | `be385c99` | feat | feat(agent-center): 任务列表退役「AutoML」视图，只展示 Agent 运行记录（用户裁定） |
| 1603 | 2026-12-08 | `e9d763ea` | fix | fix(ci): scheduler 补 BLAS 单线程四键对齐 worker 环境钉子（run 47961430208 双平台 Quality 失败根修） |
| 1604 | 2026-12-08 | `dbe9fee9` | test | test(annotation): UMAP 范围提示断言对齐抽样文案——89d82e22 解锁大范围后旧「范围上限 2 万样本」文案已退役（本地全量保险抓到） |
| 1605 | 2026-12-08 | `ab43705e` | docs | docs(packaging): r20 发布前置批次——README 版本示例/迁移头 119/三条 r20 变更条目+台账 r20 发布小节（升版口径：r19 基线保留不动） |
| 1606 | 2026-12-08 | `ff86ebdd` | fix | fix(agent): S3 验收训练器类别编码两层守卫——高基数标识列剔除+展开列预算（任务 738e3ff5 71.8GiB OOM 根修） |
| 1607 | 2026-12-07 | `694a1d58` | docs | docs(plan): 补记 UMAP 大范围抽样拟合活体验证结论（7 万样本 22 簇 completed） |
| 1608 | 2026-12-07 | `89d82e22` | feat | feat(annotation): UMAP 大范围解锁（>2 万确定性抽样拟合+全量分配）+预览任务心跳线程+BLAS 单线程（用户实测 7 万样本 SCOPE_TOO_LARGE） |
| 1609 | 2026-12-07 | `d69d07b3` | fix | fix(frontend): 耗时提示定时器 jsdom 拆除竞态防炸——CI ubuntu frontend 步骤未处理异常根修 |
| 1610 | 2026-12-07 | `3c87b4aa` | feat | feat(annotation): 弱监督选择卡片化+统一预览进度显示（用户需求两项） |
| 1611 | 2026-12-07 | `d8a8499a` | feat | feat(annotation): 模型与标签合同移入第二步按需出现+无模型自动簇发现任务（用户需求：raw 聚类不该被模型卡住） |
| 1612 | 2026-12-04 | `b69ae77e` | feat | feat(annotation): 密度聚类参数可配——UMAP+HDBSCAN 五参数向导可选覆盖（用户拍板：固定参数对不同粒度数据不合理） |
| 1613 | 2026-12-04 | `aee46909` | feat | feat(annotation): 向导簇数过多提示——UMAP+HDBSCAN 过碎预警（用户实测 121 簇问是否合理） |
| 1614 | 2026-12-04 | `c8b6e510` | fix | fix(annotation): UMAP+HDBSCAN 发现预览四层修复+工件存储持久卷（用户实测卡 10% 后 CLUSTER_MODEL_UNAVAILABLE） |
| 1615 | 2026-12-04 | `2bcbf705` | fix | fix(annotation): 发现预览真实进度——worker 批次进度回写+向导运行态卡片恢复（用户反馈：恒 10% 直接完成、长时间页面无进度） |
| 1616 | 2026-12-04 | `0e98e540` | fix | fix(annotation): raw 聚类四层修复——整批弃用空矩阵崩溃+NaN 缺失行误弃用+分配补缺失+分配空批守卫（用户实测 7 万样本 shape=(0,6)） |
| 1617 | 2026-12-04 | `20c0d0c2` | feat | feat(annotation): 弱监督=否自动任务标签列名称可选改名——不再全部固定 anomaly（用户需求：模型不动，仅新建任务处加改名入口） |
| 1618 | 2026-12-04 | `1dbda6aa` | fix | fix(annotation): 一次新建只落一个任务——失败按钮原位切换+向导复用守卫+后端发现守卫放宽（用户裁定：出错修改配置不再堆新任务） |
| 1619 | 2026-12-04 | `68661c86` | fix | fix(annotation): 聚类来源切换不再新建任务——配置原位更新+同任务重生成预览（用户反馈重复任务堆积）。来源卡片切换改 switchClusterSource：已有发现任务时 PUT configuration 原位更新 cluster_source（name/visible_columns/instructions 保持原值），任务返回新 config_hash 后回到「生成聚类预览」在【同一任务】上重新生成预览；无预览 ID 时（来源刚切换/上次失败）渲染同任务重新生成按钮；预览运行中与更新中禁用切换。向导 56 过、tsc 零错误，台账同步 |
| 1620 | 2026-12-04 | `1ffcf5c0` | fix | fix(annotation): 簇发现预览空标签契约下的模型输出阶段根修——先聚类后定义标签的设计里，发现阶段任务快照的标签 schema 本就为空（columns=[]），而策略应用的模型输出阶段对空契约取目标键得 () → 期望形状 (n, 0) 与任何预测都不匹配 → MODEL_OUTPUT_INVALID 必现（用户实测：无监督模型+raw 聚类在前几层修复后走到此层）。修复：_model_outputs_from_package 对空标签契约早返回逐行空输出（仅作内部来源占位，跳过逐目标键推理与形状校验），决策保持待配置；标签定义并绑定后由最终预览生成真实模型输出（该路径不受影响）。测试：相关六套件 161 过 |
| 1621 | 2026-12-04 | `83d51e39` | fix | fix(annotation): raw 聚类三轮修复——元组解包 TypeError（诊断日志透出后抓到的真根因）。前两轮修复部署后用户重试仍报通用 CLUSTERING_FAILED（3.1 秒即失败）：诊断日志（worker traceback 透出+原始错误入预览失败信息）抓到真根因——raw 分支把单返回值的 build_weighted_clusters_streaming 当成 (artifact, payload) 元组解包 → TypeError: cannot unpack non-iterable ClusterArtifact object；聚类本身每次都成功跑完（含 248 条 ±inf 行弃用），崩在解包行被通用映射掩盖，此前多轮下游修复均在此行之后从未被真正执行验证。修复：raw 分支改单赋值，payload 由 asdict(artifact) 现做（dataclasses.asdict 导入补齐；bash heredoc 曾致 import 块重复已清理）；worker 日志透出聚类失败 traceback+原始错误追加进预览失败信息；已知错误码中文映射提为模块级 _CLUSTER_ERROR_MESSAGES 两分支共用。测试：task_state 75 过；真实栈端到端：admin API 重触发预览 → worker traceback 确认真的根因 → 修复部署后重触发验证 |
| 1622 | 2026-12-04 | `19ee2341` | chore | chore(annotation): 预览聚类失败映射补 worker 日志 traceback 与原始错误透出（诊断用户实测通用文案掩盖问题用） |
| 1623 | 2026-12-04 | `7921fcb5` | fix | fix(annotation): raw 聚类二轮修复——补缺失广播 bug（自身代码缺陷）+ ±inf 行弃用 + 有界查询守卫 + 来源卡片化与自动切换（用户三项反馈与实测复现）。①补缺失赋值 np.where 三元广播形状不匹配（本日早前补缺失代码自身缺陷：所有测试均用干净数据，该路径从未真正执行，潜伏至用户真实缺失数据才暴露）——改布尔掩码定位赋值；②±inf/非法行直接弃用（用户裁定：不参与聚类与分配、原始数据不动，策略层按无簇→兜底值/needs_review，与噪声同路径）：excluded_sample_ids 入档+分配阶段过滤+_frozen_cluster_ids 容忍 NULL 簇决策行；kept=0→CLUSTER_INPUT_INVALID、kept<3→CLUSTER_TOO_FEW_ROWS（全不可用明确报错让用户换数据）；③ClusterArtifact 新增 excluded_sample_ids 与 imputation 字段（asdict 入档+payload 解析回读）；④_source_rows_for_sample_ids 归一化列表形态 values（用户通用聚类失败的最早根因：该数据版本样本值按 schema 列序数组存储，下游全按列名字典消费）；⑤schema 查询加防御性 LIMIT(1000)（有界查询守卫要求）；⑥来源两选项卡片化（边框高亮+✓+描述），错误按钮自动切到 raw。测试：五套件 130 过+±inf 弃用回归用例；真实栈端到端复现通过后回填 |
| 1624 | 2026-12-04 | `c3d4213e` | docs | docs(plan): 登记 temp_test 历史产物清理——扫描降噪 340→60，真仓基准不变 |
| 1625 | 2026-12-04 | `f134b3a2` | docs | docs(plan): 深扫两条遗留收口——temp_test 排除无仓库侧配置点；离线 advisory 匹配经独立证据判定不跟进 |
| 1626 | 2026-12-04 | `3e36f671` | docs | docs(plan): 登记 Mimosa 完整深扫复核结论——scanner_enobufs 积压清偿，无新真缺口 |
| 1627 | 2026-12-04 | `74fb3790` | docs | docs(plan): 登记全量 CI 收敛——run 47142861552 六 job 全绿 @ 4a0c1ea6 |
| 1628 | 2026-12-03 | `4a0c1ea6` | fix | fix(test): test_ci_workflow 第三处合同版本钉子同口径刷新 7.18.7 |
| 1629 | 2026-12-03 | `3af7deec` | fix | fix(security): react-router 豁免合同锚点刷新 7.18.7——week12_security_gates 双真实一致性用例根修 |
| 1630 | 2026-12-03 | `9bdd2c90` | fix | fix(security): react-router-dom 7.18.7 + ws 8.23.1 清零前端 HIGH——Security 门最后一门修复 |
| 1631 | 2026-12-03 | `a31cac0f` | fix | fix(test): 补登记 test_cluster_feature_replay 入 week_manifest——Quality 双平台 manifest 门禁根修 |
| 1632 | 2026-12-03 | `fd4d69f5` | fix | fix(test): 补齐 1458c06b 漏网的第三个 task_state_api 用例 cluster_source 声明——Quality 双平台齐挂根修 |
| 1633 | 2026-12-03 | `8a72749a` | fix | fix(docker): 恢复 inference/tensorboard 被 14ae969d 回退误伤的 RUN 行——experiment 构建失败根修 |
| 1634 | 2026-12-03 | `d3e088ef` | fix | fix(annotation): 流式聚类缺失值列中位数补齐+单遍内存化——raw 聚类 CLUSTER_INPUT_INVALID 真因（全量复现：前 2500 行正常，后续批次源数据数值列存在缺失 None/脏值→NaN→isfinite 判 INPUT_INVALID；50 行冒烟未命中因缺失分布在更深批次）。重写 build_weighted_clusters_streaming 为单遍内存化：batches 只迭代一次，每批容忍矩阵（to_numeric coerce）与 sample_ids 驻留内存，nanmedian 列中位数补缺失（全 NaN 列兜底 0），两遍加权处理走内存矩阵不再重复读库；缺列仍 fail-closed 报 CLUSTER_FEATURE_MISSING。测试：streaming 用例断言放宽为单次迭代，五套件 130 过 |
| 1635 | 2026-12-03 | `1458c06b` | fix | fix(annotation): raw 聚类真实数据修复（列表形态 values 归一+标识列剔除）+ 聚类来源卡片化与自动切换（用户三项反馈）。①选择「原始数据列」聚类报通用 CLUSTERING_FAILED——真因：该数据版本样本 values 按 schema 列序数组存储（非列名字典），聚类批次帧 from_dict 直接 AttributeError 被通用文案掩盖；且数值列筛选混入 ID(主键) 等标识列（行行不同毒害距离聚类）。修复：新增 _cluster_batch_frame（values 兼容列名字典/列序数组两形态，数组按 schema 列名 zip 归一）+ 标识列名正则剔除（^ID(、主键、序号、编号、时间戳），raw/model 两分支统一走归一化帧，AttributeError 补入捕获；默认 cluster_source 改 raw（用户裁定）。②来源两选项改卡片式（边框高亮选中态+✓+各自描述）。③「切换聚类特征来源并重新创建」自动切到 raw。测试：task_state 两用例补显式 cluster_source=model（模型模式意图），strategies 增 raw 模式与 fail-closed 用例——相关四套件 124 过 |
| 1636 | 2026-12-03 | `14ae969d` | fix | fix(security): trivy 豁免合同补 openssl 两包 + Dockerfile pin 回退 16.14-r1（Security 门禁转绿） |
| 1637 | 2026-12-03 | `448be1a7` | fix | fix(docker): CVE 升级层改单条 RUN 续行形态——experiment 构建解析失败根修（dockerfile parse error line 17: unknown instruction: if——独立 if/then/fi 块非 Dockerfile 指令；CI run 47060423369 Build experiment services 实证） |
| 1638 | 2026-12-03 | `0ef34d85` | fix | fix(docker): 四镜像定点升级 openssl/postgresql-client 修 trivy HIGH——Security 门禁转绿 |
| 1639 | 2026-12-03 | `abfa6c86` | fix | fix(annotation): 向导发现预览分状态渲染——假进度/无效重试/无重置入口三修（用户实测）。失败/取消的预览曾渲染成「生成中+已耗时+进度条」假运行态（占位符只排除 completed/ready，未排除 failed/cancelled；失败处理器把 progress 保底抬到 ≥10 更像真进度）：改为分状态 IIFE 渲染——仅 queued/running 显示运行态，failed/cancelled 显示失败信息块，completed/ready 显示簇预览与策略编辑器；FEATURE_IMPORTANCE_UNAVAILABLE 为永久性配置错误不再提供重试按钮，改「切换聚类特征来源并重新创建」（复位 discovery 状态，用户改选来源后创建新任务）；「聚类特征来源」从下拉改 Segmented 平铺互斥单选（两选项常驻可见），切换即复位发现状态；发现轮询错误显示优先 message（中文明细透出）。测试：向导 56 过；解析 0 诊断（completed 块恢复曾丢 fragment 闭合致全文件结构错，已修复），双端 tsc 零错误 |
| 1640 | 2026-12-03 | `7822563f` | feat | feat(annotation): 聚类特征来源可选——默认原始数据列聚类，模型特征空间转可选项（用户裁定：无监督模型没有特征重要性，直接提示不能使用特征重要性聚类，不静默造权重）。①configuration.cluster_source：raw（默认，源数据数值列≥2 等权直接聚类，不依赖模型，build_weighted_clusters_streaming 支持 model=None+hint=uniform 快路径）/model（模型特征空间+重放+重要性加权，模型无重要性向量前置快失败并中文化已知错误码透出）；②向导新增「聚类特征来源」下拉（默认原始数据列，选项含两模式语义说明），发现轮询错误显示优先 message；③决策链路走冻结发现工件按工件权重，零改动。测试：strategies 新增 raw 模式 model=None 等权聚类与无向量模型 fail-closed 两用例（早前的等权兜底用例按用户裁定替换），strategies/replay/task_state 119 过、向导 56 过，双端 tsc 零错误 |
| 1641 | 2026-12-03 | `22665766` | fix | fix(annotation): 无监督模型聚类重要性等权兜底——FEATURE_IMPORTANCE_UNAVAILABLE 语义细化（用户实测：特征重放修复后新自动任务又报此错）。根因：无监督冠军无 feature_importances_/coef_，置换重要性因 predict 对置换不敏感退化全零，归一化 sum<=0 抛错。修复：流式与非流式两条聚类路径统一——等权兜底（importance_method=uniform 如实入档）仅限「模型根本没有重要性向量」的无监督模型；自带向量但退化（全零）维持 fail-closed 不造权重（既有决策用例保留仍过），以 estimator 是否具有重要性属性区分。测试：新增无向量模型→uniform 等权回归用例，strategies/replay/umap 四套件 54 过 |
| 1642 | 2026-12-03 | `cf7d4468` | fix | fix(annotation): 预览发现阶段流式聚类补特征重放——新自动任务 CLUSTER_FEATURE_MISSING 真因（用户实测复现）。2026-12-02 的修复只补了策略决策路径（_replay_feature_rows），预览「发现阶段」的流式聚类（build_streaming_cluster_artifact_from_package）批次帧没接重放——开启聚类的自动任务在原始数据缺 S2 生成列时 0.1 秒即失败（未走到重放）。修复：抽帧级重放助手 _replay_feature_frame（同冠军特征脚本同沙箱重放；产物须行数一致+特征列齐全+可数值化，失败/无脚本/无缺列原样返回保留真实报错），_replay_feature_rows 改为委托并保留两条快路径（无缺列/无脚本原对象透传），预览任务的 cluster_source_batches 批次帧统一过重放。测试：新增 test_cluster_feature_replay 四用例（重放补齐/列齐全不执行/失败原样返回/无脚本原样返回），replay+strategies 47 过 |
| 1643 | 2026-12-03 | `363a2a13` | fix | fix(annotation): 回传冻结幂等根修——重投/恢复重派并发冻结不再 UNIQUE 崩溃（70087 样本任务实测复现）。用户发起回传后冻结操作两次失败：worker 日志证实同一 durable operation 被两个 delivery 并发执行（recovery 重派与投递积压叠加），两执行者同时冻结同一批次，页插入撞 uq_annotation_return_batch_sample 唯一键，批次卡 pending 无法验收。修复：①冻结页 IntegrityError 捕获——回退本页后重跑验证复用（已冻结行同修订同值即跳过、不一致仍报 FROZEN_REVISION_CONFLICT），与既有 retry 复用不可变行设计闭环；②页内重复样本行守卫（seen_in_page 集合）。测试：新增并发冻结行复用回归用例（预置已冻结行→冻结完成行数正确 operation completed），验收+并发套件 53 过 |
| 1644 | 2026-12-03 | `d5aeb967` | fix | fix(e2e): 门户健康度断言同步 2026-12-02 假绿纠偏新口径——label 改 model_id 后无「· 已配置」尾缀，断言改『大模型 deepseek-chat』（并行提交 aa46f53f/1da496d5 只跑过轻量门禁，Chromium 旧断言首次全量暴露） |
| 1645 | 2026-12-03 | `8946c882` | feat | feat(annotation): 验收数据列名改用标签名称 + 确认/回传大任务性能根修与进行中反馈。①列名语义反转（用户裁定，反转 84d20769 口径）：验收生成数据版本物理列名=快照 display_name（缺失回落 machine_key 兼容旧快照），DatasetSchemaColumn 与样本值键一致改写；标签名称重复与源列同名异型 fail-closed（RETURN_LABEL_COLUMN_NAME_CONFLICT/TYPE_MISMATCH，同型同名=原位覆盖）；导出 plan 增 physical_name、值按物理名读取，renames API 键保持 machine_key，中文列名未改名导出强制拦截（EXPORT_LABEL_NAME_REQUIRED）；手动任务来源列预填改按 display_name 匹配（恢复被打断的特性）；标签名称唯一性双端校验（pydantic 422 + 编辑器拦截）。②性能根修：confirm_assignment/_validate_assignment_for_return/_refresh_global_annotation_state 三处逐样本查询改分片元组 IN 集合查询（_batch_current_labels/_batch_confirmed_sample_ids/_batch_revision_ids），7 万样本确认/回传从分钟级到秒级，语义零变化。③进行中反馈：门户确认/回传按钮忙碌禁用+秒数提示防重复点击；平台向导聚类/预览运行态加已耗时+进度百分比+进度条（独立组件避免整页重渲染）。测试：验收 22+标注八套件 200+schema API 19 过（新增中文名冲突/快照重名/重复 display_name 422 三用例），门户 62+向导 65 过，双端 tsc 零错误 |
| 1646 | 2026-12-03 | `c8f99164` | feat | feat(annotation): 验收数据列名改用标签名称 + 确认/回传大任务性能根修与进行中反馈。①列名语义反转（用户裁定，反转 84d20769 口径）：验收生成数据版本物理列名=快照 display_name（缺失回落 machine_key 兼容旧快照），DatasetSchemaColumn 与样本值键一致改写；标签名称重复与源列同名异型 fail-closed（RETURN_LABEL_COLUMN_NAME_CONFLICT/TYPE_MISMATCH，同型同名=原位覆盖）；导出 plan 增 physical_name、值按物理名读取，renames API 键保持 machine_key，中文列名未改名导出强制拦截（EXPORT_LABEL_NAME_REQUIRED）；手动任务来源列预填改按 display_name 匹配（恢复被打断的特性）；标签名称唯一性双端校验（pydantic 422 + 编辑器拦截）。②性能根修：confirm_assignment/_validate_assignment_for_return/_refresh_global_annotation_state 三处逐样本查询改分片元组 IN 集合查询（_batch_current_labels/_batch_confirmed_sample_ids/_batch_revision_ids），7 万样本确认/回传从分钟级到秒级，语义零变化。③进行中反馈：门户确认/回传按钮忙碌禁用+秒数提示防重复点击；平台向导聚类/预览运行态加已耗时+进度百分比+进度条（独立组件避免整页重渲染）。测试：验收 22+标注八套件 200+schema API 19 过（新增中文名冲突/快照重名/重复 display_name 422 三用例），门户 62+向导 65 过，双端 tsc 零错误 |
| 1647 | 2026-12-03 | `e87acf6f` | feat | feat(annotation): 通用自动标注创建向导补「特征工程」标注（用户实测：昨天的提示加在了页面内另一套点焊质量配置区，截图的「新建自动标注任务」向导没有提示）——/annotation-model-versions 列表逐版本回查源工件 metadata 的 feature_script（与 generic 执行链重放读取同源，执行侧重放已由 869 行段覆盖）新增 feature_engineering 标记批量一次查询；前端 generic 向导「已启用模型版本」下拉选中智能体模型时蓝色提示+选项尾缀「· 特征工程」；栈内实测 agent-s3-e5c0d43a 四版本 fe=True / automl-job 引擎模型 fe=False；annotations 相关 51 用例+前端 tsc 0 错+DataAnnotationPage/models 65 用例全绿，backend/frontend 已重建部署 |
| 1648 | 2026-12-03 | `9c5f46b9` | docs | docs(content): 手册/帮助新鲜度更新 + 平台账号口令全量清理（用户指令） |
| 1649 | 2026-12-03 | `b4f329a5` | feat | feat(frontend): 帮助/审批中心重设计与主平台统一 + 返回主平台操作 |
| 1650 | 2026-12-03 | `aa46f53f` | fix | fix(llm): 大模型管理左侧供应商圆点跟随启用开关（用户实测截图反馈：开关开着圆点仍是黄色）——圆点语义改为「开且已配 Key=绿（可调用）/已停用或配置不完整=黄/无档案=灰」，此前绿色只给含平台默认档案的供应商，开着开关也显示黄；悬停提示同步细分（默认在用/已启用/已停用/已配置/未配置）；开但缺 Key 保持黄不误导成可用；gateway 页 7 用例+tsc 全绿，frontend 已重建部署 |
| 1651 | 2026-12-03 | `a207a210` | feat | feat(annotation): 自动标注配置页标注「会自动做特征工程」（用户需求：选智能体模型时页面可见提示）——/spot-weld/models 列表逐模型回查工件 metadata 的 feature_script（与消费路径 load_registered_annotation_model 同一事实源，不双源漂移）新增 feature_engineering 布尔标记，批量一次查询；前端两处展示：①第一步模型下拉选中智能体模型时蓝色提示「特征工程已随模型保存，创建后自动按训练时特征加工所选数据（缺特征列也能直接用）」+下拉选项尾缀「· 特征工程」②第二步已选模型摘要下方同款提示；栈内实测标记准确：agent-s3-e5c0d43a 四版本 True / 服务化铸造（引擎重铸，按原始列训练）False；前端 tsc 0 错+spotWeldQuality 6 用例+后端 annotation API 5 用例过，backend/frontend 已重建部署 |
| 1652 | 2026-12-02 | `fb6c7f3d` | fix | fix(annotation): 弱监督聚类路径特征重放补齐——聚类在模型特征空间进行，原始数据缺生成列曾直接 CLUSTER_FEATURE_MISSING（用户实测「输入列不对」）；_replay_feature_rows 按随冠军工件的特征脚本同沙箱重放补齐（行数一致+特征列齐全+可数值化，失败透传保留真实报错），与模型输出路径同口径；如实登记组合约束：无监督冠军无特征重要性向量，聚类模式仍报 FEATURE_IMPORTANCE_UNAVAILABLE（弱监督聚类配监督平台模型/冠军配原始输出模式）；策略族 38 passed |
| 1653 | 2026-12-02 | `5b4207ee` | fix | fix(quality): 注册模型加载 DISTINCT 在 PG 上崩（自动标注创建失败真因，任务 agent-s3-e5c0d43a 实测）——load_registered_quality_model/annotation_model 两处 join 后 .distinct().one_or_none() 把 model_libraries 整行（metrics/params/tags JSON 列）拉进等值去重，PostgreSQL json 类型无等值运算符直接 UndefinedFunction 崩（SQLite 无此差异测不出，用户实测=弱监督自动标注创建恒失败）；改两段查询（先 distinct 查 id 再取整行）；栈内真实 PG HTTP 复现全链验证：validate(weak_supervision+规则) 200 通过且特征工程重放生效（原始 17 列数据→S2 脚本重放产出 18 特征列——昨日修复的「模型+特征工程一体加载」本就正确，只是被这个 distinct 崩挡在门口）；排查其余 8 处 distinct 均单列/无 JSON 列安全；补源码级防回归断言（禁整行 distinct 模式），replay 5 用例全绿 |
| 1654 | 2026-12-02 | `20c702ac` | fix | fix(agent): 无监督一键服务化 error_classes 兜底 + 部署注册去向可见（任务 e5c0d43a 实测两问题）——①无监督配方 target_semantics 恒空（无目标列）→ derive_error_classes 推导失败直接 raise「cannot derive error classes」阻断第③步：闭环对 anomaly 部署的报警判定走标定阈值（§6.6A）不消费 error_classes，取单一占位类 [anomaly] 满足闭环配置非空约束与阈值法对比回退口径；仅配方确属无监督时兜底，监督配方缺语义保持 fail-closed（不静默造类误导回流分类）；②第②步部署链本就同步注册（agent-s3-{run[:8]}+版本+批准，实测该任务 agent-s3-e5c0d43a 已有 4 版全 approved）但名字只在注册模型页可猜——s3_deploy 落 meta 记注册模型名/版本号，cast-deployment current/start deployed 态返回 registered 字段（meta 未记的旧部署从部署版本反查兜底），前端第②步完成文案展示「已同步注册模型「名」（版本 N，可在算法平台→注册模型查看）」；补 2 用例（无监督占位类/监督缺语义 fail-closed），servitize 19+cast/loop 54 全绿，前端 tsc 0 错+agent 两页 10 用例过，操作手册同步 |
| 1655 | 2026-12-02 | `33cb88f7` | fix | fix(portal): 批量面板多必填列死锁根修——用户实测反馈。旧版「标签列」下拉每次只能批量一个标签列，但落库校验要求所有必填列齐全：对未标注样本填 A 列报 B 列必填、填 B 列报 A 列必填，批量在空样本上永远无法应用。改为每个标签列各一个选择器（默认「不修改」，枚举列下拉仍按映射文本显示），可逐列设置后一次应用；applyBatch 逐列合并（留空列与覆盖关闭时已有合法值的列保留样本原值，全跳过的样本不入清单），完整性校验语义不变；覆盖确认对话框逐列列出写入值；面板说明性文字按用户要求移除。测试：7 处旧用例迁移逐列 aria-label + 新增死锁回归（两必填列一次写入）与部分列保留原值两用例，门户 16 文件 145 通过 |
| 1656 | 2026-12-02 | `a58b4f6f` | fix | fix(annotation): 标签映射交互重设计——用户实测四反馈。①开关对号跑到右上角：复选框被通用 input 样式撑成 34px 大方块+双层 label 挤压——checkbox 独立样式（16px、accent-color）+单层 label 紧跟文字；②「（空）」空白映射对：空占位枚举值也生成映射行——空值不再出映射行，全空时显示引导提示；③「新增」按钮点击无效：该按钮在全部标签值都有映射对时是禁用态但无视觉反馈——整组「删除/新增映射对」机制退役（清空映射文本=不映射，语义等价且更直白）；④映射对横向 flex-wrap 挤成一团分不清配对——改为每对独占一行（标签值 → 映射文本，行卡片化纵向堆叠）。枚举值改名迁移/删除清键/切范围关映射/保存归一化语义不变。台账与平台说明文档同步。前端全量 108 文件 681 通过 |
| 1657 | 2026-12-02 | `18735708` | feat | feat(annotation): 标签映射升级为映射对编辑器——接续 84d20769 遗留未提交的 UI 改版。每枚举值自动成对出现（左=标签值只读、右=映射文本输入）；可删除单组映射对（枚举值保留、映射键清掉、门户回落显示原值），「新增」按钮补回（全部枚举值都有映射对时禁用）；枚举值改名→映射对左侧与映射键同步迁移，删枚举值→其映射对一并消失，切到范围约束→关闭映射；mapping_rows 仅编辑器 UI 态不下发后端；契约预填列不带映射初始值。上一会话该文件解析报错（TS1005）经整体重写消除：删除/新增/迁移逻辑抽为组件外纯辅助函数，JSX 只留单行表达式。台账与平台说明文档同步。前端全量 108 文件 682 通过 |
| 1658 | 2026-12-02 | `84d20769` | feat | feat(annotation): 标签列机器键固定 + 「标签映射」显示层（手动/自动统一，用户需求）。①机器键固定按序生成 label-1/label-2…，不再随「标签名称」修改而变化（它是数据集列名与训练用标识，不能中文）；标签名称自由填写，任务与标注员门户展示该名称。②「列说明」上方新增列级「标签映射」开关（默认开启，仅枚举约束列）：每个枚举值可填一个更易识别的显示文本（可用中文），标注员门户的选项/批量下拉按映射文本显示、点选与保存仍是枚举值本身——映射只方便标注，不参与训练。后端：LabelColumnCreate.enum_mappings 校验（键须在枚举值内/非空/≤64 字符/范围列禁用）+ LabelColumn.enum_mappings JSON（迁移 20261202_119）+ label_schema_snapshot 与 get_label_schema 下发。门户：SampleStream 选项/批量下拉按映射显示、指南按「原值（映射）」列对照（enumDisplayText 辅助）。编辑器：枚举值改名→映射键迁移、删行→清键、切范围→关映射、保存时映射随枚举值归一化迁移。测试：后端映射校验/落库/冻结快照、编辑器映射编辑/迁移/关闭、门户映射显示与点选传原值 |
| 1659 | 2026-12-02 | `b1839a7e` | test | test(agent): 泛化门禁桥断言翻转到异步化新架构——_deploy_s3_champion 迁出 agent_extras 后 AST 断言改三查（迁出函数不得残留=迁移回退检测/s3_deploy.deploy_s3_champion 存在且 return 后无死代码/celery 任务模块引用部署服务=异步链可达），原 2026-11-09 死代码缺陷史断言语义保留；CI run 46784319359 两平台同根因 |
| 1660 | 2026-12-02 | `c6f0518c` | style | style(portal): 标注工作区枚举选项按钮去掉序号徽标——按钮只显示标签值（用户反馈数字序号与 0/1 这类标签值易混淆）；键盘数字 1-9 快捷选择保留（F1 帮助仍有说明），提示文案改为「按键盘数字 1-9 可快速选择对应选项」，容器 title 同步；测试改为断言按钮可见文本仅标签值+新提示 |
| 1661 | 2026-12-02 | `99fa7cd8` | fix | fix(portal): 标注员门户登录 429 根修——sidecar 透传真实 IP + 门户独立限流容量。根因两层：①sidecar httpx 转发 login/register 不带任何头，主后端 client_ip() 只能看到 annotator 容器内网 IP，全体门户用户共享同一个限流桶（A-06 防「一人锁全站」的设计在门户链路被旁路）；②门户 IP 桶沿用平台口径 5 次/15min 且成败都计数，班组同一天然出口 IP 下几次登录就锁死整个门户。修复：①sidecar login/register 透传 X-Forwarded-For/X-Real-IP（nginx 8443 已还原，主后端对可信内网代理校验采用）；②配置新增 portal_login_ip_rate_limit_capacity（默认 30/15min，env PORTAL_LOGIN_IP_RATE_LIMIT_CAPACITY 可调），门户 IP 维度独立键独立容量，账号维度仍按平台口径 10/15min 防爆破。附带根修：annotator-frontend nginx proxy_pass 静态解析在 annotator 容器重建换 IP 后全站 502——照主前端 854e7e0c 模式改 resolver 127.0.0.11+变量 $annotator_upstream（真实栈实测强制换 IP .11→.16 全程可达自愈）。测试：sidecar login/register XFF 透传断言、后端门户限流独立容量+成功登录计数两用例（TestClient peer 非合法 IP 不采用 XFF，跨来源隔离由 client_ip 契约保证并真实栈验证）；真实验证：注册→激活→连错 6 次全部 401（旧配置第 5 次即 429）→正确口令 200 |
| 1662 | 2026-12-02 | `6f4c30c8` | docs | docs(plan): Mimosa 完整审计重跑结论登记——seal 352fa2cd，334 findings 甄别无新增真缺口（噪音族 270+/既有形态/密封工件既有接受），scanner_enobufs 已由完整深扫补齐 |
| 1663 | 2026-12-02 | `cf2b2cde` | fix | fix(agent): 两项遗留根修——②predict 500：通用 skl2onnx 转换的 probabilities/label 端口每行为向量（平台融合图为标量），标量化处理（单元素=decision_function 取负/多元素和≈1=类概率取首列 P(异常)）+向量量纲与标定阈值不可比改走 label 端口回退+归因同口径；①cast-deployment 段错误=部署链挪 celery worker（uvicorn 现场三次确定性崩、探针全通根因未定位——隔离即根治）：s3_deploy 服务模块+新任务+POST 入队返 queued+GET current 上报 running/failed+前端轮询续接；真 HTTP 全链验证 queued→21s→deployed→predict 200 联合过；幂等三补（模型模块路径/同名注册模型复用/部署名后缀）；推理 17+前端组件 200 passed |
| 1664 | 2026-12-02 | `3739ec7a` | style | style(frontend): 门户 hero 状态胶囊改回竖排右对齐（用户裁定竖排形态）——列内 gap 6px、右对齐 flex-end，高度 121→144px 仍远小于初版 185，对齐与真实状态口径不变 |
| 1665 | 2026-12-02 | `1da496d5` | fix | fix(frontend): 门户大模型状态胶囊假绿纠偏——只认 enabled!==false 的档案（enabled 已随供应商开关联动），全停用显黄点「不可用（全部已停用）」而非取第一个档案标绿（用户实测：停用 deepseek-flash+关闭供应商后仍假绿）；健康度面板行同步 warn 口径；新增全停用态用例，门户 8 用例全绿 |
| 1666 | 2026-12-02 | `b1ec7be7` | style | style(frontend): 门户 hero 压矮——padding 26/16、标题 26→21px、说明与 overline 收紧、三枚状态胶囊竖排改横排（右列不再撑高），实测高度 185→121px，对齐与内容不变；门户 7 用例不受影响 |
| 1667 | 2026-12-02 | `3e826568` | fix | fix(frontend): 门户 hero 左右凸出对齐修复——缺 box-sizing:border-box，max-width:1200 的内容盒加上 padding 56+边框 2 实宽 1258，左右各凸出下方区块 ~29px（用户反馈对齐问题根因）；补 border-box 后三区块（hero/快捷栏/卡片区）实测 left:116/right:1316/width:1200 完全对齐；门户 7 用例全绿 |
| 1668 | 2026-12-01 | `d91b4a8e` | docs | docs(plan): 全流程终态——监督任务 completed（LightGBM AUC 0.9891/F1 0.9552/召回 0.9074，自动标注数据闭环产出高质量监督模型）；遗留登记：cast-deployment HTTP 段错误 P1 + 智能体冠军部署在线 predict 500（serving 层 IF ONNX 形状处理，自动标注链不受影响） |
| 1669 | 2026-12-01 | `33bccdbe` | docs | docs(plan): 全流程贯通台账——无监督 e5c0d43a accepted（门禁放宽首例受益）→固化 04f93ea3→部署 280318e5/953f4d1d（cast-deployment HTTP 段错误 P1 立案，探针完成+幂等锚定）→自动标注 70087（三缺口修复）→确认回传（大任务超时放宽）→验收导出（ANALYZE 根治病态查询 4min→21s）→监督任务 249a4e13 训练中；坑清单五笔 |
| 1670 | 2026-12-01 | `9e732e46` | fix | fix(portal): 标注门户大任务超时链路放宽——annotator-frontend nginx /portal/ 补 600s 读写超时（默认 60s 对数万样本级确认/回传致 504，服务端实际持续处理）；sidecar 内部调用超时 compose 缺省 600s（ANNOTATOR_INTERNAL_TIMEOUT_SECONDS）；台账登记 7 万样本确认纯 Python 逐样本校验约 7 分钟的实测形态与异步化留项 |
| 1671 | 2026-12-01 | `e9583dc8` | fix | fix(annotation): 智能体冠军→自动标注链三处补齐——①创建校验放行随身特征脚本的可重放模型（数据集缺生成列不再硬拦 MODEL_INPUT_MISSING，执行期 annotation_feature_frame 既有验收兜底）；②预览链从 feature_schema 合成特征列合同+注入工件 metadata 特征脚本+缺列同沙箱重放（冠军 bundle 无 input_contract 键曾恒 MODEL_CONTRACT_INVALID）；③重放产物 RangeIndex 还原为预览样本键（否则输出键变 0/1/2 预览逐样本 miss MODEL_OUTPUT_INVALID）；流程实测推进：创建→预览完成 70087 样本/0 待复核；相关族 153+41 passed |
| 1672 | 2026-12-01 | `665f46dc` | feat | feat(frontend): 首页门户重设计——hero 升级渐变横幅卡（日期 overline+大标题问候+slogan+三枚带状态点的服务状态胶囊）；快捷栏改 1 主 4 次（新建智能体建模任务蓝色渐变主按钮）；中心卡重造（顶部主题色带 --v2-band 变量/40px 图标/chips 限 4+「+N」追加/stat 徽章化/悬停显形进入）；末卡落单横条版式修复 4+1 布局右侧空缺；公告与健康度列表行样式；测试合同全保留（7 用例适配 deepseek-chat 双处展示），全量 675 passed+tsc 0 错 |
| 1673 | 2026-12-01 | `9e0264c9` | fix | fix(agent): LLM 网络调用前强制提交事务——S2 阶段写状态后未提交即进分钟级 LLM 调用，事务跨网络调用打开持有 audit_chain_state 行锁，全平台带审计写的 POST（登录/回传/确认）在锁后排队冻死（任务 e0aa24ac 实证：事务 idle 6 分钟，pg_stat_activity 6 会话 Lock 排队；此前回传 14s 慢/确认 502/uvicorn 零访问日志同根因）；修=run_s1/s2/s4 三处调用入口先 commit（阶段进度先持久附带崩溃安全收益）；runner 19 passed |
| 1674 | 2026-12-01 | `221466e7` | feat | feat(agent): 特征工程可追溯与消费侧强制加载——智能体模型的输入是 S2 特征工程后的表，四条消费链「模型+特征工程」一体加载闭环（用户反馈：自动标注/闭环/编排用智能体模型必须带特征工程，否则原始数据缺生成列报「输入列不对」）——①S3 全量重放成功后特征表落盘为 dataset 工件（source=agent_features 不受内部归一化过滤、metadata 带全量列 schema/生成列/剔除列/定稿脚本/row_count，项目数据集列表直接可选；含标签列 S2 输出原样；失败不阻断留痕 feature_dataset_note；无归属项目跳过留痕），新建自动建模任务选中即带出真实列 schema，根治「AutoML input columns are missing」；②S3 档案 rounds.s3.feature_dataset + memory 指针 + 前端档案面板「特征表工件」行展示；③S3 冠军工件 metadata 随身 feature_script→注册透传版本 conversion_metadata→自动标注 load_registered_annotation_model 塞 bundle→annotation_feature_frame 缺列时同沙箱重放（行数一致+特征列齐全才采纳，失败保留原报错不吞异常）——闭环/编排/服务化此前已经配方桥接，自动标注为本轮补齐；④runner 测试 harness 补冠军物化路径（trainer stub 带 champion_model+Project 挂靠，暴露此前 accepted 用例无 project 时冠军物化恒静默失败）；⑤过期断言对齐 2026-12-01 门禁放宽默认（loop_retrain 配方固化 0.85/0.03/0.8→0.65/0.06/0.6）；新模块 test_annotation_feature_replay 4 用例登记 week_manifest，runner 22+loop 52+注册/标注/导出消费链 33+前端 tsc 0 错+agent 三页 20 用例全绿 |
| 1675 | 2026-12-01 | `b22e3d38` | fix | fix(portal): annotator sidecar 内部平台调用显式超时——httpx.AsyncClient 未传 timeout=默认 5s，回传链路（durable operation 批次创建等）实测可超 5s，sidecar ReadTimeout 后前端误报 internal portal request failed(502) 而平台侧实际已受理完成（实测 5 连点=批次 superseded 链+末批 operation completed，幂等设计正确吸收了重试风暴）；修=两处 AsyncClient 传 httpx.Timeout(ANNOTATOR_INTERNAL_TIMEOUT_SECONDS 默认 60, connect=5)；test_portal_api 31 passed |
| 1676 | 2026-12-01 | `ce349c82` | fix | fix(anomaly): 含 NaN 列毒化合成基准根修（任务 c3cbd2fc 二段根因：标识符剔除后仍 OverflowError）——真根因=「二轴实际扭矩」列 55.6% NaN（单轴工位整批记录），min/max/quantile/std 传播 NaN → uniform(nan, nan) 报同一个「high - low range exceeds valid bounds」，与巨型数值溢出同形；①引擎无监督清洗行级 dropna 剔除不完整记录并留痕 dropped_nan_rows（不填充——中位数填充=为缺失行批量造值；推理侧仍 median_imputation，口径差异在 preprocessing 可见），38990 行剔除后 31097 行远超下限；②合成基准构造层 nan-safe（nanmin/nanmax/nanquantile/nanstd + 逐列非有限/零宽区间退化填充 + perturbation 基底只取有限行）——上游清洗失效也不崩任务；③anomaly_trainer 同口径行级剔除+留痕；补 5 用例（部分 NaN 列 uniform/全基准端到端/全 NaN 列 fence 退化/trainer 留痕/低于下限报错），anomaly 全套 86 项全绿；worker 容器内原任务路径复现验证通过，真实数据全链 ocsvm 冠军 AUC 0.9672/stability 1.0 |
| 1677 | 2026-12-01 | `2c8d1ffa` | fix | fix(portal): 标注工作台 awaiting_return 刷新后「发起回传」永久禁用修复——confirmed 只存内存态，刷新后恒 false 而任务已是已确认待回传状态，回传按钮点不了、用户只能反复点「确认任务」被状态机正确拒绝（TASK_STATE_INVALID，awaiting_return 不允许重复确认）；修=任务加载时从 taskData.status 推导 confirmed 初值（任务视图早已返回 status 字段），确认后改标签场景由后端 ANNOTATION_NOT_READY 自动重确认兜底；另登记：用户所见 internal portal request failed=backend 镜像重建重启窗口 sidecar 502 兜底文案（瞬态非缺陷）；新用例 awaiting_return 刷新后直接可回传，标注前端 16 文件 140 passed |
| 1678 | 2026-12-01 | `e13d1f8a` | fix | fix(anomaly): 合成异常构造数值溢出防御 + 标识符列剔除（AutoML 任务 c3cbd2fc 实测 AUTOML_FAILED「high - low range exceeds valid bounds」）——根因=数据集 ID(主键) 列 2.1e18 量级被当特征，numpy uniform 内部整数换算溢出；①引擎无监督清洗剔「标识符类列」（唯一值比例>0.98 且 absmax>1e12，留痕 identifier_like）；②_build_uniform_outliers 区间钳制 ±1e300 并逐列排序保证 low<high（防御 inf 与溢出）；③anomaly_trainer 同口径剔标识符列+留痕，纯字符串数据明确报错；补 3 用例（ID 列剔除/非数值剔除/纯字符串 ValueError） |
| 1679 | 2026-12-01 | `ef8a074b` | fix | fix(registry): 无监督冠军注册两 bug 根修——①_registerable_items 回填 best_model.model_artifact_id 进对应族行（无监督引擎只持久化冠军一个产物、id 只在顶层 best_model，族行无产物 id → 注册恒 409/候选列表恒空/前端注册按钮不显示；回填后历史任务立即恢复可注册，产物归属校验仍由注册路径执行）；②_write_automl_registration 嵌套结构整列重建——浅拷贝+共享内层对象原地改写被 SQLAlchemy flush 判等省略 UPDATE，登记 id 从未落库（含监督任务），此前测试 expire_on_commit=False 断言内存态恒假绿；新增无监督冠军双路径回归测试含新会话重读落库断言（任务 347d16ea 用户实测：拧紧项目模型库注册成功，版本 approved+enabled） |
| 1680 | 2026-12-01 | `e291eca3` | feat | feat(anomaly): 无监督默认门禁放宽（用户实测裁定：数据不可增，每个任务都判不合格=不可用）——①默认门禁改底线护栏：synthetic_auc 0.85→0.65、stability 0.8→0.6（只拦接近随机的完全崩坏；扰动检出低是数据特性非缺陷）；②normal_fpr 门禁改按污染率动态联动 ×3 容差（ANOMALY_ACCEPTANCE_FPR_TOLERANCE 1.5→3.0；contamination=0.001 时原 0.0015 门禁卡千分位波动，任务 417041e5 实测 0.0023 合理误报被判失败）；③S4 无监督评审提示词改观察导向——perturbation_recall 低不构成 fail（数据特性），仅 synthetic_auc<0.6 接近随机才 fail，局限如实进 hints 供人工裁决；用户显式 metric_gates 仍完全生效 |
| 1681 | 2026-12-01 | `e38fbf6b` | fix | fix(agent): 评审保守升级转人工前物化 S3 冠军工件——verdict=escalate 且轮次耗尽转 AGENT_REVIEW_ESCALATE 时此前漏物化，人工采纳后部署报「未物化 S3 冠军模型」只能引擎重铸（任务 27b82af0 实测）；现升级时同步物化并把 artifact_id 写入升级详情（采纳后「直接部署本次模型」立即可用），物化失败不阻断升级回落引擎重铸 |
| 1682 | 2026-12-01 | `5facb0e2` | fix | fix(agent): 无监督任务三项修复（用户实测任务 f5a79578/417041e5）——①anomaly_trainer 剔除非数值/全 NaN 列并留痕（S2 产出混入「底盘线」字符串列致 to_numpy(float) 崩溃，数值过滤必须最先做）+ 纯字符串数据明确报错；②AGENT_MAX_ROUNDS 文案精确化——区分硬门禁失败/评审打回/保守升级各轮次数量（此前统一写「均未通过硬门禁」误导归因：417041e5 实际前两轮是评审打回、末轮才是门禁）；③向导污染率参数加推荐范围提示 0.005–0.01（0.001 过严收紧误报门禁致验收易挂） |
| 1683 | 2026-12-01 | `26a7ce8d` | fix | fix(knowledge): 检索绑定列表组内补 created_at 稳定排序键——原仅 is_system DESC 单键，非系统绑定组内顺序是 PG 堆序（无定义），总开关 PATCH 更新行后 MVCC 堆序变化导致列表位置跳变（用户实测：开启后跳到末尾/关闭后上下乱动） |
| 1684 | 2026-12-01 | `4fdbad1b` | feat | feat(agent): 重连次数 10→30（用户裁定）——10 次对「分钟级断/通翻转」窗口偏紧；30 次×10s≈覆盖 5 分钟断窗口，叠加每次尝试自身最长 240s 超时后 1h 墙钟护栏仍兜底；连续同形态失败提前放弃规则与出口探测不变 |
| 1685 | 2026-12-01 | `181c2a14` | feat | feat(agent): LLM 重连护栏收紧+重连状态可见——①重连次数 60→10（上游挂死形态 60 次零效果白挂 1h，用户实测「从未见一次失败后连回来」——重连仅对秒/分钟级瞬态抖动有效）；②提前放弃：连续 5 次同形态暂态失败触发一次出口探测（TCP 连上游 host:443），探测失败=环境级故障立即放弃不再挂满墙钟，探测成功=网络恢复重置计数继续；③on_retry 回调贯穿 run_s1/s2/s4→runner 写 run.memory_json.reconnect（独立 Session）；④任务详情页活动任务重连中显示黄色进行条「正在重连（第 N/10 次）」+错误摘要；测试 12 用例重写覆盖提前放弃/探测成功重置/间隔序列 |
| 1686 | 2026-12-01 | `c0666012` | fix | fix(frontend): 质量中心处置直达 404 + 图表图例在 echarts 6 下不渲染 + KPI 卡响应式 |
| 1687 | 2026-12-01 | `163c4db7` | fix | fix(frontend): 顶栏布局调整 + 质量管理默认落地改质量驾驶舱 |
| 1688 | 2026-12-01 | `2c03116c` | docs | docs: 质量管理使用手册——4 组 20 页+发布治理/审计问答/标注质量/可信度面板+快速上手与 FAQ（对应 origin/main 8ac1b12f） |

