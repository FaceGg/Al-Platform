# 统一列表表格实施方案 (Implementation Plan)

> **面向智能体执行者：** 必需子技能（REQUIRED SUB-SKILL）：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现本计划。步骤使用复选框（`- [ ]`）语法进行跟踪。

**目标：** 让七个平台模块的主列表共用同一套紧凑表格外观、同一套表头排版合同和同一套带 Tooltip 的图标操作体系。

**架构：** 业务列定义保留在各自页面，新增专注的 `TableRowAction` 组件承载图标操作，并把表格几何样式集中到 `global.css`。仅把数据标注任务列表从自定义 article 网格迁移到 Ant Design `Table`；后端合同与任务行为不变。

**技术栈：** React 18、TypeScript、Ant Design Table/Button/Tooltip、`@ant-design/icons`、Vitest、Testing Library、Vite。

---

## 文件清单

- 新建：`ml-platform/frontend/src/components/TableRowAction.tsx`，共享的纯图标行操作组件，带 Tooltip、可访问名称、语义色调、loading 和 disabled 状态。
- 新建：`ml-platform/frontend/src/components/TableRowAction.test.tsx`，共享组件的交互与无障碍合同。
- 修改：`ml-platform/frontend/src/styles/global.css`，紧凑表格外观、共享表头/表体排版、行高、hover 状态、操作列对齐以及操作的 focus/语义颜色。
- 修改：`ml-platform/frontend/src/pages/ProjectListPage.tsx`，标准化的项目行操作和工具栏图标。
- 修改：`ml-platform/frontend/src/pages/ModelLibraryPage.tsx`，标准化的注册模型与部署行操作和表格外观。
- 修改：`ml-platform/frontend/src/pages/DataManagePage.tsx`，用共享组件替换页内自制的行操作按钮样式。
- 修改：`ml-platform/frontend/src/pages/DataAnnotationPage.tsx`，把任务 article 网格迁移到 Ant Design Table 和共享行操作。
- 修改：`ml-platform/frontend/src/pages/AutoMLPage.tsx`，标准化的任务列表外观和操作。
- 修改：`ml-platform/frontend/src/pages/TrainingJobsPage.tsx`，标准化的实验/训练任务外观和操作。
- 修改：`ml-platform/frontend/src/pages/OrchestrationPage.tsx`，标准化的任务/智能体外观和操作。
- 修改各页面的聚焦测试，锁定结构、Tooltip、图标和现有行为。
- 验证后修改 `DEVELOPMENT_PLAN.md` 与 `C:\Users\17723\.codex\DEVELOPMENT_EXPERIENCE.md`。

## Task 1: 共享行操作组件合同

**文件：**
- 新建：`ml-platform/frontend/src/components/TableRowAction.tsx`
- 新建：`ml-platform/frontend/src/components/TableRowAction.test.tsx`

- [ ] **Step 1: 编写共享组件的失败测试**

覆盖一个中性查看操作和一个危险删除操作。断言纯图标按钮具有给定的 `aria-label`、danger 类名、disabled/loading 行为，以及鼠标悬停后可见的 Tooltip。

```tsx
render(
  <AntApp>
    <TableRowAction label="删除项目 项目A" icon={<DeleteOutlined />} danger onClick={onClick} />
  </AntApp>,
);
const button = screen.getByRole("button", { name: "删除项目 项目A" });
expect(button).toHaveClass("table-row-action");
expect(button).toHaveClass("table-row-action--danger");
fireEvent.mouseEnter(button.closest("span")!);
expect(await screen.findByRole("tooltip")).toHaveTextContent("删除项目 项目A");
fireEvent.click(button);
expect(onClick).toHaveBeenCalledTimes(1);
```

- [ ] **Step 2: 运行新测试并验证 RED**

运行：

```powershell
cd E:\codex_workspace\agent_spot_welding\ml-platform\frontend
npm test -- --run src/components/TableRowAction.test.tsx
```

预期：失败，因为 `TableRowAction` 尚不存在。

- [ ] **Step 3: 实现专注的共享组件**

使用以下公开合同：

```tsx
import type { MouseEventHandler, ReactNode } from "react";
import { Button, Tooltip } from "antd";

interface TableRowActionProps {
  label: string;
  icon: ReactNode;
  onClick?: MouseEventHandler<HTMLElement>;
  danger?: boolean;
  warning?: boolean;
  disabled?: boolean;
  loading?: boolean;
}

export default function TableRowAction({
  label, icon, onClick, danger = false, warning = false, disabled = false, loading = false,
}: TableRowActionProps) {
  const className = [
    "table-row-action",
    danger ? "table-row-action--danger" : "",
    warning ? "table-row-action--warning" : "",
  ].filter(Boolean).join(" ");
  return (
    <Tooltip title={label}>
      <span className="table-row-action__tooltip-target">
        <Button
          type="text"
          size="small"
          className={className}
          danger={danger}
          icon={icon}
          aria-label={label}
          onClick={onClick}
          disabled={disabled}
          loading={loading}
        />
      </span>
    </Tooltip>
  );
}
```

- [ ] **Step 4: 运行组件测试并验证 GREEN**

预期：所有 `TableRowAction` 测试通过，且无 `act` 或无障碍警告。

## Task 2: 共享紧凑表格样式

**文件：**
- 修改：`ml-platform/frontend/src/styles/global.css`
- 测试：`ml-platform/frontend/src/components/TableRowAction.test.tsx`

- [ ] **Step 1: 添加 CSS 合同断言**

在组件测试中读取 `global.css`，断言以下共享选择器存在：`.table-surface`、`.table-surface .ant-table-thead > tr > th`、`.table-surface .ant-table-tbody > tr > td`、`.table-row-actions` 和 `.table-row-action`。

- [ ] **Step 2: 运行测试，验证其在旧的 18px 外观合同上失败**

预期：断言失败，因为当前外观圆角是 `18px` 且共享操作选择器不存在。

- [ ] **Step 3: 实现选定的方案 A 视觉令牌**

把共享合同设置为：

```css
.table-surface {
  overflow: hidden;
  border: 1px solid var(--border-default);
  border-radius: 6px;
  background: var(--bg-surface);
  box-shadow: none;
}

.table-surface .ant-table-thead > tr > th {
  min-height: 40px;
  padding: 10px 14px !important;
  color: var(--text-secondary) !important;
  background: var(--bg-elevated) !important;
  border-bottom: 1px solid var(--border-default) !important;
  font-size: 12px;
  font-weight: 600;
}

.table-surface .ant-table-tbody > tr > td {
  min-height: 46px;
  padding: 8px 14px !important;
  color: var(--text-primary) !important;
  border-bottom: 1px solid var(--border-subtle) !important;
  font-size: 13px;
}

.table-row-actions {
  display: inline-flex;
  justify-content: flex-end;
  align-items: center;
  gap: 4px;
  width: 100%;
}

.table-row-action__tooltip-target,
.table-row-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.table-row-action {
  width: 30px !important;
  min-width: 30px !important;
  height: 30px;
  padding: 0 !important;
  color: var(--text-secondary);
}

.table-row-action--danger { color: var(--status-danger) !important; }
.table-row-action--warning { color: var(--status-warning) !important; }
.table-row-action:focus-visible { outline: 2px solid var(--accent-primary); outline-offset: 2px; }
```

若现有变量名不完全一致，则改用现有变量；不要引入重复的硬编码主题色。

- [ ] **Step 4: 移除数据标注任务卡片专用的列表样式**

仅在 Task 4 迁移 JSX 之后，才删除 `.data-annotation__tasks`、`.data-annotation__task`、表头行、网格轨道和任务卡片的响应式选择器。保留 setup 与 workspace 样式。

- [ ] **Step 5: 运行共享测试**

预期：组件测试与 CSS 合同测试全部通过。

## Task 3: 项目、模型与数据列表

**文件：**
- 修改：`ml-platform/frontend/src/pages/ProjectListPage.tsx`
- 修改：`ml-platform/frontend/src/pages/ModelLibraryPage.tsx`
- 修改：`ml-platform/frontend/src/pages/DataManagePage.tsx`
- 修改：对应的页面测试。

- [ ] **Step 1: 为统一的删除控件添加失败测试**

在每个页面中按本地化的可访问名称定位行删除控件，并断言：

```tsx
expect(deleteButton).toHaveClass("table-row-action--danger");
expect(deleteButton).toHaveAttribute("aria-label", expect.stringMatching(/^删除/));
expect(deleteButton).not.toHaveTextContent("删除");
fireEvent.mouseEnter(deleteButton.closest("span")!);
expect(await screen.findByRole("tooltip")).toHaveTextContent(/删除/);
```

同时断言每个主列表位于 `.table-surface` 内。

- [ ] **Step 2: 对照当前混杂实现验证 RED**

预期失败：

- 项目列表使用红色文本链接。
- 模型库使用红色图标加文本按钮。
- 数据管理使用页面本地的图标按钮而非共享组件。

- [ ] **Step 3: 迁移 ProjectListPage 操作**

导入 `EyeOutlined`、`DeleteOutlined` 和 `TableRowAction`。把 `进入` 和 `删除` 链接替换为：

```tsx
<div className="table-row-actions">
  <TableRowAction label={`进入项目 ${record.name}`} icon={<EyeOutlined />} onClick={() => navigate(`/projects/${record.id}`)} />
  <TableRowAction label={`删除项目 ${record.name}`} icon={<DeleteOutlined />} danger onClick={() => deleteProject(record.id, record.name)} />
</div>
```

给批量删除工具栏按钮加上 `DeleteOutlined`，同时保留其文本和已选数量。

- [ ] **Step 4: 迁移 ModelLibraryPage 主列表操作**

把注册模型和部署的删除文本按钮替换为 `TableRowAction`。将这些操作列中其他常见的行命令转换为带精确本地化标签的图标操作。对必须显式文本的工作流命令（如分阶段上线审批），当图标含义不明确时，保持在本次行操作转换之外。

- [ ] **Step 5: 迁移 DataManagePage 操作**

把本地删除按钮替换为 `TableRowAction`；同时用共享操作组件转换预览、下载/导出和标注入口等行命令，沿用其现有图标和处理器。仅当 `.dataset-table-actions` 仍为 nowrap 行为所必需时保留它；否则替换为 `.table-row-actions`。

- [ ] **Step 6: 运行聚焦测试**

运行 ProjectList、ModelLibrary 和 DataManage 的页面测试文件。预期：所有既有行为和新的 Tooltip 断言全部通过。

## Task 4: 数据标注表格迁移

**文件：**
- 修改：`ml-platform/frontend/src/pages/DataAnnotationPage.tsx`
- 修改：`ml-platform/frontend/src/pages/DataAnnotationPage.test.tsx`
- 修改：`ml-platform/frontend/src/styles/global.css`

- [ ] **Step 1: 编写失败的结构测试**

把针对 `region[name="数据标注任务列表"]` 自定义 article 的期望替换为 Ant 表格期望。断言任务列表包含任务、项目、创建者、模式/状态、进度和操作等列头。断言删除控件是带 Tooltip 的危险垃圾桶图标，查看控件是带 Tooltip 的中性图标。

- [ ] **Step 2: 对照自定义 article 网格验证 RED**

预期：任务列表区域不存在 Ant Design 表格。

- [ ] **Step 3: 定义 `Table<QualityRun>` 列**

使用 memo 化的列或稳定的本地数组，并采用以下渲染器：

```tsx
const taskColumns = [
  {
    title: copy.task,
    key: "task",
    render: (_: unknown, run: QualityRun) => (
      <div className="table-primary-cell">
        <strong>{run.id.slice(0, 8)}</strong>
        <span>{runModeText(run, copy)}</span>
      </div>
    ),
  },
  { title: copy.project, key: "project", render: (_: unknown, run: QualityRun) => run.project_name || run.project_id || "-" },
  { title: copy.creator, key: "creator", render: (_: unknown, run: QualityRun) => run.created_by_name || run.created_by_id || "-" },
  { title: copy.modeStatus, key: "status", render: (_: unknown, run: QualityRun) => <Tag color={taskStatusColor(run.status)}>{runStatusText(run, lang)}</Tag> },
  { title: copy.progress, key: "progress", render: (_: unknown, run: QualityRun) => annotationProgressText(run) },
  {
    title: copy.actions,
    key: "actions",
    align: "right" as const,
    render: (_: unknown, run: QualityRun) => (
      <div className="table-row-actions">
        <TableRowAction label={`${run.label_mode === "manual" ? copy.viewManual : copy.view} ${run.id}`} icon={<EyeOutlined />} onClick={() => openRunWorkspace(run)} />
        <TableRowAction label={`${copy.deleteTask} ${run.id}`} icon={<DeleteOutlined />} danger loading={deletingRunId === run.id} onClick={() => void removeRun(run)} />
      </div>
    ),
  },
];
```

- [ ] **Step 4: 渲染标准表格**

使用：

```tsx
<div className="table-surface data-annotation__tasks-surface" role="region" aria-label={copy.taskListLabel}>
  <Table<QualityRun>
    rowKey="id"
    size="small"
    loading={loadingRuns}
    dataSource={runs}
    columns={taskColumns}
    pagination={false}
    scroll={{ x: 820 }}
    locale={{ emptyText: <Empty description={copy.noTasks} /> }}
  />
</div>
```

- [ ] **Step 5: 移除过时的任务卡片 CSS**

只删除因表格迁移而不再可达的选择器。保留任务头部操作、setup 工作流、规则编辑器以及 workspace/详情样式。

- [ ] **Step 6: 运行 DataAnnotation 测试**

运行 `DataAnnotationPage.test.tsx` 和 `spotWeldQuality.test.ts`。预期：任务聚合、项目/创建者渲染、打开、删除、轮询、自动/手动 setup 以及所有新的表格断言全部通过。

## Task 5: AutoML、训练与编排列表

**文件：**
- 修改：`ml-platform/frontend/src/pages/AutoMLPage.tsx`
- 修改：`ml-platform/frontend/src/pages/TrainingJobsPage.tsx`
- 修改：`ml-platform/frontend/src/pages/OrchestrationPage.tsx`
- 修改：对应的测试。

- [ ] **Step 1: 添加行操作与表格外观的失败断言**

对 AutoML 任务、训练实验/任务、编排任务/智能体，断言操作列使用共享图标操作和悬停 Tooltip。断言它们的主 `Table` 元素包裹在 `.table-surface` 中。

- [ ] **Step 2: 对照页面本地按钮实现验证 RED**

预期：AutoML 和训练的删除按钮是未使用共享组件的 Ant 按钮；编排页面混合使用 outlined 与 text 按钮。

- [ ] **Step 3: 迁移 AutoML 任务操作**

详情使用 `EyeOutlined`，停止使用 warning 色调的 `StopOutlined`，删除使用 danger 色调的 `DeleteOutlined`。保留既有基于状态的禁用规则和处理器。

- [ ] **Step 4: 迁移 TrainingJobsPage 操作**

把共享组件应用到实验和训练任务两个操作列。使用能区分实验与任务的明确 Tooltip 标签。保留轮询、进度渲染、停止/恢复条件和项目筛选。

- [ ] **Step 5: 迁移 OrchestrationPage 操作**

把共享图标操作应用到任务查看/删除和智能体查看/删除控件。对含义依赖审批上下文的审核命令，当仅用图标会产生歧义时保留为文本按钮。把两个标签页的表格都包裹进共享外观。

- [ ] **Step 6: 运行聚焦测试**

预期：既有筛选、项目/创建者列、任务状态映射、批量删除、任务打开和智能体操作保持全绿，同时新的 Tooltip 断言通过。

## Task 6: 跨页面验证与文档

**文件：**
- 修改：`DEVELOPMENT_PLAN.md`
- 修改：`C:\Users\17723\.codex\DEVELOPMENT_EXPERIENCE.md`

- [ ] **Step 1: 运行所有聚焦的前端测试套件**

```powershell
cd E:\codex_workspace\agent_spot_welding\ml-platform\frontend
npm test -- --run `
  src/components/TableRowAction.test.tsx `
  src/pages/ProjectListPage.test.tsx `
  src/pages/ModelLibraryPage.test.tsx `
  src/pages/DataManagePage.test.tsx `
  src/pages/DataAnnotationPage.test.tsx `
  src/pages/AutoMLPage.test.tsx `
  src/pages/TrainingJobsPage.test.tsx `
  src/pages/OrchestrationPage.test.tsx
```

如果所列历史测试文件不存在，使用现有的最接近页面测试并记录缺口，而不是编造通过结果。

- [ ] **Step 2: 运行生产构建**

```powershell
npm run build
```

预期：TypeScript 和 Vite 构建通过；既有 ECharts chunk 警告可以保留，但不接受新的警告。

- [ ] **Step 3: 运行浏览器验证**

在可用端口上启动现有前端开发服务器。验证全部七个列表界面在桌面和窄视口下的行为：

- 共享的 6px 表格外观与表头排版。
- 数据标注中不再有自定义卡片行。
- 没有黑色垃圾桶图标或可见的单行 `删除` 文本。
- 每个行图标悬停时显示正确的 Tooltip。
- 键盘焦点可见。
- 长名称与操作组不重叠。
- 需要的地方横向滚动正常。

- [ ] **Step 4: 运行 diff 校验**

```powershell
cd E:\codex_workspace\agent_spot_welding
git diff --check
git status --short
```

预期：没有空白错误；无关的脏工作区改动保持原样。

- [ ] **Step 5: 更新必需的开发记录**

把观察到的不一致现象、根因、共享组件方案、测试/构建/浏览器证据和预防规则追加到两份必需的开发文档。不得把远程 CI 或未执行的浏览器用例标记为通过。

## 执行说明

本计划不包含提交步骤，因为本工作区要求在提交前获得用户的明确请求。每次编辑都保持限定范围，保留所有无关的脏工作区改动，并单独报告各验证状态。
