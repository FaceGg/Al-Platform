import type { MouseEventHandler, ReactNode } from "react";
import { Button, Tooltip } from "antd";

interface TableRowActionProps {
  label: string;
  icon: ReactNode;
  onClick?: MouseEventHandler<HTMLElement>;
  danger?: boolean;
  warning?: boolean;
  disabled?: boolean;
  loading?: boolean;
}

export default function TableRowAction({
  label,
  icon,
  onClick,
  danger = false,
  warning = false,
  disabled = false,
  loading = false,
}: TableRowActionProps) {
  const className = [
    "table-row-action",
    danger ? "table-row-action--danger" : "",
    warning ? "table-row-action--warning" : "",
  ].filter(Boolean).join(" ");

  return (
    // mouseEnterDelay：playwright 点击前的 hover 会立即弹气泡盖住按钮自身/
    // 相邻按钮，指针事件被吞致行内操作点击 120s 超时（CI run 49730619813
    // 实证；行内按钮增多后遮挡概率大增）。0.5s 延迟让自动化点击在气泡
    // 渲染前完成，真实用户无感。
    <Tooltip title={label} mouseEnterDelay={0.5}>
      <span className="table-row-action__tooltip-target">
        <Button
          type="text"
          size="small"
          className={className}
          danger={danger}
          icon={icon}
          aria-label={label}
          onClick={onClick}
          disabled={disabled}
          loading={loading}
        />
      </span>
    </Tooltip>
  );
}
