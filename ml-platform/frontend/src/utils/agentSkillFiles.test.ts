import { describe, expect, it } from "vitest";
import {
  buildFileTree,
  flattenVisibleTree,
  formatBytes,
  isMarkdownPath,
  isSkillNameValid,
  normalizeBlobError,
  normalizeUploadItems,
  stripFrontmatter,
  uploadItemsFromFiles,
  type UploadItem,
} from "./agentSkillFiles";

function item(path: string, name = "f"): UploadItem {
  const file = new File(["content"], name, { type: "text/plain" });
  return { path, file };
}

describe("normalizeUploadItems", () => {
  it("unwraps a single top-level skill folder and reports it as the wrapper", () => {
    const result = normalizeUploadItems([
      item("my-skill/SKILL.md"),
      item("my-skill/references/table.md"),
      item("my-skill/scripts/check.py"),
    ]);
    expect(result.wrapper).toBe("my-skill");
    expect(result.items.map((entry) => entry.path)).toEqual([
      "SKILL.md",
      "references/table.md",
      "scripts/check.py",
    ]);
  });

  it("keeps paths when root already has SKILL.md or files span several folders", () => {
    expect(normalizeUploadItems([item("SKILL.md"), item("refs/a.md")]).wrapper).toBeNull();
    const spread = normalizeUploadItems([item("a/SKILL.md"), item("b/x.md")]);
    expect(spread.wrapper).toBeNull();
    expect(spread.items.map((entry) => entry.path)).toEqual(["a/SKILL.md", "b/x.md"]);
  });

  it("keeps references/ upload paths (no SKILL.md after stripping)", () => {
    const result = normalizeUploadItems([item("references/x.md"), item("references/y.md")]);
    expect(result.wrapper).toBeNull();
    expect(result.items.map((entry) => entry.path)).toEqual(["references/x.md", "references/y.md"]);
  });

  it("does not unwrap when the top-level entry is a bare file", () => {
    const result = normalizeUploadItems([item("SKILL.md")]);
    expect(result.wrapper).toBeNull();
    expect(result.items).toHaveLength(1);
  });

  it("drops junk files and dedupes paths with last-one-wins", () => {
    const result = normalizeUploadItems([
      item("SKILL.md", "first"),
      item("SKILL.md", "second"),
      item(".DS_Store"),
      item("__pycache__/mod.pyc"),
      item("docs/.git/config"),
    ]);
    expect(result.items).toHaveLength(1);
    expect(result.items[0].file.name).toBe("second");
  });
});

describe("uploadItemsFromFiles", () => {
  it("prefers webkitRelativePath and falls back to the file name", () => {
    const nested = new File(["a"], "SKILL.md");
    Object.defineProperty(nested, "webkitRelativePath", { value: "pack/SKILL.md" });
    const loose = new File(["b"], "notes.md");
    expect(uploadItemsFromFiles([nested, loose]).map((entry) => entry.path)).toEqual([
      "pack/SKILL.md",
      "notes.md",
    ]);
  });
});

describe("buildFileTree / flattenVisibleTree", () => {
  it("orders SKILL.md first, then folders before files, each sorted", () => {
    const tree = buildFileTree([
      "zz.md",
      "references/b.md",
      "scripts/check.py",
      "SKILL.md",
      "references/a.md",
      "references/deep/c.md",
    ]);
    expect(tree.map((node) => node.path)).toEqual([
      "SKILL.md",
      "references",
      "scripts",
      "zz.md",
    ]);
    const references = tree[1];
    expect(references.isDir).toBe(true);
    expect(references.children.map((node) => node.path)).toEqual([
      "references/deep",
      "references/a.md",
      "references/b.md",
    ]);
  });

  it("flattens with depth and hides children of collapsed folders", () => {
    const tree = buildFileTree(["SKILL.md", "references/a.md", "references/deep/c.md"]);
    const expanded = flattenVisibleTree(tree, new Set());
    expect(expanded.map((row) => [row.path, row.depth])).toEqual([
      ["SKILL.md", 0],
      ["references", 0],
      ["references/deep", 1],
      ["references/deep/c.md", 2],
      ["references/a.md", 1],
    ]);
    const collapsed = flattenVisibleTree(tree, new Set(["references"]));
    expect(collapsed.map((row) => row.path)).toEqual(["SKILL.md", "references"]);
  });
});

describe("stripFrontmatter", () => {
  it("removes the leading frontmatter fence and blank lines", () => {
    expect(stripFrontmatter("---\nname: x\ndescription: y\n---\n\n# 标题\n正文")).toBe("# 标题\n正文");
  });

  it("returns the original text when there is no closed frontmatter", () => {
    expect(stripFrontmatter("# 普通正文\n---\n不是头部")).toBe("# 普通正文\n---\n不是头部");
    expect(stripFrontmatter("---\nname: x\n未闭合")).toBe("---\nname: x\n未闭合");
    expect(stripFrontmatter("\uFEFF---\nname: x\n---\n# 头")).toBe("# 头");
  });
});

describe("helpers", () => {
  it("formats sizes and detects markdown", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(3 * 1024 * 1024)).toBe("3.00 MB");
    expect(isMarkdownPath("SKILL.md")).toBe(true);
    expect(isMarkdownPath("docs/README.MARKDOWN")).toBe(true);
    expect(isMarkdownPath("scripts/check.py")).toBe(false);
  });

  it("validates skill names like the backend", () => {
    for (const name of ["a", "my-skill", "skill-2", "a".repeat(64)]) expect(isSkillNameValid(name), name).toBe(true);
    for (const name of ["My Skill", "UPPER", "-lead", "trail-", "a--b", "a_b", "", "a".repeat(65), "中文"]) {
      expect(isSkillNameValid(name), name).toBe(false);
    }
  });

  it("parses JSON error bodies that arrived as Blob", async () => {
    const error = {
      response: { status: 422, data: new Blob([JSON.stringify({ detail: { code: "SKILL_NAME_INVALID", message: "x" } })]) },
    };
    await normalizeBlobError(error);
    expect((error.response.data as unknown as { detail: { code: string } }).detail.code).toBe("SKILL_NAME_INVALID");
    const plain = { response: { data: { detail: "x" } } };
    expect(await normalizeBlobError(plain)).toBe(plain);
    expect(await normalizeBlobError(new Error("boom"))).toBeInstanceOf(Error);
  });
});
