import { useEffect, useState } from 'react'
import { Table, Tag, Button, Input, InputNumber, message, Popconfirm, Space, Card, Switch, Form, Modal, Select, Drawer, Alert, Tooltip } from 'antd'
import { ReloadOutlined, StopOutlined, PlusOutlined, DeleteOutlined, EditOutlined, FileTextOutlined, EyeOutlined, ApiOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import { useI18n } from '../i18n'
import apiClient from '../api/client'
import { listLlmProfiles } from '../api/llmProfiles'
import { listSkills } from '../api/agentSkills'
import { publishChatApi } from '../api/qualitySpc'
import {
  ExperienceEntry,
  KBBinding,
  annotateExperience,
  listBindings,
  listExperience,
  patchBinding,
  retireExperience,
} from '../api/knowledgeCenter'
import { formatApiError } from '../api/client'

/**
 * 市场列表里的对话 API 条目（GET /platform/apis 顶层字段）：发布弹窗按「知识库
 * 组合完全一致」回显当前绑定。
 */
type PublishedChatApi = {
  id: string
  name: string
  status?: string
  source_id?: string | null
  kb_ids?: string[] | null
  llm_profile_id?: string | null
  gen_params?: { thinking_level?: string | null; temperature?: number | null; max_tokens?: number | null } | null
  skill_ids?: string[] | null
}

const entryKbIds = (entry: PublishedChatApi): string[] => entry.kb_ids || (entry.source_id ? [entry.source_id] : [])
const sameKbSet = (a: string[], b: string[]) => a.length === b.length && a.every((id) => b.includes(id))

/**
 * 知识中心内容（绑定配置表 + 平台经验真源条目）：独立于路由壳，
 * 供 /knowledge-center 独立页与智能体中心 knowledge subtab 内嵌共用（§16.1 合并呈现）。
 */
export default function KnowledgeCenterContent({ t }: { t: any }) {
  const text = t.kbcenter
  const { lang } = useI18n()
  const navigate = useNavigate()
  const [bindings, setBindings] = useState<KBBinding[]>([])
  const [entries, setEntries] = useState<ExperienceEntry[]>([])
  const [kbs, setKbs] = useState<Array<Record<string, unknown>>>([])
  const [loading, setLoading] = useState(false)
  const [noteTarget, setNoteTarget] = useState<string | null>(null)
  const [noteText, setNoteText] = useState('')
  // 知识库名称/描述行内编辑（用户需求 2026-11-19；系统分区不在此表，不可改名）
  const [kbEdit, setKbEdit] = useState<{ id: string; name: string; text: string } | null>(null)
  const [kbSaving, setKbSaving] = useState(false)
  // 发布参与明细（2026-12-24 用户反馈补盲区）：kb_id → 参与的条目（含组合，
  // 组合条目 source_id 为空此前不映射，只参与组合的库在管理页无任何痕迹）
  const [kbApiEntries, setKbApiEntries] = useState<Record<string, Array<{ id: string; sourceId: string | null; name: string; status: string; totalCalls: number }>>>({})
  // 发布弹窗：多选知识库联合 + 大模型档案绑定（2026-12-23 用户需求两项）
  const [publishOpen, setPublishOpen] = useState(false)
  const [publishKbIds, setPublishKbIds] = useState<string[]>([])
  const [publishProfileId, setPublishProfileId] = useState<string | undefined>(undefined)
  const [publishBusy, setPublishBusy] = useState(false)
  const [profiles, setProfiles] = useState<Array<{ id: string; name: string; enabled?: boolean; provider_group?: string | null; model_id: string; is_default?: boolean; api_url?: string; temperature?: number | null }>>([])
  // 生成参数（2026-12-24 用户需求「应该支持配置」）：思考档位/温度/最大输出，
  // 空 = 全跟随档案与全局缺省；推理型模型选「关闭思考」可显著提速
  const [publishThinking, setPublishThinking] = useState<string | undefined>(undefined)
  const [publishTemperature, setPublishTemperature] = useState<number | undefined>(undefined)
  const [publishMaxTokens, setPublishMaxTokens] = useState<number | undefined>(undefined)
  // 技能绑定（2026-12-30 技能拓展）：发布条目绑定技能 ≤5，invoke 注入技能文档
  const [publishSkillIds, setPublishSkillIds] = useState<string[]>([])
  const [skillOptions, setSkillOptions] = useState<Array<{ id: string; name: string; enabled?: boolean }>>([])
  // 回显当前绑定（2026-12-30 用户拍板）：市场里的对话 API 条目（顶层即带知识库组合、
  // 模型档案、生成参数、技能）。所选知识库组合与某个条目完全一致时，把它的绑定
  // 载入弹窗——此前弹窗每次都是空的，再次发布不重选就等于把原绑定清空。
  const [chatApiEntries, setChatApiEntries] = useState<PublishedChatApi[]>([])
  // 已载入绑定的条目名；null = 当前所选组合没有已发布条目
  const [publishLoadedFrom, setPublishLoadedFrom] = useState<string | null>(null)
  // 2026-12-24 用户反馈：灰字占位显示真实缺省值（温度=绑定档案值或 0.7；
  // 用户设置后正常黑字显示），最大输出缺省 2000，思考=跟随档案
  const publishTemperatureDefault = publishProfileId
    ? (profiles.find((profile) => profile.id === publishProfileId)?.temperature ?? 0.7)
    : 0.7

  // 模型选项展示口径（2026-12-24 用户反馈）：「供应商·模型名称」。
  // 供应商按 api_url 域名解析（对齐大模型管理页模板目录的已知供应商）；
  // 未命中模板回退档案名。
  const vendorByDomain: Array<[string, string]> = [
    ["deepseek.com", "DeepSeek"],
    ["moonshot.cn", "Kimi"],
    ["moonshot.ai", "Kimi"],
    ["kimi.com", "Kimi"],
    ["bigmodel.cn", "智谱GLM"],
    ["dashscope.aliyuncs.com", "通义千问"],
    ["aliyuncs.com", "阿里云百炼"],
    ["openai.com", "OpenAI"],
    ["siliconflow.cn", "硅基流动"],
    ["siliconflow.com", "硅基流动"],
    ["openrouter.ai", "OpenRouter"],
    ["minimaxi.com", "MiniMax"],
    ["volces.com", "豆包"],
    ["mistral.ai", "Mistral"],
    ["groq.com", "Groq"],
    ["x.ai", "xAI"],
    ["anthropic.com", "Claude"],
  ]
  const profileModelLabel = (profile: { name: string; model_id: string; is_default?: boolean; api_url?: string }) => {
    const host = (() => {
      try {
        return new URL(profile.api_url || "").hostname
      } catch {
        return ""
      }
    })()
    const vendor = vendorByDomain.find(([domain]) => host.endsWith(domain))?.[1]
      || profile.name
      || "未命名档案"
    return `${vendor}·${profile.model_id}${profile.is_default ? "（默认）" : ""}`
  }

  /**
   * 回显当前绑定（2026-12-30 用户拍板）：所选知识库组合（不计顺序）与某个对话
   * API 条目完全一致时，载入它的模型档案/生成参数/技能，并提示「再次发布将
   * 覆盖」。没有匹配条目时保持弹窗里已填的内容不动（不抹掉用户的修改）。
   */
  const applyExistingBinding = (kbIds: string[]) => {
    const match = kbIds.length > 0
      ? chatApiEntries.find((entry) => sameKbSet(entryKbIds(entry), kbIds))
      : undefined
    if (!match) {
      setPublishLoadedFrom(null)
      return
    }
    const params = match.gen_params || {}
    setPublishProfileId(match.llm_profile_id || undefined)
    setPublishThinking(params.thinking_level ?? undefined)
    setPublishTemperature(params.temperature ?? undefined)
    setPublishMaxTokens(params.max_tokens ?? undefined)
    setPublishSkillIds([...(match.skill_ids || [])])
    setPublishLoadedFrom(match.name || '')
  }

  const openPublish = (kb?: Record<string, unknown>) => {
    // 2026-12-24 用户裁定重设计：入口收拢到右上角，预选可选（行按钮移除）
    const ids = kb ? [String(kb.id)] : []
    setPublishKbIds(ids)
    setPublishProfileId(undefined)
    setPublishThinking(undefined)
    setPublishTemperature(undefined)
    setPublishMaxTokens(undefined)
    setPublishSkillIds([])
    setPublishOpen(true)
    // 所选组合已有条目 → 载入它的当前绑定（覆盖上面清掉的缺省值）
    applyExistingBinding(ids)
    listLlmProfiles()
      .then((items) => setProfiles((items as any[]).filter((item) => item.enabled !== false)))
      .catch(() => setProfiles([]))
    // 技能绑定（2026-12-30 技能拓展）：启用的技能进选项
    listSkills()
      .then((items) => setSkillOptions((items as any[]).filter((item) => item.enabled !== false)))
      .catch(() => setSkillOptions([]))
  }

  const submitPublish = async () => {
    if (!publishKbIds.length) return
    setPublishBusy(true)
    try {
      const genParams = {
        thinking_level: publishThinking ?? null,
        temperature: publishTemperature ?? null,
        max_tokens: publishMaxTokens ?? null,
      }
      const entry = await publishChatApi(publishKbIds, publishProfileId || null, genParams, publishSkillIds)
      message.success(`${text.kb_publish_ok}：${entry.name}`)
      setPublishOpen(false)
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    } finally {
      setPublishBusy(false)
    }
  }

  const saveKb = async () => {
    if (!kbEdit) return
    if (!kbEdit.name.trim()) {
      message.error(text.kbEditNameRequired)
      return
    }
    setKbSaving(true)
    try {
      await apiClient.patch(`/knowledge/bases/${kbEdit.id}`, {
        name: kbEdit.name.trim(),
        description: kbEdit.text,
      })
      message.success(text.kbEditOk)
      setKbEdit(null)
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    } finally {
      setKbSaving(false)
    }
  }
  const [kbModalOpen, setKbModalOpen] = useState(false)
  const [bindModalOpen, setBindModalOpen] = useState(false)
  const [kbForm] = Form.useForm()
  const [bindForm] = Form.useForm()
  const [editForm] = Form.useForm()
  const [editingBinding, setEditingBinding] = useState<KBBinding | null>(null)
  const [projects, setProjects] = useState<Array<{ id: string; name: string }>>([])
  const [selectedEntryIds, setSelectedEntryIds] = useState<string[]>([])
  const [previewEntry, setPreviewEntry] = useState<ExperienceEntry | null>(null)

  const load = () => {
    setLoading(true)
    Promise.all([
      listBindings(),
      listExperience(),
      apiClient.get('/knowledge/bases'),
      apiClient.get('/projects').catch(() => ({ data: { items: [] } })),
      apiClient.get('/platform/apis').catch(() => ({ data: { items: [] } })),
    ])
      .then(([bindingList, entryList, kbRes, projRes, marketRes]) => {
        setBindings(bindingList)
        setEntries(entryList)
        setKbs(kbRes.data?.items || kbRes.data || [])
        setProjects(projRes.data?.items || projRes.data || [])
        // 发布参与映射（2026-12-24 用户反馈补盲区）：按 kb_ids 展开——组合条目
        // （source_id 为空）参与的库同样计入；记录每库参与的条目（id/名/状态）供展示
        const participation: Record<string, Array<{ id: string; sourceId: string | null; name: string; status: string; totalCalls: number }>> = {}
        const entries_: any[] = marketRes.data?.items || (Array.isArray(marketRes.data) ? marketRes.data : [])
        // 对话 API 条目留给发布弹窗回显当前绑定（组合一致才载入）
        setChatApiEntries(entries_.filter((a) => a.source_kind === 'chat') as PublishedChatApi[])
        for (const a of entries_) {
          if (a.source_kind !== 'chat') continue
          const ids: string[] = a.kb_ids || (a.source_id ? [a.source_id] : [])
          for (const id of ids) {
            ;(participation[id] ||= []).push({ id: a.id, sourceId: a.source_id, name: a.name, status: a.status, totalCalls: a.total_calls || 0 })
          }
        }
        setKbApiEntries(participation)
      })
      .catch((error) => message.error(formatApiError(error, text.loadFailed)))
      .finally(() => setLoading(false))
  }

  useEffect(load, [])

  const unboundKbs = kbs.filter(
    (kb) => !bindings.some((b) => b.kb_id === kb.id)
  )

  const toggleBinding = async (binding: KBBinding, enabled: boolean) => {
    try {
      await patchBinding(binding.id, { enabled })
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    }
  }

  const retire = async (entry: ExperienceEntry) => {
    try {
      await retireExperience(entry.id)
      message.success(text.retireOk)
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    }
  }

  const saveNote = async (entry: ExperienceEntry) => {
    try {
      await annotateExperience(entry.id, noteText)
      message.success(text.noteOk)
      setNoteTarget(null)
      setNoteText('')
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    }
  }

  const createKb = async (values: { name: string; description?: string }) => {
    try {
      await apiClient.post('/knowledge/bases', values)
      message.success(text.kb_created)
      setKbModalOpen(false)
      kbForm.resetFields()
      load()
    } catch (error) {
      message.error(formatApiError(error, text.create_failed))
    }
  }

  const createBinding = async (kbId: string) => {
    try {
      await apiClient.post('/knowledge-center/bindings', { kb_id: kbId })
      message.success(text.bind_created)
      load()
    } catch (error) {
      message.error(formatApiError(error, text.bind_failed))
    }
  }

  const saveBindingEdit = async (values: Record<string, unknown>) => {
    if (!editingBinding) return
    // 系统分区的锁定字段不进 payload（后端对这三项有锁语义，改值会被 409 拒绝）
    const payload = editingBinding.is_system
      ? { ...values, enabled: undefined, scope_projects: undefined, sync_receive_experience: undefined }
      : values
    try {
      await patchBinding(editingBinding.id, payload)
      message.success(text.bind_updated)
      setEditingBinding(null)
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    }
  }

  const batchRetire = async () => {
    const targets = selectedEntryIds.filter((id) => {
      const entry = entries.find((e) => e.id === id)
      return entry && entry.status === 'active'
    })
    if (targets.length === 0) {
      message.info(text.retire_none)
      return
    }
    try {
      await Promise.all(targets.map((id) => retireExperience(id)))
      message.success(text.retired_n.replace('{n}', String(targets.length)))
      setSelectedEntryIds([])
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    }
  }

  const batchDelete = async () => {
    try {
      const res = await apiClient.post('/knowledge-center/experience/batch-delete', {
        ids: selectedEntryIds,
      })
      message.success(text.deleted_n.replace('{n}', String(res.data?.deleted ?? selectedEntryIds.length)))
      setSelectedEntryIds([])
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    }
  }

  const deleteEntry = async (entry: ExperienceEntry) => {
    try {
      await apiClient.delete(`/knowledge-center/experience/${entry.id}`)
      message.success(text.entry_deleted)
      load()
    } catch (error) {
      message.error(formatApiError(error, text.updateFailed))
    }
  }

  const deleteKb = async (kb: Record<string, unknown>) => {
    try {
      await apiClient.delete(`/knowledge/bases/${kb.id}`)
      message.success(text.kb_deleted)
      load()
    } catch (error) {
      message.error(formatApiError(error, text.delete_failed))
    }
  }

  // 系统分区（平台经验真源）对应的 KB 不可删除——删掉等于毁掉经验源。
  const systemKbIds = new Set(bindings.filter((b) => b.is_system).map((b) => b.kb_id))

  const bindingColumns = [
    {
      title: text.colName,
      dataIndex: 'kb_name',
      render: (value: string, record: KBBinding) => (
        <Space>
          {/* 系统分区名是后端固定中文常量（按名定位依赖它不可改存），EN 界面
              仅做显示层映射——zh 与其他名称原样 */}
          <span>
            {lang !== 'zh' && value === '平台经验（系统分区）' ? text.systemPartitionName : value}
          </span>
          {record.is_system && <Tag color="purple">{text.systemTag}</Tag>}
        </Space>
      ),
    },
    { title: text.colDocs, dataIndex: 'doc_count' },
    {
      title: text.colEnabled,
      dataIndex: 'enabled',
      render: (value: boolean, record: KBBinding) => (
        <Switch checked={value} disabled={record.is_system} onChange={(checked) => toggleBinding(record, checked)} />
      ),
    },
    {
      title: text.colScope,
      dataIndex: 'scope_projects',
      render: (value: string[]) =>
        // 空列表与 ["*"] 同语义：不限制 = 全体项目（后端 _binding_allows）。
        // 此前空显示「未绑定」误导（用户反馈：未指定项目本来就是默认全体）。
        !value || value.length === 0 || value.includes('*') ? (
          <Tag color="green">{text.scopeAll}</Tag>
        ) : (
          <Tag color="blue">{value.length}</Tag>
        ),
    },
    { title: text.colChat, dataIndex: 'scope_chat', render: (v: boolean) => (v ? '✓' : '—') },
    { title: text.colS1, dataIndex: 'scope_agent_s1', render: (v: boolean) => (v ? '✓' : '—') },
    { title: text.colTopK, dataIndex: 'retrieval_top_k' },
    { title: text.colTrigger, dataIndex: 'retrieval_trigger' },
    {
      title: text.colSync,
      dataIndex: 'sync_receive_experience',
      render: (v: boolean, record: KBBinding) =>
        record.is_system
          ? '≥' + record.sync_experience_min_confidence + (text.floor_suffix || '（投影门槛）')
          : v
            ? '≥' + record.sync_experience_min_confidence
            : text.syncOff,
    },
    {
      title: text.colActions,
      key: 'actions',
      render: (_: unknown, record: KBBinding) => (
        <Button
          size="small"
          icon={<EyeOutlined />}
          onClick={() => {
            setEditingBinding(record)
            editForm.setFieldsValue({
              enabled: record.enabled,
              scope_projects: record.scope_projects || [],
              scope_chat: record.scope_chat,
              scope_agent_s1: record.scope_agent_s1,
              retrieval_top_k: record.retrieval_top_k,
              retrieval_trigger: record.retrieval_trigger,
              sync_receive_experience: record.sync_receive_experience,
              sync_experience_min_confidence: record.sync_experience_min_confidence,
            })
          }}
        >
          {t.kbcenter.editBinding}
        </Button>
      ),
    },
  ]

  const entryColumns = [
    // 窄列固定宽度（表格约 965px，antd 只认 px 数字宽度）：教训/动作是
    // 核心内容列给最大占比，置信度/命中成败/状态不再漂移贴邻（用户截图反馈）
    { title: 'ID', dataIndex: 'id', width: 96, render: (v: string) => <span className="mono" style={{ whiteSpace: 'nowrap' }}>{v.slice(0, 8)}</span> },
    { title: text.colLesson, dataIndex: 'lesson', width: 200, ellipsis: true },
    { title: text.colAction, dataIndex: 'action', width: 120, ellipsis: true },
    { title: text.colConfidence, dataIndex: 'confidence', width: 76, render: (v: number) => v.toFixed(2) },
    {
      title: text.col_hit,
      key: 'outcome',
      width: 150,
      render: (_: unknown, record: ExperienceEntry) => (
        <Space size={4} style={{ whiteSpace: 'nowrap' }}>
          <span>{(text.hit_n || '命中{n}').replace('{n}', String(record.hit_count ?? 0))}</span>
          <Tag color="green" style={{ marginRight: 0 }}>✓{record.success_count ?? 0}</Tag>
          <Tag color="red" style={{ marginRight: 0 }}>✗{record.fail_count ?? 0}</Tag>
        </Space>
      ),
    },
    {
      title: text.colStatus,
      dataIndex: 'status',
      width: 80,
      render: (value: string) => (
        <Tag color={value === 'active' ? 'green' : value === 'shadow' ? 'blue' : 'default'}>
          {/* 中文界面显示中文状态名（试用期/生效中/已否决），英文界面保留英文枚举 */}
          {(text as { statusLabels?: Record<string, string> }).statusLabels?.[value] ?? value}
        </Tag>
      ),
    },
    { title: text.colNote, dataIndex: 'human_note', width: 64, ellipsis: true, render: (value: string | null) => value || '—' },
    {
      title: text.colActions,
      width: 200,
      render: (_: unknown, record: ExperienceEntry) => (
        <Space>
          <Button size="small" icon={<EyeOutlined />} onClick={() => setPreviewEntry(record)}>
            {text.preview}
          </Button>
          {record.status === 'active' && (
            <Popconfirm title={text.retireConfirm} onConfirm={() => retire(record)}>
              <Button size="small" danger icon={<StopOutlined />}>
                {text.retire}
              </Button>
            </Popconfirm>
          )}
          <Popconfirm title={text.delete_entry_confirm} onConfirm={() => deleteEntry(record)}>
            <Button size="small" danger icon={<DeleteOutlined />}>
              {text.delete}
            </Button>
          </Popconfirm>
          <Button
            size="small"
            onClick={() => {
              setNoteTarget(record.id)
              setNoteText(record.human_note || '')
            }}
          >
            {text.note}
          </Button>
        </Space>
      ),
    },
  ]

  return (
    <>
      <Card
        title={text.kb_title}
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={load}>
              {text.refresh}
            </Button>
            <Button icon={<PlusOutlined />} onClick={() => setKbModalOpen(true)}>
              {text.new_kb}
            </Button>
            {/* 2026-12-24 用户裁定重设计：发布入口收拢到右上角，行操作不再放发布/下线；
                管理 API 跳转 API 市场（发令牌/上下线都在市场做） */}
            <Button icon={<ApiOutlined />} onClick={() => navigate('/api-marketplace')}>
              {text.kb_manage_api}
            </Button>
            <Button icon={<ApiOutlined />} type="primary" onClick={() => openPublish()}>
              {text.kb_publish_header}
            </Button>
          </Space>
        }
        style={{ marginBottom: 16 }}
      >
        <Table
          rowKey="id"
          size="small"
          loading={loading}
          dataSource={kbs.filter((kb) => !systemKbIds.has(String(kb.id)))}
          pagination={kbs.length > 8 ? { pageSize: 8 } : false}
          locale={{ emptyText: text.empty_kbs }}
          columns={[
            {
              title: text.colName,
              dataIndex: 'name',
              render: (value: string, record: Record<string, unknown>) => {
                // 发布参与（2026-12-24 用户反馈补盲区）：单库或组合任一已发布即打标；
                // 悬停列出的条目名（组合参与的附「组合」后缀）
                const participated = kbApiEntries[String(record.id)] || []
                const publishedEntries = participated
                  .filter((item) => item.status === 'published')
                  .map((item) => ({ ...item, name: item.name || '' }))
                const tooltipTitle = publishedEntries.map((item) =>
                  item.name + (item.name.includes('+') ? `（${text.kb_combo_suffix}）` : ''),
                ).join('；')
                // 2026-12-24 用户澄清：显示该库已被发布成 API 的条目数
                const publishedCount = publishedEntries.length
                return (
                  <Space>
                    <span className="tt">{value}</span>
                    {publishedEntries.length > 0 && (
                      <Tooltip title={tooltipTitle}>
                        <Tag color="green" icon={<ApiOutlined />} style={{ marginRight: 0 }}>
                          {publishedEntries.some((item) => !item.name.includes('+'))
                            ? text.kb_api_published
                            : `${text.kb_api_published}（${text.kb_combo_suffix}）`}
                        </Tag>
                      </Tooltip>
                    )}
                    {publishedEntries.length > 0 && (
                      // 2026-12-24 用户澄清：显示该库已被发布成 API 的条目数（非调用次数）
                      <span style={{ fontSize: 11, color: 'var(--v2-dim)' }}>
                        {lang === 'zh'
                          ? `已发布 ${publishedCount} 个 API`
                          : `${publishedCount} API${publishedCount > 1 ? 's' : ''}`}
                      </span>
                    )}
                  </Space>
                )
              },
            },
            { title: text.col_desc, dataIndex: 'description', ellipsis: true, render: (v: string) => v || '—' },
            { title: text.col_doc_count, dataIndex: 'document_count', width: 80, render: (v: number) => v ?? 0 },
            {
              title: text.colActions,
              key: 'actions',
              // 2026-12-24 用户裁定重设计：发布入口收拢到右上角「发布 API」，
              // 行操作回归三按钮（编辑/文档/删除）；API 上下线与令牌在市场管理
              width: 220,
              render: (_: unknown, record: Record<string, unknown>) => {
                const isSystemKb = systemKbIds.has(String(record.id));
                return (
                <Space size={4}>
                  {/* 名称/描述统一走一个编辑按钮（用户反馈：不要两列铅笔） */}
                  <Button
                    size="small"
                    icon={<EditOutlined />}
                    onClick={() => setKbEdit({
                      id: String(record.id),
                      name: String(record.name ?? ''),
                      text: String(record.description ?? ''),
                    })}
                  >
                    {text.kbEditBtn}
                  </Button>
                  <Tooltip title={text.manage_docs}>
                    <Button
                      size="small"
                      icon={<FileTextOutlined />}
                      onClick={() => navigate(`/knowledge/${record.id}`)}
                    >
                      {text.kb_docs_short}
                    </Button>
                  </Tooltip>
                  <Popconfirm
                    title={text.kb_delete_confirm}
                    description={text.kb_delete_desc}
                    onConfirm={() => deleteKb(record)}
                    disabled={isSystemKb}
                  >
                    <Button
                      size="small"
                      danger
                      icon={<DeleteOutlined />}
                      disabled={isSystemKb}
                      title={isSystemKb ? text.system_undeletable : undefined}
                    >
                      {text.delete}
                    </Button>
                  </Popconfirm>
                </Space>
                );
              },
            },
          ] as never}
        />
        <div style={{ color: 'var(--v2-dim)', fontSize: 11.5, marginTop: 6 }}>
          {text.manage_hint}
        </div>
      </Card>
      <Card
        title={text.title}
        extra={
          <Space>
            {unboundKbs.length > 0 && (
              <Button icon={<PlusOutlined />} onClick={() => setBindModalOpen(true)}>
                {text.addBinding}
              </Button>
            )}
            <Button icon={<ReloadOutlined />} onClick={load}>
              {text.refresh}
            </Button>
          </Space>
        }
        style={{ marginBottom: 16 }}
      >
        <Table rowKey="id" size="small" columns={bindingColumns as never} dataSource={bindings} loading={loading} pagination={false} />
      </Card>
      <Card
        title={text.experienceTitle}
        extra={
          <Space>
            {selectedEntryIds.length > 0 && (
              <>
                <Button danger size="small" icon={<StopOutlined />} onClick={batchRetire}>
                  {text.batchRetire}（{selectedEntryIds.length}）
                </Button>
                <Popconfirm
                  title={(text.batch_delete_confirm || '物理删除所选 {n} 条？不可恢复。').replace('{n}', String(selectedEntryIds.length))}
                  onConfirm={batchDelete}
                >
                  <Button danger size="small" icon={<DeleteOutlined />}>
                    {(text.batch_delete_n || '批量删除（{n}）').replace('{n}', String(selectedEntryIds.length))}
                  </Button>
                </Popconfirm>
              </>
            )}
            <Button icon={<ReloadOutlined />} onClick={load}>
              {text.refresh}
            </Button>
          </Space>
        }
      >
        <Table
          rowKey="id"
          size="small"
          tableLayout="fixed"
          columns={entryColumns as never}
          dataSource={entries}
          pagination={{ pageSize: 10 }}
          rowSelection={{
            selectedRowKeys: selectedEntryIds,
            onChange: (keys) => setSelectedEntryIds(keys as string[]),
            getCheckboxProps: () => ({ disabled: false }),
          }}
        />
      </Card>
      {/* 附注走 Modal：此前渲染在页面最底部（三张表格之后），视口外
          看起来像「点击没反应」（2026-11-18 用户实测）。 */}
      <Modal
        title={text.noteTitle}
        open={noteTarget != null}
        onCancel={() => setNoteTarget(null)}
        onOk={() => {
          const entry = entries.find((item) => item.id === noteTarget)
          if (entry) saveNote(entry)
        }}
        okText={text.noteSave}
        cancelText={text.noteCancel}
        destroyOnHidden
      >
        <Input
          value={noteText}
          onChange={(event) => setNoteText(event.target.value)}
          placeholder={text.notePlaceholder}
        />
      </Modal>
      {/* 知识库名称/描述行内编辑弹窗 */}
      <Modal
        title={text.kbEditTitle}
        open={kbEdit != null}
        onCancel={() => setKbEdit(null)}
        onOk={() => void saveKb()}
        okText={text.noteSave}
        cancelText={text.noteCancel}
        confirmLoading={kbSaving}
        destroyOnHidden
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div>
            <div style={{ fontSize: 12, color: 'var(--v2-sub)', marginBottom: 4 }}>{text.colName}</div>
            <Input
              value={kbEdit?.name ?? ''}
              onChange={(event) => setKbEdit((cur) => (cur ? { ...cur, name: event.target.value } : cur))}
              maxLength={128}
            />
          </div>
          <div>
            <div style={{ fontSize: 12, color: 'var(--v2-sub)', marginBottom: 4 }}>{text.col_desc}</div>
            <Input.TextArea
              value={kbEdit?.text ?? ''}
              onChange={(event) => setKbEdit((cur) => (cur ? { ...cur, text: event.target.value } : cur))}
              placeholder={text.descEditPlaceholder}
              rows={3}
              maxLength={500}
              showCount
            />
          </div>
        </div>
      </Modal>
      <Modal
        title={text.kb_modal_title}
        open={kbModalOpen}
        onCancel={() => setKbModalOpen(false)}
        onOk={() => kbForm.submit()}
        okText={text.create}
        cancelText={text.cancel}
        destroyOnHidden
      >
        <Form form={kbForm} layout="vertical" onFinish={createKb} autoComplete="off">
          <Form.Item name="name" label={text.name_label} rules={[{ required: true, message: text.name_rule }]}>
            <Input maxLength={128} placeholder={text.name_placeholder} />
          </Form.Item>
          <Form.Item name="description" label={text.desc_label}>
            <Input.TextArea rows={3} maxLength={500} placeholder={text.desc_placeholder} />
          </Form.Item>
        </Form>
      </Modal>
      <Modal
        title={text.addBinding}
        open={bindModalOpen}
        onCancel={() => setBindModalOpen(false)}
        onOk={() => {
          const kbId = bindForm.getFieldValue('kb_id')
          if (kbId) createBinding(kbId)
          setBindModalOpen(false)
        }}
        okText={text.addBinding}
        cancelText={t.common.cancel}
        destroyOnHidden
      >
        <Form form={bindForm} layout="vertical" autoComplete="off">
          <Form.Item name="kb_id" label={text.choose_kb} rules={[{ required: true, message: text.choose_kb_rule }]}>
            <Select
              placeholder={text.choose_unbound_kb}
              options={unboundKbs.map((kb) => ({ value: kb.id as string, label: String(kb.name ?? kb.id) }))}
              optionFilterProp="label"
              showSearch
            />
          </Form.Item>
          <div style={{ color: 'var(--v2-dim)', fontSize: 12 }}>
            {text.bind_hint}
          </div>
        </Form>
      </Modal>
      <Modal
        title={editingBinding?.is_system ? text.edit_binding_system : text.editBinding}
        open={!!editingBinding}
        onCancel={() => setEditingBinding(null)}
        onOk={() => editForm.submit()}
        okText={text.save}
        cancelText={text.cancel}
        destroyOnHidden
      >
        <Form form={editForm} layout="vertical" onFinish={saveBindingEdit} autoComplete="off">
          {editingBinding?.is_system && (
            <Alert
              type="info"
              showIcon
              style={{ marginBottom: 12 }}
              message={text.system_locked}
              description={text.system_locked_desc}
            />
          )}
          <Form.Item name="enabled" label={text.colEnabled} valuePropName="checked">
            <Switch disabled={!!editingBinding?.is_system} />
          </Form.Item>
          <Form.Item name="scope_projects" label={text.scope_projects}>
            <Select
              mode="multiple"
              placeholder={text.choose_projects}
              options={projects.map((p) => ({ value: p.id, label: p.name ?? p.id }))}
              optionFilterProp="label"
              showSearch
              disabled={!!editingBinding?.is_system}
            />
          </Form.Item>
          <Form.Item name="scope_chat" label={text.scope_chat} valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="scope_agent_s1" label={text.scope_agent_s1} valuePropName="checked">
            <Switch />
          </Form.Item>
          <Form.Item name="retrieval_top_k" label={text.top_k_label}>
            <InputNumber min={1} max={20} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="retrieval_trigger" label={text.trigger_label}>
            <Select options={[{ value: 'auto', label: text.trigger_auto }, { value: 'explicit', label: text.trigger_explicit }]} />
          </Form.Item>
          <Form.Item name="sync_receive_experience" label={text.sync_receive} valuePropName="checked">
            <Switch disabled={!!editingBinding?.is_system} />
          </Form.Item>
          <Form.Item
            name="sync_experience_min_confidence"
            label={editingBinding?.is_system ? text.conf_floor_system : text.conf_floor}
          >
            <InputNumber min={0} max={1} step={0.05} style={{ width: '100%' }} />
          </Form.Item>
        </Form>
      </Modal>
      <Drawer
        title={text.previewTitle}
        open={!!previewEntry}
        onClose={() => setPreviewEntry(null)}
        width={520}
      >
        {previewEntry && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, fontSize: 13, lineHeight: 1.8 }}>
            <div><Tag color={previewEntry.status === 'active' ? 'green' : previewEntry.status === 'shadow' ? 'blue' : 'default'}>{(text as { statusLabels?: Record<string, string> }).statusLabels?.[previewEntry.status] ?? previewEntry.status}</Tag><Tag color="purple">{previewEntry.origin}</Tag></div>
            <div><b>{text.preview_situation}</b><div>{previewEntry.situation}</div></div>
            <div><b>{text.preview_lesson}</b><div>{previewEntry.lesson}</div></div>
            <div><b>{text.preview_action}</b><div>{previewEntry.action}</div></div>
            <div><b>{text.colConfidence}</b><div>{previewEntry.confidence.toFixed(2)}{previewEntry.hit_count ? ` · ${(text.hit_n || '命中{n}').replace('{n}', String(previewEntry.hit_count))}` : ''}</div></div>
            {(previewEntry.source_tasks ?? []).length > 0 && (
              <div><b>{text.source_tasks}</b><div>{previewEntry.source_tasks.map((t) => String(t).slice(0, 8)).join('、')}</div></div>
            )}
            {previewEntry.human_note && <div><b>{text.note}</b><div>{previewEntry.human_note}</div></div>}
          </div>
        )}
      </Drawer>
      {/* 发布为 API 弹窗（2026-12-23）：多选知识库联合 + 大模型档案绑定 */}
      <Modal
        title={text.kb_publish_api}
        open={publishOpen}
        onCancel={() => setPublishOpen(false)}
        onOk={() => void submitPublish()}
        okText={text.kb_publish_short}
        cancelText={t.common.cancel}
        confirmLoading={publishBusy}
        okButtonProps={{ disabled: publishKbIds.length === 0 }}
        destroyOnHidden
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div>
            <div style={{ fontSize: 12, color: 'var(--v2-sub)', marginBottom: 4 }}>
              {text.colName}（{text.kb_publish_multi_hint}）
            </div>
            <Select
              mode="multiple"
              style={{ width: '100%' }}
              value={publishKbIds}
              onChange={(value: string[]) => {
                setPublishKbIds(value)
                // 所选组合已有条目 → 回显它的当前绑定
                applyExistingBinding(value)
              }}
              options={kbs.map((kb) => ({ value: String(kb.id), label: String(kb.name ?? kb.id) }))}
              optionFilterProp="label"
              showSearch
              maxCount={10}
              placeholder={text.choose_kb}
            />
          </div>
          {publishLoadedFrom && (
            <Alert
              type="info"
              showIcon
              data-testid="kb-publish-loaded"
              message={lang === 'zh'
                ? `已载入「${publishLoadedFrom}」的当前绑定（模型、生成参数、技能）。再次发布会按本弹窗的配置覆盖它。`
                : `Loaded the current binding of "${publishLoadedFrom}" (model, generation params, skills). Publishing again overwrites it with this dialog.`}
            />
          )}
          <div>
            <div style={{ fontSize: 12, color: 'var(--v2-sub)', marginBottom: 4 }}>
              {text.kb_publish_model_label}（{text.kb_publish_model_hint}）
            </div>
            <Select
              style={{ width: '100%' }}
              allowClear
              value={publishProfileId}
              onChange={(value: string | undefined) => setPublishProfileId(value)}
              options={profiles.map((profile) => ({
                value: profile.id,
                // 展示口径（2026-12-24 用户反馈）：「供应商·模型名称」，不用档案显示名
                label: profileModelLabel(profile),
              }))}
              optionFilterProp="label"
              showSearch
              placeholder={text.kb_publish_model_placeholder}
            />
          </div>
          <div>
            <div style={{ fontSize: 12, color: 'var(--v2-sub)', marginBottom: 4 }}>
              {text.kb_publish_skill_label}（{text.kb_publish_skill_hint}）
            </div>
            <Select
              mode="multiple"
              style={{ width: '100%' }}
              allowClear
              value={publishSkillIds}
              onChange={(value: string[]) => setPublishSkillIds(value)}
              options={skillOptions.map((skill) => ({ value: String(skill.id), label: String(skill.name ?? skill.id) }))}
              optionFilterProp="label"
              showSearch
              maxCount={5}
              placeholder={text.kb_publish_skill_placeholder}
            />
          </div>
          <Alert type="info" showIcon message={text.kb_publish_hint} />
          <div>
            <div style={{ fontSize: 12, color: 'var(--v2-sub)', marginBottom: 4 }}>
              {text.kb_publish_gen_label}（{text.kb_publish_gen_hint}）
            </div>
            <Space wrap size={8}>
              <Tooltip title={text.kb_publish_thinking_hint}>
                <Select
                  style={{ width: 170 }}
                  allowClear
                  value={publishThinking}
                  onChange={(value: string | undefined) => setPublishThinking(value)}
                  placeholder={text.kb_publish_thinking_placeholder}
                  options={[
                    { value: 'disabled', label: text.kb_thinking_disabled },
                    { value: 'low', label: text.kb_thinking_low },
                    { value: 'medium', label: text.kb_thinking_medium },
                    { value: 'high', label: text.kb_thinking_high },
                    { value: 'max', label: text.kb_thinking_max },
                  ]}
                />
              </Tooltip>
              <Tooltip title={text.kb_publish_temp}>
                <InputNumber
                  style={{ width: 130 }}
                  min={0}
                  max={2}
                  step={0.1}
                  value={publishTemperature}
                  onChange={(value) => setPublishTemperature(value ?? undefined)}
                  placeholder={`缺省 ${publishTemperatureDefault}`}
                />
              </Tooltip>
              <Tooltip title={text.kb_publish_maxtok}>
                <InputNumber
                  style={{ width: 150 }}
                  min={64}
                  max={32000}
                  step={100}
                  value={publishMaxTokens}
                  onChange={(value) => setPublishMaxTokens(value ?? undefined)}
                  placeholder="缺省 2000"
                />
              </Tooltip>
            </Space>
          </div>
        </div>
      </Modal>
    </>
  )
}
