import { useEffect, useState } from "react";
import {
  App as AntApp, Card, Table, Button, Upload, Select, Space, Modal, Tag, Form, Input, Segmented
} from "antd";
import {
  UploadOutlined, DownloadOutlined, EyeOutlined, ImportOutlined, ExportOutlined, TagsOutlined, ProfileOutlined
} from "@ant-design/icons";
import { useNavigate, useSearchParams } from "react-router-dom";
import apiClient from "../api/client";
import { getDatasetPreview, listDatasets } from "../api/datasets";
import { acceptReturnBatch, diffReturnBatch, listReturnBatches, returnReturnBatch, type ReturnBatch, type ReturnDiffRow } from "../api/annotationReturns";
import AppLayout from "../components/AppLayout";
import V2PageFrame from "../components/V2PageFrame";
import DeleteConfirmation from "../components/DeleteConfirmation";
import TableRowAction from "../components/TableRowAction";
import ReturnBatchList from "../components/ReturnBatchList";
import { useI18n } from "../i18n";
import { formatLocalTime } from "../utils/time";

function datasetErrorMessage(error: any, fallback: string): string {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail?.code === "DATASET_IN_USE") {
    return `该文件正在被标注任务使用，无法删除（任务状态：${detail.task_status || "未知"}）。请先结束或删除任务后再试。`;
  }
  if (detail?.message) return detail.message;
  if (detail?.code === "DATA_IMMUTABLE_ARTIFACT") {
    return "该文件已被数据版本引用，不能删除。请先删除或归档相关数据版本。";
  }
  return fallback;
}

export default function DataManagePage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { message } = AntApp.useApp();
  const { t } = useI18n();
  const [projects, setProjects] = useState<any[]>([]);
  const [selectedProject, setSelectedProject] = useState<string | null>(searchParams.get("projectId"));
  const [datasets, setDatasets] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  // 数据栏目：regular=常规数据（上传/导入/回传的源数据）；agent=智能体特征表
  // （智能体任务 S3 每轮落盘的 S2 特征产物，专列展示不与常规数据混排——
  // 用户裁定 2026-12-08）。复用选数据（AutoMLPage 下拉）不受分栏影响。
  const [dataView, setDataView] = useState<"regular" | "agent">("regular");
  const [previewData, setPreviewData] = useState<{ columns: string[]; rows: any[][]; totalColumns?: number } | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [metaTarget, setMetaTarget] = useState<any | null>(null);
  const [metaForm] = Form.useForm();
  const [uploading, setUploading] = useState(false);
  const [uploadPercent, setUploadPercent] = useState(0);
  const [returnBatches, setReturnBatches] = useState<ReturnBatch[]>([]);
  const [returnBatchesLoading, setReturnBatchesLoading] = useState(false);
  const [returnDiff, setReturnDiff] = useState<ReturnDiffRow[]>([]);
  const [returnDiffOpen, setReturnDiffOpen] = useState(false);
  const [returnDiffLoading, setReturnDiffLoading] = useState(false);

  useEffect(() => {
    apiClient.get("/projects").then((res) => {
      setProjects(res.data.items || res.data || []);
      const requestedProject = searchParams.get("projectId");
      if (requestedProject && (res.data.items || res.data || []).some((project: any) => project.id === requestedProject)) {
        setSelectedProject(requestedProject);
      }
    }).catch(() => {});
  }, [searchParams]);

  const loadDatasets = (projectId: string | null, view: "regular" | "agent" = dataView) => {
    setLoading(true);
    listDatasets(projectId || undefined, { agentFeatures: view === "agent" })
      .then(setDatasets)
      .catch(() => message.error(t.common.error))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDatasets(selectedProject);
  }, [selectedProject]);

  const loadReturnBatches = async (projectId: string | null) => {
    if (!projectId) {
      setReturnBatches([]);
      return;
    }
    setReturnBatchesLoading(true);
    try {
      const page = await listReturnBatches(projectId);
      setReturnBatches(page.items || []);
    } catch (error) {
      setReturnBatches([]);
      message.error((error as any)?.response?.data?.detail?.message || "回传结果加载失败");
    } finally {
      setReturnBatchesLoading(false);
    }
  };

  useEffect(() => {
    void loadReturnBatches(selectedProject);
  }, [selectedProject]);

  const handleReturnDiff = async (batchId: string) => {
    setReturnDiffLoading(true);
    setReturnDiffOpen(true);
    try {
      const page = await diffReturnBatch(batchId);
      setReturnDiff(page.items || []);
    } catch (error) {
      setReturnDiff([]);
      message.error((error as any)?.response?.data?.detail?.message || "回传差异加载失败");
    } finally {
      setReturnDiffLoading(false);
    }
  };

  const handleAcceptReturn = async (batchId: string, taskRevision: number) => {
    try {
      await acceptReturnBatch(batchId, taskRevision);
      message.success("回传结果已验收");
      await loadReturnBatches(selectedProject);
      loadDatasets(selectedProject);
    } catch (error) {
      message.error((error as any)?.response?.data?.detail?.message || "回传验收失败");
    }
  };

  const handleReturnBatch = async (batchId: string, reason: string, taskRevision: number) => {
    try {
      await returnReturnBatch(batchId, { task_revision: taskRevision, reason });
      message.success("回传结果已退回");
      await loadReturnBatches(selectedProject);
    } catch (error) {
      message.error((error as any)?.response?.data?.detail?.message || "回传退回失败");
    }
  };

  const handleUpload = async (file: File) => {
    if (!selectedProject) { message.warning(t.automl.select_project); return false; }
    const formData = new FormData();
    formData.append("file", file);
    setUploading(true);
    setUploadPercent(0);
    try {
      // 大文件（数十 MB / 数十万行）上传加解析远超全局 30s 超时，单独放宽
      await apiClient.post("/projects/" + selectedProject + "/datasets/upload", formData, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 600000,
        onUploadProgress: (event) => {
          const total = event.total || file.size;
          if (total) setUploadPercent(Math.min(100, Math.round((event.loaded / total) * 100)));
        },
      });
      message.success(t.common.success);
      // reload
      loadDatasets(selectedProject);
    } catch (e: any) {
      if (e?.code === "ECONNABORTED") {
        message.error("上传超时：文件较大仍在后台处理中，请稍后在列表中确认");
      } else {
        const detail = e?.response?.data?.detail;
        const text = typeof detail === "string" ? detail : (detail?.message || detail?.code);
        message.error(text || t.common.error);
      }
    } finally {
      setUploading(false);
      setUploadPercent(0);
    }
    return false;
  };

  const handleDelete = async (dsId: string) => {
    try {
      await apiClient.delete("/datasets/" + dsId);
      message.success(t.common.success);
      setDatasets((prev) => prev.filter((d) => d.id !== dsId));
    } catch (e: any) {
      message.error(datasetErrorMessage(e, t.common.error));
    }
  };

  const handlePreview = async (dsId: string, columnCount?: number) => {
    try {
      // 28 万行全量预览曾把后端进程内存打爆（OOM），预览只需前 200 行；
      // 数千列宽表再降行数（3004 列 × 200 行 ≈ 14MB JSON）
      const wide = (columnCount ?? 0) > 100;
      const data = await getDatasetPreview(dsId, { limit: wide ? 20 : 200 });
      const allColumns = data.columns || [];
      // 宽表（数千列）全量渲染会冻死页面：只展示前 50 列
      const columns = allColumns.slice(0, 50);
      const rows = Array.isArray(data.preview)
        ? data.preview.map((row: Record<string, unknown>) => columns.map((column: string) => row[column]))
        : data.rows || [];
      setPreviewData({ columns, rows, totalColumns: allColumns.length });
      setPreviewOpen(true);
    } catch (e: any) {
      message.error(e.response?.data?.detail || t.common.error);
    }
  };

  const handleDownload = async (dsId: string) => {
    try {
      const response = await apiClient.get("/datasets/" + dsId + "/export", { responseType: "blob" });
      // 优先使用后端 Content-Disposition 里的原始文件名（支持 RFC 5987 中文名）
      const disposition: string = response.headers["content-disposition"] || "";
      let filename = "dataset.csv";
      const star = disposition.match(/filename\*=utf-8''([^;]+)/i);
      if (star) {
        filename = decodeURIComponent(star[1]);
      } else {
        const plain = disposition.match(/filename="?([^";]+)"?/i);
        if (plain) filename = plain[1];
      }
      const url = URL.createObjectURL(response.data);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      message.error(e.response?.data?.detail || t.common.error);
    }
  };

  const handleExport = async () => {
    if (!selectedProject) return;
    try {
      const response = await apiClient.get("/projects/" + selectedProject + "/datasets/export", { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "datasets.zip";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (e: any) {
      message.error(e.response?.data?.detail || t.common.error);
    }
  };

  const handleAutomaticLabeling = (record: any) => {
    if (!record.project_id) {
      message.warning("请先为数据选择项目");
      return;
    }
    navigate(`/data-annotation?view=setup&mode=automatic&projectId=${encodeURIComponent(record.project_id)}&datasetId=${encodeURIComponent(record.id)}`);
  };

  // 元数据卡保存：全空提交 = 清除卡片（后端删除即清空语义）
  const handleMetaSave = async (values: Record<string, string>) => {
    if (!metaTarget) return;
    try {
      await apiClient.patch(`/datasets/${metaTarget.id}/meta`, values);
      message.success("数据档案已保存");
      setMetaTarget(null);
      loadDatasets(selectedProject);
    } catch (e: any) {
      message.error(e.response?.data?.detail || t.common.error);
    }
  };

  const columns = [
    { title: t.data.filename, dataIndex: "name", key: "name", ellipsis: true },
    { title: t.data.project, dataIndex: "project_name", key: "project_name", ellipsis: true,
      render: (value: string | null) => value || "-" },
    { title: t.data.format, dataIndex: "format", key: "format", width: 80,
      render: (v: string) => <Tag>{v || "csv"}</Tag> },
    { title: t.data.size, dataIndex: "file_size", key: "size",
      render: (v: number) => v ? (v / 1024).toFixed(1) + " KB" : "-" },
    { title: t.data.rows, dataIndex: "row_count", key: "rows", width: 80,
      render: (v: number | null) => v == null ? "-" : v.toLocaleString() },
    { title: "列数", dataIndex: "column_count", key: "column_count", width: 80,
      render: (v: number | null) => v == null ? "-" : v.toLocaleString() },
    { title: t.model.created, dataIndex: "created_at", key: "created_at", width: 160,
      render: (v: string | null) => formatLocalTime(v, true) },
    {
      title: t.model.actions, key: "actions", width: 160, fixed: "right" as const, align: "right" as const,
      render: (_: any, record: any) => (
        <div className="table-row-actions">
          {["csv", "xls", "xlsx"].includes(String(record.format || "").toLowerCase()) && record.project_id && (
            <TableRowAction label={`自动标注 ${record.name}`} icon={<TagsOutlined />} onClick={() => handleAutomaticLabeling(record)} />
          )}
          <TableRowAction label={`${t.data.preview} ${record.name}`} icon={<EyeOutlined />} onClick={() => handlePreview(record.id, record.column_count)} />
          <TableRowAction
            label={`数据档案 ${record.name}`}
            icon={<ProfileOutlined style={record.meta_card ? { color: "var(--v2-blue, #1677ff)" } : undefined} />}
            onClick={() => { setMetaTarget(record); metaForm.setFieldsValue({ source: "", purpose: "", applicable: "", note: "", ...(record.meta_card || {}) }); }}
          />
          <TableRowAction label={`${t.data.download} ${record.name}`} icon={<DownloadOutlined />} onClick={() => handleDownload(record.id)} />
          <DeleteConfirmation label={`${t.common.delete} ${record.name}`} targetName={record.name} onConfirm={() => void handleDelete(record.id)} />
        </div>
      ),
    },
  ];

  // 智能体特征表栏目专属列：溯源（产生它的轮次/任务类型/目标列）替代
  // 常规列的格式/大小；操作只留预览/下载/删除（自动标注/数据档案对
  // 特征表无意义）
  const agentColumns = [
    { title: t.data.filename, dataIndex: "name", key: "name", ellipsis: true },
    { title: t.data.project, dataIndex: "project_name", key: "project_name", ellipsis: true,
      render: (value: string | null) => value || "-" },
    { title: "轮次", key: "round", width: 70,
      render: (_: any, record: any) => record.agent_meta?.round ?? "-" },
    { title: "任务类型", key: "task_type", width: 100,
      render: (_: any, record: any) => (
        <Tag>{record.agent_meta?.task_type === "anomaly" ? "无监督" : "有监督"}</Tag>
      ) },
    { title: "目标列", key: "target_column", ellipsis: true,
      render: (_: any, record: any) => record.agent_meta?.target_column || "-" },
    { title: t.data.rows, dataIndex: "row_count", key: "rows", width: 80,
      render: (v: number | null) => v == null ? "-" : v.toLocaleString() },
    { title: "列数", dataIndex: "column_count", key: "column_count", width: 80,
      render: (v: number | null) => v == null ? "-" : v.toLocaleString() },
    { title: t.model.created, dataIndex: "created_at", key: "created_at", width: 160,
      render: (v: string | null) => formatLocalTime(v, true) },
    {
      title: t.model.actions, key: "actions", width: 140, fixed: "right" as const, align: "right" as const,
      render: (_: any, record: any) => (
        <div className="table-row-actions">
          <TableRowAction label={`${t.data.preview} ${record.name}`} icon={<EyeOutlined />} onClick={() => handlePreview(record.id, record.column_count)} />
          <TableRowAction label={`${t.data.download} ${record.name}`} icon={<DownloadOutlined />} onClick={() => handleDownload(record.id)} />
          <DeleteConfirmation label={`${t.common.delete} ${record.name}`} targetName={record.name} onConfirm={() => void handleDelete(record.id)} />
        </div>
      ),
    },
  ];

  return (
    <AppLayout>
      <V2PageFrame section="algo" navKey="data" testId="v2-data-manage">
      <div className="page-shell fade-in">
        <div className="page-header">
          <div className="page-header-copy">
            {/* 栏目切换固定在页头左侧（用户要求 2026-12-08）：视图级控制不与
                右侧操作组（项目选择/上传/导出）混排 */}
            <Segmented
              value={dataView}
              onChange={(value) => { const next = value as "regular" | "agent"; setDataView(next); loadDatasets(selectedProject, next); }}
              options={[
                { value: "regular", label: "常规数据" },
                { value: "agent", label: "智能体特征表" },
              ]}
            />
          </div>
          <Space className="page-actions" wrap>
            <Select
              placeholder={t.automl.select_project}
              style={{ width: 200 }}
              value={selectedProject}
              onChange={setSelectedProject}
              options={projects.map((p: any) => ({ value: p.id, label: p.name }))}
              allowClear
            />
            {dataView === "regular" && (
              <>
                <Upload beforeUpload={(file) => { handleUpload(file); return false; }} accept=".csv,.xls,.xlsx,.json,.parquet" maxCount={1} showUploadList={false}>
                  <Button type="primary" icon={<UploadOutlined />} loading={uploading}>
                    {uploading
                      ? (uploadPercent < 100 ? `上传中 ${uploadPercent}%` : "解析中…")
                      : t.data.upload_file}
                  </Button>
                </Upload>
                <Upload beforeUpload={(file) => { handleUpload(file); return false; }} accept=".csv,.xls,.xlsx" maxCount={99} showUploadList={false} multiple>
                  <Button icon={<ImportOutlined />} loading={uploading}>
                    {uploading
                      ? (uploadPercent < 100 ? `上传中 ${uploadPercent}%` : "解析中…")
                      : t.data.batch}
                  </Button>
                </Upload>
                <Button icon={<ExportOutlined />} onClick={handleExport}>{t.data.export}</Button>
              </>
            )}
          </Space>
        </div>
        <Card className="table-surface" variant="borderless">
          <Table
            rowKey="id"
            dataSource={datasets}
            columns={dataView === "agent" ? agentColumns : columns}
            loading={loading}
            pagination={{ pageSize: 15 }}
            locale={{ emptyText: selectedProject ? t.common.no_data : t.common.no_data }}
            scroll={{ x: "max-content" }}
          />
        </Card>
        {selectedProject && dataView === "regular" && <ReturnBatchList
          items={returnBatches}
          loading={returnBatchesLoading}
          onDiff={(batchId) => { void handleReturnDiff(batchId); }}
          onAccept={(batchId, taskRevision) => { void handleAcceptReturn(batchId, taskRevision); }}
          onReturn={(batchId, reason, taskRevision) => { void handleReturnBatch(batchId, reason, taskRevision); }}
        />}
      </div>
      <Modal
        title={t.data.preview}
        open={previewOpen}
        onCancel={() => setPreviewOpen(false)}
        footer={null}
        width={800}
      >
        {previewData && (
          <div>
            <p style={{ margin: "0 0 8px", color: "rgba(0,0,0,0.45)", fontSize: 12 }}>
              共 {previewData.rows.length} 行{previewData.rows.length >= 500 ? "（数据量较大，请滚动查看）" : ""}
              {(previewData.totalColumns ?? 0) > previewData.columns.length && (
                <div style={{ color: "var(--v2-dim, #999)", fontSize: 12 }}>
                  宽表共 {previewData.totalColumns} 列，预览仅展示前 {previewData.columns.length} 列
                </div>
              )}
            </p>
            <div style={{ overflowX: "auto", maxHeight: "60vh", overflowY: "auto" }}>
              <table className="dataset-preview-table" style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
                <thead>
                  <tr>
                    {previewData.columns.map((col: string, i: number) => (
                      <th key={i} style={{ padding: "6px 8px", textAlign: "left" }}>
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {previewData.rows.map((row: any[], ri: number) => (
                    <tr key={ri}>
                      {row.map((cell: any, ci: number) => (
                        <td key={ci} style={{ padding: "4px 8px", maxWidth: 200, overflow: "hidden", whiteSpace: "nowrap", textOverflow: "ellipsis" }}>
                          {String(cell ?? "")}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>
      <Modal
        title={metaTarget ? `数据档案 · ${metaTarget.name}` : "数据档案"}
        open={!!metaTarget}
        onCancel={() => setMetaTarget(null)}
        onOk={() => metaForm.submit()}
        okText="保存"
        cancelText="取消"
        destroyOnHidden
      >
        <Form form={metaForm} layout="vertical" onFinish={handleMetaSave} autoComplete="off">
          <Form.Item name="source" label="数据来源" rules={[{ max: 500, message: "最长 500 字" }]}>
            <Input placeholder="如：产线采集系统导出 / 试验台架 / 供应商提供" />
          </Form.Item>
          <Form.Item name="purpose" label="用途说明" rules={[{ max: 1000, message: "最长 1000 字" }]}>
            <Input.TextArea rows={2} placeholder="这份数据用于什么任务，如：点焊故障检测建模训练" />
          </Form.Item>
          <Form.Item name="applicable" label="适用条件" rules={[{ max: 500, message: "最长 500 字" }]}>
            <Input placeholder="适用车型 / 工位 / 工况 / 时间段等边界" />
          </Form.Item>
          <Form.Item name="note" label="备注" rules={[{ max: 2000, message: "最长 2000 字" }]}>
            <Input.TextArea rows={3} placeholder="标签依据、版本说明等补充信息" />
          </Form.Item>
          <div style={{ color: "var(--v2-dim, #999)", fontSize: 12 }}>
            描述业务边界（来源/用途/适用条件），技术画像（行数/列/schema）由平台自动生成。全部留空保存即清除档案。
          </div>
        </Form>
      </Modal>
      <Modal
        title="回传差异"
        open={returnDiffOpen}
        onCancel={() => setReturnDiffOpen(false)}
        footer={null}
        width={900}
      >
        {returnDiffLoading ? <div role="status">正在加载差异…</div> : returnDiff.length === 0 ? <p>暂无差异</p> : <div style={{ overflowX: "auto" }}>
          <table className="dataset-preview-table" style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
            <thead><tr><th>样本</th><th>源数据</th><th>标签</th></tr></thead>
            <tbody>{returnDiff.map((row) => <tr key={row.sample_id}><td>{row.sample_id}</td><td><pre>{JSON.stringify(row.source_values, null, 2)}</pre></td><td><pre>{JSON.stringify(row.label_values, null, 2)}</pre></td></tr>)}</tbody>
          </table>
        </div>}
      </Modal>
      </V2PageFrame>
    </AppLayout>
  );
}
