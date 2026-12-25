"use client";

import React from "react";

export function TextInput({
  label,
  id,
  helper,
  className = "",
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & {
  label?: string;
  helper?: string;
}) {
  return (
    <div className="space-y-1">
      {label ? (
        <label
          htmlFor={id}
          className="block text-xs font-medium text-[var(--artha-navy)]"
        >
          {label}
        </label>
      ) : null}
      <input
        id={id}
        className={`block w-full rounded-lg border border-[var(--artha-border)] bg-[var(--artha-surface)] px-3 py-2 text-sm text-[var(--artha-navy)] placeholder:text-[var(--artha-text-muted)] focus:border-[var(--artha-accent)] focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20 ${className}`}
        {...props}
      />
      {helper ? (
        <p className="text-[11px] text-[var(--artha-text-muted)]">{helper}</p>
      ) : null}
    </div>
  );
}

export function SelectInput({
  label,
  id,
  className = "",
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement> & {
  label?: string;
}) {
  return (
    <div className="space-y-1">
      {label ? (
        <label
          htmlFor={id}
          className="block text-xs font-medium text-[var(--artha-navy)]"
        >
          {label}
        </label>
      ) : null}
      <select
        id={id}
        className={`block w-full rounded-lg border border-[var(--artha-border)] bg-[var(--artha-surface)] px-2.5 py-2 text-sm text-[var(--artha-navy)] focus:border-[var(--artha-accent)] focus:outline-none focus:ring-2 focus:ring-[var(--artha-accent)]/20 ${className}`}
        {...props}
      >
        {children}
      </select>
    </div>
  );
}
