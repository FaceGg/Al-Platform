import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { App as AntApp } from "antd";
import { beforeEach, describe, expect, it, vi } from "vitest";

import KnowledgeBasePage from "./KnowledgeBasePage";

const { get, post, navigate } = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  navigate: vi.fn(),
}));

vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));
vi.mock("../api/client", () => ({ default: { get, post, delete: vi.fn() } }));
vi.mock("react-router-dom", () => ({ useNavigate: () => navigate }));
vi.mock("../i18n", () => ({
  useI18n: () => ({
    lang: "en",
    t: {
      common: { confirm: "Confirm", edit: "Edit", delete: "Delete", cancel: "Cancel", error: "Error", success: "Success", loading: "Loading" },
      knowledge: {
        title: "Knowledge Base", create: "New Knowledge Base", name: "Name", desc: "Description",
        delete_kb: "Delete", delete_kb_desc: "Delete this knowledge base", doc_count: "Documents",
        publish_api: "Publish as API", unpublish_api: "Take API offline",
        api_published: "Published to API Marketplace",
        publish_api_ok: "Published: issue access tokens in Algorithm Platform / API Marketplace",
        unpublish_api_ok: "Taken offline; external callers will receive 409",
      },
    },
  }),
}));

const kbOne = { id: "kb-1", name: "Welding knowledge", description: "Spot welding", document_count: 2 };

describe("KnowledgeBasePage", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
    navigate.mockReset();
    // load() 并发两请求：知识库清单 + 市场条目（对话 API 发布状态映射）
    get.mockImplementation((url: string) => {
      if (url === "/platform/apis") {
        return Promise.resolve({ data: { items: [
          { id: "api-1", source_kind: "chat", source_id: "kb-1", status: "published" },
          { id: "api-2", source_kind: "model", source_id: "dep-1", status: "published" },
        ] } });
      }
      return Promise.resolve({ data: [kbOne] });
    });
  });

  it("shows returned document counts and uses an edit action", async () => {
    render(<AntApp><KnowledgeBasePage /></AntApp>);

    expect(await screen.findByText("Documents: 2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
  });

  it("opens a newly created knowledge base for editing", async () => {
    post.mockResolvedValue({ data: { id: "kb-new" } });
    render(<AntApp><KnowledgeBasePage /></AntApp>);

    const createLabel = await screen.findByText("New Knowledge Base");
    fireEvent.click(createLabel.closest("button")!);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New base" } });
    fireEvent.click(screen.getByRole("button", { name: "OK" }));

    await waitFor(() => {
      expect(post).toHaveBeenCalledWith("/knowledge/bases", { name: "New base" });
      expect(navigate).toHaveBeenCalledWith("/knowledge/kb-new");
    });
  });

  it("publishes an unpublished knowledge base as a chat API", async () => {
    // 2026-12-23：知识库页发布入口——未发布的 kb 显示「Publish as API」
    get.mockImplementation((url: string) => {
      if (url === "/platform/apis") return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: [kbOne] });
    });
    post.mockResolvedValue({ data: { id: "api-new" } });
    render(<AntApp><KnowledgeBasePage /></AntApp>);

    fireEvent.click(await screen.findByRole("button", { name: /Publish as API/i }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith("/platform/apis/publish/chat/kb-1");
    });
    expect(await screen.findByText(/Published: issue access tokens/i)).toBeInTheDocument();
  });

  it("takes a published chat API offline from the knowledge base card", async () => {
    post.mockResolvedValue({ data: {} });
    render(<AntApp><KnowledgeBasePage /></AntApp>);

    // kb-1 在市场映射里已 published → 显示「Take API offline」+ 发布标签
    expect(await screen.findByText("Published to API Marketplace")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Take API offline/i }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith("/platform/apis/publish/chat/kb-1/offline");
    });
  });
});
