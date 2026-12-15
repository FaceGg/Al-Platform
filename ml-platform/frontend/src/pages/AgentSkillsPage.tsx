/** 智能体技能管理（智能体中心 / 已安装技能，2026-12-14 用户需求；同日二次迭代）。
 *
 *  三栏等高平齐（按视口实测高度，三栏顶/底对齐），左「技能库」卡片列表在栏内滚动：
 *   左：技能库（多选 / ★收藏 / ··· 更多：导出、复制名、卸载），仓库与收藏可筛选；
 *   中：文件树（真树形，文件夹可折叠）+ 拖拽上传区（拖文件夹进来直接追加）+ 元数据；
 *   右：查看器（Markdown 预览经白名单净化 / 代码 / 在线编辑，可全屏）。
 *  顶部：仓库下拉 + 刷新 / 上传技能 / 从仓库注册 / 新增 Skill；工具条：搜索、规范校验、
 *  批量导出（zip 技能包）、卸载、依赖编排（缺失依赖可一键从仓库补装 + 推荐顺序）。
 *
 *  授权：读与收藏 = 登录用户；上传/新建/编辑/卸载/仓库注册 = 平台管理员（与后端
 *  get_current_admin 一致，非管理员不渲染写入口）。API 契约见 src/api/agentSkills.ts。
 *  配色一律走 v2 主题变量（平台默认深色主题，不能写死浅色）。
 */
import {
  ApartmentOutlined,
  ApiOutlined,
  CloseOutlined,
  CloudUploadOutlined,
  CodeOutlined,
  CopyOutlined,
  DeleteOutlined,
  DownOutlined,
  DownloadOutlined,
  FileAddOutlined,
  FileMarkdownOutlined,
  FileOutlined,
  FileTextOutlined,
  FolderAddOutlined,
  FolderOpenOutlined,
  FolderOutlined,
  FullscreenExitOutlined,
  FullscreenOutlined,
  InboxOutlined,
  MoreOutlined,
  ReloadOutlined,
  RightOutlined,
  SafetyCertificateOutlined,
  SearchOutlined,
  StarFilled,
  StarOutlined,
  ThunderboltOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Checkbox,
  Dropdown,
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
import type { MenuProps, UploadFile } from "antd";
import { marked } from "marked";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import AppLayout from "../components/AppLayout";
import V2PageFrame from "../components/V2PageFrame";
import {
  createRepository,
  createSkill,
  deleteRepository,
  deleteRepositoryEntry,
  exportSkillsZip,
  getDependencyGraph,
  installFromRepository,
  listFiles,
  listRepositories,
  listRepositoryCatalog,
  listSkills,
  publishRepositoryEntry,
  readFile,
  saveFile,
  setFavorite,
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
import {
  buildFileTree,
  downloadBlob,
  flattenVisibleTree,
  formatBytes,
  isJunkPath,
  isMarkdownPath,
  isSkillNameValid,
  normalizeBlobError,
  normalizeUploadItems,
  stripFrontmatter,
  uploadItemsFromFiles,
  type UploadItem,
} from "../utils/agentSkillFiles";
import { sanitizeHtml } from "../utils/safeHtml";
import { formatLocalTime } from "../utils/time";

const SAFETY_OPTIONS = ["L1-辅助", "L2-平台治理", "L3-写操作（人工确认）", "L4-高危域"];
/** 仓库筛选的「全部」哨兵值（空串；仓库 id 是 UUID 不会撞） */
const ALL_REPOS = "all";
const ICON_COLORS = ["#7c5cff", "#1f9d6b", "#f59e0b", "#2f9bf5", "#ef6292", "#14b8c4"];
const STAR_COLOR = "#f7b500";
/** 面板最小/最大高度（视口过矮或过高时的钳制） */
const MIN_PANEL_HEIGHT = 420;
const MAX_PANEL_HEIGHT = 1200;
/** 拖拽上传防抖：antd Upload 对多文件可能逐个触发 onChange，等这一批稳定后再提交 */
const DROP_DEBOUNCE_MS = 220;

interface SkillsCopy {
  desc: string;
  refresh: string;
  uploadSkill: string;
  register: string;
  newSkill: string;
  allRepos: string;
  searchPlaceholder: string;
  specCheck: string;
  batchExport: string;
  uninstall: string;
  depOrch: string;
  installedCount: string;
  viewCount: string;
  versionProtocol: string;
  library: string;
  installedUnit: string;
  selectAll: string;
  onlyFavorites: string;
  favorite: string;
  unfavorite: string;
  more: string;
  previewing: string;
  libraryEmpty: string;
  noMatch: string;
  localTag: string;
  repoTag: string;
  privateTag: string;
  sourceCreated: string;
  sourceUpload: string;
  sourceRepo: string;
  fileTree: string;
  uploadIntoSkill: string;
  newFileTitle: string;
  statusIdle: string;
  statusUploading: string;
  dropTitle: string;
  dropHint: string;
  pickFiles: string;
  skillVersion: string;
  safetyLevel: string;
  categoryLabel: string;
  sourceWay: string;
  view: string;
  edit: string;
  previewMode: string;
  codeMode: string;
  save: string;
  cancel: string;
  savedOk: string;
  loadFailed: string;
  noSkillSelected: string;
  fullscreen: string;
  exitFullscreen: string;
  uninstallConfirm: (count: number) => string;
  uninstallOk: (count: number) => string;
  uninstallFailed: (count: number) => string;
  exportOk: (count: number) => string;
  specRunning: string;
  specPass: string;
  specFail: string;
  specFailed: (count: number) => string;
  specScopeSelected: (count: number) => string;
  specScopeAll: (count: number) => string;
  issueError: string;
  issueWarning: string;
  issueInfo: string;
  depsMissing: string;
  depsCycles: string;
  depsNone: string;
  depsOrder: string;
  depsInstallFrom: (repo: string) => string;
  depsNoSource: string;
  depsAllResolved: string;
  createTitle: string;
  createOk: string;
  fieldName: string;
  fieldNameRule: string;
  fieldDesc: string;
  fieldVersion: string;
  fieldSafety: string;
  fieldCategory: string;
  fieldTags: string;
  fieldAuthor: string;
  fieldProvider: string;
  fieldSkillMd: string;
  uploadTitle: string;
  uploadMergeTitle: string;
  uploadTarget: string;
  uploadMergeHint: string;
  uploadChooseFolder: string;
  uploadChooseFiles: string;
  uploadEmpty: string;
  uploadSubmit: string;
  uploadHint: string;
  uploadOk: (count: number) => string;
  uploadSkipped: (count: number) => string;
  nothingToUpload: string;
  registerTitle: string;
  registerInstalled: string;
  registerInstall: string;
  registerUpdate: string;
  registerUpdateConfirm: string;
  registerOk: (name: string, version: string) => string;
  registerLoadFailed: string;
  /** 自建仓库（2026-12-15 四期） */
  newRepo: string;
  newRepoTitle: string;
  repoNameLabel: string;
  repoNamePlaceholder: string;
  repoDescLabel: string;
  repoProviderLabel: string;
  createRepoOk: string;
  repoCreated: string;
  uploadDest: string;
  uploadInstallTarget: string;
  uploadPublishTarget: string;
  uploadPublishRepo: string;
  uploadPublishNeedMd: string;
  uploadPublishNoRepo: string;
  publishOk: (name: string, version: string) => string;
  publishReplaced: (name: string, version: string) => string;
  repoDelete: string;
  repoDeleteConfirm: string;
  repoDeleted: string;
  entryDelete: string;
  entryDeleteConfirm: string;
  entryDeleted: string;
  repoBuiltinTag: string;
  newFilePlaceholder: string;
  newFileOk: string;
  newFileExists: string;
  exportOne: string;
  copyName: string;
  copied: string;
  uninstallOne: string;
  /** 运行时使用统计（2026-12-15）：元数据行与「在 AI 对话中使用」入口 */
  useCountLabel: string;
  lastUsedLabel: string;
  useInChat: string;
  discardTitle: string;
  discardContent: string;
  discardOk: string;
  overwriteTitle: string;
  overwriteContent: string;
}

const ZH_COPY: SkillsCopy = {
  desc: "浏览工作区技能，从仓库安装或更新，查看文件树并在线编辑",
  refresh: "刷新",
  uploadSkill: "上传技能",
  register: "从仓库注册",
  newSkill: "新增 Skill",
  allRepos: "全部仓库",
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
  onlyFavorites: "只看收藏",
  favorite: "收藏",
  unfavorite: "取消收藏",
  more: "更多操作",
  previewing: "预览中",
  libraryEmpty: "还没有已安装的技能",
  noMatch: "没有匹配的技能",
  localTag: "本地",
  repoTag: "仓库",
  privateTag: "private",
  sourceCreated: "手动新建",
  sourceUpload: "本地上传",
  sourceRepo: "仓库注册",
  fileTree: "文件树",
  uploadIntoSkill: "向当前技能追加文件",
  newFileTitle: "新建文件",
  statusIdle: "拖拽文件夹到虚线框，或点击选择，上传到 /",
  statusUploading: "正在上传到 / …",
  dropTitle: "拖拽文件夹到此处，或点击选择",
  dropHint: "按渐进式披露规范，可按需挂载 references/（行业标准表）与 scripts/（工程校验脚本）；同路径文件上传前会提示覆盖",
  pickFiles: "选择文件",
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
  loadFailed: "技能操作失败",
  noSkillSelected: "左侧选择一个技能查看文件树",
  fullscreen: "全屏查看",
  exitFullscreen: "退出全屏",
  uninstallConfirm: (count) => `确认卸载选中的 ${count} 个技能？仓库技能可重新注册，本地技能将无法恢复。`,
  uninstallOk: (count) => `已卸载 ${count} 个技能`,
  uninstallFailed: (count) => `${count} 个技能卸载失败`,
  exportOk: (count) => `已导出 ${count} 个技能（zip）`,
  specRunning: "校验中…",
  specPass: "通过",
  specFail: "未通过",
  specFailed: (count) => `${count} 个技能校验失败`,
  specScopeSelected: (count) => `将校验勾选的 ${count} 个技能`,
  specScopeAll: (count) => `未勾选技能，将校验当前视图全部 ${count} 个`,
  issueError: "错误",
  issueWarning: "警告",
  issueInfo: "提示",
  depsMissing: "缺失依赖（引用了未安装的技能）",
  depsCycles: "循环依赖",
  depsNone: "无依赖",
  depsOrder: "推荐顺序（被依赖者在前）",
  depsInstallFrom: (repo) => `从 ${repo} 安装`,
  depsNoSource: "仓库目录中没有，需手动上传",
  depsAllResolved: "依赖全部就绪，无循环",
  createTitle: "新增 Skill",
  createOk: "已创建",
  fieldName: "技能名",
  fieldNameRule: "须为 kebab-case：小写字母、数字与连字符，不超过 64 个字符",
  fieldDesc: "摘要",
  fieldVersion: "版本",
  fieldSafety: "安全分级",
  fieldCategory: "所属分类",
  fieldTags: "标签",
  fieldAuthor: "作者",
  fieldProvider: "提供商",
  fieldSkillMd: "SKILL.md（留空自动生成起始模板；填写时元数据以 frontmatter 为准）",
  uploadTitle: "上传技能",
  uploadMergeTitle: "向技能追加文件",
  uploadTarget: "目标技能名（已存在则合并）",
  uploadMergeHint: "文件将合并进当前技能，同路径文件会被覆盖",
  uploadChooseFolder: "选择文件夹",
  uploadChooseFiles: "选择文件",
  uploadEmpty: "尚未选择文件",
  uploadSubmit: "开始上传",
  uploadHint: "整包带一层技能文件夹时会自动剥离；图片等二进制与 .DS_Store 等杂项会自动跳过并提示",
  uploadOk: (count) => `上传成功（共 ${count} 个文件）`,
  uploadSkipped: (count) => `已跳过 ${count} 个文件（二进制、超限或系统杂项）`,
  nothingToUpload: "没有可上传的文件",
  registerTitle: "从仓库注册",
  registerInstalled: "已安装",
  registerInstall: "安装",
  registerUpdate: "更新",
  registerUpdateConfirm: "用仓库版本覆盖该技能的本地修改？",
  registerOk: (name, version) => `已注册 ${name}${version ? ` ${version}` : ""}`,
  registerLoadFailed: "仓库目录操作失败",
  // 自建仓库（2026-12-15 四期）：建仓 / 发布条目 / 仓库管理
  newRepo: "新建仓库",
  newRepoTitle: "新建技能仓库",
  repoNameLabel: "仓库名称（唯一）",
  repoNamePlaceholder: "2026-工业智能体",
  repoDescLabel: "仓库描述",
  repoProviderLabel: "提供方",
  createRepoOk: "创建",
  repoCreated: "仓库已创建，可通过「上传技能 → 发布到仓库」把技能包放进目录",
  uploadInstallTarget: "安装到平台",
  uploadPublishTarget: "发布到仓库",
  uploadDest: "上传目标",
  uploadPublishRepo: "目标仓库",
  uploadPublishNeedMd: "发布到仓库的技能包必须包含 SKILL.md（包一层文件夹也可以，会自动剥离）",
  uploadPublishNoRepo: "还没有自建仓库：请先点工具条「新建仓库」",
  publishOk: (name, version) => `已发布 ${name} ${version} 到仓库`,
  publishReplaced: (name, version) => `已更新 ${name} → ${version}（覆盖同名条目）`,
  repoDelete: "删除仓库",
  repoDeleteConfirm: "删除该仓库及其全部目录条目？已安装的技能不受影响。",
  repoDeleted: "仓库已删除",
  entryDelete: "删除",
  entryDeleteConfirm: "从仓库目录移除该条目？已安装的技能不受影响。",
  entryDeleted: "条目已从目录移除",
  repoBuiltinTag: "内置",
  newFilePlaceholder: "references/新文件.md",
  newFileOk: "文件已创建",
  newFileExists: "同名文件已存在",
  exportOne: "导出此技能",
  copyName: "复制技能名",
  copied: "已复制技能名",
  uninstallOne: "卸载",
  useCountLabel: "使用次数",
  lastUsedLabel: "最近使用",
  useInChat: "在 AI 对话中使用",
  discardTitle: "放弃未保存的修改？",
  discardContent: "当前文件有未保存的修改，离开后将丢失。",
  discardOk: "放弃修改",
  overwriteTitle: "覆盖确认",
  overwriteContent: "以下文件已存在，上传后将覆盖：",
};

const EN_COPY: SkillsCopy = {
  desc: "Browse workspace skills, install or update from repositories, view file trees and edit online",
  refresh: "Refresh",
  uploadSkill: "Upload skill",
  register: "Register from repo",
  newSkill: "New Skill",
  allRepos: "All repositories",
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
  onlyFavorites: "Favorites only",
  favorite: "Favorite",
  unfavorite: "Unfavorite",
  more: "More actions",
  previewing: "Previewing",
  libraryEmpty: "No skills installed yet",
  noMatch: "No matching skills",
  localTag: "Local",
  repoTag: "Repo",
  privateTag: "private",
  sourceCreated: "Created",
  sourceUpload: "Uploaded",
  sourceRepo: "Repo",
  fileTree: "File tree",
  uploadIntoSkill: "Add files to this skill",
  newFileTitle: "New file",
  statusIdle: "Drag a folder onto the dashed area, or click to pick — uploads to /",
  statusUploading: "Uploading to / …",
  dropTitle: "Drag a folder here, or click to pick",
  dropHint: "Per progressive disclosure, mount references/ (industry tables) and scripts/ (validation scripts) on demand; existing paths are confirmed before overwrite",
  pickFiles: "Pick files",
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
  loadFailed: "Skill operation failed",
  noSkillSelected: "Select a skill on the left to view its file tree",
  fullscreen: "Fullscreen",
  exitFullscreen: "Exit fullscreen",
  uninstallConfirm: (count) => `Uninstall ${count} selected skill(s)? Repository skills can be re-registered; local ones cannot be recovered.`,
  uninstallOk: (count) => `Uninstalled ${count} skill(s)`,
  uninstallFailed: (count) => `Failed to uninstall ${count} skill(s)`,
  exportOk: (count) => `Exported ${count} skill(s) (zip)`,
  specRunning: "Validating…",
  specPass: "Pass",
  specFail: "Fail",
  specFailed: (count) => `Failed to validate ${count} skill(s)`,
  specScopeSelected: (count) => `Validate ${count} selected skills`,
  specScopeAll: (count) => `No selection: validating all ${count} skills in view`,
  issueError: "Error",
  issueWarning: "Warning",
  issueInfo: "Info",
  depsMissing: "Missing dependencies (reference uninstalled skills)",
  depsCycles: "Dependency cycles",
  depsNone: "No dependencies",
  depsOrder: "Recommended order (dependencies first)",
  depsInstallFrom: (repo) => `Install from ${repo}`,
  depsNoSource: "Not in any repository catalog — upload it manually",
  depsAllResolved: "All dependencies resolved, no cycles",
  createTitle: "New Skill",
  createOk: "Created",
  fieldName: "Skill name",
  fieldNameRule: "Must be kebab-case: lowercase letters, digits and hyphens, up to 64 characters",
  fieldDesc: "Description",
  fieldVersion: "Version",
  fieldSafety: "Safety level",
  fieldCategory: "Category",
  fieldTags: "Tags",
  fieldAuthor: "Author",
  fieldProvider: "Provider",
  fieldSkillMd: "SKILL.md (leave empty for a starter template; when filled, metadata follows the frontmatter)",
  uploadTitle: "Upload skill",
  uploadMergeTitle: "Add files to skill",
  uploadTarget: "Target skill name (merges if it exists)",
  uploadMergeHint: "Files merge into the current skill; same paths are overwritten",
  uploadChooseFolder: "Pick folder",
  uploadChooseFiles: "Pick files",
  uploadEmpty: "No files selected",
  uploadSubmit: "Upload",
  uploadHint: "A single wrapping skill folder is stripped automatically; binaries and junk such as .DS_Store are skipped with a notice",
  uploadOk: (count) => `Uploaded (${count} files in total)`,
  uploadSkipped: (count) => `Skipped ${count} file(s) (binary, oversize or system junk)`,
  nothingToUpload: "No files to upload",
  registerTitle: "Register from repository",
  registerInstalled: "Installed",
  registerInstall: "Install",
  registerUpdate: "Update",
  registerUpdateConfirm: "Overwrite this skill's local edits with the repository version?",
  registerOk: (name, version) => `Registered ${name}${version ? ` ${version}` : ""}`,
  registerLoadFailed: "Repository operation failed",
  newRepo: "New repository",
  newRepoTitle: "New skill repository",
  repoNameLabel: "Repository name (unique)",
  repoNamePlaceholder: "2026-industrial-agents",
  repoDescLabel: "Description",
  repoProviderLabel: "Provider",
  createRepoOk: "Create",
  repoCreated: "Repository created; use Upload skill → Publish to repository to add packages",
  uploadInstallTarget: "Install to platform",
  uploadPublishTarget: "Publish to repository",
  uploadDest: "Upload target",
  uploadPublishRepo: "Target repository",
  uploadPublishNeedMd: "A published package must contain SKILL.md (a single wrapping folder is fine; it is stripped automatically)",
  uploadPublishNoRepo: "No custom repository yet: click New repository in the toolbar first",
  publishOk: (name, version) => `Published ${name} ${version} to repository`,
  publishReplaced: (name, version) => `Updated ${name} → ${version} (replaced the existing entry)`,
  repoDelete: "Delete repository",
  repoDeleteConfirm: "Delete this repository and all its catalog entries? Installed skills are unaffected.",
  repoDeleted: "Repository deleted",
  entryDelete: "Remove",
  entryDeleteConfirm: "Remove this entry from the catalog? Installed skills are unaffected.",
  entryDeleted: "Entry removed from the catalog",
  repoBuiltinTag: "Built-in",
  newFilePlaceholder: "references/new-file.md",
  newFileOk: "File created",
  newFileExists: "A file with this path already exists",
  exportOne: "Export this skill",
  copyName: "Copy skill name",
  copied: "Skill name copied",
  uninstallOne: "Uninstall",
  useCountLabel: "Used",
  lastUsedLabel: "Last used",
  useInChat: "Use in AI chat",
  discardTitle: "Discard unsaved changes?",
  discardContent: "This file has unsaved edits that will be lost.",
  discardOk: "Discard",
  overwriteTitle: "Overwrite confirmation",
  overwriteContent: "These files already exist and will be overwritten:",
};

/** 全部走主题变量：平台默认深色主题，写死浅色会在深色下变成白块。 */
const STYLES = `.agent-skills-toolbar { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin: 0 0 14px; }
.agent-skills-stats { margin-left: auto; display: flex; gap: 18px; color: var(--v2-sub); font-size: 13px; white-space: nowrap; }
.agent-skills-stats b { color: var(--v2-txt); margin-left: 4px; }
.agent-skills-panels { display: flex; gap: 14px; align-items: stretch; }
.agent-skills-panels-max { position: fixed; left: 12px; right: 12px; top: 12px; bottom: 12px; z-index: 1200; }
.agent-skills-panels-max .agent-skills-viewer { flex: 1; }
.agent-skills-panel {
  display: flex; flex-direction: column; min-height: 0; height: 100%; overflow: hidden;
  border: 1px solid var(--v2-line); border-radius: 12px; background: var(--v2-panel);
}
.agent-skills-panel-head {
  display: flex; align-items: center; gap: 8px; padding: 10px 14px; flex-shrink: 0;
  border-bottom: 1px solid var(--v2-line); color: var(--v2-txt); font-size: 14px;
}
.agent-skills-panel-head b { font-weight: 600; }
.agent-skills-head-tools { margin-left: auto; display: flex; align-items: center; gap: 6px; flex-shrink: 0; }
.agent-skills-select-all { margin-left: auto; color: var(--v2-sub); font-size: 13px; }
.agent-skills-scroll {
  flex: 1; min-height: 0; overflow-y: auto; overscroll-behavior: contain;
  scrollbar-width: thin; scrollbar-color: rgba(128, 150, 185, .5) transparent;
}
.agent-skills-scroll::-webkit-scrollbar { width: 8px; height: 8px; }
.agent-skills-scroll::-webkit-scrollbar-track { background: transparent; }
.agent-skills-scroll::-webkit-scrollbar-thumb {
  background: rgba(128, 150, 185, .5); border-radius: 8px; border: 2px solid transparent;
  background-clip: content-box;
}
.agent-skills-scroll::-webkit-scrollbar-thumb:hover { background-color: rgba(128, 150, 185, .8); }
.agent-skills-list { padding: 10px; display: flex; flex-direction: column; gap: 10px; }
.agent-skills-center { display: flex; align-items: center; justify-content: center; gap: 10px; min-height: 120px; padding: 16px; }
.agent-skill-card {
  border: 1px solid var(--v2-line); border-radius: 10px; padding: 10px 12px; cursor: pointer;
  background: var(--v2-panel); transition: border-color .15s, background .15s; flex-shrink: 0; position: relative;
}
.agent-skill-card:hover { border-color: var(--v2-blue); }
.agent-skill-card.on { border: 1.5px solid var(--v2-blue); background: var(--v2-hover); }
.agent-skill-card-top { display: flex; align-items: center; gap: 8px; min-width: 0; }
.agent-skill-icon {
  width: 26px; height: 26px; border-radius: 8px; flex-shrink: 0; font-size: 14px;
  display: inline-flex; align-items: center; justify-content: center;
}
.agent-skill-name {
  font-weight: 600; color: var(--v2-txt); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0;
}
.agent-skill-previewing { flex-shrink: 0; margin-inline-end: 0; margin-top: 0; line-height: 18px; }
/* 操作按钮钉在卡片右下角：字体宽度因环境而异，跟标签同排时会被挤到第二行 */
.agent-skill-card-tools { position: absolute; right: 10px; bottom: 8px; display: flex; align-items: center; gap: 2px; }
/* 摘要与「预览中」角标同行：角标贴右，摘要两行截断 */
.agent-skill-card-body { display: flex; align-items: flex-start; gap: 6px; margin: 6px 0; }
.agent-skill-card-desc {
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  font-size: 12.5px; color: var(--v2-sub); line-height: 17px; min-height: 34px; flex: 1; min-width: 0;
}
.agent-skill-card-tags { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; padding-right: 54px; }
.agent-skill-card-tags .ant-tag { margin-inline-end: 0; }
.agent-skill-version { margin-left: auto; font-size: 12px; color: var(--v2-dim); }
.agent-skills-file-owner { padding: 10px 14px 2px; color: var(--v2-txt); font-size: 14px; }
.agent-skills-file-owner b { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-skills-file-status { padding: 0 14px 8px; font-size: 12px; color: var(--v2-dim); display: flex; align-items: center; gap: 6px; }
.agent-skills-tree { padding: 4px 8px; }
.agent-skills-tree-row {
  display: flex; align-items: center; gap: 6px; padding: 6px 8px; border-radius: 8px; cursor: pointer;
  border: 1px solid transparent; color: var(--v2-txt);
}
.agent-skills-tree-row:hover { background: var(--v2-hover); }
.agent-skills-tree-row.on { background: var(--v2-hover); border-color: var(--v2-blue); }
.agent-skills-tree-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-skills-tree-row .anticon:first-child { color: var(--v2-dim); flex-shrink: 0; }
.agent-skills-tree-row.is-dir .anticon { color: var(--v2-dim); }
.agent-skills-tree-row.is-dir .anticon-folder { color: ${STAR_COLOR}; }
.agent-skills-tree-row.is-file .anticon-file { color: var(--v2-blue); flex-shrink: 0; }
.agent-skills-tree-size { margin-left: auto; font-size: 12px; color: var(--v2-dim); flex-shrink: 0; }
.agent-skills-dropzone { margin: 8px 10px; flex-shrink: 0; }
.agent-skills-dropzone-wrap { flex-shrink: 0; }
/* antd 的上传外层是行内元素、内部虚线框却是块级：行内包块会在前后各多撑一个空行框（~23px×2），
   再经 height:100% 传回去——外层改块级后拖拽区才真正收成单行 */
.agent-skills-dropzone-wrap .agent-skills-dropzone { display: block; }
.agent-skills-dropzone .ant-upload-drag { background: transparent; border-radius: 8px; padding: 4px 8px; }
/* 拖拽区压成单行（图标 + 标题）：文件树才是中栏主体，长提示移入悬浮提示。
   antd 给 .ant-upload-btn/.ant-upload-drag-container 的表格布局和 48px 图标优先级更高，须 important 覆盖 */
.agent-skills-dropzone .ant-upload-btn { display: flex !important; justify-content: center; padding: 9px 8px !important; }
.agent-skills-dropzone .ant-upload-drag-container { display: flex !important; align-items: center; justify-content: center; gap: 8px; }
.agent-skills-dropzone .ant-upload-drag-icon { margin: 0 !important; line-height: 1; }
.agent-skills-dropzone .ant-upload-drag-icon .anticon { color: var(--v2-blue); font-size: 18px !important; }
.agent-skills-dropzone .ant-upload-text { margin: 0 !important; font-size: 12.5px !important; color: var(--v2-txt); }
.agent-skills-pick-row { display: flex; justify-content: flex-end; padding: 0 12px 8px; flex-shrink: 0; }
.agent-skills-meta {
  border-top: 1px solid var(--v2-line); padding: 10px 14px; flex-shrink: 0;
  display: flex; flex-direction: column; gap: 6px; font-size: 13px;
}
.agent-skills-meta-row { display: flex; justify-content: space-between; gap: 10px; }
.agent-skills-meta-row span:first-child { color: var(--v2-dim); flex-shrink: 0; }
.agent-skills-meta-row span:last-child { color: var(--v2-txt); text-align: right; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-skills-viewer-title { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.agent-skills-viewer-body { padding: 14px 20px 20px; }
.agent-skills-code {
  margin: 0; white-space: pre-wrap; word-break: break-word; font-size: 12.5px; line-height: 1.7;
  color: var(--v2-txt); font-family: var(--v2-mono);
}
.agent-skills-editor { font-family: var(--v2-mono); font-size: 12.5px !important; line-height: 1.7 !important; }
.agent-skills-md { color: var(--v2-txt); font-size: 14px; line-height: 1.75; word-break: break-word; }
.agent-skills-md h1 { font-size: 24px; margin: 4px 0 16px; line-height: 1.35; }
.agent-skills-md h2 { font-size: 17px; margin: 22px 0 10px; padding-left: 9px; border-left: 3px solid var(--v2-blue); line-height: 1.4; }
.agent-skills-md h3 { font-size: 15px; margin: 16px 0 8px; }
.agent-skills-md h4, .agent-skills-md h5, .agent-skills-md h6 { font-size: 14px; margin: 12px 0 6px; }
.agent-skills-md p { margin: 8px 0; }
.agent-skills-md table { display: block; max-width: 100%; overflow-x: auto; border-collapse: collapse; margin: 10px 0 16px; }
.agent-skills-md th, .agent-skills-md td { border: 1px solid var(--v2-table-row-line); padding: 6px 12px; text-align: left; font-size: 13px; }
.agent-skills-md th { background: var(--v2-table-head); font-weight: 600; white-space: nowrap; }
.agent-skills-md code {
  background: var(--v2-input-bg); border: 1px solid var(--v2-line); border-radius: 4px;
  padding: 1px 5px; font-family: var(--v2-mono); font-size: 12.5px;
}
.agent-skills-md pre { background: var(--v2-input-bg); border: 1px solid var(--v2-line); border-radius: 8px; padding: 10px 12px; overflow-x: auto; }
.agent-skills-md pre code { background: none; border: none; padding: 0; }
.agent-skills-md ul, .agent-skills-md ol { padding-left: 22px; }
.agent-skills-md li { margin: 4px 0; }
.agent-skills-md li::marker { color: var(--v2-blue); }
.agent-skills-md blockquote { margin: 10px 0; padding: 4px 12px; border-left: 3px solid var(--v2-line); color: var(--v2-sub); }
.agent-skills-md a { color: var(--v2-blue); }
.agent-skills-md img { max-width: 100%; }
.agent-skills-md hr { border: none; border-top: 1px solid var(--v2-line); margin: 16px 0; }
.agent-skills-form { display: flex; flex-direction: column; gap: 8px; }
.agent-skills-form label { font-size: 13px; color: var(--v2-sub); }
.agent-skills-hint { font-size: 12px; color: var(--v2-dim); line-height: 18px; }
.agent-skills-error { color: #e66f75; }
.agent-skills-pickers { display: flex; gap: 8px; margin: 4px 0; }
.agent-skills-staged {
  border: 1px solid var(--v2-line); border-radius: 8px; padding: 8px 10px; max-height: 180px;
  display: flex; flex-direction: column; gap: 2px; font-size: 12.5px; color: var(--v2-txt);
}
.agent-skills-staged-row { display: flex; align-items: center; gap: 8px; }
.agent-skills-staged-row .anticon:first-child { color: var(--v2-blue); flex-shrink: 0; }
.agent-skills-staged-row span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-skills-staged-remove { margin-left: auto; cursor: pointer; color: var(--v2-dim); flex-shrink: 0; }
.agent-skills-staged-remove:hover { color: var(--v2-red); }
.agent-skills-catalog {
  display: flex; flex-direction: column; gap: 8px; max-height: 420px; overflow-y: auto; margin-top: 4px;
}
.agent-skills-catalog-row {
  display: flex; gap: 10px; align-items: center; border: 1px solid var(--v2-line);
  border-radius: 8px; padding: 8px 12px; flex-shrink: 0;
}
.agent-skills-catalog-main { min-width: 0; flex: 1; }
.agent-skills-catalog-main b { color: var(--v2-txt); }
.agent-skills-catalog-desc { font-size: 12.5px; color: var(--v2-sub); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.agent-skills-results { display: flex; flex-direction: column; gap: 12px; max-height: 460px; overflow-y: auto; }
.agent-skills-result-head { display: flex; align-items: center; gap: 8px; font-weight: 600; color: var(--v2-txt); flex-wrap: wrap; }
.agent-skills-issue { display: flex; gap: 8px; font-size: 12.5px; margin-top: 4px; align-items: baseline; }
.agent-skills-issue .ant-tag { margin-inline-end: 0; flex-shrink: 0; }
.agent-skills-issue span { color: var(--v2-sub); }
.agent-skills-deps { display: flex; flex-direction: column; gap: 12px; }
.agent-skills-deps-order { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; font-size: 13px; color: var(--v2-sub); }
.agent-skills-dep-row { display: flex; gap: 6px; align-items: baseline; flex-wrap: wrap; padding: 4px 0; }
.agent-skills-dep-row .ant-tag { margin-inline-end: 0; }
.agent-skills-dep-name { font-weight: 600; color: var(--v2-txt); min-width: 220px; }
`;

function iconColor(name: string): string {
  let hash = 0;
  for (let index = 0; index < name.length; index += 1) {
    hash = (hash * 31 + name.charCodeAt(index)) % 997;
  }
  return ICON_COLORS[hash % ICON_COLORS.length];
}

function safetyTagColor(safety: string): string {
  if (safety.startsWith("L3") || safety.startsWith("L4")) return "volcano";
  if (safety.startsWith("L2")) return "purple";
  return "blue";
}

function fileIcon(path: string) {
  if (isMarkdownPath(path)) return <FileMarkdownOutlined className="anticon-file" />;
  if (/\.(py|js|ts|sh|ps1|json|yaml|yml|toml)$/i.test(path)) return <CodeOutlined className="anticon-file" />;
  return <FileTextOutlined className="anticon-file" />;
}

function todayStamp(): string {
  return new Date().toISOString().slice(0, 10);
}

export default function AgentSkillsPage() {
  const { lang } = useI18n();
  const zh = lang === "zh";
  const isAdmin = localStorage.getItem("role") === "admin";
  const [modal, modalContext] = Modal.useModal();
  const copy = useMemo(() => (zh ? ZH_COPY : EN_COPY), [zh]);

  const [skills, setSkills] = useState<AgentSkill[]>([]);
  const [repos, setRepos] = useState<SkillRepository[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [repoFilter, setRepoFilter] = useState(ALL_REPOS);
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [checkedIds, setCheckedIds] = useState<string[]>([]);
  const navigate = useNavigate();
  const [currentId, setCurrentId] = useState<string | null>(null);
  const [files, setFiles] = useState<FileEntry[]>([]);
  const [collapsedDirs, setCollapsedDirs] = useState<Set<string>>(() => new Set());
  const [currentPath, setCurrentPath] = useState("SKILL.md");
  const [fileContent, setFileContent] = useState("");
  const [fileLoading, setFileLoading] = useState(false);
  const [viewMode, setViewMode] = useState<"view" | "edit">("view");
  const [renderMode, setRenderMode] = useState<"preview" | "code">("preview");
  const [editText, setEditText] = useState("");
  const [saving, setSaving] = useState(false);
  const [maximized, setMaximized] = useState(false);
  const [dropBusy, setDropBusy] = useState(false);
  const [dropGeneration, setDropGeneration] = useState(0);
  const [overwritePaths, setOverwritePaths] = useState<string[]>([]);
  const [pendingDrop, setPendingDrop] = useState<UploadItem[] | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [createForm] = Form.useForm();
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadMode, setUploadMode] = useState<"new" | "merge">("new");
  const [uploadTarget, setUploadTarget] = useState("");
  const [uploadNameTouched, setUploadNameTouched] = useState(false);
  const [uploadDesc, setUploadDesc] = useState("");
  const [uploadItems, setUploadItems] = useState<UploadItem[]>([]);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [registerOpen, setRegisterOpen] = useState(false);
  const [registerRepoId, setRegisterRepoId] = useState("");
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [installing, setInstalling] = useState<string | null>(null);
  // 自建仓库（2026-12-15 四期）：新建仓库弹窗 + 上传弹窗的「发布到仓库」目标
  const [createRepoOpen, setCreateRepoOpen] = useState(false);
  const [repoFormName, setRepoFormName] = useState("");
  const [repoFormDesc, setRepoFormDesc] = useState("");
  const [repoFormProvider, setRepoFormProvider] = useState("");
  const [createRepoBusy, setCreateRepoBusy] = useState(false);
  const [uploadPublish, setUploadPublish] = useState(false);
  const [uploadRepoId, setUploadRepoId] = useState("");
  const [repoBusy, setRepoBusy] = useState(false);
  const [validateOpen, setValidateOpen] = useState(false);
  const [validateResults, setValidateResults] = useState<ValidationResult[]>([]);
  const [validateBusy, setValidateBusy] = useState(false);
  const [depsOpen, setDepsOpen] = useState(false);
  const [depsGraph, setDepsGraph] = useState<DependencyGraph | null>(null);
  const [newFileOpen, setNewFileOpen] = useState(false);
  const [newFilePath, setNewFilePath] = useState("");
  const [panelHeight, setPanelHeight] = useState(640);

  const panelsRef = useRef<HTMLDivElement>(null);
  // 「面板自身不引起整页滚动」时的高度上限，供外壳富余空间的二次补高判定
  const fittedHeightRef = useRef(0);
  const filesRequest = useRef(0);
  const fileRequest = useRef(0);
  const dropTimer = useRef<number | null>(null);
  // 错误兜底文案走 ref：回调保持稳定，语言切换不会重置当前打开的文件
  const loadFailedRef = useRef(copy.loadFailed);
  loadFailedRef.current = copy.loadFailed;

  const current = useMemo(
    () => skills.find((item) => item.id === currentId) ?? null,
    [skills, currentId],
  );

  const filtered = useMemo(() => {
    const text = keyword.trim().toLowerCase();
    return skills.filter((item) => {
      if (repoFilter !== ALL_REPOS && item.repo_id !== repoFilter) return false;
      if (favoritesOnly && !item.favorite) return false;
      if (!text) return true;
      return [item.name, item.description, item.author, item.provider, item.category, ...item.tags]
        .some((value) => value.toLowerCase().includes(text));
    });
  }, [skills, keyword, repoFilter, favoritesOnly]);

  const targets = useMemo(
    () => (checkedIds.length > 0 ? checkedIds : filtered.map((item) => item.id)),
    [checkedIds, filtered],
  );

  const visibleIds = useMemo(() => filtered.map((item) => item.id), [filtered]);
  const allVisibleChecked = visibleIds.length > 0 && visibleIds.every((id) => checkedIds.includes(id));
  const someVisibleChecked = !allVisibleChecked && visibleIds.some((id) => checkedIds.includes(id));

  const treeRows = useMemo(
    () => flattenVisibleTree(buildFileTree(files.map((entry) => entry.path)), collapsedDirs),
    [files, collapsedDirs],
  );
  const sizeByPath = useMemo(
    () => new Map(files.map((entry) => [entry.path, entry.size])),
    [files],
  );
  const isMarkdown = isMarkdownPath(currentPath);
  const dirty = viewMode === "edit" && editText !== fileContent;

  // 三栏等高：按面板顶部的布局位置到页面底部的可用距离定高，三栏顶/底天然平齐。
  // - 顶边走 offset 链（布局位置）：入场动画的 translateY 会让首帧的
  //   getBoundingClientRect 偏低，量出来的高度偏小；
  // - 底部预留取祖先链的真实下内边距 + body 外边距，面板自身不新增整页滚动
  const fitPanelHeight = useCallback(() => {
    if (maximized) {
      setPanelHeight(window.innerHeight - 24);
      return;
    }
    const node = panelsRef.current;
    if (!node) return;
    let top = 0;
    for (let cursor: HTMLElement | null = node; cursor; cursor = cursor.offsetParent as HTMLElement | null) {
      top += cursor.offsetTop;
    }
    let inset = 0;
    for (
      let ancestor: HTMLElement | null = node;
      ancestor && ancestor !== document.body;
      ancestor = ancestor.parentElement
    ) {
      inset += parseFloat(getComputedStyle(ancestor).paddingBottom) || 0;
    }
    inset += parseFloat(getComputedStyle(document.body).marginBottom) || 0;
    fittedHeightRef.current = window.innerHeight - top - Math.max(inset, 16);
    setPanelHeight(Math.max(MIN_PANEL_HEIGHT, Math.min(fittedHeightRef.current, MAX_PANEL_HEIGHT)));
  }, [maximized]);

  useLayoutEffect(() => {
    fitPanelHeight();
    window.addEventListener("resize", fitPanelHeight);
    return () => window.removeEventListener("resize", fitPanelHeight);
  }, [fitPanelHeight, zh]);

  // 外壳的最小高度高于视口时整页本就有滚动：把这块空间补给面板，但不新增页面滚动
  useLayoutEffect(() => {
    if (maximized) return;
    const fitted = fittedHeightRef.current;
    if (fitted < MIN_PANEL_HEIGHT || panelHeight !== Math.min(fitted, MAX_PANEL_HEIGHT)) return;
    const scroller = document.scrollingElement;
    const spare = scroller ? scroller.scrollHeight - window.innerHeight : 0;
    if (spare <= 0 || panelHeight >= MAX_PANEL_HEIGHT) return;
    setPanelHeight(Math.min(panelHeight + spare, MAX_PANEL_HEIGHT));
  }, [panelHeight, maximized]);

  useEffect(() => {
    if (!maximized) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMaximized(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [maximized]);

  useEffect(() => {
    // 卸载时清掉未触发的拖拽防抖，避免对已卸载组件提交上传
    return () => {
      if (dropTimer.current !== null) window.clearTimeout(dropTimer.current);
    };
  }, []);

  // 无响应（断网/超时/请求被中止）时 axios 的 message 是英文「Network Error」，
  // 中文界面下改用本页的本地化兜底文案；有响应时仍按平台统一的错误码映射
  const describeError = (error: unknown, fallback: string) => {
    const failure = error as { response?: unknown } | null;
    return failure && !failure.response ? fallback : formatApiError(error, fallback);
  };
  const reportError = (error: unknown) => message.error(describeError(error, loadFailedRef.current));

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [skillItems, repoItems] = await Promise.all([listSkills(), listRepositories()]);
      setSkills(skillItems);
      setRepos(repoItems);
      setCurrentId((prev) => (
        prev && skillItems.some((item) => item.id === prev) ? prev : (skillItems[0]?.id ?? null)
      ));
      setCheckedIds((prev) => prev.filter((id) => skillItems.some((item) => item.id === id)));
      setRepoFilter((prev) => (prev !== ALL_REPOS && repoItems.some((repo) => repo.id === prev) ? prev : ALL_REPOS));
    } catch (error) {
      reportError(error);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  // 请求序号守卫：快速切换技能/文件时，迟到的旧响应不得覆盖新内容
  const refreshFiles = useCallback(async (skillId: string) => {
    const request = ++filesRequest.current;
    try {
      const entries = await listFiles(skillId);
      if (request === filesRequest.current) setFiles(entries);
    } catch {
      if (request === filesRequest.current) setFiles([]);
    }
  }, []);

  const openFile = useCallback(async (skillId: string, path: string) => {
    const request = ++fileRequest.current;
    setCurrentPath(path);
    setViewMode("view");
    setFileLoading(true);
    try {
      const data = await readFile(skillId, path);
      if (request !== fileRequest.current) return;
      setFileContent(data.content);
    } catch (error) {
      if (request !== fileRequest.current) return;
      setFileContent("");
      reportError(error);
    } finally {
      if (request === fileRequest.current) setFileLoading(false);
    }
  }, []);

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

  const toggleOne = (id: string) => setCheckedIds((prev) => (
    prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
  ));

  // 全选/取消全选只作用于当前可见卡片，不动被筛选隐藏的已勾选项
  const toggleAllVisible = () => setCheckedIds((prev) => {
    const visible = new Set(visibleIds);
    return visibleIds.every((id) => prev.includes(id))
      ? prev.filter((id) => !visible.has(id))
      : [...new Set([...prev, ...visibleIds])];
  });

  const toggleFavorite = async (skill: AgentSkill) => {
    const next = !skill.favorite;
    setSkills((prev) => prev.map((item) => (item.id === skill.id ? { ...item, favorite: next } : item)));
    try {
      await setFavorite(skill.id, next);
    } catch (error) {
      setSkills((prev) => prev.map((item) => (item.id === skill.id ? { ...item, favorite: skill.favorite } : item)));
      reportError(error);
    }
  };

  const guardDirty = (next: () => void) => {
    if (!dirty) {
      next();
      return;
    }
    modal.confirm({
      title: copy.discardTitle,
      content: copy.discardContent,
      okText: copy.discardOk,
      cancelText: copy.cancel,
      onOk: next,
    });
  };

  const startEdit = () => {
    setEditText(fileContent);
    setViewMode("edit");
  };

  const leaveEdit = () => guardDirty(() => setViewMode("view"));

  const saveEdit = async () => {
    if (!currentId) return;
    setSaving(true);
    try {
      await saveFile(currentId, currentPath, editText);
      setFileContent(editText);
      setViewMode("view");
      message.success(copy.savedOk);
      await load(); // SKILL.md 的 frontmatter 会同步到卡片元数据
      await refreshFiles(currentId);
    } catch (error) {
      reportError(error);
    } finally {
      setSaving(false);
    }
  };

  const runSpecCheck = async () => {
    if (!targets.length) return;
    setValidateOpen(true);
    setValidateBusy(true);
    setValidateResults([]);
    const settled = await Promise.allSettled(targets.map((id) => validateSkill(id)));
    const results = settled
      .filter((item): item is PromiseFulfilledResult<ValidationResult> => item.status === "fulfilled")
      .map((item) => item.value);
    const rejected = settled.length - results.length;
    setValidateResults(results);
    setValidateBusy(false);
    if (rejected > 0) message.error(copy.specFailed(rejected));
  };

  const exportSkills = async (ids: string[]) => {
    if (!ids.length) return;
    try {
      const blob = await exportSkillsZip(ids);
      downloadBlob(blob, `agent-skills-${todayStamp()}.zip`);
      message.success(copy.exportOk(ids.length));
    } catch (error) {
      message.error(describeError(await normalizeBlobError(error), copy.loadFailed));
    }
  };

  const runUninstall = async (ids: string[]) => {
    const settled = await Promise.allSettled(ids.map((id) => uninstallSkill(id)));
    const failed = settled.filter((item) => item.status === "rejected").length;
    const done = ids.length - failed;
    if (done > 0) message.success(copy.uninstallOk(done));
    if (failed > 0) message.error(copy.uninstallFailed(failed));
    setCheckedIds((prev) => prev.filter((id) => !ids.includes(id)));
    await load();
  };

  const confirmUninstall = (ids: string[]) => {
    modal.confirm({
      title: copy.uninstallConfirm(ids.length),
      okText: copy.uninstall,
      okButtonProps: { danger: true },
      cancelText: copy.cancel,
      onOk: () => runUninstall(ids),
    });
  };

  const onCardMenu = (key: string, skill: AgentSkill) => {
    if (key === "export") {
      void exportSkills([skill.id]);
    } else if (key === "copy") {
      void navigator.clipboard?.writeText(skill.name).then(
        () => message.success(copy.copied),
        () => message.warning(skill.name),
      );
    } else if (key === "chat") {
      // 在 AI 对话中使用（2026-12-15 运行时接入）：/chat?skill=<id> 直达启用
      navigate(`/chat?skill=${skill.id}`);
    } else if (key === "uninstall") {
      confirmUninstall([skill.id]);
    }
  };

  const openUpload = (mode: "new" | "merge") => {
    setUploadMode(mode);
    setUploadItems([]);
    setUploadDesc("");
    setUploadNameTouched(false);
    setUploadTarget(mode === "merge" && current ? current.name : "");
    setUploadPublish(false); // 每次打开回到默认「安装到平台」
    setUploadOpen(true);
  };

  // 暂存只存「原始相对路径」：antd 对多文件会逐个触发 onChange（Windows 下文件夹里
  // references/… 往往先于 SKILL.md 到达），单个文件到达时还看不出整包带了一层技能
  // 文件夹——所以包裹目录的剥离对整批做（派生值），不在入列时做，避免同一文件两条路径。
  const staged = useMemo(() => normalizeUploadItems(uploadItems), [uploadItems]);
  const stagedPath = (original: string) => (
    staged.wrapper ? original.slice(staged.wrapper.length + 1) : original
  );

  // 整包带技能文件夹时，用文件夹名预填目标技能名（用户已手动改过则不覆盖）
  useEffect(() => {
    if (uploadOpen && uploadMode === "new" && !uploadNameTouched && !uploadTarget.trim() && staged.wrapper) {
      setUploadTarget(staged.wrapper);
    }
  }, [uploadOpen, uploadMode, uploadNameTouched, staged.wrapper, uploadTarget]);

  const stageFiles = (chosen: File[]) => {
    const incoming = uploadItemsFromFiles(chosen).filter((item) => !isJunkPath(item.path));
    if (!incoming.length) {
      message.info(copy.nothingToUpload);
      return;
    }
    const incomingPaths = new Set(incoming.map((item) => item.path));
    setUploadItems((prev) => [...prev.filter((item) => !incomingPaths.has(item.path)), ...incoming]);
  };

  const submitUpload = async () => {
    const name = uploadTarget.trim();
    if (!name || staged.items.length === 0) return;
    setUploadBusy(true);
    try {
      // 发布到仓库（2026-12-15 四期）：同一套暂存文件走仓库目录端点（同名覆盖）
      if (uploadPublish) {
        const published = await publishRepositoryEntry(uploadRepoId, name, uploadDesc, staged.items);
        if (published.skipped.length > 0) message.warning(copy.uploadSkipped(published.skipped.length));
        if (published.replaced) message.success(copy.publishReplaced(published.name, published.version));
        else message.success(copy.publishOk(published.name, published.version));
        setUploadOpen(false);
        await load();
        return;
      }
      const result = await uploadSkillFiles(name, uploadDesc, staged.items);
      if (result.skipped.length > 0) message.warning(copy.uploadSkipped(result.skipped.length));
      message.success(copy.uploadOk(result.file_count));
      setUploadOpen(false);
      await load();
      if (result.id !== currentId) {
        setCurrentId(result.id);
        return;
      }
      // 合并进当前技能：技能没变不会触发文件树重载，须显式刷新（拖拽路径同理见 commitDrop）
      await refreshFiles(currentId);
      const uploaded = new Set(staged.items.map((item) => stagedPath(item.path)));
      if (!dirty && uploaded.has(currentPath)) await openFile(currentId, currentPath);
    } catch (error) {
      reportError(error);
    } finally {
      setUploadBusy(false);
    }
  };

  // 自建仓库：建仓 / 删仓 / 删目录条目（2026-12-15 四期）
  const customRepos = repos.filter((repo) => !repo.is_builtin);
  const registerRepo = repos.find((item) => item.id === registerRepoId) ?? null;
  const stagedHasSkillMd = staged.items.some((item) => stagedPath(item.path) === "SKILL.md");
  const submitCreateRepo = async () => {
    const name = repoFormName.trim();
    if (!name) return;
    setCreateRepoBusy(true);
    try {
      await createRepository({ name, description: repoFormDesc.trim(), provider: repoFormProvider.trim() });
      message.success(copy.repoCreated);
      setCreateRepoOpen(false);
      setRepoFormName("");
      setRepoFormDesc("");
      setRepoFormProvider("");
      await load();
    } catch (error) {
      reportError(error);
    } finally {
      setCreateRepoBusy(false);
    }
  };

  const submitDeleteRepo = async (repoId: string) => {
    setRepoBusy(true);
    try {
      await deleteRepository(repoId);
      message.success(copy.repoDeleted);
      if (repoFilter === repoId) setRepoFilter(ALL_REPOS);
      if (registerRepoId === repoId) {
        setRegisterRepoId("");
        setCatalog([]);
      }
      await load();
    } catch (error) {
      reportError(error);
    } finally {
      setRepoBusy(false);
    }
  };

  const submitDeleteEntry = async (repoId: string, name: string) => {
    setRepoBusy(true);
    try {
      await deleteRepositoryEntry(repoId, name);
      message.success(copy.entryDeleted);
      if (registerRepoId === repoId) setCatalog(await listRepositoryCatalog(repoId));
      await load();
    } catch (error) {
      reportError(error);
    } finally {
      setRepoBusy(false);
    }
  };

  // 拖拽区：同一批文件稳定后提交；同路径文件先确认再覆盖
  const commitDrop = async (items: UploadItem[]) => {
    if (!current) return;
    setDropBusy(true);
    setDropGeneration((value) => value + 1); // 重置拖拽组件的内部文件列表，避免下次重复上传
    try {
      const result = await uploadSkillFiles(current.name, "", items);
      if (result.skipped.length > 0) message.warning(copy.uploadSkipped(result.skipped.length));
      message.success(copy.uploadOk(items.length - result.skipped.length));
      await load();
      await refreshFiles(current.id);
      await openFile(current.id, currentPath);
    } catch (error) {
      reportError(error);
    } finally {
      setDropBusy(false);
      setOverwritePaths([]);
      setPendingDrop(null);
    }
  };

  const scheduleDrop = (fileList: UploadFile[]) => {
    const chosen = fileList.map((item) => item.originFileObj as File).filter(Boolean);
    if (dropTimer.current !== null) window.clearTimeout(dropTimer.current);
    dropTimer.current = window.setTimeout(() => {
      dropTimer.current = null;
      const { items } = normalizeUploadItems(uploadItemsFromFiles(chosen));
      if (!items.length) {
        message.info(copy.nothingToUpload);
        return;
      }
      const overwrites = items.map((item) => item.path).filter((path) => sizeByPath.has(path));
      if (overwrites.length > 0) {
        setOverwritePaths(overwrites);
        setPendingDrop(items);
        return;
      }
      void commitDrop(items);
    }, DROP_DEBOUNCE_MS);
  };

  const openRegister = async () => {
    const active = repoFilter !== ALL_REPOS ? repoFilter : (repos[0]?.id ?? "");
    setRegisterRepoId(active);
    setRegisterOpen(true);
    setCatalogLoading(true);
    try {
      setCatalog(active ? await listRepositoryCatalog(active) : []);
    } catch (error) {
      reportError(error);
      setCatalog([]);
    } finally {
      setCatalogLoading(false);
    }
  };

  const installEntry = async (repoId: string, name: string) => {
    setInstalling(name);
    try {
      const installed = await installFromRepository(repoId, name);
      message.success(copy.registerOk(installed.name, installed.version));
      await load();
      if (registerOpen) setCatalog(await listRepositoryCatalog(repoId));
      if (depsOpen) setDepsGraph(await getDependencyGraph());
    } catch (error) {
      message.error(describeError(error, copy.registerLoadFailed));
    } finally {
      setInstalling(null);
    }
  };

  const openDeps = async () => {
    setDepsOpen(true);
    try {
      setDepsGraph(await getDependencyGraph());
    } catch (error) {
      reportError(error);
      setDepsOpen(false);
    }
  };

  const submitCreate = async () => {
    let values: { name: string; description?: string; version?: string; safety_level?: string; category?: string; tags?: string[]; author?: string; provider?: string; skill_md?: string };
    try {
      values = await createForm.validateFields();
    } catch {
      return; // 校验失败：表单内已提示
    }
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
      reportError(error);
    }
  };

  const submitNewFile = async () => {
    const path = newFilePath.trim().replace(/^\/+/, "");
    if (!currentId || !path) return;
    if (sizeByPath.has(path)) {
      message.error(copy.newFileExists);
      return;
    }
    try {
      await saveFile(currentId, path, "");
      message.success(copy.newFileOk);
      setNewFileOpen(false);
      setNewFilePath("");
      await load();
      await refreshFiles(currentId);
      // 新文件的各级父目录保持展开，并直接进入编辑
      setCollapsedDirs((prev) => {
        const next = new Set(prev);
        const segments = path.split("/");
        for (let index = 1; index < segments.length; index += 1) next.delete(segments.slice(0, index).join("/"));
        return next;
      });
      // 令在途的文件读取失效，新文件直接进入编辑态（空内容，不等接口往返）
      fileRequest.current += 1;
      setCurrentPath(path);
      setEditText("");
      setViewMode("edit");
      setFileContent("");
      setFileLoading(false);
    } catch (error) {
      reportError(error);
    }
  };

  const markdownHtml = useMemo(() => {
    if (!isMarkdown || viewMode === "edit") return "";
    // 预览剥离 frontmatter（代码/编辑保留原文）；marked 输出必须经白名单净化
    try {
      return sanitizeHtml(marked.parse(stripFrontmatter(fileContent), { async: false }) as string);
    } catch {
      return "";
    }
  }, [isMarkdown, viewMode, fileContent]);

  const sourceLabel = (skill: AgentSkill) => (
    skill.source_type === "repo" ? copy.sourceRepo : skill.source_type === "upload" ? copy.sourceUpload : copy.sourceCreated
  );

  const specScope = checkedIds.length > 0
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
              value={repoFilter}
              onChange={(value: string) => setRepoFilter(value)}
              options={[
                { value: ALL_REPOS, label: copy.allRepos },
                ...repos.map((repo) => ({ value: repo.id, label: repo.name })),
              ]}
              style={{ minWidth: 210 }}
              data-testid="agent-skills-repo-select"
            />
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>{copy.refresh}</Button>
            {isAdmin && <Button icon={<FolderAddOutlined />} onClick={() => setCreateRepoOpen(true)} data-testid="agent-skills-new-repo">{copy.newRepo}</Button>}
            {isAdmin && <Button icon={<CloudUploadOutlined />} onClick={() => openUpload("new")}>{copy.uploadSkill}</Button>}
            {isAdmin && <Button icon={<ApiOutlined />} onClick={() => void openRegister()}>{copy.register}</Button>}
            {isAdmin && (
              <Button type="primary" icon={<ThunderboltOutlined />} onClick={() => setCreateOpen(true)}>
                {copy.newSkill}
              </Button>
            )}
          </Space>
        }
      >
        <style>{STYLES}</style>

        <div className="agent-skills-toolbar">
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder={copy.searchPlaceholder}
            value={keyword}
            onChange={(event) => setKeyword(event.target.value)}
            style={{ width: 320 }}
            data-testid="agent-skills-search"
          />
          <Space wrap>
            <Tooltip title={specScope}>
              <Button
                icon={<SafetyCertificateOutlined />}
                onClick={() => void runSpecCheck()}
                disabled={!targets.length}
                data-testid="agent-skills-validate"
              >
                {copy.specCheck}
              </Button>
            </Tooltip>
            <Button
              icon={<DownloadOutlined />}
              onClick={() => void exportSkills(targets)}
              disabled={!targets.length}
              data-testid="agent-skills-export"
            >
              {copy.batchExport}
            </Button>
            {isAdmin && (
              <Popconfirm
                title={copy.uninstallConfirm(checkedIds.length)}
                okText={copy.uninstall}
                cancelText={copy.cancel}
                okButtonProps={{ danger: true }}
                onConfirm={() => void runUninstall(checkedIds)}
                disabled={checkedIds.length === 0}
              >
                <Button danger icon={<DeleteOutlined />} disabled={checkedIds.length === 0} data-testid="agent-skills-uninstall">
                  {copy.uninstall}{checkedIds.length > 0 ? ` (${checkedIds.length})` : ""}
                </Button>
              </Popconfirm>
            )}
            <Button icon={<ApartmentOutlined />} onClick={() => void openDeps()} data-testid="agent-skills-deps">{copy.depOrch}</Button>
          </Space>
          <div className="agent-skills-stats">
            <span>{copy.installedCount} <b>{skills.length}</b></span>
            <span>{copy.viewCount} <b>{filtered.length}</b></span>
            <span>{copy.versionProtocol} <b>SKILL.md v1</b></span>
          </div>
        </div>

        <div
          ref={panelsRef}
          className={maximized ? "agent-skills-panels agent-skills-panels-max" : "agent-skills-panels"}
          style={maximized ? undefined : { height: panelHeight }}
          data-testid="agent-skills-panels"
        >
          {/* 左：技能库（栏内滚动） */}
          {!maximized && (
            <section className="agent-skills-panel agent-skills-library" style={{ width: 330, flexShrink: 0 }} data-testid="agent-skills-library">
              <div className="agent-skills-panel-head">
                <b>{copy.library}</b>
                <Tag color="blue" style={{ marginInlineEnd: 0 }}>{skills.length} {copy.installedUnit}</Tag>
                <Tooltip title={copy.onlyFavorites}>
                  <Button
                    type="text"
                    size="small"
                    aria-label={copy.onlyFavorites}
                    data-testid="agent-skills-favorites-only"
                    icon={favoritesOnly ? <StarFilled style={{ color: STAR_COLOR }} /> : <StarOutlined />}
                    onClick={() => setFavoritesOnly((value) => !value)}
                  />
                </Tooltip>
                <Checkbox
                  className="agent-skills-select-all"
                  indeterminate={someVisibleChecked}
                  checked={allVisibleChecked}
                  onChange={toggleAllVisible}
                  data-testid="agent-skills-select-all"
                >
                  {copy.selectAll}
                </Checkbox>
              </div>
              <div className="agent-skills-scroll agent-skills-list" data-testid="agent-skills-list">
                {loading && skills.length === 0 ? <div className="agent-skills-center"><Spin /></div> : null}
                {!loading && filtered.length === 0 ? (
                  <div className="agent-skills-center">
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={skills.length === 0 ? copy.libraryEmpty : copy.noMatch} />
                  </div>
                ) : null}
                {filtered.map((skill) => {
                  const active = skill.id === currentId;
                  const color = iconColor(skill.name);
                  return (
                    <div
                      key={skill.id}
                      data-testid={`agent-skill-card-${skill.name}`}
                      className={`agent-skill-card${active ? " on" : ""}`}
                      onClick={() => guardDirty(() => setCurrentId(skill.id))}
                    >
                  <div className="agent-skill-card-top">
                    <Checkbox
                      checked={checkedIds.includes(skill.id)}
                      onClick={(event) => event.stopPropagation()}
                      onChange={() => toggleOne(skill.id)}
                      data-testid={`agent-skill-card-${skill.name}-checkbox`}
                    />
                    <span className="agent-skill-icon" style={{ color, background: `${color}1f` }}>
                      <ThunderboltOutlined />
                    </span>
                    <span className="agent-skill-name" title={skill.name}>{skill.name}</span>
                  </div>
                  <div className="agent-skill-card-body">
                    <div className="agent-skill-card-desc">{skill.description || "—"}</div>
                    {active ? <Tag color="processing" className="agent-skill-previewing">● {copy.previewing}</Tag> : null}
                  </div>
                  <div className="agent-skill-card-tags">
                    <Tag>{skill.repo_id ? copy.repoTag : copy.localTag}</Tag>
                    <Tag color="geekblue">{sourceLabel(skill)}</Tag>
                    <Tag color="purple">{copy.privateTag}</Tag>
                    <span className="agent-skill-version">{skill.version}</span>
                    {/* 操作按钮钉在卡片右下角：名称独占首行，长技能名不再被挤成省略号 */}
                    <span className="agent-skill-card-tools">
                      <Tooltip title={skill.favorite ? copy.unfavorite : copy.favorite}>
                        <Button
                          type="text"
                          size="small"
                          aria-label={skill.favorite ? copy.unfavorite : copy.favorite}
                          data-testid={`agent-skill-card-${skill.name}-favorite`}
                          icon={skill.favorite ? <StarFilled style={{ color: STAR_COLOR }} /> : <StarOutlined />}
                          onClick={(event) => { event.stopPropagation(); void toggleFavorite(skill); }}
                        />
                      </Tooltip>
                      <Dropdown
                        trigger={["click"]}
                        menu={{
                          items: [
                            { key: "chat", icon: <ApiOutlined />, label: copy.useInChat },
                            { key: "export", icon: <DownloadOutlined />, label: copy.exportOne },
                            { key: "copy", icon: <CopyOutlined />, label: copy.copyName },
                            ...(isAdmin ? [{ key: "uninstall", icon: <DeleteOutlined />, label: copy.uninstallOne, danger: true }] : []),
                          ],
                          onClick: ({ key }) => onCardMenu(String(key), skill),
                        }}
                      >
                        <Button
                          type="text"
                          size="small"
                          aria-label={copy.more}
                          data-testid={`agent-skill-card-${skill.name}-more`}
                          icon={<MoreOutlined />}
                          onClick={(event) => event.stopPropagation()}
                        />
                      </Dropdown>
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

          {/* 中：文件树 + 拖拽上传区 + 元数据 */}
          {!maximized && (
            <section className="agent-skills-panel agent-skills-files" style={{ width: 290, flexShrink: 0 }} data-testid="agent-skills-files">
              <div className="agent-skills-panel-head">
                <b>{copy.fileTree}</b>
                {isAdmin && current ? (
                  <span className="agent-skills-head-tools">
                    <Tooltip title={copy.uploadIntoSkill}>
                      <Button
                        type="text"
                        size="small"
                        aria-label={copy.uploadIntoSkill}
                        data-testid="agent-skills-upload-into"
                        icon={<CloudUploadOutlined />}
                        onClick={() => openUpload("merge")}
                      />
                    </Tooltip>
                    <Tooltip title={copy.newFileTitle}>
                      <Button
                        type="text"
                        size="small"
                        aria-label={copy.newFileTitle}
                        data-testid="agent-skills-new-file"
                        icon={<FileAddOutlined />}
                        onClick={() => { setNewFilePath(""); setNewFileOpen(true); }}
                      />
                    </Tooltip>
                  </span>
                ) : null}
              </div>
              {current ? (
                <>
                  <div className="agent-skills-file-owner"><b title={current.name}>{current.name}</b></div>
                  <div className="agent-skills-file-status" data-testid="agent-skills-drop-status">
                    {dropBusy ? <Spin size="small" /> : null}
                    <span>{dropBusy ? copy.statusUploading : copy.statusIdle}</span>
                  </div>
                  <div className="agent-skills-scroll agent-skills-tree" data-testid="agent-skills-tree">
                    {treeRows.map((row) => (
                      <div
                        key={row.path}
                        data-testid={`${row.isDir ? "agent-skill-dir" : "agent-skill-file"}-${row.path}`}
                        className={`agent-skills-tree-row ${row.isDir ? "is-dir" : "is-file"}${!row.isDir && row.path === currentPath ? " on" : ""}`}
                        style={{ paddingLeft: 8 + row.depth * 14 }}
                        onClick={() => (
                          row.isDir
                            ? setCollapsedDirs((prev) => {
                              const next = new Set(prev);
                              if (next.has(row.path)) next.delete(row.path); else next.add(row.path);
                              return next;
                            })
                            : guardDirty(() => void openFile(current.id, row.path))
                        )}
                      >
                        {row.isDir ? (
                          <>
                            {collapsedDirs.has(row.path) ? <RightOutlined /> : <DownOutlined />}
                            {collapsedDirs.has(row.path) ? <FolderOutlined className="anticon-folder" /> : <FolderOpenOutlined className="anticon-folder" />}
                          </>
                        ) : fileIcon(row.path)}
                        <span className="agent-skills-tree-name" title={row.path}>{row.name}</span>
                        {!row.isDir ? <span className="agent-skills-tree-size">{formatBytes(sizeByPath.get(row.path) ?? 0)}</span> : null}
                      </div>
                    ))}
                  </div>
                  {isAdmin ? (
                  <>
                    <div className="agent-skills-dropzone-wrap" title={copy.dropHint}>
                      <Upload.Dragger
                        key={dropGeneration}
                        directory
                        multiple
                        beforeUpload={() => false}
                        showUploadList={false}
                        className="agent-skills-dropzone"
                        data-testid="agent-skills-dropzone"
                        onChange={({ fileList }) => scheduleDrop(fileList)}
                      >
                        <p className="ant-upload-drag-icon"><InboxOutlined /></p>
                        <p className="ant-upload-text">{copy.dropTitle}</p>
                      </Upload.Dragger>
                    </div>
                    <div className="agent-skills-pick-row">
                        <Upload
                          multiple
                          beforeUpload={() => false}
                          showUploadList={false}
                          onChange={({ fileList }) => scheduleDrop(fileList)}
                        >
                          <Button size="small" icon={<FileOutlined />}>{copy.pickFiles}</Button>
                        </Upload>
                      </div>
                    </>
                  ) : null}
                  <div className="agent-skills-meta">
                    {([
                      [copy.skillVersion, current.version],
                      [copy.safetyLevel, current.safety_level],
                      [copy.categoryLabel, current.category],
                      [copy.sourceWay, current.source_detail],
                      // 运行时使用统计（2026-12-15）：任务/对话注入次数与最近使用时间。
                      // 时间走平台统一格式（formatLocalTime），不随浏览器区域设置变化
                      [copy.useCountLabel, String(current.use_count ?? 0)],
                      [copy.lastUsedLabel, current.last_used_at ? formatLocalTime(current.last_used_at, true) : ""],
                    ] as [string, string][]).map(([label, value]) => (
                      <div key={label} className="agent-skills-meta-row">
                        <span>{label}</span>
                        <span title={value}>{value || "—"}</span>
                      </div>
                    ))}
                  </div>
                </>
              ) : (
                <div className="agent-skills-center"><Empty description={copy.noSkillSelected} /></div>
              )}
            </section>
          )}

          {/* 右：查看器 */}
          <section className="agent-skills-panel agent-skills-viewer" style={{ flex: 1, minWidth: 0 }} data-testid="agent-skills-viewer">
            <div className="agent-skills-panel-head">
              {fileIcon(currentPath)}
              <span className="agent-skills-viewer-title" title={currentPath}>{currentPath}</span>
              {current ? <Tag color="blue" style={{ marginInlineEnd: 0 }}>{current.version}</Tag> : null}
              {current ? <Tag color={safetyTagColor(current.safety_level)} style={{ marginInlineEnd: 0 }}>{current.safety_level}</Tag> : null}
              <span className="agent-skills-head-tools">
                <Button
                  size="small"
                  icon={<ReloadOutlined />}
                  onClick={() => currentId && guardDirty(() => void openFile(currentId, currentPath))}
                >
                  {copy.refresh}
                </Button>
                {isAdmin ? (
                  <Segmented
                    value={viewMode}
                    onChange={(value) => (value === "edit" ? startEdit() : leaveEdit())}
                    options={[{ value: "view", label: copy.view }, { value: "edit", label: copy.edit }]}
                    data-testid="agent-skills-viewmode"
                  />
                ) : null}
                {isMarkdown && viewMode === "view" ? (
                  <Segmented
                    value={renderMode}
                    onChange={(value) => setRenderMode(value === "code" ? "code" : "preview")}
                    options={[{ value: "preview", label: copy.previewMode }, { value: "code", label: copy.codeMode }]}
                    data-testid="agent-skills-rendermode"
                  />
                ) : null}
                {viewMode === "edit" ? (
                  <>
                    <Button size="small" onClick={leaveEdit}>{copy.cancel}</Button>
                    <Button size="small" type="primary" loading={saving} onClick={() => void saveEdit()} data-testid="agent-skills-save">
                      {copy.save}
                    </Button>
                  </>
                ) : null}
                <Tooltip title={maximized ? copy.exitFullscreen : copy.fullscreen}>
                  <Button
                    size="small"
                    type="text"
                    aria-label={maximized ? copy.exitFullscreen : copy.fullscreen}
                    data-testid="agent-skills-fullscreen"
                    icon={maximized ? <FullscreenExitOutlined /> : <FullscreenOutlined />}
                    onClick={() => setMaximized((value) => !value)}
                  />
                </Tooltip>
              </span>
            </div>
            <div className="agent-skills-scroll agent-skills-viewer-body">
              {!current ? (
                <div className="agent-skills-center"><Empty description={copy.noSkillSelected} /></div>
              ) : fileLoading ? (
                <div className="agent-skills-center"><Spin /></div>
              ) : viewMode === "edit" ? (
                <Input.TextArea
                  value={editText}
                  onChange={(event) => setEditText(event.target.value)}
                  onKeyDown={(event) => {
                    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
                      event.preventDefault();
                      void saveEdit();
                    }
                  }}
                  autoSize={{ minRows: 22, maxRows: 46 }}
                  className="agent-skills-editor"
                  data-testid="agent-skills-editor"
                />
              ) : isMarkdown && renderMode === "preview" ? (
                <div
                  className="agent-skills-md"
                  data-testid="agent-skills-markdown"
                  dangerouslySetInnerHTML={{ __html: markdownHtml }}
                />
              ) : (
                <pre className="agent-skills-code" data-testid="agent-skills-code">{fileContent}</pre>
              )}
            </div>
          </section>
        </div>

        {/* 新增 Skill */}
        <Modal
          title={copy.createTitle}
          open={createOpen}
          onOk={() => void submitCreate()}
          onCancel={() => setCreateOpen(false)}
          okText={copy.newSkill}
          cancelText={copy.cancel}
          width={560}
          destroyOnHidden
        >
          <Form form={createForm} layout="vertical">
            <Form.Item
              name="name"
              label={copy.fieldName}
              rules={[
                { required: true, message: copy.fieldNameRule },
                {
                  validator: (_rule, value: string) => (
                    isSkillNameValid(String(value || "").trim())
                      ? Promise.resolve()
                      : Promise.reject(new Error(copy.fieldNameRule))
                  ),
                },
              ]}
            >
              <Input placeholder="welding-param-advisor" data-testid="agent-skills-create-name" />
            </Form.Item>
            <Form.Item name="description" label={copy.fieldDesc}>
              <Input.TextArea rows={2} data-testid="agent-skills-create-desc" />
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
              <Input.TextArea rows={4} className="agent-skills-editor" />
            </Form.Item>
          </Form>
        </Modal>

        {/* 上传技能 / 向技能追加文件 */}
        <Modal
          title={uploadMode === "merge" ? copy.uploadMergeTitle : copy.uploadTitle}
          open={uploadOpen}
          onOk={() => void submitUpload()}
          onCancel={() => setUploadOpen(false)}
          okText={uploadPublish ? copy.uploadPublishTarget : copy.uploadSubmit}
          cancelText={copy.cancel}
          okButtonProps={{
            disabled:
              !isSkillNameValid(uploadTarget.trim()) ||
              staged.items.length === 0 ||
              (uploadPublish && (!uploadRepoId || !stagedHasSkillMd)),
            loading: uploadBusy,
          }}
          width={580}
          destroyOnHidden
        >
          <div className="agent-skills-form">
            {uploadMode === "new" && isAdmin ? (
              <>
                <label>{copy.uploadDest}</label>
                <Segmented
                  value={uploadPublish ? "publish" : "install"}
                  onChange={(value) => {
                    const publish = value === "publish";
                    setUploadPublish(publish);
                    if (publish && !uploadRepoId) setUploadRepoId(customRepos[0]?.id ?? "");
                  }}
                  options={[
                    { value: "install", label: copy.uploadInstallTarget },
                    { value: "publish", label: copy.uploadPublishTarget },
                  ]}
                  data-testid="agent-skills-upload-dest"
                />
                {uploadPublish ? (
                  customRepos.length ? (
                    <>
                      <label>{copy.uploadPublishRepo}</label>
                      <Select
                        value={uploadRepoId || undefined}
                        onChange={(value: string) => setUploadRepoId(value)}
                        options={customRepos.map((repo) => ({ value: repo.id, label: repo.name }))}
                        style={{ width: "100%" }}
                        data-testid="agent-skills-upload-repo"
                      />
                      {stagedHasSkillMd ? null : (
                        <div className="agent-skills-hint agent-skills-error">{copy.uploadPublishNeedMd}</div>
                      )}
                    </>
                  ) : (
                    <div className="agent-skills-hint agent-skills-error">{copy.uploadPublishNoRepo}</div>
                  )
                ) : null}
              </>
            ) : null}
            <label>{copy.uploadTarget}</label>
            <Input
              value={uploadTarget}
              onChange={(event) => { setUploadNameTouched(true); setUploadTarget(event.target.value); }}
              disabled={uploadMode === "merge"}
              placeholder="welding-param-advisor"
              status={uploadTarget && !isSkillNameValid(uploadTarget.trim()) ? "error" : undefined}
              data-testid="agent-skills-upload-target"
            />
            {uploadMode === "merge" ? (
              <div className="agent-skills-hint">{copy.uploadMergeHint}</div>
            ) : uploadTarget && !isSkillNameValid(uploadTarget.trim()) ? (
              <div className="agent-skills-hint agent-skills-error">{copy.fieldNameRule}</div>
            ) : null}
            {uploadMode === "new" ? (
              <>
                <label>{copy.fieldDesc}</label>
                <Input value={uploadDesc} onChange={(event) => setUploadDesc(event.target.value)} />
              </>
            ) : null}
            <div className="agent-skills-pickers">
              <Upload
                directory
                multiple
                beforeUpload={() => false}
                showUploadList={false}
                onChange={({ fileList }) => stageFiles(fileList.map((item) => item.originFileObj as File).filter(Boolean))}
              >
                <Button icon={<FolderOpenOutlined />}>{copy.uploadChooseFolder}</Button>
              </Upload>
              <Upload
                multiple
                beforeUpload={() => false}
                showUploadList={false}
                onChange={({ fileList }) => stageFiles(fileList.map((item) => item.originFileObj as File).filter(Boolean))}
              >
                <Button icon={<FileOutlined />}>{copy.uploadChooseFiles}</Button>
              </Upload>
            </div>
            <div className="agent-skills-scroll agent-skills-staged" data-testid="agent-skills-staged">
              {staged.items.length === 0 ? (
                <span className="agent-skills-hint">{copy.uploadEmpty}</span>
              ) : staged.items.map((item) => (
                <div key={item.path} className="agent-skills-staged-row" data-testid={`agent-skills-staged-${item.path}`}>
                  {fileIcon(item.path)}
                  <span title={item.path}>{item.path}</span>
                  <CloseOutlined
                    className="agent-skills-staged-remove"
                    onClick={() => setUploadItems((prev) => prev.filter((entry) => stagedPath(entry.path) !== item.path))}
                  />
                </div>
              ))}
            </div>
            <div className="agent-skills-hint">{copy.uploadHint}</div>
          </div>
        </Modal>

        {/* 从仓库注册 */}
        <Modal title={copy.registerTitle} open={registerOpen} onCancel={() => setRegisterOpen(false)} footer={null} width={660}>
          <Select
            style={{ width: 280 }}
            value={registerRepoId || undefined}
            onChange={async (value: string) => {
              setRegisterRepoId(value);
              setCatalogLoading(true);
              try {
                setCatalog(await listRepositoryCatalog(value));
              } catch (error) {
                reportError(error);
              } finally {
                setCatalogLoading(false);
              }
            }}
            options={repos.map((repo) => ({ value: repo.id, label: repo.name }))}
          />
          {/* 自建仓库管理（2026-12-15 四期）：删仓 + 删目录条目；内置仓库无入口 */}
          {registerRepo && !registerRepo.is_builtin ? (
            <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 10 }}>
              <Popconfirm
                title={copy.repoDeleteConfirm}
                okText={copy.repoDelete}
                cancelText={copy.cancel}
                onConfirm={() => void submitDeleteRepo(registerRepo.id)}
              >
                <Button size="small" danger icon={<DeleteOutlined />} loading={repoBusy} data-testid="agent-skills-repo-delete">
                  {copy.repoDelete}
                </Button>
              </Popconfirm>
              <span className="agent-skills-hint">{`${copy.repoDescLabel}：${registerRepo.description || "—"}`}</span>
            </div>
          ) : null}
          <Spin spinning={catalogLoading}>
            <div className="agent-skills-catalog" data-testid="agent-skills-catalog">
              {catalog.map((entry) => (
                <div key={entry.name} className="agent-skills-catalog-row" data-testid={`agent-skills-catalog-${entry.name}`}>
                  <div className="agent-skills-catalog-main">
                    <b>
                      {entry.name}
                      <Tag color="blue" style={{ marginInlineEnd: 0 }}>{entry.version}</Tag>
                      <Tag color={safetyTagColor(entry.safety_level)} style={{ marginInlineEnd: 0 }}>{entry.safety_level}</Tag>
                    </b>
                    <div className="agent-skills-catalog-desc" title={entry.description}>{entry.description}</div>
                  </div>
                  {entry.installed ? <Tag color="success">{copy.registerInstalled}</Tag> : null}
                  {entry.installed ? (
                    <Popconfirm
                      title={copy.registerUpdateConfirm}
                      okText={copy.registerUpdate}
                      cancelText={copy.cancel}
                      onConfirm={() => void installEntry(registerRepoId, entry.name)}
                    >
                      <Button size="small" loading={installing === entry.name}>{copy.registerUpdate}</Button>
                    </Popconfirm>
                  ) : (
                    <Button
                      size="small"
                      type="primary"
                      loading={installing === entry.name}
                      onClick={() => void installEntry(registerRepoId, entry.name)}
                      data-testid={`agent-skills-install-${entry.name}`}
                    >
                      {copy.registerInstall}
                    </Button>
                  )}
                  {registerRepo && !registerRepo.is_builtin ? (
                    <Popconfirm
                      title={copy.entryDeleteConfirm}
                      okText={copy.entryDelete}
                      cancelText={copy.cancel}
                      onConfirm={() => void submitDeleteEntry(registerRepoId, entry.name)}
                    >
                      <Button size="small" icon={<DeleteOutlined />} loading={repoBusy} data-testid={`agent-skills-catalog-del-${entry.name}`}>
                        {copy.entryDelete}
                      </Button>
                    </Popconfirm>
                  ) : null}
                </div>
              ))}
              {!catalogLoading && catalog.length === 0 ? <Empty /> : null}
            </div>
          </Spin>
        </Modal>

        {/* 新建技能仓库（2026-12-15 四期） */}
        <Modal
          title={copy.newRepoTitle}
          open={createRepoOpen}
          onOk={() => void submitCreateRepo()}
          onCancel={() => setCreateRepoOpen(false)}
          okText={copy.createRepoOk}
          cancelText={copy.cancel}
          okButtonProps={{ disabled: !repoFormName.trim(), loading: createRepoBusy }}
          width={480}
          destroyOnHidden
        >
          <div className="agent-skills-form">
            <label>{copy.repoNameLabel}</label>
            <Input
              value={repoFormName}
              onChange={(event) => setRepoFormName(event.target.value)}
              placeholder={copy.repoNamePlaceholder}
              data-testid="agent-skills-repo-name"
            />
            <label>{copy.repoDescLabel}</label>
            <Input value={repoFormDesc} onChange={(event) => setRepoFormDesc(event.target.value)} data-testid="agent-skills-repo-desc" />
            <label>{copy.repoProviderLabel}</label>
            <Input value={repoFormProvider} onChange={(event) => setRepoFormProvider(event.target.value)} data-testid="agent-skills-repo-provider" />
          </div>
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
            <div className="agent-skills-center">
              <Spin />
              <span className="agent-skills-hint">{copy.specRunning}</span>
            </div>
          ) : (
            <div className="agent-skills-results">
              {validateResults.map((result) => (
                <div key={result.skill_id} data-testid={`agent-skill-validate-${result.name}`}>
                  <div className="agent-skills-result-head">
                    {result.name}
                    <Tag color={result.valid ? "success" : "error"}>{result.valid ? copy.specPass : copy.specFail}</Tag>
                  </div>
                  {result.issues.length === 0 ? (
                    <div className="agent-skills-hint">—</div>
                  ) : (
                    result.issues.map((issue) => (
                      <div key={`${issue.code}`} className="agent-skills-issue">
                        <Tag color={issue.level === "error" ? "red" : issue.level === "warning" ? "gold" : "blue"}>
                          {issue.level === "error" ? copy.issueError : issue.level === "warning" ? copy.issueWarning : copy.issueInfo}
                        </Tag>
                        <span><code>{issue.code}</code> {issue.message}</span>
                      </div>
                    ))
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
          width={700}
        >
          {depsGraph ? (
            <div className="agent-skills-deps">
              {depsGraph.missing.length > 0 ? (
                <Alert
                  type="warning"
                  showIcon
                  message={copy.depsMissing}
                  description={depsGraph.missing.map((name) => (
                    <div key={name} className="agent-skills-dep-row" data-testid={`agent-skills-missing-${name}`}>
                      <Tag color="volcano">{name}</Tag>
                      {(depsGraph.missing_sources[name] || []).length > 0
                        ? (depsGraph.missing_sources[name] || []).map((source) => (
                          <Button
                            key={source.repo_id}
                            size="small"
                            type="link"
                            loading={installing === name}
                            onClick={() => void installEntry(source.repo_id, name)}
                          >
                            {copy.depsInstallFrom(source.repo_name)}
                          </Button>
                        ))
                        : <span className="agent-skills-hint">{copy.depsNoSource}</span>}
                    </div>
                  ))}
                />
              ) : null}
              {depsGraph.cyclic.length > 0 ? (
                <Alert
                  type="error"
                  showIcon
                  message={copy.depsCycles}
                  description={depsGraph.cycles.map((cycle, index) => (
                    <div key={index}>{cycle.join(" → ")}</div>
                  ))}
                />
              ) : null}
              {depsGraph.missing.length === 0 && depsGraph.cyclic.length === 0 ? (
                <Alert type="success" showIcon message={copy.depsAllResolved} />
              ) : null}
              <div className="agent-skills-deps-order" data-testid="agent-skills-deps-order">
                <b>{copy.depsOrder}</b>
                {depsGraph.order.map((name, index) => <Tag key={name} color="blue">{index + 1}. {name}</Tag>)}
              </div>
              <div className="agent-skills-scroll agent-skills-catalog" style={{ maxHeight: 260 }}>
                {depsGraph.nodes.map((node) => (
                  <div key={node.name} className="agent-skills-dep-row">
                    <span className="agent-skills-dep-name">{node.name}</span>
                    {node.dependencies.length === 0 ? (
                      <span className="agent-skills-hint">{copy.depsNone}</span>
                    ) : node.dependencies.map((dep) => (
                      <Tag key={dep} color={depsGraph.missing.includes(dep) ? "volcano" : "geekblue"}>{dep}</Tag>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="agent-skills-center"><Spin /></div>
          )}
        </Modal>

        {/* 新建文件 */}
        <Modal
          title={copy.newFileTitle}
          open={newFileOpen}
          onOk={() => void submitNewFile()}
          onCancel={() => { setNewFileOpen(false); setNewFilePath(""); }}
          okText={copy.save}
          cancelText={copy.cancel}
          okButtonProps={{ disabled: !newFilePath.trim() }}
          width={440}
          destroyOnHidden
        >
          <Input
            value={newFilePath}
            onChange={(event) => setNewFilePath(event.target.value)}
            placeholder={copy.newFilePlaceholder}
            data-testid="agent-skills-new-file-path"
          />
          <div className="agent-skills-hint" style={{ marginTop: 8 }}>{copy.dropHint}</div>
        </Modal>

        {/* 拖拽覆盖确认 */}
        <Modal
          title={copy.overwriteTitle}
          open={pendingDrop !== null}
          onOk={() => pendingDrop && void commitDrop(pendingDrop)}
          onCancel={() => { setOverwritePaths([]); setPendingDrop(null); }}
          okText={copy.save}
          cancelText={copy.cancel}
          width={480}
        >
          <div className="agent-skills-hint">{copy.overwriteContent}</div>
          {overwritePaths.map((path) => (
            <div key={path} className="agent-skills-staged-row"><FileTextOutlined /><span>{path}</span></div>
          ))}
        </Modal>
        {modalContext}
      </V2PageFrame>
    </AppLayout>
  );
}
