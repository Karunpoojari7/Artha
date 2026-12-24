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
  const markSize = size === "sm" ? 32 : size === "lg" ? 64 : 44;
  const wordColor = theme === "dark" ? "#FFFFFF" : "#0B3D91";
  const subColor = theme === "dark" ? "#CFE9FF" : "#102344";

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
        <linearGradient id="arthaObGrad" x1="10" y1="95" x2="110" y2="15" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0B3D91" />
          <stop offset="60%" stopColor="#3BA7F2" />
          <stop offset="100%" stopColor="#7FE7D6" />
        </linearGradient>
        <linearGradient id="arthaArcGrad" x1="5" y1="102" x2="108" y2="26" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#3BA7F2" />
          <stop offset="100%" stopColor="#7FE7D6" />
        </linearGradient>
      </defs>

      {/* Outer A Silhouette */}
      <path
        d="M52 10H68L102 96H79L71 76H40L31 96H16L52 10Z"
        fill="url(#arthaObGrad)"
      />
      {/* Inner cut-out for A apex + chart window */}
      <polygon points="60,31 46,66 74,66" fill={theme === "dark" ? "#0B3D91" : "#FFFFFF"} />

      {/* Ascending 3-node financial line chart inside A */}
      <polyline
        points="32,76 48,60 58,64 70,48 82,56"
        stroke={theme === "dark" ? "#7FE7D6" : "#0B3D91"}
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
        fill="none"
      />
      <circle cx="48" cy="60" r="4" fill="#FFFFFF" stroke="#0B3D91" strokeWidth="2.5" />
      <circle cx="58" cy="64" r="3.5" fill="#FFFFFF" stroke="#0B3D91" strokeWidth="2.5" />
      <circle cx="70" cy="48" r="4.5" fill="#7FE7D6" stroke="#0B3D91" strokeWidth="2.5" />

      {/* 3 ascending vertical bars at bottom-right */}
      <rect x="64" y="82" width="6" height="14" rx="1.5" fill="#FFFFFF" />
      <rect x="73" y="76" width="6" height="20" rx="1.5" fill="#FFFFFF" />
      <rect x="82" y="69" width="6" height="27" rx="1.5" fill="#7FE7D6" />

      {/* Sweeping diagonal Ocean Breeze arc */}
      <path
        d="M6 102 C36 74, 72 52, 92 26 C84 56, 46 82, 6 102 Z"
        fill="url(#arthaArcGrad)"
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
          className="font-display mt-3 text-3xl font-extrabold tracking-widest"
          style={{ color: wordColor }}
        >
          ARTHA
        </span>
        <span
          className="mt-1 text-[11px] font-semibold tracking-[0.22em]"
          style={{ color: subColor }}
        >
          FINANCIAL CRIME INTELLIGENCE PLATFORM
        </span>
      </div>
    );
  }

  return (
    <div className="inline-flex items-center gap-3">
      {Mark}
      <div className="h-9 w-px bg-[#D9E8F5]" />
      <div className="leading-none">
        <span
          className="font-display block text-xl font-extrabold tracking-[0.14em]"
          style={{ color: wordColor }}
        >
          ARTHA
        </span>
        <span
          className="mt-1 block text-[9px] font-semibold tracking-[0.16em]"
          style={{ color: subColor }}
        >
          FINANCIAL CRIME INTELLIGENCE PLATFORM
        </span>
      </div>
    </div>
  );
}
