"use client";

import React, { useState } from "react";
import { RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import { formatPaiseToINR } from "@/lib/format";

export interface GraphNodeItem {
  id: string;
  entity_type: string;
  display_label?: string | null;
  normalized_key?: string | null;
  resolution_status?: string | null;
  confidence?: number | null;
}

export interface GraphEdgeItem {
  id: string;
  source_entity_id: string;
  target_entity_id: string;
  relationship_type: string;
  total_amount_minor?: number | null;
  transaction_count?: number | null;
  confidence?: number | null;
  is_inferred?: boolean | null;
}

const NODE_COLORS: Record<string, { fill: string; stroke: string }> = {
  ACCOUNT: { fill: "#EAF3FF", stroke: "#0757D5" },
  COUNTERPARTY: { fill: "#F4F8FF", stroke: "#4773A8" },
  BENEFICIARY: { fill: "#FEF7EB", stroke: "#E6A23C" },
  MERCHANT: { fill: "#E8F8F5", stroke: "#16A085" },
  TRANSACTION: { fill: "#DCE9F8", stroke: "#3985D9" },
};

export function TraceGraphSvg({
  nodes,
  edges,
  selectedNodeId,
  onSelectNode,
}: {
  nodes: GraphNodeItem[];
  edges: GraphEdgeItem[];
  selectedNodeId?: string | null;
  onSelectNode?: (node: GraphNodeItem) => void;
}) {
  const [zoom, setZoom] = useState(1);
  const [edgeMode, setEdgeMode] = useState<"ALL" | "CONFIRMED" | "INFERRED">("ALL");
  const [nodeTypeFilter, setNodeTypeFilter] = useState<string>("ALL");

  if (nodes.length === 0) {
    return (
      <div className="flex h-72 items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50 text-xs text-slate-500">
        No graph nodes loaded. Build or refresh the authorized TRACE graph to visualize relationships.
      </div>
    );
  }

  const filteredNodes =
    nodeTypeFilter === "ALL"
      ? nodes
      : nodes.filter((n) => n.entity_type.toUpperCase() === nodeTypeFilter);
  const displayNodes = filteredNodes.slice(0, 24);
  const nodeIndex = new Map<string, { x: number; y: number; node: GraphNodeItem }>();
  const width = 760;
  const height = 380;
  const cx = width / 2;
  const cy = height / 2;
  const rx = 270;
  const ry = 135;

  displayNodes.forEach((node, i) => {
    const angle = (2 * Math.PI * i) / Math.max(displayNodes.length, 1);
    const x = displayNodes.length === 1 ? cx : cx + rx * Math.cos(angle);
    const y = displayNodes.length === 1 ? cy : cy + ry * Math.sin(angle);
    nodeIndex.set(node.id, { x, y, node });
  });

  const visibleEdges = edges.filter((e) => {
    if (!nodeIndex.has(e.source_entity_id) || !nodeIndex.has(e.target_entity_id)) {
      return false;
    }
    if (edgeMode === "CONFIRMED") return !e.is_inferred;
    if (edgeMode === "INFERRED") return Boolean(e.is_inferred);
    return true;
  });

  const vbW = width / zoom;
  const vbH = height / zoom;
  const vbX = (width - vbW) / 2;
  const vbY = (height - vbH) / 2;

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white p-3">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2 text-xs text-slate-600">
        <div className="flex flex-wrap items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full border border-blue-700 bg-blue-50" />
            Account
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full border border-slate-600 bg-slate-50" />
            Counterparty
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full border border-emerald-700 bg-emerald-50" />
            Merchant
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-4 border-t-2 border-slate-500" />
            Observed
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block w-4 border-t-2 border-dashed border-amber-600" />
            Inferred
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter node type"
            value={nodeTypeFilter}
            onChange={(e) => setNodeTypeFilter(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
          >
            <option value="ALL">All Nodes</option>
            <option value="ACCOUNT">Accounts</option>
            <option value="COUNTERPARTY">Counterparties</option>
            <option value="BENEFICIARY">Beneficiaries</option>
            <option value="MERCHANT">Merchants</option>
          </select>

          <select
            aria-label="Filter relationship type"
            value={edgeMode}
            onChange={(e) => setEdgeMode(e.target.value as "ALL" | "CONFIRMED" | "INFERRED")}
            className="rounded border border-slate-300 bg-white px-2 py-1 text-xs text-slate-700"
          >
            <option value="ALL">All Edges</option>
            <option value="CONFIRMED">Observed Only</option>
            <option value="INFERRED">Inferred Only</option>
          </select>

          <div className="inline-flex items-center rounded border border-slate-300 bg-white">
            <button
              type="button"
              onClick={() => setZoom((z) => Math.max(0.75, Number((z - 0.25).toFixed(2))))}
              aria-label="Zoom out graph"
              className="px-1.5 py-1 text-slate-600 hover:bg-slate-50"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="border-x border-slate-200 px-2 py-0.5 text-[11px] font-medium tabular-nums">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              onClick={() => setZoom((z) => Math.min(2, Number((z + 0.25).toFixed(2))))}
              aria-label="Zoom in graph"
              className="px-1.5 py-1 text-slate-600 hover:bg-slate-50"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setZoom(1)}
              aria-label="Reset graph zoom"
              className="border-l border-slate-200 px-1.5 py-1 text-slate-600 hover:bg-slate-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      <svg
        viewBox={`${vbX} ${vbY} ${vbW} ${vbH}`}
        className="h-80 w-full select-none rounded border border-slate-100 bg-slate-50/50"
        role="img"
        aria-label="ARTHA TRACE Financial Relationship Graph"
      >
        <defs>
          <marker
            id="artha-arrow"
            viewBox="0 0 10 10"
            refX="22"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />
          </marker>
        </defs>

        {visibleEdges.map((edge) => {
          const src = nodeIndex.get(edge.source_entity_id)!;
          const dst = nodeIndex.get(edge.target_entity_id)!;
          const inferred = Boolean(edge.is_inferred);
          const midX = (src.x + dst.x) / 2;
          const midY = (src.y + dst.y) / 2;
          return (
            <g key={edge.id}>
              <line
                x1={src.x}
                y1={src.y}
                x2={dst.x}
                y2={dst.y}
                stroke={inferred ? "#D97706" : "#64748B"}
                strokeWidth={1.6}
                strokeDasharray={inferred ? "5 4" : undefined}
                markerEnd="url(#artha-arrow)"
              />
              {edge.total_amount_minor ? (
                <text
                  x={midX}
                  y={midY - 4}
                  textAnchor="middle"
                  className="fill-slate-600 text-[9px] font-medium"
                >
                  {formatPaiseToINR(edge.total_amount_minor)}
                </text>
              ) : null}
            </g>
          );
        })}

        {displayNodes.map((node) => {
          const pos = nodeIndex.get(node.id)!;
          const palette = NODE_COLORS[node.entity_type.toUpperCase()] ?? {
            fill: "#F8FAFC",
            stroke: "#475569",
          };
          const isSelected = selectedNodeId === node.id;
          const inferred =
            (node.resolution_status || "").toUpperCase() === "INFERRED";
          const label = (
            node.display_label ||
            node.normalized_key ||
            node.id.slice(0, 8)
          ).slice(0, 18);

          return (
            <g
              key={node.id}
              transform={`translate(${pos.x}, ${pos.y})`}
              onClick={() => onSelectNode?.(node)}
              className="cursor-pointer"
            >
              <circle
                r={isSelected ? 22 : 18}
                fill={palette.fill}
                stroke={isSelected ? "#0F172A" : palette.stroke}
                strokeWidth={isSelected ? 2.5 : 1.75}
                strokeDasharray={inferred ? "3 2" : undefined}
              />
              <text
                y={3}
                textAnchor="middle"
                className="fill-slate-800 text-[9px] font-semibold"
              >
                {node.entity_type.slice(0, 3)}
              </text>
              <text
                y={31}
                textAnchor="middle"
                className="fill-slate-700 text-[10px] font-medium"
              >
                {label}
              </text>
            </g>
          );
        })}
      </svg>

      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
        <span>
          Showing {displayNodes.length} of {filteredNodes.length} nodes &middot; {visibleEdges.length} edges
        </span>
        <span>
          Investigative relationship view only &mdash; graph connections are not proof of criminal activity.
        </span>
      </div>
    </div>
  );
}
