# Week 9-12 验收收口计划

## 1. 目的

完成 Week 9-12 剩余验收工作的收口，同时不混淆实现、本地测试、远端 CI、真实运行时证据与跳过状态。

当前执行基于源码提交 `430db194e5ecf0932c5ba2e6357c97ab0f2fe955`（`HEAD == origin/main`）与远端完整运行 `32681461233`（`in_progress`）。上一次运行 `32679688421` 通过了 Quality 与生产集成（production integration），但隔离 Chromium 以 `MODEL_REGISTRY_FAILED` 失败；其 Week 11-12 验证被跳过。

## 2. 当前基线

| 领域 | 状态 | 证据边界 |
|---|---|---|
| Week 9 实现 | 已完成，验收未关闭 | 当前 `main` 及本地/生产检查；绑定 SHA 的最终远端证据待补 |
| Week 10 实现 | 已完成，验收未关闭 | 当前 `main`、本地契约及生产检查；绑定 SHA 的最终远端证据待补 |
| Week 11 工具契约 | 已完成 | 容器测试 `104/104` |
| Week 11 固定资源性能 | 未关闭 | 上一次运行时尝试因服务同时退出而失败 |
| Week 11 PostgreSQL/MinIO 恢复 | 未关闭 | 尚无有效的真实恢复结果 |
| Week 11 N-1 数据升级 | 未关闭 | 夹具（fixture）已支持双 head 与种子数据写入，但基于种子数据的真实运行仍待执行 |
| Week 12 安全/CI/浏览器门禁 | 进行中 | SHA `430db19` 对应运行 `32681461233`；上一次运行 `32679688421` 的 Chromium 失败且验证被跳过 |
| Week 12 外部角色/通知矩阵 | 未关闭 | 需要独立的证据评审与制品（artifact）绑定 |
| 最终证据清单/报告 | 阻塞 | 需要当前 SHA 的远端门禁成功，并刷新 Week 11 运行时制品 |

## 3. 工作包

### WP0：冻结与证据工作区

**依赖：** 无。

**任务：**

1. 确认仓库 `main` 干净，且指向冻结的 SHA。
2. 在源码树之外创建隔离的证据根目录，用于存放临时凭据、转储（dump）文件与运行时日志。
3. 记录 Docker/WSL 版本，并强制执行 4 vCPU / 8 GiB 的资源包络（resource envelope）。
4. 渲染 Compose 配置，并验证平台 PostgreSQL 与 MLflow 使用相互独立的数据库。

**必需产出：**

- `environment.json`
- 资源包络收据
- 脱敏后的 Compose 配置收据
- 源码 SHA 与运行时镜像绑定收据

**退出标准：** 任何产出中均不出现凭据；所有运行时目标均显式隔离；源码 SHA 保持稳定。

### WP1：Week 9 生产推理验收

**依赖：** WP0；当前完整 CI 保持绿色。

**任务：**

1. 基于冻结的 SHA 重新构建或验证后端（backend）、worker、推理（inference）与 TensorBoard 生产镜像。
2. 验证镜像 ID、OCI 修订号（revision）、非 root 运行以及源码来源证明（provenance）。
3. 执行生产推理生命周期检查：API Key 认证、限流、模型修订号暴露、发布/回滚（rollout/rollback）以及就绪状态（readiness）。
4. 保留已成功的远端生产集成证据，并将其绑定到同一 SHA。

**必需产出：**

- `security/runtime-images.json`
- 生产集成结果
- 脱敏后的推理生命周期结果

**退出标准：** 所有必需检查均在同一个冻结的 SHA 上通过；不复用任何过期镜像或过期收据。

### WP2：Week 10 角色、审计与通知验收

**依赖：** WP0 与 WP1。

**任务：**

1. 针对具有代表性的项目资源，执行 owner/editor/operator/viewer/outsider 授权矩阵。
2. 演练站内（in-app）、企业微信（WeCom）、SMTP 邮件与通用 Webhook 渠道。
3. 验证成功、重试、死信、脱敏、审计记录、403 与 404 路径。
4. 采集请求/响应或事件证据，并对密钥与客户数据值做脱敏处理。

**必需产出：**

- 角色矩阵收据
- 四渠道通知收据
- 重试/死信收据
- 审计与拒绝路径收据

**退出标准：** 矩阵中每个单元格要么通过，要么有显式记录且经批准的例外；被跳过的单元格不计为通过。

### WP3：Week 11 固定资源性能

**依赖：** WP0，以及来自 WP1 的稳定隔离栈。

**任务：**

1. 在整个负载窗口内保持栈存活；一旦有服务退出，采集 `docker compose ps -a` 输出及服务日志。
2. 以冻结的并发/负载运行 `core-read`、`warm-inference` 与 `enqueue` 的第 1、2、3 轮迭代。
3. 运行 `cold-model-load` 第 1 轮迭代。
4. 运行 `welding-e2e` 第 1 轮迭代，包含十个请求，并取得终态 `completed` 证据。
5. 汇总结果，但不删除失败的原始样本。

**必需产出：**

- 全部原始性能 JSON 文件
- `performance/summary.json`
- 资源包络收据
- 运行时镜像/修订号收据

**退出标准：** 汇总结果为 `status=passed` 且 `candidate_status=passed`；所有冻结的场景与迭代均齐全；请求计数核对与提交一致性门禁均通过。

### WP4：Week 11 PostgreSQL/MinIO 备份与恢复

**依赖：** WP0，以及一个健康的隔离栈。

**任务：**

1. 在隔离的源栈中写入确定性的、具有代表性的数据库行与 MinIO 对象作为种子数据。
2. 使用基于环境变量的凭据创建 PostgreSQL 与 MinIO 备份。
3. 恢复到另一个独立的数据库与存储桶（bucket）中。
4. 比对表行数、数值、外键、对象 SHA-256、RTO 与 RPO。
5. 定稿已签名的备份收据与清单。

**必需产出：**

- 备份操作收据
- 恢复操作收据
- 备份清单
- `backup/restore-result.json`

**退出标准：** 恢复结果为 `status=passed`；行数、数值、外键、对象哈希、RTO 与 RPO 全部通过；已证明源目标与恢复目标互不相同。

### WP5：Week 11 真实 N-1 迁移

**依赖：** WP0，以及一个与生产数据库不同的隔离 PostgreSQL 目标。

**任务：**

1. 将目标库迁移到受支持的 N-1 双 head：`20260720_10_security_notifications` 与 `20260730_09`。
2. 运行 `upgrade_fixture.py seed`，并验证 `users`、`projects`、`workflows` 与 `model_library` 的行数均不为零。
3. 采集升级前快照。
4. 两次升级到 `20260819_12`；运行 `alembic current` 与 `alembic check`。
5. 验证行数据保留、外键健康度、就绪状态，以及 worker、API 与通知的冒烟（smoke）测试。

**必需产出：**

- 种子数据收据
- 升级前快照
- `upgrade/result.json`
- 升级后的就绪状态与冒烟测试收据

**退出标准：** 结果为 `status=passed`；两次升级尝试、Alembic 检查、数据保留、外键健康度、就绪状态，以及 worker、API 与通知冒烟测试全部通过。空 schema 的结果仍判定为失败。

### WP6：Week 12 最终证据清单与发布报告

**依赖：** WP1-WP5。

**任务：**

1. 下载并校验冻结 SHA 对应的远端完整运行制品。
2. 汇集 `environment.json` 以及性能、备份/恢复、升级、安全、浏览器与运行时镜像证据。
3. 运行失败即阻断（fail-closed）的证据清单工具。
4. 生成最终验收报告，其中本地、运行时、远端、失败与跳过各自单独成节。
5. 仅在所有必需产出均通过后，才更新 `DEVELOPMENT_PLAN.md` 与 `PLATFORM_STATUS.md`。

**必需产出：**

- `security/summary.json`
- `playwright/result.json`
- 最终证据清单
- 最终验收报告
- 更新后的项目状态文档

**退出标准：** 所有必需的清单门禁均通过；每个制品都绑定到同一个 SHA；没有任何必需证据被跳过或过期；工作树中不含未经评审的 Week 12 变更。

## 4. 执行顺序

1. WP0 冻结与环境校验。
2. WP1 Week 9 生产推理证据。
3. WP2 Week 10 角色/通知矩阵。
4. WP3 固定资源性能。
5. WP4 备份/恢复。
6. WP5 基于种子数据的 N-1 迁移。
7. WP6 最终清单、报告与状态收口。

如果 WP3 因服务退出而失败，应停止并先诊断生命周期问题，再重新运行负载。保留失败证据，不得继续推进到全绿清单。WP4 与 WP5 可以在彼此独立的隔离栈中运行，但必须使用同一个冻结的源码 SHA。

## 5. 最终收口规则

只有当 WP0-WP6 的退出标准全部通过时，Week 9-12 才可标记为完成。仅凭远端 CI 成功并不充分。任何必需门禁处于 `failed`、`cancelled` 或 `skipped` 状态，整体状态都保持为 `in progress`。

## 6. 可复现运行手册

以下所有命令均在验收容器内（或在仓库根目录挂载于 `/workspace` 的等效环境中）从 `ml-platform/backend` 目录执行。只替换标记为 `<...>` 的值；切勿将凭据放入命令参数或证据文件中。

### 6.1 环境与镜像证据

```bash
python tools/acceptance_environment.py environment --output <evidence>/environment.json
python tools/acceptance_environment.py runtime-images \
  --project-name <compose-project> \
  --source-commit 252abf77c547bdb637755b00d1ff1aec8f13e14d \
  --output <evidence>/security/runtime-images.json
```

继续之前，验证所记录的资源包络恰好为 4 vCPU / 8 GiB，且运行时镜像证据已将全部四个必需的生产组件绑定到冻结的 SHA。

### 6.2 性能证据

每个场景的每轮迭代各运行一次 CLI，并将每份原始结果写入 `<evidence>/performance/` 下。URL、认证环境变量名、请求体文件以及完成状态 URL 模板必须来自冻结的 Compose/API 契约；不得自行编造回退端点。

```bash
python tools/week11_performance.py run --scenario <scenario> --iteration <n> \
  --url <url> --output <evidence>/performance/<scenario>-<n>.json \
  --api-key-env <api-key-env> [scenario-specific options]
python tools/week11_performance.py summarize \
  --input-dir <evidence>/performance \
  --output <evidence>/performance/summary.json
```

一旦首次出现服务退出、认证不匹配、缺少完成证据或候选门禁失败，立即停止。在任何重启之前，采集 `docker compose ps -a` 输出、服务日志、资源限制以及失败的原始 JSON。

### 6.3 备份与恢复证据

```bash
python tools/backup_restore.py backup-postgres \
  --database-url-env <SOURCE_DATABASE_ENV> \
  --output <evidence>/backup/postgres.dump
python tools/backup_restore.py backup-minio \
  --source <isolated-source-bucket> \
  --destination <isolated-backup-dir> \
  --receipt-dir <evidence>/backup
python tools/backup_restore.py manifest --root <evidence>/backup
python tools/backup_restore.py restore-postgres \
  --dump <evidence>/backup/postgres.dump
python tools/backup_restore.py restore-minio \
  --source <isolated-backup-dir> \
  --destination <isolated-restore-bucket> \
  --receipt-dir <evidence>/backup
python tools/backup_restore.py verify \
  --source-database-env <SOURCE_DATABASE_ENV> \
  --restored-database-env <RESTORED_DATABASE_ENV> \
  --manifest <evidence>/backup/backup-manifest.json \
  --restored-bucket <isolated-restore-bucket> \
  --output <evidence>/backup/restore-result.json
```

源目标与恢复目标必须互不相同，并由工具显式确认。只有命令退出码、而行数、数值、哈希、RTO 与 RPO 未能吻合，不算通过。

### 6.4 N-1 证据

```bash
python tools/upgrade_fixture.py create \
  --revision 20260720_10_security_notifications \
  --output <evidence>/upgrade/create.json
python tools/upgrade_fixture.py seed \
  --output <evidence>/upgrade/seed.json
python tools/upgrade_fixture.py snapshot \
  --output <evidence>/upgrade/before.json
python tools/upgrade_fixture.py upgrade --target 20260819_12 \
  --output <evidence>/upgrade/result.json
```

命令环境必须设置 `UPGRADE_ACCEPTANCE_DATABASE_URL` 与 `UPGRADE_ACCEPTANCE_ISOLATED=1`。升级前检查种子数据与快照；如果任一代表性表的行数为零，则停止，并将本次运行归类为 `UPGRADE_SNAPSHOT_INVALID`。

### 6.5 最终清单

```bash
export REMOTE_CI_RUN_URL=<full-run-url>
export ACCEPTANCE_IMAGE_DIGEST=<frozen-image-digest>
python tools/evidence_manifest.py \
  --evidence-dir <evidence> \
  --output <evidence>/final-evidence-manifest.json
```

只有当性能、备份、升级、安全、运行时镜像与 Playwright 结果文件全部存在且报告 `status=passed` 之后，最后这条命令才允许成功。不得为满足清单要求而手动编辑失败的结果。

## 7. 停止/恢复规则

- 运行时失败应首先产出失败证据包；未保留失败证据包就重启容器，会使诊断线索失效。
- 被跳过的 GitHub 步骤始终视为跳过，绝不计为通过。
- 新的源码提交会使运行时镜像来源证明及所有绑定 SHA 的收据失效；须重新执行 WP0 及所有受影响的门禁。
- 只有在 WP6 通过之后，才可将状态文档从 `进行中` 改为 `已完成`，并考虑发布合并。

## 8. 当前进度记录（2026-08-24）

- 企业微信验收的 DNS/SSRF 允许列表（allowlist）问题：已修复，并已通过通知创建/发送流程验证。
- 浏览器夹具的制品存储不匹配问题：已在 `430db19` 中通过改用 MinIO 后端与本地 CI 端点修复；并已补充契约覆盖。
- 运行 `32681461233` 处于 `in_progress`。在 Chromium 验收与 Week 11-12 验证均成功之前，Week 9-12 保持为 `in progress`。
- 远端门禁之后，重新运行固定资源性能、PostgreSQL/MinIO 恢复、N-1 迁移、镜像来源证明与最终清单，并将其绑定到 `430db19`。失败、取消或跳过的制品仍视为未通过。
- 运行 `32681461233` 以 `failure` 结束：标准 Chromium 回归在使用本地 SQLite 夹具的同时继承了外部 MinIO 配置，导致在隔离的 Week 12 开始之前，MinIO 上传因连接被拒绝（connection refused）而失败。工作树中的修复对标准 Playwright 服务/夹具强制设置 `ARTIFACT_STORAGE_BACKEND=local`，并新增一条 CI 契约断言；外部验收仍以 MinIO 作为存储后端。需要新的 SHA/完整运行。
