import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LangProvider } from "../i18n";
import NotificationManagementPage from "./NotificationManagementPage";

const apiMocks = vi.hoisted(() => ({
  listInAppNotifications: vi.fn(),
  markRead: vi.fn(),
  markUnread: vi.fn(),
  archive: vi.fn(),
  restore: vi.fn(),
  markAllRead: vi.fn(),
  archiveAll: vi.fn(),
  unarchiveAll: vi.fn(),
}));

vi.mock("../api/securityNotifications", () => ({ notificationsApi: apiMocks }));
vi.mock("../components/AppLayout", () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const items = [
  {
    id: "notice-1",
    severity: "info",
    title: "Unread info",
    body: "First body",
    created_at: "2026-12-10T10:00:00Z",
    read_at: null,
    archived_at: null,
  },
  {
    id: "notice-2",
    severity: "warning",
    title: "Read warning",
    body: "Second body",
    created_at: "2026-12-11T10:00:00Z",
    read_at: "2026-12-11T11:00:00Z",
    archived_at: null,
  },
  {
    id: "notice-3",
    severity: "critical",
    title: "Deleted critical",
    body: "Third body",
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
    apiMocks.markAllRead.mockReset().mockResolvedValue({ updated: 1 });
    apiMocks.archiveAll.mockReset().mockResolvedValue({ updated: 2 });
    apiMocks.unarchiveAll.mockReset().mockResolvedValue({ updated: 1 });
  });

  it("renders all notifications with status tags and filter counts", async () => {
    renderPage();

    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());
    expect(screen.getByText("Read warning")).toBeVisible();
    expect(screen.getByText("Deleted critical")).toBeVisible();
    // 三种状态标签齐备
    expect(screen.getByText("Unread")).toBeVisible();
    expect(screen.getByText("Read")).toBeVisible();
    expect(screen.getByText("Deleted")).toBeVisible();
    // 筛选计数
    expect(screen.getByText("All (3)")).toBeVisible();
    expect(screen.getByText("Unread (1)")).toBeVisible();
    expect(screen.getByText("Read (1)")).toBeVisible();
    expect(screen.getByText("Deleted (1)")).toBeVisible();
  });

  it("filters rows by status", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByText("Deleted (1)"));

    expect(screen.getByText("Deleted critical")).toBeVisible();
    expect(screen.queryByText("Unread info")).not.toBeInTheDocument();
    expect(screen.queryByText("Read warning")).not.toBeInTheDocument();
  });

  it("searches by keyword across title and body", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.change(screen.getByTestId("notification-search"), { target: { value: "Third" } });

    expect(screen.getByText("Deleted critical")).toBeVisible();
    expect(screen.queryByText("Unread info")).not.toBeInTheDocument();
    // 清空关键字恢复全量
    fireEvent.change(screen.getByTestId("notification-search"), { target: { value: "" } });
    expect(screen.getByText("Unread info")).toBeVisible();
  });

  it("marks one read notification unread", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Read warning")).toBeVisible());

    fireEvent.click(screen.getByTestId("mark-unread-notice-2"));

    await waitFor(() => expect(apiMocks.markUnread).toHaveBeenCalledWith("notice-2"));
    await waitFor(() => expect(screen.getAllByText("Unread")).toHaveLength(2));
    expect(screen.queryByText("Read")).not.toBeInTheDocument();
  });

  it("marks one unread notification read", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByTestId("mark-read-notice-1"));

    await waitFor(() => expect(apiMocks.markRead).toHaveBeenCalledWith("notice-1"));
    await waitFor(() => expect(screen.getAllByText("Read")).toHaveLength(2));
    expect(screen.queryByText("Unread")).not.toBeInTheDocument();
  });

  it("archives one notification (soft delete)", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByTestId("archive-notice-1"));

    await waitFor(() => expect(apiMocks.archive).toHaveBeenCalledWith("notice-1"));
    await waitFor(() => expect(screen.getAllByText("Deleted")).toHaveLength(2));
    expect(screen.queryByText("Unread")).not.toBeInTheDocument();
  });

  it("restores one archived notification", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Deleted critical")).toBeVisible());

    fireEvent.click(screen.getByTestId("restore-notice-3"));

    await waitFor(() => expect(apiMocks.restore).toHaveBeenCalledWith("notice-3"));
    // 已删除行恢复后回到未读状态
    await waitFor(() => expect(screen.getAllByText("Unread")).toHaveLength(2));
    expect(screen.queryByText("Deleted")).not.toBeInTheDocument();
  });

  it("archives all notifications after confirmation", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByTestId("bulk-archive-all"));
    fireEvent.click(await screen.findByTestId("confirm-archive-all"));

    await waitFor(() => expect(apiMocks.archiveAll).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.getAllByText("Deleted")).toHaveLength(3));
    expect(screen.queryByText("Unread")).not.toBeInTheDocument();
    expect(screen.queryByText("Read")).not.toBeInTheDocument();
  });

  it("restores all archived notifications", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Deleted critical")).toBeVisible());

    fireEvent.click(screen.getByTestId("bulk-restore-all"));

    await waitFor(() => expect(apiMocks.unarchiveAll).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByText("Deleted")).not.toBeInTheDocument());
  });

  it("marks all unread notifications read", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByText("Unread info")).toBeVisible());

    fireEvent.click(screen.getByTestId("bulk-mark-all-read"));

    await waitFor(() => expect(apiMocks.markAllRead).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(screen.queryByText("Unread")).not.toBeInTheDocument());
  });
});
