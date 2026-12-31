"use client";

import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Bot,
  Clock,
  Coins,
  FileText,
  Loader2,
  MessageSquare,
  Search,
  UserCheck,
  Users,
} from "lucide-react";
import {
  fetchAdminConversationDetail,
  fetchAdminSessions,
  formatCost,
  formatShortTimestamp,
  formatTime,
} from "@/lib/api";
import type { AdminConversationDetail, AdminSession } from "@/types/app";
import { JobCards } from "./JobCards";
import { MessageText } from "./MessageText";

type MobilePane = "sessions" | "chats" | "detail";

export function SessionInspector({
  initialChatId,
  initialWorkspaceId,
}: {
  initialChatId?: string | null;
  initialWorkspaceId?: string | null;
}) {
  const [sessions, setSessions] = useState<AdminSession[]>([]);
  const [selectedWs, setSelectedWs] = useState<string | null>(null);
  const [selectedChatId, setSelectedChatId] = useState<string | null>(initialChatId || null);
  const [detail, setDetail] = useState<AdminConversationDetail | null>(null);
  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [mobilePane, setMobilePane] = useState<MobilePane>(
    initialChatId ? "detail" : "sessions"
  );

  useEffect(() => {
    let active = true;
    async function load() {
      setLoadingSessions(true);
      setError("");
      try {
        const res = await fetchAdminSessions();
        if (!active) return;
        setSessions(res.sessions || []);
        if (initialChatId) {
          const owner = res.sessions.find((s) =>
            s.chats.some((c) => c.id === initialChatId)
          );
          if (owner) {
            setSelectedWs(owner.workspace_id);
            setSelectedChatId(initialChatId);
            setMobilePane("detail");
            return;
          }
        }
        if (initialWorkspaceId) {
          const target = res.sessions.find((s) => s.workspace_id === initialWorkspaceId);
          if (target) {
            setSelectedWs(target.workspace_id);
            setSelectedChatId(target.chats[0]?.id || null);
            setMobilePane("chats");
            return;
          }
        }
        if (res.sessions.length > 0) {
          setSelectedWs(res.sessions[0].workspace_id);
          if (res.sessions[0].chats.length > 0) {
            setSelectedChatId(res.sessions[0].chats[0].id);
          }
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load sessions");
      } finally {
        if (active) setLoadingSessions(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [initialChatId]);

  useEffect(() => {
    if (!selectedChatId) {
      setDetail(null);
      return;
    }
    let active = true;
    async function loadDetail() {
      setLoadingDetail(true);
      try {
        const res = await fetchAdminConversationDetail(selectedChatId!);
        if (active) setDetail(res);
      } catch {
        if (active) setDetail(null);
      } finally {
        if (active) setLoadingDetail(false);
      }
    }
    loadDetail();
    return () => {
      active = false;
    };
  }, [selectedChatId]);

  const filteredSessions = sessions.filter((s) => {
    const q = search.trim().toLowerCase();
    if (!q) return true;
    return (
      s.label.toLowerCase().includes(q) ||
      s.short_id.toLowerCase().includes(q) ||
      s.chats.some((c) => c.title.toLowerCase().includes(q))
    );
  });

  const activeSession =
    sessions.find((s) => s.workspace_id === selectedWs) || null;

  if (loadingSessions) {
    return (
      <div className="flex min-h-0 flex-1 items-center justify-center rounded-2xl border border-[#e9edef] bg-white text-sm text-[#54656f]">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#008069]" />
        Loading browser sessions...
      </div>
    );
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-700">
        {error}
      </div>
    );
  }

  if (sessions.length === 0) {
    return (
      <div className="flex min-h-0 flex-1 items-center justify-center rounded-2xl border border-[#e9edef] bg-white p-10 text-center text-sm text-[#667781]">
        No browser sessions recorded yet. Start a chat to inspect messages, token usage, and sentiment here.
      </div>
    );
  }

  return (
    <div className="grid h-full min-h-0 flex-1 grid-cols-1 overflow-hidden rounded-2xl border border-[#d1d7db] bg-white shadow-sm lg:grid-cols-12">
      {/* Column 1: Browser Sessions (Workspaces) */}
      <div
        className={`min-h-0 flex-col border-[#e9edef] lg:col-span-3 lg:flex lg:border-r ${
          mobilePane === "sessions" ? "flex h-full" : "hidden"
        }`}
      >
        <div className="shrink-0 border-b border-[#e9edef] bg-[#f0f2f5] p-3">
          <div className="flex items-center justify-between text-xs font-semibold text-[#111b21]">
            <span className="inline-flex items-center gap-1.5">
              <Users className="h-3.5 w-3.5 text-[#008069]" />
              Browser Sessions ({sessions.length})
            </span>
          </div>
          <div className="relative mt-2">
            <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-[#8696a0]" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search visitor or chat..."
              className="h-7 w-full rounded-full border border-[#e9edef] bg-white pl-8 pr-3 text-[11.5px] outline-none focus:border-[#008069]"
            />
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {filteredSessions.map((s) => {
            const active = s.workspace_id === selectedWs;
            return (
              <div
                key={s.workspace_id}
                onClick={() => {
                  setSelectedWs(s.workspace_id);
                  setSelectedChatId(s.chats[0]?.id || null);
                  setMobilePane("chats");
                }}
                className={`cursor-pointer border-b border-[#f0f2f5] px-3 py-3 transition ${
                  active ? "border-l-4 border-l-[#008069] bg-[#e7f8f3]" : "hover:bg-[#f8fafc]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12.5px] font-semibold text-[#111b21]">
                    {s.label}
                  </span>
                  <span className="shrink-0 text-[10px] text-[#667781]">
                    {formatShortTimestamp(s.last_active_at)}
                  </span>
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-[#8696a0]">
                  {s.short_id}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10.5px] text-[#54656f]">
                  <span>{s.total_chats} chats</span>
                  <span>•</span>
                  <span>{(s.total_tokens_in + s.total_tokens_out).toLocaleString()} tok</span>
                  <span>•</span>
                  <span className="font-semibold text-[#008069]">
                    {formatCost(s.total_cost_usd)}
                  </span>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1">
                  {s.active_chats > 0 && (
                    <span className="rounded-full bg-emerald-50 px-1.5 py-0.5 text-[9.5px] font-medium text-emerald-700">
                      {s.active_chats} active
                    </span>
                  )}
                  {s.cleared_chats > 0 && (
                    <span className="rounded-full bg-slate-100 px-1.5 py-0.5 text-[9.5px] font-medium text-slate-600">
                      {s.cleared_chats} cleared
                    </span>
                  )}
                  {s.resume_count > 0 && (
                    <span className="rounded-full bg-violet-50 px-1.5 py-0.5 text-[9.5px] font-medium text-violet-700">
                      {s.resume_count} resume
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Column 2: Individual Chats inside Selected Browser Session */}
      <div
        className={`min-h-0 flex-col border-[#e9edef] lg:col-span-3 lg:flex lg:border-r ${
          mobilePane === "chats" ? "flex h-full" : "hidden"
        }`}
      >
        <div className="shrink-0 border-b border-[#e9edef] bg-[#f8fafc] px-3 py-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobilePane("sessions")}
              className="inline-flex items-center rounded-full p-1 text-[#54656f] hover:bg-black/5 lg:hidden"
              aria-label="Back to sessions"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-[#111b21]">
                {activeSession ? `${activeSession.label} Chats` : "Chats"}
              </div>
              {activeSession && (
                <div className="mt-0.5 text-[10.5px] text-[#667781]">
                  Total: {formatCost(activeSession.total_cost_usd)} (₹
                  {activeSession.total_cost_inr.toFixed(4)})
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {!activeSession ? (
            <div className="p-4 text-xs text-[#667781]">Select a visitor session.</div>
          ) : (
            activeSession.chats.map((c) => {
              const selected = c.id === selectedChatId;
              return (
                <div
                  key={c.id}
                  onClick={() => {
                    setSelectedChatId(c.id);
                    setMobilePane("detail");
                  }}
                  className={`cursor-pointer border-b border-[#f0f2f5] px-3 py-3 transition ${
                    selected ? "border-l-4 border-l-[#0284c7] bg-[#f0f2f5]" : "hover:bg-[#f8fafc]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="line-clamp-1 flex-1 text-[12.5px] font-medium text-[#111b21]">
                      {c.title}
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {c.has_resume && (
                        <FileText className="h-3.5 w-3.5 text-violet-600" />
                      )}
                      <span className="text-[10px] text-[#667781]">
                        {formatShortTimestamp(c.updated_at || c.created_at)}
                      </span>
                    </div>
                  </div>
                  <div className="mt-1 flex flex-wrap items-center gap-x-2 text-[10.5px] text-[#667781]">
                    <span>{c.message_count} msgs</span>
                    <span>•</span>
                    <span>{(c.tokens_in + c.tokens_out).toLocaleString()} tok</span>
                    <span>•</span>
                    <span className="font-semibold text-[#008069]">
                      {formatCost(c.cost_usd)}
                    </span>
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-1">
                    <span
                      className={`rounded-full px-1.5 py-0.5 text-[9.5px] font-semibold ${
                        c.feedback_source === "Human Provided"
                          ? "bg-emerald-100 text-emerald-800"
                          : c.feedback_source === "AI Evaluated"
                          ? "bg-sky-100 text-sky-800"
                          : c.feedback_source.startsWith("Mixed")
                          ? "bg-violet-100 text-violet-800"
                          : "bg-slate-100 text-slate-600"
                      }`}
                    >
                      {c.feedback_source === "Human Provided"
                        ? `Human: ${c.sentiment.replace("_", " ")}`
                        : c.feedback_source === "AI Evaluated"
                        ? `AI: ${c.sentiment.replace("_", " ")}`
                        : c.feedback_source}
                    </span>
                    {c.is_deleted && (
                      <span className="rounded-full bg-amber-50 px-1.5 py-0.5 text-[9.5px] font-medium text-amber-800 ring-1 ring-amber-200">
                        Cleared by user
                      </span>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Column 3: Fixed-height Message & Observability Inspector (only inner area scrolls!) */}
      <div
        className={`min-h-0 flex-col lg:col-span-6 lg:flex ${
          mobilePane === "detail" ? "flex h-full" : "hidden"
        }`}
      >
        <div className="shrink-0 border-b border-[#e9edef] bg-[#f0f2f5] px-4 py-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setMobilePane("chats")}
              className="inline-flex items-center rounded-full p-1 text-[#54656f] hover:bg-black/5 lg:hidden"
              aria-label="Back to chats"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
            {detail ? (
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="truncate text-sm font-semibold text-[#111b21]">
                    {detail.conversation.title}
                  </span>
                  {detail.conversation.is_deleted && (
                    <span className="shrink-0 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                      Cleared by user
                    </span>
                  )}
                </div>
                <div className="mt-0.5 flex flex-wrap gap-x-3 text-[10.5px] text-[#54656f]">
                  <span>ID: {detail.conversation.short_id}</span>
                  <span>
                    In: {detail.conversation.total_tokens_in.toLocaleString()} / Out:{" "}
                    {detail.conversation.total_tokens_out.toLocaleString()} tok
                  </span>
                  <span className="font-semibold text-[#008069]">
                    {formatCost(detail.conversation.total_cost_usd)} (₹
                    {detail.conversation.total_cost_inr.toFixed(4)})
                  </span>
                </div>
              </div>
            ) : (
              <div className="text-xs font-semibold text-[#54656f]">
                Select a chat to inspect every message &amp; token trace
              </div>
            )}
          </div>
        </div>

        <div className="wa-chat-bg min-h-0 flex-1 overflow-y-auto p-3 sm:p-4">
          {loadingDetail ? (
            <div className="flex h-full items-center justify-center text-xs text-[#54656f]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-[#008069]" />
              Loading full trace...
            </div>
          ) : !detail ? (
            <div className="flex h-full items-center justify-center text-xs text-[#54656f]">
              <MessageSquare className="mr-2 h-4 w-4" />
              Pick a chat from the middle column.
            </div>
          ) : (
            <div className="space-y-4">
              {/* Stage-wise summary strip for this chat */}
              {detail.usage_by_stage.length > 0 && (
                <div className="rounded-xl border border-[#e9edef] bg-white p-3 shadow-sm">
                  <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold text-[#111b21]">
                    <Coins className="h-3.5 w-3.5 text-[#008069]" />
                    Chat Usage Summary by Stage
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[420px] text-left text-[10.5px]">
                      <thead>
                        <tr className="border-b border-[#f0f2f5] text-[#667781]">
                          <th className="py-1 pr-2">Stage</th>
                          <th className="py-1 pr-2">Model</th>
                          <th className="py-1 pr-2">In / Out</th>
                          <th className="py-1 pr-2">Cost (USD)</th>
                          <th className="py-1">Avg Latency</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#f8fafc]">
                        {detail.usage_by_stage.map((u, idx) => (
                          <tr key={idx}>
                            <td className="py-1 pr-2 font-medium text-[#111b21]">{u.stage}</td>
                            <td className="py-1 pr-2 text-[#54656f]">{u.model}</td>
                            <td className="py-1 pr-2">
                              {u.tokens_in} / {u.tokens_out}
                            </td>
                            <td className="py-1 pr-2 font-semibold text-[#008069]">
                              {formatCost(u.cost_usd)}
                            </td>
                            <td className="py-1 text-[#54656f]">{u.avg_latency_ms} ms</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* Option B: Rolling 10-Message Memory Summaries */}
              {detail.summaries && detail.summaries.length > 0 && (
                <div className="rounded-xl border border-blue-100 bg-blue-50/60 p-3 shadow-sm">
                  <div className="mb-1.5 text-[11px] font-semibold text-blue-900">
                    Rolling Memory Checkpoints (Every 10 Messages)
                  </div>
                  <div className="space-y-2">
                    {detail.summaries.map((s, idx) => (
                      <div
                        key={idx}
                        className="rounded-lg border border-blue-100 bg-white p-2.5 text-[10.5px] text-[#3b4a54]"
                      >
                        <div className="mb-1 flex flex-wrap items-center justify-between gap-2 text-[10px]">
                          <span className="font-semibold text-blue-800">
                            Messages {s.start_msg_index}–{s.end_msg_index}
                          </span>
                          <span className="text-[#667781]">
                            {s.model} · {s.tokens_in}/{s.tokens_out} tok · {formatCost(s.cost_usd)}
                          </span>
                        </div>
                        <MessageText text={s.summary_text} />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Every message inside the chat with full metadata */}
              {detail.messages.map((m) => {
                const isUser = m.role === "user";
                return (
                  <div
                    key={m.id}
                    className={`rounded-xl border p-3 shadow-sm ${
                      isUser
                        ? "ml-4 border-[#bceeb3] bg-[#d9fdd3] sm:ml-8"
                        : "mr-1 border-[#e9edef] bg-white sm:mr-4"
                    }`}
                  >
                    <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[10px]">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-bold uppercase tracking-wide text-[#3b4a54]">
                          {isUser ? "User" : "Assistant"}
                        </span>
                        {m.category && (
                          <span className="rounded-full bg-white/80 px-2 py-0.5 font-medium text-[#008069] ring-1 ring-[#008069]/20">
                            {m.category}
                          </span>
                        )}
                        {!isUser && m.refused && (
                          <span className="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-800">
                            Out-of-KB Refused
                          </span>
                        )}
                        {!isUser && m.grounded && !m.refused && (
                          <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                            Grounded
                          </span>
                        )}
                      </div>
                      <span className="inline-flex items-center gap-1 text-[#54656f]">
                        <Clock className="h-2.5 w-2.5" />
                        {formatTime(m.created_at)}
                      </span>
                    </div>

                    <MessageText text={m.content} />

                    {!isUser && m.resume_summary?.skills && m.resume_summary.skills.length > 0 && (
                      <div className="mt-2 rounded-lg border border-violet-100 bg-violet-50/50 p-2 text-[10.5px]">
                        <div className="font-semibold text-violet-900">
                          Resume Profile (Non-PII): {m.resume_summary.file_type} ·{" "}
                          {m.resume_summary.experience_years} yrs work exp ·{" "}
                          {m.resume_summary.total_candidates} MCP candidates
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {m.resume_summary.skills.map((sk) => (
                            <span
                              key={sk}
                              className="rounded bg-white px-1.5 py-0.5 text-[9.5px] font-medium text-violet-800 ring-1 ring-violet-200"
                            >
                              {sk}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {!isUser && m.jobs && m.jobs.length > 0 && (
                      <JobCards jobs={m.jobs} />
                    )}

                    {!isUser && (
                      <div className="mt-2.5 space-y-2 border-t border-[#f0f2f5] pt-2 text-[10.5px]">
                        <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                          <div className="flex items-center gap-1.5 rounded-lg bg-emerald-50/70 px-2.5 py-1.5 text-emerald-900">
                            <UserCheck className="h-3.5 w-3.5 shrink-0 text-emerald-700" />
                            <span>
                              <strong>Human Provided:</strong>{" "}
                              {m.human_feedback
                                ? m.human_feedback.replace("_", " ")
                                : "Not clicked"}
                            </span>
                          </div>
                          <div className="flex items-center gap-1.5 rounded-lg bg-sky-50/70 px-2.5 py-1.5 text-sky-900">
                            <Bot className="h-3.5 w-3.5 shrink-0 text-sky-700" />
                            <span>
                              <strong>AI Evaluated:</strong>{" "}
                              {m.ai_sentiment
                                ? `${m.ai_sentiment.sentiment.replace("_", " ")} (${Math.round(
                                    m.ai_sentiment.confidence * 100
                                  )}%) — ${m.ai_sentiment.reason}`
                                : "None"}
                            </span>
                          </div>
                        </div>

                        {m.sources?.length > 0 && (
                          <div className="rounded-lg bg-[#f8fafc] px-2.5 py-1.5 text-[#3b4a54]">
                            <span className="font-semibold">Retrieved Sources: </span>
                            {m.sources.map((s, idx) => (
                              <span key={idx}>
                                {idx > 0 ? " · " : ""}
                                {s.section}
                                {s.page_start ? ` (p.${s.page_start})` : ""}
                                {typeof s.bm25 === "number" ? ` [bm25:${s.bm25}]` : ""}
                              </span>
                            ))}
                          </div>
                        )}

                        <div className="rounded-lg bg-[#f8fafc] px-2.5 py-1.5">
                          <div className="flex flex-wrap gap-x-3 font-medium text-[#111b21]">
                            <span>In: {m.tokens_in} tok</span>
                            <span>Out: {m.tokens_out} tok</span>
                            <span className="text-[#008069]">
                              Cost: {formatCost(m.cost_usd)} (₹{m.cost_inr.toFixed(4)})
                            </span>
                            <span className="text-[#54656f]">Latency: {m.latency_ms} ms</span>
                          </div>
                          {m.usage_breakdown?.length > 0 && (
                            <div className="mt-1 space-y-0.5 text-[10px] text-[#54656f]">
                              {m.usage_breakdown.map((u, i) => (
                                <div key={i} className="flex justify-between gap-2">
                                  <span>
                                    {u.stage} ({u.model})
                                  </span>
                                  <span>
                                    {u.tokens_in}/{u.tokens_out} tok • {formatCost(u.cost_usd)} •{" "}
                                    {u.latency_ms ?? 0} ms
                                  </span>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
