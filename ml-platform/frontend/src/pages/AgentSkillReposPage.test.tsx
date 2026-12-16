import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LangProvider } from "../i18n";
import AgentSkillReposPage from "./AgentSkillReposPage";

const apiMocks = vi.hoisted(() => ({
  listRepositories: vi.fn(),
  listRepositoryCatalog: vi.fn(),
  createRepository: vi.fn(),
  publishRepositoryEntry: vi.fn(),
  deleteRepositoryEntry: vi.fn(),
  deleteRepository: vi.fn(),
  renameRepository: vi.fn(),
}));

vi.mock("../api/agentSkills", () => apiMocks);
vi.mock("../components/AppLayout", () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const builtinRepo = {
  id: "repo-1", name: "平台内置技能库", description: "平台内置工业技能目录", provider: "中汽智造",
  catalog_size: 10, is_builtin: true,
};
const customRepo = {
  id: "repo-2", name: "2026-工业智能体", description: "自建技能仓库", provider: "车间一组",
  catalog_size: 1, is_builtin: false,
};

function renderPage() {
  return render(
    <LangProvider>
      <MemoryRouter>
        <AgentSkillReposPage />
      </MemoryRouter>
    </LangProvider>,
  );
}

describe("AgentSkillReposPage", () => {
  beforeEach(() => {
    localStorage.setItem("lang", "zh");
    localStorage.setItem("role", "admin");
    apiMocks.listRepositories.mockReset().mockResolvedValue([builtinRepo, customRepo]);
    apiMocks.listRepositoryCatalog.mockReset().mockResolvedValue([
      { name: "my-repo-skill", description: "已发布的技能", version: "v1.0.0", safety_level: "L1-辅助", category: "通用", tags: [], installed: false },
    ]);
    apiMocks.createRepository.mockReset().mockResolvedValue({ ...customRepo, id: "repo-3", name: "新仓库" });
    apiMocks.publishRepositoryEntry.mockReset().mockResolvedValue({
      name: "my-repo-skill", version: "v1.0.0", replaced: false, catalog_size: 2, skipped: [],
    });
    apiMocks.deleteRepositoryEntry.mockReset().mockResolvedValue(undefined);
    apiMocks.deleteRepository.mockReset().mockResolvedValue(undefined);
    apiMocks.renameRepository.mockReset().mockResolvedValue({ ...customRepo, name: "改名仓库" });
  });

  it("renders repositories with builtin/custom tags and admin controls on custom only", async () => {
    renderPage();
    expect(await screen.findByTestId("skill-repo-card-平台内置技能库")).toBeInTheDocument();
    expect(screen.getByTestId("skill-repo-card-2026-工业智能体")).toBeInTheDocument();
    // 自建仓库：发布/删除入口齐全
    expect(screen.getByTestId("skill-repo-publish-2026-工业智能体")).toBeInTheDocument();
    expect(screen.getByTestId("skill-repo-delete-2026-工业智能体")).toBeInTheDocument();
    // 内置仓库：无发布/删除入口
    expect(screen.queryByTestId("skill-repo-publish-平台内置技能库")).not.toBeInTheDocument();
    expect(screen.queryByTestId("skill-repo-delete-平台内置技能库")).not.toBeInTheDocument();
    // 内置/自建标签
    expect(screen.getByText("内置")).toBeInTheDocument();
    expect(screen.getByText("自建")).toBeInTheDocument();
  });

  it("renames a custom repository from the card", async () => {
    renderPage();
    await screen.findByTestId("skill-repo-card-2026-工业智能体");
    fireEvent.click(screen.getByTestId("skill-repo-rename-2026-工业智能体"));
    const nameInput = await screen.findByTestId("skill-repos-rename-name");
    expect((nameInput as HTMLInputElement).value).toBe("2026-工业智能体");
    fireEvent.change(nameInput, { target: { value: "工业智能体技能库" } });
    fireEvent.change(screen.getByTestId("skill-repos-rename-desc"), { target: { value: "新描述" } });
    fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }));
    await waitFor(() => expect(apiMocks.renameRepository).toHaveBeenCalledTimes(1));
    expect(apiMocks.renameRepository.mock.calls[0]).toEqual([
      "repo-2",
      { name: "工业智能体技能库", description: "新描述", provider: "车间一组" },
    ]);
  });

  it("expands only one repository catalog at a time", async () => {
    // 展开互斥（2026-12-16 用户实测回归钉）：点一个仓库的「展开目录」，
    // 其他仓库的目录必须保持收起；再点第二个则第一个自动收起。
    const secondCustom = { id: "repo-3", name: "第二自建仓", description: "", provider: "", catalog_size: 0, is_builtin: false };
    apiMocks.listRepositories.mockResolvedValue([builtinRepo, customRepo, secondCustom]);
    renderPage();
    await screen.findByTestId("skill-repo-card-2026-工业智能体");
    expect(screen.queryByTestId("skill-repo-catalog-2026-工业智能体")).not.toBeInTheDocument();
    fireEvent.click(within(screen.getByTestId("skill-repo-card-2026-工业智能体")).getByRole("button", { name: /展开目录/ }));
    await screen.findByTestId("skill-repo-catalog-2026-工业智能体");
    // 其他仓库（含内置仓）目录保持收起
    expect(screen.getByTestId("skill-repo-card-第二自建仓").querySelector(".skill-repo-catalog")).toBeNull();
    expect(screen.getByTestId("skill-repo-card-平台内置技能库").querySelector(".skill-repo-catalog")).toBeNull();
    // 点第二个自建仓 → 第一个收起
    fireEvent.click(within(screen.getByTestId("skill-repo-card-第二自建仓")).getByRole("button", { name: /展开目录/ }));
    await screen.findByTestId("skill-repo-catalog-第二自建仓");
    expect(screen.queryByTestId("skill-repo-catalog-2026-工业智能体")).not.toBeInTheDocument();
    // 再点一次 = 收起
    fireEvent.click(within(screen.getByTestId("skill-repo-card-第二自建仓")).getByRole("button", { name: /收起目录/ }));
    await waitFor(() => expect(screen.queryByTestId("skill-repo-catalog-第二自建仓")).not.toBeInTheDocument());
  });

  it("creates a repository from the toolbar", async () => {
    renderPage();
    fireEvent.click(await screen.findByTestId("skill-repos-new"));
    fireEvent.change(await screen.findByTestId("skill-repos-repo-name"), { target: { value: "车间技能库" } });
    fireEvent.change(screen.getByTestId("skill-repos-repo-desc"), { target: { value: "描述" } });
    fireEvent.change(screen.getByTestId("skill-repos-repo-provider"), { target: { value: "产线" } });
    fireEvent.click(screen.getByRole("button", { name: /创\s*建/ }));
    await waitFor(() => expect(apiMocks.createRepository).toHaveBeenCalledTimes(1));
    expect(apiMocks.createRepository.mock.calls[0][0]).toEqual({
      name: "车间技能库", description: "描述", provider: "产线",
    });
  });

  it("expands the catalog and deletes a custom entry after confirmation", async () => {
    renderPage();
    const card = await screen.findByTestId("skill-repo-card-2026-工业智能体");
    // 两张卡片都有「展开目录」，作用域到目标卡片
    fireEvent.click(within(card).getByRole("button", { name: /展开目录/ }));
    await screen.findByTestId("skill-repo-catalog-2026-工业智能体");
    expect(screen.getByTestId("skill-repo-entry-my-repo-skill")).toBeInTheDocument();
    // Popconfirm 确认键在 portal 弹层，按「可见+含目标按钮」作用域查找
    // Popconfirm 弹层里取消在前：按文案取确认键（「删除」两字被 antd 插空格）
    fireEvent.click(screen.getByTestId("skill-repo-entry-del-my-repo-skill"));
    const popover = await waitFor(() => {
      const el = [...document.querySelectorAll(".ant-popover")].find(
        (node) => !node.classList.contains("ant-popover-hidden") && node.textContent?.includes("从仓库目录移除"),
      );
      expect(el).toBeTruthy();
      return el as HTMLElement;
    });
    fireEvent.click(within(popover).getByRole("button", { name: /^删\s*除$/ }));
    await waitFor(() => expect(apiMocks.deleteRepositoryEntry).toHaveBeenCalledWith("repo-2", "my-repo-skill"));
    // 目录与仓库清单刷新
    await waitFor(() => expect(apiMocks.listRepositoryCatalog).toHaveBeenCalled());
  });

  it("publishes staged files into the repository", async () => {
    renderPage();
    await screen.findByTestId("skill-repo-card-2026-工业智能体");
    fireEvent.click(screen.getByTestId("skill-repo-publish-2026-工业智能体"));
    fireEvent.change(await screen.findByTestId("skill-repos-publish-name"), { target: { value: "my-repo-skill" } });
    const fileInput = () => document.querySelectorAll(".ant-upload input[type=file]")[1] as HTMLInputElement;
    fireEvent.change(fileInput(), { target: { files: [new File(["---\nname: my-repo-skill\n---\n"], "SKILL.md", { type: "text/markdown" })] } });
    await screen.findByTestId("skill-repos-staged-SKILL.md");
    // 确定键作用域到弹窗 footer：卡片上的「发布技能」按钮同名会被正则误命中
    fireEvent.click(within(document.querySelector(".ant-modal-footer") as HTMLElement).getByRole("button", { name: /发\s*布/ }));
    await waitFor(() => expect(apiMocks.publishRepositoryEntry).toHaveBeenCalledTimes(1));
    const [repoId, name, description, items] = apiMocks.publishRepositoryEntry.mock.calls[0];
    expect(repoId).toBe("repo-2");
    expect(name).toBe("my-repo-skill");
    expect(description).toBe("");
    expect(items.map((item: { path: string }) => item.path)).toEqual(["SKILL.md"]);
  });

  it("blocks publishing without SKILL.md", async () => {
    renderPage();
    await screen.findByTestId("skill-repo-card-2026-工业智能体");
    fireEvent.click(screen.getByTestId("skill-repo-publish-2026-工业智能体"));
    fireEvent.change(await screen.findByTestId("skill-repos-publish-name"), { target: { value: "some-skill" } });
    const fileInput = () => document.querySelectorAll(".ant-upload input[type=file]")[1] as HTMLInputElement;
    fireEvent.change(fileInput(), { target: { files: [new File(["# 只有参考"], "references/x.md", { type: "text/markdown" })] } });
    await screen.findByTestId("skill-repos-staged-references/x.md");
    expect(await screen.findByText(/必须包含 SKILL\.md/)).toBeInTheDocument();
    expect(within(document.querySelector(".ant-modal-footer") as HTMLElement).getByRole("button", { name: /发\s*布/ })).toBeDisabled();
  });

  it("hides write controls for non-admin users", async () => {
    localStorage.setItem("role", "engineer");
    renderPage();
    expect(await screen.findByTestId("skill-repo-card-2026-工业智能体")).toBeInTheDocument();
    expect(screen.queryByTestId("skill-repos-new")).not.toBeInTheDocument();
    expect(screen.queryByTestId("skill-repo-publish-2026-工业智能体")).not.toBeInTheDocument();
    expect(screen.queryByTestId("skill-repo-delete-2026-工业智能体")).not.toBeInTheDocument();
  });
});
