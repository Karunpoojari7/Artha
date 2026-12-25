"use client";

import React from "react";

export function ArthaLogo({
  variant = "horizontal",
  size = "md",
  theme = "light",
}: {
  variant?: "mark" | "horizontal" | "stacked";
  size?: "sm" | "md" | "lg";
  theme?: "light" | "dark";
}) {
  const markSize = size === "sm" ? 32 : size === "lg" ? 60 : 40;
  const wordColor = theme === "dark" ? "#FFFFFF" : "#0B1B3B";
  const subColor = theme === "dark" ? "#DBEAFE" : "rgba(11, 27, 59, 0.8)";

  const Mark = (
    <svg
      width={markSize}
      height={markSize}
      viewBox="0 0 120 110"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-label="ARTHA Logo Symbol"
    >
      <defs>
        <linearGradient id="arthaV2Grad" x1="12" y1="98" x2="108" y2="12" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0A58CA" />
          <stop offset="60%" stopColor="#1D6FF2" />
          <stop offset="100%" stopColor="#2563EB" />
        </linearGradient>
        <linearGradient id="arthaV2Arc" x1="6" y1="102" x2="108" y2="24" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0A58CA" />
          <stop offset="100%" stopColor="#3B82F6" />
        </linearGradient>
      </defs>

      {/* Outer Geometric A Silhouette */}
      <path
        d="M52 10H68L102 96H79L71 76H40L31 96H16L52 10Z"
        fill="url(#arthaV2Grad)"
      />
      {/* Inner cut-out for A apex */}
      <polygon points="60,31 46,66 74,66" fill={theme === "dark" ? "#0B1B3B" : "#FFFFFF"} />

      {/* Ascending 3-node financial intelligence line inside A */}
      <polyline
        points="32,76 48,60 58,64 70,48 82,56"
        stroke={theme === "dark" ? "#EEF5FF" : "#0A58CA"}
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
      <circle cx="48" cy="60" r="4" fill="#FFFFFF" stroke="#0A58CA" strokeWidth="2.5" />
      <circle cx="58" cy="64" r="3.5" fill="#FFFFFF" stroke="#0A58CA" strokeWidth="2.5" />
      <circle cx="70" cy="48" r="4.5" fill="#EEF5FF" stroke="#0A58CA" strokeWidth="2.5" />

      {/* 3 ascending vertical bars */}
      <rect x="64" y="82" width="6" height="14" rx="1.5" fill="#FFFFFF" />
      <rect x="73" y="76" width="6" height="20" rx="1.5" fill="#FFFFFF" />
      <rect x="82" y="69" width="6" height="27" rx="1.5" fill="#EEF5FF" />

      {/* Sweeping diagonal arc */}
      <path
        d="M6 102 C36 74, 72 52, 92 26 C84 56, 46 82, 6 102 Z"
        fill="url(#arthaV2Arc)"
      />
    </svg>
  );

  if (variant === "mark") {
    return Mark;
  }

  if (variant === "stacked") {
    return (
      <div className="flex flex-col items-center text-center">
        {Mark}
        <span
          className="font-display mt-3 text-3xl font-extrabold tracking-wider"
          style={{ color: wordColor }}
        >
          ARTHA
        </span>
        <span
          className="mt-1 text-[11px] font-semibold tracking-[0.12em]"
          style={{ color: subColor }}
        >
          FINANCIAL CRIME INTELLIGENCE PLATFORM
        </span>
      </div>
    );
  }

  return (
    <div className="inline-flex items-center">
      <div className="inline-flex items-center gap-2.5">
        {Mark}
        <span
          className="font-display text-xl font-extrabold tracking-wider"
          style={{ color: wordColor }}
        >
          ARTHA
        </span>
      </div>
      <div
        className="mx-4 h-7 w-[1px]"
        style={{
          backgroundColor:
            theme === "dark" ? "rgba(219,234,254,0.35)" : "rgba(203,213,225,0.8)",
        }}
      />
      <span
        className="text-[11px] font-semibold uppercase leading-tight tracking-[0.12em]"
        style={{ color: subColor }}
      >
        FINANCIAL CRIME
        <br />
        INTELLIGENCE PLATFORM
      </span>
    </div>
  );
}
