# Linkraft Ubuntu 安装部署

> Windows 服务器部署使用同版本号的 `linkraft-windows-*.zip`（Docker Desktop + PowerShell 安装器），见包内 `packaging/README-WINDOWS.md` 或 Release 资产；两平台来自同一棵源码树，compose 服务与迁移链完全一致。

## 环境要求

- Ubuntu 22.04 或 24.04 LTS，4 vCPU，8 GB 内存，至少 40 GB 可用磁盘。
- Docker Engine 24+ 与 Docker Compose v2.24.4+（安装包的端口替换覆盖使用了 `!override` 语法）。部署用户必须能够直接运行 `docker`。
- 防火墙或云安全组需放行 TCP `5175`（主平台）和 `8443`（审核员门户）。首次构建需要能访问 Docker Hub、GHCR 以及配置的 Python 镜像源。
- 目标服务器的 Docker 守护进程必须能拉取以下精确版本的 CPUv1 MinIO 镜像，或提前以完全相同的镜像名导入。安装脚本绝不会用 `latest` 替代；若 Docker Hub 返回 `pull access denied`，请配置贵方批准的镜像仓库/加速器，或在安装前导入管理员提供的离线镜像 tar 文件。

## 安装

```bash
tar -xzf linkraft-ubuntu-20261216-r21.tar.gz
cd linkraft-ubuntu-20261216-r21
chmod +x packaging/*.sh ml-platform/scripts/prepare-production-secrets.sh
PUBLIC_ORIGIN=http://SERVER_PUBLIC_IP:5175 ./packaging/install-ubuntu.sh
```

安装脚本通过 `packaging/compose-ubuntu.sh` 使用 `packaging/docker-compose.legacy-cpu.yml` 完成部署。`PUBLIC_ORIGIN` 必须与浏览器打开平台时使用的完整源（origin）完全一致，不含尾部路径；该值会写入 `FRONTEND_ORIGIN` 并传入后端容器。如需放行更多精确源，请传入逗号分隔的 `PUBLIC_ORIGIN_ALIASES`，例如 `PUBLIC_ORIGIN_ALIASES=http://SERVER_PUBLIC_IP:5173,http://127.0.0.1:5173`。如果 `.env` 已存在，其中的密钥保持不变；显式传入的 `PUBLIC_ORIGIN` 只更新 CORS 源配置。

脚本会把主平台绑定到 `0.0.0.0:5175`，审核员门户暴露在 `0.0.0.0:8443`，在 `secrets/notification_master_key` 不存在时自动创建，修复绑定挂载的 `data/` 与 `uploads/` 目录属主为 UID/GID 1000，然后启动完整 Compose 栈。CPUv1 MinIO 服务器的健康检查通过 `curl` 访问其 HTTP 就绪端点；独立的 `minio-init` CPUv1 mc 容器等待 `service_healthy` 后配置别名并创建存储桶。审核员前端在镜像构建时从仓库内的 Node/Vite 源码构建，不需要宿主机预置 `dist/` 目录。生成的 `.env` 与 `secrets/` 目录包含凭据，务必妥善备份，绝不能提交到代码仓库。

安装后通过 `http://SERVER_PUBLIC_IP:5175/` 访问主平台，`http://SERVER_PUBLIC_IP:8443/` 访问审核员门户。如果启用了 UFW，请执行 `sudo ufw allow 5175/tcp` 和 `sudo ufw allow 8443/tcp`。后端端口 8000、前端端口 5173、审核员 API 端口 8444 以及 MinIO 端口 9000/9001 默认仅本机可访问。`ANNOTATOR_BIND_ADDRESS` 默认为 `0.0.0.0`；若门户只应本机访问，请在 `.env` 中改为 `127.0.0.1`。

如果部署版本早于 `FRONTEND_ORIGIN` 支持，请用精确的公网源修复现有部署并重建后端容器：

```bash
PUBLIC_ORIGIN=http://SERVER_PUBLIC_IP:5175 ./packaging/install-ubuntu.sh
./packaging/compose-ubuntu.sh up -d --force-recreate backend
./packaging/compose-ubuntu.sh up -d --force-recreate annotator annotator-frontend
./packaging/compose-ubuntu.sh restart annotator-frontend
./packaging/prepare-production-storage.sh
./packaging/compose-ubuntu.sh restart backend
```

若直接在本地 `5173` 访问前端，浏览器源必须精确为 `http://localhost:5173` 或显式配置的别名（如 `http://127.0.0.1:5173`）；`http://SERVER_PUBLIC_IP:5173` 是另一个不同的源，必须加入 `PUBLIC_ORIGIN_ALIASES`。

如需将 TCP `5173` 作为第二个公网入口，请显式绑定前端并放行端口。除非有明确理由直接暴露前端，否则请保持 `5175` 为主入口：

```bash
FRONTEND_BIND_ADDRESS=0.0.0.0 \
PUBLIC_ORIGIN=http://SERVER_PUBLIC_IP:5175 \
PUBLIC_ORIGIN_ALIASES=http://SERVER_PUBLIC_IP:5173 \
./packaging/install-ubuntu.sh
sudo ufw allow 5173/tcp
```

若想让 `5173` 成为主浏览器源，设置 `PUBLIC_ORIGIN=http://SERVER_PUBLIC_IP:5173` 并保持 `FRONTEND_BIND_ADDRESS=0.0.0.0`；未显式提供别名列表时，安装脚本会自动补上对应的 `5175` 主机别名。

## 回传验收就绪

回传批次创建后，worker 会先异步冻结并校验不可变快照。批次显示为 `pending` 不代表已经可以验收；在操作状态为 `queued` 或 `running` 时，后端会按安全契约返回 `409 RETURN_BATCH_NOT_READY`。r8 起的主平台和审核员门户会显示"回传校验中"，并在校验完成前禁用差异、验收、退回和批注操作。

回传后请在门户中点击"刷新"，确认回传操作状态为 `completed` 再验收。若持续停留在校验中，先检查 worker 和 scheduler：

```bash
./packaging/compose-ubuntu.sh ps backend worker scheduler
./packaging/compose-ubuntu.sh logs --tail=200 worker scheduler
```

r8 及更早版本存在一个 PostgreSQL 专属缺陷：`generic_annotation_tasks.status` 列宽为 `VARCHAR(24)`，而回传冻结会写入 `returned_pending_acceptance`（27 字符），导致每次回传校验都失败并表现为 `409 RETURN_BATCH_NOT_READY`（操作 `error_code` 显示为乱码如 `9h9h`，这是 SQLAlchemy 内部错误码泄漏）。SQLite 不检查 VARCHAR 宽度，所以本地开发与测试环境从未暴露该问题。r9 通过 alembic 迁移 `20260926_61` 将 `status` 与 `paused_from_status` 加宽到 `VARCHAR(32)`；升级时 `migrate` 容器会自动执行。r10 起新增自愈：冻结操作失败的回传批次不再死锁，标注员可直接重新回传，旧批次会被自动标记为 `superseded`。

r11 及更早版本的审核员/标注员门户在**非 localhost 的 HTTP 访问**下无法保持登录：登录接口返回 200 但浏览器会丢弃带 `Secure` 标志的 cookie，表现为登录后立即被弹回登录页（`/portal/auth/me` 401）。r12 起 `.env` 中 `ANNOTATOR_COOKIE_SECURE=false`（安装脚本对新装和升级部署都会写入），门户会话 cookie 不再带 Secure 标志；若将来在门户前部署 HTTPS 反向代理，把该值改回 `true` 即可。

r13 起门户会话 cookie（`portal_session`/`admin_portal_session`）的 `path` 收紧为 `/portal`：cookie 按域不按端口隔离，旧版 `path=/` 的门户 cookie 会被同机主平台（5175/5173）登录请求一并带上，触发平台 cookie-CSRF 策略返回 `CSRF_TOKEN_REQUIRED`。从 r12 及更早版本升级后，既有浏览器需**一次性手动清除**旧的门户 cookie（删除该域名下 `portal_session` 与 `admin_portal_session`，或清除站点数据）；此后主平台与门户登录互不干扰。

从 r9 及更早版本升级前已 `failed` 的回传批次，若标注员门户提示无法重新回传（assignment 仍锁在 `returned_pending_acceptance`），可执行以下 SQL 解锁后再重新回传：

```bash
./packaging/compose-ubuntu.sh exec postgres psql -U ml_platform -d ml_platform \
  -c "UPDATE annotation_assignments SET state='pending' WHERE state='returned_pending_acceptance' AND id IN (SELECT assignment_id FROM annotation_return_batches WHERE state='pending');"
```

从 r4-r8 升级时，保留现有 `.env`、`secrets/` 和数据库，只覆盖源码并重建相关服务：

```bash
tar -xzf /path/to/linkraft-ubuntu-20261216-r21.tar.gz \
  --strip-components=1 -C ~/linkraft-ubuntu-20260924-r4
cd ~/linkraft-ubuntu-20260924-r4
./packaging/compose-ubuntu.sh up -d --build --force-recreate backend worker scheduler frontend annotator annotator-frontend neo4j
./packaging/compose-ubuntu.sh ps
```

**升级到 2026-11-25 及之后的版本（补齐路线第一批起）必做一步**：生产模式新增两把必填的 Fernet 主密钥——`LLM_MASTER_KEY`（大模型档案密钥加密）与 `DATASOURCE_MASTER_KEY`（外部数据源口令加密）。缺失时 `migrate` 容器导入配置即被拒绝启动（日志出现 `Production mode requires DATASOURCE_MASTER_KEY` 或 `... LLM_MASTER_KEY`）。执行 `compose up` 之前先跑一次密钥补齐脚本：

```bash
./ml-platform/scripts/prepare-production-secrets.sh
```

脚本对 `.env` 里缺失或为空的键生成随机值，已有的非空值原样保留（换 `LLM_MASTER_KEY` 会让已保存的大模型档案密钥无法解密）。**若此前 `LLM_MASTER_KEY` 是通过 shell 环境变量等其他方式提供的，务必把 `.env` 里这一行改回原密钥。** 全新安装的 `install-ubuntu.sh` 会自动调用该脚本，无需手动执行。

从 r9–r20 升级到 r21 使用同样的流程（覆盖源码后执行上面的重建命令）。r19（2026-11-23）起 compose 新增 `neo4j` 服务（知识图谱五阶段流水线的图存储投影）；上面的升级命令已包含 `neo4j`，首次执行会从 Docker Hub 拉取 `neo4j:5-community` 镜像（约 500MB）。Neo4j 仅内网运行、不暴露宿主端口，密码经 `.env` 的 `NEO4J_PASSWORD` 配置（compose 模板内置初始默认值仅作首次启动占位，生产环境必须显式设置）；堆与页缓存已限死（128m/256m/128m）。**不启动 neo4j 也不影响平台运行**——知识图谱的图存储投影会自动降级到 PostgreSQL（事务主源），查询 API 与画布仍可用，仅图存储镜像能力（Neo4j 直连查询）缺席。r21 相比 r12 的主要变更：

- **新增平台功能**：Kubernetes 集群管理/作业运行/Notebook 会话/镜像目录/多集群治理（Week 14-16，集群在平台内登记与连通性检查，无需为本包额外配置环境变量）、闭环演示（推理→错误数据回流→阈值告警→自动重训换模型）、编排服务图工作台、资源监控页；主平台/门户时间显示统一按 UTC 解析修复（此前 UTC+8 环境统一慢 8 小时）。
- **数据库迁移**：alembic head 由 `20260926_61` 推进到 `20261216_124`（新增 `20260928_62`–`20261216_124`，含 demo_loop、compute 心跳、developer_resources、resource_governance、工作流全局模板、编排大屏计数、闭环复核收集、特征工程方式、智能体运行档案/经验/知识源、LLM 网关供应商分组、公告系统、集成学习重训开关、闭环 PSI 漂移、部署目标条件值与权重归一、无监督工况分片、知识图谱图 FK 索引与五阶段流水线、按库抽取模型，r20 新增的推理结果明细、预警中心、QMS 质量管理、问数 SQL 白名单、标签枚举映射，以及 r21 新增的闭环告警漂移报告同因合并、技能收藏与使用统计、技能仓库更名等）；升级时 `migrate` 容器自动执行，完成后请在 `./packaging/compose-ubuntu.sh logs migrate` 确认无错再验收业务。
- **门户 cookie path 收紧**：见上一节，升级后需一次性清除旧门户 cookie。
- **r14 修复 r13 安装脚本缺陷**：r13 的 `install-ubuntu.sh` 在校验前会把 `PUBLIC_ORIGIN` 的第一个字符误删（`http://` 变 `ttp://`），导致所有合法 origin 都被 `[ERROR] PUBLIC_ORIGIN must be an origin ...` 拒绝。r14 已修复（前导空白修剪改用纯空白前缀剥离写法）。若已解压 r13，可在其目录执行 `sed -i '133s|.*|PUBLIC_ORIGIN="${PUBLIC_ORIGIN#"${PUBLIC_ORIGIN%%[![:space:]]*}"}"|' packaging/install-ubuntu.sh` 就地修复，或直接改用 r14 安装包。
- **r15 模型运维修复与体验改进**：①删除已注册模型不再报 500——护栏只拦"活"引用（部署主版本与 stable/candidate/draft 发布目标），自动换模残留的 superseded/failed 历史目标随删除自动清理；模型库直接删除同样安全（级联清理引用版本与变空注册模型）；②发布运维抽屉修复 `INFERENCE_QUERY_INVALID`（分页参数校验缺陷）；③注册版本「来源训练模型」改为下拉选择（本项目已完成条目），不再需要手填 ID；④推理部署行新增「部署信息」查看抽屉；⑤API 市场全类型上线/下线按钮、predict 调用计入统计、响应字段解释；⑥界面默认中文与明亮主题（手动切换过的浏览器沿用其选择）。
- **r16 大数据集与稳定性修复**：①工作流节点完成载荷截断至前 20 行（修复大 CSV 运行十几分钟的根因）、节点默认超时 300→1800 秒（大 CSV 导入不再被节点超时杀死）、CSV 导出流式化 + 数据集预览截断 500 行（修复大数据集预览/下载 OOM 崩溃）；②终止按钮落库终态 + 修复跨工作流运行状态泄漏，支持活动运行恢复；③数据集下载使用原始文件名（支持中文文件名）、CSV 导出前置 UTF-8 BOM（修复 Excel 打开中文乱码）；④拧紧特征工程兼容中文注释表头、python_script venv 卷引导与 pandas 版本漂移修复；⑤闭环复核标签全输出可选与保存修复、正确数据按比例收集。
- **r17 工作台与拧紧算子增强**：①评估结果可视化预览——刷新/恢复后可查看历史节点结果，评估节点可开结果抽屉，指标中文化；②拧紧特征工程默认剔除泄漏判定列 + 缺失填充策略（单轴行保留）。
- **r18 智能体全链与治理安全批次**：①智能体（Agent Loop）全链——知识源多选注入、逐步确认默认化、评审升级轮内续训、轮数耗尽实况采纳、注入档案持久化、S1 超时 240s + 重试×3 + escalation 详情持久化、S4 沙箱最小环境修复、LLM 网关重试与多会话；②集成学习双层（训练器 Top-K soft-voting + 引擎终选层）与闭环/编排重训集成；③治理安全批次九~十四——算子执行面安全（AST 校验/SSRF 防护/fail-closed）、认证边界、并发幂等、部署加固、登录限流容量可配、admin 口令 env fail-closed、Mimosa 三缺口修复；④知识中心大修——检索绑定补全、经验分区隐藏防污染、图谱纯展示页签、详情中文化、预览导出；⑤安全 CVE 清零——trivy 豁免合同化、setuptools/vite/wolfi/postgresql-client 升级；⑥复验日九项缺陷根修 + 换模链四修 + 流看门狗/涓流上限（5000 行实测闭环重训换模准确率 93.46%）；⑦NUMBA_CACHE_DIR 容器修复（UMAP numba 缓存定位）。
- **r19 无监督异常检测与智能体契约加固**：①无监督异常检测一~三期全量——阈值规则/iforest/ocsvm/AutoEncoder 按族混合、工况分片挂载与路由（PSI per-shard/交叉注入/AE 早停）、机群规模化（设备级重标定 unfit 不硬迁、跨设备迁移、机群监控视图与 per-device FPR）、门禁 falsy-zero 与 precision@k 证据；②智能体契约漂移修复回路——`_validate_with_repair` 自动修复 + 失败 raw 证据留存 + 骨架提示词（实测 AUC 0.974 一轮通过）；③经验域软优先（方案 B）+ 注入档案来源域、经验/配方状态中文化（试用期/生效中）、配方库 updated_at 排序、无监督强度每算法口径；④部署目标条件值与权重归一（迁移 `_99`/`_101`）；⑤**2026-11-23 重打新增——知识图谱五阶段流水线**：LLM 深度抽取（本体按库词表+契约修复回路+断点续抽+按库专用模型）、自动融合与人工审核（同名/别名归并留痕+属性冲突仲裁队列）、Neo4j 图存储投影（PG 事务主源，未启动时自动降级 PG 查询）、图查询 API 与画布交互（路径查询/邻居/实体详情/聚焦搜索/类型图例），以及深度抽取链稳定化（celery fork 连接池根修、LLM 硬超时、并发根修、失败自动重试、web_search 注入开关）；另含知识中心实体图谱交互与布局多轮优化、知识库行内编辑（迁移 `_102`–`_104`）；⑥**2026-11-24 重打新增——抽取结果单源化与状态摘要**：一个库仅保留一份抽取结果（重新抽取并入主按钮、快速抽取清空上轮并保留大模型分片缓存、深度抽取按缓存回放、全部重抽才作废缓存）、抽取状态摘要接口（当前来源/图谱规模/分片计数，成本护栏先剔除已缓存分片再取前 N 片——分批续抽不再停在首批）、任务心跳（15 分钟内有心跳才算进行中，长任务不再失联）、抽取状态摘要 PostgreSQL 时钟时区比较崩溃修复、Neo4j 投影补索引（图谱重建 30s→0.7s）；另含 Windows 双平台安装包能力（Release 同时附 Linux tar.gz 与 Windows zip 双资产）与补齐路线文档修订（导航信息架构：新增「质量管理」板块、门户四大中心、审批与帮助为顶栏全局入口）。
- **r21 智能体技能管理一~四期与帮助中心重设计（2026-12-09–12-16）**：①技能管理页（已装技能/运行时接入）与独立「技能仓库」页——自建仓建仓/发布目录条目/条目与仓库删除、「平台内置技能库」更名；②技能收藏与使用统计（迁移 `_122`/`_123`）、技能仓库更名（迁移 `_124`）；③技能端到端复审修复一批（对话并集、直达持久化、解析告警回传、统计时机、时间格式与审计链锁）；④帮助中心重设计——章节目录按板块折叠分组+阅读导航，新增数据标注/自动建模帮助章；⑤通知管理三连击（全部删除/归属门户/筛选两项/多选批量/详情抽屉/彻底删除）；⑥质量管理——漂移报告同因合并（迁移 `_120`，66→1）、预警中心表格重排；⑦登录热切换——升级后已开标签页登录自动整页重载换新包（构建版本比对）。
- **r20 补齐路线第一批与七波验收修复（质量管理板块落地，2026-11-25–12-07）**：①推理结果明细（普通表+每日清理）、预警中心、问数 NL2SQL（sqlglot 方言白名单+列级校验）、外部数据源（独立 `DATASOURCE_MASTER_KEY`，升级必做步骤见上节）、SQL 白名单管理；②验收链真 HTTP 契约化七波——S2b/S3/S4 与盲测（模型注册/质控/置信度/影子评估七因子/CBPE 版本口径/explain 带符号方向），根治服务层直调假绿；③授权加固——agent_extras 七写端点项目级授权（Mimosa 深审发现）、agent_center resume/create 跨项目拦截、合成产线数据播种、PWA 登记。
- **r20 标注门户大任务性能与弱监督聚类增强**：7 万样本确认/回传分钟级→秒级（逐样本查询改分片集合查询）、冻结幂等（并发重派验证复用）与卡住自愈、按钮忙碌提示；UMAP 大范围解锁（>2 万样本确定性抽样拟合+全量分配，预览任务心跳）、密度聚类五参数向导可配、簇数过多预警、raw 聚类不被模型卡住、弱监督选择卡片化。
- **r20 注册与训练器修复**：无监督冠军注册两 bug 根修（best_model 回填+JSONB 判等省略 UPDATE——任务采纳后冠军不显示/登记不落库）；智能体 S3 验收训练器类别编码两层守卫（高基数标识列剔除+展开列预算，71.8GiB OOM 根修）；S3 注册模型命名语义化（名称带配方+算法、描述带任务类型/配方/目标列，存量模型附回填脚本 `ml-platform/scripts/tools/backfill_agent_s3_registration_names.py`）；AI 对话三修——附件随消息可视化、思考强度滑块白矩形、去焊接缺省提示词。
- **r20 现场稳定性修复（2026-12-09 重打新增，全部来自 r20 现场实证）**：①智能体「服务化部署冒烟 [Errno 13] bootstrap.lock」根治——python_script 引导锁移入可写的卷内（原挂载父目录 `/data` 是容器内 root 属主目录，chown 卷/改脚本都够不着；**已有部署的临时解锁**：`./packaging/compose-ubuntu.sh exec -u 0:0 backend chown 1000:1000 /data`，worker 同理）；②服务化部署冷启动超时——cast-deployment 前端超时 30s→300s + 后端启动后台预热特征工程 venv（全新部署首次现建 venv 需 1–3 分钟，曾拖垮 30s 请求）；③采纳决策补落已物化 S3 冠军工件 id 进 result_json（此前转人工物化只把 id 写进决策原因文本、采纳漏落，部署快路径读不到——「已随升级物化」与「验收时未物化」提示自相矛盾）。

## CPU 兼容性

安装包将 MinIO 固定为 `minio/minio:RELEASE.2025-07-23T15-54-02Z-cpuv1`，mc 固定为 `minio/mc:RELEASE.2025-07-21T05-28-08Z-cpuv1`。后端、worker、推理运行时、TensorBoard 网关、迁移和 MLflow 均使用基于 `python:3.11-slim-bookworm` 的专用 Dockerfile 而非 Wolfi，因此规避了此前的 `CPU does not support x86-64-v2` 报错。主平台前端与审核员前端构建使用基于 Debian Node 20 的专用 Dockerfile 并带 npm 重试；默认 registry 为 npmmirror。如需更换镜像源，请在安装前设置 `PIP_INDEX_URL` 和/或 `NPM_REGISTRY`。构建参数中刻意没有 `--resume-retries`，因为目标 pip 版本不接受该选项。

安装前请在目标服务器上核验精确镜像名：

```bash
docker image inspect minio/minio:RELEASE.2025-07-23T15-54-02Z-cpuv1 \
  minio/mc:RELEASE.2025-07-21T05-28-08Z-cpuv1
```

如果镜像存放在批准的私有仓库，请从那里拉取并以以上两个名称打标签，或加载管理员提供的离线镜像归档。在这台旧 CPU 主机上，禁止改标签为 `latest` 或使用更新的 MinIO 版本。

## 启用自编码器族（可选 torch，默认不装）

无监督异常检测的 AutoEncoder 算法族依赖 PyTorch（约 200MB wheel + 依赖）。默认构建**不安装**——该族在算法目录自动缺席，IsolationForest / OC-SVM 双族完全不受影响。需要启用时二选一：

**方式 A（现场有外网）：构建时声明开关，在线拉取 CPU 版**

```bash
docker compose build --build-arg WITH_TORCH=1 backend migrate worker scheduler
docker compose up -d --force-recreate backend worker scheduler
```

torch 通过 `--find-links` 从 PyTorch 官方 CPU wheel 目录（download.pytorch.org/whl/cpu/torch/）拉取——切勿用默认 PyPI 源装 linux 版 torch（那是 CUDA 版，带 GB 级 nvidia 依赖链）。构建后重启服务即生效。若现场策略要求显式声明源，可追加 `--build-arg TORCH_WHEEL_INDEX=<相同 URL>`。

**方式 B（完全离线）：补件 wheel 拷入 wheelhouse**

在有网的机器上按目标平台下载全集（torch CPU 版 + 依赖闭包；依赖须显式列出——platform 模式下只给 torch 会漏下依赖）：

```bash
pip download torch==2.15.0 filelock sympy jinja2 fsspec typing-extensions networkx \
  --index-url https://download.pytorch.org/whl/cpu \
  --extra-index-url https://pypi.org/simple \
  --platform manylinux_2_28_x86_64 --python-version 3.11 \
  --only-binary=:all: -d torch-addon/
```

把 `torch-addon/` 里的**全部** wheel（约 210MB torch + 数个依赖小包）拷到安装包的 `wheelhouse/` 目录，再按方式 A 声明 `WITH_TORCH=1` 构建（检测到 wheelhouse 内有 torch wheel 时走纯离线安装；缺依赖会在构建时报「No matching distribution」明确指出缺哪个）。

启用后无需任何配置：无监督建模任务的算法目录自动出现「AutoEncoder 自编码器」，与 IsolationForest / OC-SVM 同台搜索。未启用时它保持缺席，不产生任何报错。

> **2026-11-17 修复**：worker/scheduler 镜像（`Dockerfile.worker`）此前**没有** `WITH_TORCH` 段——上面的命令对 worker/scheduler 静默无效（`--build-arg` 对未声明 ARG 的 Dockerfile 只警告不报错），导致 torch 只进 API 镜像、实际执行训练的 worker 仍报 `AUTOML_ALGORITHM_UNAVAILABLE`。现已补齐：四个 backend 家族镜像（backend/migrate/worker/scheduler）均支持 `WITH_TORCH`，compose 亦已加 `args: WITH_TORCH: ${WITH_TORCH:-0}` 透传（`WITH_TORCH=1 docker compose build ...` 前缀环境变量方式与 `--build-arg` 等效，二选一）。本机 wheelhouse 已备 torch-2.15.0+cpu 离线闭包，构建自动走纯离线安装。

## 工况分片与机群模式（无监督异常检测）

无监督建模任务支持按「工况列」（如工位号/设备号）分片训练与路由（技术方案 §6.3/§7.1）：

- **分片独立模式（默认）**：新建无监督任务时传 `condition_column`（工况列名）——引擎按工况值分片训练 N 个模型，部署挂 N targets，推理按记录的工况值路由到对应模型
- **机群共享模式**：同上再传 `fleet_mode="shared"`——引擎**联合训练一个全局共享模型**（全工位数据合并）+ 每工位独立标定阈值；某工位误报超标（fpr > 1.5×contamination）时该工位标记 unfit **不挂载**，其请求由全局共享模型兜底路由（§7.5 护栏）
- 特征集 diff 前置：多工位数据须特征列同构（`tools/fleet_feature_diff.py` 校验；数值特征列 ≥3 工位一致方可入同一基线）

现场使用：无监督建模任务的 API payload 传 `condition_column` 与（可选）`fleet_mode`；前端向导的工况列字段与平台自动分片随后跟进。某工位误报超标时的处理见「 unfit 降级」——该工位数据单独建模（独立模型路径）。

## 运维操作

```bash
./packaging/compose-ubuntu.sh ps
./packaging/compose-ubuntu.sh logs -f backend worker
./packaging/compose-ubuntu.sh restart
./packaging/uninstall-ubuntu.sh
./packaging/compose-ubuntu.sh down -v  # 永久删除数据卷；仅在确认要清除数据时使用
```

重建 `annotator` 网关后需要重启 `annotator-frontend`，因为 nginx 在启动时解析上游容器地址：

```bash
./packaging/compose-ubuntu.sh restart annotator-frontend
```

修复因既有 root 属主绑定挂载导致的上传报错（无需重装）：

```bash
./packaging/prepare-production-storage.sh
./packaging/compose-ubuntu.sh restart backend
```

如果 r4、r5、r6 或 r7 部署在注册 XGBoost AutoML 结果时返回 `MODEL_CONVERSION_FAILED`，请在不替换 `.env`、`secrets/` 和数据库文件的前提下更新现有部署目录，然后重建 Python 服务：

```bash
tar -xzf /path/to/linkraft-ubuntu-20261216-r21.tar.gz \
  --strip-components=1 -C ~/linkraft-ubuntu-20260924-r4
cd ~/linkraft-ubuntu-20260924-r4
./packaging/compose-ubuntu.sh up -d --build --force-recreate backend worker scheduler
./packaging/compose-ubuntu.sh ps backend worker scheduler
```

r8 及之后版本的 worker 会在应用 Linux 地址空间限制之前导入 ONNX/XGBoost 二进制扩展。既有模型制品无需重新训练；重建后的 `backend` 容器健康后重试注册即可。

如果 r4、r5、r6 或 r7 部署出现 MinIO 健康检查问题，请部署 r8 或更新版本，或先复制 r19 的 `packaging/docker-compose.legacy-cpu.yml`。CPUv1 服务器镜像不提供 `mc` 健康检查命令；r8 改用服务器的 HTTP 就绪端点，并把存储桶创建保留在独立的 `minio-init` mc 容器中：

```bash
./packaging/compose-ubuntu.sh up -d --force-recreate minio minio-init
./packaging/compose-ubuntu.sh up -d --remove-orphans
```

如需从当前源码树重新构建安装包，运行 `./packaging/build-package.sh 20261216-r21`。**自 2026-11-24 起该命令为双平台口径**：同一命令同时产出 Linux `linkraft-ubuntu-<版本>.tar.gz` 与 Windows `linkraft-windows-<版本>.zip` 及各自 sha256（Windows zip 仅在带 powershell.exe 的 Git Bash 构建机上产出，Ubuntu/WSL 重建自动降级为只产 tar.gz）；正式发布时 Release 必须同时附带双平台资产。
