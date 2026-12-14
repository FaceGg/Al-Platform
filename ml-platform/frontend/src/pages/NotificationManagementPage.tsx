/** 通知管理（2026-12-14 用户需求）：站内通知全量管理页——铃铛弹层底部入口。
 *
 *  筛选（全部/未读/已读/已删除，带计数）+ 关键字搜索 + 单条操作（标记已读/
 *  标记未读/删除/恢复）+ 批量操作（全部已读/全部删除/恢复全部）。
 *  「删除」沿用铃铛弹层的软删除语义（归档），归档行可随时恢复，不做物理删除。
 *  无侧栏独立页框（同审批中心形制）：AppLayout + V2PageFrame「首页门户/通知管理」。
 */
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { Button, Empty, Input, Popconfirm, Segmented, Space, Table, Tag, message } from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";
import AppLayout from "../components/AppLayout";
import V2PageFrame from "../components/V2PageFrame";
import { notificationsApi, type InAppNotification } from "../api/securityNotifications";
import { useI18n } from "../i18n";
import { parseBackendTime } from "../utils/time";

type FilterKey = "all" | "unread" | "read" | "archived";

function formattedTime(value: string | null): string {
  const parsed = parseBackendTime(value);
  return parsed ? parsed.toLocaleString() : "";
}

const severityColor: Record<InAppNotification["severity"], string> = {
  info: "blue",
  warning: "gold",
  critical: "red",
};

export default function NotificationManagementPage() {
  const { t, lang } = useI18n();
  const zh = lang === "zh";
  const copy = t.securityNotifications;
  const [items, setItems] = useState<InAppNotification[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterKey>("all");
  const [keyword, setKeyword] = useState("");
  const [workingId, setWorkingId] = useState<string | null>(null);
  const [batching, setBatching] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await notificationsApi.listInAppNotifications(true);
      setItems(result.items);
    } catch {
      setError(copy.loadFailed);
    } finally {
      setLoading(false);
    }
  }, [copy.loadFailed]);

  useEffect(() => { void load(); }, [load]);

  const counts = useMemo(() => ({
    all: items.length,
    unread: items.filter((item) => !item.archived_at && !item.read_at).length,
    read: items.filter((item) => !item.archived_at && item.read_at).length,
    archived: items.filter((item) => item.archived_at).length,
  }), [items]);

  const filtered = useMemo(() => {
    const text = keyword.trim().toLowerCase();
    return items.filter((item) => {
      if (filter === "unread" && (item.archived_at || item.read_at)) return false;
      if (filter === "read" && (item.archived_at || !item.read_at)) return false;
      if (filter === "archived" && !item.archived_at) return false;
      if (!text) return true;
      return (
        item.title.toLowerCase().includes(text)
        || item.body.toLowerCase().includes(text)
      );
    });
  }, [items, filter, keyword]);

  const rowBusy = loading || workingId !== null || batching;

  const mutateRow = async (
    notificationId: string,
    action: (id: string) => Promise<unknown>,
    apply: (current: InAppNotification[]) => InAppNotification[],
  ) => {
    if (rowBusy) return;
    setWorkingId(notificationId);
    try {
      await action(notificationId);
      setItems(apply);
    } catch {
      message.error(copy.configurationFailed);
    } finally {
      setWorkingId(null);
    }
  };

  const markRead = (id: string) => mutateRow(id, notificationsApi.markRead, (current) => current.map(
    (item) => item.id === id
      ? { ...item, read_at: new Date().toISOString() }
      : item,
  ));

  const markUnread = (id: string) => mutateRow(id, notificationsApi.markUnread, (current) => current.map(
    (item) => item.id === id ? { ...item, read_at: null } : item,
  ));

  const archiveRow = (id: string) => mutateRow(id, notificationsApi.archive, (current) => current.map(
    (item) => item.id === id
      ? { ...item, archived_at: new Date().toISOString() }
      : item,
  ));

  const restoreRow = (id: string) => mutateRow(id, notificationsApi.restore, (current) => current.map(
    (item) => item.id === id ? { ...item, archived_at: null } : item,
  ));

  const runBulk = async (action: () => Promise<{ updated: number }>, doneText: string | null, after: () => void) => {
    if (rowBusy) return;
    setBatching(true);
    try {
      const result = await action();
      after();
      if (doneText) message.success(doneText.replace("{count}", String(result.updated)));
    } catch {
      message.error(copy.configurationFailed);
    } finally {
      setBatching(false);
    }
  };

  const markAllRead = () => runBulk(
    notificationsApi.markAllRead,
    null,
    () => setItems((current) => {
      const now = new Date().toISOString();
      return current.map((item) => (
        !item.archived_at && !item.read_at ? { ...item, read_at: now } : item
      ));
    }),
  );

  const archiveAll = () => runBulk(
    notificationsApi.archiveAll,
    copy.archiveAllDone,
    () => setItems((current) => {
      const now = new Date().toISOString();
      return current.map((item) => (
        item.archived_at ? item : { ...item, archived_at: now }
      ));
    }),
  );

  const restoreAll = () => runBulk(
    notificationsApi.unarchiveAll,
    copy.restoreAllDone,
    () => setItems((current) => current.map((item) => (
      item.archived_at ? { ...item, archived_at: null } : item
    ))),
  );

  const filterOptions = [
    { value: "all" as FilterKey, label: `${copy.filterAll} (${counts.all})` },
    { value: "unread" as FilterKey, label: `${copy.filterUnread} (${counts.unread})` },
    { value: "read" as FilterKey, label: `${copy.filterRead} (${counts.read})` },
    { value: "archived" as FilterKey, label: `${copy.filterArchived} (${counts.archived})` },
  ];

  const columns = [
    {
      title: copy.status,
      dataIndex: "state",
      key: "state",
      width: 90,
      render: (_: unknown, item: InAppNotification) => {
        if (item.archived_at) return <Tag>{copy.archived}</Tag>;
        return item.read_at ? <Tag color="green">{copy.read}</Tag> : <Tag color="blue">{copy.unread}</Tag>;
      },
    },
    {
      title: copy.severityColumn,
      dataIndex: "severity",
      key: "severity",
      width: 90,
      render: (_: unknown, item: InAppNotification) => (
        <Tag color={severityColor[item.severity]}>{copy.severityLabels[item.severity]}</Tag>
      ),
    },
    {
      title: copy.titleColumn,
      dataIndex: "title",
      key: "title",
      width: 240,
      ellipsis: true,
    },
    {
      title: copy.bodyColumn,
      dataIndex: "body",
      key: "body",
      ellipsis: true,
    },
    {
      title: copy.timeColumn,
      dataIndex: "created_at",
      key: "created_at",
      width: 180,
      render: (value: string | null) => formattedTime(value),
    },
    {
      title: copy.actions,
      key: "actions",
      width: 230,
      render: (_: unknown, item: InAppNotification) => (
        <Space size={0}>
          {item.archived_at ? (
            <Button
              type="link"
              size="small"
              disabled={rowBusy}
              data-testid={`restore-${item.id}`}
              onClick={() => void restoreRow(item.id)}
            >
              {copy.restore}
            </Button>
          ) : (
            <>
              {item.read_at ? (
                <Button
                  type="link"
                  size="small"
                  disabled={rowBusy}
                  data-testid={`mark-unread-${item.id}`}
                  onClick={() => void markUnread(item.id)}
                >
                  {copy.markUnread}
                </Button>
              ) : (
                <Button
                  type="link"
                  size="small"
                  disabled={rowBusy}
                  data-testid={`mark-read-${item.id}`}
                  onClick={() => void markRead(item.id)}
                >
                  {copy.markRead}
                </Button>
              )}
              <Button
                type="link"
                size="small"
                danger
                disabled={rowBusy}
                data-testid={`archive-${item.id}`}
                onClick={() => void archiveRow(item.id)}
              >
                {copy.confirmDelete}
              </Button>
            </>
          )}
        </Space>
      ),
    },
  ];

  const noRows = items.length === 0;
  const noMatch = !noRows && filtered.length === 0;

  return (
    <AppLayout>
      <V2PageFrame
        section="portal"
        navKey="notification_management"
        testId="v2-notification-management"
        desc={copy.manageDesc}
        actions={
          <Space size={8} wrap>
            <Button
              icon={<ReloadOutlined />}
              disabled={rowBusy}
              data-testid="refresh-notifications"
              onClick={() => void load()}
            >
              {zh ? "刷新" : "Refresh"}
            </Button>
            <Button
              disabled={rowBusy || counts.unread === 0}
              data-testid="bulk-mark-all-read"
              onClick={() => void markAllRead()}
            >
              {copy.markAllRead}
            </Button>
            <Popconfirm
              title={copy.confirmArchiveAll}
              okText={copy.confirmDelete}
              cancelText={copy.cancel}
              okButtonProps={{ danger: true, "data-testid": "confirm-archive-all" }}
              onConfirm={() => void archiveAll()}
              disabled={rowBusy || counts.all === counts.archived}
            >
              <Button danger disabled={rowBusy || counts.all === counts.archived} data-testid="bulk-archive-all">
                {copy.archiveAll}
              </Button>
            </Popconfirm>
            <Button
              disabled={rowBusy || counts.archived === 0}
              data-testid="bulk-restore-all"
              onClick={() => void restoreAll()}
            >
              {copy.restoreAll}
            </Button>
          </Space>
        }
      >
        <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 12, flexWrap: "wrap" }}>
          <Segmented
            options={filterOptions}
            value={filter}
            data-testid="notification-filter"
            onChange={(value) => setFilter(value as FilterKey)}
          />
          <Input
            allowClear
            prefix={<SearchOutlined />}
            placeholder={copy.searchPlaceholder}
            aria-label={copy.searchPlaceholder}
            style={{ maxWidth: 260 }}
            value={keyword}
            data-testid="notification-search"
            onChange={(event) => setKeyword(event.target.value)}
          />
        </div>
        {error ? <div style={{ color: "#cf1322", marginBottom: 8 }}>{error}</div> : null}
        <Table
          rowKey="id"
          size="small"
          columns={columns}
          dataSource={filtered}
          loading={loading}
          data-testid="notification-table"
          locale={{
            emptyText: noMatch ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={copy.noMatch} /> : copy.empty,
          }}
          pagination={{
            pageSize: 10,
            showSizeChanger: true,
            pageSizeOptions: [10, 20, 50, 100],
            showTotal: (total) => (zh ? `共 ${total} 条` : `${total} items`),
            hideOnSinglePage: false,
          }}
        />
      </V2PageFrame>
    </AppLayout>
  );
}
