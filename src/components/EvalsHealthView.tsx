"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Code2,
  Coins,
  Copy,
  Gauge,
  Loader2,
  PhoneCall,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import {
  fetchBudgetStatus,
  fetchEscalations,
  fetchEvalsReport,
  formatCost,
  updateEscalationStatus,
} from "@/lib/api";

interface EvalReport {
  generated_at: string;
  model: string;
  dataset_size: number;
  metrics: {
    context_recall_pct: number;
    faithfulness_pct: number;
    answer_relevance_pct: number;
    refusal_accuracy_pct: number;
  };
  eval_run_cost_usd: number;
  eval_run_cost_inr: number;
}

interface EvalsPayload {
  eval_report: EvalReport | null;
  latency: { sample_count: number; p50_ms: number; p95_ms: number; max_ms: number };
  reliability: { total_stage_calls: number; fallback_calls: number };
  kb_gaps_queue: {
    message_id: string;
    conversation_id: string;
    question: string;
    category: string;
    reason: string;
    created_at: string;
  }[];
}

interface EscalationItem {
  id: number;
  conversation_id: string;
  workspace_short: string;
  reason: string;
  contact_name: string;
  contact_channel: string;
  summary_text: string;
  status: "open" | "resolved";
  created_at: string;
}

interface BudgetPayload {
  calculated_usd: number;
  calculated_inr: number;
  budget_cap_usd: number;
  budget_cap_inr: number;
  proxy_configured: boolean;
  actual_proxy_usage: Record<string, unknown> | null;
}

const EMBED_SNIPPET = `<script src="https://skillbridge-ai-six-pi.vercel.app/widget.js" defer></script>`;

export function EvalsHealthView({
  onInspectChat,
}: {
  onInspectChat?: (conversationId: string) => void;
}) {
  const [evals, setEvals] = useState<EvalsPayload | null>(null);
  const [budget, setBudget] = useState<BudgetPayload | null>(null);
  const [escalations, setEscalations] = useState<EscalationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  async function loadAll() {
    setLoading(true);
    try {
      const [ev, bd, es] = await Promise.all([
        fetchEvalsReport(),
        fetchBudgetStatus(),
        fetchEscalations(),
      ]);
      setEvals(ev);
      setBudget(bd);
      setEscalations(es.escalations || []);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  async function toggleStatus(item: EscalationItem) {
    const next = item.status === "open" ? "resolved" : "open";
    await updateEscalationStatus(item.id, next);
    setEscalations((prev) =>
      prev.map((x) => (x.id === item.id ? { ...x, status: next } : x))
    );
  }

  function copySnippet() {
    navigator.clipboard?.writeText(EMBED_SNIPPET);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  if (loading) {
    return (
      <div className="flex min-h-[300px] items-center justify-center text-sm text-[#54656f]">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#008069]" />
        Loading evals &amp; system health...
      </div>
    );
  }

  const actualSpentRaw = budget?.actual_proxy_usage
    ? Number(
        (budget.actual_proxy_usage as Record<string, unknown>).spent_usd ??
          (budget.actual_proxy_usage as Record<string, unknown>).used_usd ??
          (budget.actual_proxy_usage as Record<string, unknown>).spent ??
          0
      )
    : null;
  const pctUsed =
    actualSpentRaw !== null && budget
      ? Math.min(100, Math.max(0, (actualSpentRaw / budget.budget_cap_usd) * 100))
      : budget
      ? Math.min(100, Math.max(0, (budget.calculated_usd / budget.budget_cap_usd) * 100))
      : 0;

  return (
    <div className="space-y-5">
      {/* Row 1: Offline RAGAS Evals + Budget Reconciliation */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* RAGAS-Style Offline Eval Scores */}
        <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2 text-sm font-semibold text-[#111b21]">
              <ShieldCheck className="h-4 w-4 text-[#008069]" />
              Offline LLM-as-a-Judge Evals
            </div>
            <button
              type="button"
              onClick={loadAll}
              className="rounded-full p-1 text-[#667781] hover:bg-[#f0f2f5]"
              title="Refresh"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
          {evals?.eval_report ? (
            <>
              <div className="mt-3 grid grid-cols-2 gap-3">
                <ScoreTile label="Context Recall" val={evals.eval_report.metrics.context_recall_pct} />
                <ScoreTile label="Faithfulness" val={evals.eval_report.metrics.faithfulness_pct} />
                <ScoreTile label="Answer Relevance" val={evals.eval_report.metrics.answer_relevance_pct} />
                <ScoreTile label="Refusal Accuracy" val={evals.eval_report.metrics.refusal_accuracy_pct} />
              </div>
              <div className="mt-3 text-[11px] text-[#667781]">
                {evals.eval_report.dataset_size} golden cases · {evals.eval_report.model} · one-time eval cost:{" "}
                {formatCost(evals.eval_report.eval_run_cost_usd)} (₹{evals.eval_report.eval_run_cost_inr.toFixed(3)})
              </div>
            </>
          ) : (
            <div className="py-8 text-center text-xs text-[#667781]">
              Run <code>python evals/run_rag_evals.py</code> to generate offline RAGAS metrics.
            </div>
          )}
        </div>

        {/* Live Budget Reconciliation & Latency Percentiles */}
        <div className="space-y-4">
          <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between text-sm font-semibold text-[#111b21]">
              <span className="inline-flex items-center gap-2">
                <Coins className="h-4 w-4 text-amber-600" />
                Alumnx API Credit (₹50 / $0.55)
              </span>
              {budget?.actual_proxy_usage && (
                <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                  Live Proxy Connected
                </span>
              )}
            </div>
            {(() => {
              const rem =
                budget?.actual_proxy_usage?.remaining_usd !== undefined
                  ? Number(budget.actual_proxy_usage.remaining_usd)
                  : budget
                  ? Math.max(0, budget.budget_cap_usd - (actualSpentRaw ?? budget.calculated_usd))
                  : 0.55;
              const pctLeft = budget
                ? Math.min(100, Math.max(0, Math.round((rem / budget.budget_cap_usd) * 100)))
                : 100;
              return (
                <>
                  <div className="mt-3 flex items-baseline gap-2">
                    <span className="text-2xl font-bold text-[#008069]">
                      {formatCost(rem)} left
                    </span>
                    <span className="text-xs font-medium text-[#667781]">
                      ({pctLeft}% remaining)
                    </span>
                  </div>
                  <div className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-[#e9edef]">
                    <div
                      className="h-full rounded-full bg-[#008069] transition-all"
                      style={{ width: `${pctUsed}%` }}
                    />
                  </div>
                  <div className="mt-2 text-[11px] text-[#667781]">
                    {budget?.actual_proxy_usage
                      ? `Key lifetime spend: ${formatCost(actualSpentRaw ?? 0)} (${String(budget.actual_proxy_usage.requests ?? 0)} calls, incl. evals/tests) · Active DB chats: ${formatCost(budget.calculated_usd)}`
                      : `Active DB chats: ${formatCost(budget?.calculated_usd || 0)} (₹${(budget?.calculated_inr || 0).toFixed(4)})`}
                  </div>
                </>
              );
            })()}
          </div>

          <div className="rounded-2xl border border-[#e9edef] bg-white p-4 shadow-sm">
            <div className="mb-2 inline-flex items-center gap-2 text-xs font-semibold text-[#111b21]">
              <Gauge className="h-4 w-4 text-sky-600" />
              Latency Percentiles &amp; Reliability
            </div>
            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <div className="rounded-lg bg-[#f8fafc] p-2">
                <div className="text-[10px] text-[#667781]">p50</div>
                <div className="font-bold text-[#111b21]">{evals?.latency.p50_ms ?? 0} ms</div>
              </div>
              <div className="rounded-lg bg-[#f8fafc] p-2">
                <div className="text-[10px] text-[#667781]">p95</div>
                <div className="font-bold text-[#111b21]">{evals?.latency.p95_ms ?? 0} ms</div>
              </div>
              <div className="rounded-lg bg-[#f8fafc] p-2">
                <div className="text-[10px] text-[#667781]">Fallbacks</div>
                <div className="font-bold text-[#111b21]">
                  {evals?.reliability.fallback_calls ?? 0} / {evals?.reliability.total_stage_calls ?? 0}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Row 2: KB Gaps Queue & Human Escalations */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
          <div className="mb-2 inline-flex items-center gap-2 text-sm font-semibold text-[#111b21]">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            KB Gaps Queue ({evals?.kb_gaps_queue.length || 0})
          </div>
          {!evals?.kb_gaps_queue.length ? (
            <div className="py-6 text-center text-xs text-[#667781]">
              No refused or Not happy turns yet.
            </div>
          ) : (
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {evals.kb_gaps_queue.map((g, i) => (
                <div
                  key={i}
                  onClick={() => onInspectChat?.(g.conversation_id)}
                  className="cursor-pointer rounded-xl border border-[#e9edef] bg-[#f8fafc] p-3 text-xs transition hover:border-[#008069]"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-[#111b21]">{g.question}</span>
                    <span className="shrink-0 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                      {g.reason}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-[#e9edef] bg-white p-5 shadow-sm">
          <div className="mb-2 inline-flex items-center gap-2 text-sm font-semibold text-[#111b21]">
            <PhoneCall className="h-4 w-4 text-[#008069]" />
            Human Escalations ({escalations.filter((e) => e.status === "open").length} open)
          </div>
          {escalations.length === 0 ? (
            <div className="py-6 text-center text-xs text-[#667781]">
              No callback requests yet.
            </div>
          ) : (
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {escalations.map((e) => (
                <div
                  key={e.id}
                  className="rounded-xl border border-[#e9edef] bg-[#f8fafc] p-3 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-semibold text-[#111b21]">
                        {e.contact_name || e.workspace_short} · {e.reason}
                      </div>
                      {e.contact_channel && (
                        <div className="text-[11px] text-[#008069]">{e.contact_channel}</div>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => toggleStatus(e)}
                      className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                        e.status === "open"
                          ? "bg-amber-100 text-amber-800 hover:bg-emerald-100 hover:text-emerald-800"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      {e.status === "open" ? "Mark Resolved" : "Resolved"}
                    </button>
                  </div>
                  {e.summary_text && (
                    <p className="mt-1.5 text-[11px] leading-snug text-[#54656f]">
                      {e.summary_text}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Row 3: 1-Line Embed Widget Snippet */}
      <div className="rounded-2xl border border-[#e9edef] bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex items-center gap-2 text-xs font-semibold text-[#111b21]">
            <Code2 className="h-4 w-4 text-[#008069]" />
            Drop-In Website Widget
          </div>
          <button
            type="button"
            onClick={copySnippet}
            className="inline-flex items-center gap-1 rounded-full border border-[#d1d7db] px-3 py-1 text-[11px] font-medium text-[#111b21] hover:border-[#008069]"
          >
            <Copy className="h-3 w-3" />
            {copied ? "Copied!" : "Copy snippet"}
          </button>
        </div>
        <pre className="mt-2 overflow-x-auto rounded-lg bg-[#0f172a] p-3 font-mono text-[11px] text-emerald-300">
          {EMBED_SNIPPET}
        </pre>
      </div>
    </div>
  );
}

function ScoreTile({ label, val }: { label: string; val: number }) {
  const color =
    val >= 90 ? "text-emerald-700" : val >= 75 ? "text-amber-700" : "text-red-700";
  return (
    <div className="rounded-xl border border-[#e9edef] bg-[#f8fafc] p-3">
      <div className="text-[11px] text-[#667781]">{label}</div>
      <div className={`mt-1 text-2xl font-bold ${color}`}>{val}%</div>
    </div>
  );
}
