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
  Bot,
  Coins,
  FileCheck2,
  Loader2,
  MessageSquare,
  RefreshCw,
  ShieldAlert,
  UserCheck,
} from "lucide-react";
import { fetchAnalytics, formatCost } from "@/lib/api";
import type { AnalyticsData } from "@/types/app";

const SENTIMENT_COLORS: Record<string, string> = {
  happy: "#10b981",
  neutral: "#f59e0b",
  not_happy: "#ef4444",
};

export function DashboardView() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const res = await fetchAnalytics();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center text-sm text-[#54656f]">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#008069]" />
        Loading analytics...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="mx-auto max-w-2xl p-6">
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error || "No analytics available yet."}
        </div>
      </div>
    );
  }

  const { kpis } = data;

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 md:px-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-[#111b21]">
            Analytics Dashboard
          </h1>
          <p className="mt-0.5 text-xs text-[#54656f]">
            Open aggregated view (zero PII or raw resumes exposed) — Human Provided feedback and AI Evaluated sentiment are strictly separated.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-full border border-[#d1d7db] bg-white px-3.5 py-1.5 text-xs font-medium text-[#111b21] shadow-sm transition hover:border-[#008069] hover:text-[#008069]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          title="Conversations"
          value={String(kpis.total_conversations)}
          sub={`${kpis.total_queries} AI replies • ${kpis.refused_count} out-of-KB refused`}
          icon={<MessageSquare className="h-4 w-4 text-[#008069]" />}
        />
        <KpiCard
          title="Total Tokens"
          value={kpis.total_tokens.toLocaleString()}
          sub={`In: ${kpis.total_tokens_in.toLocaleString()} • Out: ${kpis.total_tokens_out.toLocaleString()}`}
          icon={<Coins className="h-4 w-4 text-sky-600" />}
        />
        <KpiCard
          title="Estimated Cost"
          value={formatCost(kpis.total_cost_usd)}
          sub={`₹${kpis.total_cost_inr.toFixed(4)} • Avg ${kpis.avg_latency_ms} ms`}
          icon={<ShieldAlert className="h-4 w-4 text-amber-600" />}
        />
        <KpiCard
          title="Resumes Analyzed"
          value={String(kpis.total_resumes)}
          sub={
            kpis.human_satisfaction_pct !== null
              ? `${kpis.human_satisfaction_pct}% Human Happy`
              : `Avg ${kpis.avg_job_matches} job matches`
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
          description="Explicit Happy / Neutral / Not happy clicks submitted directly by users."
          total={data.feedback_human_provided.total}
          distribution={data.feedback_human_provided.distribution}
        />
        <SentimentCard
          title="AI Evaluated Sentiment"
          badge="AI EVALUATED"
          badgeClass="bg-sky-100 text-sky-800"
          icon={<Bot className="h-4 w-4 text-sky-700" />}
          description="Automatically inferred sentiment for turns where the user did not submit explicit feedback."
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
          <p className="mt-0.5 text-xs text-[#667781]">
            Distribution of user questions across Alumnx topics.
          </p>
          {data.question_categories.length === 0 ? (
            <div className="py-12 text-center text-xs text-[#667781]">
              No questions recorded yet. Start a chat to populate this chart.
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
            Token &amp; Cost Breakdown by Stage
          </h2>
          <p className="mt-0.5 text-xs text-[#667781]">
            Stage-wise LLM consumption (KB answers, resume extraction, sentiment eval).
          </p>
          {data.usage_by_stage.length === 0 ? (
            <div className="py-12 text-center text-xs text-[#667781]">
              No LLM token usage recorded yet (fallback calls cost $0).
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

      {/* Conversation-level Analytics */}
      <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
        <h2 className="text-sm font-semibold text-[#111b21]">
          Conversation-Level Analytics (Anonymized)
        </h2>
        <p className="mt-0.5 text-xs text-[#667781]">
          Per-conversation token usage, cost, and clearly labeled feedback source.
        </p>
        {data.conversations.length === 0 ? (
          <div className="py-8 text-center text-xs text-[#667781]">
            No conversations yet.
          </div>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#e9edef] text-[#54656f]">
                  <th className="py-2 pr-3 font-semibold">Chat ID</th>
                  <th className="py-2 pr-3 font-semibold">Topic</th>
                  <th className="py-2 pr-3 font-semibold">Msgs</th>
                  <th className="py-2 pr-3 font-semibold">Tokens (In/Out)</th>
                  <th className="py-2 pr-3 font-semibold">Est. Cost</th>
                  <th className="py-2 pr-3 font-semibold">Sentiment</th>
                  <th className="py-2 font-semibold">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#f0f2f5]">
                {data.conversations.map((c) => (
                  <tr key={c.id}>
                    <td className="py-2 pr-3 font-mono text-[11px] text-[#54656f]">
                      {c.id}
                    </td>
                    <td className="py-2 pr-3 font-medium text-[#111b21]">{c.title}</td>
                    <td className="py-2 pr-3">{c.message_count}</td>
                    <td className="py-2 pr-3 text-[#54656f]">
                      {c.tokens_in} / {c.tokens_out}
                    </td>
                    <td className="py-2 pr-3 font-semibold text-[#008069]">
                      {formatCost(c.cost_usd)}
                    </td>
                    <td className="py-2 pr-3 capitalize">{c.sentiment.replace("_", " ")}</td>
                    <td className="py-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          c.feedback_source === "Human Provided"
                            ? "bg-emerald-100 text-emerald-800"
                            : c.feedback_source === "AI Evaluated"
                            ? "bg-sky-100 text-sky-800"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        {c.feedback_source}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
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
