/** 智能体技能管理（智能体中心 / 已安装技能，2026-12-14 用户需求）。
 *
 *  三栏布局（参照用户提供的截图）：
 *   左「技能库」：卡片列表（多选框/图标/名称/摘要/来源标签），点击卡片预览；
 *   中「文件树」：SKILL.md 与 references/、scripts/ 附加文件，上传/新建文件，
 *     底部元数据（技能版本/安全分级/所属分类/来源方式）；
 *   右「查看器」：SKILL.md 预览（marked 渲染，DemoLoopPage 先例）/代码/在线编辑。
 *  顶部：仓库下拉 + 刷新/上传技能/从仓库注册/新增 Skill；工具条：搜索、
 *  规范校验（SKILL.md v1）、批量导出（JSON bundle 下载）、卸载、依赖编排
 * （frontmatter dependencies 解析成图 + 缺失/循环检测）。
 *
 *  授权：读 = 登录用户，写 = 平台管理员（与后端 get_current_admin 一致，
 *  非管理员隐藏写按钮）。API 契约见 src/api/agentSkills.ts。
 */
import {
  ApiOutlined,
  ApartmentOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  CloudUploadOutlined,
  DeleteOutlined,
  DownloadOutlined,
  FileAddOutlined,
  FileMarkdownOutlined,
  FileTextOutlined,
  ReloadOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import {
  Button,
  Checkbox,
  Empty,
  Form,
  Input,
  Modal,
  Popconfirm,
  Segmented,
  Select,
  Space,
  Spin,
  Tag,
  Tooltip,
  Upload,
  message,
} from "antd";
import type { UploadFile } from "antd";
import { marked } from "marked";
import { useCallback, useEffect, useMemo, useState } from "react";
import AppLayout from "../components/AppLayout";
import V2PageFrame from "../components/V2PageFrame";
import {
  batchExport,
  createSkill,
  getDependencyGraph,
  installFromRepository,
  listFiles,
  listRepositories,
  listRepositoryCatalog,
  listSkills,
  readFile,
  saveFile,
  uninstallSkill,
  uploadSkillFiles,
  validateSkill,
  type AgentSkill,
  type CatalogEntry,
  type DependencyGraph,
  type FileEntry,
  type SkillRepository,
  type ValidationResult,
} from "../api/agentSkills";
import { formatApiError } from "../api/client";
import { useI18n } from "../i18n";

const SAFETY_OPTIONS = ["L1-辅助", "L2-平台治理", "L3-写操作（人工确认）", "L4-高危域"];

const ICON_COLORS = ["#1d6dfc", "#12b76a", "#f79009", "#9f6dfc", "#ef4544", "#0ba5ec"];

function iconColor(name: string): string {
  let hash = 0;
  for (let i = 0; i < name.length; i += 1) hash = (hash * 31 + name.charCodeAt(i)) % 997;
  return ICON_COLORS[hash % ICON_COLORS.length];
}

function safetyTagColor(safety: string): string {
  if (safety.startsWith("L3") || safety.startsWith("L4")) return "volcano";
  if (safety.startsWith("L2")) return "purple";
  return "blue";
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

export default function AgentSkillsPage() {
  const { lang } = useI18n();
  const zh = lang === "zh";
  const isAdmin = localStorage.getItem("role") === "admin";

  const copy = useMemo(
    () => (zh ? {
      desc: "浏览工作区技能，从仓库安装或更新，查看文件树并在线编辑",
      refresh: "刷新",
      uploadSkill: "上传技能",
      register: "从仓库注册",
      newSkill: "新增 Skill",
      searchPlaceholder: "按名称、摘要、作者、提供商或标签搜索",
      specCheck: "规范校验",
      batchExport: "批量导出",
      uninstall: "卸载",
      depOrch: "依赖编排",
      installedCount: "已安装技能",
      viewCount: "当前视图",
      versionProtocol: "版本协议",
      library: "技能库",
      installedUnit: "个已安装",
      selectAll: "全选",
      previewing: "预览中",
      fileTree: "文件树",
      uploadHint: "未选择文件夹，正在上传到 /",
      progressiveNote: "按渐进式披露规范，可按需挂载 references/（行业标准表）与 scripts/（工程校验脚本）。",
      skillVersion: "技能版本",
      safetyLevel: "安全分级",
      categoryLabel: "所属分类",
      sourceWay: "来源方式",
      view: "查看",
      edit: "编辑",
      previewMode: "预览",
      codeMode: "代码",
      save: "保存",
      cancel: "取消",
      savedOk: "已保存",
      loadFailed: "技能加载失败",
      noSkillSelected: "左侧选择一个技能查看文件树",
      noFileSelected: "选择左侧文件查看内容",
      pickFileHint: "点击文件查看内容；SKILL.md 支持预览与在线编辑",
      localTag: "本地",
      repoTag: "仓库",
      privateTag: "private",
      sourceCreated: "手动新建",
      sourceUpload: "本地上传",
      sourceRepo: "仓库注册",
      uninstallConfirm: "确认卸载选中的技能？卸载后可从仓库重新注册。",
      uninstallOk: "已卸载",
      exportOk: "已导出",
      specRunning: "校验中…",
      specPass: "通过",
      specFail: "未通过",
      specScopeSelected: (n: number) => `将校验选中的 ${n} 个技能`,
      specScopeAll: (n: number) => `未勾选技能，将校验当前视图全部 ${n} 个`,
      issueError: "错误",
      issueWarning: "警告",
      issueInfo: "提示",
      depsMissing: "缺失依赖（引用了未安装的技能）",
      depsCycles: "循环依赖",
      depsNone: "无依赖",
      depsTitle: "依赖编排",
      createTitle: "新增 Skill",
      createOk: "已创建",
      fieldName: "技能名（kebab-case，如 welding-param-advisor）",
      fieldDesc: "摘要",
      fieldVersion: "版本",
      fieldSafety: "安全分级",
      fieldCategory: "所属分类",
      fieldTags: "标签",
      fieldAuthor: "作者",
      fieldProvider: "提供商",
      fieldSkillMd: "SKILL.md（留空自动生成起始模板）",
      uploadTitle: "上传技能",
      uploadMergeTitle: "上传到技能",
      uploadTarget: "目标技能名",
      uploadMergeHint: "文件将合并进该技能（SKILL.md 覆盖同名文件）",
      uploadChoose: "点击或拖拽选择文件/文件夹",
      uploadEmpty: "尚未选择文件",
      uploadSubmit: "开始上传",
      uploadOk: "上传成功",
      registerTitle: "从仓库注册",
      registerInstalled: "已安装",
      registerInstall: "安装",
      registerUpdate: "更新",
      registerOk: (n: string, v: string) => `已注册 ${n} ${v}`,
      registerLoadFailed: "仓库目录加载失败",
      newFileTitle: "新建文件",
      newFilePlaceholder: "references/新文件.md",
      newFileOk: "文件已创建",
      uploadPick: "选择文件/文件夹",
    } : {
      desc: "Browse workspace skills, install or update from repositories, view file trees and edit online",
      refresh: "Refresh",
      uploadSkill: "Upload skill",
      register: "Register from repo",
      newSkill: "New Skill",
      searchPlaceholder: "Search by name, summary, author, provider or tags",
      specCheck: "Spec check",
      batchExport: "Export",
      uninstall: "Uninstall",
      depOrch: "Dependencies",
      installedCount: "Installed",
      viewCount: "In view",
      versionProtocol: "Protocol",
      library: "Skill library",
      installedUnit: "installed",
      selectAll: "All",
      previewing: "Previewing",
      fileTree: "File tree",
      uploadHint: "No folder selected, uploading to /",
      progressiveNote: "Per progressive disclosure, mount references/ (industry tables) and scripts/ (validation scripts) on demand.",
      skillVersion: "Version",
      safetyLevel: "Safety",
      categoryLabel: "Category",
      sourceWay: "Source",
      view: "View",
      edit: "Edit",
      previewMode: "Preview",
      codeMode: "Code",
      save: "Save",
      cancel: "Cancel",
      savedOk: "Saved",
      loadFailed: "Failed to load skills",
      noSkillSelected: "Select a skill on the left to view its file tree",
      noFileSelected: "Select a file to view content",
      pickFileHint: "Click a file to view; SKILL.md supports preview and online editing",
      localTag: "Local",
      repoTag: "Repo",
      privateTag: "private",
      sourceCreated: "Created",
      sourceUpload: "Uploaded",
      sourceRepo: "Repo",
      uninstallConfirm: "Uninstall selected skills? They can be re-registered from the repository.",
      uninstallOk: "Uninstalled",
      exportOk: "Exported",
      specRunning: "Validating…",
      specPass: "Pass",
      specFail: "Fail",
      specScopeSelected: (n: number) => `Validate ${n} selected skills`,
      specScopeAll: (n: number) => `No selection: validating all ${n} skills in view`,
      issueError: "Error",
      issueWarning: "Warning",
      issueInfo: "Info",
      depsMissing: "Missing dependencies (reference uninstalled skills)",
      depsCycles: "Dependency cycles",
      depsNone: "No dependencies",
      depsTitle: "Dependency orchestration",
      createTitle: "New Skill",
      createOk: "Created",
      fieldName: "Skill name (kebab-case, e.g. welding-param-advisor)",
      fieldDesc: "Description",
      fieldVersion: "Version",
      fieldSafety: "Safety level",
      fieldCategory: "Category",
      fieldTags: "Tags",
      fieldAuthor: "Author",
      fieldProvider: "Provider",
      fieldSkillMd: "SKILL.md (leave empty to auto-generate a starter template)",
      uploadTitle: "Upload skill",
      uploadMergeTitle: "Upload into skill",
      uploadTarget: "Target skill name",
      uploadMergeHint: "Files merge into the skill (SKILL.md overwrites the same path)",
      uploadChoose: "Click or drag files / folders",
      uploadEmpty: "No files selected",
      uploadSubmit: "Upload",
      uploadOk: "Uploaded",
      registerTitle: "Register from repository",
      registerInstalled: "Installed",
      registerInstall: "Install",
      registerUpdate: "Update",
      registerOk: (n: string, v: string) => `Registered ${n} ${v}`,
      registerLoadFailed: "Failed to load repository catalog",
      newFileTitle: "New file",
      newFilePlaceholder: "references/new-file.md",
      newFileOk: "File created",
      uploadPick: "Pick files / folders",
    }), [zh]);

  const [skills, setSkills] = useState<AgentSkill[]>([]);
  const [repos, setRepos] = useState<SkillRepository[]>([]);
  const [repoId, setRepoId] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [checkedIds, setCheckedIds] = useState<string[]>([]);
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [currentPath, setCurrentPath] = useState<string>("SKILL.md");
  const [fileContent, setFileContent] = useState<string>("");
  const [fileLoading, setFileLoading] = useState(false);
  const [viewMode, setViewMode] = useState<"view" | "edit">("view");
  const [renderMode, setRenderMode] = useState<"preview" | "code">("preview");
  const [editText, setEditText] = useState("");
  const [saving, setSaving] = useState(false);

  const [createOpen, setCreateOpen] = useState(false);
  const [createForm] = Form.useForm();
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadMerge, setUploadMerge] = useState(false);
  const [uploadItems, setUploadItems] = useState<{ path: string; file: File }[]>([]);
  const [uploadTarget, setUploadTarget] = useState("");
  const [uploadDesc, setUploadDesc] = useState("");
  const [uploadBusy, setUploadBusy] = useState(false);
  const [registerOpen, setRegisterOpen] = useState(false);
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [installing, setInstalling] = useState<string | null>(null);
  const [validateOpen, setValidateOpen] = useState(false);
  const [validateResults, setValidateResults] = useState<ValidationResult[]>([]);
  const [validateBusy, setValidateBusy] = useState(false);
  const [depsOpen, setDepsOpen] = useState(false);
  const [depsGraph, setDepsGraph] = useState<DependencyGraph | null>(null);
  const [newFileOpen, setNewFileOpen] = useState(false);
  const [newFilePath, setNewFilePath] = useState("");

  const current = useMemo(
    () => skills.find((item) => item.id === currentId) ?? null,
    [skills, currentId],
  );

  const filtered = useMemo(() => {
    const text = keyword.trim().toLowerCase();
    if (!text) return skills;
    return skills.filter((item) => (
      item.name.toLowerCase().includes(text)
      || item.description.toLowerCase().includes(text)
      || item.author.toLowerCase().includes(text)
      || item.provider.toLowerCase().includes(text)
      || item.category.toLowerCase().includes(text)
      || item.tags.some((tag) => tag.toLowerCase().includes(text))
    ));
  }, [skills, keyword]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [skillItems, repoItems] = await Promise.all([listSkills(), listRepositories()]);
      setSkills(skillItems);
      setRepos(repoItems);
      setRepoId((prev) => prev || (repoItems[0]?.id ?? ""));
      setCurrentId((prev) => (
        prev && skillItems.some((item) => item.id === prev)
          ? prev
          : (skillItems[0]?.id ?? null)
      ));
      setCheckedIds((prev) => prev.filter((id) => skillItems.some((item) => item.id === id)));
    } catch (error) {
      message.error(formatApiError(error, copy.loadFailed));
    } finally {
      setLoading(false);
    }
  }, [copy.loadFailed]);

  useEffect(() => { void load(); }, [load]);

  const refreshFiles = useCallback(async (skillId: string) => {
    try {
      setFiles(await listFiles(skillId));
    } catch {
      setFiles([]);
    }
  }, []);

  const openFile = useCallback(async (skillId: string, path: string) => {
    setCurrentPath(path);
    setViewMode("view");
    setFileLoading(true);
    try {
      const data = await readFile(skillId, path);
      setFileContent(data.content);
    } catch {
      setFileContent("");
      message.error(formatApiError(null, copy.loadFailed));
    } finally {
      setFileLoading(false);
    }
  }, [copy.loadFailed]);

  // 选中技能变化 → 加载文件树并默认打开 SKILL.md
  useEffect(() => {
    if (!currentId) {
      setFiles([]);
      setFileContent("");
      return;
    }
    void refreshFiles(currentId);
    void openFile(currentId, "SKILL.md");
  }, [currentId, refreshFiles, openFile]);

  const startEdit = () => {
    setEditText(fileContent);
    setViewMode("edit");
  };

  const saveEdit = async () => {
    if (!currentId) return;
    setSaving(true);
    try {
      await saveFile(currentId, currentPath, editText);
      setFileContent(editText);
      setViewMode("view");
      message.success(copy.savedOk);
      void refreshFiles(currentId);
      void load();
    } catch (error) {
      message.error(formatApiError(error, copy.savedOk));
    } finally {
      setSaving(false);
    }
  };

  const targets = useMemo(
    () => (checkedIds.length > 0 ? checkedIds : filtered.map((item) => item.id)),
    [checkedIds, filtered],
  );

  const allChecked = filtered.length > 0 && checkedIds.length === filtered.length;
  const toggleAll = () => setCheckedIds(allChecked ? [] : filtered.map((item) => item.id));
  const toggleOne = (id: string) => setCheckedIds((prev) => (
    prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
  ));

  const runSpecCheck = async () => {
    if (targets.length === 0) return;
    setValidateOpen(true);
    setValidateBusy(true);
    setValidateResults([]);
    try {
      const results: ValidationResult[] = [];
      for (const id of targets) {
        results.push(await validateSkill(id));
      }
      setValidateResults(results);
    } catch (error) {
      message.error(formatApiError(error, copy.loadFailed));
      setValidateOpen(false);
    } finally {
      setValidateBusy(false);
    }
  };

  const runBatchExport = async () => {
    if (targets.length === 0) return;
    try {
      const bundle = await batchExport(targets);
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `agent-skills-bundle-${new Date().toISOString().slice(0, 10)}.json`;
      anchor.click();
      URL.revokeObjectURL(url);
      message.success(`${copy.exportOk} (${bundle.skills.length})`);
    } catch (error) {
      message.error(formatApiError(error, copy.loadFailed));
    }
  };

  const runUninstall = async () => {
    for (const id of checkedIds) {
      try {
        await uninstallSkill(id);
      } catch (error) {
        message.error(formatApiError(error, copy.loadFailed));
      }
    }
    message.success(copy.uninstallOk);
    setCheckedIds([]);
    await load();
  };

  const openRegister = async () => {
    setRegisterOpen(true);
    setCatalogLoading(true);
    try {
      const activeRepo = repoId || repos[0]?.id || "";
      setCatalog(activeRepo ? await listRepositoryCatalog(activeRepo) : []);
    } catch (error) {
      message.error(formatApiError(error, copy.registerLoadFailed));
      setCatalog([]);
    } finally {
      setCatalogLoading(false);
    }
  };

  const installEntry = async (name: string) => {
    const activeRepo = repoId || repos[0]?.id || "";
    if (!activeRepo) return;
    setInstalling(name);
    try {
      const installedSkill = await installFromRepository(activeRepo, name);
      message.success(copy.registerOk(installedSkill.name, installedSkill.version));
      await load();
      setCatalog(await listRepositoryCatalog(activeRepo));
    } catch (error) {
      message.error(formatApiError(error, copy.registerLoadFailed));
    } finally {
      setInstalling(null);
    }
  };

  const openDeps = async () => {
    setDepsOpen(true);
    try {
      setDepsGraph(await getDependencyGraph());
    } catch (error) {
      message.error(formatApiError(error, copy.loadFailed));
      setDepsOpen(false);
    }
  };

  const submitCreate = async () => {
    const values = await createForm.validateFields();
    try {
      const created = await createSkill({
        name: values.name.trim(),
        description: values.description || "",
        version: values.version || "v1.0.0",
        safety_level: values.safety_level || "L1-辅助",
        category: values.category || "通用",
        tags: values.tags || [],
        author: values.author || "",
        provider: values.provider || "",
        skill_md: values.skill_md || "",
      });
      message.success(copy.createOk);
      setCreateOpen(false);
      createForm.resetFields();
      await load();
      setCurrentId(created.id);
    } catch (error) {
      message.error(formatApiError(error, copy.loadFailed));
    }
  };

  const openUploadNew = () => {
    setUploadMerge(false);
    setUploadItems([]);
    setUploadTarget("");
    setUploadDesc("");
    setUploadOpen(true);
  };

  const openUploadIntoCurrent = () => {
    if (!current) return;
    setUploadMerge(true);
    setUploadItems([]);
    setUploadTarget(current.name);
    setUploadDesc("");
    setUploadOpen(true);
  };

  const collectUploads = (fileList: UploadFile[]) => {
    setUploadItems(fileList.map((item) => {
      const raw = item.originFileObj;
      const relative = (raw as { webkitRelativePath?: string } | undefined)?.webkitRelativePath;
      return { path: relative || item.name, file: raw as File };
    }).filter((item) => Boolean(item.file)));
    // 目录上传时用顶层目录名预填目标技能名
    if (!uploadMerge && fileList.length > 0) {
      const relative = (fileList[0].originFileObj as { webkitRelativePath?: string } | undefined)?.webkitRelativePath;
      if (relative && relative.includes("/")) {
        setUploadTarget((prev) => prev || relative.split("/")[0]);
      }
    }
  };

  const submitUpload = async () => {
    if (!uploadTarget.trim() || uploadItems.length === 0) return;
    setUploadBusy(true);
    try {
      const uploaded = await uploadSkillFiles(uploadTarget.trim(), uploadDesc, uploadItems);
      message.success(copy.uploadOk);
      setUploadOpen(false);
      await load();
      setCurrentId(uploaded.id);
    } catch (error) {
      message.error(formatApiError(error, copy.loadFailed));
    } finally {
      setUploadBusy(false);
    }
  };

  const submitNewFile = async () => {
    if (!currentId || !newFilePath.trim()) return;
    try {
      await saveFile(currentId, newFilePath.trim(), "");
      message.success(copy.newFileOk);
      setNewFileOpen(false);
      setNewFilePath("");
      await refreshFiles(currentId);
      await load();
      void openFile(currentId, newFilePath.trim());
    } catch (error) {
      message.error(formatApiError(error, copy.loadFailed));
    }
  };

  const markdownHtml = useMemo(() => {
    const raw = viewMode === "edit" ? editText : fileContent;
    // 预览剥离 frontmatter（--- 围栏），正文从第一个标题开始（与截图口径一致）；
    // 代码/编辑模式保留原文。
    const lines = raw.split("\n");
    let body = raw;
    if (lines[0]?.trim() === "---") {
      const end = lines.findIndex((line, idx) => idx > 0 && line.trim() === "---");
      if (end > 0) body = lines.slice(end + 1).join("\n").replace(/^\n+/, "");
    }
    try {
      return marked.parse(body, { async: false }) as string;
    } catch {
      return "";
    }
  }, [viewMode, editText, fileContent]);

  const sourceLabel = (skill: AgentSkill) => (
    skill.source_type === "repo" ? copy.sourceRepo : skill.source_type === "upload" ? copy.sourceUpload : copy.sourceCreated
  );

  const specCheckTitle = checkedIds.length > 0
    ? copy.specScopeSelected(checkedIds.length)
    : copy.specScopeAll(filtered.length);

  return (
    <AppLayout>
      <V2PageFrame
        section="agent"
        navKey="agent_skills"
        desc={copy.desc}
        actions={
          <Space wrap>
            <Select
              value={repoId || undefined}
              onChange={(value: string) => setRepoId(value)}
              options={repos.map((repo) => ({ value: repo.id, label: repo.name }))}
              placeholder={zh ? "技能仓库" : "Repository"}
              style={{ minWidth: 200 }}
              data-testid="agent-skills-repo-select"
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>{copy.refresh}</Button>
            {isAdmin && <Button icon={<CloudUploadOutlined />} onClick={openUploadNew}>{copy.uploadSkill}</Button>}
            {isAdmin && <Button icon={<ApiOutlined />} onClick={() => void openRegister()}>{copy.register}</Button>}
            {isAdmin && (
              <Button type="primary" icon={<ThunderboltOutlined />} onClick={() => setCreateOpen(true)}>
                {copy.newSkill}
              </Button>
            )}
          </Space>
        }
      >
        <style>{`
          .agent-skills-md h1, .agent-skills-md h2, .agent-skills-md h3 { margin: 12px 0 8px; }
          .agent-skills-md table { border-collapse: collapse; margin: 8px 0; }
          .agent-skills-md th, .agent-skills-md td { border: 1px solid #d9e2f2; padding: 6px 10px; font-size: 13px; }
          .agent-skills-md th { background: #f4f7fd; }
          .agent-skills-md code { background: #f4f6fa; padding: 1px 5px; border-radius: 4px; font-size: 12.5px; }
          .agent-skills-md ul { padding-left: 20px; }
          .agent-skill-card-desc {
            display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
            overflow: hidden; font-size: 12.5px; color: #5b6b84; min-height: 34px;
          }
        `}</style>

        {/* 工具条：搜索 + 批量操作 + 右侧统计 */}
        <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", margin: "4px 0 14px" }}>
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder={copy.searchPlaceholder}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            style={{ width: 340 }}
            data-testid="agent-skills-search"
          />
          <Space wrap>
            <Tooltip title={specCheckTitle}>
              <Button icon={<SafetyCertificateOutlined />} onClick={() => void runSpecCheck()}>{copy.specCheck}</Button>
            </Tooltip>
            <Button icon={<DownloadOutlined />} onClick={() => void runBatchExport()}>{copy.batchExport}</Button>
            {isAdmin && (
              <Popconfirm
                title={copy.uninstallConfirm}
                onConfirm={() => void runUninstall()}
                disabled={checkedIds.length === 0}
              >
                <Button danger icon={<DeleteOutlined />} disabled={checkedIds.length === 0}>
                  {copy.uninstall}{checkedIds.length > 0 ? ` (${checkedIds.length})` : ""}
                </Button>
              </Popconfirm>
            )}
            <Button icon={<ApartmentOutlined />} onClick={() => void openDeps()}>{copy.depOrch}</Button>
          </Space>
          <div style={{ marginLeft: "auto", display: "flex", gap: 18, color: "#5b6b84", fontSize: 13 }}>
            <span>{copy.installedCount} <b style={{ color: "#10277c" }}>{skills.length}</b></span>
            <span>{copy.viewCount} <b style={{ color: "#10277c" }}>{filtered.length}</b></span>
            <span>{copy.versionProtocol} <b style={{ color: "#10277c" }}>SKILL.md v1</b></span>
          </div>
        </div>

        {/* 三栏主体 */}
        <div style={{ display: "flex", gap: 14, alignItems: "stretch" }}>
          {/* 左：技能库 */}
          <div
            data-testid="agent-skills-library"
            style={{
              width: 350, flexShrink: 0, border: "1px solid #e3eaf6", borderRadius: 12,
              background: "#fff", display: "flex", flexDirection: "column", maxHeight: 660,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", padding: "12px 14px", borderBottom: "1px solid #eef2f9" }}>
              <span style={{ fontWeight: 600, color: "#10277c" }}>{copy.library}</span>
              <Tag style={{ marginLeft: 8 }} color="blue">{skills.length} {copy.installedUnit}</Tag>
              <Checkbox
                style={{ marginLeft: "auto" }}
                checked={allChecked}
                onChange={toggleAll}
                data-testid="agent-skills-select-all"
              >
                {copy.selectAll}
              </Checkbox>
            </div>
            <Spin spinning={loading}>
              <div style={{ overflowY: "auto", padding: 10, display: "flex", flexDirection: "column", gap: 10, minHeight: 120 }}>
                {filtered.length === 0 && !loading ? <Empty description={copy.loadFailed} /> : null}
                {filtered.map((skill) => {
                  const active = skill.id === currentId;
                  return (
                    <div
                      key={skill.id}
                      data-testid={`agent-skill-card-${skill.name}`}
                      onClick={() => setCurrentId(skill.id)}
                      style={{
                        border: active ? "1.5px solid #1d6dfc" : "1px solid #e3eaf6",
                        borderRadius: 10,
                        padding: "10px 12px",
                        cursor: "pointer",
                        background: active ? "#f0f6ff" : "#fff",
                      }}
                    >
                      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                        <Checkbox
                          checked={checkedIds.includes(skill.id)}
                          onClick={(event) => event.stopPropagation()}
                          onChange={() => toggleOne(skill.id)}
                        />
                        <span
                          style={{
                            width: 26, height: 26, borderRadius: 8, flexShrink: 0,
                            background: `${iconColor(skill.name)}1a`, color: iconColor(skill.name),
                            display: "inline-flex", alignItems: "center", justifyContent: "center",
                          }}
                        >
                          <ThunderboltOutlined />
                        </span>
                        <span style={{ fontWeight: 600, color: "#10277c", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                          {skill.name}
                        </span>
                        {active ? <Tag color="processing" style={{ marginInlineEnd: 0 }}>● {copy.previewing}</Tag> : null}
                        <span style={{ marginLeft: "auto", color: "#8a97ad", fontSize: 12, flexShrink: 0 }}>
                          {skill.version}
                        </span>
                      </div>
                      <div className="agent-skill-card-desc" style={{ margin: "6px 0" }}>{skill.description}</div>
                      <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                        <Tag style={{ marginInlineEnd: 0 }}>{skill.repo_id ? copy.repoTag : copy.localTag}</Tag>
                        <Tag style={{ marginInlineEnd: 0 }} color="geekblue">{sourceLabel(skill)}</Tag>
                        <Tag style={{ marginInlineEnd: 0 }}>{copy.privateTag}</Tag>
                        <span style={{ marginLeft: "auto", fontSize: 12, color: "#8a97ad" }}>
                          {skill.source_detail}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </Spin>
          </div>

          {/* 中：文件树 + 元数据 */}
          <div
            data-testid="agent-skills-files"
            style={{
              width: 330, flexShrink: 0, border: "1px solid #e3eaf6", borderRadius: 12,
              background: "#fff", display: "flex", flexDirection: "column", maxHeight: 660,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", padding: "12px 14px", borderBottom: "1px solid #eef2f9" }}>
              <span style={{ fontWeight: 600, color: "#10277c" }}>{copy.fileTree}</span>
              <span style={{ marginLeft: "auto", display: "flex", gap: 6 }}>
                {isAdmin && current && (
                  <>
                    <Tooltip title={copy.uploadPick}>
                      <Button size="small" icon={<CloudUploadOutlined />} onClick={openUploadIntoCurrent} />
                    </Tooltip>
                    <Tooltip title={copy.newFileTitle}>
                      <Button size="small" icon={<FileAddOutlined />} onClick={() => setNewFileOpen(true)} />
                    </Tooltip>
                  </>
                )}
              </span>
            </div>
            {current ? (
              <>
                <div style={{ padding: "10px 14px 4px", fontWeight: 600, color: "#223" }}>{current.name}</div>
                <div style={{ padding: "0 14px 8px", fontSize: 12, color: "#8a97ad" }}>{copy.uploadHint}</div>
                <div style={{ overflowY: "auto", padding: "0 10px", flex: 1 }}>
                  {files.map((entry) => (
                    <div
                      key={entry.path}
                      data-testid={`agent-skill-file-${entry.path}`}
                      onClick={() => void openFile(current.id, entry.path)}
                      style={{
                        display: "flex", alignItems: "center", gap: 8,
                        padding: "8px 10px", borderRadius: 8, cursor: "pointer",
                        background: entry.path === currentPath ? "#eef4ff" : "transparent",
                        border: entry.path === currentPath ? "1px solid #c9ddff" : "1px solid transparent",
                      }}
                    >
                      <FileTextOutlined style={{ color: "#1d6dfc" }} />
                      <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: entry.path === currentPath ? "#10277c" : "#334", fontWeight: entry.path === "SKILL.md" ? 600 : 400 }}>
                        {entry.path}
                      </span>
                      <span style={{ marginLeft: "auto", fontSize: 12, color: "#8a97ad", flexShrink: 0 }}>
                        {formatSize(entry.size)}
                      </span>
                    </div>
                  ))}
                </div>
                <div style={{ margin: "8px 12px", padding: "8px 10px", border: "1px dashed #c9d6ee", borderRadius: 8, fontSize: 12, color: "#5b6b84" }}>
                  {copy.progressiveNote}
                </div>
                <div style={{ borderTop: "1px solid #eef2f9", padding: "10px 14px", display: "flex", flexDirection: "column", gap: 6, fontSize: 13 }}>
                  {([
                    [copy.skillVersion, current.version],
                    [copy.safetyLevel, current.safety_level],
                    [copy.categoryLabel, current.category],
                    [copy.sourceWay, current.source_detail],
                  ] as [string, string][]).map(([label, value]) => (
                    <div key={label} style={{ display: "flex", justifyContent: "space-between", gap: 10 }}>
                      <span style={{ color: "#8a97ad" }}>{label}</span>
                      <span style={{ color: "#223", textAlign: "right" }}>{value}</span>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div style={{ padding: 30 }}><Empty description={copy.noSkillSelected} /></div>
            )}
          </div>

          {/* 右：查看器 */}
          <div
            data-testid="agent-skills-viewer"
            style={{
              flex: 1, minWidth: 0, border: "1px solid #e3eaf6", borderRadius: 12,
              background: "#fff", display: "flex", flexDirection: "column", maxHeight: 660,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "10px 14px", borderBottom: "1px solid #eef2f9", flexWrap: "wrap" }}>
              <FileMarkdownOutlined style={{ color: "#1d6dfc", fontSize: 18 }} />
              <span style={{ fontWeight: 600, color: "#10277c" }}>{current ? currentPath : "SKILL.md"}</span>
              {current ? <Tag color="blue">{current.version}</Tag> : null}
              {current ? <Tag color={safetyTagColor(current.safety_level)}>{current.safety_level}</Tag> : null}
              <span style={{ marginLeft: "auto", display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <Button size="small" icon={<ReloadOutlined />} onClick={() => currentId && void openFile(currentId, currentPath)}>
                  {copy.refresh}
                </Button>
                <Segmented
                  value={viewMode}
                  onChange={(value) => {
                    if (value === "edit") startEdit();
                    else setViewMode("view");
                  }}
                  options={[{ value: "view", label: copy.view }, { value: "edit", label: copy.edit }]}
                  data-testid="agent-skills-viewmode"
                />
                {viewMode === "view" && (
                  <Segmented
                    value={renderMode}
                    onChange={(value) => setRenderMode(value as "preview" | "code")}
                    options={[{ value: "preview", label: copy.previewMode }, { value: "code", label: copy.codeMode }]}
                    data-testid="agent-skills-rendermode"
                  />
                )}
                {viewMode === "edit" && (
                  <>
                    <Button size="small" onClick={() => setViewMode("view")}>{copy.cancel}</Button>
                    <Button size="small" type="primary" loading={saving} onClick={() => void saveEdit()} data-testid="agent-skills-save">
                      {copy.save}
                    </Button>
                  </>
                )}
              </span>
            </div>
            <div style={{ overflowY: "auto", padding: "14px 18px", flex: 1 }}>
              {!current ? <Empty description={copy.noSkillSelected} /> : fileLoading ? (
                <div style={{ textAlign: "center", padding: 40 }}><Spin /></div>
              ) : viewMode === "edit" ? (
                <Input.TextArea
                  value={editText}
                  onChange={(event) => setEditText(event.target.value)}
                  autoSize={{ minRows: 20, maxRows: 32 }}
                  style={{ fontFamily: "JetBrains Mono, monospace", fontSize: 12.5 }}
                  data-testid="agent-skills-editor"
                />
              ) : renderMode === "code" ? (
                <pre data-testid="agent-skills-code" style={{ whiteSpace: "pre-wrap", fontSize: 12.5, color: "#223" }}>{fileContent}</pre>
              ) : (
                <div
                  className="agent-skills-md"
                  data-testid="agent-skills-markdown"
                  dangerouslySetInnerHTML={{ __html: markdownHtml }}
                />
              )}
            </div>
          </div>
        </div>
      </V2PageFrame>

      {/* 新增 Skill */}
      <Modal
        title={copy.createTitle}
        open={createOpen}
        onOk={() => void submitCreate()}
        onCancel={() => setCreateOpen(false)}
        okText={copy.newSkill}
        cancelText={copy.cancel}
        width={560}
        destroyOnClose
      >
        <Form form={createForm} layout="vertical">
          <Form.Item name="name" label={copy.fieldName} rules={[{ required: true }]}>
            <Input placeholder="welding-param-advisor" />
          </Form.Item>
          <Form.Item name="description" label={copy.fieldDesc}>
            <Input.TextArea rows={2} />
          </Form.Item>
          <Space wrap>
            <Form.Item name="version" label={copy.fieldVersion} initialValue="v1.0.0">
              <Input style={{ width: 120 }} />
            </Form.Item>
            <Form.Item name="safety_level" label={copy.fieldSafety} initialValue="L1-辅助">
              <Select options={SAFETY_OPTIONS.map((item) => ({ value: item, label: item }))} style={{ width: 190 }} />
            </Form.Item>
            <Form.Item name="category" label={copy.fieldCategory} initialValue="通用">
              <Input style={{ width: 140 }} />
            </Form.Item>
          </Space>
          <Space wrap>
            <Form.Item name="tags" label={copy.fieldTags}>
              <Select mode="tags" open={false} style={{ width: 220 }} />
            </Form.Item>
            <Form.Item name="author" label={copy.fieldAuthor}>
              <Input style={{ width: 140 }} />
            </Form.Item>
            <Form.Item name="provider" label={copy.fieldProvider}>
              <Input style={{ width: 140 }} />
            </Form.Item>
          </Space>
          <Form.Item name="skill_md" label={copy.fieldSkillMd}>
            <Input.TextArea rows={4} style={{ fontFamily: "JetBrains Mono, monospace", fontSize: 12.5 }} />
          </Form.Item>
        </Form>
      </Modal>

      {/* 上传技能（新建 or 合并进当前技能） */}
      <Modal
        title={uploadMerge ? copy.uploadMergeTitle : copy.uploadTitle}
        open={uploadOpen}
        onOk={() => void submitUpload()}
        onCancel={() => setUploadOpen(false)}
        okText={copy.uploadSubmit}
        cancelText={copy.cancel}
        okButtonProps={{ disabled: !uploadTarget.trim() || uploadItems.length === 0, loading: uploadBusy }}
        width={560}
        destroyOnClose
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div>
            <div style={{ marginBottom: 4, color: "#5b6b84", fontSize: 13 }}>{copy.uploadTarget}</div>
            <Input
              value={uploadTarget}
              onChange={(event) => setUploadTarget(event.target.value)}
              disabled={uploadMerge}
              placeholder="welding-param-advisor"
            />
            {uploadMerge ? <div style={{ marginTop: 4, fontSize: 12, color: "#8a97ad" }}>{copy.uploadMergeHint}</div> : null}
          </div>
          {!uploadMerge ? (
            <div>
              <div style={{ marginBottom: 4, color: "#5b6b84", fontSize: 13 }}>{copy.fieldDesc}</div>
              <Input value={uploadDesc} onChange={(event) => setUploadDesc(event.target.value)} />
            </div>
          ) : null}
          <Upload
            directory
            multiple
            beforeUpload={() => false}
            onChange={({ fileList }) => collectUploads(fileList)}
            showUploadList={false}
          >
            <Button icon={<CloudUploadOutlined />}>{copy.uploadChoose}</Button>
          </Upload>
          <div style={{ maxHeight: 180, overflowY: "auto", border: "1px solid #eef2f9", borderRadius: 8, padding: 8, fontSize: 12.5 }}>
            {uploadItems.length === 0 ? (
              <span style={{ color: "#8a97ad" }}>{copy.uploadEmpty}</span>
            ) : uploadItems.map((item) => (
              <div key={item.path} style={{ display: "flex", gap: 8, padding: "2px 0" }}>
                <FileTextOutlined style={{ color: "#1d6dfc" }} />
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{item.path}</span>
              </div>
            ))}
          </div>
        </div>
      </Modal>

      {/* 从仓库注册 */}
      <Modal
        title={copy.registerTitle}
        open={registerOpen}
        onCancel={() => setRegisterOpen(false)}
        footer={null}
        width={640}
      >
        <div style={{ marginBottom: 10 }}>
          <Select
            style={{ width: 280 }}
            value={repoId || undefined}
            onChange={async (value: string) => {
              setRepoId(value);
              setCatalogLoading(true);
              try {
                setCatalog(await listRepositoryCatalog(value));
              } finally {
                setCatalogLoading(false);
              }
            }}
            options={repos.map((repo) => ({ value: repo.id, label: repo.name }))}
          />
        </div>
        <Spin spinning={catalogLoading}>
          <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 420, overflowY: "auto" }}>
            {catalog.map((entry) => (
              <div
                key={entry.name}
                style={{ display: "flex", gap: 10, alignItems: "center", border: "1px solid #eef2f9", borderRadius: 8, padding: "8px 12px" }}
              >
                <div style={{ minWidth: 0, flex: 1 }}>
                  <div style={{ fontWeight: 600, color: "#10277c" }}>
                    {entry.name} <Tag color="blue" style={{ marginInlineEnd: 0 }}>{entry.version}</Tag>
                    <Tag color={safetyTagColor(entry.safety_level)} style={{ marginInlineEnd: 0 }}>{entry.safety_level}</Tag>
                  </div>
                  <div style={{ fontSize: 12.5, color: "#5b6b84", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {entry.description}
                  </div>
                </div>
                {entry.installed ? <Tag color="success">{copy.registerInstalled}</Tag> : null}
                <Button
                  size="small"
                  type={entry.installed ? "default" : "primary"}
                  loading={installing === entry.name}
                  onClick={() => void installEntry(entry.name)}
                >
                  {entry.installed ? copy.registerUpdate : copy.registerInstall}
                </Button>
              </div>
            ))}
            {!catalogLoading && catalog.length === 0 ? <Empty /> : null}
          </div>
        </Spin>
      </Modal>

      {/* 规范校验结果 */}
      <Modal
        title={copy.specCheck}
        open={validateOpen}
        onCancel={() => setValidateOpen(false)}
        footer={<Button onClick={() => setValidateOpen(false)}>{copy.cancel}</Button>}
        width={680}
      >
        {validateBusy ? (
          <div style={{ textAlign: "center", padding: 40 }}>
            <Spin tip={copy.specRunning} />
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 12, maxHeight: 460, overflowY: "auto" }}>
            {validateResults.map((result) => (
              <div key={result.skill_id} data-testid={`agent-skill-validate-${result.name}`}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 600, color: "#10277c" }}>
                  {result.name}
                  {result.valid ? (
                    <Tag color="success" icon={<CheckCircleOutlined />}>{copy.specPass}</Tag>
                  ) : (
                    <Tag color="error" icon={<CloseCircleOutlined />}>{copy.specFail}</Tag>
                  )}
                </div>
                {result.issues.length === 0 ? (
                  <div style={{ fontSize: 12.5, color: "#8a97ad", padding: "4px 0" }}>—</div>
                ) : (
                  <div style={{ display: "flex", flexDirection: "column", gap: 4, marginTop: 4 }}>
                    {result.issues.map((issue) => (
                      <div key={`${issue.code}-${issue.message}`} style={{ display: "flex", gap: 8, fontSize: 12.5 }}>
                        <Tag
                          style={{ marginInlineEnd: 0, flexShrink: 0 }}
                          color={issue.level === "error" ? "red" : issue.level === "warning" ? "gold" : "blue"}
                        >
                          {issue.level === "error" ? copy.issueError : issue.level === "warning" ? copy.issueWarning : copy.issueInfo}
                        </Tag>
                        <span style={{ color: "#5b6b84" }}><code>{issue.code}</code> {issue.message}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Modal>

      {/* 依赖编排 */}
      <Modal
        title={copy.depOrch}
        open={depsOpen}
        onCancel={() => setDepsOpen(false)}
        footer={<Button onClick={() => setDepsOpen(false)}>{copy.cancel}</Button>}
        width={680}
      >
        {depsGraph ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {depsGraph.missing.length > 0 ? (
              <div style={{ border: "1px solid #ffd591", background: "#fff7e6", borderRadius: 8, padding: "8px 12px" }}>
                <b>{copy.depsMissing}:</b> {depsGraph.missing.map((name) => <Tag key={name} color="volcano" style={{ marginInlineEnd: 4 }}>{name}</Tag>)}
              </div>
            ) : null}
            {depsGraph.cycles.length > 0 ? (
              <div style={{ border: "1px solid #ffa39e", background: "#fff1f0", borderRadius: 8, padding: "8px 12px" }}>
                <b>{copy.depsCycles}:</b>
                {depsGraph.cycles.map((cycle, index) => (
                  <div key={index} style={{ fontSize: 12.5, color: "#cf1322" }}>{cycle.join(" → ")}</div>
                ))}
              </div>
            ) : null}
            <div style={{ display: "flex", flexDirection: "column", gap: 8, maxHeight: 400, overflowY: "auto" }}>
              {depsGraph.nodes.map((node) => (
                <div key={node.name} style={{ display: "flex", gap: 8, alignItems: "baseline", flexWrap: "wrap" }}>
                  <span style={{ fontWeight: 600, color: "#10277c", minWidth: 220 }}>{node.name}</span>
                  {node.dependencies.length === 0 ? (
                    <span style={{ fontSize: 12.5, color: "#8a97ad" }}>{copy.depsNone}</span>
                  ) : node.dependencies.map((dep) => {
                    const missing = depsGraph.missing.includes(dep);
                    return <Tag key={dep} color={missing ? "volcano" : "geekblue"} style={{ marginInlineEnd: 4 }}>{dep}{missing ? " ↑" : ""}</Tag>;
                  })}
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div style={{ textAlign: "center", padding: 30 }}><Spin /></div>
        )}
      </Modal>

      {/* 新建文件 */}
      <Modal
        title={copy.newFileTitle}
        open={newFileOpen}
        onOk={() => void submitNewFile()}
        onCancel={() => setNewFileOpen(false)}
        okText={copy.save}
        cancelText={copy.cancel}
        width={420}
        destroyOnClose
      >
        <Input
          value={newFilePath}
          onChange={(event) => setNewFilePath(event.target.value)}
          placeholder={copy.newFilePlaceholder}
        />
        <div style={{ marginTop: 8, fontSize: 12, color: "#8a97ad" }}>{copy.progressiveNote}</div>
      </Modal>
    </AppLayout>
  );
}
