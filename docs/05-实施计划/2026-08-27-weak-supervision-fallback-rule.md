# 弱监督兜底规则实施计划

> **面向代理执行者：** 必需子技能（REQUIRED SUB-SKILL）：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐个任务地实施本计划。各步骤使用复选框（`- [ ]`）语法进行跟踪。

**目标：** 新增一条可删除的弱监督兜底规则，其标签可编辑，且仅在没有任何普通用户规则命中时生效。

**架构：** 为现有的 `AnnotationProcessRule` 契约增加一个可选的显式 `kind`，为保持兼容，缺少 kind 的规则一律视为普通条件规则。React 页面负责默认规则的创建与兜底规则的只读渲染；质量服务负责规范化、唯一性校验以及“条件优先、兜底在后”的执行，从而确保 API 调用方无法绕过该语义。

**技术栈：** React 18、TypeScript、Vitest、Testing Library、FastAPI、Pydantic、Python、pytest/unittest、SQLAlchemy。

---

## 文件清单

- 修改 `ml-platform/frontend/src/api/spotWeldQuality.ts`：在请求类型中暴露共享的 `condition | fallback` 规则类型（kind）。
- 修改 `ml-platform/frontend/src/pages/DataAnnotationPage.tsx`：实现兜底规则的创建、渲染、校验、序列化、编辑与删除。
- 修改 `ml-platform/frontend/src/pages/DataAnnotationPage.test.tsx`：覆盖默认创建、不重复创建、只读条件文本、编辑、删除、序列化以及英文文案。
- 修改 `ml-platform/frontend/src/i18n/index.tsx`：新增 `Other` 与 `All other cases` 本地化字符串。
- 修改 `ml-platform/backend/app/services/spot_weld_quality.py`：规范化显式的规则类型，并仅在所有条件规则均未命中后才执行兜底规则。
- 修改 `ml-platform/backend/tests/test_spot_weld_quality_service.py`：覆盖服务层的校验与执行语义。
- 修改 `ml-platform/backend/tests/test_api_spot_weld_quality.py`：覆盖 validate/create 接口的受理行为以及规范化后的持久化。
- 修改 `DEVELOPMENT_PLAN.md`：追加实现证据、验证结果、风险与剩余工作，且不改写既有历史记录。
- 修改 `C:\Users\17723\.codex\DEVELOPMENT_EXPERIENCE.md`：在验证完成后追加可复用的 API 契约经验。

### Task 1：前端规则契约与默认交互

**文件：**
- 修改：`ml-platform/frontend/src/api/spotWeldQuality.ts:161-172`
- 修改：`ml-platform/frontend/src/pages/DataAnnotationPage.test.tsx`
- 修改：`ml-platform/frontend/src/pages/DataAnnotationPage.tsx:49-53, 167-176, 494-564, 1052-1101`
- 修改：`ml-platform/frontend/src/i18n/index.tsx`

- [ ] **Step 1：为兜底规则的默认创建与渲染编写失败的组件测试**

新增测试：导航到自动配置的第 2 步，切换弱监督开关，完成现有的聚类预览（cluster-preview）mock，并断言：

```typescript
expect(await screen.findByDisplayValue("其他")).toBeInTheDocument();
expect(screen.getByText("除以上规则之外")).toBeInTheDocument();
expect(screen.queryByLabelText(/fallback-rule 条件 1 类型/)).not.toBeInTheDocument();
```

先关闭再重新开启弱监督，然后断言只存在一个兜底标签输入框。将测试的 i18n 状态切换为英文，并断言出现 `Other` 与 `All other cases`。

- [ ] **Step 2：运行新的前端测试并确认 RED**

运行：

```powershell
cd ml-platform/frontend
npx vitest run src/pages/DataAnnotationPage.test.tsx
```

预期：FAIL，因为尚不存在兜底规则及其本地化文案。

- [ ] **Step 3：扩展规则类型与本地化文案**

将 API 类型修改为：

```typescript
export type AnnotationProcessRuleKind = "condition" | "fallback";

export interface AnnotationProcessRule {
  id: string;
  kind?: AnnotationProcessRuleKind;
  label: string;
  tokens: AnnotationProcessRuleToken[];
}
```

在两个 `dataAnnotation` 语言对象中都新增 `fallbackLabel` 与 `fallbackCondition`，中文值为 `其他`、`除以上规则之外`，英文值为 `Other`、`All other cases`。

- [ ] **Step 4：实现默认创建与兜底规则专用渲染**

为普通规则设置 `kind: "condition"`。新增一个用于创建兜底规则的辅助函数：

```typescript
const createFallbackRule = (label: string): AnnotationRule => ({
  id: `fallback-rule-${Date.now()}`,
  kind: "fallback",
  label,
  tokens: [],
});
```

在弱监督复选框的处理函数中，仅在 `false -> true` 状态切换时、且当前没有任何规则满足 `kind === "fallback"` 时，才追加该规则。删除后不要立即重新创建该规则。在规则主体中按 `rule.kind === "fallback"` 进行分支：渲染本地化的只读条件文案与常规的可编辑标签输入框，但省略 token 控件和“添加条件”操作。只要还剩其他规则，就保持现有右上角删除按钮处于启用状态；兜底规则必须可以删除。

- [ ] **Step 5：运行组件测试并确认 GREEN**

运行同一条 Vitest 命令。预期：所有 `DataAnnotationPage` 测试通过。

- [ ] **Step 6：提交前端交互切片**

```powershell
git add -- ml-platform/frontend/src/api/spotWeldQuality.ts ml-platform/frontend/src/pages/DataAnnotationPage.tsx ml-platform/frontend/src/pages/DataAnnotationPage.test.tsx ml-platform/frontend/src/i18n/index.tsx
git commit -m "feat: add weak supervision fallback rule UI"
```

### Task 2：前端校验、编辑、删除与序列化

**文件：**
- 修改：`ml-platform/frontend/src/pages/DataAnnotationPage.test.tsx`
- 修改：`ml-platform/frontend/src/pages/DataAnnotationPage.tsx:524-564`

- [ ] **Step 1：为兜底标签修改与请求载荷编写失败的测试**

新增测试，用于：

1. 将兜底标签从 `其他` 改为 `未分类`。
2. 启动自动标注，并断言 validate 与 create 的载荷中都包含：

```typescript
expect.objectContaining({
  kind: "fallback",
  label: "未分类",
  tokens: [],
})
```

3. 删除兜底规则，并断言它在两个载荷中均不存在，而普通规则仍然保留。
4. 将 `label_dtype` 设为 `int`，并断言默认的字符串兜底标签会阻止提交，直到将其修改为与整数兼容的值。

- [ ] **Step 2：运行聚焦测试并确认 RED**

运行 DataAnnotationPage 的 Vitest 命令。预期：FAIL，因为序列化时遗漏了 `kind`，且兜底规则的校验仍要求提供条件 token。

- [ ] **Step 3：实现感知 kind 的序列化与校验**

序列化每条规则时使用 `kind: rule.kind || "condition"`。将标签校验重构为一个供两种 kind 共用的本地辅助函数。对兜底规则，只要求标签有效且 `tokens.length === 0`；对条件规则，保留现有的 token 校验。保留“规则总数至少为一条”这一现有的弱监督最低要求，但在用户删除兜底规则后不再强制要求存在兜底规则。

- [ ] **Step 4：运行聚焦测试并确认 GREEN**

运行 DataAnnotationPage 测试文件，预期所有测试通过。

- [ ] **Step 5：提交前端载荷行为**

```powershell
git add -- ml-platform/frontend/src/pages/DataAnnotationPage.tsx ml-platform/frontend/src/pages/DataAnnotationPage.test.tsx
git commit -m "test: cover fallback rule payload behavior"
```

### Task 3：后端规范化与执行语义

**文件：**
- 修改：`ml-platform/backend/tests/test_spot_weld_quality_service.py:540-635`
- 修改：`ml-platform/backend/tests/test_api_spot_weld_quality.py`
- 修改：`ml-platform/backend/app/services/spot_weld_quality.py:226-257, 373-389`

- [ ] **Step 1：编写失败的服务测试**

新增测试，证明：

```python
rules = normalize_annotation_process_rules(
    [
        {"id": "hot", "label": "hot", "tokens": condition_tokens},
        {"id": "other", "kind": "fallback", "label": "other", "tokens": []},
    ],
    columns=["temperature"],
    label_dtype="string",
)
self.assertEqual(rules[0]["kind"], "condition")
self.assertEqual(rules[1]["kind"], "fallback")
self.assertEqual(apply_annotation_process_rules({"temperature": 12}, rules)[0], "hot")
self.assertEqual(apply_annotation_process_rules({"temperature": 2}, rules)[0], "other")
```

另外，针对存在两条兜底规则、未知 kind 以及兜底规则 tokens 非空这三种情况，断言返回 `QUALITY_ANNOTATION_RULE_INVALID`。保留一个测试，证明不存在兜底规则时返回 `(None, [])`。

在现有的通用自动标注 API 测试载荷中加入一条普通规则和一条兜底规则。断言 validate 返回成功、create 返回 `201`，并且接口返回的或从数据库加载的运行记录持久化了显式的 `condition` 与 `fallback` kind。

- [ ] **Step 2：运行服务测试并确认 RED**

运行：

```powershell
cd ml-platform/backend
$env:PYTHONPATH=(Get-Location).Path
python -m pytest tests/test_spot_weld_quality_service.py -k "annotation_process_rules" -q
python -m pytest tests/test_api_spot_weld_quality.py -k "annotation and process_rules" -q
```

预期：两条聚焦路径均 FAIL，因为兜底规则目前会被传给普通的 token 校验器。

- [ ] **Step 3：实现规范化**

在 `normalize_annotation_process_rules` 中：

```python
fallback_seen = False
kind = str(rule.get("kind") or "condition")
if kind not in {"condition", "fallback"}:
    raise QualityPipelineError("QUALITY_ANNOTATION_RULE_INVALID")
if kind == "fallback":
    if fallback_seen or raw_tokens:
        raise QualityPipelineError("QUALITY_ANNOTATION_RULE_INVALID")
    fallback_seen = True
    tokens = []
else:
    # existing token normalization and validation
```

追加规范化后的字典，其中包含 `id`、显式的 `kind`、`tokens` 以及规范化后的 `label`。

- [ ] **Step 4：实现条件优先的兜底执行**

在迭代过程中记下兜底规则。只对条件规则求值。原样返回第一个命中的条件规则结果；循环结束后，返回兜底标签以及一条命中记录，其原因为 `未命中其他弱监督规则，使用兜底标签`。如果不存在兜底规则，则返回 `(None, [])`。

- [ ] **Step 5：运行服务测试并确认 GREEN**

运行 Step 2 中的两条聚焦 pytest 命令。预期：所有选中的服务与 API 测试均通过，且持久化的规则包含显式的 kind。

- [ ] **Step 6：提交后端语义**

```powershell
git add -- ml-platform/backend/app/services/spot_weld_quality.py ml-platform/backend/tests/test_spot_weld_quality_service.py ml-platform/backend/tests/test_api_spot_weld_quality.py
git commit -m "feat: apply fallback labels after weak rules"
```

### Task 4：文档与完整验证

**文件：**
- 修改：`DEVELOPMENT_PLAN.md`
- 修改：`C:\Users\17723\.codex\DEVELOPMENT_EXPERIENCE.md`

- [ ] **Step 1：运行聚焦的前端与后端测试套件**

```powershell
cd ml-platform/frontend
npx vitest run src/pages/DataAnnotationPage.test.tsx src/api/spotWeldQuality.test.ts

cd ..\backend
$env:PYTHONPATH=(Get-Location).Path
python -m pytest tests/test_spot_weld_quality_service.py tests/test_api_spot_weld_quality.py -q
```

预期：零失败。

- [ ] **Step 2：运行生产构建与语法验证**

```powershell
cd ml-platform/frontend
npm run build

cd ..\backend
python -m py_compile app/services/spot_weld_quality.py app/api/spot_weld_quality.py

cd ..\..
git diff --check
```

预期：所有命令均以 `0` 退出；只允许保留既有的、不导致失败的构建警告。

- [ ] **Step 3：更新项目记录与共享经验记录**

在 `DEVELOPMENT_PLAN.md` 中追加一条新的执行记录，内容包括观察到的行为、已验证的根因、实现方式、准确的测试数量、构建结果、风险与剩余工作。追加一条可复用的 `EXP-AW-*` 条目，说明兜底（catch-all）规则语义需要显式的可辨识（discriminated）契约以及服务端排序，而不是仅靠客户端的常量表达式。

- [ ] **Step 4：重新运行文档与仓库检查**

```powershell
git diff --check
git status --short
git diff --stat
```

预期：无空白字符错误；与本功能无关的既有工作树变更保持不动，并单独报告。

- [ ] **Step 5：仅提交本功能的剩余文件**

只暂存显式指定的路径，其中包括在审阅并发编辑后确认的相关 `DEVELOPMENT_PLAN.md` 追加内容。不要暂存无关的 CI、证据、迁移或编排变更。

```powershell
git add -- DEVELOPMENT_PLAN.md ml-platform/frontend/src/api/spotWeldQuality.ts ml-platform/frontend/src/i18n/index.tsx ml-platform/frontend/src/pages/DataAnnotationPage.tsx ml-platform/frontend/src/pages/DataAnnotationPage.test.tsx ml-platform/backend/app/services/spot_weld_quality.py ml-platform/backend/tests/test_spot_weld_quality_service.py ml-platform/backend/tests/test_api_spot_weld_quality.py
git diff --cached --check
git commit -m "feat: add weak supervision fallback labels"
```

共享经验文件位于仓库之外，不得加入 Git。
