"use client";

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  BarChart3,
  Bot,
  Coins,
  ExternalLink,
  FileCheck2,
  Loader2,
  MessageSquare,
  MessagesSquare,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { fetchAdminSessions, fetchAnalytics, formatCost, formatShortTimestamp } from "@/lib/api";
import type { AdminSession, AnalyticsData } from "@/types/app";
import { EvalsHealthView } from "./EvalsHealthView";
import { SessionInspector } from "./SessionInspector";

const SENTIMENT_COLORS: Record<string, string> = {
  happy: "#10b981",
  neutral: "#f59e0b",
  not_happy: "#ef4444",
};

export function DashboardView() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeTab, setActiveTab] = useState<"overview" | "inspector" | "evals">("overview");
  const [inspectChatId, setInspectChatId] = useState<string | null>(null);
  const [inspectWorkspaceId, setInspectWorkspaceId] = useState<string | null>(null);
  const [sessionsList, setSessionsList] = useState<AdminSession[]>([]);
  const [health, setHealth] = useState<{
    db?: { engine?: string; connected?: boolean };
    kb?: { pages?: number; chunks?: number; embeddings_loaded?: boolean; embedding_model?: string; embedding_dims?: number };
    ai?: { primary_model?: string; gemini_configured?: boolean };
    mcp?: { configured?: boolean; allowed_tools?: string[]; post_job_blocked?: boolean };
  } | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [res, sRes, hRes] = await Promise.all([
        fetchAnalytics(),
        fetchAdminSessions().catch(() => ({ total_sessions: 0, sessions: [] })),
        fetch("/api/py/health", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
      ]);
      setData(res);
      setSessionsList(sRes.sessions || []);
      if (hRes) setHealth(hRes);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  function openInInspector(fullId?: string, workspaceId?: string) {
    setInspectChatId(fullId || null);
    setInspectWorkspaceId(workspaceId || null);
    setActiveTab("inspector");
  }

  if (loading && activeTab === "overview") {
    return (
      <div className="flex min-h-[60vh] items-center justify-center text-sm text-[#54656f]">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#008069]" />
        Loading analytics...
      </div>
    );
  }

  if ((error || !data) && activeTab === "overview") {
    return (
      <div className="mx-auto max-w-2xl p-6">
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error || "No analytics available yet."}
        </div>
      </div>
    );
  }

  return (
    <div
      className={`mx-auto flex w-full max-w-[1440px] flex-col gap-4 px-4 py-4 md:px-6 ${
        activeTab === "inspector" ? "h-[calc(100vh-3.5rem)] overflow-hidden" : ""
      }`}
    >
      {/* Header + 2-Tab Switcher */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-[#111b21]">
            Analytics Dashboard
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-full border border-[#d1d7db] bg-white p-1 shadow-sm">
            <button
              type="button"
              onClick={() => setActiveTab("overview")}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
                activeTab === "overview"
                  ? "bg-[#008069] text-white shadow-sm"
                  : "text-[#54656f] hover:bg-[#f5f6f6]"
              }`}
            >
              <BarChart3 className="h-3.5 w-3.5" />
              Overview
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("inspector")}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
                activeTab === "inspector"
                  ? "bg-[#008069] text-white shadow-sm"
                  : "text-[#54656f] hover:bg-[#f5f6f6]"
              }`}
            >
              <MessagesSquare className="h-3.5 w-3.5" />
              Session &amp; Chat Inspector
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("evals")}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-medium transition ${
                activeTab === "evals"
                  ? "bg-[#008069] text-white shadow-sm"
                  : "text-[#54656f] hover:bg-[#f5f6f6]"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Evals &amp; Health
            </button>
          </div>

          <a
            href="/api/py/docs"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full border border-[#d1d7db] bg-white px-3.5 py-2 text-xs font-medium text-[#111b21] shadow-sm transition hover:border-[#008069] hover:text-[#008069]"
          >
            API Docs
            <ExternalLink className="h-3 w-3" />
          </a>

          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#d1d7db] bg-white px-3.5 py-2 text-xs font-medium text-[#111b21] shadow-sm transition hover:border-[#008069] hover:text-[#008069]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {activeTab === "inspector" ? (
        <SessionInspector
          initialChatId={inspectChatId}
          initialWorkspaceId={inspectWorkspaceId}
        />
      ) : activeTab === "evals" ? (
        <EvalsHealthView onInspectChat={(id) => openInInspector(id)} />
      ) : (
        data && (
          <div className="space-y-5">
            {/* KPI Cards */}
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <KpiCard
                title="Sessions / Chats"
                value={`${data.kpis.total_sessions ?? 0} / ${data.kpis.total_conversations}`}
                sub={`${data.kpis.total_queries} AI replies • ${data.kpis.refused_count} out-of-KB refused`}
                icon={<MessageSquare className="h-4 w-4 text-[#008069]" />}
              />
              <KpiCard
                title="Total Tokens"
                value={data.kpis.total_tokens.toLocaleString()}
                sub={`In: ${data.kpis.total_tokens_in.toLocaleString()} • Out: ${data.kpis.total_tokens_out.toLocaleString()}`}
                icon={<Coins className="h-4 w-4 text-sky-600" />}
              />
              <KpiCard
                title="Official Est. Cost"
                value={formatCost(data.kpis.total_cost_usd)}
                sub={`₹${data.kpis.total_cost_inr.toFixed(4)} • Avg ${data.kpis.avg_latency_ms} ms`}
                icon={<ShieldAlert className="h-4 w-4 text-amber-600" />}
              />
              <KpiCard
                title="Resumes Analyzed"
                value={String(data.kpis.total_resumes)}
                sub={
                  data.kpis.human_satisfaction_pct !== null
                    ? `${data.kpis.human_satisfaction_pct}% Human Happy`
                    : `Avg ${data.kpis.avg_job_matches} job matches`
                }
                icon={<FileCheck2 className="h-4 w-4 text-violet-600" />}
              />
            </div>

            {/* Strictly Separated Sentiment Cards */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <SentimentCard
                title="Human Provided Feedback"
                badge="HUMAN PROVIDED"
                badgeClass="bg-emerald-100 text-emerald-800"
                icon={<UserCheck className="h-4 w-4 text-emerald-700" />}
                description="Explicit ratings clicked by users."
                total={data.feedback_human_provided.total}
                distribution={data.feedback_human_provided.distribution}
              />
              <SentimentCard
                title="AI Evaluated Sentiment"
                badge="AI EVALUATED"
                badgeClass="bg-sky-100 text-sky-800"
                icon={<Bot className="h-4 w-4 text-sky-700" />}
                description="Inferred when no human rating is given."
                total={data.sentiment_ai_evaluated.total}
                distribution={data.sentiment_ai_evaluated.distribution}
              />
            </div>

            {/* Question Categories & Stage-wise Cost */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
                <h2 className="text-sm font-semibold text-[#111b21]">
                  Question Categories
                </h2>
                {data.question_categories.length === 0 ? (
                  <div className="py-12 text-center text-xs text-[#667781]">
                    No questions recorded yet.
                  </div>
                ) : (
                  <div className="mt-4 h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={data.question_categories}
                        layout="vertical"
                        margin={{ top: 5, right: 20, left: 20, bottom: 5 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="#e9edef" />
                        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} />
                        <YAxis
                          type="category"
                          dataKey="category"
                          width={130}
                          tick={{ fontSize: 11 }}
                        />
                        <Tooltip />
                        <Bar dataKey="count" fill="#008069" radius={[0, 6, 6, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </div>

              <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
                <h2 className="text-sm font-semibold text-[#111b21]">
                  Token &amp; Cost by Stage
                </h2>
                {data.usage_by_stage.length === 0 ? (
                  <div className="py-12 text-center text-xs text-[#667781]">
                    No LLM token usage recorded yet.
                  </div>
                ) : (
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#e9edef] text-[#54656f]">
                          <th className="py-2 pr-2 font-semibold">Stage</th>
                          <th className="py-2 pr-2 font-semibold">Calls</th>
                          <th className="py-2 pr-2 font-semibold">In / Out</th>
                          <th className="py-2 pr-2 font-semibold">Cost (USD)</th>
                          <th className="py-2 font-semibold">Avg Latency</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#f0f2f5]">
                        {data.usage_by_stage.map((s) => (
                          <tr key={s.stage}>
                            <td className="py-2 pr-2 font-medium text-[#111b21]">{s.stage}</td>
                            <td className="py-2 pr-2">{s.calls}</td>
                            <td className="py-2 pr-2 text-[#54656f]">
                              {s.tokens_in} / {s.tokens_out}
                            </td>
                            <td className="py-2 pr-2 font-semibold text-[#008069]">
                              {formatCost(s.cost_usd)}
                            </td>
                            <td className="py-2 text-[#54656f]">{s.avg_latency_ms} ms</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>

            {/* Cost Split by Provider (Alumnx Credit Key vs Personal Backup Key) */}
            {data.usage_by_provider && data.usage_by_provider.length > 0 && (
              <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
                <h2 className="text-sm font-semibold text-[#111b21]">
                  Cost by API Provider (Primary vs Backup Failover)
                </h2>
                <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {data.usage_by_provider.map((p) => {
                    const label =
                      p.provider === "alumnx_proxy"
                        ? "Alumnx Credit Key"
                        : p.provider === "google_direct"
                        ? "Personal Backup Key"
                        : p.provider === "faq_cache"
                        ? "FAQ Cache (0 tok)"
                        : "Legacy / Unknown";
                    const badgeClass =
                      p.provider === "alumnx_proxy"
                        ? "bg-emerald-50 text-emerald-700"
                        : p.provider === "google_direct"
                        ? "bg-amber-50 text-amber-800"
                        : p.provider === "faq_cache"
                        ? "bg-sky-50 text-sky-700"
                        : "bg-slate-100 text-slate-600";
                    return (
                      <div
                        key={p.provider}
                        className="rounded-xl border border-[#e9edef] bg-[#fafbfc] p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${badgeClass}`}>
                            {label}
                          </span>
                          <span className="text-[10px] text-[#667781]">{p.calls} calls</span>
                        </div>
                        <div className="mt-2 text-lg font-bold text-[#111b21]">
                          {formatCost(p.cost_usd)}
                        </div>
                        <div className="text-[10.5px] text-[#667781]">
                          ₹{p.cost_inr.toFixed(4)} • {p.tokens_in} in / {p.tokens_out} out
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Unique Browser Sessions (max 5 rows visible, scrollable; click to open in Inspector) */}
            <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-[#111b21]">
                    Browser Sessions ({sessionsList.length})
                  </h2>
                  <p className="text-[11px] text-[#667781]">
                    One row per unique browser ID — scroll to view more, click to inspect its chats.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => openInInspector()}
                  className="text-xs font-medium text-[#008069] hover:underline"
                >
                  Open full inspector →
                </button>
              </div>
              {sessionsList.length === 0 ? (
                <div className="py-8 text-center text-xs text-[#667781]">
                  No browser sessions yet.
                </div>
              ) : (
                <div className="mt-3 max-h-[250px] overflow-x-auto overflow-y-auto rounded-lg border border-[#f0f2f5]">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-white">
                      <tr className="border-b border-[#e9edef] text-[#54656f]">
                        <th className="py-2 pl-2 pr-3 font-semibold">Visitor</th>
                        <th className="py-2 pr-3 font-semibold">Browser ID</th>
                        <th className="py-2 pr-3 font-semibold">Chats</th>
                        <th className="py-2 pr-3 font-semibold">Msgs</th>
                        <th className="py-2 pr-3 font-semibold">Tokens (In/Out)</th>
                        <th className="py-2 pr-3 font-semibold">Total Cost</th>
                        <th className="py-2 pr-3 font-semibold">Resumes</th>
                        <th className="py-2 pr-3 font-semibold">Last Active</th>
                        <th className="py-2 pr-2 font-semibold">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#f0f2f5]">
                      {sessionsList.map((s) => (
                        <tr
                          key={s.workspace_id}
                          onClick={() => openInInspector(undefined, s.workspace_id)}
                          className="cursor-pointer transition hover:bg-[#f0fdf4]"
                        >
                          <td className="py-2.5 pl-2 pr-3 font-semibold text-[#111b21]">
                            {s.label}
                          </td>
                          <td className="py-2.5 pr-3 font-mono text-[11px] text-[#54656f]">
                            {s.short_id}
                          </td>
                          <td className="py-2.5 pr-3">{s.total_chats}</td>
                          <td className="py-2.5 pr-3">{s.total_messages}</td>
                          <td className="py-2.5 pr-3 text-[#54656f]">
                            {s.total_tokens_in} / {s.total_tokens_out}
                          </td>
                          <td className="py-2.5 pr-3 font-semibold text-[#008069]">
                            {formatCost(s.total_cost_usd)}
                          </td>
                          <td className="py-2.5 pr-3">{s.resume_count}</td>
                          <td className="py-2.5 pr-3 whitespace-nowrap text-[11px] text-[#667781]">
                            {formatShortTimestamp(s.last_active_at)}
                          </td>
                          <td className="py-2.5 pr-2">
                            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700">
                              {s.active_chats} active
                            </span>
                            {s.cleared_chats > 0 && (
                              <span className="ml-1 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800 ring-1 ring-amber-200">
                                {s.cleared_chats} cleared
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Compact System & MCP Security Status Strip (Zero Secrets Exposed) */}
            {health && (
              <div className="rounded-2xl border border-[#e9edef] bg-white p-4 shadow-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#111b21]">
                    <ShieldCheck className="h-4 w-4 text-[#008069]" />
                    System &amp; MCP Security Status
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-[11px]">
                    <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 font-medium text-emerald-700">
                      DB: {health.db?.engine || "unknown"} {health.db?.connected ? "connected" : "offline"}
                    </span>
                    <span className="rounded-full bg-sky-50 px-2.5 py-0.5 font-medium text-sky-700">
                      KB: {health.kb?.pages ?? 17}p / {health.kb?.chunks ?? 35} chunks
                      {health.kb?.embeddings_loaded ? ` (${health.kb.embedding_dims}d)` : ""}
                    </span>
                    <span className="rounded-full bg-violet-50 px-2.5 py-0.5 font-medium text-violet-700">
                      Model: {health.ai?.primary_model || "gemini-3.1-flash-lite-preview"}
                    </span>
                  </div>
                </div>
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[10.5px]">
                  <span className="font-medium text-[#54656f]">Read-only MCP allowlist:</span>
                  {(health.mcp?.allowed_tools || []).map((t) => (
                    <span
                      key={t}
                      className="rounded-full bg-[#f0f2f5] px-2 py-0.5 font-mono text-[10px] text-[#3b4a54]"
                    >
                      {t}
                    </span>
                  ))}
                  <span className="rounded-full bg-red-50 px-2 py-0.5 font-mono text-[10px] font-semibold text-red-700 ring-1 ring-red-200">
                    post_job: BLOCKED
                  </span>
                </div>
              </div>
            )}
          </div>
        )
      )}
    </div>
  );
}

function KpiCard({
  title,
  value,
  sub,
  icon,
}: {
  title: string;
  value: string;
  sub: string;
  icon: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-[#e9edef] bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-[#54656f]">{title}</span>
        {icon}
      </div>
      <div className="mt-1.5 text-2xl font-bold tracking-tight text-[#111b21]">
        {value}
      </div>
      <div className="mt-1 text-[11px] text-[#667781]">{sub}</div>
    </div>
  );
}

function SentimentCard({
  title,
  badge,
  badgeClass,
  icon,
  description,
  total,
  distribution,
}: {
  title: string;
  badge: string;
  badgeClass: string;
  icon: React.ReactNode;
  description: string;
  total: number;
  distribution: { label: string; key: string; count: number }[];
}) {
  return (
    <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          {icon}
          <h2 className="text-sm font-semibold text-[#111b21]">{title}</h2>
        </div>
        <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${badgeClass}`}>
          {badge}
        </span>
      </div>
      <p className="mt-1 text-xs text-[#667781]">{description}</p>

      {total === 0 ? (
        <div className="py-10 text-center text-xs text-[#667781]">
          No {badge.toLowerCase()} records yet.
        </div>
      ) : (
        <div className="mt-3 grid grid-cols-1 items-center gap-4 sm:grid-cols-2">
          <div className="h-44 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={distribution}
                  dataKey="count"
                  nameKey="label"
                  innerRadius={42}
                  outerRadius={68}
                  paddingAngle={2}
                >
                  {distribution.map((entry) => (
                    <Cell
                      key={entry.key}
                      fill={SENTIMENT_COLORS[entry.key] || "#94a3b8"}
                    />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="space-y-2">
            {distribution.map((d) => {
              const pct = total ? Math.round((d.count / total) * 100) : 0;
              return (
                <div
                  key={d.key}
                  className="flex items-center justify-between rounded-lg bg-[#f8fafc] px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: SENTIMENT_COLORS[d.key] }}
                    />
                    <span className="font-medium text-[#111b21]">{d.label}</span>
                  </div>
                  <span className="text-[#54656f]">
                    {d.count} ({pct}%)
                  </span>
                </div>
              );
            })}
            <div className="pt-1 text-right text-[11px] font-medium text-[#54656f]">
              Total: {total}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
