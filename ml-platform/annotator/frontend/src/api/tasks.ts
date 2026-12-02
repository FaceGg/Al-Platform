import { request } from './client'
import { createUuid } from '../utils/uuid'

export type Task = {
  id: string
  assignment_id?: string
  title: string
  status: string
  state?: string
  due_at?: string
  completed_samples?: number
  total_samples?: number
  task_revision: number
  read_only?: boolean
  scope_hash: string
  samples?: Sample[]
  instructions?: string
  visible_columns?: string[]
  label_schema?: LabelSchema
  /** 数据列名 → 字段描述；来自任务创建时上传的字段解释文件 */
  field_descriptions?: Record<string, string>
}
export type LabelColumn = {
  machine_key: string
  display_name?: string
  value_type: 'int' | 'float' | 'string'
  required?: boolean
  enum_values?: Array<string | number>
  /** 枚举值显示映射（键=枚举值字符串）：仅门户显示层使用，方便标注员识别；
   * 保存/训练用的仍是枚举值本身 */
  enum_mappings?: Record<string, string> | null
  min_value?: number
  max_value?: number
  max_length?: number
  /** 管理员在标签列定义中填写的列说明，同步到指南的标签说明 */
  instruction?: string | null
}
export type LabelSchema = { columns: LabelColumn[] }
export type SampleWaveforms = {
  current?: number[]
  voltage?: number[]
  resistance?: number[]
  power?: number[]
}
export type Sample = {
  sample_id: string
  values: Record<string, unknown>
  labels: Record<string, unknown>
  revision: number
  waveforms?: SampleWaveforms
  label_source?: 'automatic' | 'manual' | string | null
  /** 自动标注任务发布时的冻结结果；人工修改后仍保留用于对照 */
  automatic_labels?: Record<string, unknown> | null
  /** 当前值与自动结果不同（即标注员确实改动过） */
  manual_modified?: boolean
}
export type SampleFilters = {
  sample_search?: string
  label_status?: 'complete' | 'incomplete'
  comment_status?: 'open' | 'resolved' | 'none'
  modified_after?: string
  authorized_field?: string
  authorized_value?: string
}

export type TaskQueueQuery = {
  cursor?: string
  limit?: number
  search?: string
  status?: string
  assignment_state?: string
  sort?: 'created_at' | 'due_at' | 'status' | 'assignment_state'
  direction?: 'asc' | 'desc'
}

export const listTasks = (query: TaskQueueQuery = {}) =>
  request<{ items: Task[]; total: number; next_cursor?: string | null }>('/portal/tasks', {
    query: { limit: 50, ...query },
  })
export const getTask = (id: string, assignmentId?: string) => request<Task>(`/portal/tasks/${id}`, { query: { assignment_id: assignmentId } })
export const listSamples = (id: string, cursor?: string, assignmentId?: string, filters: SampleFilters = {}, offset = 0) =>
  request<{ items: Sample[]; next_cursor?: string }>(`/portal/tasks/${id}/samples`, {
    query: { cursor, limit: 50, offset, assignment_id: assignmentId, ...filters },
  })
export const saveLabels = (
  taskId: string,
  sampleId: string,
  values: Record<string, unknown>,
  baseRevision: number,
  assignmentId?: string,
) =>
  request<{ values: Record<string, unknown>; revision: number; task_revision?: number }>(`/portal/tasks/${taskId}/samples/${sampleId}/labels`, {
    method: 'PUT',
    query: { assignment_id: assignmentId },
    body: JSON.stringify({ values, base_revision: baseRevision }),
  })
export const bulkLabels = (taskId: string, items: Array<Record<string, unknown>>, assignmentId?: string) =>
  request<{ items: Array<{ sample_id: string; values: Record<string, unknown>; revision: number }> }>(`/portal/tasks/${taskId}/bulk-labels`, {
    method: 'POST',
    body: JSON.stringify({ items }),
    query: { assignment_id: assignmentId },
  })
export const confirmTask = (taskId: string, taskRevision: number, scopeHash: string, assignmentId?: string) =>
  request(`/portal/tasks/${taskId}/confirm`, {
    method: 'POST',
    body: JSON.stringify({ task_revision: taskRevision, scope_hash: scopeHash }),
    query: { assignment_id: assignmentId },
  })
export const editForReturn = (taskId: string, taskRevision: number, scopeHash: string, assignmentId?: string) =>
  request(`/portal/tasks/${taskId}/edit-for-return`, {
    method: 'POST',
    body: JSON.stringify({ task_revision: taskRevision, scope_hash: scopeHash }),
    query: { assignment_id: assignmentId },
  })
export const returnTask = (taskId: string, taskRevision: number, scopeHash: string, assignmentId?: string) =>
  request(`/portal/tasks/${taskId}/return`, {
    method: 'POST',
    headers: { 'Idempotency-Key': createUuid() },
    body: JSON.stringify({ task_revision: taskRevision, scope_hash: scopeHash }),
    query: { assignment_id: assignmentId },
  })
