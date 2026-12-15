# Week 13–17 云原生与数据探索开发计划

> 面向智能体执行者：按顺序执行任务，保持每个复选框可独立复核，并在宣称完成前使用仓库的验证规则。

**目标：** 在不破坏现有通用 AutoML 与数据标注合同的前提下，按依赖完成 Week 13–16 的 Kubernetes、执行、Notebook、镜像、GPU、多集群与资源治理能力，并为 Week 17 的数据探索与质量报告建立一个经过产品决策门控制的实现入口。

**架构：** 先建立由项目权限保护的 Kubernetes 控制面资源模型，再通过统一执行器抽象连接 Job/Pod、Notebook 和镜像构建。所有长操作都使用现有 DurableOperation、任务派发、幂等键和审计机制；集群凭据只保存引用，不把 kubeconfig 或 token 写入数据库、API 响应或日志。Week 17 先完成范围决策，批准后以只读、项目隔离的数据探索服务生成可追溯质量报告；多模态 Label Studio 集成保持延后。

**技术栈：** FastAPI、Pydantic v2、SQLAlchemy、Alembic、PostgreSQL/SQLite 兼容层、Redis/Celery、Kubernetes Python client、React/TypeScript、Ant Design、Vitest、Playwright、Linux/WSL kind 或等价测试集群、Artifact Storage；Week 17 推荐使用 DuckDB 读取不可变 DatasetVersion 制品。

**规格：** DEVELOPMENT_PLAN.md、DEVELOPMENT_PLAN.history-2026-08-23.md §4、OPTIMIZATION_PLAN.md §7，以及 ml-platform/docs/technical-proposals/2026-09-01-general-automl-annotation-platform.md。

## 全局约束

- Week 13–16 的当前状态为 planned；Week 17 决策门已于 2026-09-28 获批（见 Task 5 注记），状态 planned。计划建立和文档通过不等于功能完成。
- 通用平台边界优先于历史行业化代码；新模块不得增加点焊字段、路由、服务或专用工作流依赖。
- 所有 API 读写都通过现有 get_current_user、ProjectAccessService 或等价项目资源权限合同；写操作进入 AuditService，跨项目资源返回既有隐藏式 404/403 语义。
- 集群凭据使用 credential_ref/Secret 引用和最小权限 ServiceAccount；禁止明文 secret、任意 kubeconfig、任意 hostPath、privileged、Docker socket 和未审计外部 URL。
- 数据库模型变更必须提供线性 Alembic 迁移、SQLite 兼容测试、upgrade/check 证据和旧数据保留断言；不得以 create_all 代替迁移。
- 所有创建、提交、取消、重试和回收操作带 X-Request-ID、Idempotency-Key、操作 ID 和脱敏错误；迟到的 watch 或 worker 结果不能覆盖终态。
- 本地单元测试、API 集成、真实 Kubernetes/WSL、浏览器和当前 SHA 发布收据分开记录；failed、skipped、cancelled、blocked、not_run 均不能折算为 passed。
- Week 17 未经产品确认不得部署 Superset、Label Studio、iframe、外部查询代理或多模态回流链路。

## 复核重点

1. 跨项目集群、命名空间、Job、Notebook 和数据集访问必须被服务端拒绝，并且不能通过 ID、分页或错误消息侧信道泄露资源。
2. 失效凭据、TLS/endpoint 配置错误、watch 断线和集群重启必须收敛为可恢复的 connectivity_failed、orphaned 或 retryable 状态，不能伪造成功。
3. 取消、超时、重试和回收存在竞态时，只允许一个最终状态和一份审计记录，迟到的 Pod 事件不能重新打开任务。
4. GPU、CPU、内存和存储配额必须同时约束请求与实际调度标签，不能仅靠前端禁用按钮防止超配。
5. SQL 查询和质量分析必须只读、项目隔离、有行数/字节/时间上限，禁止任意数据库连接、文件路径读取和结果制品越权下载。

---

## 1. 范围与依赖图

| 阶段 | 交付范围 | 依赖 | 当前门禁 |
|---|---|---|---|
| Week 13 | 集群登记、凭据引用、命名空间、资源组、节点发现、连通性检查 | 当前项目权限/审计/制品合同 | 真实或 kind 集群只读发现与失败封闭 |
| Week 14 | Job/Pod 提交、状态、日志、取消、超时、垃圾回收、重启恢复 | Week 13 集群和命名空间 | 同一操作幂等、watch 重连、终态不可逆 |
| Week 15 | Notebook 会话、镜像目录与 rootless 构建、GPU 资源类和配额 | Week 13、14 | 无 Docker socket 的构建；GPU 无设备时明确 skipped |
| Week 16 | 多集群路由、存储挂载、配额/并发/成本治理、集群节点 Pod GPU 监控 | Week 13–15 | 单集群默认行为保持；跨集群调度有可解释拒绝原因 |
| Week 17 | SQL Lab/数据探索/质量报告决策；批准后实现只读查询和报告；多模态标注保持延后 | DatasetVersion、项目权限；若接入执行则依赖 Week 14 | 先决策后编码；未批准项保持 pending_decision |

执行顺序固定为 Week 13 → Week 14 → Week 15 → Week 16 → Week 17。Week 17 的只读数据探索可以在 Week 13 的数据权限合同稳定后做设计准备，但不得绕过决策门进入生产路由。

## 2. 文件与接口清单

> **迁移修订号更正（2026-09-28）：** 本计划编写时假设下一个空闲修订号是 `_61`；2026-09-26 main 已合入 `20260926_61_widen_annotation_task_status`。Week 13 迁移改用 `20260928_62`，Week 14–17 顺延为 `_63`–`_66`，实际修订号以各周实现日的空闲号为准。Week 13–17 的细化设计与执行入口：[Week 13 方案](../../technical-proposals/2026-09-28-week13-kubernetes-foundation.md) / [计划](2026-09-28-week13-kubernetes-foundation.md)、[Week 14 方案](../../technical-proposals/2026-09-28-week14-kubernetes-executor.md) / [计划](2026-09-28-week14-kubernetes-executor.md)、[Week 15 方案](../../technical-proposals/2026-09-28-week15-notebooks-images-gpu.md) / [计划](2026-09-28-week15-notebooks-images-gpu.md)、[Week 16 方案](../../technical-proposals/2026-09-28-week16-multi-cluster-governance.md) / [计划](2026-09-28-week16-multi-cluster-governance.md)、[Week 17 方案](../../technical-proposals/2026-09-28-week17-data-exploration-quality.md) / [计划](2026-09-28-week17-data-exploration-quality.md)。

### Week 13 文件

- Create: ml-platform/backend/app/models/cloud_resources.py
- Create: ml-platform/backend/app/schemas/cloud_resources.py
- Create: ml-platform/backend/app/services/kubernetes_client.py
- Create: ml-platform/backend/app/services/kubernetes_cluster.py
- Create: ml-platform/backend/app/api/kubernetes_clusters.py
- Create: ml-platform/backend/alembic/versions/20260928_62_cloud_resources.py
- Modify: ml-platform/backend/app/models/__init__.py, ml-platform/backend/app/config.py, ml-platform/backend/app/main.py
- Test: ml-platform/backend/tests/test_kubernetes_client.py, test_kubernetes_cluster_api.py, test_cloud_resource_migrations.py
- Create: ml-platform/frontend/src/api/kubernetes.ts, ml-platform/frontend/src/pages/KubernetesPage.tsx, ml-platform/frontend/src/pages/KubernetesPage.test.tsx
- Modify: ml-platform/frontend/src/App.tsx, ml-platform/frontend/src/components/AppLayout.tsx, ml-platform/frontend/src/i18n/index.tsx

### Week 14 文件

- Create: ml-platform/backend/app/models/kubernetes_execution.py
- Create: ml-platform/backend/app/schemas/kubernetes_execution.py
- Create: ml-platform/backend/app/services/kubernetes_executor.py
- Create: ml-platform/backend/app/tasks/kubernetes_tasks.py
- Create: ml-platform/backend/app/api/kubernetes_jobs.py
- Create: ml-platform/backend/alembic/versions/20260924_63_kubernetes_executions.py
- Modify: ml-platform/backend/app/tasks/__init__.py, ml-platform/backend/app/main.py, ml-platform/backend/app/services/operation_lifecycle.py
- Test: ml-platform/backend/tests/test_kubernetes_executor.py, test_kubernetes_job_api.py, test_kubernetes_recovery.py, test_kubernetes_logs.py
- Create: ml-platform/frontend/src/api/kubernetesJobs.ts, ml-platform/frontend/src/pages/JobRunsPage.tsx, ml-platform/frontend/src/pages/JobRunsPage.test.tsx
- Modify: ml-platform/frontend/src/App.tsx, ml-platform/frontend/src/components/AppLayout.tsx

### Week 15 文件

- Create: ml-platform/backend/app/models/developer_resources.py
- Create: ml-platform/backend/app/schemas/developer_resources.py
- Create: ml-platform/backend/app/services/notebook_service.py
- Create: ml-platform/backend/app/services/image_build_service.py
- Create: ml-platform/backend/app/services/gpu_scheduler.py
- Create: ml-platform/backend/app/api/notebooks.py, ml-platform/backend/app/api/images.py
- Create: ml-platform/backend/alembic/versions/20260924_64_developer_resources.py
- Test: ml-platform/backend/tests/test_notebook_api.py, test_image_catalog_api.py, test_image_build_security.py, test_gpu_scheduling.py
- Create: ml-platform/frontend/src/api/notebooks.ts, ml-platform/frontend/src/api/images.ts, ml-platform/frontend/src/pages/NotebookPage.tsx, ml-platform/frontend/src/pages/ImageCatalogPage.tsx
- Test: ml-platform/frontend/src/pages/NotebookPage.test.tsx, ml-platform/frontend/src/pages/ImageCatalogPage.test.tsx
- Modify: ml-platform/frontend/src/App.tsx, ml-platform/frontend/src/components/AppLayout.tsx, ml-platform/frontend/src/i18n/index.tsx

### Week 16 文件

- Create: ml-platform/backend/app/models/resource_governance.py
- Create: ml-platform/backend/app/schemas/resource_governance.py
- Create: ml-platform/backend/app/services/cluster_scheduler.py
- Create: ml-platform/backend/app/services/resource_governance.py
- Create: ml-platform/backend/app/services/storage_mounts.py
- Create: ml-platform/backend/app/api/cluster_governance.py
- Create: ml-platform/backend/alembic/versions/20260924_65_resource_governance.py
- Test: ml-platform/backend/tests/test_multi_cluster_scheduler.py, test_resource_governance.py, test_storage_mounts.py, test_cluster_observability.py
- Create: ml-platform/frontend/src/api/clusterGovernance.ts, ml-platform/frontend/src/pages/ClusterGovernancePage.tsx, ml-platform/frontend/src/pages/ClusterGovernancePage.test.tsx
- Modify: ml-platform/frontend/src/App.tsx, ml-platform/frontend/src/components/AppLayout.tsx, ml-platform/frontend/src/i18n/index.tsx

### Week 17 文件（仅批准后）

- Create: ml-platform/backend/app/models/data_exploration.py
- Create: ml-platform/backend/app/models/quality_report.py
- Create: ml-platform/backend/app/schemas/data_exploration.py, ml-platform/backend/app/schemas/quality_report.py
- Create: ml-platform/backend/app/services/query_service.py, ml-platform/backend/app/services/quality_profile.py
- Create: ml-platform/backend/app/api/data_exploration.py, ml-platform/backend/app/api/quality_reports.py
- Create: ml-platform/backend/alembic/versions/20260924_66_data_exploration_quality.py
- Test: ml-platform/backend/tests/test_data_exploration_api.py, test_query_limits.py, test_quality_reports.py
- Create: ml-platform/frontend/src/api/dataExploration.ts, ml-platform/frontend/src/api/qualityReports.ts, ml-platform/frontend/src/pages/DataExplorationPage.tsx, ml-platform/frontend/src/pages/QualityReportPage.tsx
- Test: ml-platform/frontend/src/pages/DataExplorationPage.test.tsx, ml-platform/frontend/src/pages/QualityReportPage.test.tsx
- Modify: ml-platform/frontend/src/App.tsx, ml-platform/frontend/src/components/AppLayout.tsx, ml-platform/frontend/src/i18n/index.tsx
- 本计划不创建 Label Studio service、iframe、同步 worker 或多模态回流 endpoint。

### 跨周文件

- Modify: ml-platform/backend/tests/week_manifest.py 与 ml-platform/frontend/src/weekAcceptance.test.ts，将每个新测试恰好登记一次到其所属周。
- Create: ml-platform/backend/tools/acceptance/run_week13_17_acceptance.sh 与 ml-platform/backend/tools/acceptance/week13_17_fixture.py，用于采集 Linux/WSL 证据。
- Modify: .github/workflows/ci.yml 仅在本地聚焦门禁与 kind/WSL runner 可复现之后修改；workflow 必须上传绑定被测 SHA 的证据。
- Update: 每个周门禁后更新 DEVELOPMENT_PLAN.md 与 ml-platform/docs/superpowers/plans/README.md；不使用第二套状态台账。

## 3. Task 0: 冻结合同并确定外部依赖

**文件：** 仅文档：DEVELOPMENT_PLAN.md、ml-platform/docs/superpowers/plans/README.md 以及本计划。

**接口：** 现有的项目访问、ArtifactService、DatasetVersion、DurableOperation、任务派发、审计与通知合同均为输入。本任务产出 Week 13–16 的 API 边界和一份 Week 17 决策记录。

> 2026-09-28：Week 13 子集五项决策已收口（[DEVELOPMENT_PLAN.md §4.1](../../../../DEVELOPMENT_PLAN.md)、[Week 13 技术方案 §12](../../technical-proposals/2026-09-28-week13-kubernetes-foundation.md)）；镜像仓库、GPU 节点可用性、Week 15 builder 路径与 Week 17 范围仍开放。

- [ ] 记录：当前通用平台 Task 14 的发布收据仍是发布声明的独立前提；Week 13 工作可以单独开发，但不得悄悄改变通用平台 Task 1–14 的合同。
- [ ] 确认测试集群配置：Kubernetes API endpoint、TLS 模式、namespace 引导方式、ServiceAccount 权限、镜像仓库 endpoint 以及 GPU 节点是否可用。计划中只保存环境变量名和凭据引用。
- [ ] 批准 Week 15 构建路径采用 rootless Kaniko，或明确将在线构建延后为使用预构建的不可变镜像摘要。不允许 Docker-in-Docker 或宿主机 socket 挂载。
- [ ] 确定 Week 17 SQL Lab 边界：仅限项目可见的 DatasetVersion、只读查询、行数/字节/运行时长上限、审计保留期、已保存查询的归属和成本预算。推荐实现是 DuckDB 读取制品快照；部署 Superset 属于另一项独立决策。
- [ ] 确定 Week 17 是否包含结构化数据审核扩展。多模态 Label Studio 保持延后，直到部署、账号、存储、安全与回流合同等决策记录在案。

验证：复核决策表，确认每项外部依赖都有责任人和环境；任一项未决时，Week 17 保持 pending_decision。

## 4. Task 1: Week 13 Kubernetes 基础

**接口：**

- ClusterRegistration 保存 project_id、显示名称、经允许列表校验后的 API server URL、provider/version/capabilities、默认 namespace、状态和最近一次连通性结果。
- ClusterCredentialRef 保存 secret 引用、namespace 和允许的用途；绝不保存 token 或 kubeconfig 内容。
- ClusterNamespace 与 ResourceGroup 将项目映射到集群 namespace 以及配额/调度策略。
- KubernetesClient 提供 register、只读连通性检查、列出 namespace、列出节点和应用 namespace 配额。每次调用都有明确超时并返回类型化错误码。

步骤：

- [ ] 针对项目归属、项目内集群名唯一、凭据引用校验、namespace 唯一性以及从空 SQLite 数据库升级，编写失败的模型与迁移测试。
- [ ] 实现 cloud_resources.py 与迁移 20260928_62_cloud_resources.py。为 project_id、cluster_id、status 和 last_checked_at 增加索引；增加一个保留无关表的 downgrade 测试。
- [ ] 为 create/list/get、connectivity/nodes/namespace/resource-group endpoint、跨项目隐藏访问、非法 endpoint scheme、缺少凭据、超时和审计事件创建编写 API RED 测试。
- [ ] 使用官方客户端实现 kubernetes_client.py，并提供测试用 fake client 适配器、TLS/host 允许列表校验、有界 connect/read 超时和脱敏后的异常消息。
- [ ] 通过现有项目授权与审计辅助机制实现 kubernetes_cluster.py 与 kubernetes_clusters.py。连通性检查失败时必须持久化状态和错误码，且不改变已登记的凭据引用。
- [ ] 新增 KubernetesPage，包含集群列表、连通性操作、节点能力表和 namespace/资源组状态。页面必须展示 stale/failed 状态，且绝不显示 secret 内容。
- [ ] 运行后端聚焦测试、前端页面测试、Python compileall、TypeScript 检查和 git diff --check。将测试登记到 Week 13 清单。

退出门禁：真实或 kind 集群可完成登记、检查和发现；非法或跨项目请求失败封闭；迁移与聚焦测试全绿。本门禁不包含 Job 提交。

## 5. Task 2: Week 14 Kubernetes Job/Pod 执行器

**接口：**

- KubernetesExecutor.submit 接收 project_id、cluster_id、namespace_id、镜像摘要、command、允许列表内的环境变量、资源请求、输入/输出制品绑定、超时和幂等键；返回包含 operation_id、job_name 和 status 的 ExecutionHandle。
- KubernetesExecutor.get_status、stream_logs(cursor)、cancel 和 reconcile 可安全重试。Job labels 包含 project_id、operation_id、task_id 和 revision；manifest 拒绝 privileged、hostNetwork、hostPID、hostPath 和未经批准的镜像。
- 状态映射为 queued、submitted、running、succeeded、failed、cancelled、timed_out 和 orphaned。只有 queued/submitted/running 可以迁移到 running 或终态。

步骤：

- [ ] 为确定性的 Job 命名、重复幂等重放、资源与镜像校验、labels、取消竞态、超时以及成功后迟到的 Pod 事件编写 RED 测试。
- [ ] 实现 kubernetes_execution.py、迁移 20260924_63_kubernetes_executions.py 和 kubernetes_executor.py。仅当数据库操作已持久化后才使用服务端 generateName；幂等行提交之前绝不创建集群资源。
- [ ] 实现 kubernetes_tasks.py 的 submit/watch/reconcile/reap。watch 必须从 resourceVersion 重连，回退到有界轮询，并在集群消失时持久化脱敏后的错误。
- [ ] 实现日志的 cursor/字节上限、UTF-8 替换、secret 脱敏和明确的流结束标记。取消使用前台传播，并记录操作者和原因。
- [ ] 新增 kubernetes_jobs.py 的 submit/status/logs/cancel/reconcile endpoint。复用 DurableOperation 和请求头；响应包含当前 revision 和操作 ID。
- [ ] 新增 JobRunsPage，包含状态时间线、有界日志查看器、取消/刷新控件以及超时与 orphaned 的解释。依据服务端状态禁用操作，而非仅凭本地 UI 状态。
- [ ] 运行执行器、API、恢复和日志测试；用短生命周期镜像运行 kind/WSL smoke；登记 Week 14 测试并采集绑定当前 SHA 的证据清单。

退出门禁：submit 幂等、watch 可重连、日志有界且脱敏、取消与超时恰好收敛一次、重启对账可恢复非终态操作，且真实集群 smoke 全绿。

## 6. Task 3: Week 15 Notebook、镜像与 GPU

**接口：**

- NotebookSession 表示项目/用户会话及其支撑 Job/Pod 引用、访问 URL、镜像摘要、请求的资源、空闲超时和终态。浏览器拿到的是签名的短时效启动 URL 或同源代理引用，而不是集群 token。
- ContainerImage 保存镜像仓库/仓库、不可变摘要、可见性和扫描状态。ImageBuild 保存源制品、构建操作、builder 镜像、状态、日志引用和输出摘要。
- GpuResourceClass 记录资源名称、厂商、显存、node selector、taints/tolerations 以及 allocatable/used 快照。请求必须能解析到允许的资源类和配额。

步骤：

- [ ] 为 NotebookSession 的项目/用户隔离、start/stop/delete 幂等、空闲超时、镜像摘要强制、构建上下文路径穿越、镜像仓库凭据脱敏和 GPU 请求校验编写 RED 测试。
- [ ] 使用 Week 14 执行器实现 developer_resources.py、迁移 20260924_64_developer_resources.py、notebook_service.py 和 notebooks.py。JupyterHub 集成保留在适配器之后；会话生命周期仍由平台持有。
- [ ] 实现带不可变摘要存储的 image_build_service.py 和 images.py。采用的构建路径是 rootless Kaniko 或 Task 0 选定的预构建镜像回退；不使用 Docker socket 或任意镜像仓库 push。
- [ ] 实现 gpu_scheduler.py。从 Week 13 节点快照发现 nvidia.com/gpu 容量，将资源档位转换为 Pod 资源，并在驱动、标签或配额缺失时失败封闭。
- [ ] 新增 NotebookPage 和 ImageCatalogPage，包含项目范围选择器、摘要/状态展示、有界构建日志、会话打开/停止控件和明确的 GPU 配额错误。
- [ ] 运行后端/前端聚焦测试、无 GPU 的 kind smoke，且仅在真实 NVIDIA 节点可用时运行单独标记的 GPU smoke。缺少 GPU 环境记为 skipped，而不是 passed。

退出门禁：notebook 会话与构建使用同一执行器，镜像和镜像仓库 secret 永不返回，GPU 请求仅针对已验证容量调度，非 GPU 环境有明确的 skipped 收据。

## 7. Task 4: Week 16 多集群与资源治理

**接口：**

- ClusterRoutingPolicy 按项目、能力、健康度、区域、队列和成本策略选择符合条件的集群；选择结果返回原因和策略 revision。
- StorageBinding 将项目制品/数据版本映射到 PVC 或对象存储前缀，输入只读、输出隔离。任意宿主机路径均非法。
- ResourceQuotaPolicy 限制 CPU、内存、GPU、存储、并发 Job 数和 notebook 空闲时间。ResourceUsageSnapshot 记录集群/节点/pod/GPU 用量和采集时间。

步骤：

- [ ] 为确定性路由、不健康集群排除、无容量拒绝、配额预留/释放、PVC 路径隔离、用量聚合和并发预留竞态编写 RED 测试。
- [ ] 实现 resource_governance.py、迁移 20260924_65_resource_governance.py、cluster_scheduler.py 和 storage_mounts.py。使用数据库预留行加 Kubernetes 配额检查；在每个终态或 orphaned 路径上释放预留。
- [ ] 实现 cluster_governance.py 的策略、存储绑定、配额、用量快照和对账 endpoint。每次变更都经项目授权并记录审计。
- [ ] 新增集群/节点/Pod/GPU 指标采集，基数有界并带过期数据标记。不得把现有宿主机 nvidia-smi 页面宣称为 GPU 监控；本门禁要求 Kubernetes 资源身份。
- [ ] 新增 ClusterGovernancePage，包含路由决策解释、配额、预留、过期指示器和按项目用量。保持现有单集群算力页面可用。
- [ ] 运行调度、配额、存储和可观测性测试，然后运行含一个不健康集群和一个可用集群的多集群 kind/WSL 仿真。登记 Week 16 测试并产出证据清单。

退出门禁：路由确定性且失败封闭，并发下预留不超过配额，存储绑定无法逃逸项目前缀，现有单集群路径保持向后兼容。

## 8. Task 5: Week 17 决策门与批准后的数据探索

> 2026-09-28：七项决策门已全部获批（[DEVELOPMENT_PLAN.md §4.2](../../../../DEVELOPMENT_PLAN.md)、[Week 17 技术方案 §8](../../technical-proposals/2026-09-28-week17-data-exploration-quality.md)）；实现按 [Week 17 实施计划](2026-09-28-week17-data-exploration-quality.md) 自 Task 17.1 起，完成门禁前不宣称完成。

### 8.1 决策门（始终必需）

- [ ] 记录产品对 SQL Lab/数据探索与质量报告范围、数据访问角色、查询隔离、审计保留期、结果大小/时间上限和成本预算的批准。
- [ ] 记录结构化标注审核/数据回流是否需要新 API。现有通用标注派发/回流/验收保持为基线，不得重复建设。
- [ ] 记录 Label Studio/多模态保持延后，除非单独获批的设计提供部署、身份、存储、安全与回流合同。

如果未获批准，将状态更新为 pending_decision 并到此为止。不要创建下文的迁移、API 或前端路由。

### 8.2 批准后的实现

- [ ] 为项目范围的 DatasetVersion 可见性、只读 SQL、封禁 DDL/DML/attach/copy/file 函数、行数/字节/时间上限、查询取消、审计记录和报告制品归属编写 RED 测试。
- [ ] 实现 query_service.py：以 DuckDB 读取不可变 DatasetVersion 制品、允许列表内的 SQL 语法、每次请求独立的临时数据库、有界结果序列化，且不接受任意连接字符串。实现 quality_profile.py，用确定性输入哈希生成 null/unique/type/range/duplicate/outlier 摘要。
- [ ] 新增 data_exploration.py、quality_reports.py、迁移 20260924_66_data_exploration_quality.py，以及由 ArtifactService 支撑的报告持久化。报告包含数据集版本、schema hash、查询/画像参数、生成器版本和内容哈希。
- [ ] 新增 DataExplorationPage 和 QualityReportPage，包含项目/数据集选择器、查询超时/行数预算展示、预览分页、便于审计的错误信息，以及经现有制品授权的报告下载。
- [ ] 运行查询、质量、迁移、API、前端和带认证的浏览器测试。添加能证明只读强制与当前 SHA 绑定的证据收据。

退出门禁：只交付已批准、只读、项目隔离的范围。若产品选择 Superset 而非 DuckDB，保持相同合同并另立集成计划；不得悄悄替换查询边界。

## 9. 跨周验收与发布门禁

- [ ] 将每个新增后端模块登记到 ml-platform/backend/tests/week_manifest.py 中唯一的一周；已弃用的点焊模块继续排除在通用活动套件之外。
- [ ] 将每个新增前端测试登记到 ml-platform/frontend/src/weekAcceptance.test.ts 中唯一的一周；先运行清单测试，再运行该周套件。
- [ ] 每周运行聚焦的单元/API 测试、迁移 upgrade/check、编译/类型/构建检查和 git diff --check。
- [ ] Week 13–16 运行 Linux/WSL kind 或等价的真实集群 smoke，并记录集群版本、镜像摘要、namespace、service account、资源档位、环境和证据路径。
- [ ] Week 15 在不存在 NVIDIA device plugin/节点时将 GPU 测试标记为 skipped；绝不把环境跳过折算成通过。
- [ ] 运行带认证的 Playwright 流程：集群登记、Job 提交/取消/日志、Notebook 生命周期、治理路由解释，以及获批的 Week 17 查询/报告流程。
- [ ] 将最终清单绑定到当前 commit SHA。任一必需收据处于 stale、missing、failed、cancelled、skipped、blocked 或 not_run，该周都视为进行中。
- [ ] 每个门禁后更新 DEVELOPMENT_PLAN.md，并将已完成的周记录移入 DEVELOPMENT_PLAN.history-2026-09-24.md 或更晚日期的归档；不得改写历史事实。

## 10. 明确排除项

- 不做 RAG、LLM gateway、AIHub、智能体编排重设计或动态 workflow/画布代码互转。
- 不新增行业专用算子模板或点焊写路由。
- Week 17 决策门获批之前，不部署 Label Studio、不使用 iframe、不做多模态任务同步或训练数据回流。
- 不基于 mocked Kubernetes 客户端、本地测试、历史 SHA 或计划文档宣称生产可用。
