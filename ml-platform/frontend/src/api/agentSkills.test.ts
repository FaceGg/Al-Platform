import { beforeEach, describe, expect, it, vi } from "vitest";
import apiClient from "./client";
import {
  batchExport,
  installFromRepository,
  listRepositoryCatalog,
  listSkills,
  readFile,
  saveFile,
  uninstallSkill,
  uploadSkillFiles,
  validateSkill,
} from "./agentSkills";

describe("agentSkills API", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("lists installed skills with optional search keyword", async () => {
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: [{ id: "s1", name: "demo" }] });
    await expect(listSkills()).resolves.toEqual([{ id: "s1", name: "demo" }]);
    expect(get).toHaveBeenCalledWith("/agent-skills", { params: undefined });
    await listSkills("治理");
    expect(get).toHaveBeenLastCalledWith("/agent-skills", { params: { q: "治理" } });
  });

  it("reads and saves skill files by path", async () => {
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: { path: "SKILL.md", content: "---" } });
    const put = vi.spyOn(apiClient, "put").mockResolvedValue({ data: { id: "s1" } });
    await readFile("s1", "SKILL.md");
    expect(get).toHaveBeenCalledWith("/agent-skills/s1/file", { params: { path: "SKILL.md" } });
    await saveFile("s1", "references/a.md", "# a");
    expect(put).toHaveBeenCalledWith("/agent-skills/s1/file", { path: "references/a.md", content: "# a" });
  });

  it("validates and uninstalls by id", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { valid: true, issues: [] } });
    const del = vi.spyOn(apiClient, "delete").mockResolvedValue({ data: undefined });
    await validateSkill("s1");
    expect(post).toHaveBeenCalledWith("/agent-skills/s1/validate");
    await uninstallSkill("s1");
    expect(del).toHaveBeenCalledWith("/agent-skills/s1");
  });

  it("exports a bundle and installs from repository catalog", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({
      data: { format: "agent-skills-bundle", skills: [] },
    });
    const get = vi.spyOn(apiClient, "get").mockResolvedValue({ data: [] });
    await batchExport(["s1", "s2"]);
    expect(post).toHaveBeenCalledWith("/agent-skills/batch-export", { ids: ["s1", "s2"] });
    await installFromRepository("repo-1", "agent-skill-authoring");
    expect(post).toHaveBeenLastCalledWith("/agent-skills/repositories/repo-1/install", {
      name: "agent-skill-authoring",
    });
    await listRepositoryCatalog("repo-1");
    expect(get).toHaveBeenCalledWith("/agent-skills/repositories/repo-1/catalog");
  });

  it("uploads multipart files with relative paths", async () => {
    const post = vi.spyOn(apiClient, "post").mockResolvedValue({ data: { id: "s9" } });
    const file = new File(["# hi"], "SKILL.md", { type: "text/markdown" });
    await uploadSkillFiles("demo-skill", "描述", [{ path: "SKILL.md", file }]);
    const [url, form, config] = post.mock.calls[0] as unknown as [
      string,
      FormData,
      { headers: Record<string, string> },
    ];
    expect(url).toBe("/agent-skills/upload");
    expect(form).toBeInstanceOf(FormData);
    expect(form.get("name")).toBe("demo-skill");
    expect(form.get("description")).toBe("描述");
    expect(form.get("paths")).toBe("SKILL.md");
    expect(form.get("files")).toBeInstanceOf(File);
    expect(config.headers["Content-Type"]).toBe("multipart/form-data");
  });
});
