# 全部任务列表实施计划

> **面向智能体执行者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐个任务地实施本计划。各步骤使用复选框（`- [ ]`）语法进行跟踪。

**目标：** 使 AutoML、训练、数据标注和编排任务列表默认显示所有可访问的任务，并显示项目列和创建者列。

**架构：** 在每个列表 API 中统一可选的 `project_id` 过滤，并由后端返回项目/创建者展示字段。保留项目授权作为唯一事实来源；为 `AgentTask` 添加项目和创建者归属，因为编排模块目前无法可靠地序列化这些字段。

**技术栈：** FastAPI、SQLAlchemy、Alembic、React、TypeScript、Ant Design、Vitest、pytest。

---

### 任务 1：添加编排任务归属字段

**文件：**
- 新建：`backend/alembic/versions/20260826_13_agent_task_ownership.py`
- 修改：`backend/app/models/agent.py`
- 测试：`backend/tests/test_models_misc.py`

- [ ] **步骤 1：添加一个失败的模型测试**

断言 `AgentTask` 接受 `project_id` 和 `created_by_id`，并暴露 `project` 和 `created_by_user` 关系。

- [ ] **步骤 2：运行模型测试**

运行：`python -m pytest tests/test_models_misc.py -q`

实现前的预期结果：失败，因为这些字段尚不存在。

- [ ] **步骤 3：添加可为空的归属列和关系**

添加指向 `projects.id` 和 `users.id` 的 UUID 外键。为兼容已有行，保持这些列可为空。在 Alembic 迁移中创建索引，项目归属使用 `ondelete="CASCADE"`，创建者归属使用 `ondelete="SET NULL"`。

- [ ] **步骤 4：验证模型和迁移的语法**

运行：`python -m py_compile app/models/agent.py alembic/versions/20260826_13_agent_task_ownership.py`

预期结果：退出码为 0。

### 任务 2：统一后端任务列表合同

**文件：**
- 修改：`backend/app/api/training.py`
- 修改：`backend/app/api/spot_weld_quality.py`
- 修改：`backend/app/api/orchestration.py`
- 测试：`backend/tests/test_training.py`
- 测试：`backend/tests/test_api_spot_weld_quality.py`
- 测试：`backend/tests/test_agents.py`

- [ ] **步骤 1：添加失败的训练序列化测试**

在两个可访问的项目中创建作业，并断言 `/training/jobs` 和 `/training/automl/jobs` 在不带 `project_id` 时返回两者、在使用显式过滤条件时只返回其中一个，并且包含 `project_name`、`created_by_id` 和 `created_by_name`。

- [ ] **步骤 2：添加失败的标注列表测试**

在两个可访问的项目中创建运行记录，并断言 `/spot-weld/runs` 在无过滤条件时返回两者、按显式指定的 `project_id` 过滤、排除不可访问的项目，并包含项目和创建者展示字段。

- [ ] **步骤 3：添加失败的编排列表测试**

断言新任务会持久化已认证的创建者和所选项目。断言未过滤的列表包含所有可访问项目中的任务、显式过滤条件会缩小列表范围，并且基于工作流的旧任务会从其工作流推导出缺失的展示字段。

- [ ] **步骤 4：实现训练序列化**

以 `TrainingJob.user_id` 作为 `created_by_id` 返回，以 `TrainingJob.user.username` 作为 `created_by_name` 返回。从 `_job_to_dict` 中移除重复的 `error_details` 键。

- [ ] **步骤 5：实现可选的标注过滤**

将 `project_id` 改为可选。提供过滤条件时，调用 `require_project_access`；未提供时，仅查询 `ProjectAccessService.accessible_project_query` 返回的 ID。保留最新优先的排序以及现有的人工标注计数。

- [ ] **步骤 6：实现编排的归属与过滤**

创建新的独立任务时要求提供 `project_id`，校验 `execution.operate`，并保存 `created_by_id`。对于工作流任务，保存工作流所属项目和当前操作者。序列化时先使用直接归属，再回退到工作流。当省略 `workflow_id` 和 `project_id` 时，应用可访问项目过滤。

- [ ] **步骤 7：运行后端聚焦测试**

运行：`python -m pytest tests/test_training.py tests/test_api_spot_weld_quality.py tests/test_agents.py -q`

预期结果：所有选定的测试均通过。如果 pytest 依赖不可用，将本次运行记录为跳过（skipped），并改为运行 `py_compile`；不要将其报告为通过（passed）。

### 任务 3：更新 AutoML 和训练任务列表

**文件：**
- 修改：`frontend/src/api/training.ts`
- 修改：`frontend/src/pages/AutoMLPage.tsx`
- 修改：`frontend/src/pages/TrainingJobsPage.tsx`
- 修改：`frontend/src/i18n/index.tsx`
- 测试：`frontend/src/pages/AutoMLPage.test.tsx`
- 测试：`frontend/src/pages/TrainingJobsPage.test.tsx`
- 测试：`frontend/src/api/training.test.ts`

- [ ] **步骤 1：添加失败的前端测试**

断言初始的任务请求省略 `project_id`、项目选择器提供“全部项目”选项、选择某个项目后会添加过滤条件，并且两个表格都渲染项目名称和创建者名称。

- [ ] **步骤 2：扩展训练作业类型**

向 `TrainingJob` 添加 `project_name`、`created_by_id` 和 `created_by_name`。

- [ ] **步骤 3：将训练列表范围与创建范围分离**

页面级任务过滤条件默认保持为未定义（undefined）。加载项目后不要自动选中第一个项目。实验和创建表单仍然要求选择具体项目。在状态/进度列之前渲染项目列和创建者列。

- [ ] **步骤 4：添加 AutoML 创建者展示**

将创建者字段映射到 `ModelingTask`，渲染创建者列，并保留现有的可选项目请求行为。

- [ ] **步骤 5：运行前端聚焦测试**

运行：`npm test -- --run src/api/training.test.ts src/pages/AutoMLPage.test.tsx src/pages/TrainingJobsPage.test.tsx`

预期结果：所有选定且未被跳过的测试均通过。

### 任务 4：更新标注和编排任务列表

**文件：**
- 修改：`frontend/src/api/spotWeldQuality.ts`
- 修改：`frontend/src/pages/DataAnnotationPage.tsx`
- 修改：`frontend/src/pages/OrchestrationPage.tsx`
- 修改：`frontend/src/i18n/index.tsx`
- 测试：`frontend/src/api/spotWeldQuality.test.ts`
- 测试：`frontend/src/pages/DataAnnotationPage.test.tsx`
- 新建：`frontend/src/pages/OrchestrationPage.test.tsx`

- [ ] **步骤 1：添加失败的标注测试**

断言 `listQualityRuns()` 省略项目参数、任务页面初始显示来自多个项目的运行记录，并且选择某个项目会过滤请求，同时保留项目/创建者列。

- [ ] **步骤 2：添加失败的编排测试**

断言页面会加载项目和未过滤的任务、渲染项目列和创建者列、按项目过滤，并在创建任务时提交具体的 `project_id`。

- [ ] **步骤 3：将质量运行的项目过滤改为可选**

修改 `listQualityRuns(projectId?: string)`，使其在项目 ID 未定义时省略请求参数。更新任务页面的请求竞态防护以支持全部项目范围，并确保行操作使用 `run.project_id`。

- [ ] **步骤 4：添加编排的项目状态和列**

加载可访问的项目，添加 `All projects` 选择器，在列表请求中包含可选的 `project_id`，在创建表单中要求选择项目，并渲染项目/创建者列（优先使用名称，以 ID 作为回退）。

- [ ] **步骤 5：运行前端聚焦测试**

运行：`npm test -- --run src/api/spotWeldQuality.test.ts src/pages/DataAnnotationPage.test.tsx src/pages/OrchestrationPage.test.tsx`

预期结果：所有选定且未被跳过的测试均通过。

### 任务 5：文档与最终验证

**文件：**
- 修改：`DEVELOPMENT_PLAN.md`
- 修改：`C:/Users/17723/.codex/DEVELOPMENT_EXPERIENCE.md`

- [ ] **步骤 1：运行完整的前端聚焦测试套件**

运行：`npm test -- --run src/api/training.test.ts src/api/spotWeldQuality.test.ts src/pages/AutoMLPage.test.tsx src/pages/TrainingJobsPage.test.tsx src/pages/DataAnnotationPage.test.tsx src/pages/OrchestrationPage.test.tsx`

- [ ] **步骤 2：构建前端**

运行：`npm run build`

预期结果：TypeScript 和 Vite 构建通过；现有的分块大小（chunk-size）警告可能仍然存在。

- [ ] **步骤 3：运行后端验证**

运行：`python -m pytest tests/test_training.py tests/test_api_spot_weld_quality.py tests/test_agents.py tests/test_models_misc.py -q`

pytest 不可用时的回退方案：`python -m py_compile app/models/agent.py app/api/training.py app/api/spot_weld_quality.py app/api/orchestration.py alembic/versions/20260826_13_agent_task_ownership.py`。

- [ ] **步骤 4：检查工作树差异**

运行：`git diff --check`

预期结果：没有空白字符错误。保留工作树中所有无关的未提交改动。

- [ ] **步骤 5：记录已验证的结果**

将观察到的行为、根本原因、实现方式、确切的验证结果、被跳过的检查以及尚待进行的远程验证追加到两份开发文档中。除非用户明确要求，否则不要提交或推送。
