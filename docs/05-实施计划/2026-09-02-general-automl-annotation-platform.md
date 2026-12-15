# 通用自动建模与数据标注平台实施计划

> **面向智能体执行者（agentic workers）：** 必需子技能（REQUIRED SUB-SKILL）：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐个任务地实施本计划。步骤使用复选框语法进行跟踪。

**目标：** 将整个项目迁移为通用结构化数据平台，并交付四种 AutoML 任务、多列标签标注、三种自动标注策略、独立标注员门户、可审计回传和可复现模型导出推理。

**架构：** 先建立不可变数据版本、标签 schema、任务快照、输入输出合同和版本化制品，再把 AutoML、自动标注、人工标注、回传、模型注册和离线推理接到这些合同上。主平台负责项目、数据、任务、指派、验收和模型资产；标注员门户使用独立前端、独立后端、独立账号和独立会话，只通过受认证的内部 API 交付任务和回传结果。长任务继续使用持久化 worker，但每个操作都有幂等键、租约、重试和失败封闭语义。

**技术栈：** FastAPI、Pydantic v2、SQLAlchemy、Alembic、PostgreSQL/SQLite 兼容层、Redis/Celery、Artifact Storage、pandas、scikit-learn、Optuna、joblib/ONNX、React/TypeScript、Ant Design、Vitest、Playwright、PowerShell 7。

**规格说明（Spec）：** ml-platform/docs/technical-proposals/2026-09-01-general-automl-annotation-platform.md

**配套规格说明：** ml-platform/docs/superpowers/specs/2026-08-31-multilabel-annotation-annotator-portal-design.md、2026-08-20-data-annotation-task-redesign.md、2026-08-19-automl-result-registration-design.md、2026-08-27-weak-supervision-fallback-rule-design.md。

**状态：** in_progress。技术方案已于 2026-09-02 评审通过；Task 1–4 已完成各自声明的本地聚焦范围，Task 5–14 仍需实现收口和当前 SHA 的完整验收证据。

## 全局约束

- 整个项目只面向通用扁平结构化数据；新运行时代码、数据库合同、路由和页面不得依赖行业字段、固定特征、行业标签、行业规则或专用报告。
- 输入格式固定为 CSV、Excel、Parquet、JSON、XML。JSON/XML 先归一化为扁平标量表，再进入统一 schema 和数据版本流程。
- JSON 只接受顶层对象数组或管理员指定的记录数组路径；XML 只接受管理员指定的重复记录节点路径；非标量值、重复键、重复列名和不兼容标量类型整批拒绝。
- 解析上限默认为原文件 1 GB、解压后 4 GB、100 万条记录、200 列、32 层深度、单字段 64 KB；部署可下调但不能取消。
- 持久化的 AutoML 任务类型只有 classification、multioutput_classification、regression、multioutput_regression。multilabel_classification 和 multiregression 只在写入前作为兼容别名读取，不能进入数据库或导出 manifest。
- 多标签采用多个独立目标列或标签列，不使用数组型多选值；标签列类型只允许 int、float、string，首期不实现层级标签和互斥组。
- 单目标分类恰好一个目标列，多输出分类至少两个目标列；单目标回归恰好一个目标列，多输出回归至少两个目标列；回归目标只允许 int/float。
- 管理员默认勾选全部非目标输入特征，可手动取消；输入列名、顺序、类型、缺失策略、编码映射和预处理版本写入 input contract。
- 交叉验证可选 2 至 5 折，默认 5 折；单目标分类使用分层，多输出分类使用多标签迭代分层，回归使用打乱 KFold；不可用折数不静默降级。
- 搜索方法固定支持网格、随机、贝叶斯、进化、多保真，默认贝叶斯；搜索强度为轻度 10、中度 30、高度 80、ultra 200 次；时间档位为快速 30、标准 60、扩展 120、长时 240 分钟，默认标准。
- 算法目录默认勾选全部兼容且已启用算法；单任务最多并行 2 个候选算法。用户可以选择是否计算类别权重，默认启用；不自动过采样、欠采样或合成样本。
- 分类排行按 AUC、Macro-F1、Accuracy、运行时间的字典序排序，前三项越大越好、运行时间越小越好；回归按 R²、RMSE、MAE、运行时间排序。
- 特征重要性必须展示来源、逐目标向量、聚合向量、one-hot 还原和不可用维度；全部不可用时禁止伪造等权重要性。
- 自动标注启用聚类后只能选择一种策略：cluster、rule、cluster_rule。未启用聚类时使用模型输出，不读取用户簇/规则标签。
- 启用聚类时使用所选模型的特征重要性加权 KMeans：标准化后乘以权重平方根，K 取 2 至 8，按 Silhouette Score 选最优 K；超过 100,000 条样本时最多确定性抽样 50,000 条评估，最终簇分配覆盖全量样本。
- 同一标签列的来源优先级固定为规则 > 簇 > 其他；其他兜底始终存在、不可删除，每个标签列必须配置符合类型约束的合法兜底值；同优先级冲突进入 needs_review。
- 标注员门户使用独立前端、独立后端、独立账号和独立会话，默认可配置端口 8443；主平台 Cookie、账号和令牌不与门户共享。
- 标注员主体使用不可变 annotator_subject_id；主平台只保存受控主体映射和项目授权，浏览器提交的 project_id、annotator_id 和 assignment 范围不可信。
- 多人可重叠编辑同一样本；写入携带 base revision，过期返回 409 和服务端完整标签集合，只有标注员显式确认完整集合后才允许最后写入。
- 标注员主动回传；成功回传后指派范围只读并锁定回传按钮，显式编辑并成功生成新修订后才解除锁定。
- AutoML worker 只生成候选工件和报告，不自动创建或启用模型库记录；用户必须手动选择完整成功候选后注册。
- 导出包必须包含模型、预处理、映射表、输入输出合同、推理代码、聚类方法和标签规则工件（仅关联自动标注任务修订时）、manifest、全量 SHA-256、锁定依赖、SBOM 和签名，且不包含真实数据、账号或密钥。
- 所有写接口要求 Authorization、X-Request-ID 和 Idempotency-Key；长任务返回 202 和 operation_id；列表、样本、预览和差异使用 cursor 分页，默认 50、最大 200。
- 所有状态修改携带 task_revision 或 If-Match；状态守卫、项目权限、assignment 范围和审计由服务端执行；错误统一返回 request_id、code、message、details。
- JSON/XML 解析在隔离 worker 执行；XML 禁止 DTD、外部实体、外部 schema、网络和文件系统访问；登录、注册、批量标签和密码重置执行限流与审计。
- 任何 required 测试、构建、迁移、浏览器验收、导出校验或恢复演练处于 failed、cancelled、skipped 或未执行状态时，不得把功能或阶段标记为完成。

## 文件边界总览

### 主平台后端

- 修改：ml-platform/backend/app/main.py、app/api/datasets.py、app/api/training.py、app/api/annotations.py、app/api/labeling.py、app/api/model_registry.py、app/api/model_library.py、app/api/auth.py、app/tasks/celery_app.py。
- 修改并逐步去行业化：app/api/spot_weld_quality.py、app/services/spot_weld_quality.py、app/services/spot_weld_features.py、app/tasks/spot_weld_quality_tasks.py、app/models/spot_weld_quality.py。
- 新建：app/models/data_version.py、app/models/automl.py、app/models/labeling.py、app/models/annotator.py、app/models/model_export.py；app/schemas/dataset_import.py、automl.py、labeling.py、annotation_tasks.py、annotator.py、model_export.py；app/services/data_import.py、input_contract.py、label_schema.py、annotation_tasks.py、annotation_strategies.py、weighted_clustering.py、rule_dsl.py、annotation_concurrency.py、annotator_identity.py、model_export.py、offline_inference.py。
- 新建异步入口：app/tasks/automl_tasks.py、app/tasks/annotation_tasks.py、app/tasks/model_export_tasks.py、app/tasks/annotator_sync_tasks.py。
- 新建迁移：ml-platform/backend/alembic/versions/20260902_15_generic_data_versions.py 及后续按依赖递增的迁移文件；更新 app/database_migrations.py 和 app/models/__init__.py。

### 独立标注员服务

- 新建：ml-platform/annotator/backend/app/main.py、config.py、api/auth.py、api/tasks.py、api/comments.py、services/platform_client.py、services/session.py、models/annotator.py、requirements.txt、Dockerfile。
- 新建：ml-platform/annotator/frontend/package.json、vite.config.ts、index.html、src/main.tsx、src/App.tsx、src/api/client.ts、src/api/auth.ts、src/api/tasks.ts、src/pages/LoginPage.tsx、RegisterPage.tsx、TaskQueuePage.tsx、TaskWorkspacePage.tsx、src/pages/*.test.tsx。
- 修改：docker-compose.yml、docker-compose.acceptance.yml、.env.example 或等价部署配置，注入 ANNOTATOR_PUBLIC_ORIGIN、ANNOTATOR_API_ORIGIN、ANNOTATOR_PORT=8443 和服务身份凭据引用。

### 主平台前端和测试

- 修改：ml-platform/frontend/src/App.tsx、pages/AutoMLPage.tsx、pages/AutoMLTaskPage.tsx、pages/DataAnnotationPage.tsx、pages/AnnotationPage.tsx、pages/ModelLibraryPage.tsx、api/datasets.ts、api/auth.ts、api/modelRegistry.ts、i18n/index.tsx。
- 新建：frontend/src/api/annotationTasks.ts、annotationReturns.ts、annotatorAssignments.ts、automl.ts、modelExports.ts；组件 PreviewDrawer.tsx、AssignmentDialog.tsx、ReturnBatchList.tsx、LabelSchemaEditor.tsx。
- 测试：ml-platform/backend/tests/test_genericization_contract.py、test_dataset_import_contract.py、test_automl_multioutput.py、test_label_schema.py、test_annotation_task_state.py、test_annotation_strategies.py、test_annotator_auth.py、test_annotation_concurrency.py、test_annotation_return_acceptance.py、test_model_export_contract.py、test_offline_inference_contract.py；前端对应 Vitest 和 frontend/e2e/generic-annotation-portal.spec.ts、automl-multioutput.spec.ts、model-export.spec.ts。

## Task 1: 全项目去行业化迁移基线

**目标：** 建立生产代码的通用边界，迁移旧行业数据和入口，并阻止新功能继续依赖行业字段。

**文件：**
- 新建：ml-platform/docs/migrations/2026-09-02-genericization-inventory.md
- 新建：ml-platform/backend/tests/test_genericization_contract.py
- 修改：ml-platform/backend/app/main.py、app/api/spot_weld_quality.py、app/services/spot_weld_quality.py、app/services/spot_weld_features.py、app/tasks/spot_weld_quality_tasks.py、app/models/spot_weld_quality.py、app/models/platform_models.py
- 修改：ml-platform/frontend/src/App.tsx、pages/AnnotationPage.tsx、pages/DataAnnotationPage.tsx、api/spotWeldQuality.ts、i18n/index.tsx
- 修改：ml-platform/backend/tests/week_manifest.py

**接口：**
- 提供 GET /api/annotation-tasks、POST /api/annotation-tasks 和 POST /api/automl-tasks 的通用入口。
- 旧版 spot-weld API 只允许迁移期读取、弃用响应或明确重定向，不接受新任务写入。
- migrate_legacy_quality_run(run_id: UUID) -> GenericAnnotationTask 将旧运行记录、样本、标签修订和快照转换为通用任务合同，并保留 source_legacy_id。

- [ ] **步骤 1：编写会失败的迁移和路由测试**

~~~python
def test_generic_annotation_create_does_not_require_industry_columns(client):
    response = client.post("/api/annotation-tasks", json={
        "project_id": str(project_id),
        "dataset_version_id": str(dataset_version_id),
        "mode": "manual",
        "label_schema_id": str(label_schema_id),
        "sample_scope": {"kind": "all"},
    })
    assert response.status_code == 201
    assert "industry_field" not in response.json()

def test_legacy_spot_weld_write_is_closed(client):
    response = client.post("/api/projects/{}/spot-weld/runs".format(project_id), json={})
    assert response.status_code in (410, 307)

def test_legacy_quality_run_migrates_to_generic_task(db):
    task = migrate_legacy_quality_run(db, legacy_run_id)
    assert task.mode in {"manual", "automatic"}
    assert task.source_legacy_id == str(legacy_run_id)
~~~

- [ ] **步骤 2：运行测试并确认旧实现失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m unittest tests.test_genericization_contract -v
~~~

预期：通用路由缺失或仍要求旧的行业请求体，且旧版写入路由仍被接受。

- [ ] **步骤 3：实现迁移边界**

1. 为生产源码添加禁止引用清单，覆盖旧路由前缀、固定特征 schema 名称、行业标签常量和仅限行业使用的模型类。扫描范围排除历史计划、归档证据、仅用作迁移输入的测试夹具（fixture）以及迁移文档本身。
2. 添加通用路由模块，并让 main.py 在已弃用路由之前包含这些模块。已弃用路由对写入请求返回携带 GENERIC_API_REQUIRED 的结构化 410 响应。
3. 添加单向数据迁移，把旧版运行记录复制为通用数据集版本、标签 schema、任务快照和修订历史。在新记录通过行数、sample-id 和校验和检查之前，绝不删除旧版数据行。
4. 旧的 spot-weld 服务只保留为适配器；新代码调用通用服务，绝不导入行业特征构建器。
5. 将生产环境中的导航和 i18n 文本替换为通用名称，同时保留历史文档和证据。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m unittest tests.test_genericization_contract tests.test_suite_manifest -v
rg -n -i "spot[-_ ]weld|weld_fault|report_v1|FEATURE_SCHEMA" app api models services tasks ..\..\frontend\src
py -3.14 -m py_compile app/main.py app/api/annotations.py app/services/annotation_tasks.py
git diff --check
~~~

预期：去行业化测试通过；源码扫描只返回明确标记的迁移适配器，且不存在新的业务依赖；每个新测试模块恰好归属于一个周（week owner）。

**依赖：** 无。本任务是所有后续实现的前置门禁（gate）。

## Task 2: 数据导入、数据版本和统一输入合同

**目标：** 将 CSV、Excel、Parquet、JSON、XML 统一为可复用的扁平表和不可变数据版本，并区分缺列和列值为空。

**文件：**
- 新建：ml-platform/backend/app/models/data_version.py、app/schemas/dataset_import.py、app/services/data_import.py、app/services/input_contract.py、ml-platform/backend/tests/test_dataset_import_contract.py
- 修改：ml-platform/backend/app/api/datasets.py、app/models/artifact.py、app/models/platform_models.py、app/database_migrations.py、ml-platform/backend/requirements.txt
- 新建：ml-platform/backend/alembic/versions/20260902_15_generic_data_versions.py

**接口：**
- read_dataset_upload(path: Path, source_format: str, options: ParseOptions) -> NormalizedTable
- freeze_dataset_version(db: Session, normalized: NormalizedTable, operator_id: UUID) -> DatasetVersion
- build_input_contract(frame: DataFrame, feature_columns: list[str], missing_policy: dict[str, str], preprocessing_version: str) -> InputContract
- validate_input_contract(frame: DataFrame, contract: InputContract) -> ValidationReport

- [ ] **步骤 1：为正常格式和恶意输入编写 RED 测试**

~~~python
def test_json_object_array_is_normalized_and_hash_is_stable(tmp_path):
    path = tmp_path / "rows.json"
    path.write_text('[{"id": 1, "score": 2.5}, {"id": 2, "score": 3.0}]', encoding="utf-8")
    table = read_dataset_upload(path, "json", ParseOptions(record_path=None))
    assert table.frame.columns.tolist() == ["id", "score"]
    assert table.parse_contract["parser_version"]
    assert table.schema_hash == read_dataset_upload(path, "json", ParseOptions(record_path=None)).schema_hash

def test_xml_external_entity_and_json_duplicate_key_are_rejected(tmp_path):
    xml = tmp_path / "evil.xml"
    xml.write_text("<!DOCTYPE r [<!ENTITY xxe SYSTEM 'file:///etc/passwd'>]><r/>", encoding="utf-8")
    with pytest.raises(DataImportError) as xml_error:
        read_dataset_upload(xml, "xml", ParseOptions(record_path=".//record"))
    assert xml_error.value.code == "DATA_PARSE_UNSAFE_XML"

    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('[{"a": 1, "a": 2}]', encoding="utf-8")
    with pytest.raises(DataImportError) as json_error:
        read_dataset_upload(duplicate, "json", ParseOptions(record_path=None))
    assert json_error.value.code == "DATA_PARSE_DUPLICATE_KEY"

def test_missing_column_is_not_treated_as_null():
    report = validate_input_contract(pd.DataFrame({"x": [1]}), {
        "required_columns": ["x", "y"],
        "columns": {"x": {"dtype": "int"}, "y": {"dtype": "float"}},
    })
    assert report.code == "INPUT_REQUIRED_COLUMN_MISSING"
    assert report.partial_output_allowed is False
~~~

- [ ] **步骤 2：运行聚焦测试并确认失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_dataset_import_contract.py -q
~~~

预期：解析器模块、数据版本模型或输入合同校验器不存在，或者会接受不安全的输入。

- [ ] **步骤 3：实现安全解析和版本冻结**

1. 添加使用 object_pairs_hook 的 JSON 解码器以拒绝重复键；只接受对象记录和标量值。
2. 通过经过加固的解析器依赖实现 XML 解析，拒绝 DTD/实体/schema/网络访问，并且只把属性和直接子级标量节点映射为列。
3. 在提交制品之前，强制执行文件大小、解压后大小、记录数、列数、深度、字段长度和耗时限制。
4. 将原始制品、归一化表制品、解析器选项、字段映射、解析器版本、schema 哈希、内容哈希、sample-id 索引和行定位器存储在不可变的 DatasetVersion 行中。
5. 保留管理员确认的 int、float、string 类型。未选择唯一且非空的列时，生成 UUID 样本 ID。
6. 实现 validate_input_contract，包含必需列、dtype、空值策略、枚举/范围、sample-id 和有限浮点数检查。允许存在额外的非特征列；不允许缺少必需列。
7. 添加增量式（additive）Alembic 迁移和幂等的 SQLite 兼容路径；兼容路径不得重建已有表。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_dataset_import_contract.py -q
py -3.14 -m pytest tests/test_database_migrations.py tests/test_artifact_storage_integration.py -q
py -3.14 -m alembic upgrade head
git diff --check
~~~

预期：全部五种格式都有冻结的解析合同；XXE、重复键、非标量、超出限制和路径穿越都会被拒绝，且不会产生部分数据版本；全新环境的 Alembic 迁移和旧版 SQLite 兼容路径均通过。

**依赖：** Task 1。

## Task 3: AutoML 四种任务类型和训练合同

**目标：** 在现有 AutoML 搜索基础上支持单/多输出分类和回归，保留候选工件而不自动注册模型。

**文件：**
- 新建：ml-platform/backend/app/models/automl.py、app/schemas/automl.py、app/tasks/automl_tasks.py、ml-platform/backend/tests/test_automl_multioutput.py
- 修改：ml-platform/backend/app/services/automl_catalog.py、automl_search.py、automl_execution.py、app/api/training.py、app/models/training.py、app/models/experiment.py、app/tasks/celery_app.py
- 修改：ml-platform/frontend/src/pages/AutoMLPage.tsx、AutoMLTaskPage.tsx、src/api/training.ts
- 新建：ml-platform/backend/alembic/versions/20260902_16_automl_contract.py

**接口：**
- normalize_task_type(raw: str) -> Literal["classification", "multioutput_classification", "regression", "multioutput_regression"]
- validate_target_columns(frame: DataFrame, task_type: str, target_columns: list[str]) -> TargetValidation
- run_automl_search(frame: DataFrame, contract: AutoMLContract) -> AutoMLExecutionResult
- aggregate_feature_importance(per_target: dict[str, Sequence[float]], feature_map: FeatureMap) -> FeatureImportanceReport
- rank_candidates(candidates: Sequence[CandidateSummary], task_type: str) -> list[CandidateSummary]

- [x] **步骤 1：为任务类型归一化、交叉验证（CV）、搜索和排序编写 RED 测试**

~~~python
def test_only_four_task_types_are_persisted():
    assert normalize_task_type("multilabel_classification") == "multioutput_classification"
    assert normalize_task_type("multiregression") == "multioutput_regression"
    with pytest.raises(AutoMLContractError):
        normalize_task_type("industry_quality")

def test_multioutput_classification_uses_independent_targets_and_iterative_stratification(contract):
    result = run_automl_search(frame, contract(task_type="multioutput_classification",
        target_columns=["label_a", "label_b"], cross_validation_folds=5))
    assert result.per_target["label_a"].macro_f1 is not None
    assert result.per_target["label_b"].auc is not None
    assert result.cv_strategy == "iterative_stratified"

def test_candidate_ranking_is_auc_then_f1_then_accuracy_then_runtime():
    ranked = rank_candidates([
        CandidateSummary("a", auc=0.90, macro_f1=0.60, accuracy=0.80, runtime_s=20),
        CandidateSummary("b", auc=0.90, macro_f1=0.60, accuracy=0.80, runtime_s=10),
    ], "classification")
    assert [item.algorithm_id for item in ranked] == ["b", "a"]

def test_worker_does_not_create_model_library_record(db, candidate):
    execute_automl_job(db, candidate.task_id)
    assert db.query(ModelLibrary).filter(ModelLibrary.training_job_id == candidate.task_id).count() == 0
~~~

- [x] **步骤 2：运行测试并确认当前的单输出实现失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_automl_multioutput.py tests/test_automl_catalog.py -q
~~~

预期：只接受 classification 和 regression，目标数组被忽略，或者 worker 创建了模型库记录行。

- [x] **步骤 3：实现训练合同和搜索控制项**

1. 在请求解析阶段归一化别名，并在持久化行、模型合同和 manifest 中拒绝别名。
2. 入队前校验目标数量、dtype、缺失值、有限值、类别基数和目标泄漏。
3. 为字符串型分类目标实现逐目标编码器，并实现独立估计器或显式的多输出包装器。保留逐目标的预测、指标、失败信息和特征重要性。
4. 按要求的 CV 策略实现 2-5 折选择，并在任务快照中冻结随机种子。在每个训练折内部拟合预处理。
5. 开放全部五种搜索方法、四档搜索强度、四档时间预算、默认勾选全部兼容算法族的算法多选，以及由用户控制的类别权重开关。
6. 实现 AUC 从 predict_proba 回退到 decision_function；当任一目标缺少有效的连续分数时，将 AUC 标记为不可用，并将该候选排除在完整 AUC 层级之外。
7. 持久化逐目标报告、聚合指标、搜索配置、运行时间、输入合同、预处理和特征重要性报告。候选完成时可以存储制品，但不能修改模型注册表。
8. 将 tasks/automl_tasks.py 接入持久化调度器，并支持幂等键、租约字段、进度和取消。

- [x] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_automl_multioutput.py tests/test_automl_catalog.py tests/test_training.py tests/test_automl_tracking.py -q
py -3.14 -m py_compile app/services/automl_catalog.py app/services/automl_search.py app/services/automl_execution.py
git diff --check
~~~

预期：四种任务类型、2-5 折 CV、全部搜索控制项、排序、特征重要性以及 worker 不注册模型的测试均通过；不完整的候选无法注册。

**依赖：** Task 1 和 Task 2。

**当前检查点（2026-09-04）：** Task 3 仍为 `in_progress`。四种任务类型、2 折合同入口、多输出派发入口、联合标签频次校验以及仅制品候选注册兼容性均已实现，并由聚焦测试覆盖。步骤 3 和步骤 4 仍未完成，因为真实的多输出制品/预测持久化、迭代分层折分配、折内预处理、搜索强度/时间预算/类别权重控制项、完整的逐目标/聚合与 AUC 层级报告、请求幂等/取消/恢复、持久化 worker 接线以及前端控制项尚未完成。后续恢复时，先对这些缺口做限定范围的重新评审；在此检查点关闭前，不要开始 Task 4。

## Task 4: 标签 schema、类型校验和修订历史

**目标：** 提供版本化的多列标签合同，并让手动标签、自动标签和回传都经过同一列级校验。

**文件：**
- 新建：ml-platform/backend/app/models/labeling.py、app/schemas/labeling.py、app/services/label_schema.py、app/services/annotation_concurrency.py、ml-platform/backend/tests/test_label_schema.py
- 修改：ml-platform/backend/app/models/platform_models.py、app/models/__init__.py、app/api/annotations.py
- 新建：ml-platform/backend/alembic/versions/20260902_17_label_schema_revision.py
- 修改：ml-platform/frontend/src/pages/DataAnnotationPage.tsx
- 新建：ml-platform/frontend/src/components/LabelSchemaEditor.tsx、src/components/LabelSchemaEditor.test.tsx

**接口：**
- validate_label_value(column: LabelColumnContract, value: object) -> object
- validate_label_values(schema: LabelSchemaContract, values: Mapping[str, object], allow_partial: bool) -> dict[str, object]
- write_label_revision(db: Session, task_id: UUID, sample_id: str, values: Mapping[str, object], author_id: UUID, base_revision: int) -> LabelWriteResult
- get_current_label_set(db: Session, task_id: UUID, sample_id: str) -> CurrentLabelSet

- [x] **步骤 1：为 int/float/string 类型和独立列编写 RED 测试**

~~~python
def test_label_types_reject_invalid_values():
    assert validate_label_value(LabelColumnContract("count", "int"), "12") == 12
    with pytest.raises(LabelValueError):
        validate_label_value(LabelColumnContract("count", "int"), "12.5")
    with pytest.raises(LabelValueError):
        validate_label_value(LabelColumnContract("score", "float"), float("nan"))
    with pytest.raises(LabelValueError):
        validate_label_value(LabelColumnContract("name", "string", max_length=4), "abcdef")

def test_partial_edit_preserves_unmodified_label_columns():
    result = write_label_revision(db, task_id, sample_id,
        {"label_a": "accepted"}, annotator_id, base_revision=2)
    assert result.values == {"label_a": "accepted", "label_b": 3}
    assert result.revision_no == 3

def test_completion_rejects_missing_required_label():
    with pytest.raises(LabelValueError) as error:
        validate_label_values(schema, {"label_a": 1}, allow_partial=False)
    assert error.value.code == "LABEL_REQUIRED_MISSING"
~~~

- [x] **步骤 2：运行聚焦测试并确认失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_label_schema.py -q
~~~

预期：当前的单标签字符串存储会接受无效的数值，或者无法保留独立列和修订号。

- [x] **步骤 3：实现 schema 和修订持久化**

1. 添加 label_schemas、label_columns、label_value_constraints、annotation_task_labels、annotation_sample_current、annotation_revisions、annotation_comments 和 annotation_confirmations，并建立项目和任务索引。
2. 在创建 schema 版本时冻结机器键、显示名称、序号、类型、必填标志、枚举/范围和字符串字节上限。不要强制转换数组或多选值。
3. 将当前完整值与不可变修订分开存储。每条修订记录作者、来源、基础修订（base revision）、动作、时间戳和来源引用。
4. 实现精确的 int 解析、有限 float 校验、UTF-8 字符串长度和枚举检查。编辑期间允许部分写入，但在确认和回传时拒绝缺失的必填值。
5. 添加迁移回填，将旧版单标签字段转换为单列 schema，并保留旧版修订 ID。
6. 更新编辑器，使管理员能够创建列、选择类型和约束，并在提交前显示校验错误。

- [x] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_label_schema.py -q
py -3.14 -m pytest tests/test_database_migrations.py -q
Set-Location ..\frontend
npm test -- --run src/components/LabelSchemaEditor.test.tsx
npm run build
~~~

预期：类型和必填值测试通过，schema 迁移具备幂等性，且编辑器发送带类型的独立值。

**依赖：** Task 1 和 Task 2。

## Task 5: 标注任务状态机、任务列表和预览

**目标：** 统一手动标注和自动标注任务的创建、预览、发布、执行、暂停、完成和归档行为，所有操作停留在任务列表或预览上下文。

**文件：**
- 新建：ml-platform/backend/app/services/annotation_tasks.py、app/schemas/annotation_tasks.py、ml-platform/backend/tests/test_annotation_task_state.py
- 修改：ml-platform/backend/app/api/annotations.py、app/models/labeling.py、app/tasks/annotation_tasks.py、app/main.py
- 新建：ml-platform/backend/alembic/versions/20260902_18_annotation_task_state.py
- 修改：ml-platform/frontend/src/pages/AnnotationPage.tsx、DataAnnotationPage.tsx
- 新建：ml-platform/frontend/src/api/annotationTasks.ts、src/components/PreviewDrawer.tsx、src/components/AssignmentDialog.tsx、src/pages/DataAnnotationPage.test.tsx

**接口：**
- create_annotation_task(db: Session, request: AnnotationTaskCreate, actor: Principal) -> AnnotationTaskResponse
- create_annotation_preview(task_id: UUID, task_revision: int, config_hash: str) -> OperationRef
- transition_annotation_task(task_id: UUID, expected_revision: int, action: TaskAction) -> AnnotationTaskResponse
- list_annotation_tasks(project_id: UUID, cursor: str | None, limit: int) -> CursorPage[AnnotationTaskResponse]
- get_annotation_preview(task_id: UUID, preview_id: UUID, cursor: str | None, limit: int) -> AnnotationPreviewPage

- [x] **步骤 1：为状态守卫和预览幂等编写 RED 测试**

~~~python
def test_manual_task_publish_requires_preview_ready(client):
    response = client.post("/api/annotation-tasks/{}/publish".format(task_id), json={
        "task_revision": 0,
    })
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "TASK_STATE_INVALID"

def test_preview_reuses_same_operation_for_same_config_hash(client):
    payload = {"task_revision": 0, "config_hash": "sha256:abc"}
    first = client.post("/api/annotation-tasks/{}/preview".format(task_id), json=payload)
    second = client.post("/api/annotation-tasks/{}/preview".format(task_id), json=payload)
    assert first.status_code == second.status_code == 202
    assert first.json()["operation_id"] == second.json()["operation_id"]

def test_automatic_task_execution_requires_valid_preview(client):
    response = client.post("/api/annotation-tasks/{}/execute".format(task_id), json={
        "task_revision": 1,
        "preview_id": str(other_preview_id),
    })
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "PREVIEW_STALE"
~~~

- [x] **步骤 2：运行测试并确认当前端点失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_task_state.py -q
~~~

预期：现有标注 API 接受直接修改状态、没有预览操作键，或者无法区分过期预览。

- [x] **步骤 3：实现任务合同**

1. 添加任务快照，包含数据集版本、固定的 sample-id 集合、可见列、标签 schema、说明和配置哈希。
2. 实现以下状态：draft、previewing、preview_ready、executing、awaiting_annotation、in_progress、awaiting_return、returned_pending_acceptance、accepted、completed、paused、cancelled、failed 和 needs_review。
3. 在服务端强制执行状态转换守卫。配置变更会递增 task_revision，并使之前的预览失效。
4. 将预览和执行改为异步，返回 operation_id，持久化进度，并以 cursor 分页方式提供样本统计、簇统计、规则命中和最终标签。
5. 手动任务和自动任务共用一个任务列表。API 从不重定向到详情页，响应中包含预览和指派的操作入口。
6. 为每次状态转换记录审计事件，并拒绝由客户端提供的、与已存储快照不一致的项目或样本范围。

- [x] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_task_state.py -q
Set-Location ..\frontend
npm test -- --run src/pages/DataAnnotationPage.test.tsx
npm run build
~~~

预期：状态和幂等测试通过；手动和自动任务的列表操作显示预览和指派控件，且不会自动跳转页面。

**依赖：** Task 2 和 Task 4。

**当前检查点（2026-09-12）：** Task 5 在其声明的实现范围和本地运行时验收范围内已完成。当前工作树验证通过：后端 `tests/test_annotation_task_state.py tests/test_annotation_task_state_api.py tests/test_async_operation_contract.py` 结果为 **75 passed, 5 warnings**，前端 `DataAnnotationPage.test.tsx PreviewDrawer.test.tsx weekAcceptance.test.ts` 结果为 **60 passed**，且 `npm run build` 成功。现有的 Task 5 运行时收据覆盖了真实的 Redis/Celery 预览派发、使用同一操作标识的 worker 终止与重启恢复，以及针对 **5,000** 条结果的重复投递保护。Task 14 仍为 `in_progress`；这些结果并不代表已取得当前 SHA 的发布收据、完整的后端验收、Docker/WSL 全栈连续性或远程 CI 结果。

## Task 6: 三种自动标注策略和特征重要性加权 KMeans

**目标：** 实现未聚类时的模型输出、聚类后的 cluster/rule/cluster_rule 互斥策略，以及可复现的加权 KMeans 和逐列来源链。

**文件：**
- 新建：ml-platform/backend/app/services/weighted_clustering.py、app/services/rule_dsl.py、app/services/annotation_strategies.py、ml-platform/backend/tests/test_annotation_strategies.py
- 修改：ml-platform/backend/app/services/spot_weld_quality.py、app/api/labeling.py、app/tasks/annotation_tasks.py、app/models/labeling.py
- 新建：ml-platform/backend/alembic/versions/20260902_19_annotation_strategy_artifacts.py
- 修改：ml-platform/frontend/src/pages/DataAnnotationPage.tsx、src/api/annotationTasks.ts
- 新建：ml-platform/frontend/src/pages/AutomaticAnnotationConfig.test.tsx

**接口：**
- aggregate_model_importance(per_target: Mapping[str, Sequence[float]], feature_map: FeatureMap) -> ImportanceVector
- build_weighted_clusters(frame: DataFrame, model: object, feature_contract: InputContract, seed: int, max_k: int = 8) -> ClusterArtifact
- validate_strategy_config(config: AutomaticAnnotationConfig, schema: LabelSchemaContract) -> None
- apply_annotation_strategy(model_output: Mapping[str, object], cluster_id: int | None, frame_row: Mapping[str, object], config: AutomaticAnnotationConfig) -> AnnotationDecision

- [ ] **步骤 1：为策略互斥、兜底和加权聚类编写 RED 测试**

~~~python
def test_strategy_is_exclusive_and_fallback_is_required():
    with pytest.raises(StrategyConfigError):
        validate_strategy_config(AutomaticAnnotationConfig(
            clustering=True, strategy="cluster_rule",
            cluster_labels={"1": {"label_a": "x"}},
            rules=[{"id": "r1", "values": {"label_a": "y"}}],
        ), schema)
    with pytest.raises(StrategyConfigError) as error:
        validate_strategy_config(AutomaticAnnotationConfig(
            clustering=True, strategy="cluster",
            cluster_labels={"1": {"label_a": "x"}},
        ), schema)
    assert error.value.code == "CLUSTER_FALLBACK_REQUIRED"

def test_cluster_rule_uses_rule_then_cluster_then_other_per_column():
    decision = apply_annotation_strategy(
        {"label_a": "model-a", "label_b": "model-b"}, cluster_id=2,
        {"score": 0.9},
        config_with_rule_cluster_and_other(),
    )
    assert decision.values == {"label_a": "rule-a", "label_b": "cluster-b"}
    assert decision.provenance["label_a"]["source"] == "rule"

def test_weighted_kmeans_scores_k_2_to_8_and_assigns_all_rows(model, frame):
    artifact = build_weighted_clusters(frame, model, input_contract, seed=7)
    assert set(artifact.k_scores) <= set(range(2, 9))
    assert len(artifact.labels) == len(frame)
    assert artifact.sample_count_evaluated <= 50000
~~~

- [ ] **步骤 2：运行聚焦测试并确认失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_strategies.py -q
~~~

预期：旧的规则服务只存储单个字符串标签、不具备 cluster/rule 互斥，或者执行的是不加权聚类。

- [ ] **步骤 3：实现策略流水线**

1. 未启用聚类时，将经过校验的模型输出复制到每个标签列并记录 source=model；忽略簇标签值和规则标签值。
2. 启用聚类时，要求在 cluster、rule 或 cluster_rule 中恰好选择一种。要求每个标签列都配置不可变的 other（其他）映射，并校验其类型。
3. 实现特征重要性聚合：逐目标的非负有限向量做 L1 归一化，one-hot 维度还原到源列，多目标向量等权平均。和为零或不可用的向量产生 needs_review。
4. 标准化数值/编码后的特征空间，计算 weights = importance / sum(importance)，然后将每个维度乘以 sqrt(weight)。使用 Silhouette Score 评估 K 从 2 到 8 的取值：行数不超过 100,000 时使用全部行，超过该阈值时使用基于哈希的确定性抽样，最多 50,000 行。在全部合格行上运行最终的 KMeans。
5. 持久化随机种子、权重向量、特征映射、K 值得分、抽样模式/哈希、簇中心、预处理制品和最终分配制品。
6. 实现 cluster 策略：作用于选定的一个或多个簇，并带有 other 兜底；实现 rule 策略：使用带类型的条件 DSL 和多列取值；实现 cluster_rule 策略：按列采用 rule > cluster > other 的优先级。
7. 将同优先级冲突、缺失映射、无效规则和无效标签值送入 needs_review。绝不静默合并冲突值。
8. 在预览中返回模型输出、簇 ID、命中的规则 ID、最终值和来源链；不要把内部来源链带入回传的数据版本。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_strategies.py tests/test_api_spot_weld_quality.py -q
py -3.14 -m py_compile app/services/weighted_clustering.py app/services/rule_dsl.py app/services/annotation_strategies.py
git diff --check
~~~

预期：全部三种策略模式、兜底和加权 KMeans 测试通过；一个 10,000 行的测试夹具验证全量行分配和有上限的 Silhouette 抽样。

**依赖：** Task 3、Task 4 和 Task 5。

## Task 7: 标注员独立认证、主体映射和服务边界

**目标：** 建立独立标注员账号、认证服务、会话和主平台主体映射，确保门户不复用主平台登录态。

**文件：**
- 新建：ml-platform/annotator/backend/app/main.py、config.py、api/auth.py、services/session.py、services/platform_client.py、models/annotator.py、requirements.txt、Dockerfile
- 新建：ml-platform/backend/app/models/annotator.py、app/services/annotator_identity.py、app/api/annotator_internal.py、ml-platform/backend/tests/test_annotator_auth.py
- 修改：ml-platform/backend/app/models/user.py、app/api/auth.py、app/config.py、app/main.py
- 新建：ml-platform/backend/alembic/versions/20260902_20_annotator_identity.py
- 修改：docker-compose.yml、docker-compose.acceptance.yml、.env.example 或等价配置文件

**接口：**
- register_annotator(data: AnnotatorRegisterRequest) -> AnnotatorAccountView
- authenticate_annotator(username: str, password: str) -> PortalSession
- map_annotator_subject(subject_id: UUID, platform_principal_id: UUID | None, actor: Principal) -> SubjectMapping
- require_portal_session(request: Request) -> AnnotatorPrincipal
- verify_internal_service_token(request: Request, required_scope: str, project_id: UUID) -> ServicePrincipal

- [ ] **步骤 1：为独立认证和吊销编写 RED 测试**

~~~python
def test_portal_registration_requires_eight_character_password(client):
    response = client.post("/portal/auth/register", json={
        "username": "annotator-a", "password": "short"
    })
    assert response.status_code == 422

def test_portal_cookie_is_not_accepted_by_platform_auth(portal_client, platform_client):
    login = portal_client.post("/portal/auth/login", data={
        "username": "annotator-a", "password": "valid-pass-8"
    })
    platform_client.cookies.update(login.cookies)
    response = platform_client.get("/api/auth/me")
    assert response.status_code == 401

def test_disabled_or_reset_annotator_session_is_invalidated(db, session):
    disable_annotator(db, session.subject_id)
    with pytest.raises(PortalAuthError) as error:
        require_portal_session(session.request)
    assert error.value.code == "ANNOTATOR_SESSION_REVOKED"
~~~

- [ ] **步骤 2：运行测试并确认共享认证实现失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotator_auth.py -q
~~~

预期：不存在门户服务、主平台接受门户令牌，或者缺少密码/会话吊销规则。

- [ ] **步骤 3：实现独立身份和服务合同**

1. 添加 annotator_accounts、annotator_sessions、annotator_subject_mappings 和 project_annotator_grants，包含不可变的主体 ID、状态、session_version 和审计字段。
2. 使用 Argon2id 或同等强度的密码哈希，接受 8-128 位的密码长度，对未知账号返回通用错误，并对注册/登录/重置施加限流。
3. 将门户 origin、API origin 和端口保存在环境配置中；ANNOTATOR_PORT 默认为 8443，且不得在前端代码中硬编码。
4. 通过带 Secure、HttpOnly 和受控 SameSite 属性的 Cookie 签发短时效、可轮换的门户会话。在禁用账号、重置密码、撤销项目授权和撤销服务授权时递增 session_version。
5. 使用服务 JWT 或 mTLS 认证门户到主平台的调用，并校验 issuer、audience、过期时间、nonce、scope 和项目 ID。绝不将浏览器 Cookie 传给内部端点。
6. 提供用于账号审核、项目授权/撤销、指派交付和会话失效的内部端点；拒绝由客户端提供的项目或标注员身份。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotator_auth.py tests/test_database_migrations.py -q
Set-Location ..\annotator\backend
py -3.14 -m pytest -q
docker compose -f ..\..\..\docker-compose.yml config
~~~

预期：独立的登录/注册/吊销以及服务令牌测试通过；Compose 在配置的 8443 端口上暴露门户，且不接受任何主平台 Cookie。

**依赖：** Task 1、Task 2 和 Task 4。

## Task 8: 指派、重叠样本并发、自动保存和回传锁

**目标：** 将管理员指派固定样本范围给一个或多个标注员，并实现乐观 revision、显式冲突确认、主动回传和回传后的只读锁。

**文件：**
- 新建：ml-platform/backend/app/services/annotation_concurrency.py、app/schemas/annotator.py、ml-platform/backend/tests/test_annotation_concurrency.py
- 修改：ml-platform/backend/app/api/annotations.py、app/api/annotator_internal.py、app/models/labeling.py、app/tasks/annotator_sync_tasks.py
- 新建：ml-platform/annotator/backend/app/api/tasks.py、api/comments.py、services/platform_client.py
- 新建：ml-platform/backend/alembic/versions/20260902_21_annotation_assignments.py

**接口：**
- create_assignments(task_id: UUID, annotator_ids: list[UUID], sample_scope: SampleScope, due_at: datetime | None, actor: Principal) -> list[Assignment]
- save_labels(assignment_id: UUID, sample_id: str, values: Mapping[str, object], base_revision: int) -> LabelWriteResult | RevisionConflict
- confirm_assignment(assignment_id: UUID, task_revision: int, scope_hash: str) -> ConfirmationResult
- edit_for_return(assignment_id: UUID, task_revision: int) -> AssignmentState
- return_assignment(assignment_id: UUID, task_revision: int, scope_hash: str, idempotency_key: str) -> ReturnBatchRef

- [ ] **步骤 1：为重叠、冲突和回传锁编写 RED 测试**

~~~python
def test_two_annotators_can_read_same_sample_but_stale_write_returns_full_conflict(db):
    first = save_labels(assignment_a, "s-1", {"label_a": "x", "label_b": 1}, base_revision=0)
    conflict = save_labels(assignment_b, "s-1", {"label_a": "y", "label_b": 2}, base_revision=0)
    assert first.revision_no == 1
    assert isinstance(conflict, RevisionConflict)
    assert conflict.current_values == {"label_a": "x", "label_b": 1}

def test_return_is_idempotent_and_locks_assignment(db):
    first = return_assignment(assignment_id, 3, scope_hash, "return-key")
    second = return_assignment(assignment_id, 3, scope_hash, "return-key")
    assert first.return_batch_id == second.return_batch_id
    assert assignment.state == "returned_pending_acceptance"
    with pytest.raises(AssignmentLockedError):
        save_labels(assignment_id, "s-1", {"label_a": "z"}, base_revision=1)

def test_edit_for_return_requires_new_revision_before_unlock(db):
    edit_for_return(assignment_id, 3)
    with pytest.raises(AssignmentLockedError):
        return_assignment(assignment_id, 3, scope_hash, "second-key")
    save_labels(assignment_id, "s-1", {"label_a": "z", "label_b": 1}, base_revision=3)
    assert return_assignment(assignment_id, 4, scope_hash, "second-key").state == "pending"
~~~

- [ ] **步骤 2：运行测试并确认旧的最后写入覆盖行为失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_concurrency.py -q
~~~

预期：当前 API 会静默覆盖过期编辑、不保留完整标签集合，或者允许在未编辑的情况下再次回传。

- [ ] **步骤 3：实现指派和乐观并发**

1. 将管理员选择的样本范围解析为排序后固定的样本 ID，并存储 sample_scope_hash。允许范围重叠，且不复制源数据行。
2. 每次写入标签时，在事务中锁定当前样本行，比较 base_revision，校验写入后得到的完整标签集合，追加一条不可变修订，并递增 revision_no。
3. 返回 409 REVISION_CONFLICT，并附带当前修订、服务端完整值、差异摘要和重新读取地址。添加一个门户操作，在重试前显式确认完整集合。
4. 当指派已撤销、任务已暂停/取消、会话无效或回传锁处于激活状态时，阻止写入和回传。
5. 只要求标注员确认其固定范围；任务整体完成度根据全部样本和全部必填列计算。
6. 回传成功后，将指派设为只读并创建一个 pending 状态的回传批次。只有在至少产生一条新的成功修订后，edit_for_return 才会改变状态；新批次会取代此前尚未验收的批次。
7. 将任务批注和样本批注与标签值分开保存，并记录作者、关联修订和解决状态。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_concurrency.py tests/test_annotator_auth.py -q
Set-Location ..\annotator\backend
py -3.14 -m pytest -q
~~~

预期：重叠编辑、显式冲突解决、指派撤销和回传锁测试通过；重复请求只产生一个回传批次。

**依赖：** Task 4、Task 5 和 Task 7。

## Task 9: 回传结果列表、数据管理验收和站内通知

**目标：** 让标注员主动回传固定范围，主平台在数据管理中列出回传批次、提供预览/批注/差异，并由管理员验收或退回。

**文件：**
- 新建：ml-platform/backend/app/api/annotation_returns.py、app/services/annotation_returns.py、ml-platform/backend/tests/test_annotation_return_acceptance.py
- 修改：ml-platform/backend/app/api/datasets.py、app/api/notifications.py、app/services/notification_outbox.py、app/models/labeling.py
- 新建：ml-platform/backend/alembic/versions/20260902_22_annotation_return_batches.py
- 新建：ml-platform/frontend/src/api/annotationReturns.ts、src/components/ReturnBatchList.tsx、src/components/ReturnBatchList.test.tsx
- 修改：ml-platform/frontend/src/pages/DataManagePage.tsx、DataAnnotationPage.tsx、components/NotificationCenter.tsx

**接口：**
- create_return_batch(assignment_id: UUID, expected_task_revision: int, scope_hash: str, idempotency_key: str) -> ReturnBatch
- list_return_batches(project_id: UUID, cursor: str | None, limit: int) -> CursorPage[ReturnBatchView]
- diff_return_batch(return_batch_id: UUID, cursor: str | None, limit: int) -> CursorPage[LabelDiff]
- accept_return_batch(return_batch_id: UUID, expected_revision: int, actor: Principal) -> DatasetVersion
- reject_return_batch(return_batch_id: UUID, expected_revision: int, reason: str, actor: Principal) -> ReturnBatch

- [ ] **步骤 1：为回传、差异、验收和通知编写 RED 测试**

~~~python
def test_acceptance_creates_new_dataset_version_without_mutating_source(db):
    result = accept_return_batch(return_batch_id, expected_revision=4, actor=project_admin)
    assert result.status == "ready"
    assert result.id != source_dataset_version.id
    assert load_dataset(source_dataset_version.id).columns == load_dataset(result.id).columns

def test_return_diff_is_sample_id_aligned_and_cursor_paged(client):
    response = client.get("/api/annotation-return-batches/{}/diff?limit=1".format(batch_id))
    assert response.status_code == 200
    assert len(response.json()["items"]) == 1
    assert response.json()["items"][0]["sample_id"]
    assert "next_cursor" in response.json()

def test_rejected_return_requires_reason_and_notifies_annotator(client):
    response = client.post("/api/annotation-return-batches/{}/return".format(batch_id), json={
        "task_revision": 4, "reason": ""
    })
    assert response.status_code == 422
    reject_return_batch(batch_id, 4, "label_a needs correction", project_admin)
    assert has_in_app_notification(annotator_subject_id, "returned_for_changes")
~~~

- [ ] **步骤 2：运行测试并确认旧的保存/导出行为失败**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_return_acceptance.py -q
~~~

预期：不存在回传批次列表或差异端点、验收会修改源版本，或者退回时不通知标注员。

- [ ] **步骤 3：实现回传处理和数据管理集成**

1. 创建不可变的回传批次，携带指派 ID、固定范围哈希、源任务修订、幂等键、操作者主体，以及 pending、superseded、accepted、returned_for_changes 或 archived 状态。
2. 在同一事务内按 sample_id 重新读取源数据集版本和当前完整标签集合。在创建新数据集版本之前，校验每个必填标签列及其类型。
3. 保持源版本和历史版本不可变。验收通过的结果会创建一个包含原始列和最终标签列的新版本；绝不静默合并重叠范围，也不执行多数投票。
4. 以 409 拒绝过期的任务修订，使重复的幂等键返回同一批次，并对同一任务/范围的验收进行串行化。
5. 提供 cursor 分页的回传列表、预览和逐样本差异。添加任务级和样本级批注，这些批注不会进入回传数据集或训练数据。
6. 针对指派、回传、退回、验收、逾期和后台失败发出站内通知。避免在通知负载中暴露完整数据行或标签值。
7. 保留 DataManagePage 作为结果入口，并展示预览、标注/批注、验收和退回操作，且不重定向到标注详情页。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_annotation_return_acceptance.py tests/test_notification_outbox.py -q
Set-Location ..\frontend
npm test -- --run src/components/ReturnBatchList.test.tsx src/pages/DataManagePage.test.tsx
npm run build
~~~

预期：回传/验收/退回/差异测试通过；验收后的版本是新的不可变版本，且所有面向用户的事件都通过站内通知发出。

**依赖：** Task 4、Task 5 和 Task 8。

## Task 10: 模型候选手动注册和模型库生命周期

**目标：** 复用现有注册逻辑，让用户从完整成功候选中手动选择模型注册，且重复注册幂等、状态受控。

**文件：**
- 新建：ml-platform/backend/tests/test_model_registration_contract.py
- 修改：ml-platform/backend/app/api/model_registry.py、app/services/model_registry.py、app/api/model_library.py、app/models/model_registry.py、app/models/model_library.py
- 修改：ml-platform/frontend/src/api/modelRegistry.ts、src/pages/AutoMLTaskPage.tsx、src/pages/ModelLibraryPage.tsx
- 新建：ml-platform/backend/alembic/versions/20260902_23_model_contract_metadata.py

**接口：**
- register_automl_candidate(task_id: UUID, candidate_id: UUID, model_name: str, actor: Principal, idempotency_key: str) -> ModelVersion
- list_registerable_candidates(task_id: UUID) -> CursorPage[CandidateSummary]
- validate_model_contract(model_version_id: UUID) -> ContractValidationReport
- transition_model_version(model_version_id: UUID, action: Literal["approve","disable","revoke","archive"], actor: Principal) -> ModelVersion

- [ ] **步骤 1：为手动注册和 worker 无副作用编写 RED 测试**

~~~python
def test_only_complete_candidate_can_be_registered(client):
    response = client.post("/api/automl-tasks/{}/register".format(task_id), json={
        "candidate_id": str(incomplete_candidate.id), "model_name": "candidate-a"
    })
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "CANDIDATE_NOT_REGISTERABLE"

def test_registration_is_idempotent_for_same_candidate_and_key(client):
    payload = {"candidate_id": str(complete_candidate.id), "model_name": "candidate-a"}
    first = client.post("/api/automl-tasks/{}/register".format(task_id), json=payload,
        headers={"Idempotency-Key": "register-1"})
    second = client.post("/api/automl-tasks/{}/register".format(task_id), json=payload,
        headers={"Idempotency-Key": "register-1"})
    assert first.json()["model_version_id"] == second.json()["model_version_id"]

def test_registered_model_preserves_multilabel_contract(client):
    version = register_automl_candidate(task_id, complete_candidate.id, "candidate-a", admin, "key")
    assert version.output_schema["target_columns"] == ["label_a", "label_b"]
    assert version.conversion_metadata["input_contract_hash"]
~~~

- [ ] **步骤 2：运行测试并确认当前仍可能发生自动注册**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_model_registration_contract.py tests/test_automl_result_registration.py -q
~~~

预期：不完整的候选可以被注册、重复请求会产生重复记录，或者注册路径丢失目标/合同元数据。

- [ ] **步骤 3：实现候选注册和生命周期**

1. 让现有注册端点接受候选来源 ID 和任务 ID，并校验项目归属、候选状态、制品哈希、输入/输出合同和模型格式。
2. 使用单个事务，以及以项目、任务、候选和幂等键为键的幂等记录。重复调用返回已有的 RegisteredModel/ModelVersion。
3. 持久化归一化后的任务类型、有序目标列、数据版本、预处理、映射、指标、逐目标指标、特征重要性、聚类/标注引用和制品校验和。
4. worker 代码中不得写入注册表。只有在所有必需的制品和报告都提交之后，候选才可显示为可注册。
5. 保留模型状态转换 pending_review、enabled、disabled、revoked 和 archived；只有 enabled 状态的模型可用于新的标注或导出。
6. 在 AutoML 结果表中增加行级注册操作，并明确展示加载中、冲突和成功状态。模型库展示合同摘要和特征重要性摘要。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_model_registration_contract.py tests/test_automl_result_registration.py tests/test_api_model_registry.py -q
Set-Location ..\frontend
npm test -- --run src/pages/AutoMLTaskPage.test.tsx src/pages/ModelLibraryPage.test.tsx
npm run build
~~~

预期：必须手动选择、注册具备幂等性、模型状态受到强制约束，且全部四种任务类型在模型库中仍然可见。

**依赖：** Task 2、Task 3、Task 4 和 Task 5。

## Task 11: 模型导出包和离线 predict/annotate

**目标：** 生成包含模型、合同、预处理、映射、聚类/规则工件、依赖、SBOM、签名和校验和的可复现导出包，并在推理前后执行整批合同校验。

**文件：**
- 新建：ml-platform/backend/app/services/model_export.py、app/services/offline_inference.py、app/schemas/model_export.py、ml-platform/backend/tests/test_model_export_contract.py、test_offline_inference_contract.py
- 修改：ml-platform/backend/app/api/model_registry.py、app/api/model_library.py、app/tasks/model_export_tasks.py、app/models/model_registry.py
- 新建：ml-platform/backend/alembic/versions/20260902_24_model_exports.py
- 修改：ml-platform/frontend/src/api/modelExports.ts、src/pages/ModelLibraryPage.tsx
- 新建：ml-platform/frontend/e2e/model-export.spec.ts

**接口：**
- create_model_export(model_version_id: UUID, annotation_task_revision: UUID | None, include_runtime: bool, idempotency_key: str) -> ExportOperation
- build_export_manifest(model_version: ModelVersion, files: Sequence[Path]) -> Manifest
- validate_export_package(path: Path) -> ExportValidationReport
- run_offline_predict(package: Path, input_path: Path, output_path: Path) -> PredictionResult
- run_offline_annotate(package: Path, input_path: Path, output_path: Path) -> AnnotationResult

- [ ] **步骤 1：为导出包内容、签名和无效输入编写 RED 测试**

~~~python
def test_export_contains_contracts_checksums_sbom_and_signature(tmp_path, registered_version):
    export = create_model_export(registered_version.id, None, include_runtime=True, idempotency_key="export-1")
    validate_export_package(export.path)
    names = set(zipfile.ZipFile(export.path).namelist())
    assert {"manifest.json", "checksums.json", "security/sbom.spdx.json",
            "security/manifest.sig", "runtime/inference.py"} <= names
    assert "data/" not in "\n".join(names)

def test_annotation_export_includes_strategy_only_when_task_revision_is_bound(registered_version):
    export = create_model_export(registered_version.id, annotation_revision.id, False, "export-2")
    names = set(zipfile.ZipFile(export.path).namelist())
    assert "annotation/strategy.json" in names
    assert "annotation/cluster_method.json" in names

def test_offline_predict_rejects_missing_column_without_partial_output(package, tmp_path):
    with pytest.raises(InputContractError) as error:
        run_offline_predict(package, tmp_path / "missing.csv", tmp_path / "out.csv")
    assert error.value.code == "INPUT_CONTRACT_MISMATCH"
    assert not (tmp_path / "out.csv").exists()
~~~

- [ ] **步骤 2：运行测试并确认尚不存在完整的导出合同**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_model_export_contract.py tests/test_offline_inference_contract.py -q
~~~

预期：旧的下载只包含模型文件，或者允许在输入列缺失/错误的情况下进行推理。

- [ ] **步骤 3：实现确定性导出和离线运行时**

1. 构建临时导出目录，包含模型文件、预处理、映射、合同、runtime/inference.py、可选的 Dockerfile、锁定的依赖清单（requirements）、README 以及可选的标注制品。
2. 创建以下 manifest 字段：归一化任务类型、目标列、数据/模型/候选 ID、输入/输出合同哈希、预处理和库版本、Python/运行时、CPU/OS 兼容性、全部随机种子、确定性设置、线程设置、制品 SHA-256、策略/规则哈希以及导出工具版本。
3. 为每个文件生成校验和，为直接/传递依赖生成 SPDX SBOM，并对 manifest 与校验和生成分离式签名。若签名不可用，则失败封闭（fail closed），而不是继续发布。
4. 排除真实数据、样本行、标签、批注、用户、凭据和私钥。只为已完成、已签名且通过校验和验证的导出提供下载。
5. 实现用于模型输出的 predict 和用于已绑定标注修订的 annotate。解析 CSV/Excel/Parquet/JSON/XML；JSON/XML 需要匹配的 parse_contract。
6. 校验必需列、顺序语义、dtype、缺失策略、映射、取值范围、sample_id 唯一性/顺序以及输出值是否有限。出现任何错误时，只写入经过脱敏的 validation-report.json，并删除部分输出。
7. 添加一次性下载授权和审计日志；不得在 ZIP 或 URL 中暴露服务凭据。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_model_export_contract.py tests/test_offline_inference_contract.py -q
Set-Location ..\frontend
npm test -- --run src/pages/ModelLibraryPage.test.tsx
npm run build
Set-Location ..\..
Set-Location ml-platform/frontend
npm run test:e2e -- e2e/model-export.spec.ts
Set-Location ..\..
~~~

预期：导出结构、签名、校验和、SBOM、标注内容包含规则以及全有或全无的输入/输出校验均通过。

**依赖：** Task 2、Task 3、Task 6 和 Task 10。

## Task 12: 主平台和标注员门户前端

**目标：** 完成任务列表中心、预览、指派、回传结果、模型注册/导出和独立标注员工作区，保证桌面和窄屏布局可用。

**文件：**
- 修改：ml-platform/frontend/src/App.tsx、src/pages/AutoMLPage.tsx、AutoMLTaskPage.tsx、DataAnnotationPage.tsx、AnnotationPage.tsx、DataManagePage.tsx、ModelLibraryPage.tsx、src/api/datasets.ts、auth.ts、modelRegistry.ts、i18n/index.tsx
- 新建：ml-platform/frontend/src/api/annotationTasks.ts、annotationReturns.ts、annotatorAssignments.ts、automl.ts、modelExports.ts
- 新建：ml-platform/frontend/src/components/PreviewDrawer.tsx、AssignmentDialog.tsx、ReturnBatchList.tsx、LabelSchemaEditor.tsx 及对应测试
- 新建：ml-platform/annotator/frontend/package.json、vite.config.ts、index.html、src/main.tsx、src/App.tsx、src/api/client.ts、auth.ts、tasks.ts、comments.ts、src/pages/LoginPage.tsx、RegisterPage.tsx、TaskQueuePage.tsx、TaskWorkspacePage.tsx 及对应测试
- 修改：ml-platform/frontend/e2e/core-navigation.spec.ts；新建：ml-platform/frontend/e2e/generic-annotation-portal.spec.ts、automl-multioutput.spec.ts

**接口：**
- 主平台客户端函数对应 GET/POST /api/annotation-tasks、preview、publish、execute、assignments、回传批次和模型导出。
- 门户客户端函数对应 POST /portal/auth/register/login/logout、GET /portal/tasks、GET samples、PUT labels、POST bulk-labels、confirm、edit-for-return、return 和 comments。
- AssignmentDialog 发出 {annotator_ids: string[], sample_scope: SampleScope, due_at?: string}，且从不接受由客户端持有的项目 ID。

- [ ] **步骤 1：编写 RED 组件测试和浏览器测试**

~~~typescript
it("keeps the task list context after automatic execution and exposes preview and assignment", async () => {
  render(<DataAnnotationPage />);
  expect(await screen.findByRole("button", { name: "预览" })).toBeVisible();
  expect(screen.getByRole("button", { name: "指派标注员" })).toBeVisible();
  expect(window.location.pathname).toBe("/data-annotation");
});

test("portal conflict dialog requires explicit complete-set confirmation", async () => {
  render(<TaskWorkspacePage />);
  await screen.findByText("版本冲突");
  expect(screen.getByRole("button", { name: "确认并覆盖完整标签" })).toBeDisabled();
});
~~~

Playwright 必须覆盖管理员多选指派、标注员注册与审批通过后的登录、未授权项目拒绝访问、自动保存、冲突确认、回传锁、显式编辑和成功回传。

- [ ] **步骤 2：运行聚焦测试并确认当前 UI 缺少这些流程**

运行：

~~~text
Set-Location ml-platform/frontend
npm test -- --run src/pages/DataAnnotationPage.test.tsx src/pages/AutoMLTaskPage.test.tsx
Set-Location ..\annotator\frontend
npm test -- --run
~~~

预期：当前页面会跳转到详情视图、不提供预览/指派，或者没有独立的门户入口。

- [ ] **步骤 3：实现主平台和门户交互**

1. 保持 DataAnnotationPage 作为以任务列表为中心的操作中心。手动和自动任务完成后，在原位打开预览抽屉和指派对话框；两种流程都不会自动推入详情路由。
2. 自动标注预览展示模型输出、所选策略、簇分布、规则命中次数、逐列最终值和来源链。手动标注预览展示样本范围、可见列和标签 schema。
3. 添加多选标注员搜索、固定范围摘要、截止时间、重叠警告、指派状态和审计结果。当服务端报告 task_revision 已过期时，禁用提交。
4. 在 DataManagePage 中渲染回传批次列表，提供预览、批注、差异、验收和退回操作。通知中心仅限站内通知。
5. 为门户构建独立的 Vite 入口。其路由只包含登录、注册、任务队列和工作区；不导入主平台的 AppLayout、模型页面或项目选择器。
6. 为 int、float、string、枚举、范围和自由文本标签使用带类型的控件。批量标注会预览受影响的样本数，并要求显式确认后才能覆盖合法值。
7. 处理 409 修订冲突时，展示服务端的完整标签集合，并要求显式确认后才使用新的基础修订重新提交。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/frontend
npm test -- --run src/pages/DataAnnotationPage.test.tsx src/pages/AutoMLTaskPage.test.tsx src/pages/ModelLibraryPage.test.tsx
npm run build
Set-Location ..\annotator\frontend
npm test -- --run
npm run build
Set-Location ..\..
Set-Location ml-platform/frontend
npm run test:e2e -- e2e/generic-annotation-portal.spec.ts
~~~

预期：不发生自动重定向，预览/指派/回传操作可见，且独立门户无需加载主平台认证或导航即可正常工作。

**依赖：** Task 5、Task 7、Task 8、Task 9、Task 10 和 Task 11。

## Task 13: 异步 worker、幂等、恢复、清理和安全门禁

**目标：** 让导入、预览、训练、聚类、回传和导出在重复请求、worker 重启和基础设施短暂故障下保持可恢复且失败封闭。

**文件：**
- 新建：ml-platform/backend/tests/test_async_operation_contract.py、test_security_contract.py、tools/cleanup_acceptance.py
- 修改：ml-platform/backend/app/tasks/celery_app.py、dispatcher.py、recovery.py、training_recovery.py、notification_tasks.py、app/services/artifact_service.py、config.py、main.py
- 修改：ml-platform/annotator/backend/app/config.py、app/main.py、services/session.py
- 修改：docker-compose.yml、docker-compose.acceptance.yml、backend/Dockerfile、backend/Dockerfile.worker、annotator/backend/Dockerfile
- 修改：ml-platform/backend/tests/week_manifest.py

**接口：**
- claim_operation(db: Session, operation_id: UUID, worker_id: str, lease_seconds: int) -> bool
- heartbeat_operation(db: Session, operation_id: UUID, worker_id: str) -> None
- complete_operation(db: Session, operation_id: UUID, result_artifact_id: UUID, checksum: str) -> None
- cleanup_orphan_artifacts(storage: ArtifactStorage, older_than: timedelta) -> CleanupReport
- write_cleanup_report(storage: ArtifactStorage, output: Path, older_than: timedelta, source_commit: str) -> Path
- enforce_request_security(request: Request, policy: SecurityPolicy) -> None

- [ ] **步骤 1：为租约恢复、重复键、清理和 Web 安全编写 RED 测试**

~~~python
def test_expired_lease_can_be_reclaimed_once(db):
    assert claim_operation(db, operation_id, "worker-a", 30) is True
    assert claim_operation(db, operation_id, "worker-b", 30) is False
    expire_lease(db, operation_id)
    assert claim_operation(db, operation_id, "worker-b", 30) is True

def test_failed_operation_does_not_publish_partial_artifact(db):
    fail_operation(db, operation_id, "MODEL_EXPORT_FAILED")
    assert published_artifact(db, operation_id) is None
    assert operation_error_code(db, operation_id) == "MODEL_EXPORT_FAILED"

def test_cors_csrf_and_rate_limits_are_fail_closed(client):
    assert client.options("/portal/auth/login", headers={"Origin": "https://unknown.example"}).status_code == 403
    assert client.post("/portal/auth/login", headers={"Origin": allowed_origin}).status_code in (401, 403)
    for _ in range(6):
        client.post("/portal/auth/login", data={"username": "a", "password": "bad"})
    assert client.post("/portal/auth/login", data={"username": "a", "password": "bad"}).status_code == 429
~~~

- [ ] **步骤 2：运行测试并确认当前 worker/安全方面的缺口**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_async_operation_contract.py tests/test_security_contract.py -q
~~~

预期：重复请求会让多个 worker 入队、过期租约无法恢复、部分制品仍然可见，或者 CORS/CSRF/限流策略过于宽松。

- [ ] **步骤 3：实现可靠性和安全控制**

1. 为每个长时间运行的操作持久化操作 ID、资源键、幂等键、状态、阶段、进度、尝试次数、lease_owner、lease_expires_at、心跳和经过脱敏的错误详情。
2. 通过事务和唯一资源键认领操作。对一次瞬时基础设施错误使用指数退避重试；之后的失败转入 failed 状态，且部分制品保持未发布。
3. 只有在数据库事务、校验和、审计和结果验证都成功后，才将制品标记为已提交。按 TTL 清理被遗弃的临时前缀，并保留清理审计记录。
4. 添加恢复任务，回收过期租约并从已提交的阶段继续执行。重复请求返回原始操作及其结果。
5. 为两个 origin 配置精确的 CORS 允许列表，为会改变状态的 Cookie 请求配置 CSRF 校验，配置安全 Cookie、服务 JWT/mTLS 校验，以及上文规定的登录/注册/重置/批量标签限流。
6. 强制执行上传文件的魔数（magic-byte）检查、路径穿越拒绝、解压限制、XML 加固和错误详情脱敏。添加依赖锁定和运行时镜像冒烟（smoke）检查。
7. 每新增一个测试模块，都在同一次变更中更新测试周清单（week manifest），然后在运行全量套件之前先运行清单合同测试。
8. 序列化清理验收报告，至少包含 `status`、`scanned`、`removed`、`retained_committed`、`errors`、`ttl_seconds` 和 `source_commit`；只有在孤儿制品扫描和审计记录完成后才写入该报告。报告缺失或失败会阻塞 REL-01。
9. 在同一个后端 Compose 环境中，以 `python -m tools.cleanup_acceptance --older-than-seconds 3600 --output /evidence/cleanup.json --source-commit "$ACCEPTANCE_SOURCE_COMMIT"` 的形式提供清理验收测试工具（harness）。运行器将宿主机的 `.../recovery` 目录挂载到 `/evidence`，因此会在宿主机上生成制品 `recovery/cleanup.json`。它必须调用 `cleanup_orphan_artifacts`，以原子方式写入报告，并且绝不能把 `docker compose down` 当作已完成清理的证明。

- [ ] **步骤 4：运行 GREEN 验证**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_async_operation_contract.py tests/test_security_contract.py tests/test_suite_manifest.py -q
py -3.14 -m py_compile app/tasks/celery_app.py app/tasks/recovery.py app/services/artifact_service.py
docker compose -f ..\..\docker-compose.yml config
git diff --check
~~~

预期：租约/重试/清理/安全测试通过，每个测试模块都恰好归属于一个周，Compose 中不存在携带凭据的通配符 CORS，且未发布的制品仍不可访问。

**依赖：** Task 2、Task 5、Task 7、Task 8、Task 9、Task 10 和 Task 11。

## Task 14: 全量验收、文档同步和发布门禁

**目标：** 用可追溯证据验证方案覆盖，更新项目计划和用户文档，并在同一 SHA 上完成后端、前端、迁移、浏览器、导出和恢复验收。

**文件：**
- 修改：ml-platform/docs/api_reference.md、ml-platform/docs/user_guide.md、ml-platform/docs/technical-proposals/2026-09-01-general-automl-annotation-platform.md（仅在评审产生新决策时）、DEVELOPMENT_PLAN.md
- 新建：ml-platform/docs/acceptance/2026-09-02-general-platform-acceptance-matrix.md、ml-platform/docs/acceptance/2026-09-02-export-runtime-checklist.md
- 修改：.github/workflows/ci.yml、ml-platform/backend/tests/week_manifest.py
- 新建：ml-platform/backend/tests/test_acceptance_manifest.py、ml-platform/backend/tools/generic_acceptance_evidence.py、ml-platform/frontend/e2e/generic-platform-acceptance.spec.ts

**接口：**
- 验收矩阵将 DAT-01..03、LAB-01..03、CLU-01..02、CON-01..02、RET-01、AUTH-01..02、API-01、AUTO-01..02、EXP-01、INF-01 和 REL-01 映射到确切的测试命令和证据文件。
- write_contract_receipt(evidence_dir: Path, evidence_id: str, status: str, command: list[str], evidence_paths: list[str], commit_sha: str) -> Path 为矩阵的每一行写入一份经过脱敏、绑定 SHA 的 JSON 收据。
- 发布门禁读取当前 Git SHA、必需作业的状态、制品哈希、迁移 head 和浏览器收据；旧 SHA 或被跳过的证据都不能满足该门禁。

- [ ] **步骤 1：编写验收矩阵和会失败的门禁检查**

~~~python
def test_acceptance_manifest_rejects_skipped_required_evidence(manifest):
    manifest["evidence"]["EXP-01"]["status"] = "skipped"
    with pytest.raises(AcceptanceGateError) as error:
        validate_acceptance_manifest(manifest)
    assert error.value.code == "REQUIRED_EVIDENCE_NOT_PASSED"

def test_acceptance_manifest_binds_all_evidence_to_current_sha(manifest, current_sha):
    manifest["commit_sha"] = "old-sha"
    with pytest.raises(AcceptanceGateError):
        validate_acceptance_manifest(manifest, current_sha=current_sha)
~~~

- [ ] **步骤 2：运行门禁测试并确认矩阵尚不完整**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_acceptance_manifest.py -q
~~~

预期：矩阵或门禁不存在，或者被跳过/旧 SHA 的证据被接受。

- [ ] **步骤 3：实现文档和发布证据**

1. 编写文档，说明通用导入格式、四种 AutoML 类型、CV/搜索选项、标签列、三种策略、聚类加权、门户 URL/端口配置、指派、冲突处理、回传锁、数据管理验收、模型注册和导出内容。
2. 编写文档，说明全部公开和内部 API 合同、错误码、cursor 分页、幂等键、修订请求头、角色矩阵和安全要求。保持历史记录不变。
3. 添加验收矩阵，为后端测试、前端 Vitest/构建、Playwright、Alembic 全新/旧版升级、导出校验、离线无效输入测试、安全检查和恢复演练列出确切命令。
4. 生成最终证据 manifest，包含当前 SHA、环境、迁移 head、测试输出、浏览器收据、导出哈希、SBOM/签名校验和恢复结果。failed/cancelled/skipped 状态的证据如实按原状态存储。
5. 以追加方式更新 DEVELOPMENT_PLAN.md，写入本计划路径、依赖、当前状态和已知风险。在任务的实现和必需证据存在之前，不得将任何任务标记为完成。
6. 将 `tools/generic_acceptance_evidence.py` 实现为唯一的收据写入器。它在 `temp_test/generic-platform-acceptance/` 下为每个矩阵 ID 生成 `receipts/<ID>.json`，记录确切命令、测试源码哈希、生成制品的路径/哈希、状态和当前 SHA，并在构建最终 manifest 之前拒绝密钥或运行器绝对路径。
7. 对于 REL-01，保持各恢复证据来源相互独立：受版本控制的 `run_week11_acceptance.sh` 生成备份/恢复和升级收据，而 Task 13 的清理测试工具将 `CleanupReport` 序列化到 `temp_test/generic-platform-acceptance/recovery/cleanup.json`。当该清理报告缺失、过期、含有密钥或未绑定当前 SHA 时，收据写入器必须失败封闭；`docker compose down` 只是环境拆除（teardown），不是清理证据。

- [ ] **步骤 4：运行 GREEN 验证并作出发布决策**

运行：

~~~text
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_acceptance_manifest.py tests/test_suite_manifest.py -q
py -3.14 run_suite.py
py -3.14 -m alembic upgrade head
py -3.14 -m pytest tests/test_database_migrations.py tests/test_model_export_contract.py tests/test_offline_inference_contract.py tests/test_security_contract.py tests/test_async_operation_contract.py -q
Set-Location ..\frontend
npm test -- --run
npm run build
npm run test:e2e -- e2e/generic-platform-acceptance.spec.ts
Set-Location ..\..
# Convert the PowerShell repository path to an absolute WSL path before using
# Docker bind mounts. The versioned orchestrator invokes backend-container
# backup/upgrade executors and receives its Compose environment in WSL/CI.
$env:COMPOSE_FILE = "docker-compose.yml:docker-compose.acceptance.yml"
$env:COMPOSE_PROJECT_NAME = "generic-platform-acceptance"
$env:ACCEPTANCE_SOURCE_COMMIT = (git rev-parse HEAD).Trim()
$repoWsl = (wsl.exe -e wslpath -a (Get-Location).Path).Trim()
$env:ML_PLATFORM_EVIDENCE_DIR = "$repoWsl/temp_test/generic-platform-acceptance/recovery"
wsl.exe -e sh -lc "set -eu; cd '$repoWsl'; docker compose --project-name $env:COMPOSE_PROJECT_NAME config -q; bash ml-platform/backend/tools/acceptance/run_week11_acceptance.sh"
Set-Location ml-platform/backend
py -3.14 -m pytest tests/test_week11_12_tools.py -q
Set-Location ..\..
git diff --check
~~~

预期：全量套件、构建、迁移、浏览器、导出和恢复证据全部绑定到同一个当前 SHA。任何必需项出现失败、取消、跳过或制品缺失，都会使发布状态保持为 in_progress。

**依赖：** Task 1 至 Task 13。

## 依赖与交付顺序

1. Task 1 建立通用边界和迁移清单。
2. Task 2 冻结数据版本和输入合同。
3. Task 3 和 Task 4 可在 Task 2 之后并行推进；自动标注同时依赖这两者。
4. Task 5 在数据合同和标签合同之上构建任务状态和预览。
5. Task 6 在模型合同和标签合同稳定后构建自动标注策略。
6. Task 7 建立独立的标注员服务；Task 8 增加指派和并发控制。
7. Task 9 在回传语义稳定后增加数据管理验收。
8. Task 10 保持手动模型注册与现有注册路径兼容。
9. Task 11 依赖已注册的模型和自动标注制品。
10. Task 12 在 API 合同稳定后集成主平台和门户 UI。
11. Task 13 加固每条长时间运行的路径和每个安全边界。
12. Task 14 是最终的文档、证据和发布门禁。

## 需求覆盖

| 需求 | 对应任务 |
|---|---|
| 全项目通用化 | 1 |
| CSV/Excel/Parquet/JSON/XML 导入 | 2 |
| 多标签分类和回归 | 3 |
| int/float/string 多列标签 | 4 |
| 手动/自动标注任务和预览 | 5、12 |
| cluster/rule/cluster_rule | 6 |
| 特征重要性加权 KMeans | 3、6 |
| 独立标注员注册登录和端口 8443 | 7、12 |
| 多选指派、重叠编辑和冲突确认 | 8、12 |
| 标注员主动回传、回传锁和数据管理验收 | 8、9、12 |
| 模型手动注册 | 10 |
| 模型导出、聚类/规则工件 | 11 |
| predict/annotate 输入输出一致性 | 11 |
| 异步恢复、清理、限流和安全 | 13 |
| 文档、CI、浏览器和最终发布门禁 | 14 |

## 已知风险与控制措施

- 旧行业数据结构可能缺少可恢复的原始列：先保存原始 artifact，迁移只写入可验证的新版本，无法映射时进入 needs_review。
- 多输出算法能力不一致：算法目录在任务创建时做 capability 过滤，候选失败只影响自身，不生成不可注册结果。
- 大数据聚类内存不足：启动前估算资源，Silhouette 使用受限确定性样本，最终赋簇覆盖全量；超出配额直接阻断。
- 重叠标注冲突频繁：所有写入使用完整标签集合和 revision，冲突必须显式确认，不做静默覆盖。
- 独立门户部署配置错误：通过 origin/port 环境变量、Compose 合同和 Playwright 跨 origin 验收发现问题。
- 导出依赖或签名不可用：导出失败封闭，缺少签名、SBOM、校验和或锁定依赖时不开放下载。
- 测试模块新增后漏登记周次：每次新增 test_*.py 同步更新 week_manifest.py，并先运行 test_suite_manifest。

## 计划完成检查清单

- [ ] Task 1 至 Task 14 均具备实现 diff、聚焦的 RED/GREEN 证据和依赖评审。
- [ ] 所有新测试模块在周清单中都恰好有一个所属周。
- [ ] 主平台和标注员服务使用相互独立的 origin、会话和凭据。
- [ ] 所有任务、标签、指派、回传、模型和导出的状态转换都经过审计并受修订号守卫。
- [ ] 当前 SHA 的必需作业全部通过，没有任何必需证据被跳过，且迁移/导出/恢复证据齐备。
- [ ] DEVELOPMENT_PLAN.md 包含仅追加的计划记录和未解决风险，且未改写历史条目。

## 2026-09-09 进度检查点

- 当前 SHA：`e94862af844ea95a31203423c24a8ececd7553d6`；Task 1–4 仅在其已记录的聚焦范围内保持 passed，Task 5–14 仍为 `in_progress`。
- 本检查点已验证：此前记录的聚焦后端证据、`alembic check`、在全新 SQLite 上执行 `alembic upgrade head` 至 `20260909_40`、生产前端构建，以及 `git diff --check`（退出码 0；仅有 Windows 换行符警告）。
- 未通过：后端完整活动套件退出码为 1（旧版数据库/通知失败，外加一次 300 秒的安全门禁超时）；前端完整 Vitest 退出码为 1，原因是周台账遗漏了五个已发现的测试文件；Docker 不可用，且不存在当前 SHA 的 Playwright、broker、导出/离线、恢复或远程 CI 收据。
- 后续必需顺序：修复 `weekTestFiles`，重新运行周台账/完整 Vitest，对后端全量套件失败进行分类并通过聚焦回归测试修复，然后恢复 Task 5 的 broker/恢复/结果分页/UI 工作。本检查点不提升任何任务或发布的状态。

## 2026-09-09 Task 5 执行链路检查点

- 工作树已出现执行结果模型/迁移、幂等执行请求服务及执行 worker/派发测试的进行中改动；代理尚未完成实现和 GREEN 回归，因此 Task 5、`API-01`、`CLU-02`、`REL-01` 均保持 `in_progress`，不生成验收收据。
- 既有本地证据仍限定在脏工作树：Task 5 回归 **52 passed、3 warnings**；前端页面 **39/39**；台账 **7/7**；完整 Vitest **57 文件/276 passed/19 skipped**；Week 17 **21/21**；worker 导入 **19/19**；生产构建和 `git diff --check` 通过。
- 依赖复核：项目 `.venv` 可导入 `catboost 1.2.10`，但 `onnx`、`onnxmltools`、`skl2onnx` 未安装。完整后端套件须补齐声明依赖后重新执行，不能把此前 CatBoost 缺失记录继续当作当前结论。
- 下一步按依赖执行：完成并审阅 Task 5 执行 worker、local/Celery 派发、结果持久化和恢复回归；再补统计分页和统一操作中心；Task 6–13 运行态证据及 Task 14 的干净 SHA、Docker/WSL、Playwright、导出/离线、恢复、远程 CI 门禁仍待后续。

## 2026-09-09 进度重新验证

- 已使用 `npm test -- --run src/weekAcceptance.test.ts` 复查周台账修复：**7 passed**。
- 已使用 `npm test -- --run` 重新运行当前前端全量套件：**57 个测试文件 passed，275 个测试 passed，19 个历史测试 skipped，退出码 0**。
- 已使用 `python -m unittest tests.test_celery_workflows -v` 重新运行 worker 导入边界测试：**19/19 OK**。
- 这些结果只取代此前的前端周台账失败记录，并验证了 worker 导入修复。后端全量套件的失败/超时，以及 Docker/broker/Playwright/导出/离线/恢复/远程 CI 方面的缺口仍未关闭；Task 5–14 和发布门禁仍为 `in_progress`。
- 测试基础设施风险仍然存在：`run_suite.py` 通过 `unittest` 派发每个模块，因此 pytest 风格的模块可能输出 `NO TESTS RAN`。在将 Week 17 汇总结果用作门禁之前，需添加感知测试框架的派发逻辑，并在 `tests/test_run_suite.py` 中添加回归测试；本轮仅记录进度，不修改运行器。

## 2026-09-09 进度整理更正

- 当前工作树的 `run_suite.py` 中已包含基于 AST、感知测试框架的派发逻辑，且 `tests/test_run_suite.py` 通过了 **6 个测试**。上文中关于固定使用 `unittest` 的表述属于历史检查点；运行器剩余的问题是：当嵌套输出中包含内层的 `Ran 0 tests` 摘要时，会误判为零测试。
- `tests/test_label_schema_api.py` 的结果为 **3 passed, 1 failed**，原因是失败的测试夹具提供了项目之外的数据集版本。应使用项目自有的版本修复该夹具；服务端的归属守卫保持不变。
- 当前状态仍为：Task 1–4 在限定范围内 `passed`，Task 5–14 为 `in_progress`。前端当前 SHA 重新验证结果为 **57 文件/275 个测试 passed，19 个历史测试 skipped**；worker 导入回归为 **19/19 OK**。后端全量套件、broker/Docker、浏览器、导出/离线、恢复和远程 CI 门禁仍未关闭。
- 这是仅涉及文档的进度更正；它不会提升任何任务的状态或发布就绪度。

## 2026-09-09 汇总重新验证

- 当前 HEAD 仍为 `e94862af844ea95a31203423c24a8ececd7553d6`；Task 1–4 仅在其已记录的本地聚焦范围内为 passed，Task 5–14 仍为 `in_progress`。
- 测试运行器的修正现已验证：基于 AST 的框架派发已生效，unittest 零测试检测使用最终摘要，且项目自有的数据集版本夹具已就位。
- 证据：`tests.test_run_suite` **7/7 OK**；`pytest tests/test_run_suite.py -q` **7 passed**；`pytest tests/test_label_schema_api.py -q` **4 passed, 1 warning**；`tests.test_celery_workflows` **19/19 OK**；`run_suite.py --week 17` **21/21 个模块 passed，0 failed**；`git diff --check` 通过。
- 本次重新验证只关闭了已识别的运行器/夹具缺陷。它并未关闭后端全量套件、broker、Docker/WSL、Playwright、导出/离线、恢复或远程 CI 方面的要求，因此不提升任何任务或发布门禁的状态。

## 2026-09-09 进度整理（当前工作树）

- 当前 SHA 为 `general-automl-annotation-20260902` 分支上的 `e94862af844ea95a31203423c24a8ececd7553d6`；与 origin 的分支差异为 `0/0`。工作树包含未提交的改动，用户本地的 `README.md` 仍不在发布范围内。
- Task 1–4 在聚焦范围内仍为 `passed`；Task 5–14 仍为 `in_progress`。
- 当前前端回归：`npm test -- --run src/pages/DataAnnotationPage.test.tsx` 报告 **39 个中 38 passed、1 failed**。处于预览就绪状态的通用任务行没有启用 Execute（执行）按钮，因为轮询结果没有从抽屉状态复制到 `genericTasks[].preview`。
- 下一个必需检查点是：修复该状态同步问题，重新运行聚焦页面套件，然后在继续 Task 5 的 broker/恢复/结果分页工作之前，重新运行周台账和前端全量套件。现有的汇总证据和 worker 证据仍是限定范围的，不会提升 Task 5 或发布门禁的状态。

## 2026-09-09 当前工作树重新验证

- 预览列表状态同步回归问题已在工作树中修复：轮询结果会用其预览、修订和推导出的任务状态更新对应的任务行。
- 最新验证：`npm test -- --run src/pages/DataAnnotationPage.test.tsx` 报告 **39/39 passed**；`npm test -- --run src/weekAcceptance.test.ts` 报告 **7/7 passed**；`npm test -- --run` 报告 **57 个测试文件 passed，276 个测试 passed，19 个历史测试 skipped**；`npm run build` 退出码为 0。
- 测试基础设施验证：`python -m unittest tests.test_run_suite -v` 报告 **7/7 OK**；`python -m pytest tests/test_run_suite.py -q` 报告 **7 passed**；`run_suite.py --week 17` 报告 **21/21 个模块 passed，0 failed**。`git diff --check` 的退出码也为 0。
- 这些命令是在 HEAD `e94862af844ea95a31203423c24a8ececd7553d6` 的脏工作树上运行的；它们不是绑定 SHA 的发布证据。此前 38/39 和 275 个测试的记录仅作为历史检查点保留。
- Task 1–4 在其文档记录的聚焦范围内仍为 passed；Task 5–14 仍为 `in_progress`。真实 broker 派发、恢复、浏览器、导出/离线、Docker/WSL、完整后端和远程 CI 门禁仍需要干净版本的证据，Task 14 才能通过。

## 2026-09-09 Task 5 刷新合同重新验证

- 任务列表序列化现在会在重新加载列表后，为任务的当前修订提供可执行的预览。绝不能把旧修订中的过期预览作为当前操作目标展示出来。
- 一个聚焦回归测试会创建过期的 revision-0 预览和已完成的 revision-1 预览，然后断言列表项只暴露 revision-1 的 ID、操作 ID、修订、状态、进度和摘要。`pytest tests/test_annotation_task_state.py tests/test_annotation_task_state_api.py tests/test_genericization_contract.py -q` 报告 **52 passed, 3 warnings**；`py_compile app/services/annotation_task_state.py app/api/annotation_task_state.py app/api/generic_tasks.py` 退出码为 0。
- 已在同一脏工作树上重新运行前端操作边界测试：DataAnnotationPage **39/39 passed**，周台账 **7/7 passed**，完整 Vitest **57 文件 / 276 passed / 19 skipped**，生产构建退出码为 0。
- 这只关闭了已发现的列表刷新序列化缺口。Task 5 仍为 `in_progress`，有待真实 broker 派发、恢复调度、统计/结果分页、完整的操作中心行为、浏览器验证和干净版本证据。Task 6–14 仍为 `in_progress`；不提升任何发布门禁的状态。

## 2026-09-09 Task 5 只读审计

- 当前基线为脏状态的 HEAD `e94862af844ea95a31203423c24a8ececd7553d6`，分支差异 `0/0`；用户本地的 `README.md` 仍被排除在所有发布范围之外。
- 现有本地覆盖包括：受守卫的状态转换/审计事件、冻结的任务快照、预览幂等与 DurableOperation/worker、按所有者限定范围的 cursor 分页、当前修订的预览序列化，以及前端列表状态同步。证据：Task 5 后端回归 **52 passed, 3 warnings**；DataAnnotationPage **39/39**；前端台账 **7/7**；完整 Vitest **57 文件 / 276 passed / 19 skipped**；Week 17 **21/21 个模块 passed**；worker 导入 **19/19 OK**。
- Task 5 尚未完成。P0 缺口包括：执行环节的 DurableOperation/worker/结果持久化/恢复、可执行的本地派发，以及真实 broker/重启证据。P1 缺口包括：cursor 分页的持久化样本/簇/规则/最终标签统计、具备完整状态操作矩阵的统一分页操作中心，以及配置修订/失效。
- 完整后端证据目前受阻：项目 `.venv` 缺少已声明的 `catboost==1.2.*`；测试收集在 `tests/test_onnx_conversion.py` 处因 `ModuleNotFoundError` 失败。在得出代码层面的结论之前，必须先修复该问题，并作为环境门禁重新运行。
- Task 1–4 在限定范围内保持 `passed`；Task 5–14 保持 `in_progress`。必需的实现顺序仍为：执行派发/恢复、结果/统计分页、统一操作中心，然后是 Task 6–13 的运行时/浏览器/导出/恢复证据，以及 Task 14 的干净 SHA 门禁。
