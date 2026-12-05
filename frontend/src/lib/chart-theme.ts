import type { CSSProperties } from "react";

export const RECHARTS_GRID_STROKE = "var(--border)";
export const RECHARTS_AXIS_STROKE = "var(--muted-foreground)";

export const RECHARTS_TICK_STYLE = {
  fill: "var(--muted-foreground)",
  fontSize: 11,
};

export const RECHARTS_TOOLTIP_STYLE: CSSProperties = {
  backgroundColor: "var(--popover)",
  borderColor: "var(--border)",
  color: "var(--popover-foreground)",
  borderRadius: "0.75rem",
  fontSize: "12px",
  boxShadow: "0 14px 36px -10px rgba(0, 0, 0, 0.45)",
};
