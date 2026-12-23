"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import {
  InvestigationContextBar,
  useCaseQueryContext,
} from "@/components/InvestigationContextBar";
import {
  GraphEdgeItem,
  GraphNodeItem,
  TraceGraphSvg,
} from "@/components/TraceGraphSvg";
import { EmptyState, ErrorState, LoadingState } from "@/components/DataState";
import { useAuth } from "@/lib/auth-context";
import { apiRequest, ApiError } from "@/lib/api";
import { formatPaiseToINR, formatTimestamp } from "@/lib/format";

interface TracePathItem {
  hops: number;
  entities?: string[];
  transactions?: string[];
  total_amount_minor?: number;
  summary?: string;
}

interface ClusterSummary {
  bounded_cycles?: Array<Record<string, unknown>>;
  potential_pass_through_accounts?: Array<Record<string, unknown>>;
  shared_counterparties?: Array<Record<string, unknown>>;
}

interface IntelContextEdge {
  id: string;
  relationship_type: string;
  classification: string;
  source_name: string;
  verification_status: string;
}

interface TxEvidenceResponse {
  transaction_id: string;
  amount_minor: number;
  currency: string;
  direction: string;
  transaction_type: string;
  counterparty?: string | null;
  occurred_at: string;
  source: string;
  linked_entities: GraphNodeItem[];
  sentinel_assessments: Array<Record<string, unknown>>;
}

export default function TracePage() {
  const { accessToken } = useAuth();
  const { caseId: queryCaseId } = useCaseQueryContext();
  const [nodes, setNodes] = useState<GraphNodeItem[]>([]);
  const [edges, setEdges] = useState<GraphEdgeItem[]>([]);
  const [selectedNode, setSelectedNode] = useState<GraphNodeItem | null>(null);
  const [entityEdges, setEntityEdges] = useState<GraphEdgeItem[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [txEvidenceId, setTxEvidenceId] = useState("");
  const [txEvidence, setTxEvidence] = useState<TxEvidenceResponse | null>(null);
  const [hopLimit, setHopLimit] = useState(3);
  const [tracePaths, setTracePaths] = useState<TracePathItem[]>([]);
  const [clusters, setClusters] = useState<ClusterSummary | null>(null);
  const [intelEdges, setIntelEdges] = useState<IntelContextEdge[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadGraph = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const [nRes, eRes, clRes, icRes] = await Promise.all([
        apiRequest<{ items?: GraphNodeItem[] } | GraphNodeItem[]>(
          "/trace/graph/nodes?limit=24",
          { token: accessToken }
        ),
        apiRequest<{ items?: GraphEdgeItem[] } | GraphEdgeItem[]>(
          "/trace/graph/edges?limit=40",
          { token: accessToken }
        ),
        apiRequest<ClusterSummary>("/trace/analysis/clusters", {
          token: accessToken,
        }).catch(() => null),
        apiRequest<{ items?: IntelContextEdge[] }>("/intel/trace/context", {
          token: accessToken,
        }).catch(() => ({ items: [] })),
      ]);
      setNodes(Array.isArray(nRes) ? nRes : (nRes.items ?? []));
      setEdges(Array.isArray(eRes) ? eRes : (eRes.items ?? []));
      setClusters(clRes);
      setIntelEdges(icRes.items ?? []);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load TRACE graph."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    queueMicrotask(() => {
      void loadGraph();
    });
  }, [loadGraph]);

  const selectEntity = async (node: GraphNodeItem) => {
    setSelectedNode(node);
    if (!accessToken) return;
    try {
      const rels = await apiRequest<GraphEdgeItem[]>(
        `/trace/entities/${node.id}/relationships`,
        { token: accessToken }
      );
      setEntityEdges(Array.isArray(rels) ? rels : []);
    } catch {
      setEntityEdges([]);
    }
  };

  const searchEntities = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !searchQuery.trim()) return;
    setStatusMsg(null);
    try {
      const matches = await apiRequest<GraphNodeItem[]>(
        `/trace/entities/search?q=${encodeURIComponent(searchQuery.trim())}`,
        { token: accessToken }
      );
      if (matches.length > 0) {
        await selectEntity(matches[0]);
        setStatusMsg(`Found ${matches.length} matching entity node(s).`);
      } else {
        setStatusMsg("No matching entities found in TRACE graph.");
      }
    } catch (err) {
      setStatusMsg(err instanceof ApiError ? err.message : "Entity search failed.");
    }
  };

  const inspectTransactionEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!accessToken || !txEvidenceId.trim()) return;
    setStatusMsg(null);
    try {
      const ev = await apiRequest<TxEvidenceResponse>(
        `/trace/evidence/${txEvidenceId.trim()}`,
        { token: accessToken }
      );
      setTxEvidence(ev);
    } catch (err) {
      setTxEvidence(null);
      setStatusMsg(
        err instanceof ApiError ? err.message : "Transaction evidence lookup failed."
      );
    }
  };

  const buildGraph = async () => {
    if (!accessToken) return;
    setStatusMsg(null);
    try {
      await apiRequest("/trace/graph/build", {
        method: "POST",
        token: accessToken,
      });
      await loadGraph();
      setStatusMsg("TRACE relationship graph rebuilt from authorized transactions.");
    } catch (err) {
      setStatusMsg(
        err instanceof ApiError ? err.message : "Graph build failed."
      );
    }
  };

  const runTrace = async (direction: "forward" | "backward") => {
    if (!accessToken || !selectedNode) return;
    setStatusMsg(null);
    try {
      const res = await apiRequest<{ paths?: TracePathItem[] }>(
        `/trace/${direction}`,
        {
          method: "POST",
          token: accessToken,
          body: { entity_id: selectedNode.id, max_hops: hopLimit },
        }
      );
      setTracePaths(res.paths ?? []);
      setStatusMsg(
        `${direction === "forward" ? "Forward" : "Backward"} trace returned ${(res.paths ?? []).length} path(s).`
      );
    } catch (err) {
      setStatusMsg(err instanceof ApiError ? err.message : "Trace failed.");
    }
  };

  return (
    <AppShell title="TRACE Money-Trail Explorer" breadcrumb="TRACE Graph">
      <InvestigationContextBar activeStep="trace" caseId={queryCaseId} />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <div className="text-xs text-slate-600">
          <strong className="text-slate-900">Investigative Lead View:</strong>{" "}
          Observed connections and inferred entity links do not constitute
          proof of criminal activity.
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <form onSubmit={(e) => void searchEntities(e)} className="flex gap-1.5">
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search entity label/key..."
              className="rounded border border-slate-300 px-2.5 py-1 text-xs"
            />
            <button
              type="submit"
              className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Find
            </button>
          </form>
          <label className="text-xs text-slate-600">
            Max Hops:
            <input
              type="number"
              min={1}
              max={6}
              value={hopLimit}
              onChange={(e) => setHopLimit(Number(e.target.value))}
              className="ml-1.5 w-14 rounded border border-slate-300 px-2 py-1 text-xs"
            />
          </label>
          <button
            type="button"
            onClick={() => void buildGraph()}
            className="rounded-md bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800"
          >
            Build / Refresh Graph
          </button>
        </div>
      </div>

      {statusMsg ? (
        <div className="mb-4 rounded-md border border-blue-200 bg-blue-50 px-3 py-2 text-xs text-blue-900">
          {statusMsg}
        </div>
      ) : null}

      {loading ? (
        <LoadingState message="Loading financial relationship graph..." />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void loadGraph()} />
      ) : (
        <div className="space-y-6">
          <TraceGraphSvg
            nodes={nodes}
            edges={edges}
            selectedNodeId={selectedNode?.id}
            onSelectNode={(n) => void selectEntity(n)}
          />

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="text-sm font-semibold text-slate-900">
                Selected Entity &amp; Bounded Trace
              </h2>
              {!selectedNode ? (
                <div className="mt-3">
                  <EmptyState
                    title="Select a node in the graph"
                    description="Click any account, counterparty, or merchant node above to inspect relationships and run bounded forward or backward tracing."
                  />
                </div>
              ) : (
                <div className="mt-3 space-y-3 text-xs">
                  <div className="rounded border border-slate-100 bg-slate-50 p-3">
                    <p className="font-semibold text-slate-900">
                      {selectedNode.display_label ||
                        selectedNode.normalized_key ||
                        selectedNode.id}
                    </p>
                    <p className="mt-0.5 text-slate-600">
                      Type: {selectedNode.entity_type} &middot; Resolution:{" "}
                      {selectedNode.resolution_status ?? "CONFIRMED"}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      onClick={() => void runTrace("forward")}
                      className="rounded bg-blue-700 px-3 py-1.5 font-medium text-white hover:bg-blue-800"
                    >
                      Trace Forward
                    </button>
                    <button
                      type="button"
                      onClick={() => void runTrace("backward")}
                      className="rounded border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Trace Backward
                    </button>
                  </div>

                  {entityEdges.length > 0 ? (
                    <div className="border-t border-slate-100 pt-2">
                      <p className="font-semibold text-slate-800">
                        Direct Relationships ({entityEdges.length})
                      </p>
                      <ul className="mt-1.5 max-h-40 space-y-1 overflow-y-auto text-[11px]">
                        {entityEdges.map((edge) => (
                          <li key={edge.id} className="flex justify-between rounded bg-slate-50 px-2 py-1">
                            <span>
                              {edge.relationship_type}{" "}
                              <span className="text-slate-500">
                                ({edge.is_inferred ? "Inferred" : "Observed"})
                              </span>
                            </span>
                            <span className="tabular-nums font-medium">
                              {edge.total_amount_minor != null
                                ? formatPaiseToINR(edge.total_amount_minor)
                                : "—"}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              )}

              <div className="mt-4 border-t border-slate-100 pt-3">
                <h3 className="text-xs font-semibold text-slate-800">
                  Transaction Evidence Lookup
                </h3>
                <form
                  onSubmit={(e) => void inspectTransactionEvidence(e)}
                  className="mt-2 flex gap-2"
                >
                  <input
                    type="text"
                    value={txEvidenceId}
                    onChange={(e) => setTxEvidenceId(e.target.value)}
                    placeholder="Transaction UUID..."
                    className="flex-1 rounded border border-slate-300 px-2.5 py-1 text-xs"
                  />
                  <button
                    type="submit"
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Inspect Evidence
                  </button>
                </form>
                {txEvidence ? (
                  <div className="mt-2 rounded border border-slate-200 bg-slate-50 p-2.5 text-[11px]">
                    <p className="font-semibold text-slate-900">
                      {txEvidence.direction} {formatPaiseToINR(txEvidence.amount_minor)} &middot;{" "}
                      {txEvidence.counterparty || txEvidence.transaction_type}
                    </p>
                    <p className="text-slate-600">
                      Occurred: {formatTimestamp(txEvidence.occurred_at)} &middot; Linked entities:{" "}
                      {txEvidence.linked_entities.length} &middot; SENTINEL assessments:{" "}
                      {txEvidence.sentinel_assessments.length}
                    </p>
                  </div>
                ) : null}
              </div>
            </section>

            <section className="rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="text-sm font-semibold text-slate-900">
                Reconstructed Paths ({tracePaths.length})
              </h2>
              {tracePaths.length === 0 ? (
                <p className="mt-3 text-xs text-slate-500">
                  Run a forward or backward trace from a selected node to inspect
                  hop sequences and supporting transactions.
                </p>
              ) : (
                <ul className="mt-3 space-y-2 text-xs">
                  {tracePaths.map((p, idx) => (
                    <li
                      key={idx}
                      className="rounded border border-slate-100 bg-slate-50 p-2.5"
                    >
                      <div className="flex justify-between font-medium text-slate-800">
                        <span>Path #{idx + 1} ({p.hops} hops)</span>
                        <span>
                          {p.total_amount_minor != null
                            ? formatPaiseToINR(p.total_amount_minor)
                            : ""}
                        </span>
                      </div>
                      {p.summary ? (
                        <p className="mt-1 text-slate-600">{p.summary}</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}

              {clusters ? (
                <div className="mt-4 border-t border-slate-100 pt-3 text-[11px] text-slate-600">
                  <h3 className="font-semibold text-slate-800">
                    Cluster &amp; Cycle Signals
                  </h3>
                  <p className="mt-1">
                    Cycles: {clusters.bounded_cycles?.length ?? 0} · Pass-through
                    accounts: {clusters.potential_pass_through_accounts?.length ?? 0} ·
                    Shared counterparties: {clusters.shared_counterparties?.length ?? 0}
                  </p>
                </div>
              ) : null}

              {intelEdges.length > 0 ? (
                <div className="mt-3 border-t border-slate-100 pt-3 text-[11px] text-slate-600">
                  <h3 className="font-semibold text-slate-800">
                    Contextual Intelligence Edges ({intelEdges.length})
                  </h3>
                  <p className="text-[10px] text-slate-500">
                    Separate from observed financial transaction edges; does not prove common ownership.
                  </p>
                  <ul className="mt-1 space-y-1">
                    {intelEdges.slice(0, 5).map((ie) => (
                      <li key={ie.id} className="rounded bg-slate-50 px-2 py-1">
                        {ie.relationship_type} ({ie.classification}) · {ie.verification_status}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </section>
          </div>
        </div>
      )}
    </AppShell>
  );
}
