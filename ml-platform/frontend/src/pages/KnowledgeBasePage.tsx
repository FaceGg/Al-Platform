import { useEffect, useState } from "react";
import { Card, Row, Col, Button, Modal, Form, Input, message, Typography, Tag } from "antd";
import { PlusOutlined, DeleteOutlined, BookOutlined, ApiOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import apiClient, { formatApiError } from "../api/client";
import AppLayout from "../components/AppLayout";
import PageHeading from "../components/PageHeading";
import { useI18n } from "../i18n";

const { Text, Paragraph } = Typography;

export default function KnowledgeBasePage() {
  const navigate = useNavigate();
  const { t, lang } = useI18n();
  const [bases, setBases] = useState<any[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();
  // 发布为 API（2026-12-23）：kb_id → 对话 API 条目状态（published/offline）
  const [apiStatus, setApiStatus] = useState<Record<string, string>>({});

  const load = () => {
    setLoading(true);
    Promise.all([
      apiClient.get("/knowledge/bases"),
      apiClient.get("/platform/apis").catch(() => null),
    ])
      .then(([res, market]: any[]) => {
        setBases(res.data.items || res.data || []);
        const entries: any[] = market?.data?.items || (Array.isArray(market?.data) ? market.data : []);
        const next: Record<string, string> = {};
        for (const a of entries) {
          if (a.source_kind === "chat" && a.source_id) next[a.source_id] = a.status;
        }
        setApiStatus(next);
      })
      .catch(() => message.error(t.common.error))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const togglePublish = async (kb: any, publish: boolean) => {
    try {
      await apiClient.post(`/platform/apis/publish/chat/${kb.id}${publish ? "" : "/offline"}`);
      if (publish) {
        message.success(t.knowledge.publish_api_ok || (lang === "zh" ? "已发布到 API 市场" : "Published"));
      } else {
        message.success(t.knowledge.unpublish_api_ok || (lang === "zh" ? "已下线" : "Offline"));
      }
      load();
    } catch (e: any) {
      message.error(e.response?.data?.detail?.message || e.response?.data?.detail || formatApiError(e, t.common.error));
    }
  };

  const deleteBase = (id: string, name: string) => {
    Modal.confirm({
      title: t.knowledge.delete_kb + " " + name + "?",
      content: t.knowledge.delete_kb_desc,
      okText: t.common.confirm,
      okType: "danger",
      cancelText: t.common.cancel,
      onOk: async () => {
        try {
          await apiClient.delete("/knowledge/bases/" + id);
          message.success(t.common.success);
          load();
        } catch (e: any) {
          message.error(e.response?.data?.detail || t.common.error);
        }
      },
    });
  };

  const createBase = async (values: any) => {
    try {
      const response = await apiClient.post("/knowledge/bases", values);
      message.success(t.common.success);
      setModalOpen(false);
      form.resetFields();
      if (response.data?.id) {
        navigate("/knowledge/" + response.data.id);
      } else {
        load();
      }
    } catch (e: any) {
      message.error(e.response?.data?.detail || t.common.error);
    }
  };

  return (
    <AppLayout>
      <PageHeading
        section="agent"
        title={t.knowledge.title}
        actions={(
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>
            {t.knowledge.create}
          </Button>
        )}
      />
      <Row gutter={[16, 16]}>
        {bases.map((kb: any) => (
          <Col xs={24} sm={12} md={8} key={kb.id}>
            <Card
              hoverable
              loading={loading}
              actions={[
                <Button type="link" key="enter" onClick={() => navigate("/knowledge/" + kb.id)}>
                  {t.common.edit}
                </Button>,
                apiStatus[kb.id] === "published" ? (
                  <Button type="link" key="api" icon={<ApiOutlined />}
                    onClick={(e) => { e.stopPropagation(); togglePublish(kb, false); }}>
                    {t.knowledge.unpublish_api}
                  </Button>
                ) : (
                  <Button type="link" key="api" icon={<ApiOutlined />}
                    onClick={(e) => { e.stopPropagation(); togglePublish(kb, true); }}>
                    {t.knowledge.publish_api}
                  </Button>
                ),
                <Button type="link" danger key="del" icon={<DeleteOutlined />}
                  onClick={(e) => { e.stopPropagation(); deleteBase(kb.id, kb.name); }}>
                  {t.common.delete}
                </Button>,
              ]}
            >
              <Card.Meta
                avatar={<BookOutlined style={{ fontSize: 24, color: "#1890ff" }} />}
                title={<a onClick={() => navigate("/knowledge/" + kb.id)}>{kb.name}</a>}
                description={
                  <div>
                    <Paragraph ellipsis={{ rows: 2 }} type="secondary">
                      {kb.description || "-"}
                    </Paragraph>
                    <Text type="secondary">{t.knowledge.doc_count}: {kb.document_count ?? 0}</Text>
                    {apiStatus[kb.id] === "published" && (
                      <div style={{ marginTop: 4 }}>
                        <Tag color="green" icon={<ApiOutlined />}>{t.knowledge.api_published}</Tag>
                      </div>
                    )}
                  </div>
                }
              />
            </Card>
          </Col>
        ))}
        {!loading && bases.length === 0 && (
          <Col span={24}>
            <Card><Text type="secondary">{t.common.loading}</Text></Card>
          </Col>
        )}
      </Row>
      <Modal title={t.knowledge.create} open={modalOpen} onCancel={() => setModalOpen(false)} onOk={() => form.submit()}>
        <Form form={form} onFinish={createBase} layout="vertical" autoComplete="off">
          <Form.Item name="name" label={t.knowledge.name} rules={[{ required: true }]}>
            <Input placeholder={t.knowledge.name} />
          </Form.Item>
          <Form.Item name="description" label={t.knowledge.desc}>
            <Input.TextArea rows={3} />
          </Form.Item>
        </Form>
      </Modal>
    </AppLayout>
  );
}
