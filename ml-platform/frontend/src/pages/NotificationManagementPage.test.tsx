import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LangProvider } from "../i18n";
import NotificationManagementPage from "./NotificationManagementPage";

const apiMocks = vi.hoisted(() => ({
  listInAppNotifications: vi.fn(),
  markRead: vi.fn(),
  markUnread: vi.fn(),
  archive: vi.fn(),
  restore: vi.fn(),
  deletePermanently: vi.fn(),
  markAllRead: vi.fn(),
  archiveAll: vi.fn(),
  unarchiveAll: vi.fn(),
}));

vi.mock("../api/securityNotifications", () => ({
  notificationsApi: apiMocks,
  NOTIFICATIONS_CHANGED_EVENT: "app:notifications-changed",
}));
vi.mock("../components/AppLayout", () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const items = [
  {
    id: "notice-1",
    severity: "info",
    title: "Unread info",
    body: "First body",
    event_type: "notification.api.unread.own",
    created_at: "2026-12-10T10:00:00Z",
    read_at: null,
    archived_at: null,
  },
  {
    id: "notice-2",
    severity: "warning",
    title: "Read warning",
    body: "Second body",
    event_type: "notification.api.read.other",
    created_at: "2026-12-11T10:00:00Z",
    read_at: "2026-12-11T11:00:00Z",
    archived_at: null,
  },
  {
    id: "notice-3",
    severity: "critical",
    title: "Deleted critical",
    body: "Third body",
    event_type: "notification.api.purge.archived",
    created_at: "2026-12-12T10:00:00Z",
    read_at: null,
    archived_at: "2026-12-12T12:00:00Z",
  },
];

function renderPage() {
  return render(
    <LangProvider>
      <MemoryRouter>
        <NotificationManagementPage />
      </MemoryRouter>
    </LangProvider>,
  );
}

function rowOf(title: string): HTMLElement {
  const cell = screen.getByText(title);
  return cell.closest("tr") as HTMLElement;
}

describe("NotificationManagementPage", () => {
  beforeEach(() => {
    localStorage.setItem("lang", "en");
    apiMocks.listInAppNotifications.mockReset().mockResolvedValue({
      items,
      total: items.length,
    });
    apiMocks.markRead.mockReset().mockResolvedValue({ id: "notice-1", read_at: "2026-12-13T10:00:00Z" });
    apiMocks.markUnread.mockReset().mockResolvedValue({ id: "notice-2", read_at: null });
    apiMocks.archive.mockReset().mockResolvedValue({ id: "notice-1", archived_at: "2026-12-13T10:00:00Z" });
    apiMocks.restore.mockReset().mockResolvedValue({ id: "notice-3", archived_at: null });
    apiMocks.deletePermanently.mockReset().mockResolvedValue(undefined);
    apiMocks.markAllRead.mockReset().mockResolvedValue({ updated: 1 });
    apiMocks.archiveAll.mockReset().mockResolvedValue({ updated: 2 });
    apiMocks.unarchiveAll.mockReset().mockResolvedValue({ updated: 1 });
  });

  it("renders two filters with counts and unread/read visual distinction", async () => {
    renderPage();

    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());
    expect(screen.getByText("Read warning")).toBeVisible();
    // 全部 = 未读+已读（不含已删除），已删除单列
    expect(screen.getByText("All (2)")).toBeVisible();
    expect(screen.getByText("Deleted (1)")).toBeVisible();
    expect(screen.queryByText("Deleted critical")).not.toBeInTheDocument();
    // 未读行带深色「Unread」标签；已读行无标签（浅色文本区分）
    expect(within(rowOf("Unread info")).getByText("Unread")).toBeVisible();
    expect(within(rowOf("Read warning")).queryByText("Unread")).toBeNull();

    fireEvent.click(screen.getByText("Deleted (1)"));
    expect(screen.getByText("Deleted critical")).toBeVisible();
    expect(screen.queryByText("Unread info")).not.toBeInTheDocument();
  });

  it("filters rows between all and archived", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByText("Deleted (1)"));
    expect(screen.getByText("Deleted critical")).toBeVisible();
    expect(screen.queryByText("Unread info")).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("All (2)"));
    expect(screen.getByText("Unread info")).toBeVisible();
    expect(screen.queryByText("Deleted critical")).not.toBeInTheDocument();
  });

  it("searches by keyword across title and body", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByText("Deleted (1)"));
    fireEvent.change(screen.getByTestId("notification-search"), { target: { value: "Third" } });

    expect(screen.getByText("Deleted critical")).toBeVisible();
    expect(screen.queryByText("Unread info")).not.toBeInTheDocument();
    fireEvent.change(screen.getByTestId("notification-search"), { target: { value: "" } });
    expect(screen.getByText("Deleted critical")).toBeVisible();
  });

  it("marks one read notification unread", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Read warning")).toBeVisible());

    fireEvent.click(screen.getByTestId("mark-unread-notice-2"));

    await waitFor(() => expect(apiMocks.markUnread).toHaveBeenCalledWith("notice-2"));
    // 已读→未读：未读标签出现在两行
    await waitFor(() => expect(screen.getAllByText("Unread")).toHaveLength(2));
  });

  it("marks one unread notification read", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByTestId("mark-read-notice-1"));

    await waitFor(() => expect(apiMocks.markRead).toHaveBeenCalledWith("notice-1"));
    await waitFor(() => expect(screen.queryByText("Unread")).not.toBeInTheDocument());
  });

  it("archives one notification (soft delete) and counts it as deleted", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByTestId("archive-notice-1"));

    await waitFor(() => expect(apiMocks.archive).toHaveBeenCalledWith("notice-1"));
    await waitFor(() => expect(screen.getByText("Deleted (2)")).toBeVisible());
    await waitFor(() => expect(screen.queryByText("Unread")).not.toBeInTheDocument());
  });

  it("restores one archived notification", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByText("Deleted (1)"));
    fireEvent.click(screen.getByTestId("restore-notice-3"));

    await waitFor(() => expect(apiMocks.restore).toHaveBeenCalledWith("notice-3"));
    await waitFor(() => expect(screen.getByText("Deleted (0)")).toBeVisible());
    // 切回「全部」确认恢复后回到未读态
    fireEvent.click(screen.getByText("All (3)"));
    expect(within(rowOf("Deleted critical")).getByText("Unread")).toBeVisible();
  });

  it("purges one archived notification permanently", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByText("Deleted (1)"));
    fireEvent.click(screen.getByTestId("purge-notice-3"));
    fireEvent.click(await screen.findByTestId("confirm-purge-notice-3"));

    await waitFor(() => expect(apiMocks.deletePermanently).toHaveBeenCalledWith("notice-3"));
    await waitFor(() => expect(screen.queryByText("Deleted critical")).not.toBeInTheDocument());
    expect(screen.getByText("Deleted (0)")).toBeVisible();
  });

  it("opens a right-side detail drawer, marks unread as read, closes via X", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    // 未读行：查看即已读
    fireEvent.click(screen.getByTestId("detail-notice-1"));
    const drawer = await screen.findByTestId("notification-detail-drawer");
    expect(drawer).toBeVisible();
    expect(within(drawer).getByText("Notification detail")).toBeVisible();
    expect(within(drawer).getByText("First body")).toBeVisible();
    expect(within(drawer).getByText("notification.api.unread.own")).toBeVisible();
    await waitFor(() => expect(apiMocks.markRead).toHaveBeenCalledWith("notice-1"));
    // 抽屉状态实时转已读
    await waitFor(() => expect(within(drawer).getAllByText("Read").length).toBeGreaterThan(0));

    fireEvent.click(within(drawer).getByRole("button", { name: /close/i }));
    await waitFor(() => expect(screen.queryByTestId("notification-detail-drawer")).not.toBeVisible());

    // 已读行：查看不重复标已读
    fireEvent.click(screen.getByTestId("detail-notice-2"));
    await waitFor(() => expect(screen.getAllByTestId(/^detail-/).length).toBeGreaterThan(0));
    expect(apiMocks.markRead).not.toHaveBeenCalledWith("notice-2");
    fireEvent.click(within(screen.getByTestId("notification-detail-drawer")).getByRole("button", { name: /close/i }));
  });

  it("reloads rows when the bell broadcasts a change event", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());
    expect(apiMocks.listInAppNotifications).toHaveBeenCalledTimes(1);

    await act(async () => {
      window.dispatchEvent(new CustomEvent("app:notifications-changed"));
    });
    await waitFor(() => expect(apiMocks.listInAppNotifications).toHaveBeenCalledTimes(2));
  });

  it("honors the page-size changer (controlled pagination)", async () => {
    // 12 条数据：默认 10/页 只显示第一页，切 20/页 后一页显示完
    const many = Array.from({ length: 12 }, (_, index) => ({
      id: `notice-${index + 1}`,
      severity: "info",
      title: `Bulk notice ${index + 1}`,
      body: `Bulk body ${index + 1}`,
      event_type: "notification.api.bulk",
      created_at: "2026-12-10T10:00:00Z",
      read_at: null,
      archived_at: null,
    }));
    apiMocks.listInAppNotifications.mockReset().mockResolvedValue({
      items: many,
      total: many.length,
    });
    renderPage();
    await waitFor(() => expect(screen.getByText("Bulk notice 1")).toBeVisible());
    expect(screen.queryByText("Bulk notice 11")).not.toBeInTheDocument();

    // 打开每页条数选择器并切到 20/page
    const changer = screen.getAllByRole("combobox").at(-1)!;
    fireEvent.mouseDown(changer);
    const option = await screen.findByText("20 / page");
    fireEvent.click(option);

    // 受控分页生效：12 行全部渲染（不再被 props 里的旧 pageSize 压回）
    await waitFor(() => expect(screen.getByText("Bulk notice 11")).toBeVisible());
    expect(screen.getAllByText(/Bulk notice \d+/).length).toBe(12);
  });

  it("broadcasts a change event after row mutations", async () => {
    const dispatchSpy = vi.spyOn(window, "dispatchEvent");
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByTestId("mark-read-notice-1"));
    await waitFor(() => expect(apiMocks.markRead).toHaveBeenCalledWith("notice-1"));
    await waitFor(() => expect(dispatchSpy).toHaveBeenCalledWith(
      expect.objectContaining({ type: "app:notifications-changed" }),
    ));
    dispatchSpy.mockRestore();
  });

  it("supports multi-select with a batch bar and batch mark read", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(within(rowOf("Unread info")).getByRole("checkbox"));
    fireEvent.click(within(rowOf("Read warning")).getByRole("checkbox"));

    expect(screen.getByTestId("batch-bar")).toBeVisible();
    expect(screen.getByText("2 selected")).toBeVisible();

    // 批量标记已读只作用于选中里的未读行（notice-2 已读，不再是目标）
    fireEvent.click(screen.getByTestId("batch-mark-read"));
    await waitFor(() => expect(apiMocks.markRead).toHaveBeenCalledWith("notice-1"));
    expect(apiMocks.markRead).not.toHaveBeenCalledWith("notice-2");
    await waitFor(() => expect(screen.queryByTestId("batch-bar")).not.toBeInTheDocument());
  });

  it("batch archives selected rows after selection", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(within(rowOf("Unread info")).getByRole("checkbox"));
    fireEvent.click(within(rowOf("Read warning")).getByRole("checkbox"));
    fireEvent.click(screen.getByTestId("batch-archive"));

    await waitFor(() => {
      expect(apiMocks.archive).toHaveBeenCalledWith("notice-1");
      expect(apiMocks.archive).toHaveBeenCalledWith("notice-2");
    });
    await waitFor(() => expect(screen.getByText("Deleted (3)")).toBeVisible());
  });

  it("batch purges selected archived rows with confirmation", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByText("Deleted (1)"));
    fireEvent.click(within(rowOf("Deleted critical")).getByRole("checkbox"));
    fireEvent.click(screen.getByTestId("batch-purge"));
    fireEvent.click(await screen.findByTestId("confirm-batch-purge"));

    await waitFor(() => expect(apiMocks.deletePermanently).toHaveBeenCalledWith("notice-3"));
    await waitFor(() => expect(screen.queryByText("Deleted critical")).not.toBeInTheDocument());
  });
});
