import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { LangProvider } from "../i18n";
import { formatLocalTime } from "../utils/time";
import AgentSkillsPage from "./AgentSkillsPage";

const apiMocks = vi.hoisted(() => ({
  listSkills: vi.fn(),
  listRepositories: vi.fn(),
  listRepositoryCatalog: vi.fn(),
  listFiles: vi.fn(),
  readFile: vi.fn(),
  saveFile: vi.fn(),
  createSkill: vi.fn(),
  uninstallSkill: vi.fn(),
  setFavorite: vi.fn(),
  installFromRepository: vi.fn(),
  validateSkill: vi.fn(),
  exportSkillsZip: vi.fn(),
  getDependencyGraph: vi.fn(),
  uploadSkillFiles: vi.fn(),
  createRepository: vi.fn(),
  publishRepositoryEntry: vi.fn(),
  deleteRepositoryEntry: vi.fn(),
  deleteRepository: vi.fn(),
}));

vi.mock("../api/agentSkills", () => apiMocks);
vi.mock("../components/AppLayout", () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const skillA = {
  id: "skill-a",
  repo_id: "repo-1",
  name: "agent-skill-eval-governance",
  description: "多 Skill 双模编排、安全审计、四维评测与发布治理。",
  author: "平台工程组",
  provider: "中汽智造",
  tags: ["治理", "评测"],
  version: "v1.0.0",
  safety_level: "L2-平台治理",
  category: "Skill 工程治理",
  source_type: "repo",
  source_detail: "仓库 · 2026K-04 工业技能库",
  enabled: true,
  favorite: false,
  use_count: 0,
  last_used_at: null,
  file_count: 3,
  total_size: 4096,
  created_by: "admin",
  created_at: "2026-12-14T10:00:00Z",
  updated_at: "2026-12-14T10:00:00Z",
};

const skillB = {
  ...skillA,
  id: "skill-b",
  repo_id: null,
  name: "local-welding-advisor",
  description: "本地新建的焊接参数顾问技能。",
  tags: ["焊接", "参数"],
  source_type: "created",
  source_detail: "手动新建",
};

const skillC = {
  ...skillA,
  id: "skill-c",
  name: "vision-defect-review",
  description: "缺陷图像复判、混淆矩阵核对与人机协同复核工单生成。",
  tags: ["视觉"],
};

const skillMd = [
  "---",
  "name: agent-skill-eval-governance",
  "description: 多 Skill 双模编排、安全审计与发布治理。",
  "version: v1.0.0",
  "---",
  "",
  "# agent-skill-eval-governance",
  "",
  "## 输入规范",
  "",
  "| 字段 | 必填 | 说明 |",
  "| --- | --- | --- |",
  "| `governance_task` | 是 | orchestration / security_review |",
].join("\n");

const filesA = [
  { path: "SKILL.md", size: 2048 },
  { path: "references/评测指标基线表.md", size: 512 },
  { path: "scripts/validate_pack.py", size: 564 },
];

function renderPage() {
  const view = render(
    <LangProvider>
      <MemoryRouter>
        <AgentSkillsPage />
      </MemoryRouter>
    </LangProvider>,
  );
  return view;
}

function card(name: string): HTMLElement {
  return screen.getByTestId(`agent-skill-card-${name}`);
}

/** 卡片多选框（antd Checkbox 把 data-* 透传到 input；点 label 同样生效）。 */
function checkboxOf(name: string): HTMLElement {
  return screen.getByTestId(`agent-skill-card-${name}-checkbox`);
}

/** 工具条右侧统计文案：「已安装技能 N 当前视图 M 版本协议 SKILL.md v1」。 */
function statsText(): string {
  return document.querySelector(".agent-skills-stats")?.textContent ?? "";
}

async function waitCards() {
  await waitFor(() => expect(screen.getByTestId("agent-skill-card-agent-skill-eval-governance")).toBeVisible());
  await waitFor(() => expect(apiMocks.readFile).toHaveBeenCalled());
  await waitFor(() => expect(screen.queryByText("agent-skill-eval-governance", { selector: "h1" })).toBeInTheDocument());
}

function makeFile(name: string, relativePath?: string, content = "# hi"): File {
  const file = new File([content], name, { type: "text/markdown" });
  if (relativePath) Object.defineProperty(file, "webkitRelativePath", { value: relativePath });
  return file;
}

/** rc-upload 对 directory 拖拽区只认 dataTransfer.items（webkitGetAsEntry 遍历）：
 *  模拟一个文件条目，fullPath 即拖入的相对路径。 */
function dropFile(dropzone: HTMLElement, file: File, fullPath: string) {
  const entry = { isFile: true, fullPath, file: (done: (value: File) => void) => done(file) };
  fireEvent.drop(dropzone, {
    dataTransfer: { files: [file], items: [{ kind: "file", webkitGetAsEntry: () => entry }] },
  });
}

describe("AgentSkillsPage", () => {
  beforeEach(() => {
    localStorage.setItem("lang", "zh");
    localStorage.setItem("role", "admin");
    apiMocks.listSkills.mockReset().mockResolvedValue([skillA, skillB, skillC]);
    apiMocks.listRepositories.mockReset().mockResolvedValue([
      { id: "repo-1", name: "2026K-04 工业技能库", description: "", provider: "中汽智造", catalog_size: 10, is_builtin: true },
    ]);
    apiMocks.listRepositoryCatalog.mockReset().mockResolvedValue([
      {
        name: "agent-skill-authoring",
        description: "工业 SOP 标准化封装。",
        version: "v1.1.0",
        safety_level: "L2-平台治理",
        category: "Skill 工程治理",
        tags: [],
        installed: false,
      },
    ]);
    apiMocks.listFiles.mockReset().mockImplementation((id: string) => Promise.resolve(id === "skill-a" ? filesA : [filesA[0]]));
    apiMocks.readFile.mockReset().mockImplementation((_id: string, path: string) => Promise.resolve({
      path,
      content: path === "SKILL.md" ? skillMd : "# 附加文件内容",
    }));
    apiMocks.saveFile.mockReset().mockResolvedValue({ ...skillA });
    apiMocks.createSkill.mockReset().mockResolvedValue({ ...skillB, id: "skill-new" });
    apiMocks.setFavorite.mockReset().mockResolvedValue(undefined);
    apiMocks.uninstallSkill.mockReset().mockResolvedValue(undefined);
    apiMocks.installFromRepository.mockReset().mockResolvedValue({ ...skillA });
    apiMocks.validateSkill.mockReset().mockImplementation((id: string) => Promise.resolve({
      skill_id: id,
      name: id === "skill-a" ? skillA.name : skillB.name,
      valid: id === "skill-a",
      issues: id === "skill-a" ? [] : [
        { level: "error", code: "FM_MISSING", message: "缺少 frontmatter" },
        { level: "warning", code: "FRONTMATTER_TOO_LONG", message: "frontmatter 超出 Token 预算" },
      ],
    }));
    apiMocks.getDependencyGraph.mockReset().mockResolvedValue({
      nodes: [
        { name: skillA.name, version: "v1.0.0", category: "治理", dependencies: ["agent-skill-authoring"] },
        { name: skillB.name, version: "v1.0.0", category: "工艺", dependencies: [] },
      ],
      edges: [{ from: skillA.name, to: "agent-skill-authoring", missing: true }],
      missing: ["agent-skill-authoring"],
      missing_sources: {
        "agent-skill-authoring": [{ repo_id: "repo-1", repo_name: "2026K-04 工业技能库", version: "v1.1.0" }],
      },
      cycles: [],
      cyclic: [],
      order: [skillB.name, skillA.name],
    });
    apiMocks.exportSkillsZip.mockReset().mockResolvedValue(new Blob(["zip"]));
    apiMocks.uploadSkillFiles.mockReset().mockResolvedValue({
      ...skillA,
      skipped: [{ path: "assets/logo.png", reason: "binary" }],
      wrapper: null,
    });
    // 自建仓库（2026-12-15 四期）
    apiMocks.createRepository.mockReset().mockResolvedValue({
      id: "repo-2", name: "2026-工业智能体", description: "", provider: "", catalog_size: 0, is_builtin: false,
    });
    apiMocks.publishRepositoryEntry.mockReset().mockResolvedValue({
      name: "my-repo-skill", version: "v1.0.0", replaced: false, catalog_size: 1, skipped: [],
    });
    apiMocks.deleteRepositoryEntry.mockReset().mockResolvedValue(undefined);
    apiMocks.deleteRepository.mockReset().mockResolvedValue(undefined);
  });

  it("renders heading, three panels, file tree with folders and sanitized markdown preview", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { level: 2 })).toHaveTextContent("智能体中心/已安装技能");
    await waitCards();
    // 三栏齐全，且面板容器带显式像素高度（三栏按它等高）
    const panels = screen.getByTestId("agent-skills-panels");
    expect(panels.style.height).toMatch(/^\d+(\.\d+)?px$/);
    expect(within(panels).getAllByTestId(/agent-skills-(library|files|viewer)/)).toHaveLength(3);
    // 统计：已安装 3 / 当前视图 3 / 协议
    expect(screen.getByText("SKILL.md v1")).toBeInTheDocument();
    // 真树形：references 文件夹 + 文件
    expect(screen.getByTestId("agent-skill-file-SKILL.md")).toBeVisible();
    expect(screen.getByTestId("agent-skill-dir-references")).toBeVisible();
    expect(screen.getByTestId("agent-skill-file-references/评测指标基线表.md")).toBeVisible();
    expect(screen.getByTestId("agent-skill-file-scripts/validate_pack.py")).toBeVisible();
    // 预览剥离 frontmatter：从正文一级标题开始，不含 frontmatter 字面
    const markdown = screen.getByTestId("agent-skills-markdown");
    expect(within(markdown).getByText("输入规范")).toBeVisible();
    expect(markdown.textContent).not.toContain("name: agent-skill-eval-governance");
    expect(within(markdown).getByText("orchestration / security_review")).toBeVisible();
    // 中栏元数据
    expect(screen.getByText("安全分级")).toBeInTheDocument();
    expect(screen.getAllByText("仓库 · 2026K-04 工业技能库").length).toBeGreaterThan(0);
    // 拖拽上传区存在
    expect(screen.getByTestId("agent-skills-dropzone")).toBeInTheDocument();
  });

  it("sanitizes hostile markup coming from skill content", async () => {
    apiMocks.readFile.mockReset().mockImplementation((_id: string, path: string) => Promise.resolve({
      path,
      content: [
        "---",
        "name: agent-skill-eval-governance",
        "description: 恶意样本",
        "version: v1.0.0",
        "---",
        "",
        "# 标题",
        "",
        '<img src=x onerror="alert(1)">',
        "",
        "[点我](javascript:alert(1))",
        "",
        "<script>alert(2)</script>",
        "",
        "[正常链接](https://example.com/doc)",
      ].join("\n"),
    }));
    renderPage();
    await waitFor(() => expect(screen.getByTestId("agent-skills-markdown")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByTestId("agent-skills-markdown").textContent).toContain("标题"));
    const markdown = screen.getByTestId("agent-skills-markdown");
    expect(markdown.querySelector("script")).toBeNull();
    expect(markdown.querySelector("[onerror]")).toBeNull();
    expect(markdown.innerHTML).not.toContain("javascript:");
    expect(markdown.querySelector("a[href]")?.getAttribute("href")).toBe("https://example.com/doc");
    expect(markdown.querySelectorAll("a[href]")).toHaveLength(1);
    expect(markdown.querySelector("a[href]")?.getAttribute("rel")).toBe("noopener noreferrer");
  });

  it("filters cards by keyword, repository and favorites", async () => {
    renderPage();
    await waitCards();
    // 关键词：标签命中
    fireEvent.change(screen.getByTestId("agent-skills-search"), { target: { value: "视觉" } });
    expect(screen.queryByTestId("agent-skill-card-agent-skill-eval-governance")).not.toBeInTheDocument();
    expect(screen.getByTestId("agent-skill-card-vision-defect-review")).toBeVisible();
    expect(statsText()).toMatch(/已安装技能\s*3.*当前视图\s*1/s);
    fireEvent.change(screen.getByTestId("agent-skills-search"), { target: { value: "" } });
    // 只看收藏：初始无人收藏 → 空态
    fireEvent.click(screen.getByTestId("agent-skills-favorites-only"));
    expect(screen.getByText("没有匹配的技能")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("agent-skills-favorites-only"));
    expect(screen.getByTestId("agent-skill-card-local-welding-advisor")).toBeVisible();
  });

  it("toggles favorites optimistically and filters to favorites", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByTestId("agent-skill-card-local-welding-advisor-favorite"));
    await waitFor(() => expect(apiMocks.setFavorite).toHaveBeenCalledWith("skill-b", true));
    fireEvent.click(screen.getByTestId("agent-skills-favorites-only"));
    expect(screen.queryByTestId("agent-skill-card-agent-skill-eval-governance")).not.toBeInTheDocument();
    expect(screen.getByTestId("agent-skill-card-local-welding-advisor")).toBeVisible();
    // 取消收藏后在该筛选下消失
    fireEvent.click(screen.getByTestId("agent-skill-card-local-welding-advisor-favorite"));
    await waitFor(() => expect(apiMocks.setFavorite).toHaveBeenLastCalledWith("skill-b", false));
    expect(screen.queryByTestId("agent-skill-card-local-welding-advisor")).not.toBeInTheDocument();
  });

  it("select-all only touches visible cards and keeps hidden selections", async () => {
    renderPage();
    await waitCards();
    // 先勾选一张
    fireEvent.click(checkboxOf("vision-defect-review"));
    // 过滤到只剩 local-welding-advisor：全选不应误判为「已全选」，也不该清掉被隐藏的勾选
    fireEvent.change(screen.getByTestId("agent-skills-search"), { target: { value: "advisor" } });
    expect(screen.queryByTestId("agent-skill-card-vision-defect-review")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("agent-skills-select-all"));
    await waitFor(() => expect(screen.getByTestId("agent-skills-uninstall")).toHaveTextContent("2"));
    // 再点一次：只取消可见的那张，被隐藏的勾选保留
    fireEvent.click(screen.getByTestId("agent-skills-select-all"));
    await waitFor(() => expect(screen.getByTestId("agent-skills-uninstall")).toHaveTextContent("1"));
  });

  it("switches skill cards and reloads the file tree", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByTestId("agent-skill-card-local-welding-advisor"));
    await waitFor(() => expect(card("local-welding-advisor").textContent).toContain("预览中"));
    expect(apiMocks.listFiles).toHaveBeenCalledWith("skill-b");
    expect(apiMocks.readFile).toHaveBeenCalledWith("skill-b", "SKILL.md");
    await waitFor(() => expect(screen.queryByTestId("agent-skill-file-references/评测指标基线表.md")).not.toBeInTheDocument());
  });

  it("ignores a stale file response that arrives after switching skills", async () => {
    apiMocks.readFile.mockReset().mockImplementation((id: string, path: string) => (
      id === "skill-a"
        ? new Promise((resolve) => setTimeout(() => resolve({ path, content: "# A-LATE-CONTENT" }), 60))
        : Promise.resolve({ path, content: "# B-CONTENT" })
    ));
    renderPage();
    await waitFor(() => expect(card("agent-skill-eval-governance")).toBeVisible());
    fireEvent.click(card("local-welding-advisor"));
    await waitFor(() => expect(screen.getByTestId("agent-skills-markdown").textContent).toContain("B-CONTENT"));
    await act(async () => { await new Promise((resolve) => setTimeout(resolve, 120)); });
    expect(screen.getByTestId("agent-skills-markdown").textContent).not.toContain("A-LATE-CONTENT");
    expect(screen.getByTestId("agent-skills-markdown").textContent).toContain("B-CONTENT");
  });

  it("collapses and expands tree folders and opens non-markdown files as code", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByTestId("agent-skill-dir-references"));
    expect(screen.queryByTestId("agent-skill-file-references/评测指标基线表.md")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("agent-skill-dir-references"));
    fireEvent.click(screen.getByTestId("agent-skill-file-scripts/validate_pack.py"));
    await waitFor(() => expect(screen.getByTestId("agent-skills-code")).toHaveTextContent("# 附加文件内容"));
    // 非 Markdown 文件不显示「预览/代码」切换
    expect(screen.queryByTestId("agent-skills-rendermode")).not.toBeInTheDocument();
  });

  it("switches a markdown file between rendered preview and raw code", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(within(screen.getByTestId("agent-skills-rendermode")).getByText("代码"));
    const code = screen.getByTestId("agent-skills-code");
    expect(code.textContent).toContain("name: agent-skill-eval-governance");
    expect(screen.queryByTestId("agent-skills-markdown")).not.toBeInTheDocument();
    fireEvent.click(within(screen.getByTestId("agent-skills-rendermode")).getByText("预览"));
    expect(screen.getByTestId("agent-skills-markdown")).toBeInTheDocument();
  });

  it("runs spec check on the selection and shows graded issues", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(checkboxOf("local-welding-advisor"));
    fireEvent.click(screen.getByTestId("agent-skills-validate"));
    const result = await screen.findByTestId("agent-skill-validate-local-welding-advisor");
    expect(within(result).getByText("未通过")).toBeInTheDocument();
    expect(within(result).getByText("错误")).toBeInTheDocument();
    expect(within(result).getByText("警告")).toBeInTheDocument();
    expect(within(result).getByText(/FRONTMATTER_TOO_LONG/)).toBeInTheDocument();
    expect(apiMocks.validateSkill).toHaveBeenCalledTimes(1);
    expect(apiMocks.validateSkill).toHaveBeenCalledWith("skill-b");
  });

  it("exports the selection as a zip", async () => {
    // jsdom 不支持 blob 下载导航：桩掉对象 URL 与 <a>.click，只断言触发与文件名
    const downloads: string[] = [];
    const createObjectURL = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:mock");
    const revokeObjectURL = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const anchorClick = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function mock(this: HTMLAnchorElement) {
      downloads.push(this.download);
    });
    renderPage();
    await waitCards();
    fireEvent.click(checkboxOf("vision-defect-review"));
    fireEvent.click(screen.getByTestId("agent-skills-export"));
    await waitFor(() => expect(apiMocks.exportSkillsZip).toHaveBeenCalledWith(["skill-c"]));
    await waitFor(() => expect(downloads).toHaveLength(1));
    expect(downloads[0]).toMatch(/^agent-skills-\d{4}-\d{2}-\d{2}\.zip$/);
    expect(createObjectURL).toHaveBeenCalled();
    anchorClick.mockRestore();
    revokeObjectURL.mockRestore();
    createObjectURL.mockRestore();
  });

  it("uninstalls checked skills after confirmation", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(checkboxOf("vision-defect-review"));
    fireEvent.click(screen.getByTestId("agent-skills-uninstall"));
    // 确认按钮明示动作（卸载）且为危险色，不用泛化的「确定」
    const confirm = await screen.findByRole("button", { name: /^卸\s*载$/ });
    expect(confirm.className).toContain("ant-btn-dangerous");
    fireEvent.click(confirm);
    await waitFor(() => expect(apiMocks.uninstallSkill).toHaveBeenCalledWith("skill-c"));
    await waitFor(() => expect(apiMocks.listSkills).toHaveBeenCalledTimes(2));
  });

  it("edits SKILL.md and saves back through the API", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(within(screen.getByTestId("agent-skills-viewmode")).getByText("编辑"));
    fireEvent.change(screen.getByTestId("agent-skills-editor"), {
      target: { value: "---\nname: agent-skill-eval-governance\ndescription: 更新\nversion: v1.1.0\n---\n# 更新后" },
    });
    fireEvent.click(screen.getByTestId("agent-skills-save"));
    await waitFor(() => expect(apiMocks.saveFile).toHaveBeenCalledWith(
      "skill-a",
      "SKILL.md",
      "---\nname: agent-skill-eval-governance\ndescription: 更新\nversion: v1.1.0\n---\n# 更新后",
    ));
    await waitFor(() => expect(screen.getByTestId("agent-skills-markdown").textContent).toContain("更新后"));
  });

  it("asks before discarding unsaved edits when switching skills", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(within(screen.getByTestId("agent-skills-viewmode")).getByText("编辑"));
    fireEvent.change(screen.getByTestId("agent-skills-editor"), { target: { value: "未保存的内容" } });
    fireEvent.click(card("local-welding-advisor"));
    // 出现放弃确认（antd confirm 的标题会渲染可见/无障碍两份），未确认前不切换
    expect((await screen.findAllByText("放弃未保存的修改？")).length).toBeGreaterThan(0);
    expect(apiMocks.readFile).not.toHaveBeenCalledWith("skill-b", "SKILL.md");
    fireEvent.click(screen.getByRole("button", { name: "放弃修改" }));
    await waitFor(() => expect(apiMocks.readFile).toHaveBeenCalledWith("skill-b", "SKILL.md"));
    // 无修改时切换不弹确认
    await waitFor(() => expect(screen.getByTestId("agent-skills-markdown")).toBeInTheDocument());
    fireEvent.click(card("vision-defect-review"));
    await waitFor(() => expect(apiMocks.readFile).toHaveBeenCalledWith("skill-c", "SKILL.md"));
    expect(screen.queryAllByText("放弃未保存的修改？")).toHaveLength(0);
  });

  it("toggles fullscreen on the viewer", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByTestId("agent-skills-fullscreen"));
    expect(screen.getByTestId("agent-skills-panels")).toHaveClass("agent-skills-panels-max");
    expect(screen.queryByTestId("agent-skills-library")).not.toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("agent-skills-library")).toBeInTheDocument());
  });

  it("fits the panel height to the viewport below the panels and reuses spare shell height", async () => {
    // jsdom 无布局：用属性桩模拟「面板布局顶边 242px、视口 950px、外壳最小高度把文档撑到 978px」
    const innerHeight = Object.getOwnPropertyDescriptor(window, "innerHeight");
    Object.defineProperty(window, "innerHeight", { value: 950, configurable: true, writable: true });
    const offsetTop = vi
      .spyOn(HTMLElement.prototype, "offsetTop", "get")
      .mockImplementation(function (this: HTMLElement) {
        return this.dataset.testid === "agent-skills-panels" ? 242 : 0;
      });
    type LooseScrollHeight = { scrollHeight?: number };
    type LooseScrollingElement = { scrollingElement?: Element };
    const scroller = document.documentElement;
    const hadOwnScrollHeight = Object.prototype.hasOwnProperty.call(scroller, "scrollHeight");
    const hadScrollingElement = Object.prototype.hasOwnProperty.call(document, "scrollingElement");
    Object.defineProperty(scroller, "scrollHeight", { value: 978, configurable: true });
    Object.defineProperty(document, "scrollingElement", { value: scroller, configurable: true });
    try {
      renderPage();
      await waitCards();
      // 保守高度 = 950 - 242 - 16 = 692（面板自身不引起整页滚动），再把外壳富余的 28px 补给面板
      expect(screen.getByTestId("agent-skills-panels").style.height).toBe("720px");
    } finally {
      if (innerHeight) Object.defineProperty(window, "innerHeight", innerHeight);
      offsetTop.mockRestore();
      if (!hadOwnScrollHeight) delete (scroller as unknown as LooseScrollHeight).scrollHeight;
      if (!hadScrollingElement) delete (document as unknown as LooseScrollingElement).scrollingElement;
    }
  });

  it("creates a new file under a new folder and opens it for editing", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByTestId("agent-skills-new-file"));
    fireEvent.change(screen.getByTestId("agent-skills-new-file-path"), { target: { value: "references/deep/新表.md" } });
    fireEvent.click(screen.getByRole("button", { name: "保 存" }));
    await waitFor(() => expect(apiMocks.saveFile).toHaveBeenCalledWith("skill-a", "references/deep/新表.md", ""));
    await waitFor(() => expect(screen.getByTestId("agent-skills-editor")).toBeInTheDocument());
  });

  it("creates a skill from the form with a validated kebab-case name", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByRole("button", { name: /新增 Skill/ }));
    const dialog = await screen.findByRole("dialog");
    const submit = () => fireEvent.click(within(dialog).getByRole("button", { name: /新增 Skill/ }));
    fireEvent.change(screen.getByTestId("agent-skills-create-name"), { target: { value: "Bad Name" } });
    submit();
    expect(await screen.findByText(/须为 kebab-case/)).toBeInTheDocument();
    expect(apiMocks.createSkill).not.toHaveBeenCalled();
    fireEvent.change(screen.getByTestId("agent-skills-create-name"), { target: { value: "welding-param-advisor" } });
    fireEvent.change(screen.getByTestId("agent-skills-create-desc"), { target: { value: "焊接参数顾问" } });
    submit();
    await waitFor(() => expect(apiMocks.createSkill).toHaveBeenCalledWith(expect.objectContaining({
      name: "welding-param-advisor",
      description: "焊接参数顾问",
      version: "v1.0.0",
    })));
  });

  it("stages a wrapped skill folder, prefills the name and uploads it", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByRole("button", { name: /上传技能/ }));
    // Modal 渲染在 document.body 的 portal 里，不能从 render 容器里找；rc-upload 每次选择后
    // 会有意重建 <input>（key=uid，便于重复选同一文件），所以每次选择前都要重新查询
    const folderInput = () => document.querySelector(".agent-skills-pickers .ant-upload input[type=file]") as HTMLInputElement;
    // Windows 下文件夹里 references/… 先于 SKILL.md 到达（antd 逐个触发 onChange）：
    // 第一个文件单独到达时还看不出整包带了一层文件夹
    fireEvent.change(folderInput(), { target: { files: [makeFile("x.md", "my-new-skill/references/x.md")] } });
    await screen.findByTestId("agent-skills-staged-my-new-skill/references/x.md");
    expect((screen.getByTestId("agent-skills-upload-target") as HTMLInputElement).value).toBe("");
    fireEvent.change(folderInput(), { target: { files: [makeFile("SKILL.md", "my-new-skill/SKILL.md", "---\nname: my-new-skill\n---\n")] } });
    await screen.findByTestId("agent-skills-staged-SKILL.md");
    // 整批归一后每个文件只有一条路径，不留剥离前的旧路径
    expect(screen.getByTestId("agent-skills-staged-references/x.md")).toBeInTheDocument();
    expect(screen.queryByTestId("agent-skills-staged-my-new-skill/references/x.md")).not.toBeInTheDocument();
    expect(document.querySelectorAll(".agent-skills-staged-row")).toHaveLength(2);
    // 名称预填由 effect 在暂存渲染之后触发，而 antd 上传回调本身在 Promise 里异步到达：
    // 「暂存行已出现」不等于「预填已落」，须等待而非同步断言（CI ubuntu 上同步读恒为空）
    await waitFor(() =>
      expect((screen.getByTestId("agent-skills-upload-target") as HTMLInputElement).value).toBe("my-new-skill"),
    );
    // 暂存项可移除
    fireEvent.click(screen.getByTestId("agent-skills-staged-references/x.md").querySelector(".agent-skills-staged-remove")!);
    expect(screen.queryByTestId("agent-skills-staged-references/x.md")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "开始上传" }));
    await waitFor(() => expect(apiMocks.uploadSkillFiles).toHaveBeenCalled());
    const [name, description, items] = apiMocks.uploadSkillFiles.mock.calls[0];
    expect(name).toBe("my-new-skill");
    expect(description).toBe("");
    expect(items.map((item: { path: string }) => item.path)).toEqual(["SKILL.md"]);
  });

  it("shows the localized fallback, not axios's English message, when the upload gets no response", async () => {
    apiMocks.uploadSkillFiles.mockRejectedValueOnce(Object.assign(new Error("Network Error"), { response: undefined }));
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByRole("button", { name: /上传技能/ }));
    const folderInput = () => document.querySelector(".agent-skills-pickers .ant-upload input[type=file]") as HTMLInputElement;
    fireEvent.change(folderInput(), { target: { files: [makeFile("SKILL.md", "my-new-skill/SKILL.md", "---\nname: my-new-skill\n---\n")] } });
    await screen.findByTestId("agent-skills-staged-SKILL.md");
    fireEvent.click(screen.getByRole("button", { name: "开始上传" }));
    await waitFor(() => expect(apiMocks.uploadSkillFiles).toHaveBeenCalled());
    expect(await screen.findByText("技能操作失败")).toBeInTheDocument();
    expect(screen.queryByText("Network Error")).not.toBeInTheDocument();
    // 弹层保持打开，可直接重试
    expect(screen.getByRole("button", { name: "开始上传" })).toBeInTheDocument();
  });

  it("refreshes the file tree after appending files to the current skill through the dialog", async () => {
    let appended = false;
    apiMocks.listFiles.mockImplementation((id: string) => Promise.resolve(
      id !== "skill-a" ? [filesA[0]] : appended ? [...filesA, { path: "extra.md", size: 8 }] : filesA,
    ));
    apiMocks.uploadSkillFiles.mockImplementation(async () => {
      appended = true;
      return { ...skillA, skipped: [], wrapper: null };
    });
    renderPage();
    await waitCards();
    await screen.findByTestId("agent-skill-file-SKILL.md");
    expect(screen.queryByTestId("agent-skill-file-extra.md")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("agent-skills-upload-into"));
    const fileInput = () => document.querySelector(".agent-skills-pickers input[type=file]:not([webkitdirectory])") as HTMLInputElement;
    fireEvent.change(fileInput(), { target: { files: [makeFile("extra.md")] } });
    await screen.findByTestId("agent-skills-staged-extra.md");
    expect((screen.getByTestId("agent-skills-upload-target") as HTMLInputElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "开始上传" }));
    // 技能没变不会触发文件树重载：必须显式刷新，否则新文件要切走再切回才出现
    await screen.findByTestId("agent-skill-file-extra.md");
  });

  it("uploads files dropped on the file-tree dropzone after the batch settles", async () => {
    renderPage();
    await waitCards();
    const dropTarget = screen.getByTestId("agent-skills-dropzone");
    dropFile(dropTarget, makeFile("x.md", "", "# x"), "/references/x.md");
    // 防抖窗口内不提交
    expect(apiMocks.uploadSkillFiles).not.toHaveBeenCalled();
    await waitFor(() => expect(apiMocks.uploadSkillFiles).toHaveBeenCalled(), { timeout: 2000 });
    const [name, description, items] = apiMocks.uploadSkillFiles.mock.calls[0];
    expect(name).toBe(skillA.name);
    expect(description).toBe("");
    expect(items.map((item: { path: string }) => item.path)).toEqual(["references/x.md"]);
  });

  it("asks before a drop overwrites an existing file", async () => {
    renderPage();
    await waitCards();
    dropFile(screen.getByTestId("agent-skills-dropzone"), makeFile("a.md", "", "# a"), "/scripts/validate_pack.py");
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("覆盖确认")).toBeInTheDocument();
    expect(within(dialog).getByText("scripts/validate_pack.py")).toBeInTheDocument();
    expect(apiMocks.uploadSkillFiles).not.toHaveBeenCalled();
    fireEvent.click(within(dialog).getByRole("button", { name: "保 存" }));
    await waitFor(() => expect(apiMocks.uploadSkillFiles).toHaveBeenCalled());
    expect(apiMocks.uploadSkillFiles.mock.calls[0][2].map((item: { path: string }) => item.path)).toEqual(["scripts/validate_pack.py"]);
  });

  it("installs from the repository catalog and offers one-click install for missing dependencies", async () => {
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByRole("button", { name: /从仓库注册/ }));
    fireEvent.click(await screen.findByTestId("agent-skills-install-agent-skill-authoring"));
    await waitFor(() => expect(apiMocks.installFromRepository).toHaveBeenCalledWith("repo-1", "agent-skill-authoring"));
    fireEvent.click(screen.getByTestId("agent-skills-deps"));
    const missing = await screen.findByTestId("agent-skills-missing-agent-skill-authoring");
    expect(within(missing).getByRole("button", { name: /从 2026K-04 工业技能库 安装/ })).toBeInTheDocument();
    const order = screen.getByTestId("agent-skills-deps-order");
    expect(order.textContent).toContain("1. local-welding-advisor");
    expect(order.textContent).toContain("2. agent-skill-eval-governance");
  });

  it("hides every write entry for non-admin users", async () => {
    localStorage.setItem("role", "engineer");
    renderPage();
    await waitCards();
    // 用正则匹配可访问名（antd 图标按钮的名字带图标前缀），否定断言才有意义
    expect(screen.queryByRole("button", { name: /上传技能/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /从仓库注册/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /新增 Skill/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /卸载/ })).not.toBeInTheDocument();
    expect(screen.queryByTestId("agent-skills-upload-into")).not.toBeInTheDocument();
    expect(screen.queryByTestId("agent-skills-new-file")).not.toBeInTheDocument();
    expect(screen.queryByTestId("agent-skills-dropzone")).not.toBeInTheDocument();
    expect(screen.queryByTestId("agent-skills-viewmode")).not.toBeInTheDocument();
    // 只读入口保留：查看、导出、校验、依赖、收藏
    expect(screen.getByTestId("agent-skills-export")).toBeInTheDocument();
    expect(screen.getByTestId("agent-skills-validate")).toBeInTheDocument();
    expect(screen.getByTestId("agent-skills-favorites-only")).toBeInTheDocument();
  });

  it("shows runtime usage stats and jumps to AI chat from the card menu", async () => {
    // 运行时接入（2026-12-15）：元数据「使用次数/最近使用」行 + 卡片菜单
    // 「在 AI 对话中使用」→ /chat?skill=<id>
    apiMocks.listSkills.mockResolvedValue([
      { ...skillA, use_count: 7, last_used_at: "2026-12-15T02:30:00" },
      skillB,
      skillC,
    ]);
    render(
      <LangProvider>
        <MemoryRouter initialEntries={["/agent/skills"]}>
          <Routes>
            <Route path="/agent/skills" element={<AgentSkillsPage />} />
            <Route path="*" element={<div>CHAT-TARGET</div>} />
          </Routes>
        </MemoryRouter>
      </LangProvider>,
    );
    await waitCards();
    expect(screen.getByText("使用次数")).toBeInTheDocument();
    expect(screen.getByText("7")).toBeInTheDocument();
    expect(screen.getByText("最近使用")).toBeInTheDocument();
    // 最近使用时间走平台统一格式：期望值用同一个格式化函数算出，与运行环境的
    // 区域设置、时区都无关（此前直接断言 2026/12/15，只在 zh-CN、东八区机器上成立，
    // CI 的 en-US/UTC 环境必败）。后端给的是无时区后缀的 UTC 时间。
    const expectedTime = formatLocalTime("2026-12-15T02:30:00", true);
    expect(expectedTime).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/);
    expect(screen.getByText(expectedTime)).toBeInTheDocument();
    fireEvent.click(screen.getByTestId(`agent-skill-card-${skillA.name}-more`));
    fireEvent.click(await screen.findByText("在 AI 对话中使用"));
    await waitFor(() => expect(screen.getByText("CHAT-TARGET")).toBeInTheDocument());
  });

  it("creates a custom repository from the toolbar", async () => {
    // 自建仓库（2026-12-15 四期）：工具条「新建仓库」→ 弹窗 → createRepository
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByTestId("agent-skills-new-repo"));
    fireEvent.change(await screen.findByTestId("agent-skills-repo-name"), { target: { value: "2026-工业智能体" } });
    fireEvent.change(screen.getByTestId("agent-skills-repo-desc"), { target: { value: "自建测试仓库" } });
    fireEvent.change(screen.getByTestId("agent-skills-repo-provider"), { target: { value: "车间一组" } });
    // antd 对两个汉字的按钮文案自动插空格（「创建」→「创 建」），断言用正则
    fireEvent.click(screen.getByRole("button", { name: /创\s*建/ }));
    await waitFor(() => expect(apiMocks.createRepository).toHaveBeenCalledTimes(1));
    expect(apiMocks.createRepository.mock.calls[0][0]).toEqual({
      name: "2026-工业智能体", description: "自建测试仓库", provider: "车间一组",
    });
  });

  it("publishes staged files into a custom repository via the upload dialog", async () => {
    apiMocks.listRepositories.mockResolvedValue([
      { id: "repo-1", name: "2026K-04 工业技能库", description: "", provider: "", catalog_size: 10, is_builtin: true },
      { id: "repo-2", name: "2026-工业智能体", description: "自建", provider: "", catalog_size: 0, is_builtin: false },
    ]);
    renderPage();
    await waitCards();
    fireEvent.click(screen.getByRole("button", { name: /上传技能/ }));
    const folderInput = () => document.querySelector(".agent-skills-pickers .ant-upload input[type=file]") as HTMLInputElement;
    fireEvent.change(folderInput(), { target: { files: [makeFile("SKILL.md", "SKILL.md", "---\nname: my-repo-skill\n---\n")] } });
    await screen.findByTestId("agent-skills-staged-SKILL.md");
    fireEvent.change(screen.getByTestId("agent-skills-upload-target"), { target: { value: "my-repo-skill" } });
    // 切到「发布到仓库」：自动选中第一个自建仓库（无需与 jsdom 不稳定的下拉交互）
    fireEvent.click(screen.getByTestId("agent-skills-upload-dest").querySelector(".ant-segmented-item:nth-child(2) .ant-segmented-item-input")!);
    await waitFor(() => expect(screen.getByTestId("agent-skills-upload-repo")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "发布到仓库" }));
    await waitFor(() => expect(apiMocks.publishRepositoryEntry).toHaveBeenCalledTimes(1));
    const [repoId, name, description] = apiMocks.publishRepositoryEntry.mock.calls[0];
    expect(repoId).toBe("repo-2");
    expect(name).toBe("my-repo-skill");
    expect(description).toBe("");
    expect(apiMocks.uploadSkillFiles).not.toHaveBeenCalled();
  });

  it("blocks publishing when there is no custom repository or no SKILL.md", async () => {
    const stage = async () => {
      fireEvent.click(screen.getByRole("button", { name: /上传技能/ }));
      const folderInput = () => document.querySelector(".agent-skills-pickers .ant-upload input[type=file]") as HTMLInputElement;
      fireEvent.change(folderInput(), { target: { files: [makeFile("references/x.md", "references/x.md")] } });
      await screen.findByTestId("agent-skills-staged-references/x.md");
      fireEvent.change(screen.getByTestId("agent-skills-upload-target"), { target: { value: "some-skill" } });
      fireEvent.click(screen.getByTestId("agent-skills-upload-dest").querySelector(".ant-segmented-item:nth-child(2) .ant-segmented-item-input")!);
    };
    // 阶段一：只有内置仓库 → 提示先建仓，发布按钮禁用
    const view = renderPage();
    await waitCards();
    await stage();
    expect(await screen.findByText(/还没有自建仓库/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "发布到仓库" })).toBeDisabled();
    view.unmount();
    // 阶段二：有自建仓库但包里没有 SKILL.md → 提示 + 禁用（页面须重挂载才会重新拉仓库清单）
    apiMocks.listRepositories.mockResolvedValue([
      { id: "repo-2", name: "2026-工业智能体", description: "", provider: "", catalog_size: 0, is_builtin: false },
    ]);
    renderPage();
    await waitCards();
    await stage();
    expect(await screen.findByText(/必须包含 SKILL\.md/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "发布到仓库" })).toBeDisabled();
  });

  it("offers repository and catalog-entry deletion only for custom repositories", async () => {
    // 从仓库注册弹窗：自建仓库有「删除仓库」与逐条目「删除」；内置仓库无入口。
    // Popconfirm 的确认键在 portal 弹层里，用 .ant-popover 作用域查找，避开同名触发按钮
    const popoverConfirm = async (name: RegExp) => {
      // Popconfirm 弹层常驻 DOM（隐藏态带 ant-popover-hidden），取「可见且含目标按钮」的那一个
      const popover = await waitFor(() => {
        const el = [...document.querySelectorAll(".ant-popover")].find(
          (node) => !node.classList.contains("ant-popover-hidden") && within(node as HTMLElement).queryByRole("button", { name }),
        );
        expect(el).toBeTruthy();
        return el as HTMLElement;
      });
      fireEvent.click(within(popover).getByRole("button", { name }));
    };
    // 内置仓库断言放首挂载（首挂载打开注册弹窗的链路已被既有用例证明稳定）
    const firstView = renderPage();
    await waitCards();
    fireEvent.click(screen.getByRole("button", { name: /从仓库注册/ }));
    await screen.findByTestId("agent-skills-catalog-agent-skill-authoring");
    expect(screen.queryByTestId("agent-skills-repo-delete")).not.toBeInTheDocument();
    expect(screen.queryByTestId("agent-skills-catalog-del-agent-skill-authoring")).not.toBeInTheDocument();
    firstView.unmount();
    // 自建仓库：删除入口出现（卸载上一棵渲染树，避免重复匹配）
    apiMocks.listRepositories.mockResolvedValue([
      { id: "repo-2", name: "2026-工业智能体", description: "自建", provider: "", catalog_size: 1, is_builtin: false },
    ]);
    apiMocks.listRepositoryCatalog.mockResolvedValue([
      { name: "my-repo-skill", description: "已发布", version: "v1.0.0", safety_level: "L1-辅助", category: "通用", tags: [], installed: false },
    ]);
    const view = renderPage();
    await waitCards();
    fireEvent.click(screen.getByRole("button", { name: /从仓库注册/ }));
    // openRegister 默认选第一个仓库 = 自建仓库
    await screen.findByTestId("agent-skills-catalog-my-repo-skill");
    expect(screen.getByTestId("agent-skills-repo-delete")).toBeInTheDocument();
    expect(screen.getByTestId("agent-skills-catalog-del-my-repo-skill")).toBeInTheDocument();
    // 删条目：确认后调用接口并刷新目录
    fireEvent.click(screen.getByTestId("agent-skills-catalog-del-my-repo-skill"));
    await popoverConfirm(/^删\s*除$/);
    await waitFor(() => expect(apiMocks.deleteRepositoryEntry).toHaveBeenCalledWith("repo-2", "my-repo-skill"));
    // 删仓库
    fireEvent.click(screen.getByTestId("agent-skills-repo-delete"));
    await popoverConfirm(/删\s*除\s*仓\s*库/);
    await waitFor(() => expect(apiMocks.deleteRepository).toHaveBeenCalledWith("repo-2"));
    view.unmount();
  });
});
