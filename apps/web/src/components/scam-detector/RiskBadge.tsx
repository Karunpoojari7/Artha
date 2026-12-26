"use client";

import React from "react";
import { Badge, type BadgeTone } from "@/components/ui/Badge";

export function riskTone(level: string): BadgeTone {
  switch (level.toLowerCase()) {
    case "critical":
    case "high":
      return "critical";
    case "medium":
    case "inconclusive":
      return "warning";
    case "low":
      return "info";
    default:
      return "neutral";
  }
}

export function riskLabel(level: string): string {
  switch (level.toLowerCase()) {
    case "critical":
      return "Critical Risk";
    case "high":
      return "High Risk";
    case "medium":
      return "Medium Risk";
    case "inconclusive":
      return "Inconclusive";
    case "low":
      return "No Known Indicators";
    default:
      return level;
  }
}

export function RiskBadge({
  level,
  score,
  showScore = false,
}: {
  level: string;
  score?: number;
  showScore?: boolean;
}) {
  const text = riskLabel(level);
  return (
    <Badge tone={riskTone(level)}>
      {showScore && typeof score === "number" ? `${text} (${score})` : text}
    </Badge>
  );
}
