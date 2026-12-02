import { LabelColumn } from '../api/tasks'

/** 自由填写的数值列的约束范围提示（范围含上下限）；枚举列直接列出可选值，无上下限时无需提示 */
export function rangeHint(column: LabelColumn): string {
  if (column.value_type === 'string' || column.enum_values?.length) return ''
  if (column.min_value == null && column.max_value == null) return ''
  const kind = column.value_type === 'int' ? '整数' : '数值'
  return `允许范围 ${column.min_value ?? '-∞'} ~ ${column.max_value ?? '+∞'}（含边界，${kind}）`
}

/** 枚举值的门户显示文本：管理员配了「标签映射」时显示映射文本（方便标注），
 * 没配则显示枚举值本身；保存/提交用的始终是枚举值，映射不参与训练 */
export function enumDisplayText(column: LabelColumn, value: string | number): string {
  return column.enum_mappings?.[String(value)] ?? String(value)
}

