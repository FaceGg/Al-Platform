import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Progress,
  Select,
  Space,
  Table,
  Tag,
  Typography,
  message,
  type CheckboxProps,
} from "antd";
import {
  BarChartOutlined,
  EyeOutlined,
  PauseCircleOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  UnorderedListOutlined,
} from "@ant-design/icons";
import ReactECharts from "echarts-for-react";
import { useAdaptivePolling } from "../hooks/useAdaptivePolling";
import { formatLocalTime } from "../utils/time";
import apiClient, { formatApiError } from "../api/client";
import {
  compareExperimentRuns,
  createExperiment,
  deleteExperiment,
  listExperimentRuns,
  listExperiments,
  type Experiment,
  type ExperimentRun,
  type RunComparison,
} from "../api/experiments";
import {
  createTensorBoardSession,
  createTrainingJob,
  deleteTrainingJob,
  getTrainingJob,
  listTrainingCheckpoints,
  listTrainingJobs,
  resumeTrainingJob,
  stopTrainingJob,
  type TrainingCheckpoint,
  type TrainingJob,
} from "../api/training";
import AppLayout from "../components/AppLayout";
import PageHeading from "../components/PageHeading";
import DeleteConfirmation from "../components/DeleteConfirmation";
import TableRowAction from "../components/TableRowAction";
import { useI18n } from "../i18n";
import { notifyDashboardStatsChanged } from "../events/dashboardStats";
import { taskStatusColor, taskStatusLabel } from "../utils/taskStatus";

const { Text } = Typography;

const TERMINAL_TRAINING_STATUSES = new Set(["completed", "failed", "cancelled"]);
// 左栏首个入口：不按实验过滤，等价于合并前「训练任务」页签的全局视图
const ALL_JOBS_KEY = "all";

interface ProjectOption {
  id: string;
  name: string;
}

interface DatasetOption {
  id?: string;
  artifact_id?: string;
  name?: string;
  filename?: string;
}

function JsonValue({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === "") return <>-</>;
  return <pre style={{ margin: 0, whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify(value, null, 2)}</pre>;
}

// 实验是容器、训练任务是挂在实验下的一次执行：单页主从呈现——左栏「全部任务 + 实验列表」，
// 右栏任务表随选中项过滤；选中具体实验后新建任务直接归入该实验。
export default function TrainingJobsPage() {
  const { t, lang } = useI18n();
  const labels = t.training;
  const [experimentForm] = Form.useForm();
  const [trainingForm] = Form.useForm();
  const [projects, setProjects] = useState<ProjectOption[]>([]);
  const [filterProjectId, setFilterProjectId] = useState<string>();
  const [experiments, setExperiments] = useState<Experiment[]>([]);
  const [jobs, setJobs] = useState<TrainingJob[]>([]);
  const [experimentsLoading, setExperimentsLoading] = useState(false);
  const [jobsLoading, setJobsLoading] = useState(false);
  const [refreshingJobs, setRefreshingJobs] = useState(false);
  const [selectedKey, setSelectedKey] = useState(ALL_JOBS_KEY);
  // 新建实验成功后待选中的实验：等列表刷新包含它再选中（期间可能切换了项目筛选）
  const [pendingSelectId, setPendingSelectId] = useState<string>();
  const [createExperimentOpen, setCreateExperimentOpen] = useState(false);
  const [createTrainingOpen, setCreateTrainingOpen] = useState(false);
  // 新建任务弹窗自己的实验选项：按弹窗内所选项目单独拉取，不依赖左栏的项目筛选
  const [formExperiments, setFormExperiments] = useState<Experiment[]>([]);
  const [trainingProjectId, setTrainingProjectId] = useState<string>();
  const [datasets, setDatasets] = useState<DatasetOption[]>([]);
  const [columns, setColumns] = useState<string[]>([]);
  const [runsOpen, setRunsOpen] = useState(false);
  const [runsLoading, setRunsLoading] = useState(false);
  const [activeExperiment, setActiveExperiment] = useState<Experiment | null>(null);
  const [runs, setRuns] = useState<ExperimentRun[]>([]);
  const [selectedRunIds, setSelectedRunIds] = useState<React.Key[]>([]);
  const [comparison, setComparison] = useState<RunComparison | null>(null);
  const [comparisonLoading, setComparisonLoading] = useState(false);
  const [detail, setDetail] = useState<TrainingJob | null>(null);
  const [resumeJob, setResumeJob] = useState<TrainingJob | null>(null);
  const [checkpoints, setCheckpoints] = useState<TrainingCheckpoint[]>([]);
  // 两个新建弹窗的预填值：记录「打开那一刻」的选择，等表单挂载后再写入
  const [experimentPresetProjectId, setExperimentPresetProjectId] = useState<string>();
  const [trainingPreset, setTrainingPreset] = useState<{ projectId?: string; experimentId?: string }>({});

  const loadExperiments = useCallback(async (selectedProjectId?: string) => {
    setExperimentsLoading(true);
    try {
      setExperiments(await listExperiments(selectedProjectId));
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    } finally {
      setExperimentsLoading(false);
    }
  }, [t.common.error]);

  // silent：轮询刷新不转圈，只有首次加载与手动刷新显示表格 loading
  const loadJobs = useCallback(async (selectedProjectId?: string, silent = false) => {
    if (!silent) setJobsLoading(true);
    setRefreshingJobs(true);
    try {
      setJobs(await listTrainingJobs(selectedProjectId));
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    } finally {
      setRefreshingJobs(false);
      if (!silent) setJobsLoading(false);
    }
  }, [t.common.error]);

  useEffect(() => {
    apiClient.get("/projects").then((response) => {
      const items = (response.data.items || response.data || []) as ProjectOption[];
      setProjects(items);
    }).catch((error) => message.error(formatApiError(error, t.common.error)));
  }, [t.common.error]);

  useEffect(() => {
    void loadExperiments(filterProjectId);
  }, [filterProjectId, loadExperiments]);

  useEffect(() => {
    void loadJobs(filterProjectId);
  }, [filterProjectId, loadJobs]);

  useAdaptivePolling(() => { void loadJobs(filterProjectId, true); }, {
    enabled: jobs.some((job) => !TERMINAL_TRAINING_STATUSES.has(job.status || "")),
    intervalMs: 1500,
    signature: jobs.map((job) => `${job.id}:${job.status}`).join(","),
  });

  const selectedExperiment = selectedKey === ALL_JOBS_KEY
    ? null
    : experiments.find((item) => item.id === selectedKey) ?? null;

  useEffect(() => {
    if (pendingSelectId && experiments.some((item) => item.id === pendingSelectId)) {
      setSelectedKey(pendingSelectId);
      setPendingSelectId(undefined);
    }
  }, [experiments, pendingSelectId]);

  // 选中的实验被删除或被项目筛选排除后，回到「全部任务」，右栏不留悬空的实验信息
  useEffect(() => {
    if (selectedKey !== ALL_JOBS_KEY && !pendingSelectId && !experiments.some((item) => item.id === selectedKey)) {
      setSelectedKey(ALL_JOBS_KEY);
    }
  }, [experiments, selectedKey, pendingSelectId]);

  const visibleJobs = useMemo(() => (selectedExperiment
    ? jobs.filter((job) => job.experiment_id === selectedExperiment.id)
    : jobs), [jobs, selectedExperiment]);

  const activeExperimentIds = useMemo(() => new Set(
    jobs.filter((job) => !TERMINAL_TRAINING_STATUSES.has(job.status || ""))
      .flatMap((job) => job.experiment_id ? [job.experiment_id] : []),
  ), [jobs]);

  const refresh = () => {
    void loadExperiments(filterProjectId);
    void loadJobs(filterProjectId);
  };

  // 用户手动切换选中项时放弃「新建后自动选中」，以用户当下的选择为准
  const select = (key: string) => {
    setPendingSelectId(undefined);
    setSelectedKey(key);
  };

  const openCreateExperiment = () => {
    // 默认落在页头筛选的项目；「全部项目」时退到首个项目，弹窗内可改
    setExperimentPresetProjectId(filterProjectId ?? projects[0]?.id);
    setCreateExperimentOpen(true);
  };

  // 预填放在弹窗打开之后：此时表单已挂载，避免对未连接的表单实例赋值
  useEffect(() => {
    if (!createExperimentOpen) return;
    experimentForm.resetFields();
    experimentForm.setFieldsValue({ project_id: experimentPresetProjectId });
  }, [createExperimentOpen]);

  const submitExperiment = async (values: { project_id: string; name: string; description?: string }) => {
    try {
      const created = await createExperiment({ project_id: values.project_id, name: values.name, description: values.description || "" });
      message.success(t.common.success);
      setCreateExperimentOpen(false);
      setPendingSelectId(created.id);
      // 筛选与新建实验的项目不一致时新实验会被筛掉：切到该项目，让它出现在左栏并被选中
      if (filterProjectId !== created.project_id) setFilterProjectId(created.project_id);
      else void loadExperiments(filterProjectId);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const removeExperiment = async (experiment: Experiment) => {
    try {
      await deleteExperiment(experiment.id);
      message.success(t.common.success);
      await loadExperiments(filterProjectId);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const openRuns = async (experiment: Experiment) => {
    setActiveExperiment(experiment);
    setRunsOpen(true);
    setRunsLoading(true);
    setRuns([]);
    setSelectedRunIds([]);
    try {
      const result = await listExperimentRuns(experiment.id);
      setRuns(result.items);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    } finally {
      setRunsLoading(false);
    }
  };

  const compareRuns = async () => {
    if (!activeExperiment || selectedRunIds.length < 2 || selectedRunIds.length > 10) return;
    setComparisonLoading(true);
    try {
      setComparison(await compareExperimentRuns(activeExperiment.id, selectedRunIds.map(String)));
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    } finally {
      setComparisonLoading(false);
    }
  };

  const loadTrainingOptions = async (projectId: string) => {
    const [datasetResponse, experimentItems] = await Promise.all([
      apiClient.get(`/projects/${projectId}/datasets`),
      listExperiments(projectId),
    ]);
    setDatasets((datasetResponse.data.items || datasetResponse.data || []) as DatasetOption[]);
    setFormExperiments(experimentItems);
  };

  const selectProjectForTraining = async (projectId: string) => {
    trainingForm.setFieldsValue({ experiment_id: undefined, dataset_artifact_id: undefined, target_column: undefined });
    setColumns([]);
    setTrainingProjectId(projectId);
    setFormExperiments([]);
    try {
      await loadTrainingOptions(projectId);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const selectDataset = async (artifactId: string) => {
    trainingForm.setFieldValue("target_column", undefined);
    const response = await apiClient.get(`/datasets/${artifactId}/preview`);
    setColumns(response.data.columns || []);
  };

  const openCreateTraining = () => {
    // 选中具体实验时直接归入：项目与实验都预填，不必再挑
    const experiment = selectedExperiment;
    setTrainingPreset({ projectId: experiment?.project_id ?? filterProjectId, experimentId: experiment?.id });
    setCreateTrainingOpen(true);
  };

  useEffect(() => {
    if (!createTrainingOpen) return;
    const { projectId, experimentId } = trainingPreset;
    trainingForm.resetFields();
    trainingForm.setFieldsValue({ project_id: projectId, experiment_id: experimentId });
    setColumns([]);
    setDatasets([]);
    setFormExperiments([]);
    setTrainingProjectId(projectId);
    if (!projectId) return;
    loadTrainingOptions(projectId).catch((error) => message.error(formatApiError(error, t.common.error)));
  }, [createTrainingOpen]);

  const submitTraining = async (values: {
    project_id: string;
    experiment_id: string;
    dataset_artifact_id: string;
    name: string;
    target_column: string;
    task: "auto" | "classification" | "regression";
    total_epochs: number;
  }) => {
    try {
      await createTrainingJob({ ...values, monitor: "val_loss", mode: "min", patience: 5, restore_best: true, checkpoint_interval: 1 });
      notifyDashboardStatsChanged();
      message.success(t.common.success);
      setCreateTrainingOpen(false);
      trainingForm.resetFields();
      // 与新建实验同理：任务落在别的项目时切到该项目，并定位到它所属的实验
      setPendingSelectId(values.experiment_id);
      if (filterProjectId !== values.project_id) setFilterProjectId(values.project_id);
      else {
        void loadJobs(filterProjectId);
        void loadExperiments(filterProjectId);
      }
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const showDetail = async (jobId: string) => {
    try {
      setDetail(await getTrainingJob(jobId));
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const stopJob = async (job: TrainingJob) => {
    try {
      await stopTrainingJob(job.id);
      notifyDashboardStatsChanged();
      await loadJobs(filterProjectId);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const removeTrainingJob = async (job: TrainingJob) => {
    try {
      const result = await deleteTrainingJob(job.id);
      if (result.deleted !== 1) message.error(t.common.error);
      else {
        notifyDashboardStatsChanged();
        message.success(t.common.success);
      }
      await loadJobs(filterProjectId);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const openResume = async (job: TrainingJob) => {
    try {
      setCheckpoints(await listTrainingCheckpoints(job.id));
      setResumeJob(job);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const resumeFrom = async (checkpoint: TrainingCheckpoint) => {
    if (!resumeJob) return;
    try {
      await resumeTrainingJob(resumeJob.id, checkpoint.path);
      notifyDashboardStatsChanged();
      setResumeJob(null);
      await loadJobs(filterProjectId);
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const openTensorBoard = async (job: TrainingJob) => {
    try {
      const session = await createTensorBoardSession(job.id);
      window.open(session.url, "_blank", "noopener,noreferrer");
    } catch (error) {
      message.error(formatApiError(error, t.common.error));
    }
  };

  const comparisonChart = useMemo(() => {
    if (!comparison) return {};
    return {
      tooltip: { trigger: "axis" },
      legend: { data: comparison.runs.map((run) => run.run_id) },
      xAxis: { type: "value", name: labels.epoch },
      yAxis: { type: "value", scale: true },
      series: comparison.runs.flatMap((run) => comparison.metric_names.map((metric) => ({
        name: run.run_id,
        type: "line",
        showSymbol: false,
        data: (run.metric_history[metric] || []).map((point) => [point.step, point.value]),
      }))),
    };
  }, [comparison, labels.epoch]);

  const jobSource = (job: TrainingJob) => (job.operator_id === "automl"
    ? labels.source_automl || "AutoML"
    : job.operator_id === "incremental_sgd" ? labels.source_manual || "Manual training" : job.operator_id || "-");
  const experimentNameOf = (job: TrainingJob) => (job.experiment_id
    ? experiments.find((item) => item.id === job.experiment_id)?.name || "-"
    // 任务创建时必挂实验；外键被置空只发生在实验被删除之后
    : labels.experiment_deleted || "Experiment deleted");
  const runCountText = (count: number | null | undefined) => (count === null || count === undefined
    ? labels.runs_unavailable || "Runs unavailable"
    : `${count} ${labels.run_count_unit || "runs"}`);
  const navItemClass = (key: string) => `training-experiment-nav__item-btn${selectedKey === key ? " training-experiment-nav__item-btn--active" : ""}`;

  // 长文本列单行省略（悬停显示全文）：右栏比合并前的全宽页签窄，不能让长实验名/项目名把行撑高；
  // 表格横向宽度取各列宽度之和，容器窄时横向滚动而不是把列压扁
  const jobColumns = [
    { title: labels.name, dataIndex: "name", key: "name", width: 160, ellipsis: true },
    {
      title: labels.source || "Source",
      key: "source",
      width: 90,
      render: (_: unknown, job: TrainingJob) => <Tag color={job.operator_id === "automl" ? "blue" : "default"}>{jobSource(job)}</Tag>,
    },
    // 选中具体实验时归属恒定，由右栏信息条承载；只在「全部任务」下展示。实验与项目是两级归属，
    // 合成一列（主行实验名可点下钻、副行项目名），与左栏的呈现一致
    ...(selectedExperiment ? [] : [{
      title: labels.experiments || "Experiments",
      key: "experiment",
      width: 240,
      render: (_: unknown, job: TrainingJob) => {
        const owner = job.experiment_id ? experiments.find((item) => item.id === job.experiment_id) : undefined;
        return <div className="training-job-owner">
          {owner
            ? <button type="button" className="training-job-owner__name" title={owner.name} onClick={() => select(owner.id)}>{owner.name}</button>
            : <span className="training-job-owner__name training-job-owner__name--muted">{job.experiment_id ? "-" : experimentNameOf(job)}</span>}
          {!filterProjectId && (job.project_name || job.project_id)
            ? <Text type="secondary" className="training-job-owner__meta">{job.project_name || job.project_id}</Text>
            : null}
        </div>;
      },
    }]),
    { title: labels.creator || "Creator", dataIndex: "created_by_name", key: "creator", width: 80, render: (value: string, job: TrainingJob) => value || job.created_by_id || job.user_id || "-" },
    {
      title: labels.status,
      dataIndex: "status",
      key: "status",
      width: 90,
      render: (value: string) => <Tag color={taskStatusColor(value)}>{taskStatusLabel(value, lang)}</Tag>,
    },
    {
      title: labels.progress,
      key: "progress",
      width: 160,
      render: (_: unknown, job: TrainingJob) => {
        const progress = job.metrics?.progress;
        const progressRecord = progress && typeof progress === "object" ? progress as Record<string, unknown> : undefined;
        const current = Number(progressRecord?.completed ?? job.current_epoch) || 0;
        const total = Number(progressRecord?.total ?? job.total_epochs) || 0;
        const percent = typeof progressRecord?.percent === "number"
          ? Math.min(100, Math.max(0, Math.round(progressRecord.percent)))
          : total ? Math.min(100, Math.round((current / total) * 100)) : 0;
        return <Space direction="vertical" size={2} style={{ width: "100%" }}>
          <Progress percent={percent} size="small" strokeColor={taskStatusColor(job.status)} />
          <Text type="secondary">{labels.epoch} {current}/{total || "-"}</Text>
        </Space>;
      },
    },
    { title: labels.started, dataIndex: "created_at", key: "created_at", width: 150, render: (value: string) => formatLocalTime(value) },
    {
      title: t.model.actions,
      key: "actions",
      width: 205,
      // 右栏比合并前的全宽页签窄，列多时要横向滚动：操作列固定右侧，沿用数据管理等页面的既有做法
      fixed: "right" as const,
      className: "training-operation-column",
      align: "right" as const,
      onHeaderCell: () => ({ style: { textAlign: "right" as const } }),
      onCell: () => ({ style: { textAlign: "right" as const } }),
      render: (_: unknown, job: TrainingJob) => {
        const isAutoMLJob = job.operator_id === "automl";
        return <div className="table-row-actions">
          <TableRowAction label={labels.details} icon={<EyeOutlined />} onClick={() => void showDetail(job.id)} />
          {job.status === "running" && <Popconfirm title={`${labels.stop} ${job.name}?`} onConfirm={() => void stopJob(job)} okText={labels.confirm_stop}>
            <span><TableRowAction label={`${labels.stop} ${job.name}`} icon={<PauseCircleOutlined />} warning /></span>
          </Popconfirm>}
          {job.status !== "running" && <TableRowAction label={labels.resume} icon={<PlayCircleOutlined />} disabled={isAutoMLJob} onClick={() => void openResume(job)} />}
          {job.mlflow_run_id && <TableRowAction label={labels.tensorboard} icon={<BarChartOutlined />} disabled={isAutoMLJob} onClick={() => void openTensorBoard(job)} />}
          {TERMINAL_TRAINING_STATUSES.has(job.status || "") && <DeleteConfirmation
            label={`${t.common.delete} ${job.name}`}
            targetName={job.name}
            onConfirm={() => void removeTrainingJob(job)}
          />}
        </div>;
      },
    },
  ];
  const jobTableWidth = jobColumns.reduce((sum, column) => sum + Number((column as { width?: number }).width || 0), 0);

  return <AppLayout>
    <PageHeading
      section="algo"
      navKey="training"
      actions={(
        <>
          <Select
            aria-label={labels.project}
            value={filterProjectId ?? ""}
            style={{ minWidth: 220 }}
            options={[
              { value: "", label: labels.all_projects || "All projects" },
              ...projects.map((project) => ({ value: project.id, label: project.name })),
            ]}
            onChange={(value) => setFilterProjectId(value || undefined)}
          />
          <Button icon={<ReloadOutlined />} loading={experimentsLoading || refreshingJobs} onClick={refresh}>{t.common.refresh}</Button>
          <Button aria-label={labels.new_experiment} icon={<PlusOutlined />} onClick={openCreateExperiment}>{labels.new_experiment}</Button>
          <Button aria-label={labels.new_job} type="primary" icon={<PlusOutlined />} onClick={openCreateTraining}>{labels.new_job}</Button>
        </>
      )}
    />

    <div className="training-workspace">
      <div className="table-surface training-experiment-nav" aria-busy={experimentsLoading}>
        <button type="button" className={navItemClass(ALL_JOBS_KEY)} onClick={() => select(ALL_JOBS_KEY)}>
          <span className="training-inline-row">
            <UnorderedListOutlined />
            <span className="training-experiment-nav__name">{labels.all_jobs || "All jobs"}</span>
            <span className="training-experiment-nav__count">{jobs.length}</span>
          </span>
        </button>
        {experiments.map((experiment) => <div key={experiment.id} className="training-experiment-nav__item">
          <button type="button" className={navItemClass(experiment.id)} title={experiment.name} onClick={() => select(experiment.id)}>
            <span className="training-experiment-nav__name">{experiment.name}</span>
            <span className="training-experiment-nav__meta">
              {runCountText(experiment.run_count)}
              {!filterProjectId && experiment.project_name ? ` · ${experiment.project_name}` : ""}
            </span>
          </button>
          {!activeExperimentIds.has(experiment.id) && <DeleteConfirmation
            label={`${t.common.delete} ${experiment.name}`}
            targetName={experiment.name}
            onConfirm={() => void removeExperiment(experiment)}
          />}
        </div>)}
        {!experimentsLoading && experiments.length === 0 && <div className="training-experiment-nav__empty">{t.common.no_data}</div>}
      </div>

      <div className="training-workspace__main">
        {selectedExperiment && <div className="table-surface training-experiment-head">
          <div className="training-experiment-head__body">
            <div className="training-inline-row">
              <Text strong ellipsis={{ tooltip: selectedExperiment.name }} style={{ maxWidth: 420 }}>{selectedExperiment.name}</Text>
              <Tag color="blue">{selectedExperiment.project_name || selectedExperiment.project_id}</Tag>
              <Text type="secondary">{runCountText(selectedExperiment.run_count)}</Text>
            </div>
            <Text type="secondary" className="training-experiment-head__meta">
              {[
                `${labels.creator || "Creator"}: ${selectedExperiment.created_by_name || selectedExperiment.created_by}`,
                selectedExperiment.description,
              ].filter(Boolean).join(" · ")}
            </Text>
          </div>
          <Button icon={<BarChartOutlined />} onClick={() => void openRuns(selectedExperiment)}>{labels.runs}</Button>
        </div>}
        <div className="table-surface training-jobs__table"><Table rowKey="id" size="small" scroll={{ x: jobTableWidth }} dataSource={visibleJobs} columns={jobColumns} loading={jobsLoading} locale={{ emptyText: selectedExperiment ? labels.empty_experiment_jobs || t.common.no_data : t.common.no_data }} /></div>
      </div>
    </div>

    <Modal title={labels.new_experiment} open={createExperimentOpen} onCancel={() => setCreateExperimentOpen(false)} onOk={() => experimentForm.submit()} okText={t.common.create} destroyOnHidden>
        <Form form={experimentForm} layout="vertical" onFinish={submitExperiment} initialValues={{ description: "" }} autoComplete="off">
        <Form.Item name="name" label={labels.experiment_name} rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="project_id" label={labels.project} rules={[{ required: true }]}><Select options={projects.map((item) => ({ value: item.id, label: item.name }))} /></Form.Item>
        <Form.Item name="description" label={labels.description}><Input.TextArea rows={3} /></Form.Item>
      </Form>
    </Modal>

    <Modal
      title={`${activeExperiment?.name || ""} · ${labels.runs}`}
      open={runsOpen}
      width="min(960px, calc(100vw - 32px))"
      onCancel={() => setRunsOpen(false)}
      footer={<Space><Text type="secondary">{selectedRunIds.length}/10</Text><Button type="primary" disabled={selectedRunIds.length < 2 || selectedRunIds.length > 10} loading={comparisonLoading} onClick={() => void compareRuns()}>{labels.compare}</Button></Space>}
    >
      <Table
        rowKey="run_id"
        size="small"
        loading={runsLoading}
        dataSource={runs}
        rowSelection={{
          selectedRowKeys: selectedRunIds,
          onChange: setSelectedRunIds,
          getCheckboxProps: (run) => ({ "aria-label": run.run_id } as unknown as CheckboxProps),
        }}
        columns={[
          { title: "Run ID", dataIndex: "run_id", key: "run_id" },
          { title: labels.name, dataIndex: "run_name", key: "run_name", render: (value: string) => value || "-" },
          { title: labels.status, dataIndex: "status", key: "status", render: (value: string) => <Tag color={taskStatusColor(value)}>{taskStatusLabel(value, lang)}</Tag> },
          { title: labels.metrics, dataIndex: "metrics", key: "metrics", render: (value: unknown) => <JsonValue value={value} /> },
        ]}
      />
    </Modal>

    <Modal title={labels.compare} open={Boolean(comparison)} width="min(1080px, calc(100vw - 32px))" footer={null} onCancel={() => setComparison(null)}>
      {comparison && <>
        <Table
          rowKey="name"
          size="small"
          pagination={false}
          scroll={{ x: 560 }}
          dataSource={comparison.metric_names.map((name) => ({ name }))}
          columns={[
            { title: labels.metrics, dataIndex: "name", key: "name" },
            ...comparison.runs.map((run) => ({ title: run.run_id, key: run.run_id, render: (_: unknown, row: { name: string }) => run.metrics[row.name] ?? "-" })),
          ]}
        />
        <ReactECharts option={comparisonChart} style={{ height: 320, marginTop: 16 }} />
      </>}
    </Modal>

    <Modal title={labels.new_job} open={createTrainingOpen} onCancel={() => setCreateTrainingOpen(false)} onOk={() => trainingForm.submit()} okText={t.common.create} destroyOnHidden>
      <Form form={trainingForm} layout="vertical" onFinish={submitTraining} initialValues={{ task: "auto", total_epochs: 20 }} autoComplete="off">
        <Form.Item name="name" label={labels.name} rules={[{ required: true }]}><Input /></Form.Item>
        <Form.Item name="project_id" label={labels.project} rules={[{ required: true }]}><Select options={projects.map((item) => ({ value: item.id, label: item.name }))} onChange={(value) => void selectProjectForTraining(value)} /></Form.Item>
        <Form.Item name="experiment_id" label={labels.experiment_name} rules={[{ required: true }]}><Select options={formExperiments.map((item) => ({ value: item.id, label: item.name }))} /></Form.Item>
        <Form.Item name="dataset_artifact_id" label={labels.dataset_artifact} rules={[{ required: true }]}><Select options={datasets.map((item) => ({ value: item.artifact_id || item.id, label: item.name || item.filename }))} onChange={(value) => void selectDataset(value)} /></Form.Item>
        <Form.Item name="target_column" label={labels.target_column} rules={[{ required: true }]}><Select options={columns.map((name) => ({ value: name, label: name }))} /></Form.Item>
        <Form.Item name="task" label={labels.task} rules={[{ required: true }]}><Select options={["auto", "classification", "regression"].map((value) => ({ value, label: value }))} /></Form.Item>
        <Form.Item name="total_epochs" label={labels.total_epochs} rules={[{ required: true }]}><InputNumber min={1} max={10000} style={{ width: "100%" }} /></Form.Item>
      </Form>
    </Modal>

    <Modal title={labels.checkpoints} open={Boolean(resumeJob)} footer={null} onCancel={() => setResumeJob(null)}>
      <Table rowKey="path" size="small" pagination={false} dataSource={checkpoints} columns={[
        { title: labels.checkpoints, dataIndex: "path", key: "path" },
        { title: t.model.actions, key: "action", width: 80, render: (_: unknown, checkpoint: TrainingCheckpoint) => <Button aria-label={`${labels.resume} ${checkpoint.path}`} icon={<PlayCircleOutlined />} onClick={() => void resumeFrom(checkpoint)} /> },
      ]} />
    </Modal>

    <Drawer title={labels.details} open={Boolean(detail)} onClose={() => setDetail(null)} width="min(760px, 100vw)">
      {detail && <Descriptions bordered column={1} size="small">
        <Descriptions.Item label={labels.dataset_artifact}>{detail.dataset_artifact_id || "-"}</Descriptions.Item>
        <Descriptions.Item label={labels.model_artifact}>{detail.model_artifact_id || "-"}</Descriptions.Item>
        <Descriptions.Item label={labels.model_library}>{detail.model_library_id || "-"}</Descriptions.Item>
        <Descriptions.Item label={labels.feature_schema}><JsonValue value={detail.feature_schema} /></Descriptions.Item>
        <Descriptions.Item label={labels.target_schema}><JsonValue value={detail.target_schema} /></Descriptions.Item>
        <Descriptions.Item label={labels.preprocessing}><JsonValue value={detail.preprocessing} /></Descriptions.Item>
        <Descriptions.Item label={labels.metrics}><JsonValue value={detail.metrics} /></Descriptions.Item>
        <Descriptions.Item label={labels.logs}><JsonValue value={detail.logs} /></Descriptions.Item>
        <Descriptions.Item label={labels.error_code}>{detail.error_code || detail.error_message || "-"}</Descriptions.Item>
      </Descriptions>}
    </Drawer>
  </AppLayout>;
}
