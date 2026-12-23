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
        <label htmlFor={id} className="block text-xs font-medium text-slate-700">
          {label}
        </label>
      ) : null}
      <input
        id={id}
        className={`block w-full rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-blue-700 focus:outline-none focus:ring-1 focus:ring-blue-700 ${className}`}
        {...props}
      />
      {helper ? <p className="text-[11px] text-slate-500">{helper}</p> : null}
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
        <label htmlFor={id} className="block text-xs font-medium text-slate-700">
          {label}
        </label>
      ) : null}
      <select
        id={id}
        className={`block w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-blue-700 focus:outline-none focus:ring-1 focus:ring-blue-700 ${className}`}
        {...props}
      >
        {children}
      </select>
    </div>
  );
}
