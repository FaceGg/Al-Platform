# 统一任务删除确认实施计划

> **面向代理执行者：** 必需子技能（REQUIRED SUB-SKILL）：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐个任务地实施本计划。各步骤使用复选框（`- [ ]`）语法进行跟踪。

**目标：** 让平台所有任务列表中的行删除与批量删除，在发出请求之前都使用同一种本地化的 Ant Design 确认交互。

**架构：** 新增一个小型共享包装组件 `DeleteConfirmation`，由它负责 `Popconfirm` 契约，并与现有的行操作按钮或工具栏按钮组合使用。迁移各任务列表页面时，不改变其 API 调用、可删除条件规则、加载状态或成功/错误处理逻辑。

**技术栈：** React、TypeScript、Ant Design、Vitest、Testing Library，以及现有的 i18n 与 `TableRowAction` 组件。

---

## 文件清单

- 新建 `ml-platform/frontend/src/components/DeleteConfirmation.tsx`：共享确认包装组件及其与行操作的组合。
- 新建 `ml-platform/frontend/src/components/DeleteConfirmation.test.tsx`：组件交互契约。
- 修改 `ml-platform/frontend/src/i18n/index.tsx`：本地化的确认标题与“删除不可恢复”描述文案。
- 修改任务列表页面及其聚焦测试：
  - `pages/ProjectListPage.tsx` / `.test.tsx`
  - `pages/DataManagePage.tsx` / `.test.tsx`
  - `pages/DataAnnotationPage.tsx` / `.test.tsx`
  - `pages/AutoMLPage.tsx` / `.test.tsx`
  - `pages/TrainingJobsPage.tsx` / `.test.tsx`
  - `pages/ModelLibraryPage.tsx` 及现有的模型库聚焦测试
  - `pages/OrchestrationPage.tsx` / `.test.tsx`
- 验证完成后，修改 `DEVELOPMENT_PLAN.md` 与共享开发经验。

### Task 1：共享确认组件

**文件：**
- 新建：`ml-platform/frontend/src/components/DeleteConfirmation.tsx`
- 新建：`ml-platform/frontend/src/components/DeleteConfirmation.test.tsx`
- 修改：`ml-platform/frontend/src/i18n/index.tsx`

- [ ] **Step 1：编写失败的组件测试**

覆盖以下确切行为：

```tsx
render(<DeleteConfirmation label="删除任务 A" targetName="任务 A" onConfirm={onConfirm} />);
fireEvent.click(screen.getByRole("button", { name: "删除任务 A" }));
expect(screen.getByText("确认删除？")).toBeInTheDocument();
fireEvent.click(screen.getByRole("button", { name: "取消" }));
expect(onConfirm).not.toHaveBeenCalled();

fireEvent.click(screen.getByRole("button", { name: "删除任务 A" }));
fireEvent.click(screen.getByRole("button", { name: "删除" }));
expect(onConfirm).toHaveBeenCalledTimes(1);
```

此外，通过渲染出的弹层 class/位置契约断言 `placement="topRight"` 行为，断言禁用的控件不会打开弹层，并断言传入的批量按钮子元素得以保留。

- [ ] **Step 2：运行组件测试并确认失败**

运行：

```powershell
npm test -- --run src/components/DeleteConfirmation.test.tsx
```

预期：失败，因为 `DeleteConfirmation` 尚不存在。

- [ ] **Step 3：添加本地化文案**

在两种语言的 `common` 中扩展以下内容：

```ts
confirm_delete_title: "确认删除？" / "Confirm deletion?"
delete_irreversible: "删除后无法恢复。" / "This action cannot be undone."
delete_target_prompt: "确定删除“{name}”吗？" / "Delete \"{name}\"?"
delete_selected_prompt: "确定删除选中的 {count} 项吗？" / "Delete the selected {count} items?"
```

- [ ] **Step 4：实现共享组件**

使用以下公共契约：

```tsx
interface DeleteConfirmationProps {
  label: string;
  targetName?: string;
  selectedCount?: number;
  onConfirm: () => void | Promise<void>;
  disabled?: boolean;
  loading?: boolean;
  children?: ReactElement;
}
```

该组件必须渲染带有 `placement="topRight"`、本地化标题/描述以及 `okButtonProps={{ danger: true }}` 的 `Popconfirm`；在未传入子元素时，渲染带 `DeleteOutlined` 图标的 `TableRowAction`。

- [ ] **Step 5：运行组件测试**

预期：所有 `DeleteConfirmation` 与 `TableRowAction` 测试通过。

### Task 2：核心数据与 AutoML 任务列表

**文件：**
- 修改：`pages/DataAnnotationPage.tsx`
- 修改：`pages/DataAnnotationPage.test.tsx`
- 修改：`pages/AutoMLPage.tsx`
- 修改：`pages/AutoMLPage.test.tsx`

- [ ] **Step 1：更新测试以要求确认**

对每个页面，断言首次点击垃圾桶按钮后删除 API 的调用次数为零，然后通过共享弹层确认，并断言 API 被调用一次。取消操作必须使调用次数保持为零。从数据标注测试中移除 `window.confirm` 的 mock。

- [ ] **Step 2：运行聚焦测试并确认失败**

```powershell
npm test -- --run src/pages/DataAnnotationPage.test.tsx src/pages/AutoMLPage.test.tsx
```

- [ ] **Step 3：迁移行删除**

将直接调用的处理函数替换为：

```tsx
<DeleteConfirmation
  label={deleteLabel}
  targetName={taskName}
  disabled={!canDelete}
  loading={isDeleting}
  onConfirm={() => deleteTask(task)}
/>
```

从 `deleteRun` 中移除 `window.confirm`；将项目检查与加载状态防护保留在处理函数内部。

- [ ] **Step 4：运行聚焦测试**

预期：数据标注与 AutoML 的聚焦测试通过；被跳过的测试仍按跳过上报。

### Task 3：训练与模型任务列表

**文件：**
- 修改：`pages/TrainingJobsPage.tsx`
- 修改：`pages/TrainingJobsPage.test.tsx`
- 修改：`pages/ModelLibraryPage.tsx`
- 修改：`pages/ModelLibraryPage.test.tsx`

- [ ] **Step 1：添加确认交互回归测试**

覆盖实验删除、处于终态的训练作业删除、已注册模型删除以及部署删除。首次点击打开共享弹层；只有点击危险样式的确认按钮才会执行现有的处理函数。

- [ ] **Step 2：确认当前测试失败**

运行：

```powershell
npm test -- --run src/pages/TrainingJobsPage.test.tsx src/pages/ModelLibraryPage.test.tsx
```

- [ ] **Step 3：替换各页面本地的确认实现**

移除 `TrainingJobsPage` 中删除专用的 `Popconfirm` 代码块，以及 `ModelLibraryPage` 中删除专用的 `Modal.confirm` 函数。用 `DeleteConfirmation` 包裹现有的删除回调。不要修改停止、撤销、回滚或其他非删除类确认。

- [ ] **Step 4：运行聚焦测试**

预期：所有已迁移的训练/模型测试通过。

### Task 4：项目、数据与编排列表

**文件：**
- 修改：`pages/ProjectListPage.tsx` / `.test.tsx`
- 修改：`pages/DataManagePage.tsx` / `.test.tsx`
- 修改：`pages/OrchestrationPage.tsx` / `.test.tsx`

- [ ] **Step 1：添加行删除与批量删除确认测试**

测试项目行删除、数据集行删除、编排任务/智能体行删除、项目批量删除以及编排任务/智能体批量删除。批量删除的描述文案必须包含选中数量。

- [ ] **Step 2：确认测试在当前混杂的实现下失败**

运行这三个页面的聚焦测试文件。

- [ ] **Step 3：迁移行操作与批量按钮**

行内垃圾桶图标使用不带子元素的 `DeleteConfirmation`。对于批量操作，将现有的危险按钮作为 `children` 传入，并把原先的 `Modal.confirm` 回调移入 `onConfirm`。

- [ ] **Step 4：运行聚焦测试**

预期：所有项目/数据/编排测试通过。

### Task 5：跨页面验证与文档

**文件：**
- 修改：`DEVELOPMENT_PLAN.md`
- 追加：`C:\Users\17723\.codex\DEVELOPMENT_EXPERIENCE.md`

- [ ] **Step 1：搜索任务列表中残留的绕过确认的删除操作**

运行：

```powershell
rg -n "window\.confirm|Modal\.confirm|TableRowAction.*DeleteOutlined|onClick=.*delete" ml-platform/frontend/src/pages
```

审查每一处剩余匹配，确认其要么已迁移，要么明确不属于任务列表范围。

- [ ] **Step 2：运行聚焦测试套件**

```powershell
npm test -- --run src/components/DeleteConfirmation.test.tsx src/components/TableRowAction.test.tsx src/pages/ProjectListPage.test.tsx src/pages/DataManagePage.test.tsx src/pages/DataAnnotationPage.test.tsx src/pages/AutoMLPage.test.tsx src/pages/TrainingJobsPage.test.tsx src/pages/OrchestrationPage.test.tsx
```

- [ ] **Step 3：运行生产构建**

```powershell
npm run build
```

预期：TypeScript 与 Vite 构建通过；既有的 chunk 体积警告仍只是警告。

- [ ] **Step 4：运行 diff 校验**

```powershell
git diff --check
```

预期：无空白字符错误；CRLF 转换提示可单独报告。

- [ ] **Step 5：更新开发记录**

记录观察到的混杂确认行为、共享组件方案、准确的测试数量、被跳过的测试、构建结果，以及任何剩余的非任务类删除控件。保留全部既有历史记录。

## 执行约束

工作树中包含与本任务无关的用户变更。不要对无关文件执行 reset、checkout、暂存、提交或修改。手动编辑使用 `apply_patch`，并将验证失败与被跳过的测试区分开来分别报告。
