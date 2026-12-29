import { useEffect, useMemo, useState } from "react";
import { Button, Input, message, Modal, Popconfirm, Segmented, Select, Space, Table, Tag } from "antd";
import { CopyOutlined, DeleteOutlined, PlusOutlined, ReloadOutlined } from "@ant-design/icons";
import { useI18n } from "../i18n";
import AppLayout from "../components/AppLayout";
import PageHeading from "../components/PageHeading";
import {
  PROMPT_STAGES,
  type PromptTemplate,
  createPromptTemplate,
  deletePromptTemplate,
  listPromptTemplates,
  promptStageLabel,
  usePromptTemplate,
} from "../api/promptTemplates";
import { formatApiError } from "../api/client";

/**
 * 提示词模板页（§11.4）：向导中「存为模板」沉淀的提示词在此管理——
 * 与经验库刻意分离（经验=系统蒸馏的客观教训；模板=用户主观意图）。
 * 2026-12-29 用户反馈「按阶段区分，混在一起不便观看」：改 Segmented 分栏
 * （全部/分析/特征/建模/评审，带数量；样式对齐数据管理页分栏），一次拉
 * 全量前端过滤；阶段列与新建弹窗同步改用共享中文阶段标签（此前显示英文
 * 原始值）。
 */

const STAGE_TAG_COLORS: Record<string, string> = {
  analysis: "blue",
  feature: "green",
  modeling: "orange",
  evaluation: "purple",
  chat: "cyan",
};

export default function PromptTemplatesPage() {
  const { t, lang } = useI18n();
  const zh = lang === "zh";
  const text = t.ptpl;
  const [items, setItems] = useState<PromptTemplate[]>([]);
  const [loading, setLoading] = useState(false);
  const [activeStage, setActiveStage] = useState<string>("");
  const [modalOpen, setModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState("");
  const [stage, setStage] = useState<string>("analysis");
  const [content, setContent] = useState("");

  const load = () => {
    setLoading(true);
    // 全量拉取前端按 Tab 过滤：Tab 上能显示各阶段数量，且切 Tab 零请求。
    listPromptTemplates()
      .then((all) => setItems(Array.isArray(all) ? all : []))
      .catch((error) => message.error(formatApiError(error, text.loadFailed)))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const visible = useMemo(
    () => (activeStage ? items.filter((item) => item.stage === activeStage) : items),
    [items, activeStage],
  );

  const stageCount = (value: string) => items.filter((item) => item.stage === value).length;

  const submit = async () => {
    if (!name.trim() || !content.trim()) return;
    setSaving(true);
    try {
      await createPromptTemplate({ name: name.trim(), stage, content: content.trim() });
      message.success(text.createOk);
      setModalOpen(false);
      setName("");
      setContent("");
      load();
    } catch (error) {
      message.error(formatApiError(error, text.createFailed));
    } finally {
      setSaving(false);
    }
  };

  const use = async (template: PromptTemplate) => {
    try {
      await usePromptTemplate(template.id);
      try {
        await navigator.clipboard.writeText(template.content);
        message.success(text.useOk);
      } catch {
        message.info(text.copyFailFallback);
      }
      load();
    } catch (error) {
      message.error(formatApiError(error, text.useFailed));
    }
  };

  const remove = async (template: PromptTemplate) => {
    try {
      await deletePromptTemplate(template.id);
      message.success(text.deleteOk);
      load();
    } catch {
      message.error(text.loadFailed);
    }
  };

  const columns = [
    { title: text.colName, dataIndex: "name" },
    {
      title: text.colStage,
      dataIndex: "stage",
      width: 110,
      render: (value: string) => <Tag color={STAGE_TAG_COLORS[value] ?? "default"}>{promptStageLabel(value, zh)}</Tag>,
    },
    {
      title: text.colContent,
      dataIndex: "content",
      ellipsis: true,
    },
    { title: text.colUsage, dataIndex: "usage_count", width: 110 },
    {
      title: text.colActions,
      width: 200,
      render: (_: unknown, record: PromptTemplate) => (
        <Space>
          <Button size="small" icon={<CopyOutlined />} onClick={() => void use(record)}>
            {text.use}
          </Button>
          <Popconfirm title={text.deleteConfirm} onConfirm={() => void remove(record)}>
            <Button size="small" danger icon={<DeleteOutlined />}>
              {text.del}
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <AppLayout>
      <PageHeading section="agent" navKey="prompt_templates" />
      {/* 平台 v2 惯例：内容平铺不套 Card（与审批中心/数据标注等页一致，2026-12-29 用户反馈对齐样式）；
          阶段切换用 Segmented 分栏（2026-12-29 用户指名对齐数据管理页「常规数据/智能体特征表」样式）；
          分栏与操作按钮同置一条工具条不分离、再接表格面板（2026-12-29 用户反馈「不要和下面的
          表格分离」「字体大一点」），布局同数据管理页工具条。 */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
          flexWrap: "wrap",
          border: "1px solid var(--v2-line)",
          borderRadius: 12,
          padding: "10px 12px",
          marginBottom: 14,
        }}
      >
        <Segmented
          value={activeStage || "_all"}
          onChange={(value) => setActiveStage(value === "_all" ? "" : (value as string))}
          options={[
            { value: "_all", label: `${text.tabAll} (${items.length})` },
            ...PROMPT_STAGES.map((value) => ({
              value,
              label: `${promptStageLabel(value, zh)} (${stageCount(value)})`,
            })),
          ]}
          style={{ fontSize: 15 }}
        />
        <Space wrap>
          <Button icon={<ReloadOutlined />} onClick={load}>
            {text.refresh}
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            {text.create}
          </Button>
        </Space>
      </div>
      <Table rowKey="id" columns={columns as never} dataSource={visible} loading={loading} pagination={{ pageSize: 10 }} />
      <Modal
        title={text.create}
        open={modalOpen}
        onOk={() => void submit()}
        onCancel={() => setModalOpen(false)}
        confirmLoading={saving}
        okText={text.save}
        cancelText={text.cancel}
      >
        <Space direction="vertical" style={{ width: "100%" }} size="middle">
          <Input placeholder={text.namePlaceholder} value={name} onChange={(event) => setName(event.target.value)} />
          <Select
            style={{ width: "100%" }}
            value={stage}
            onChange={setStage}
            options={PROMPT_STAGES.map((value) => ({ value, label: promptStageLabel(value, zh) }))}
          />
          <Input.TextArea
            rows={4}
            placeholder={text.contentPlaceholder}
            value={content}
            onChange={(event) => setContent(event.target.value)}
          />
        </Space>
      </Modal>
    </AppLayout>
  );
}
