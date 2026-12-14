/**
 * 智能体技能文件处理（已安装技能页）：上传归一、文件树构建、frontmatter 剥离。
 *
 * 上传归一规则与后端 `agent_skills.py` 的 `_unwrap_single_folder` / `_is_junk`
 * 保持一致——整包上传常带一层技能文件夹（my-skill/SKILL.md），包裹目录剥离后
 * 作为技能名；只补传 references/x.md 时不剥（剥后根目录没有 SKILL.md）。
 */

export interface UploadItem {
  path: string;
  file: File;
}

export interface FileTreeNode {
  name: string;
  /** 相对技能根目录的完整路径；目录路径不带结尾斜杠 */
  path: string;
  isDir: boolean;
  children: FileTreeNode[];
}

const JUNK_FILE_NAMES = new Set([".DS_Store", "Thumbs.db", "desktop.ini"]);
const JUNK_DIR_NAMES = new Set(["__pycache__", ".git", ".svn", ".hg", "node_modules", ".idea", ".vscode"]);

export function isJunkPath(path: string): boolean {
  const segments = path.split("/");
  return JUNK_FILE_NAMES.has(segments[segments.length - 1])
    || segments.slice(0, -1).some((segment) => JUNK_DIR_NAMES.has(segment));
}

/** 浏览器 File 上的相对路径（文件夹选择/拖拽文件夹时由浏览器写入）。 */
function relativePathOf(file: File): string {
  const relative = (file as File & { webkitRelativePath?: string }).webkitRelativePath || "";
  return relative || file.name;
}

export function uploadItemsFromFiles(files: File[]): UploadItem[] {
  return files.map((file) => ({ path: relativePathOf(file), file }));
}

export function normalizeUploadItems(items: UploadItem[]): { items: UploadItem[]; wrapper: string | null } {
  const cleaned = items.filter((item) => item.file && item.path && !isJunkPath(item.path));
  const paths = cleaned.map((item) => item.path);
  let wrapper: string | null = null;
  let normalized = cleaned;
  if (paths.length && !paths.includes("SKILL.md")) {
    const tops = new Set(paths.map((path) => path.split("/")[0]));
    const single = tops.size === 1 ? [...tops][0] : null;
    if (single && paths.every((path) => path.includes("/"))) {
      const stripped = cleaned.map((item) => ({
        path: item.path.slice(single.length + 1),
        file: item.file,
      }));
      if (stripped.some((item) => item.path === "SKILL.md")) {
        normalized = stripped;
        wrapper = single;
      }
    }
  }
  // 同路径去重：后出现的覆盖先出现的
  const byPath = new Map<string, UploadItem>();
  for (const item of normalized) byPath.set(item.path, item);
  return { items: [...byPath.values()], wrapper };
}

/** 把路径列表组织成树：SKILL.md 恒在最前，其余目录在前、文件在后，同级按名排序。 */
export function buildFileTree(paths: string[]): FileTreeNode[] {
  const root: FileTreeNode = { name: "", path: "", isDir: true, children: [] };
  const dirs = new Map<string, FileTreeNode>([["", root]]);
  const ensureDir = (path: string): FileTreeNode => {
    const existing = dirs.get(path);
    if (existing) return existing;
    const separator = path.lastIndexOf("/");
    const parent = ensureDir(separator === -1 ? "" : path.slice(0, separator));
    const node: FileTreeNode = {
      name: separator === -1 ? path : path.slice(separator + 1),
      path,
      isDir: true,
      children: [],
    };
    parent.children.push(node);
    dirs.set(path, node);
    return node;
  };
  for (const path of paths) {
    const separator = path.lastIndexOf("/");
    const parent = separator === -1 ? root : ensureDir(path.slice(0, separator));
    parent.children.push({ name: path.slice(separator + 1), path, isDir: false, children: [] });
  }
  const sortNodes = (nodes: FileTreeNode[]): FileTreeNode[] => {
    for (const node of nodes) sortNodes(node.children);
    return nodes.sort((left, right) => {
      if (left.path === "SKILL.md") return -1;
      if (right.path === "SKILL.md") return 1;
      if (left.isDir !== right.isDir) return left.isDir ? -1 : 1;
      return left.name.localeCompare(right.name, "zh-Hans-CN");
    });
  };
  return sortNodes(root.children);
}

/** 展开树用于渲染：折叠目录不输出自身子节点；返回可见节点的扁平列表（带深度）。 */
export function flattenVisibleTree(
  nodes: FileTreeNode[],
  collapsedDirs: Set<string>,
  depth = 0,
): Array<FileTreeNode & { depth: number }> {
  const rows: Array<FileTreeNode & { depth: number }> = [];
  for (const node of nodes) {
    rows.push({ ...node, depth });
    if (node.isDir && !collapsedDirs.has(node.path)) {
      rows.push(...flattenVisibleTree(node.children, collapsedDirs, depth + 1));
    }
  }
  return rows;
}

/** 预览用：去掉开头的 frontmatter 围栏（代码/编辑模式保留原文）。 */
export function stripFrontmatter(raw: string): string {
  const lines = raw.replace(/^\uFEFF/, "").split("\n");
  const start = lines.findIndex((line) => line.trim() !== "");
  if (start === -1 || lines[start].trim() !== "---") return raw;
  const end = lines.findIndex((line, index) => index > start && line.trim() === "---");
  if (end === -1) return raw;
  return lines.slice(end + 1).join("\n").replace(/^\n+/, "");
}

export function isMarkdownPath(path: string): boolean {
  return /\.(md|markdown|mdx)$/i.test(path);
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
}

/** 技能名规范（与后端 NAME_RE 一致）：小写字母/数字/连字符，≤64 字符。 */
export function isSkillNameValid(name: string): boolean {
  return /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(name) && name.length <= 64;
}

/** 触发浏览器下载（zip 导出用）。 */
export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function blobText(blob: Blob): Promise<string> {
  if (typeof blob.text === "function") return blob.text();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result ?? ""));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
}

/** responseType=blob 的请求出错时响应体也是 Blob：还原成 JSON 供 formatApiError 读取。 */
export async function normalizeBlobError(error: unknown): Promise<unknown> {
  const response = (error as { response?: { data?: unknown } } | null)?.response;
  if (!(response?.data instanceof Blob)) return error;
  try {
    response.data = JSON.parse(await blobText(response.data));
  } catch {
    response.data = undefined;
  }
  return error;
}
