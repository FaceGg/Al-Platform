import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, Badge, Button, Divider, Empty, List, Popconfirm, Popover, Space, Spin, Tag, Tooltip, Typography } from "antd";
import { BellOutlined, CheckOutlined, DeleteOutlined, SettingOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { notificationsApi, NOTIFICATIONS_CHANGED_EVENT, type InAppNotification } from "../api/securityNotifications";
import { useI18n } from "../i18n";
import { parseBackendTime } from "../utils/time";

const severityColor: Record<InAppNotification["severity"], string> = {
  info: "blue",
  warning: "gold",
  critical: "red",
};

function formattedTime(value: string | null): string {
  const parsed = parseBackendTime(value);
  return parsed ? parsed.toLocaleString() : "";
}

export default function NotificationCenter() {
  const { t } = useI18n();
  const copy = t.securityNotifications;
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [items, setItems] = useState<InAppNotification[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [workingId, setWorkingId] = useState<string | null>(null);
  const unreadRequest = useRef(false);
  const listRequest = useRef(false);
  const mutationRequest = useRef(false);
  const openRef = useRef(false);
  const generation = useRef(0);
  openRef.current = open;

  // 本端变更成功 → 广播给通知管理页等其他视图（状态实时一致）
  const broadcastChange = () => window.dispatchEvent(
    new CustomEvent(NOTIFICATIONS_CHANGED_EVENT, { detail: { source: "bell" } }),
  );

  const refreshUnreadCount = useCallback(async () => {
    if (unreadRequest.current) return;
    unreadRequest.current = true;
    const request = generation.current;
    try {
      const count = await notificationsApi.getUnreadCount();
      if (request === generation.current) setUnreadCount(count);
    } catch {
      // A failed refresh must not report a false zero unread count.
    } finally {
      unreadRequest.current = false;
    }
  }, []);

  const loadNotifications = useCallback(async () => {
    if (listRequest.current || mutationRequest.current) return;
    const request = generation.current;
    listRequest.current = true;
    setLoading(true);
    setError(null);
    try {
      const result = await notificationsApi.listInAppNotifications();
      if (request === generation.current) setItems(result.items);
    } catch {
      if (request === generation.current) setError(copy.loadFailed);
    } finally {
      listRequest.current = false;
      if (request === generation.current) setLoading(false);
    }
  }, [copy.loadFailed]);

  useEffect(() => {
    void refreshUnreadCount();
    const refresh = () => {
      if (document.visibilityState === "hidden") return;
      void refreshUnreadCount();
      if (openRef.current) void loadNotifications();
    };
    // 通知管理页等任一端变更通知（已读/未读/删除/恢复）→ 即时对齐角标与列表
    // （跳过自己发出的广播，避免自发自收的重复请求）
    const onNotificationsChanged = (event: Event) => {
      if ((event as CustomEvent).detail?.source === "bell") return;
      void refreshUnreadCount();
      if (openRef.current) void loadNotifications();
    };
    const timer = window.setInterval(refresh, 30_000);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener(NOTIFICATIONS_CHANGED_EVENT, onNotificationsChanged);
    return () => {
      generation.current += 1;
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener(NOTIFICATIONS_CHANGED_EVENT, onNotificationsChanged);
    };
  }, [loadNotifications, refreshUnreadCount]);

  const onOpenChange = (nextOpen: boolean) => {
    setOpen(nextOpen);
    if (nextOpen) void loadNotifications();
  };

  const markRead = async (notificationId: string) => {
    if (listRequest.current || mutationRequest.current) return;
    mutationRequest.current = true;
    const request = generation.current;
    setWorkingId(notificationId);
    try {
      const result = await notificationsApi.markRead(notificationId);
      if (request !== generation.current) return;
      setItems((current) => current.map((item) => (
        item.id === notificationId ? { ...item, read_at: result.read_at } : item
      )));
      await refreshUnreadCount();
      broadcastChange();
    } catch {
      if (request === generation.current) setError(copy.loadFailed);
    } finally {
      mutationRequest.current = false;
      if (request === generation.current) setWorkingId(null);
    }
  };

  const archive = async (notificationId: string) => {
    if (listRequest.current || mutationRequest.current) return;
    mutationRequest.current = true;
    const request = generation.current;
    setWorkingId(notificationId);
    try {
      await notificationsApi.archive(notificationId);
      if (request !== generation.current) return;
      setItems((current) => current.filter((item) => item.id !== notificationId));
      await refreshUnreadCount();
      broadcastChange();
    } catch {
      if (request === generation.current) setError(copy.loadFailed);
    } finally {
      mutationRequest.current = false;
      if (request === generation.current) setWorkingId(null);
    }
  };

  const markAllRead = async () => {
    if (listRequest.current || mutationRequest.current) return;
    mutationRequest.current = true;
    const request = generation.current;
    try {
      await notificationsApi.markAllRead();
      if (request !== generation.current) return;
      const now = new Date().toISOString();
      setItems((current) => current.map((item) => (
        item.read_at ? item : { ...item, read_at: now }
      )));
      await refreshUnreadCount();
      broadcastChange();
    } catch {
      if (request === generation.current) setError(copy.loadFailed);
    } finally {
      mutationRequest.current = false;
    }
  };

  const archiveAll = async () => {
    if (listRequest.current || mutationRequest.current) return;
    mutationRequest.current = true;
    const request = generation.current;
    try {
      await notificationsApi.archiveAll();
      if (request !== generation.current) return;
      // 列表只含未归档行，全部归档后即清空（归档行可在通知管理页恢复）
      setItems([]);
      await refreshUnreadCount();
      broadcastChange();
    } catch {
      if (request === generation.current) setError(copy.loadFailed);
    } finally {
      mutationRequest.current = false;
    }
  };

  const triggerLabel = useMemo(
    () => copy.notificationAriaLabel.replace("{count}", String(unreadCount)),
    [copy.notificationAriaLabel, unreadCount],
  );

  const content = (
    <div style={{ width: 360, maxWidth: "calc(100vw - 32px)" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
        <Typography.Text strong>{copy.notifications}</Typography.Text>
        <Space size={4}>
          <Button
            size="small"
            type="link"
            disabled={unreadCount === 0 || loading || workingId !== null}
            onClick={() => void markAllRead()}
            data-testid="mark-all-read"
          >
            {copy.markAllRead}
          </Button>
          <Popconfirm
            title={copy.confirmArchiveAll}
            okText={copy.confirmDelete}
            cancelText={copy.cancel}
            okButtonProps={{ danger: true, "data-testid": "confirm-archive-all" }}
            onConfirm={() => void archiveAll()}
            disabled={items.length === 0 || loading || workingId !== null}
          >
            <Button
              size="small"
              type="link"
              danger
              disabled={items.length === 0 || loading || workingId !== null}
              data-testid="archive-all"
            >
              {copy.archiveAll}
            </Button>
          </Popconfirm>
        </Space>
      </div>
      {/* 通知多时一屏放不下：列表区限高滚动，不整屏展开 */}
      <div style={{ marginTop: 12, maxHeight: "55vh", overflowY: "auto" }}>
        {loading ? <div style={{ textAlign: "center", padding: 20 }}><Spin aria-label={copy.loading} /></div> : null}
        {error ? <Alert type="error" showIcon message={error} /> : null}
        {!loading && !error && items.length === 0 ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={copy.empty} /> : null}
        {items.length > 0 ? (
          <List
            size="small"
            dataSource={items}
            renderItem={(item) => (
              <List.Item
                actions={[
                  !item.read_at ? (
                    <Tooltip key="read" title={copy.markRead}>
                      <Button
                        aria-label={copy.markRead}
                        disabled={loading || workingId !== null}
                        type="text"
                        icon={<CheckOutlined />}
                        loading={workingId === item.id}
                        onClick={() => void markRead(item.id)}
                      />
                    </Tooltip>
                  ) : null,
                  <Tooltip key="archive" title={copy.archive}>
                    <Button
                      aria-label={copy.archive}
                      disabled={loading || workingId !== null}
                      type="text"
                      danger
                      icon={<DeleteOutlined />}
                      loading={workingId === item.id}
                      onClick={() => void archive(item.id)}
                    />
                  </Tooltip>,
                ].filter(Boolean)}
              >
                <List.Item.Meta
                  title={<span>{!item.read_at ? <Tag color={severityColor[item.severity]}>{copy.unread}</Tag> : null}{item.title}</span>}
                  description={<div><div>{item.body}</div><Typography.Text type="secondary">{formattedTime(item.created_at)}</Typography.Text></div>}
                />
              </List.Item>
            )}
          />
        ) : null}
      </div>
      {/* 底部固定入口：全部已读/全部删除只做批量快捷操作，全量管理
          （标记未读、恢复等）进「通知管理」页（2026-12-14 用户需求） */}
      <Divider style={{ margin: "4px 0 8px" }} />
      <div style={{ textAlign: "center" }}>
        <Button
          type="link"
          size="small"
          icon={<SettingOutlined />}
          data-testid="manage-notifications"
          onClick={() => {
            setOpen(false);
            navigate("/notifications");
          }}
        >
          {copy.manageNotifications}
        </Button>
      </div>
    </div>
  );

  return (
    <Popover content={content} trigger="click" open={open} onOpenChange={onOpenChange}>
      <span style={{ display: "inline-flex", width: 28, height: 28 }}>
        <Badge count={unreadCount} overflowCount={99} offset={[-1, 2]}>
          <Tooltip title={copy.notifications}>
            <Button
              aria-label={triggerLabel}
              type="text"
              icon={<BellOutlined />}
              style={{ color: "var(--text-secondary)", width: 28, height: 28, padding: 0 }}
            />
          </Tooltip>
        </Badge>
      </span>
    </Popover>
  );
}
