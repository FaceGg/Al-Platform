import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { lazy, Suspense } from "react";
import { ConfigProvider, theme as antTheme, App as AntApp, Spin } from "antd";
// antd 根包 locale 路径（antd/locale/zh_CN）是 CJS——vite build 的 interop
// 会包成 {default: …} 传给 ConfigProvider，antd 读不到 Pagination 等分段
// 而回落内置英文（实测「10 / page」不随语言变）。es 路径为 ESM，无 interop。
import zhCN from "antd/es/locale/zh_CN";
import enUS from "antd/es/locale/en_US";
import { useTheme } from "./stores/themeContext";
import { useI18n } from "./i18n";
import ProtectedRoute from "./components/ProtectedRoute";
import PageErrorBoundary from "./components/PageErrorBoundary";

const LoginPage = lazy(() => import("./pages/LoginPage"));
const RegisterPage = lazy(() => import("./pages/RegisterPage"));
const PortalPage = lazy(() => import("./pages/PortalPage"));
const AlgoOverviewPage = lazy(() => import("./pages/AlgoOverviewPage"));
const InfraOverviewPage = lazy(() => import("./pages/InfraOverviewPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const ProjectListPage = lazy(() => import("./pages/ProjectListPage"));
const ProjectDetailPage = lazy(() => import("./pages/ProjectDetailPage"));
const WorkspacePage = lazy(() => import("./pages/WorkspacePage"));
const TemplateWizardPage = lazy(() => import("./pages/TemplateWizardPage"));
const ModelLibraryPage = lazy(() => import("./pages/ModelLibraryPage"));
const DataManagePage = lazy(() => import("./pages/DataManagePage"));
const UserManagementPage = lazy(() => import("./pages/UserManagementPage"));
const KnowledgeBasePage = lazy(() => import("./pages/KnowledgeBasePage"));
const KnowledgeDetailPage = lazy(() => import("./pages/KnowledgeDetailPage"));
const KnowledgeGraphPage = lazy(() => import("./pages/KnowledgeGraphPage"));
const AutoMLPage = lazy(() => import("./pages/AutoMLPage"));
const AutoMLTaskPage = lazy(() => import("./pages/AutoMLTaskPage"));
const TrainingJobsPage = lazy(() => import("./pages/TrainingJobsPage"));
const MonitorPage = lazy(() => import("./pages/MonitorPage"));
const AlgorithmCatalogPage = lazy(() => import("./pages/AlgorithmCatalogPage"));
const APIMarketplacePage = lazy(() => import("./pages/APIMarketplacePage"));
const AnnotationPage = lazy(() => import("./pages/AnnotationPage"));
const DataAnnotationPage = lazy(() => import("./pages/DataAnnotationPage"));
const OrchestrationPage = lazy(() => import("./pages/OrchestrationPage"));
const DemoLoopPage = lazy(() => import("./pages/DemoLoopPage"));
const DemoLoopDetailPage = lazy(() => import("./pages/DemoLoopDetailPage"));
const ComputeResourcePage = lazy(() => import("./pages/ComputeResourcePage"));
const KubernetesPage = lazy(() => import("./pages/KubernetesPage"));
const JobRunsPage = lazy(() => import("./pages/JobRunsPage"));
const NotebookPage = lazy(() => import("./pages/NotebookPage"));
const ImageCatalogPage = lazy(() => import("./pages/ImageCatalogPage"));
const ClusterGovernancePage = lazy(() => import("./pages/ClusterGovernancePage"));
const LLMGatewayPage = lazy(() => import("./pages/LLMGatewayPage"));
const KnowledgeCenterPage = lazy(() => import("./pages/KnowledgeCenterPage"));
const PromptTemplatesPage = lazy(() => import("./pages/PromptTemplatesPage"));
const AnnouncementsAdminPage = lazy(() => import("./pages/AnnouncementsAdminPage"));
const AuditLogPage = lazy(() => import("./pages/AuditLogPage"));
const SystemSettingsPage = lazy(() => import("./pages/SystemSettingsPage"));
const AgentCenterPage = lazy(() => import("./pages/AgentCenterPage"));
const AgentRunDetailPage = lazy(() => import("./pages/AgentRunDetailPage"));
const AgentSkillsPage = lazy(() => import("./pages/AgentSkillsPage"));
const AgentSkillReposPage = lazy(() => import("./pages/AgentSkillReposPage"));
const AIChatPage = lazy(() => import("./pages/AIChatPage"));
const LLMUsageStatsPage = lazy(() => import("./pages/LLMUsageStatsPage"));
const QualityScenesPage = lazy(() => import("./pages/QualityScenesPage"));
const QualityStationsPage = lazy(() => import("./pages/QualityStationsPage"));
const ProductionRecordsPage = lazy(() => import("./pages/ProductionRecordsPage"));
const QualityAlertsPage = lazy(() => import("./pages/QualityAlertsPage"));
const QualityDispositionPage = lazy(() => import("./pages/QualityDispositionPage"));
const QualitySopsPage = lazy(() => import("./pages/QualitySopsPage"));
const QualityDashboardPage = lazy(() => import("./pages/QualityDashboardPage"));
const QualityMonitorPage = lazy(() => import("./pages/QualityMonitorPage"));
const QualityTrendsPage = lazy(() => import("./pages/QualityTrendsPage"));
const QualitySpcPage = lazy(() => import("./pages/QualitySpcPage"));
const DriftMonitorPage = lazy(() => import("./pages/DriftMonitorPage"));
const ReleaseGovernancePage = lazy(() => import("./pages/ReleaseGovernancePage"));
const AuditQaPage = lazy(() => import("./pages/AuditQaPage"));
const QualityNcrPage = lazy(() => import("./pages/QualityNcrPage"));
const QualityD8Page = lazy(() => import("./pages/QualityD8Page"));
const QualityCasesPage = lazy(() => import("./pages/QualityCasesPage"));
const QualityKnowledgePage = lazy(() => import("./pages/QualityKnowledgePage"));
const QualityTracePage = lazy(() => import("./pages/QualityTracePage"));
const QualityReportsPage = lazy(() => import("./pages/QualityReportsPage"));
const QualityControlPlanPage = lazy(() => import("./pages/QualityControlPlanPage"));
const QualityMsaPage = lazy(() => import("./pages/QualityMsaPage"));
const QualityFmeaPage = lazy(() => import("./pages/QualityFmeaPage"));
const QualityIqcPage = lazy(() => import("./pages/QualityIqcPage"));
const HelpCenterPage = lazy(() => import("./pages/HelpCenterPage"));
const ApprovalCenterPage = lazy(() => import("./pages/ApprovalCenterPage"));
const AgentActionAuditPage = lazy(() => import("./pages/AgentActionAuditPage"));
const NotificationManagementPage = lazy(() => import("./pages/NotificationManagementPage"));

const LIGHT_TOKENS = {
  // 主色对齐 v2-btn.primary（浅色主题 --v2-blue 渐变起点 #1a6fc4），
  // 消除"工作台深蓝、算法平台浅蓝"的两套观感
  colorPrimary: "#1A6FC4",
  colorSuccess: "#47C3A0",
  colorWarning: "#D9AC52",
  colorError: "#E66F75",
  colorInfo: "#1A6FC4",
  borderRadius: 14,
  borderRadiusLG: 20,
  // 自托管开源字体（SIL OFL 1.1）：见 public/fonts/fonts.css 与 styles/global.css
  fontFamily: "'Noto Sans SC', sans-serif",
  colorBgContainer: "#FFFFFF",
  colorBgLayout: "#EDF5F7",
  colorBgElevated: "#F5FAFB",
  colorBorder: "rgba(45, 102, 119, 0.18)",
  colorText: "#142A33",
  colorTextSecondary: "#57707B",
};

const DARK_TOKENS = {
  // 主色对齐 v2-btn.primary 深色渐变（#2f9bf5 → #1d6fd0）的深端，
  // 与门户/智能体中心的深蓝观感一致
  colorPrimary: "#1D6FD0",
  colorSuccess: "#47C3A0",
  colorWarning: "#D9AC52",
  colorError: "#E66F75",
  colorInfo: "#1D6FD0",
  borderRadius: 10,
  borderRadiusLG: 14,
  fontFamily: "'Noto Sans SC', sans-serif",
  colorBgContainer: "#16223a",
  colorBgLayout: "#0d1420",
  colorBgElevated: "#1b2a47",
  colorBorder: "#24344f",
  colorText: "#D8E2F0",
  colorTextSecondary: "#8FA8C4",
};

function AppContent() {
  const { theme } = useTheme();
  // antd 内建文案（分页「条/页」、空态、确认按钮等）跟随界面语言——
  // 此前从未传 locale，中文界面下全平台 antd 文案一直是英文（2026-12-14 用户反馈）
  const { lang } = useI18n();
  const isDark = theme === "dark";

  return (
    <ConfigProvider
      locale={lang === "zh" ? zhCN : enUS}
      theme={{
        algorithm: isDark ? antTheme.darkAlgorithm : antTheme.defaultAlgorithm,
        token: isDark ? DARK_TOKENS : LIGHT_TOKENS,
      }}
    >
      <AntApp>
        <Suspense fallback={<div style={{ display: "grid", minHeight: "100vh", placeItems: "center" }}><Spin size="large" /></div>}>
          <BrowserRouter>
            <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/" element={<ProtectedRoute><PortalPage /></ProtectedRoute>} />
            <Route path="/dashboard" element={<ProtectedRoute><DashboardPage /></ProtectedRoute>} />
            <Route path="/algo" element={<ProtectedRoute><AlgoOverviewPage /></ProtectedRoute>} />
            <Route path="/infra" element={<ProtectedRoute><InfraOverviewPage /></ProtectedRoute>} />
            <Route path="/projects" element={<ProtectedRoute><ProjectListPage /></ProtectedRoute>} />
            <Route path="/projects/:projectId" element={<ProtectedRoute><ProjectDetailPage /></ProtectedRoute>} />
            <Route path="/workspace/:workflowId" element={<ProtectedRoute><WorkspacePage /></ProtectedRoute>} />
            <Route path="/template/:templateId" element={<ProtectedRoute><TemplateWizardPage /></ProtectedRoute>} />
            <Route path="/models" element={<ProtectedRoute><ModelLibraryPage /></ProtectedRoute>} />
            <Route path="/data" element={<ProtectedRoute><DataManagePage /></ProtectedRoute>} />
            <Route path="/admin/users" element={<ProtectedRoute><UserManagementPage /></ProtectedRoute>} />
            <Route path="/admin/announcements" element={<ProtectedRoute><AnnouncementsAdminPage /></ProtectedRoute>} />
            <Route path="/admin/audit" element={<ProtectedRoute><AuditLogPage /></ProtectedRoute>} />
            <Route path="/admin/settings" element={<ProtectedRoute><SystemSettingsPage /></ProtectedRoute>} />
            <Route path="/llm-gateway" element={<ProtectedRoute><LLMGatewayPage /></ProtectedRoute>} />
            <Route path="/admin/llm-usage" element={<ProtectedRoute><LLMUsageStatsPage /></ProtectedRoute>} />
            <Route path="/knowledge-center" element={<ProtectedRoute><KnowledgeCenterPage /></ProtectedRoute>} />
            <Route path="/prompt-templates" element={<ProtectedRoute><PromptTemplatesPage /></ProtectedRoute>} />
            <Route path="/agent" element={<ProtectedRoute><PageErrorBoundary pageName="智能体中心"><AgentCenterPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/agent/task/:runId" element={<ProtectedRoute><PageErrorBoundary pageName="智能体任务详情"><AgentRunDetailPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/knowledge" element={<ProtectedRoute><KnowledgeBasePage /></ProtectedRoute>} />
            <Route path="/knowledge/:kbId" element={<ProtectedRoute><KnowledgeDetailPage /></ProtectedRoute>} />
            <Route path="/knowledge-graph" element={<ProtectedRoute><KnowledgeGraphPage /></ProtectedRoute>} />
            <Route path="/agent/audit-qa" element={<ProtectedRoute><PageErrorBoundary pageName="审计问答"><AuditQaPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/agent/skills" element={<ProtectedRoute><PageErrorBoundary pageName="已安装技能"><AgentSkillsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/agent/skill-repos" element={<ProtectedRoute><PageErrorBoundary pageName="技能仓库"><AgentSkillReposPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/automl" element={<ProtectedRoute><PageErrorBoundary pageName="自动建模"><AutoMLPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/automl/task/:taskId" element={<ProtectedRoute><PageErrorBoundary pageName="自动建模任务"><AutoMLTaskPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/training" element={<ProtectedRoute><TrainingJobsPage /></ProtectedRoute>} />
            <Route path="/monitor" element={<ProtectedRoute><MonitorPage /></ProtectedRoute>} />
            <Route path="/algorithms" element={<ProtectedRoute><AlgorithmCatalogPage /></ProtectedRoute>} />
            <Route path="/api-marketplace" element={<ProtectedRoute><APIMarketplacePage /></ProtectedRoute>} />
            <Route path="/annotations" element={<ProtectedRoute><AnnotationPage /></ProtectedRoute>} />
            <Route path="/data-annotation" element={<ProtectedRoute><DataAnnotationPage /></ProtectedRoute>} />
            <Route path="/orchestration" element={<ProtectedRoute><OrchestrationPage /></ProtectedRoute>} />
            <Route path="/demo-loop" element={<ProtectedRoute><PageErrorBoundary pageName="自动化闭环"><DemoLoopPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/demo-loop/:loopId" element={<ProtectedRoute><PageErrorBoundary pageName="闭环任务详情"><DemoLoopDetailPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/compute" element={<ProtectedRoute><ComputeResourcePage /></ProtectedRoute>} />
            <Route path="/kubernetes" element={<ProtectedRoute><PageErrorBoundary pageName="Kubernetes"><KubernetesPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/kubernetes/jobs" element={<ProtectedRoute><PageErrorBoundary pageName="作业运行"><JobRunsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/notebooks" element={<ProtectedRoute><PageErrorBoundary pageName="Notebook"><NotebookPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/images" element={<ProtectedRoute><PageErrorBoundary pageName="镜像目录"><ImageCatalogPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/cluster-governance" element={<ProtectedRoute><PageErrorBoundary pageName="集群治理"><ClusterGovernancePage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/chat" element={<ProtectedRoute><AIChatPage /></ProtectedRoute>} />
            <Route path="/quality/scenes" element={<ProtectedRoute><PageErrorBoundary pageName="场景管理"><QualityScenesPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/stations" element={<ProtectedRoute><PageErrorBoundary pageName="工位与设备"><QualityStationsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/production-records" element={<ProtectedRoute><PageErrorBoundary pageName="生产记录"><ProductionRecordsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/alerts" element={<ProtectedRoute><PageErrorBoundary pageName="预警中心"><QualityAlertsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/disposition" element={<ProtectedRoute><PageErrorBoundary pageName="处置工作台"><QualityDispositionPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/sops" element={<ProtectedRoute><PageErrorBoundary pageName="SOP 维护"><QualitySopsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/ncr" element={<ProtectedRoute><PageErrorBoundary pageName="NCR-CAPA"><QualityNcrPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/d8" element={<ProtectedRoute><PageErrorBoundary pageName="8D 报告"><QualityD8Page /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/cases" element={<ProtectedRoute><PageErrorBoundary pageName="案例中心"><QualityCasesPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/knowledge" element={<ProtectedRoute><PageErrorBoundary pageName="质量知识库"><QualityKnowledgePage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/trace" element={<ProtectedRoute><PageErrorBoundary pageName="批次追溯"><QualityTracePage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/reports" element={<ProtectedRoute><PageErrorBoundary pageName="质量报告"><QualityReportsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/control-plans" element={<ProtectedRoute><PageErrorBoundary pageName="动态控制计划"><QualityControlPlanPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/msa" element={<ProtectedRoute><PageErrorBoundary pageName="MSA 分析"><QualityMsaPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/fmea" element={<ProtectedRoute><PageErrorBoundary pageName="FMEA"><QualityFmeaPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/iqc" element={<ProtectedRoute><PageErrorBoundary pageName="来料检验与 SCAR"><QualityIqcPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/dashboard" element={<ProtectedRoute><PageErrorBoundary pageName="质量驾驶舱"><QualityDashboardPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/monitor" element={<ProtectedRoute><PageErrorBoundary pageName="实时生产监控"><QualityMonitorPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/trends" element={<ProtectedRoute><PageErrorBoundary pageName="趋势与帕累托"><QualityTrendsPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/quality/spc" element={<ProtectedRoute><PageErrorBoundary pageName="SPC 过程控制"><QualitySpcPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/algo/drift" element={<ProtectedRoute><PageErrorBoundary pageName="漂移监控"><DriftMonitorPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/algo/release-governance" element={<ProtectedRoute><PageErrorBoundary pageName="发布治理与影子"><ReleaseGovernancePage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/help" element={<ProtectedRoute><HelpCenterPage /></ProtectedRoute>} />
            <Route path="/approvals" element={<ProtectedRoute><PageErrorBoundary pageName="审批中心"><ApprovalCenterPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/notifications" element={<ProtectedRoute><PageErrorBoundary pageName="通知管理"><NotificationManagementPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="/admin/agent-audit" element={<ProtectedRoute><PageErrorBoundary pageName="动作审计"><AgentActionAuditPage /></PageErrorBoundary></ProtectedRoute>} />
            <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </BrowserRouter>
        </Suspense>
      </AntApp>
    </ConfigProvider>
  );
}

export default function App() {
  return <AppContent />;
}
