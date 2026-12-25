"use client";

import React from "react";
import { Loader2 } from "lucide-react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md" | "lg";

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--artha-accent)] text-white hover:bg-[var(--artha-accent-hover)] border border-transparent shadow-xs",
  secondary:
    "bg-[var(--artha-surface)] text-[var(--artha-navy)] hover:bg-[var(--artha-bg-supporting)] border border-[var(--artha-border)] shadow-xs",
  ghost:
    "bg-transparent text-[var(--artha-slate-blue)] hover:bg-[var(--artha-surface-slate)]/60 hover:text-[var(--artha-navy)] border border-transparent",
  danger:
    "bg-[var(--artha-critical)] text-white hover:bg-[#c23b44] border border-transparent shadow-xs",
};

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "px-2.5 py-1.5 text-xs",
  md: "px-3.5 py-2 text-sm",
  lg: "px-4 py-2.5 text-sm",
};

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  className = "",
  children,
  type = "button",
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
}) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/30 disabled:cursor-not-allowed disabled:opacity-55 ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...props}
    >
      {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
      {children}
    </button>
  );
}
