/** 通知管理（2026-12-14 用户需求，同日二次迭代）：站内通知全量管理页——铃铛弹层底部入口。
 *
 *  归属「门户首页」板块（用户裁定：通知是每用户个人数据，系统管理仅管理员
 *  可见不适合；AppLayout 门户侧栏仅在本页显示，门户首页本体保持全宽）。
 *  筛选「全部/已删除」两项（用户裁定：已读/未读不再做筛选维度，改为视觉
 *  区分——未读深色加粗+严重性色未读标签，已读浅色次级文本）。
 *  行首多选框（支持单选/多选/当前页全选，antd 分页下全选默认当前页）+ 选中
 *  批量操作条（标记已读/标记未读/删除/恢复/彻底删除，按选中行适用性启用）。
 *  「查看详细」右侧抽屉展示完整信息，X 或点击遮罩收起。
 *  「删除」为软删除（归档，可恢复）；「彻底删除」仅对已归档行，物理删除
 *  （后端 DELETE /api/notifications/{id}），二次确认不可恢复。
 */
import { ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { Button, Descriptions, Drawer, Empty, Input, Popconfirm, Segmented, Space, Table, Tag, Typography, message } from "antd";
import type { TableColumnsType } from "antd";
import { useCallback, useEffect, useMemo, useState } from "react";
import AppLayout from "../components/AppLayout";
import V2PageFrame from "../components/V2PageFrame";
import { notificationsApi, type InAppNotification } from "../api/securityNotifications";
import { useI18n } from "../i18n";
import { parseBackendTime } from "../utils/time";

type FilterKey = "all" | "archived";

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
  const [selectedKeys, setSelectedKeys] = useState<React.Key[]>([]);
  const [detailItem, setDetailItem] = useState<InAppNotification | null>(null);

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
    all: items.filter((item) => !item.archived_at).length,
    archived: items.filter((item) => item.archived_at).length,
  }), [items]);

  const filtered = useMemo(() => {
    const text = keyword.trim().toLowerCase();
    return items.filter((item) => {
      if (filter === "archived" && !item.archived_at) return false;
      if (filter === "all" && item.archived_at) return false;
      if (!text) return true;
      return (
        item.title.toLowerCase().includes(text)
        || item.body.toLowerCase().includes(text)
      );
    });
  }, [items, filter, keyword]);

  const rowBusy = loading || workingId !== null || batching;
  const selectedItems = useMemo(
    () => items.filter((item) => selectedKeys.includes(item.id)),
    [items, selectedKeys],
  );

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

  const purgeRow = async (id: string) => {
    if (rowBusy) return;
    setWorkingId(id);
    try {
      await notificationsApi.deletePermanently(id);
      setItems((current) => current.filter((item) => item.id !== id));
      setSelectedKeys((current) => current.filter((key) => key !== id));
      setDetailItem((current) => (current?.id === id ? null : current));
      message.success(copy.purgeDone.replace("{count}", "1"));
    } catch {
      message.error(copy.configurationFailed);
    } finally {
      setWorkingId(null);
    }
  };

  /** 批量操作：对选中行里「适用」的行逐条调单行端点（行数 ≤ 当前页全选，
      量级可控），失败任一条即报错但已成功的不回滚（幂等操作重试无副作用）。 */
  const runBatch = async (
    action: (id: string) => Promise<unknown>,
    applies: (item: InAppNotification) => boolean,
    apply: (current: InAppNotification[]) => InAppNotification[],
    doneText: string | null,
  ) => {
    if (batching || workingId !== null) return;
    const targets = selectedItems.filter(applies);
    if (targets.length === 0) return;
    setBatching(true);
    try {
      const results = await Promise.allSettled(targets.map((item) => action(item.id)));
      const failed = results.filter((r) => r.status === "rejected").length;
      setItems(apply);
      setSelectedKeys([]);
      if (doneText && failed === 0) {
        message.success(doneText.replace("{count}", String(targets.length)));
      } else if (failed > 0) {
        message.error(`${copy.configurationFailed} (${failed})`);
      }
    } finally {
      setBatching(false);
    }
  };

  const batchMarkRead = () => runBatch(
    notificationsApi.markRead,
    (item) => !item.archived_at && !item.read_at,
    (current) => {
      const now = new Date().toISOString();
      const ids = new Set(selectedItems.filter((i) => !i.archived_at && !i.read_at).map((i) => i.id));
      return current.map((item) => (ids.has(item.id) ? { ...item, read_at: now } : item));
    },
    null,
  );

  const batchMarkUnread = () => runBatch(
    notificationsApi.markUnread,
    (item) => !item.archived_at && !!item.read_at,
    (current) => {
      const ids = new Set(selectedItems.filter((i) => !i.archived_at && i.read_at).map((i) => i.id));
      return current.map((item) => (ids.has(item.id) ? { ...item, read_at: null } : item));
    },
    null,
  );

  const batchArchive = () => runBatch(
    notificationsApi.archive,
    (item) => !item.archived_at,
    (current) => {
      const now = new Date().toISOString();
      const ids = new Set(selectedItems.filter((i) => !i.archived_at).map((i) => i.id));
      return current.map((item) => (ids.has(item.id) ? { ...item, archived_at: now } : item));
    },
    copy.archiveAllDone,
  );

  const batchRestore = () => runBatch(
    notificationsApi.restore,
    (item) => !!item.archived_at,
    (current) => {
      const ids = new Set(selectedItems.filter((i) => i.archived_at).map((i) => i.id));
      return current.map((item) => (ids.has(item.id) ? { ...item, archived_at: null } : item));
    },
    copy.restoreAllDone,
  );

  const batchPurge = () => runBatch(
    notificationsApi.deletePermanently,
    (item) => !!item.archived_at,
    (current) => current.filter((item) => !selectedItems.some((s) => s.archived_at && s.id === item.id)),
    copy.purgeDone,
  );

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
    { value: "archived" as FilterKey, label: `${copy.filterArchived} (${counts.archived})` },
  ];

  const statusText = (item: InAppNotification) => {
    if (item.archived_at) return copy.archived;
    return item.read_at ? copy.read : copy.unread;
  };

  const columns: TableColumnsType<InAppNotification> = [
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
      width: 250,
      ellipsis: true,
      render: (_: unknown, item: InAppNotification) => {
        // 未读深色（加粗主色文本 + 严重性色「未读」标签），已读浅色（次级文本）
        const muted = !!item.read_at || !!item.archived_at;
        return (
          <Space size={6}>
            {!muted ? <Tag color={severityColor[item.severity]}>{copy.unread}</Tag> : null}
            <Typography.Text strong={!muted} type={muted ? "secondary" : undefined}>
              {item.title}
            </Typography.Text>
          </Space>
        );
      },
    },
    {
      title: copy.bodyColumn,
      dataIndex: "body",
      key: "body",
      ellipsis: true,
      render: (_: unknown, item: InAppNotification) => (
        <Typography.Text type={item.read_at || item.archived_at ? "secondary" : undefined}>
          {item.body}
        </Typography.Text>
      ),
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
      width: 300,
      render: (_: unknown, item: InAppNotification) => (
        <Space size={0}>
          <Button
            type="link"
            size="small"
            data-testid={`detail-${item.id}`}
            onClick={() => setDetailItem(item)}
          >
            {copy.viewDetail}
          </Button>
          {item.archived_at ? (
            <>
              <Button
                type="link"
                size="small"
                disabled={rowBusy}
                data-testid={`restore-${item.id}`}
                onClick={() => void restoreRow(item.id)}
              >
                {copy.restore}
              </Button>
              <Popconfirm
                title={copy.confirmPurge}
                okText={copy.confirmDelete}
                cancelText={copy.cancel}
                okButtonProps={{ danger: true, "data-testid": `confirm-purge-${item.id}` }}
                onConfirm={() => void purgeRow(item.id)}
                disabled={rowBusy}
              >
                <Button type="link" size="small" danger disabled={rowBusy} data-testid={`purge-${item.id}`}>
                  {copy.purge}
                </Button>
              </Popconfirm>
            </>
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
  const selected = selectedKeys.length;
  const canMarkRead = selectedItems.some((item) => !item.archived_at && !item.read_at);
  const canMarkUnread = selectedItems.some((item) => !item.archived_at && !!item.read_at);
  const canArchive = selectedItems.some((item) => !item.archived_at);
  const canRestore = selectedItems.some((item) => !!item.archived_at);
  const canPurge = selectedItems.some((item) => !!item.archived_at);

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
              disabled={rowBusy || counts.all === 0}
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
              disabled={rowBusy || counts.all === 0}
            >
              <Button danger disabled={rowBusy || counts.all === 0} data-testid="bulk-archive-all">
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
            onChange={(value) => { setFilter(value as FilterKey); setSelectedKeys([]); }}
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
        {selected > 0 ? (
          <div
            data-testid="batch-bar"
            style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", marginBottom: 12, padding: "6px 10px", background: "var(--ant-color-primary-bg, #e6f4ff)", borderRadius: 8 }}
          >
            <Typography.Text strong>{copy.selectedCount.replace("{count}", String(selected))}</Typography.Text>
            <Button size="small" disabled={rowBusy || !canMarkRead} data-testid="batch-mark-read" onClick={() => void batchMarkRead()}>
              {copy.markRead}
            </Button>
            <Button size="small" disabled={rowBusy || !canMarkUnread} data-testid="batch-mark-unread" onClick={() => void batchMarkUnread()}>
              {copy.markUnread}
            </Button>
            <Button size="small" disabled={rowBusy || !canArchive} data-testid="batch-archive" onClick={() => void batchArchive()}>
              {copy.confirmDelete}
            </Button>
            <Button size="small" disabled={rowBusy || !canRestore} data-testid="batch-restore" onClick={() => void batchRestore()}>
              {copy.restore}
            </Button>
            <Popconfirm
              title={copy.confirmPurge}
              okText={copy.confirmDelete}
              cancelText={copy.cancel}
              okButtonProps={{ danger: true, "data-testid": "confirm-batch-purge" }}
              onConfirm={() => void batchPurge()}
              disabled={rowBusy || !canPurge}
            >
              <Button size="small" danger disabled={rowBusy || !canPurge} data-testid="batch-purge">
                {copy.purge}
              </Button>
            </Popconfirm>
            <Button size="small" type="text" data-testid="batch-clear" onClick={() => setSelectedKeys([])}>
              {copy.batchClearSelection}
            </Button>
          </div>
        ) : null}
        <Table
          rowKey="id"
          size="small"
          columns={columns}
          dataSource={filtered}
          loading={loading}
          data-testid="notification-table"
          rowSelection={{ selectedRowKeys: selectedKeys, onChange: (keys) => setSelectedKeys(keys) }}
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
      <Drawer
        title={copy.detailTitle}
        placement="right"
        width={480}
        open={detailItem !== null}
        data-testid="notification-detail-drawer"
        onClose={() => setDetailItem(null)}
      >
        {detailItem ? (
          <>
            <Descriptions column={1} size="small" bordered>
              <Descriptions.Item label={copy.severityColumn}>
                <Tag color={severityColor[detailItem.severity]}>{copy.severityLabels[detailItem.severity]}</Tag>
              </Descriptions.Item>
              <Descriptions.Item label={copy.status}>{statusText(detailItem)}</Descriptions.Item>
              <Descriptions.Item label={copy.timeColumn}>{formattedTime(detailItem.created_at)}</Descriptions.Item>
              <Descriptions.Item label={copy.detailEventType}>{detailItem.event_type}</Descriptions.Item>
              <Descriptions.Item label={copy.detailProject}>{detailItem.project_id || "-"}</Descriptions.Item>
            </Descriptions>
            <Typography.Title level={5} style={{ marginTop: 16 }}>{detailItem.title}</Typography.Title>
            <Typography.Paragraph style={{ whiteSpace: "pre-wrap" }}>
              {detailItem.body}
            </Typography.Paragraph>
          </>
        ) : null}
      </Drawer>
    </AppLayout>
  );
}
