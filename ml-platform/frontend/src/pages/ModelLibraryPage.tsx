import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Alert, Button, Descriptions, Drawer, Empty, Form, Input, Modal, Progress,
  Select, Space, Table, Tabs, Tag, Typography, Upload, message,
} from "antd";
import {
  CheckOutlined, CloudServerOutlined, DownloadOutlined, EyeOutlined, InfoCircleOutlined, KeyOutlined,
  PauseCircleOutlined, PlayCircleOutlined, PlusOutlined, ReloadOutlined, SafetyCertificateOutlined,
  RollbackOutlined, StopOutlined, SyncOutlined,
} from "@ant-design/icons";
import apiClient, { formatApiError } from "../api/client";
import { parseBackendTime } from "../utils/time";
import {
  approveModelVersion, createDeployment, createRegisteredModel, deleteRegisteredModel, deleteDeployment,
  createInferenceApiKey, createRollout, type CreatedInferenceApiKey,
  type DeploymentRollout, type InferenceApiKey, type InferenceDeployment,
  type InferenceMetricPage, type InferenceRecord, type InferenceRequestLogPage,
  listDeployments, listInferenceApiKeys, listInferenceMetricWindow, listInferenceRequestLogs,
  getModelCard, listModelVersions, listRegisteredModels, listRollouts, type ModelCard, type ModelVersion,
  predictDeployment, type PredictionResult, type ProjectOption,
  type RegisteredModel, registerOnnxVersion, registerPlatformVersion, rejectModelVersion,
  rollbackRollout, rotateInferenceApiKey, startDeployment, stopDeployment,
  pauseRollout, resumeRollout, revokeInferenceApiKey, updateModelCardGuidance,
  exportModelCard, uploadOnnxArtifact,
} from "../api/modelRegistry";
import { createModelExport, downloadModelExport, getModelExport } from "../api/modelExports";
import { listDatasets } from "../api/datasets";
import AppLayout from "../components/AppLayout";
import V2PageFrame from "../components/V2PageFrame";
import DeleteConfirmation from "../components/DeleteConfirmation";
import TableRowAction from "../components/TableRowAction";
import FleetShardPanel from "../components/loop/FleetShardPanel";
import EvidenceOverviewDrawer from "../components/evidence/EvidenceOverviewDrawer";
import ModelTrustPanel from "../components/ModelTrustPanel";
import {
  DeviceRecalibratePanel, LabelRecalibratePanel, type AnomalyArtifactOption,
} from "../components/model/AnomalyRecalibrationPanels";
import { useI18n } from "../i18n";
import { notifyDashboardStatsChanged } from "../events/dashboardStats";

const { Text, Title } = Typography;

export default function ModelLibraryPage() {
  const { lang, t } = useI18n();
  const zh = lang === "zh";
  const copy = t.modelRegistry;
  const production = copy.production;
  const [projects, setProjects] = useState<ProjectOption[]>([]);
  const [projectId, setProjectId] = useState<string>();
  const [tab, setTab] = useState("models");
  const [models, setModels] = useState<RegisteredModel[]>([]);
  const [deployments, setDeployments] = useState<InferenceDeployment[]>([]);
  const [versions, setVersions] = useState<Record<string, ModelVersion[]>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>();
  const [registerModel, setRegisterModel] = useState<RegisteredModel>();
  const [modelOpen, setModelOpen] = useState(false);
  const [versionModel, setVersionModel] = useState<RegisteredModel>();
  const [deploymentOpen, setDeploymentOpen] = useState(false);
  const [testDeployment, setTestDeployment] = useState<InferenceDeployment>();
  const [prediction, setPrediction] = useState<PredictionResult>();
  const [testTemplate, setTestTemplate] = useState<{
    records_template: Record<string, number | string>[];
    features: { name: string; dtype: string; typical: number; reference_min: number | null; reference_max: number | null; has_baseline: boolean }[];
    context_template: { sample_key: string; batch_no: string; shift: string; collected_at: string; stations: { id: string; code: string; name: string }[] };
  } | null>(null);
  const [traceContext, setTraceContext] = useState<{ station?: string; batch_no?: string; sample_key?: string }>({});
  const [busyId, setBusyId] = useState<string>();
  const [operationsDeployment, setOperationsDeployment] = useState<InferenceDeployment>();
  const [detailDeployment, setDetailDeployment] = useState<InferenceDeployment>();
  const [libraryOptions, setLibraryOptions] = useState<{ id: string; name: string; version: string }[]>([]);
  const [rollouts, setRollouts] = useState<DeploymentRollout[]>([]);
  const [apiKeys, setApiKeys] = useState<InferenceApiKey[]>([]);
  const [metrics, setMetrics] = useState<InferenceMetricPage>();
  const [requestLogs, setRequestLogs] = useState<InferenceRequestLogPage>();
  const [modelCard, setModelCard] = useState<ModelCard>();
  const [modelCardOpen, setModelCardOpen] = useState(false);
  const [operationsLoading, setOperationsLoading] = useState(false);
  const [operationsError, setOperationsError] = useState<string>();
  const [createdKey, setCreatedKey] = useState<CreatedInferenceApiKey>();
  const [guidance, setGuidance] = useState("");
  const [rolloutBusyId, setRolloutBusyId] = useState<string>();
  const [rolloutOpen, setRolloutOpen] = useState(false);
  const [exportBusy, setExportBusy] = useState<string>();
  const [lastLogPage, setLastLogPage] = useState<number>();
  const operationsRequestRef = useRef(0);
  const [registerSource, setRegisterSource] = useState<"platform_joblib" | "onnx_artifact">("platform_joblib");
  // 异常检测重标定入口（技术方案 §3.2）：M6 标签阈值重标定 / M9 设备重标定。
  // 标注/标定数据集来自数据管理列表（artifact id 即 labeled_artifact_id）。
  const [anomalyDatasets, setAnomalyDatasets] = useState<AnomalyArtifactOption[]>([]);
  const [anomalyPanel, setAnomalyPanel] = useState<{ kind: "m6" | "m9"; version: ModelVersion } | null>(null);
  // 闭环证据总览（补齐路线 B1-12）：从版本列表打开某个版本的 12 环节与上线检查
  const [evidenceVersion, setEvidenceVersion] = useState<ModelVersion>();
  // 可信度面板（补齐路线第二批 B2-04，导航归属 §10.2「模型库——模型详情内，
  // 不新增菜单」）：版本行入口，GET trust-score 即计算并落历史
  const [trustVersion, setTrustVersion] = useState<ModelVersion>();
  const [anomalyDeploymentId, setAnomalyDeploymentId] = useState<string | null>(null);
  const [registerForm] = Form.useForm();
  const [modelForm] = Form.useForm();
  const [deploymentForm] = Form.useForm();
  const [predictionForm] = Form.useForm();
  const [rolloutForm] = Form.useForm();

  const selectedProject = projects.find((item) => item.id === projectId);
  const role = selectedProject?.project_role;
  const canRegister = role === "owner" || role === "editor";
  const canOperate = canRegister || role === "operator";

  const metricWindow = useMemo(() => {
    const until = new Date();
    const since = new Date(until.getTime() - 24 * 60 * 60 * 1000);
    return { since: since.toISOString(), until: until.toISOString() };
  }, [operationsDeployment?.id]);
  const logQuery = useMemo(() => ({ ...metricWindow, page: 1, page_size: 100 }), [metricWindow]);

  useEffect(() => {
    // 注册版本对话框打开时拉取本项目模型库条目，供「来源训练模型」下拉选择。
    // 不按 model_path 过滤：闭环重训登记的条目走 artifact 关联，path 常为空。
    if (!registerModel || !projectId) return;
    apiClient.get("/model-library", { params: { project_id: projectId, status: "completed" } })
      .then((response) => {
        const items = (response.data?.items || []) as { id: string; name: string; version: string }[];
        setLibraryOptions(items.map((item) => ({ id: item.id, name: item.name, version: item.version })));
      })
      .catch(() => setLibraryOptions([]));
  }, [registerModel, projectId]);

  useEffect(() => {
    apiClient.get("/projects").then((response) => {
      const items = Array.isArray(response.data) ? response.data : response.data?.items;
      setProjects(Array.isArray(items) ? items : []);
    }).catch((cause) => setError(formatApiError(cause, copy.loadFailed)));
  }, [copy.loadFailed]);

  const loadProject = useCallback(async (selected: string) => {
    setLoading(true);
    setError(undefined);
    try {
      const [modelItems, deploymentItems] = await Promise.all([
        listRegisteredModels(selected), listDeployments(selected),
      ]);
      setModels(modelItems);
      setDeployments(deploymentItems);
      const entries = await Promise.all(modelItems.map(async (model) => [
        model.id, await listModelVersions(model.id),
      ] as const));
      setVersions(Object.fromEntries(entries));
    } catch (cause) {
      setError(formatApiError(cause, copy.loadFailed));
      setModels([]);
      setDeployments([]);
    } finally {
      setLoading(false);
    }
  }, [copy.loadFailed]);

  useEffect(() => {
    if (projectId) void loadProject(projectId);
  }, [loadProject, projectId]);

  // 标注/标定数据集（数据管理列表）：item.id 即 artifact id，可直接作
  // labeled_artifact_id / calibration_artifact_id（按需拉取，打开面板时触发）。
  const loadAnomalyDatasets = useCallback(async () => {
    if (!projectId) return;
    try {
      const items = await listDatasets(projectId) as Array<{ id: string | number; name: string }>;
      setAnomalyDatasets((items || []).map((item) => ({
        id: String(item.id),
        name: String(item.name),
      })));
    } catch (cause) {
      message.error(formatApiError(cause, "标注数据集加载失败"));
    }
  }, [projectId]);

  // M6/M9 入口可见条件（技术方案 §3.2）：approval_status=approved 且
  // output_schema.task=anomaly。api/modelRegistry.ts 的 OutputSchema.task 已补
  // "anomaly"；此处保留局部类型断言，使页面在类型尚未补齐的分支下也能编译。
  const isAnomalyVersion = (version: ModelVersion) =>
    version.approval_status === "approved"
    && (version.output_schema as { task?: string } | undefined)?.task === "anomaly";

  // M9 需要 deployment 上下文（挂载分片）：取该版本正在服役的部署。
  const anomalyDeployments = useMemo(() => {
    if (!anomalyPanel) return [];
    return deployments.filter((item) => item.model_version_id === anomalyPanel.version.id);
  }, [anomalyPanel, deployments]);

  const openM6Panel = (version: ModelVersion) => {
    setAnomalyPanel({ kind: "m6", version });
    void loadAnomalyDatasets();
  };

  const openM9Panel = (version: ModelVersion) => {
    const related = deployments.filter((item) => item.model_version_id === version.id);
    setAnomalyDeploymentId(related[0]?.id ?? null);
    setAnomalyPanel({ kind: "m9", version });
    void loadAnomalyDatasets();
  };

  const statusLabel = (status: string) => {
    const label = copy[status as keyof typeof copy];
    return typeof label === "string" ? label : status;
  };
  const productionStatusLabel = (status: string) =>
    production.statusLabels[status as keyof typeof production.statusLabels] || statusLabel(status);
  const statusColor = (status: string) => {
    if (["approved", "running", "completed", "stable", "active"].includes(status)) return "success";
    if (["pending", "preloading", "progressing", "paused", "starting", "stopping"].includes(status)) return "processing";
    if (["rejected", "failed", "rolled_back", "revoked"].includes(status)) return "error";
    return "default";
  };

  const approvedVersions = useMemo(() => models.flatMap((model) =>
    (versions[model.id] || []).filter((version) => version.approval_status === "approved")
      .map((version) => ({ model, version }))), [models, versions]);

  const submitVersion = async () => {
    if (!registerModel) return;
    try {
      const values = await registerForm.validateFields();
      let created: ModelVersion;
      if (registerSource === "platform_joblib") {
        created = await registerPlatformVersion(registerModel.id, values.source_model_library_id.trim());
      } else {
        const uploaded = await uploadOnnxArtifact(projectId!, values.onnx_file[0].originFileObj);
        created = await registerOnnxVersion(registerModel.id, {
          source_artifact_id: uploaded.id,
          feature_schema: JSON.parse(values.feature_schema),
          output_schema: JSON.parse(values.output_schema),
        });
      }
      setVersions((current) => ({
        ...current,
        [registerModel.id]: [created, ...(current[registerModel.id] || [])],
      }));
      setModels((current) => current.map((item) => item.id === registerModel.id ? {
        ...item, latest_version: created.version_number,
        latest_approval_status: created.approval_status,
      } : item));
      setRegisterModel(undefined);
      registerForm.resetFields();
    } catch (cause) {
      if (!(cause as { errorFields?: unknown }).errorFields) message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const exportVersion = async (version: ModelVersion, exportKind: "predict" | "annotate") => {
    if (!projectId || version.approval_status !== "approved") return;
    const busyKey = `${version.id}:${exportKind}`;
    setExportBusy(busyKey);
    try {
      const created = await createModelExport(version.id, {
        model_version_id: version.id,
        export_kind: exportKind,
      });
      let current = created;
      for (let attempt = 0; attempt < 120 && !["completed", "failed"].includes(current.status); attempt += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, 500));
        current = await getModelExport(created.id);
      }
      if (current.status !== "completed") throw new Error(current.error?.code || "MODEL_EXPORT_NOT_READY");
      const blob = await downloadModelExport(current.id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `model-export-${version.version_number}-${exportKind}.zip`;
      anchor.click();
      URL.revokeObjectURL(url);
      message.success(copy.exportReady);
    } catch (cause) {
      message.error(formatApiError(cause, copy.exportFailed));
    } finally {
      setExportBusy(undefined);
    }
  };

  const submitModel = async () => {
    if (!projectId) return;
    try {
      const values = await modelForm.validateFields();
      const created = await createRegisteredModel(projectId, {
        name: values.name.trim(), description: values.description?.trim() || "",
      });
      setModels((current) => [created, ...current]);
      setVersions((current) => ({ ...current, [created.id]: [] }));
      notifyDashboardStatsChanged();
      setModelOpen(false);
      modelForm.resetFields();
    } catch (cause) {
      if (!(cause as { errorFields?: unknown }).errorFields) message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const approve = async (model: RegisteredModel, version: ModelVersion) => {
    try {
      const updated = await approveModelVersion(version.id, "");
      setVersions((current) => ({
        ...current,
        [model.id]: (current[model.id] || []).map((item) => item.id === updated.id ? updated : item),
      }));
      setModels((current) => current.map((item) => item.id === model.id ? {
        ...item, latest_approval_status: updated.approval_status,
      } : item));
    } catch (cause) {
      message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const reject = (model: RegisteredModel, version: ModelVersion) => {
    let rejectionComment = "";
    Modal.confirm({
      title: copy.reject,
      content: <Input.TextArea aria-label={copy.comment} onChange={(event) => { rejectionComment = event.target.value; }} />,
      onOk: async () => {
      const comment = rejectionComment.trim();
      if (!comment) throw new Error(copy.commentRequired);
      const updated = await rejectModelVersion(version.id, comment);
      setVersions((current) => ({ ...current, [model.id]: (current[model.id] || []).map((item) => item.id === updated.id ? updated : item) }));
      },
    });
  };

  const submitDeployment = async () => {
    if (!projectId) return;
    try {
      const values = await deploymentForm.validateFields();
      const created = await createDeployment(projectId, {
        name: values.name.trim(), model_version_id: values.model_version_id,
      });
      setDeployments((current) => [created, ...current]);
      notifyDashboardStatsChanged();
      setDeploymentOpen(false);
      deploymentForm.resetFields();
    } catch (cause) {
      if (!(cause as { errorFields?: unknown }).errorFields) message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const operate = async (deployment: InferenceDeployment, action: "start" | "stop") => {
    setBusyId(deployment.id);
    try {
      const updated = action === "start"
        ? await startDeployment(deployment.id)
        : await stopDeployment(deployment.id);
      setDeployments((current) => current.map((item) => item.id === updated.id ? updated : item));
      notifyDashboardStatsChanged();
    } catch (cause) {
      message.error(formatApiError(cause, copy.runtimeFailed));
    } finally {
      setBusyId(undefined);
    }
  };

  const submitPrediction = async () => {
    if (!testDeployment) return;
    try {
      const values = await predictionForm.validateFields();
      const parsed = JSON.parse(values.records) as unknown;
      if (!Array.isArray(parsed) || parsed.length === 0 || parsed.some((item) => !item || typeof item !== "object" || Array.isArray(item))) {
        throw new Error(copy.invalidRecords);
      }
      const contextRow = Object.fromEntries(
        Object.entries(traceContext).filter(([, value]) => value && String(value).trim()),
      ) as InferenceRecord;
      setPrediction(await predictDeployment(
        testDeployment.id,
        parsed as InferenceRecord[],
        Object.keys(contextRow).length ? contextRow : undefined,
      ));
    } catch (cause) {
      message.error(formatApiError(cause, copy.runtimeFailed));
    }
  };

  const openOperations = async (deployment: InferenceDeployment) => {
    const requestId = operationsRequestRef.current + 1;
    operationsRequestRef.current = requestId;
    setOperationsDeployment(deployment);
    setOperationsLoading(true);
    setOperationsError(undefined);
    setRollouts([]);
    setApiKeys([]);
    setMetrics(undefined);
    setRequestLogs(undefined);
    setModelCard(undefined);
    setModelCardOpen(false);
    setGuidance("");
    setLastLogPage(undefined);
    const results = await Promise.allSettled([
      listRollouts(deployment.id),
      canRegister ? listInferenceApiKeys(deployment.id) : Promise.resolve({ items: [], total: 0 }),
      listInferenceMetricWindow(deployment.id, metricWindow),
      listInferenceRequestLogs(deployment.id, logQuery),
      getModelCard(deployment.model_version_id),
    ]);
    if (requestId !== operationsRequestRef.current) return;
    const [rolloutResult, keyResult, metricResult, logResult, cardResult] = results;
    if (rolloutResult.status === "fulfilled") setRollouts(rolloutResult.value.items);
    if (keyResult.status === "fulfilled") setApiKeys(keyResult.value.items);
    if (metricResult.status === "fulfilled") setMetrics(metricResult.value);
    if (logResult.status === "fulfilled") {
      setRequestLogs(logResult.value);
      setLastLogPage(logResult.value.items.length < logResult.value.page_size ? logResult.value.page : undefined);
    }
    if (cardResult.status === "fulfilled") {
      setModelCard(cardResult.value);
      setGuidance(cardResult.value.operational_guidance || "");
    }
    const failed = results.find((result) => result.status === "rejected");
    if (failed && failed.status === "rejected") setOperationsError(formatApiError(failed.reason, copy.commandFailed));
    setOperationsLoading(false);
  };

  const loadRequestLogPage = async (page: number) => {
    if (!operationsDeployment) return;
    const requestId = operationsRequestRef.current;
    try {
      const next = await listInferenceRequestLogs(operationsDeployment.id, { ...logQuery, page });
      if (requestId !== operationsRequestRef.current) return;
      if (page > 1 && next.items.length === 0) {
        setLastLogPage(page - 1);
        return;
      }
      setRequestLogs(next);
      setLastLogPage(next.items.length < next.page_size ? next.page : undefined);
    } catch (cause) {
      if (requestId === operationsRequestRef.current) message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const operateRollout = async (rollout: DeploymentRollout, action: "pause" | "resume" | "rollback") => {
    if (!operationsDeployment) return;
    setRolloutBusyId(rollout.id);
    try {
      const updated = action === "pause"
        ? await pauseRollout(operationsDeployment.id, rollout.id, rollout.lock_version)
        : action === "resume"
          ? await resumeRollout(operationsDeployment.id, rollout.id, rollout.lock_version)
          : await rollbackRollout(operationsDeployment.id, rollout.id, rollout.lock_version);
      setRollouts((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (cause) {
      message.error(formatApiError(cause, copy.commandFailed));
    } finally {
      setRolloutBusyId(undefined);
    }
  };

  const confirmRollback = (rollout: DeploymentRollout) => {
    Modal.confirm({
      title: production.rollbackConfirmation,
      content: rollout.last_error_code || production.releaseState,
      okText: production.confirmRollback,
      cancelText: t.common.cancel,
      okButtonProps: { "aria-label": production.confirmRollback },
      onOk: () => operateRollout(rollout, "rollback"),
    });
  };

  const confirmRolloutCommand = (rollout: DeploymentRollout, action: "pause" | "resume") => {
    const isPause = action === "pause";
    Modal.confirm({
      title: isPause ? production.pauseConfirmation : production.resumeConfirmation,
      okText: isPause ? production.confirmPause : production.confirmResume,
      cancelText: t.common.cancel,
      okButtonProps: { "aria-label": isPause ? production.confirmPause : production.confirmResume },
      onOk: () => operateRollout(rollout, action),
    });
  };

  const handleCreateApiKey = async () => {
    if (!operationsDeployment) return;
    const requestId = operationsRequestRef.current;
    try {
      const created = await createInferenceApiKey(operationsDeployment.id, { scopes: ["inference.predict"] });
      if (requestId !== operationsRequestRef.current) return;
      const { plaintext: _plaintext, ...metadata } = created;
      setApiKeys((current) => [metadata, ...current]);
      setCreatedKey(created);
    } catch (cause) {
      message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const handleRotateApiKey = async (key: InferenceApiKey) => {
    if (!operationsDeployment) return;
    const requestId = operationsRequestRef.current;
    try {
      const created = await rotateInferenceApiKey(key.id);
      const { plaintext: _plaintext, ...metadata } = created;
      if (requestId !== operationsRequestRef.current) return;
      setCreatedKey(created);
      setApiKeys((current) => [
        metadata,
        ...current.map((item) => item.id === key.id ? { ...item, revoked_at: new Date().toISOString() } : item),
      ]);
      const refreshed = await listInferenceApiKeys(operationsDeployment.id);
      if (requestId !== operationsRequestRef.current) return;
      setApiKeys(refreshed.items);
    } catch (cause) {
      if (requestId === operationsRequestRef.current) {
        message.error(formatApiError(cause, copy.commandFailed));
      }
    }
  };

  const handleRevokeApiKey = async (key: InferenceApiKey) => {
    try {
      const updated = await revokeInferenceApiKey(key.id);
      setApiKeys((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (cause) {
      message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const submitRollout = async () => {
    if (!operationsDeployment) return;
    try {
      const values = await rolloutForm.validateFields();
      const created = await createRollout(operationsDeployment.id, {
        strategy: values.strategy,
        targets: [{ model_version_id: values.target_version_id, weight_bps: Number(values.target_weight) }],
      });
      setRollouts((current) => [created, ...current]);
      setRolloutOpen(false);
      rolloutForm.resetFields();
    } catch (cause) {
      if (!(cause as { errorFields?: unknown }).errorFields) message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const saveGuidance = async () => {
    if (!modelCard || !canRegister) return;
    try {
      const updated = await updateModelCardGuidance(modelCard.id, guidance);
      setModelCard(updated);
      setGuidance(updated.operational_guidance || "");
      message.success(production.guidanceUpdated);
    } catch (cause) {
      message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const downloadCard = async () => {
    if (!modelCard) return;
    try {
      const exported = await exportModelCard(modelCard.id);
      const content = typeof exported.content === "string" ? exported.content : JSON.stringify(exported, null, 2);
      if (typeof URL.createObjectURL === "function") {
        const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = `model-card-${modelCard.model_version_id}.json`;
        link.click();
        URL.revokeObjectURL(url);
      }
      message.success(production.cardExported);
    } catch (cause) {
      message.error(formatApiError(cause, copy.commandFailed));
    }
  };

  const removeModel = async (model: RegisteredModel) => {
    try {
      await deleteRegisteredModel(model.id);
      setModels((current) => current.filter((item) => item.id !== model.id));
      setVersions((current) => { const next = { ...current }; delete next[model.id]; return next; });
      notifyDashboardStatsChanged();
      message.success("注册模型已删除");
    } catch (cause) { message.error(formatApiError(cause, copy.commandFailed)); }
  };

  const removeDeployment = async (deployment: InferenceDeployment) => {
    try {
      await deleteDeployment(deployment.id);
      setDeployments((current) => current.filter((item) => item.id !== deployment.id));
      if (operationsDeployment?.id === deployment.id) setOperationsDeployment(undefined);
      notifyDashboardStatsChanged();
      message.success("推理部署已删除");
    } catch (cause) { message.error(formatApiError(cause, copy.commandFailed)); }
  };

  const modelColumns = [
    { title: copy.name, dataIndex: "name", key: "name", render: (value: string, row: RegisteredModel) => <Space direction="vertical" size={0}><Text strong>{value}</Text><Text type="secondary">{row.description}</Text></Space> },
    { title: copy.latestVersion, dataIndex: "latest_version", key: "latest_version", width: 140, render: (value: number | null) => value ? `v${value}` : "-" },
    { title: copy.status, dataIndex: "latest_approval_status", key: "status", width: 140, render: (value: string | null) => value ? <Tag color={statusColor(value)}>{statusLabel(value)}</Tag> : "-" },
    { title: t.model.actions, key: "actions", width: 140, align: "right" as const, render: (_: unknown, row: RegisteredModel) => <div className="table-row-actions">
      <TableRowAction label={`${copy.versions} ${row.name}`} icon={<EyeOutlined />} onClick={() => setVersionModel(row)} />
      {canRegister && <TableRowAction label={`${copy.registerVersion} ${row.name}`} icon={<PlusOutlined />} onClick={() => setRegisterModel(row)} />}
      {canRegister && <DeleteConfirmation label={`${copy.deleteRegisteredModel} ${row.name}`} targetName={row.name} onConfirm={() => void removeModel(row)} />}
    </div> },
  ];

  const deploymentColumns = [
    { title: copy.name, dataIndex: "name", key: "name", render: (value: string, row: InferenceDeployment) => <Space direction="vertical" size={0}><Text strong>{value}</Text>{row.last_error_code && <Text type="danger">{row.last_error_code}</Text>}</Space> },
    { title: copy.desiredState, dataIndex: "desired_state", key: "desired", width: 120, render: (value: string) => <Tag>{statusLabel(value)}</Tag> },
    { title: copy.observedState, dataIndex: "observed_state", key: "observed", width: 150, render: (value: string) => <Space direction="vertical" size={2}><Tag color={statusColor(value)}>{statusLabel(value)}</Tag>{["starting", "stopping"].includes(value) && <Progress percent={50} showInfo={false} size="small" />}</Space> },
    { title: t.model.actions, key: "actions", width: 190, align: "right" as const, render: (_: unknown, row: InferenceDeployment) => <div className="table-row-actions">
      <TableRowAction label={`${copy.deploymentInfo} ${row.name}`} icon={<InfoCircleOutlined />} onClick={() => setDetailDeployment(row)} />
      {canOperate && row.desired_state === "stopped" && <TableRowAction label={`${copy.start} ${row.name}`} icon={<PlayCircleOutlined />} loading={busyId === row.id} onClick={() => void operate(row, "start")} />}
      {canOperate && row.desired_state === "running" && <TableRowAction label={`${copy.stop} ${row.name}`} icon={<StopOutlined />} warning loading={busyId === row.id} onClick={() => void operate(row, "stop")} />}
      {canOperate && <TableRowAction label={`${copy.onlineTest} ${row.name}`} icon={<CloudServerOutlined />} disabled={row.observed_state !== "running"} onClick={() => {
        const version = Object.values(versions).flat().find((item) => item.id === row.model_version_id);
        const record = Object.fromEntries((version?.feature_schema || []).map((field) => [field.name, 0]));
        setTestDeployment(row);
        setPrediction(undefined);
        predictionForm.setFieldValue("records", JSON.stringify([record], null, 2));
        // 拉取填参模板：按训练分布基线预填典型值+参考范围+工位建议（替代全 0）
        void (async () => {
          try {
            const template = await apiClient.get(`/inference-deployments/${row.id}/test-template`);
            setTestTemplate(template.data);
            if (template.data?.records_template?.length) {
              predictionForm.setFieldValue("records", JSON.stringify(template.data.records_template, null, 2));
            }
          } catch { /* 模板不可用时退回特征清单预填 */ }
        })();
      }} />}
      <TableRowAction label={`${production.releaseOperations} ${row.name}`} icon={<SafetyCertificateOutlined />} onClick={() => void openOperations(row)} />
      {canRegister && <DeleteConfirmation label={`${copy.deleteDeployment} ${row.name}`} targetName={row.name} onConfirm={() => void removeDeployment(row)} />}
    </div> },
  ];

  const isApiKeyExpired = (key: InferenceApiKey) => {
    const expiresAt = parseBackendTime(key.expires_at);
    return expiresAt !== null && expiresAt.getTime() <= Date.now();
  };

  const rolloutColumns = [
    { title: production.releaseState, dataIndex: "state", key: "state", width: 170, render: (value: string, row: DeploymentRollout) => <Space direction="vertical" size={0}><Tag color={statusColor(value)}>{productionStatusLabel(value)}</Tag>{["pending", "preloading", "progressing", "paused"].includes(value) && <Progress percent={Math.min(100, Math.max(0, row.current_step / 100))} size="small" showInfo />}{row.last_error_code && <Text type="danger">{row.last_error_code}</Text>}</Space> },
    { title: production.targetWeights, key: "targets", render: (_: unknown, row: DeploymentRollout) => row.targets?.map((target) => `${target.model_version_id}: ${target.weight_bps / 100}%`).join(", ") || "-" },
    { title: t.model.actions, key: "actions", width: 120, align: "right" as const, render: (_: unknown, row: DeploymentRollout) => <div className="table-row-actions">
      {canOperate && ["pending", "preloading", "progressing"].includes(row.state) && <TableRowAction label={`${production.pause} ${production.release} ${row.id}`} icon={<PauseCircleOutlined />} warning loading={rolloutBusyId === row.id} onClick={() => confirmRolloutCommand(row, "pause")} />}
      {canOperate && row.state === "paused" && <TableRowAction label={`${production.resume} ${production.release} ${row.id}`} icon={<PlayCircleOutlined />} loading={rolloutBusyId === row.id} onClick={() => confirmRolloutCommand(row, "resume")} />}
      {canOperate && ["pending", "preloading", "progressing", "paused", "completed", "failed"].includes(row.state) && <TableRowAction label={`${production.rollback} ${production.release} ${row.id}`} icon={<RollbackOutlined />} warning loading={rolloutBusyId === row.id} onClick={() => confirmRollback(row)} />}
    </div> },
  ];

  const keyColumns = [
    { title: production.keyPrefix, dataIndex: "prefix", key: "prefix" },
    { title: production.keyStatus, key: "status", render: (_: unknown, row: InferenceApiKey) => row.revoked_at ? <Tag color="error">{production.revoked}</Tag> : isApiKeyExpired(row) ? <Tag color="warning">{production.expired}</Tag> : <Tag color="success">{production.active}</Tag> },
    { title: t.model.actions, key: "actions", width: 90, align: "right" as const, render: (_: unknown, row: InferenceApiKey) => canRegister && !row.revoked_at ? <div className="table-row-actions"><TableRowAction label={`${production.rotateAccessToken} ${row.prefix}`} icon={<SyncOutlined />} disabled={isApiKeyExpired(row)} onClick={() => void handleRotateApiKey(row)} /><TableRowAction label={`${production.revokeAccessToken} ${row.prefix}`} icon={<StopOutlined />} warning onClick={() => void handleRevokeApiKey(row)} /></div> : null },
  ];

  const logColumns = [
    { title: production.logStatus, dataIndex: "status", key: "status", render: (value: string) => <Tag color={statusColor(value)}>{productionStatusLabel(value)}</Tag> },
    { title: production.logDuration, dataIndex: "duration_ms", key: "duration" },
    { title: production.logBatch, dataIndex: "batch_size", key: "batch" },
    { title: production.logError, dataIndex: "error_code", key: "error", render: (value: string | null) => value || "-" },
    { title: production.logOccurred, dataIndex: "occurred_at", key: "occurred" },
  ];

  return <AppLayout>
    <V2PageFrame section="algo" navKey="models" desc={copy.selectHint} testId="v2-model-library">
    <section style={{ maxWidth: 1440, margin: "0 auto" }}>
      <Space direction="vertical" size={20} style={{ width: "100%" }}>
        <div>
          <Select aria-label={copy.project} placeholder={copy.selectProject} value={projectId} onChange={setProjectId} style={{ width: "min(420px, 100%)" }} options={projects.map((item) => ({ value: item.id, label: `${item.name} (${statusLabel(item.project_role)})` }))} />
        </div>
        {!projectId ? <Empty description={copy.selectHint} /> : <>
          {error && <Alert type="error" showIcon message={error} action={<Button icon={<ReloadOutlined />} onClick={() => void loadProject(projectId)}>{t.common.refresh}</Button>} />}
          <Tabs activeKey={tab} onChange={setTab} items={[
            { key: "models", label: copy.models, children: <Space direction="vertical" size={12} style={{ width: "100%" }}>
              {canRegister && <Button type="primary" icon={<PlusOutlined />} aria-label={copy.register} onClick={() => setModelOpen(true)}>{copy.register}</Button>}
              <div className="table-surface"><Table rowKey="id" loading={loading} dataSource={models} columns={modelColumns} locale={{ emptyText: <Empty description={copy.emptyModels} /> }} scroll={{ x: 760 }} pagination={false} /></div>
            </Space> },
            { key: "deployments", label: copy.deployments, children: <Space direction="vertical" size={12} style={{ width: "100%" }}>
              {canRegister && <Button type="primary" icon={<PlusOutlined />} aria-label={copy.createDeployment} onClick={() => setDeploymentOpen(true)}>{copy.createDeployment}</Button>}
              <div className="table-surface"><Table rowKey="id" loading={loading} dataSource={deployments} columns={deploymentColumns} locale={{ emptyText: <Empty description={copy.emptyDeployments} /> }} scroll={{ x: 800 }} pagination={false} /></div>
            </Space> },
          ]} />
        </>}
      </Space>
    </section>

    <Modal title={copy.registerVersion} open={Boolean(registerModel)} onCancel={() => setRegisterModel(undefined)} onOk={() => void submitVersion()} okText={copy.registerVersion} okButtonProps={{ "aria-label": copy.registerVersion }}>
      <Select aria-label={copy.sourceKind} value={registerSource} onChange={setRegisterSource} style={{ width: "100%", marginBottom: 16 }} options={[{ value: "platform_joblib", label: copy.platformSource }, { value: "onnx_artifact", label: copy.onnxSource }]} />
      <Form form={registerForm} layout="vertical" autoComplete="off">
        {registerSource === "platform_joblib" ? <Form.Item name="source_model_library_id" label={copy.sourceLibraryId} rules={[{ required: true }]}><Select showSearch optionFilterProp="label" placeholder={copy.sourceLibraryId} options={libraryOptions.map((item) => ({ value: item.id, label: `${item.name}（${item.version}）` }))} notFoundContent={<Empty image={Empty.PRESENTED_IMAGE_SIMPLE} />} /></Form.Item> : <>
          <Form.Item name="onnx_file" label={copy.onnxFile} valuePropName="fileList" getValueFromEvent={(event) => event?.fileList} rules={[{ required: true }]}><Upload beforeUpload={() => false} maxCount={1} accept=".onnx"><Button>{copy.selectOnnxFile}</Button></Upload></Form.Item>
          <Form.Item name="feature_schema" label={copy.featureSchema} rules={[{ required: true }]}><Input.TextArea rows={4} /></Form.Item>
          <Form.Item name="output_schema" label={copy.outputSchema} rules={[{ required: true }]}><Input.TextArea rows={4} /></Form.Item>
        </>}
      </Form>
    </Modal>
    <Modal title={copy.register} open={modelOpen} onCancel={() => setModelOpen(false)} onOk={() => void submitModel()} okText={t.common.create} okButtonProps={{ "aria-label": t.common.create }}>
      <Form form={modelForm} layout="vertical" autoComplete="off">
        <Form.Item name="name" label={copy.name} rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="description" label={copy.description}><Input.TextArea rows={3} /></Form.Item>
      </Form>
    </Modal>
    <Drawer title={detailDeployment ? `${copy.deploymentInfo} · ${detailDeployment.name}` : copy.deploymentInfo} open={Boolean(detailDeployment)} onClose={() => setDetailDeployment(undefined)} width={520}>
      {detailDeployment && (() => {
        const version = Object.values(versions).flat().find((item) => item.id === detailDeployment.model_version_id);
        const model = version ? models.find((item) => item.id === version.registered_model_id) : undefined;
        const formatTime = (value: string | null) => {
          const parsed = parseBackendTime(value);
          return parsed ? parsed.toLocaleString() : "-";
        };
        return <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Descriptions column={1} size="small" bordered>
            <Descriptions.Item label={copy.name}>{detailDeployment.name}</Descriptions.Item>
            {/* 部署 ID：外部集成（predict API / 采集网关）的必填参数，此前 UI 不可见（2026-12-09 用户实测找不到） */}
            <Descriptions.Item label={copy.deploymentId}>
              <Typography.Text copyable={{ text: detailDeployment.id }} style={{ wordBreak: "break-all" }}>{detailDeployment.id}</Typography.Text>
            </Descriptions.Item>
            <Descriptions.Item label={copy.assocModelVersion}>{model && version ? `${model.name} · v${version.version_number}（${statusLabel(version.approval_status)}）` : "-"}</Descriptions.Item>
            <Descriptions.Item label={copy.desiredState}><Tag>{statusLabel(detailDeployment.desired_state)}</Tag></Descriptions.Item>
            <Descriptions.Item label={copy.observedState}><Tag color={statusColor(detailDeployment.observed_state)}>{statusLabel(detailDeployment.observed_state)}</Tag></Descriptions.Item>
            <Descriptions.Item label={copy.createdAt}>{formatTime(detailDeployment.created_at)}</Descriptions.Item>
            <Descriptions.Item label={copy.lastCheckedAt}>{formatTime(detailDeployment.last_checked_at)}</Descriptions.Item>
            <Descriptions.Item label={copy.lastError}>{detailDeployment.last_error_code || "-"}</Descriptions.Item>
          </Descriptions>
          {/* 机群分片概览（技术方案 §7 三-3，三期 M10）：per-device 阈值/兼容性/
              回测 + PSI 分片明细；普通部署不渲染 */}
          <FleetShardPanel deploymentId={detailDeployment.id} />
        </Space>;
      })()}
    </Drawer>
    <EvidenceOverviewDrawer
      projectId={projectId}
      versionId={evidenceVersion?.id}
      label={evidenceVersion ? `v${evidenceVersion.version_number}` : ""}
      canManage={canRegister}
      onClose={() => setEvidenceVersion(undefined)}
    />
    {/* 可信度面板抽屉（B2-04）：七因子评分 / CBPE / 模型卡 / 单样本解释 */}
    <Drawer title={trustVersion ? `可信度 · v${trustVersion.version_number}` : "可信度"} open={Boolean(trustVersion)} onClose={() => setTrustVersion(undefined)} width={640} destroyOnHidden>
      {projectId && trustVersion && (
        <ModelTrustPanel
          projectId={projectId}
          versionId={trustVersion.id}
          versionNumber={trustVersion.version_number}
          canManage={canRegister}
        />
      )}
    </Drawer>
    <Drawer title={versionModel ? `${versionModel.name} ${copy.versions}` : copy.versions} open={Boolean(versionModel)} onClose={() => setVersionModel(undefined)} width={680}>
      <Table rowKey="id" pagination={false} dataSource={versionModel ? versions[versionModel.id] || [] : []} columns={[
        { title: copy.version, dataIndex: "version_number", render: (value: number) => `v${value}` },
        { title: copy.status, dataIndex: "approval_status", render: (value: string) => <Tag color={statusColor(value)}>{statusLabel(value)}</Tag> },
        { title: copy.framework, dataIndex: "framework" },
        { title: t.model.actions, render: (_: unknown, row: ModelVersion) => <Space>
          {/* 证据总览是只读入口：所有项目成员可见（后端要求 project.read） */}
          <Button size="small" aria-label={`证据总览 版本 ${row.version_number}`} onClick={() => setEvidenceVersion(row)}>证据总览</Button>
          {/* 可信度面板（B2-04）：GET 评分全员可见；模型卡重建按钮按 canManage 门控 */}
          <Button size="small" aria-label={`可信度 版本 ${row.version_number}`} data-testid={`trust-${row.version_number}`} onClick={() => setTrustVersion(row)}>可信度</Button>
          {versionModel && canRegister && row.approval_status === "pending" && <><Button color="green" variant="outlined" icon={<CheckOutlined />} aria-label={`${copy.approve} ${copy.version.toLowerCase()} ${row.version_number}`} onClick={() => void approve(versionModel, row)}>{copy.approve}</Button><Button danger aria-label={`${copy.reject} ${copy.version.toLowerCase()} ${row.version_number}`} onClick={() => reject(versionModel, row)}>{copy.reject}</Button></>}
          {versionModel && canRegister && row.approval_status === "approved" && <><Button loading={exportBusy === `${row.id}:predict`} aria-label={`${copy.exportPredict} ${row.version_number}`} onClick={() => void exportVersion(row, "predict")}>{copy.exportPredict}</Button><Button loading={exportBusy === `${row.id}:annotate`} aria-label={`${copy.exportAnnotate} ${row.version_number}`} onClick={() => void exportVersion(row, "annotate")}>{copy.exportAnnotate}</Button></>}
          {/* 异常检测重标定入口（技术方案 §3.2）：approved + task=anomaly 才显示。
              M6/M9 是**写操作**（重标定 / 挂载分片），后端要求 model.register /
              deployment.create 权限——与同列其它写入口一致按 canRegister 门控，
              否则只读用户点下去必然 403。 */}
          {canRegister && isAnomalyVersion(row) && <><Button size="small" aria-label={`M6 标签重标定 版本 ${row.version_number}`} onClick={() => openM6Panel(row)}>M6 标签重标定</Button><Button size="small" aria-label={`M9 设备重标定 版本 ${row.version_number}`} onClick={() => openM9Panel(row)}>M9 设备重标定</Button></>}
        </Space> },
      ]} />
    </Drawer>
    {/* 异常检测重标定弹窗（技术方案 §3.2）：M6 标签阈值重标定 / M9 设备重标定 */}
    <Modal
      title={anomalyPanel ? (anomalyPanel.kind === "m6" ? "M6 标签阈值重标定（M6 档 1）" : "M9 新设备重标定") : ""}
      open={Boolean(anomalyPanel)}
      onCancel={() => setAnomalyPanel(null)}
      footer={null}
      width={760}
      destroyOnHidden
    >
      {anomalyPanel?.kind === "m6" && (
        <LabelRecalibratePanel
          versionId={anomalyPanel.version.id}
          labeledArtifacts={anomalyDatasets}
          projectId={projectId ?? null}
        />
      )}
      {anomalyPanel?.kind === "m9" && (
        <Space direction="vertical" size={12} style={{ width: "100%" }}>
          <Space wrap size={8}>
            <Text>目标部署（挂载分片）：</Text>
            <Select
              aria-label="目标部署"
              style={{ width: 260 }}
              size="small"
              placeholder="选择部署"
              value={anomalyDeploymentId ?? undefined}
              options={anomalyDeployments.map((item) => ({ value: item.id, label: item.name }))}
              onChange={(value) => setAnomalyDeploymentId(String(value))}
            />
          </Space>
          {anomalyDeployments.length === 0 && (
            <Alert type="info" showIcon message="该版本暂无关联部署：可先完成设备重标定产出迁移版本，再在部署上挂载分片" />
          )}
          <DeviceRecalibratePanel
            deploymentId={anomalyDeploymentId}
            sourceVersionId={anomalyPanel.version.id}
            calibrationArtifact={null}
            datasets={anomalyDatasets}
          />
        </Space>
      )}
    </Modal>
    <Modal title={copy.createDeployment} open={deploymentOpen} onCancel={() => setDeploymentOpen(false)} onOk={() => void submitDeployment()} okText={t.common.create} okButtonProps={{ "aria-label": t.common.create }}>
      <Form form={deploymentForm} layout="vertical" autoComplete="off"><Form.Item name="name" label={copy.name} rules={[{ required: true }]}><Input /></Form.Item><Form.Item name="model_version_id" label={copy.version} rules={[{ required: true }]}><Select options={approvedVersions.map(({ model, version }) => ({ value: version.id, label: `${model.name} v${version.version_number}` }))} /></Form.Item></Form>
    </Modal>
    <Drawer title={testDeployment ? `${copy.onlineTest}: ${testDeployment.name}` : copy.onlineTest} open={Boolean(testDeployment)} onClose={() => setTestDeployment(undefined)} width={720} extra={<Button type="primary" aria-label={copy.predict} onClick={() => void submitPrediction()}>{copy.predict}</Button>}>
      {testTemplate && Array.isArray(testTemplate.features) && testTemplate.features.length > 0 && (
        <div style={{ marginBottom: 12 }} data-testid="test-template-ranges">
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {zh ? "特征参考范围（来自训练分布基线，预填为训练时的典型值）：" : "Reference ranges from the training baseline (typical values prefilled):"}
          </Typography.Text>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(210px, 1fr))", gap: "2px 16px", marginTop: 4, fontSize: 12 }}>
            {testTemplate.features.map((feature) => (
              <span key={feature.name}>
                <Typography.Text strong>{feature.name}</Typography.Text>
                {feature.has_baseline && feature.reference_min !== null && feature.reference_max !== null
                  ? <Typography.Text type="secondary">：{feature.reference_min} ~ {feature.reference_max}</Typography.Text>
                  : <Typography.Text type="secondary">（{zh ? "无基线" : "no baseline"}）</Typography.Text>}
              </span>
            ))}
          </div>
        </div>
      )}
      <Form form={predictionForm} layout="vertical" autoComplete="off"><Form.Item name="records" label={copy.recordsJson} rules={[{ required: true }]}><Input.TextArea rows={8} /></Form.Item></Form>
      <div style={{ marginTop: 8, borderTop: "1px solid #f0f0f0", paddingTop: 10 }}>
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {zh ? "追溯信息（可选）：填写后该测试数据会归属到对应工位，可在生产记录/批次追溯中查到" : "Traceability (optional): fill in to attribute this test record to a station in production records and traceability."}
        </Typography.Text>
        <Space wrap style={{ marginTop: 6 }}>
          <Input
            aria-label={zh ? "工位编码" : "Station"} allowClear placeholder={zh ? "工位编码，如 ST-01" : "Station code"}
            style={{ width: 160 }} maxLength={64}
            value={traceContext.station} onChange={(event) => setTraceContext((c) => ({ ...c, station: event.target.value }))}
          />
          <Input
            aria-label={zh ? "批次号" : "Batch"} allowClear placeholder={zh ? "批次号，如 B20261211-01" : "Batch no"}
            style={{ width: 180 }} maxLength={64}
            value={traceContext.batch_no} onChange={(event) => setTraceContext((c) => ({ ...c, batch_no: event.target.value }))}
          />
          <Input
            aria-label={zh ? "样本键" : "Sample key"} allowClear placeholder={zh ? "样本键，如 VIN-xxx" : "Sample key"}
            style={{ width: 200 }} maxLength={128}
            value={traceContext.sample_key} onChange={(event) => setTraceContext((c) => ({ ...c, sample_key: event.target.value }))}
          />
        </Space>
      </div>
      {prediction && <Descriptions bordered size="small" column={1}>
        <Descriptions.Item label={copy.version}>v{prediction.version_number}</Descriptions.Item>
        <Descriptions.Item label={copy.predictions}><pre>{JSON.stringify(prediction.predictions, null, 2)}</pre></Descriptions.Item>
        {prediction.probabilities && <Descriptions.Item label={copy.probabilities}><pre>{JSON.stringify(prediction.probabilities, null, 2)}</pre></Descriptions.Item>}
        <Descriptions.Item label={copy.duration}>{prediction.duration_ms} ms</Descriptions.Item>
      </Descriptions>}
    </Drawer>
    <Drawer
      title={operationsDeployment ? `${production.releaseOperations}: ${operationsDeployment.name}` : production.releaseOperations}
      open={Boolean(operationsDeployment)}
      onClose={() => {
        operationsRequestRef.current += 1;
        setOperationsDeployment(undefined);
        setModelCardOpen(false);
        setCreatedKey(undefined);
      }}
      width="min(960px, 100%)"
    >
      {operationsError && <Alert type="error" showIcon message={operationsError} style={{ marginBottom: 16 }} />}
      {!canRegister && <Alert type="info" showIcon message={copy.permissionDenied} style={{ marginBottom: 16 }} />}
      <Space direction="vertical" size={20} style={{ width: "100%" }}>
        <section aria-labelledby="release-operations-heading">
          <Space style={{ width: "100%", justifyContent: "space-between" }} wrap>
            <Title id="release-operations-heading" level={5} style={{ margin: 0 }}>{production.releases}</Title>
            {canRegister && <Button type="primary" icon={<PlusOutlined />} aria-label={production.createRollout} onClick={() => setRolloutOpen(true)}>{production.createRollout}</Button>}
          </Space>
          <div style={{ overflowX: "auto" }}>
            <Table
              rowKey="id"
              loading={operationsLoading}
              dataSource={rollouts}
              columns={rolloutColumns}
              pagination={false}
              scroll={{ x: 700 }}
              locale={{ emptyText: <Empty description={production.emptyRollouts} /> }}
            />
          </div>
        </section>

        <section aria-labelledby="api-keys-heading">
          <Space style={{ width: "100%", justifyContent: "space-between" }} wrap>
            <Title id="api-keys-heading" level={5} style={{ margin: 0 }}><KeyOutlined /> {production.accessTokens}</Title>
            {canRegister && <Button icon={<KeyOutlined />} aria-label={production.createAccessToken} onClick={() => void handleCreateApiKey()}>{production.createAccessToken}</Button>}
          </Space>
          <div style={{ overflowX: "auto" }}>
            <Table
              rowKey="id"
              loading={operationsLoading}
              dataSource={apiKeys}
              columns={keyColumns}
              pagination={false}
              scroll={{ x: 600 }}
              locale={{ emptyText: <Empty description={canRegister ? production.emptyAccessTokens : copy.permissionDenied} /> }}
            />
          </div>
        </section>

        <section aria-labelledby="metrics-heading">
          <Title id="metrics-heading" level={5}>{production.metrics} <Text type="secondary">{production.last24Hours}</Text></Title>
          {!metrics ? <Table loading={operationsLoading} dataSource={[]} columns={[]} pagination={false} /> : metrics.items.length === 0 ? <Empty description={production.emptyMetrics} /> : <Descriptions bordered size="small" column={{ xs: 1, sm: 3 }}>
            <Descriptions.Item label={production.throughput}>{metrics.summary.request_count}</Descriptions.Item>
            <Descriptions.Item label={production.errorRate}>{metrics.summary.request_count ? `${((metrics.summary.error_count / metrics.summary.request_count) * 100).toFixed(2)}%` : "0%"}</Descriptions.Item>
            <Descriptions.Item label={production.latency}>{metrics.summary.p95_latency_ms ?? metrics.summary.average_latency_ms ?? 0} ms</Descriptions.Item>
          </Descriptions>}
        </section>

        <section aria-labelledby="request-logs-heading">
          <Title id="request-logs-heading" level={5}>{production.requestLogs}</Title>
          <div style={{ overflowX: "auto" }}>
            <Table
              rowKey="id"
              loading={operationsLoading}
              dataSource={requestLogs?.items || []}
              columns={logColumns}
              pagination={requestLogs ? {
                current: requestLogs.page,
                pageSize: requestLogs.page_size,
                pageSizeOptions: ["25", "50", "100"],
                showSizeChanger: false,
                total: (lastLogPage ?? requestLogs.page + 1) * requestLogs.page_size,
                onChange: (page) => {
                  void loadRequestLogPage(page);
                },
              } : false}
              scroll={{ x: 700 }}
              locale={{ emptyText: <Empty description={production.emptyRequestLogs} /> }}
            />
          </div>
        </section>

        <section aria-labelledby="model-card-heading">
          <Space style={{ width: "100%", justifyContent: "space-between" }} wrap>
            <Title id="model-card-heading" level={5}>{production.modelCard}</Title>
            <Button icon={<EyeOutlined />} aria-label={production.openModelCard} disabled={!modelCard} onClick={() => setModelCardOpen(true)}>{production.modelCard}</Button>
          </Space>
          {!modelCard && <Empty description={operationsLoading ? t.common.loading : production.emptyModelCard} />}
        </section>
      </Space>
    </Drawer>
    <Drawer
      title={production.modelCard}
      aria-label={production.modelCard}
      open={modelCardOpen}
      onClose={() => setModelCardOpen(false)}
      width="min(680px, 100%)"
    >
      {!modelCard ? <Empty description={production.emptyModelCard} /> : <Space direction="vertical" style={{ width: "100%" }}>
        <Button icon={<DownloadOutlined />} aria-label={production.exportModelCard} onClick={() => void downloadCard()}>{production.exportModelCard}</Button>
        <Input.TextArea aria-label={production.operationalGuidance} value={guidance} onChange={(event) => setGuidance(event.target.value)} rows={5} disabled={!canRegister} />
        {canRegister && <Button type="primary" aria-label={production.saveGuidance} onClick={() => void saveGuidance()}>{production.saveGuidance}</Button>}
      </Space>}
    </Drawer>
    {createdKey && <Modal
      title={production.tokenCreated}
      open
      destroyOnHidden
      onCancel={() => setCreatedKey(undefined)}
      footer={<Button icon={<KeyOutlined />} aria-label={production.closeCreatedToken} onClick={() => setCreatedKey(undefined)}>{t.common.close}</Button>}
    >
      <Input.Password aria-label={production.tokenPlaintext} readOnly value={createdKey.plaintext} />
    </Modal>}
    <Modal title={production.createRollout} open={rolloutOpen} onCancel={() => setRolloutOpen(false)} onOk={() => void submitRollout()} okText={t.common.create} okButtonProps={{ "aria-label": t.common.create }}>
      <Form form={rolloutForm} layout="vertical" autoComplete="off">
        <Form.Item name="strategy" label={production.strategy} initialValue="canary" rules={[{ required: true }]}><Select options={[{ value: "immediate", label: production.immediate }, { value: "canary", label: production.canary }, { value: "rolling", label: production.rolling }]} /></Form.Item>
        <Form.Item name="target_version_id" label={production.targetVersion} rules={[{ required: true }]}><Select options={approvedVersions.map(({ model, version }) => ({ value: version.id, label: `${model.name} v${version.version_number}` }))} /></Form.Item>
        <Form.Item name="target_weight" label={production.targetWeight} initialValue={10000} rules={[{ required: true }]}><Input type="number" min={0} max={10000} /></Form.Item>
      </Form>
    </Modal>
    </V2PageFrame>
  </AppLayout>;
}
