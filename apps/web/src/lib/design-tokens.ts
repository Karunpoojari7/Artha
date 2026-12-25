/**
 * ARTHA Design System v2.0 — Light Intelligence Blue
 * 60 / 30 / 10 Visual Balance:
 * 60% Primary: Ice Blue (#EAF3FF) & Supporting (#F4F8FF)
 * 30% Secondary: Clean White (#FFFFFF) & Supporting Slate (#DCE9F8)
 * 10% Accent: Electric Royal Blue (#0757D5) & Interactive (#1265E8)
 */
export const ARTHA_DESIGN_TOKENS = {
  version: "2.0",
  primary: "#EAF3FF",
  primarySupporting: "#F4F8FF",
  secondary: "#FFFFFF",
  secondarySlate: "#DCE9F8",
  accent: "#0757D5",
  accentHover: "#1265E8",
  navy: "#102B50",
  slateBlue: "#4773A8",
  muted: "#64748B",
  border: "#D5E3F4",
  background: "#EAF3FF",
  surface: "#FFFFFF",
  card: "#FFFFFF",
  text: "#102B50",
  success: "#16A085",
  warning: "#E6A23C",
  critical: "#DC4C55",
  info: "#3985D9",
} as const;

export type ArthaDesignTokens = typeof ARTHA_DESIGN_TOKENS;
