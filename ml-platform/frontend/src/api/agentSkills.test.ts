import { beforeEach, describe, expect, it, vi } from "vitest";
import apiClient from "./client";
import {
  createSkill,
  exportSkillsZip,
  getDependencyGraph,
  installFromRepository,
  listRepositoryCatalog,
  listSkills,
  readFile,
  recommendSkills,
  saveFile,
  setFavorite,
  uninstallSkill,
  uploadSkillFiles,
  validateSkill,
} from "./agentSkills";

describe("agentSkills API", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("recommends skills by lexical relevance", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({
      data: [{ skill_id: "s1", name: "tightening-spec", version: "v1.0.0", category: "工艺", safety_level: "L1-辅助", score: 9, matched: ["拧紧"] }],
    });
    const items = await recommendSkills("拧紧 质量分析", 3);
    expect(post).toHaveBeenCalledWith("/agent-skills/recommend", { text: "拧紧 质量分析", limit: 3 });
    expect(items).toHaveLength(1);
    expect(items[0].matched).toEqual(["拧紧"]);
  });

  it("lists installed skills", async () => {
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: [{ id: "s1", name: "demo" }] });
    await expect(listSkills()).resolves.toEqual([{ id: "s1", name: "demo" }]);
    expect(get).toHaveBeenCalledWith("/agent-skills");
  });

  it("creates a skill and reads/saves files by path", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { id: "s1" } });
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: { path: "SKILL.md", content: "---" } });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({ data: { id: "s1" } });
    await createSkill({ name: "demo", description: "d" });
    expect(post).toHaveBeenCalledWith("/agent-skills", { name: "demo", description: "d" });
    await readFile("s1", "SKILL.md");
    expect(get).toHaveBeenCalledWith("/agent-skills/s1/file", { params: { path: "SKILL.md" } });
    await saveFile("s1", "references/a.md", "# a");
    expect(put).toHaveBeenCalledWith("/agent-skills/s1/file", { path: "references/a.md", content: "# a" });
  });

  it("toggles favorites, validates and uninstalls by id", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { valid: true, issues: [] } });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({ data: { favorite: true } });
    const del = vi.spyOn(apiClient, "delete").mockResolvedValue({ data: undefined });
    await setFavorite("s1", true);
    expect(put).toHaveBeenCalledWith("/agent-skills/s1/favorite", { favorite: true });
    await validateSkill("s1");
    expect(post).toHaveBeenCalledWith("/agent-skills/s1/validate");
    await uninstallSkill("s1");
    expect(del).toHaveBeenCalledWith("/agent-skills/s1");
  });

  it("exports a zip blob and loads the dependency graph", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: new Blob(["zip"]) });
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({
      data: { nodes: [], edges: [], missing: [], missing_sources: {}, cycles: [], cyclic: [], order: [] },
    });
    const blob = await exportSkillsZip(["s1", "s2"]);
    expect(blob).toBeInstanceOf(Blob);
    expect(post).toHaveBeenCalledWith(
      "/agent-skills/batch-export",
      { ids: ["s1", "s2"], format: "zip" },
      { responseType: "blob" },
    );
    await expect(getDependencyGraph()).resolves.toMatchObject({ missing: [], order: [] });
    expect(get).toHaveBeenCalledWith("/agent-skills/dependencies");
  });

  it("installs from a repository catalog", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { id: "s3" } });
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: [] });
    await listRepositoryCatalog("repo-1");
    expect(get).toHaveBeenCalledWith("/agent-skills/repositories/repo-1/catalog");
    await installFromRepository("repo-1", "agent-skill-authoring");
    expect(post).toHaveBeenCalledWith("/agent-skills/repositories/repo-1/install", {
      name: "agent-skill-authoring",
    });
  });

  it("uploads multipart files keeping paths and files aligned", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { id: "s9", skipped: [], wrapper: null } });
    const root = new File(["# root"], "SKILL.md", { type: "text/markdown" });
    const nested = new File(["print(1)"], "check.py", { type: "text/x-python" });
    await uploadSkillFiles("demo-skill", "描述", [
      { path: "SKILL.md", file: root },
      { path: "scripts/check.py", file: nested },
    ]);
    const [url, form, config] = post.mock.calls[0] as unknown as [
      string,
      FormData,
      { headers: Record<string, string> },
    ];
    expect(url).toBe("/agent-skills/upload");
    expect(form).toBeInstanceOf(FormData);
    expect(form.get("name")).toBe("demo-skill");
    expect(form.get("description")).toBe("描述");
    expect(form.getAll("paths")).toEqual(["SKILL.md", "scripts/check.py"]);
    // 第三个实参是文件名：用相对路径的末段，保证中文/多级路径下文件名正确
    expect(form.getAll("files").map((entry) => (entry as File).name)).toEqual(["SKILL.md", "check.py"]);
    expect(config.headers["Content-Type"]).toBe("multipart/form-data");
  });
});
