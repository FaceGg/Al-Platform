import { useState } from "react";

export type LabelColumnDraft = {
  machine_key: string;
  display_name: string;
  value_type: "int" | "float" | "string";
  required: boolean;
  max_length?: number;
  enum_values?: Array<number | string>;
  /** 枚举值显示映射（键=枚举值的字符串形式）：仅标注员门户显示层使用，方便
   * 标注员识别；标签数据保存/训练用的仍是枚举值本身。null = 未启用映射 */
  enum_mappings?: Record<string, string> | null;
  /** UI 态：当前显示映射对的枚举值键。未定义 = 按枚举值全量展示（默认）；
   * 定义后 = 只展示其中仍在枚举值里的键（显式删除的映射对不再出现） */
  mapping_rows?: string[];
  min_value?: number;
  max_value?: number;
  instruction?: string;
  /** UI 态：当前选择的约束方式；未设置时按已有约束值推导（回显已保存 schema 用） */
  constraint_mode?: "enum" | "range";
  /** UI 态：由模型输出契约预填的默认列——可修改但不可删除（至少保留一个标签列） */
  isDefault?: boolean;
};

type ConstraintMode = "enum" | "range";

const VALUE_TYPE_LABELS: Record<LabelColumnDraft["value_type"], string> = { string: "字符串", int: "整数", float: "浮点数" };

type Props = {
  initialColumns?: LabelColumnDraft[];
  initialPurpose?: "annotation" | "training" | "inference";
  /** 向导蓝框等场景隐藏「用途」选择（固定 annotation）；默认展示 */
  showPurpose?: boolean;
  onSave: (columns: LabelColumnDraft[], purpose: "annotation" | "training" | "inference") => void;
};

export function createLabelColumn(index: number): LabelColumnDraft {
  return {
    // 机器键固定按序生成（label-1/label-2…），不随标签名称变化：它是数据集
    // 列名与训练用标识（不能中文）；用户在「标签名称」里填的名称用于展示
    machine_key: `label-${index}`,
    display_name: `标签-${index}`,
    value_type: "string",
    required: true,
    constraint_mode: "enum",
    enum_values: [""],
    // 标签映射默认开启（空映射 = 门户显示枚举值本身；mapping_rows 不预置 = 全量展示映射对）
    enum_mappings: {},
  };
}

/** 自动任务的默认标签列：按模型输出契约预填（可改不可删）；无契约时与手动任务一样从一个空白列开始 */
export function defaultLabelColumns(columns: Array<Pick<LabelColumnDraft, "machine_key" | "display_name" | "value_type" | "enum_values">>): LabelColumnDraft[] {
  if (!columns.length) return [createLabelColumn(1)];
  // 契约预填列不带映射初始值（映射开关保持关闭，用户需要时手动开启）
  return columns.map((column) => ({
    machine_key: column.machine_key,
    display_name: column.display_name,
    value_type: column.value_type,
    required: true,
    isDefault: true,
    ...(column.enum_values?.length ? { enum_values: column.enum_values } : {}),
  }));
}

/** 与后端 `LabelColumnCreate.validate_key` 一致：Unicode 文字/数字/下划线/中划线，不以中划线开头 */
export const MACHINE_KEY_PATTERN = /^[\p{L}\p{N}_][\p{L}\p{N}_-]*$/u;

function nextColumnIndex(columns: LabelColumnDraft[]): number {
  const used = new Set(columns.map((column) => column.machine_key));
  let index = columns.length + 1;
  while (used.has(`label-${index}`)) index += 1;
  return index;
}

function constraintMode(column: LabelColumnDraft): ConstraintMode {
  // 约束方式必选且默认枚举值：无「无约束」选项，回显已保存 schema 时按已有约束值推导
  if (column.constraint_mode) return column.constraint_mode;
  if (column.enum_values?.length) return "enum";
  return column.min_value != null || column.max_value != null ? "range" : "enum";
}

/** 校验单个枚举值文本与所选类型匹配且非空 */
function validEnumValue(raw: string, value_type: LabelColumnDraft["value_type"]): boolean {
  if (!raw.trim()) return false;
  if (value_type === "string") return true;
  const numeric = Number(raw);
  if (!Number.isFinite(numeric)) return false;
  if (value_type === "int" && !Number.isInteger(numeric)) return false;
  return true;
}

/** 枚举值改文本时迁移映射键，避免映射指向不存在的枚举值 */
function migrateMappingKey(column: LabelColumnDraft, oldKey: string, newKey: string): Partial<LabelColumnDraft> {
  const nextMappings = { ...(column.enum_mappings ?? {}) };
  const mapped = nextMappings[oldKey];
  delete nextMappings[oldKey];
  if (newKey && mapped !== undefined) nextMappings[newKey] = mapped;
  const patch: Partial<LabelColumnDraft> = { enum_mappings: nextMappings };
  // mapping_rows 已定义（有显式删除的映射对）时同步改名保持隐藏状态；未定义保持全量展示
  if (column.mapping_rows) patch.mapping_rows = column.mapping_rows.map((row) => (row === oldKey ? newKey : row));
  return patch;
}

/** 删除一枚举值时同步清掉它的映射键与映射对行 */
function withoutMappingEntry(column: LabelColumnDraft, key: string): Partial<LabelColumnDraft> {
  const nextMappings = { ...(column.enum_mappings ?? {}) };
  delete nextMappings[key];
  const patch: Partial<LabelColumnDraft> = { enum_mappings: nextMappings };
  if (column.mapping_rows) patch.mapping_rows = column.mapping_rows.filter((row) => row !== key);
  return patch;
}

/** 删除一组映射对：枚举值保留、映射键清掉，该值不再显示映射输入 */
function withoutMappingRow(column: LabelColumnDraft, key: string): Partial<LabelColumnDraft> {
  const allKeys = (column.enum_values ?? []).map(String);
  const nextMappings = { ...(column.enum_mappings ?? {}) };
  delete nextMappings[key];
  return {
    enum_mappings: nextMappings,
    mapping_rows: (column.mapping_rows ?? allKeys).filter((row) => row !== key),
  };
}

/** 新增按钮补回一枚举值的映射对（从全量展示态进入按行展示态） */
function withMappingRow(column: LabelColumnDraft, key: string): Partial<LabelColumnDraft> {
  const allKeys = (column.enum_values ?? []).map(String);
  return { mapping_rows: [...(column.mapping_rows ?? allKeys), key] };
}

/** 映射对行展示顺序：未定义 = 按枚举值全量；定义后 = 只展示仍在枚举值里的键 */
function orderedMappingRows(column: LabelColumnDraft): string[] {
  const enumKeys = (column.enum_values ?? []).map(String);
  if (!column.mapping_rows) return enumKeys;
  return enumKeys.filter((key) => column.mapping_rows!.includes(key));
}

export default function LabelSchemaEditor({ initialColumns = [], initialPurpose = "annotation", showPurpose = true, onSave }: Props) {
  const [columns, setColumns] = useState<LabelColumnDraft[]>(initialColumns);
  const [purpose, setPurpose] = useState<"annotation" | "training" | "inference">(initialPurpose);
  const [error, setError] = useState("");
  const add = () => setColumns((items) => [...items, createLabelColumn(nextColumnIndex(items))]);
  const update = (index: number, patch: Partial<LabelColumnDraft>) => setColumns((items) => items.map((item, itemIndex) => {
    if (itemIndex !== index) return item;
    return { ...item, ...patch };
  }));
  const save = () => {
    const keys = columns.map((column) => column.machine_key.trim());
    if (new Set(keys).size !== keys.length || columns.some((column) => !column.display_name.trim())) {
      setError("机器键必须唯一，标签名称不能为空");
      return;
    }
    const invalidKey = columns.find((column) => !MACHINE_KEY_PATTERN.test(column.machine_key.trim()));
    if (invalidKey) {
      setError(`「${invalidKey.display_name.trim() || invalidKey.machine_key.trim()}」的标签名称只能包含文字、数字、下划线和中划线`);
      return;
    }
    for (let index = 0; index < columns.length; index += 1) {
      const column = columns[index];
      const mode = constraintMode(column);
      const label = column.display_name.trim() || `第 ${index + 1} 列`;
      if (mode === "enum") {
        const values = (column.enum_values || []).map((value) => String(value));
        if (!values.length || values.some((value) => !validEnumValue(value, column.value_type))) {
          setError(`「${label}」至少需要一个枚举值，且每个值都必须与所选类型（${VALUE_TYPE_LABELS[column.value_type]}）匹配`);
          return;
        }
        const distinct = new Set(values.map((value) => column.value_type === "string" ? value.trim() : String(Number(value))));
        if (distinct.size !== values.length) {
          setError(`「${label}」的枚举值不能重复`);
          return;
        }
      }
      if (mode === "range") {
        const { min_value, max_value } = column;
        if (min_value === undefined || min_value === null || max_value === undefined || max_value === null
          || !Number.isFinite(min_value) || !Number.isFinite(max_value)
          || (column.value_type === "int" && (!Number.isInteger(min_value) || !Number.isInteger(max_value)))) {
          setError(`「${label}」必须同时填写最小值和最大值，且与所选类型（${VALUE_TYPE_LABELS[column.value_type]}）匹配`);
          return;
        }
        if (min_value > max_value) {
          setError(`「${label}」的最小值不能大于最大值`);
          return;
        }
      }
    }
    setError("");
    onSave(columns.map((column) => {
      const mode = constraintMode(column);
      const normalized: LabelColumnDraft = {
        machine_key: column.machine_key.trim(),
        display_name: column.display_name.trim(),
        value_type: column.value_type,
        // 向导中标签列默认必填，不再提供选填开关；字符串长度由后端 65536 上限兜底，无需用户填写
        required: true,
      };
      if (mode === "enum") {
        const normalizedValues = (column.enum_values || []).map((value) => column.value_type === "string" ? String(value).trim() : Number(value));
        normalized.enum_values = normalizedValues;
        // 标签映射随枚举值归一化迁移（键=归一化后的枚举值），空映射文本视为未映射
        if (column.enum_mappings != null) {
          const rawValues = (column.enum_values || []).map((value) => String(value));
          const mappings: Record<string, string> = {};
          normalizedValues.forEach((normalizedValue, valueIndex) => {
            const mapped = column.enum_mappings?.[rawValues[valueIndex]];
            if (mapped && mapped.trim()) mappings[String(normalizedValue)] = mapped.trim();
          });
          normalized.enum_mappings = mappings;
        }
      }
      if (mode === "range") {
        normalized.min_value = column.min_value;
        normalized.max_value = column.max_value;
      }
      if (column.instruction?.trim()) normalized.instruction = column.instruction.trim();
      return normalized;
    }), purpose);
  };
  return <section className="label-schema-editor" aria-label="标签 schema 编辑器">
    <div className="label-schema-editor__toolbar">
      <h3 className="label-schema-editor__title">标签列定义</h3>
      <div className="label-schema-editor__toolbar-actions">
        {showPurpose && <label className="label-schema-editor__purpose">用途<select aria-label="schema 用途" value={purpose} onChange={(event) => setPurpose(event.target.value as typeof purpose)}><option value="annotation">标注</option><option value="training">训练</option><option value="inference">推理</option></select></label>}
        <button type="button" className="ant-btn ant-btn-sm" onClick={add}>添加列</button>
        <button type="button" className="ant-btn ant-btn-primary ant-btn-sm" onClick={save} disabled={!columns.length}>保存 schema</button>
      </div>
    </div>
    {error && <p className="label-schema-editor__error" role="alert">{error}</p>}
    {columns.map((column, index) => {
      const mode = constraintMode(column);
      const enumValues = column.enum_values?.length ? column.enum_values.map(String) : [""];
      const mappingEnabled = column.enum_mappings != null;
      const mappingFor = (raw: string) => (column.enum_mappings ?? {})[raw] ?? "";
      const mappingRows = orderedMappingRows(column);
      const pendingRow = mappingEnabled ? enumValues.find((value) => value.trim() && !mappingRows.includes(value)) : undefined;
      const removable = !column.isDefault && columns.length > 1;
      // key 用 index：整卡状态都在受控 props 里，删除/重排按序号即正确
      return <div className="label-schema-editor__card" key={index}>
      <div className="label-schema-editor__card-head">
        {/* 机器键固定按序生成（label-1/label-2…），是数据集列名与训练用标识，不随标签名称变化 */}
        <div className="label-schema-editor__identity">
          <span className="label-schema-editor__machine-key" aria-label={`机器键 ${index + 1}`}>{column.machine_key}</span>
          <input className="label-schema-editor__name-input" aria-label={`标签名称 ${index + 1}`} value={column.display_name} onChange={(event) => update(index, { display_name: event.target.value })} placeholder="标签名称" />
        </div>
        {removable && <button type="button" className="ant-btn ant-btn-sm ant-btn-danger" aria-label={`删除列 ${index + 1}`} onClick={() => setColumns((items) => items.filter((_, itemIndex) => itemIndex !== index))}>删除</button>}
      </div>
      <div className="label-schema-editor__grid label-schema-editor__grid--pair">
        <div className="label-schema-editor__field">
          <label>值类型</label>
          <select aria-label={`类型 ${index + 1}`} value={column.value_type} onChange={(event) => {
            const value_type = event.target.value as LabelColumnDraft["value_type"];
            // 切换类型后清空约束值与映射键（类型不匹配的旧值失效）；字符串列只有枚举约束，数值列间切换保留当前约束方式
            update(index, { value_type, constraint_mode: value_type === "string" ? "enum" : mode, enum_values: [""], enum_mappings: mappingEnabled ? {} : null, mapping_rows: undefined, min_value: undefined, max_value: undefined });
          }}>
            <option value="string">字符串</option><option value="int">整数</option><option value="float">浮点数</option>
          </select>
        </div>
        <div className="label-schema-editor__field">
          <label>约束方式</label>
          <select aria-label={`约束方式 ${index + 1}`} value={mode} onChange={(event) => {
            const next = event.target.value as ConstraintMode;
            update(index, {
              constraint_mode: next,
              enum_values: next === "enum" ? (column.enum_values?.length ? column.enum_values : [""]) : [],
              // 范围约束没有枚举值可映射：切到范围即关闭标签映射
              enum_mappings: next === "enum" ? column.enum_mappings : null,
              mapping_rows: next === "enum" ? column.mapping_rows : undefined,
              min_value: next === "range" ? column.min_value : undefined,
              max_value: next === "range" ? column.max_value : undefined,
            });
          }}>
            {/* 字符串只能枚举；整数、浮点数可选枚举或范围，两者互斥 */}
            <option value="enum">枚举值</option>
            {column.value_type !== "string" && <option value="range">范围</option>}
          </select>
        </div>
      </div>
      {mode === "enum" && <div className="label-schema-editor__field">
        <label>枚举值 <span className="label-schema-editor__hint">点击 + 逐个添加，至少一个，值须与所选类型匹配；标注员只能点选这些值</span></label>
        <div className="label-schema-editor__enum" aria-label={`枚举值 ${index + 1}`}>
          {enumValues.map((value, valueIndex) => <div className="label-schema-editor__enum-row" key={valueIndex}>
            <input
              aria-label={`枚举值 ${index + 1} 值 ${valueIndex + 1}`}
              type={column.value_type === "string" ? "text" : "number"}
              step={column.value_type === "float" ? "any" : "1"}
              value={value}
              onChange={(event) => update(index, { enum_values: enumValues.map((item, itemIndex) => itemIndex === valueIndex ? event.target.value : item), ...(mappingEnabled ? migrateMappingKey(column, value, event.target.value) : {}) })}
            />
            {enumValues.length > 1 && <button type="button" className="ant-btn ant-btn-sm" aria-label={`删除枚举值 ${index + 1} 值 ${valueIndex + 1}`} onClick={() => update(index, { enum_values: enumValues.filter((_, itemIndex) => itemIndex !== valueIndex), ...(mappingEnabled ? withoutMappingEntry(column, value) : {}) })}>删除</button>}
          </div>)}
          <button type="button" className="ant-btn ant-btn-sm label-schema-editor__enum-add" aria-label={`添加枚举值 ${index + 1}`} onClick={() => update(index, { enum_values: [...enumValues, ""] })}>+</button>
        </div>
      </div>}
      {mode === "enum" && <div className="label-schema-editor__field">
        <label>标签映射 <label className="label-schema-editor__hint">
          <input type="checkbox" aria-label={`启用标签映射 ${index + 1}`} checked={mappingEnabled} onChange={(event) => update(index, event.target.checked
            ? { enum_mappings: {}, mapping_rows: [...enumValues] }
            : { enum_mappings: null, mapping_rows: undefined })} />
          为每个标签值建议一个更易识别的显示文本
        </label></label>
        {mappingEnabled && <div>
        <div className="label-schema-editor__enum" aria-label={`标签映射 ${index + 1}`}>
          {mappingRows.map((key, rowIndex) => <div className="label-schema-editor__enum-row" key={key}>
            <span className="label-schema-editor__machine-key" aria-label={`映射源 ${index + 1} 值 ${rowIndex + 1}`}>{key || "（空）"}</span>
            <input
              aria-label={`标签映射 ${index + 1} 映射值 ${rowIndex + 1}`}
              type="text"
              maxLength={64}
              value={mappingFor(key)}
              placeholder={key || "映射显示文本"}
              onChange={(event) => update(index, { enum_mappings: { ...(column.enum_mappings ?? {}), [key]: event.target.value } })}
            />
            <button type="button" className="ant-btn ant-btn-sm" aria-label={`删除标签映射 ${index + 1} 映射值 ${rowIndex + 1}`} onClick={() => update(index, withoutMappingRow(column, key))}>删除</button>
          </div>)}
          <button
            type="button"
            className="ant-btn ant-btn-sm label-schema-editor__enum-add"
            aria-label={`新增映射对 ${index + 1}`}
            disabled={pendingRow === undefined}
            onClick={() => { if (pendingRow !== undefined) update(index, withMappingRow(column, pendingRow)); }}
          >新增</button>
        </div>
        <span className="label-schema-editor__hint">标注员门户的标签选项按这里填写的映射文本显示（可用中文等），没填写的显示原标签值；保存与训练用的仍是标签值本身，映射不参与训练</span>
        </div>}
      </div>}
      {mode === "range" && <div className="label-schema-editor__field">
        <label>范围 <span className="label-schema-editor__hint">必须填写最小值和最大值，范围包含这两个值；标注员在范围内自行填写，保存时校验类型和范围</span></label>
        <div className="label-schema-editor__grid label-schema-editor__grid--half">
        <div className="label-schema-editor__field">
          <label>最小值</label>
          <input aria-label={`最小值 ${index + 1}`} type="number" step={column.value_type === "float" ? "any" : "1"} value={column.min_value ?? ""} onChange={(event) => update(index, { min_value: event.target.value !== "" ? Number(event.target.value) : undefined })} placeholder="最小值" />
        </div>
        <div className="label-schema-editor__field">
          <label>最大值</label>
          <input aria-label={`最大值 ${index + 1}`} type="number" step={column.value_type === "float" ? "any" : "1"} value={column.max_value ?? ""} onChange={(event) => update(index, { max_value: event.target.value !== "" ? Number(event.target.value) : undefined })} placeholder="最大值" />
        </div>
        </div>
      </div>}
      <div className="label-schema-editor__field">
        <label>列说明 <span className="label-schema-editor__hint">选填，展示给标注员的填写指引</span></label>
        <input aria-label={`列说明 ${index + 1}`} value={column.instruction ?? ""} onChange={(event) => update(index, { instruction: event.target.value })} placeholder="列级标注说明" />
      </div>
    </div>;
    })}
  </section>;
}
