import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LangProvider } from "../i18n";
import AgentSkillsPage from "./AgentSkillsPage";

const apiMocks = vi.hoisted(() => ({
  listSkills: vi.fn(),
  listRepositories: vi.fn(),
  listRepositoryCatalog: vi.fn(),
  listFiles: vi.fn(),
  readFile: vi.fn(),
  saveFile: vi.fn(),
  createSkill: vi.fn(),
  updateSkill: vi.fn(),
  uninstallSkill: vi.fn(),
  installFromRepository: vi.fn(),
  validateSkill: vi.fn(),
  batchExport: vi.fn(),
  getDependencyGraph: vi.fn(),
  uploadSkillFiles: vi.fn(),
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
  name: "industrial-ontology-modeling",
  description: "七类多源工业知识 OWL/ISA-95 领域本体建模。",
  source_type: "created",
  source_detail: "手动新建",
  version: "v1.1.0",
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

function renderPage() {
  return render(
    <LangProvider>
      <MemoryRouter>
        <AgentSkillsPage />
      </MemoryRouter>
    </LangProvider>,
  );
}

describe("AgentSkillsPage", () => {
  beforeEach(() => {
    localStorage.setItem("lang", "zh");
    localStorage.setItem("role", "admin");
    apiMocks.listSkills.mockReset().mockResolvedValue([skillA, skillB]);
    apiMocks.listRepositories.mockReset().mockResolvedValue([
      { id: "repo-1", name: "2026K-04 工业技能库", description: "", provider: "中汽智造", catalog_size: 10 },
    ]);
    apiMocks.listFiles.mockReset().mockResolvedValue([
      { path: "SKILL.md", size: 2048 },
      { path: "references/评测指标基线表.md", size: 512 },
    ]);
    apiMocks.readFile.mockReset().mockImplementation((_id: string, path: string) =>
      Promise.resolve({ path, content: skillMd }));
    apiMocks.saveFile.mockReset().mockResolvedValue({ id: "skill-a" });
    apiMocks.validateSkill.mockReset().mockResolvedValue({
      skill_id: "skill-a",
      name: "agent-skill-eval-governance",
      valid: false,
      issues: [{ level: "warning", code: "FRONTMATTER_TOO_LONG", message: "frontmatter 超出 Token 预算" }],
    });
    apiMocks.getDependencyGraph.mockReset().mockResolvedValue({
      nodes: [],
      edges: [],
      missing: [],
      cycles: [],
    });
    apiMocks.batchExport.mockReset().mockResolvedValue({ format: "agent-skills-bundle", skills: [] });
    apiMocks.uninstallSkill.mockReset().mockResolvedValue(undefined);
    apiMocks.installFromRepository.mockReset().mockResolvedValue(skillA);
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
  });

  it("renders heading, library cards, file tree and markdown preview", async () => {
    renderPage();
    expect(await screen.findByRole("heading", { level: 2 })).toHaveTextContent("智能体中心/已安装技能");
    await waitFor(() => expect(screen.getByTestId(`agent-skill-card-${skillA.name}`)).toBeVisible());
    expect(screen.getByTestId(`agent-skill-card-${skillB.name}`)).toBeVisible();
    // 统计与仓库下拉（「已安装技能」同时出现在标题与统计区，这里断言统计口径与协议文案）
    expect(screen.getByText("SKILL.md v1")).toBeInTheDocument();
    expect(screen.getByText("2026K-04 工业技能库")).toBeInTheDocument();
    // 文件树：默认选中第一个技能，SKILL.md 与附加文件齐出
    expect(screen.getByTestId("agent-skill-file-SKILL.md")).toBeVisible();
    expect(screen.getByTestId("agent-skill-file-references/评测指标基线表.md")).toBeVisible();
    // SKILL.md 以 markdown 渲染：正文标题与表格内容可见
    await waitFor(() => expect(screen.getByTestId("agent-skills-markdown")).toBeVisible());
    expect(screen.getByTestId("agent-skills-markdown").textContent).toContain("输入规范");
    // 中栏元数据（来源方式在卡片标签与元数据区各出现一次）
    expect(screen.getByText("安全分级")).toBeInTheDocument();
    expect(screen.getAllByText("仓库 · 2026K-04 工业技能库").length).toBeGreaterThan(0);
  });

  it("filters cards by keyword", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByTestId(`agent-skill-card-${skillA.name}`)).toBeVisible());
    fireEvent.change(screen.getByTestId("agent-skills-search"), { target: { value: "ontolog" } });
    expect(screen.queryByTestId(`agent-skill-card-${skillA.name}`)).not.toBeInTheDocument();
    expect(screen.getByTestId(`agent-skill-card-${skillB.name}`)).toBeVisible();
  });

  it("switches skill card and reloads its file tree", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByTestId(`agent-skill-card-${skillA.name}`)).toBeVisible());
    fireEvent.click(screen.getByTestId(`agent-skill-card-${skillB.name}`));
    await waitFor(() =>
      expect(screen.getByTestId(`agent-skill-card-${skillB.name}`).textContent).toContain("预览中"));
    expect(apiMocks.listFiles).toHaveBeenCalledWith("skill-b");
    expect(apiMocks.readFile).toHaveBeenCalledWith("skill-b", "SKILL.md");
  });

  it("runs spec check on selection and shows issues", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByTestId(`agent-skill-card-${skillA.name}`)).toBeVisible());
    fireEvent.click(screen.getByTestId(`agent-skill-card-${skillA.name}`).querySelector("input[type=checkbox]")!);
    fireEvent.click(screen.getByText("规范校验"));
    await waitFor(() => expect(screen.getByTestId("agent-skill-validate-agent-skill-eval-governance")).toBeVisible());
    expect(screen.getByText("未通过")).toBeInTheDocument();
    expect(screen.getByText(/FRONTMATTER_TOO_LONG/)).toBeInTheDocument();
    expect(apiMocks.validateSkill).toHaveBeenCalledWith("skill-a");
  });

  it("edits SKILL.md and saves back through the API", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByTestId("agent-skills-markdown")).toBeVisible());
    fireEvent.click(screen.getByText("编辑"));
    const editor = screen.getByTestId("agent-skills-editor");
    fireEvent.change(editor, { target: { value: "---\nname: updated\n---\n# 更新后" } });
    fireEvent.click(screen.getByTestId("agent-skills-save"));
    await waitFor(() => expect(apiMocks.saveFile).toHaveBeenCalledWith("skill-a", "SKILL.md", "---\nname: updated\n---\n# 更新后"));
  });
});
