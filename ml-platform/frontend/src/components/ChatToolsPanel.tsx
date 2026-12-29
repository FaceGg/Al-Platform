import { useEffect, useState } from "react";
import { Divider, Modal, Select, Switch } from "antd";
import apiClient from "../api/client";
import { useI18n } from "../i18n";

interface WhitelistItem {
  tool: string;
  label: string;
  kind: "read" | "write" | "insight";
  enabled: boolean;
}

/** 角色集与后端 PLATFORM_TOOL_ROLES 同源（admin/engineer/operator/viewer/quality）。 */
const TOOL_ROLES: Array<{ role: string; zh: string; en: string }> = [
  { role: "admin", zh: "管理员", en: "Admin" },
  { role: "engineer", zh: "工程师", en: "Engineer" },
  { role: "operator", zh: "操作员", en: "Operator" },
  { role: "quality", zh: "质量工程师", en: "Quality" },
  { role: "viewer", zh: "查看者", en: "Viewer" },
];

/**
 * 白名单工具管理弹窗（AI对话「+」菜单入口）：全局启停 + 按角色附加禁用。
 * 停用对所有匹配用户生效（执行层同源拒绝）；仅管理员可保存。工具的
 * 对话内调用走自然语言编排（/chat tool_call），不再手填参数。
 * 角色附加禁用是单向收紧：只能比全局更严，不能放开全局已停用工具。
 */
export default function ChatToolsModal({
  open, onClose,
}: { open: boolean; onClose: () => void }) {
  const { lang } = useI18n();
  const zh = lang === "zh";
  const [tools, setTools] = useState<WhitelistItem[]>([]);
  const [roleDisabled, setRoleDisabled] = useState<Record<string, string[]>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [forbidden, setForbidden] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    setForbidden(false);
    apiClient.get("/chat-tools/config")
      .then((r) => {
        setTools(r.data?.tools ?? []);
        const raw = r.data?.role_disabled;
        setRoleDisabled(raw && typeof raw === "object" ? raw : {});
      })
      .catch((e) => {
        setForbidden(e?.response?.status === 403);
        setTools([]);
        setRoleDisabled({});
      })
      .finally(() => setLoading(false));
  }, [open]);

  const save = async () => {
    setSaving(true);
    try {
      const disabled = tools.filter((t) => !t.enabled).map((t) => t.tool);
      // 空列表不落库：角色无附加禁用即视为未收紧
      const cleanRoleDisabled: Record<string, string[]> = {};
      for (const [role, list] of Object.entries(roleDisabled)) {
        if (Array.isArray(list) && list.length > 0) cleanRoleDisabled[role] = list;
      }
      await apiClient.put("/chat-tools/config", { disabled, role_disabled: cleanRoleDisabled });
      onClose();
    } finally {
      setSaving(false);
    }
  };

  const kindLabel = (kind: WhitelistItem["kind"]) =>
    kind === "write" ? (zh ? "写" : "write") : kind === "insight" ? (zh ? "洞察" : "insight") : zh ? "读" : "read";

  return (
    <Modal
      title={zh ? "白名单工具配置（对全部用户生效）" : "Whitelist tools (global)"}
      open={open}
      onCancel={onClose}
      onOk={save}
      confirmLoading={saving}
      okText={zh ? "保存" : "Save"}
      cancelText={zh ? "取消" : "Cancel"}
      width={560}
    >
      <div style={{ fontSize: 12, color: "var(--v2-dim, #999)", marginBottom: 10 }}>
        {zh
          ? "停用的工具对所有用户隐藏且拒绝执行；写操作在对话中仍保留二次确认。工具可直接在对话里用自然语言调用（缺参数时助手会追问）。"
          : "Disabled tools are hidden and rejected for all users; writes keep their confirmation step. Tools can be invoked from the chat in natural language."}
      </div>
      {loading ? (
        <div style={{ fontSize: 12, color: "var(--v2-dim, #999)", padding: "12px 0" }}>
          {zh ? "加载中…" : "Loading…"}
        </div>
      ) : forbidden ? (
        <div style={{ fontSize: 12, color: "var(--v2-dim, #999)", padding: "12px 0" }}>
          {zh ? "仅管理员可配置白名单工具。" : "Admin only."}
        </div>
      ) : (
        <>
          {tools.map((tool) => (
            <div key={tool.tool} style={{ display: "flex", alignItems: "center", gap: 10, padding: "6px 0" }}>
              <Switch
                size="small"
                checked={tool.enabled}
                onChange={(checked) => setTools((prev) => prev.map((t) => (t.tool === tool.tool ? { ...t, enabled: checked } : t)))}
              />
              <span style={{ fontSize: 13, flex: 1 }}>{tool.label}</span>
              <span style={{ fontSize: 11, color: "var(--v2-dim, #999)" }}>[{kindLabel(tool.kind)}] {tool.tool}</span>
            </div>
          ))}
          <Divider style={{ margin: "14px 0 10px" }} />
          <div style={{ fontSize: 12, color: "var(--v2-dim, #999)", marginBottom: 8 }}>
            {zh
              ? "按角色附加禁用（在全局开关之上收紧，只能更严不能放开）：选择该角色额外不可用的工具，留空表示与全局一致。"
              : "Role restrictions (additive on top of the global switches — stricter only): pick tools each role additionally cannot use; empty means same as global."}
          </div>
          {TOOL_ROLES.map(({ role, zh: roleZh, en: roleEn }) => (
            <div key={role} style={{ display: "flex", alignItems: "center", gap: 10, padding: "4px 0" }}>
              <span style={{ fontSize: 12.5, width: 76, flex: "0 0 auto", color: "var(--v2-sub, #666)" }}>
                {zh ? roleZh : roleEn}
              </span>
              <Select
                mode="multiple"
                allowClear
                size="small"
                style={{ flex: 1, minWidth: 0 }}
                placeholder={zh ? "无附加禁用" : "No extra restrictions"}
                value={roleDisabled[role] ?? []}
                onChange={(value: string[]) => setRoleDisabled((prev) => ({ ...prev, [role]: value }))}
                options={tools.map((t) => ({ value: t.tool, label: t.label }))}
                maxTagCount="responsive"
              />
            </div>
          ))}
        </>
      )}
    </Modal>
  );
}
