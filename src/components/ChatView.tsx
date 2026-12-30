"use client";

import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Coins,
  FileText,
  Frown,
  Loader2,
  Meh,
  Menu,
  MessageSquarePlus,
  Paperclip,
  Send,
  Smile,
  Trash2,
  X,
} from "lucide-react";
import {
  deleteConversation,
  formatCost,
  formatTime,
  getConversation,
  listConversations,
  sendChatMessage,
  submitFeedback,
  uploadResume,
} from "@/lib/api";
import type {
  ChatMessage,
  ConversationSummary,
  FeedbackRating,
} from "@/types/app";
import { JobCards } from "./JobCards";
import { MessageText } from "./MessageText";

const QUICK_PROMPTS = [
  "What programs does Alumnx offer and what are the fees?",
  "Who is Vijender Pochampally?",
  "Explain the 6-week AI FDE Accelerator curriculum",
  "Find recent AI Engineer jobs",
  "What is the weather in Mumbai today?",
];

export function ChatView() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [activeSummary, setActiveSummary] = useState<ConversationSummary | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loadingList, setLoadingList] = useState(true);
  const [loadingChat, setLoadingChat] = useState(false);
  const [sending, setSending] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [expandedCostId, setExpandedCostId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    refreshConversations();
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending, uploading]);

  async function refreshConversations(selectId?: string | null) {
    try {
      setLoadingList(true);
      const list = await listConversations();
      setConversations(list);
      if (selectId) {
        const found = list.find((c) => c.id === selectId) || null;
        setActiveSummary(found);
      } else if (activeId) {
        setActiveSummary(list.find((c) => c.id === activeId) || null);
      }
    } catch {
      // ignore initial offline error cleanly
    } finally {
      setLoadingList(false);
    }
  }

  async function openConversation(id: string) {
    setSidebarOpen(false);
    setError("");
    setActiveId(id);
    setLoadingChat(true);
    try {
      const data = await getConversation(id);
      setActiveSummary(data.conversation);
      setMessages(data.messages || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load chat.");
    } finally {
      setLoadingChat(false);
    }
  }

  function startNewChat() {
    setSidebarOpen(false);
    setActiveId(null);
    setActiveSummary(null);
    setMessages([]);
    setError("");
  }

  async function handleDelete(e: React.MouseEvent, id: string) {
    e.stopPropagation();
    try {
      await deleteConversation(id);
      if (activeId === id) {
        startNewChat();
      }
      await refreshConversations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete chat.");
    }
  }

  async function handleSend(textOverride?: string) {
    const text = (textOverride ?? input).trim();
    if (!text || sending || uploading) return;
    setError("");
    if (!textOverride) setInput("");
    setSending(true);
    try {
      const res = await sendChatMessage(text, activeId);
      setActiveId(res.conversation_id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      await refreshConversations(res.conversation_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message.");
    } finally {
      setSending(false);
    }
  }

  async function handleResumeSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setError("");
    setUploading(true);
    try {
      const res = await uploadResume(file, activeId);
      setActiveId(res.conversation_id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      await refreshConversations(res.conversation_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Resume upload failed.");
    } finally {
      setUploading(false);
    }
  }

  async function handleFeedback(messageId: string, rating: FeedbackRating) {
    try {
      await submitFeedback(messageId, rating);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === messageId ? { ...m, human_feedback: rating } : m
        )
      );
    } catch {
      setError("Could not save feedback. Please try again.");
    }
  }

  return (
    <div className="flex h-[calc(100vh-3.5rem)] w-full overflow-hidden bg-[#f0f2f5]">
      {/* Mobile backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-20 bg-black/30 md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Sidebar: WhatsApp chat list */}
      <aside
        className={`fixed inset-y-14 left-0 z-30 flex w-72 flex-col border-r border-[#d1d7db] bg-white transition-transform md:static md:inset-auto md:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[#e9edef] bg-[#f0f2f5] px-3">
          <div className="text-sm font-semibold text-[#111b21]">Chats</div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={startNewChat}
              className="inline-flex items-center gap-1 rounded-full bg-[#008069] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#006e5a]"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              New
            </button>
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              className="rounded-full p-1 text-[#54656f] hover:bg-black/5 md:hidden"
              aria-label="Close sidebar"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto">
          {loadingList ? (
            <div className="flex items-center justify-center p-6 text-xs text-[#667781]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Loading history...
            </div>
          ) : conversations.length === 0 ? (
            <div className="p-5 text-center text-xs leading-relaxed text-[#667781]">
              No chats yet in this private workspace. Ask a question or upload a resume to start!
            </div>
          ) : (
            conversations.map((c) => {
              const active = c.id === activeId;
              return (
                <div
                  key={c.id}
                  onClick={() => openConversation(c.id)}
                  className={`group flex cursor-pointer items-center justify-between border-b border-[#f0f2f5] px-3 py-3 transition ${
                    active ? "bg-[#f0f2f5]" : "hover:bg-[#f5f6f6]"
                  }`}
                >
                  <div className="min-w-0 flex-1 pr-2">
                    <div className="truncate text-[13px] font-medium text-[#111b21]">
                      {c.title}
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 text-[11px] text-[#667781]">
                      <span>{c.message_count} msgs</span>
                      <span>•</span>
                      <span>{c.total_tokens_in + c.total_tokens_out} tok</span>
                      <span>•</span>
                      <span>{formatCost(c.total_cost_usd)}</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => handleDelete(e, c.id)}
                    className="rounded p-1 text-[#8696a0] opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                    title="Delete chat"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>

        <div className="border-t border-[#e9edef] bg-[#f8fafc] px-3 py-2 text-[10px] leading-snug text-[#667781]">
          History is isolated per browser workspace. Resumes are parsed in memory and never stored as raw files.
        </div>
      </aside>

      {/* Main Chat Pane */}
      <section className="flex min-w-0 flex-1 flex-col">
        {/* Chat Sub-header */}
        <div className="flex h-14 items-center justify-between border-b border-[#d1d7db] bg-[#f0f2f5] px-4">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-full p-1.5 text-[#54656f] hover:bg-black/5 md:hidden"
              aria-label="Open chats"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#008069] text-sm font-bold text-white">
              A
            </div>
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold text-[#111b21]">
                {activeSummary ? activeSummary.title : "Alumnx AI Assistant"}
              </div>
              <div className="truncate text-[11px] text-[#54656f]">
                Online • Grounded Knowledge Base + Read-Only Jobs MCP
              </div>
            </div>
          </div>

          {activeSummary && (
            <div className="hidden items-center gap-2 rounded-full bg-white px-3 py-1 text-[11px] text-[#3b4a54] shadow-sm sm:flex">
              <Coins className="h-3.5 w-3.5 text-[#008069]" />
              <span>
                {activeSummary.total_tokens_in + activeSummary.total_tokens_out} tok
              </span>
              <span className="text-[#cbd5e1]">|</span>
              <span className="font-semibold text-[#008069]">
                {formatCost(activeSummary.total_cost_usd)}
              </span>
            </div>
          )}
        </div>

        {/* Messages Canvas */}
        <div className="wa-chat-bg flex-1 overflow-y-auto px-4 py-4 md:px-10">
          {loadingChat ? (
            <div className="flex h-full items-center justify-center text-sm text-[#54656f]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Loading messages...
            </div>
          ) : messages.length === 0 ? (
            <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center text-center">
              <div className="rounded-2xl border border-[#e9edef] bg-white px-6 py-5 shadow-sm">
                <div className="mx-auto mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-[#d9fdd3] text-[#008069]">
                  <FileText className="h-5 w-5" />
                </div>
                <h2 className="text-base font-semibold text-[#111b21]">
                  Ask Alumnx AI Labs Anything
                </h2>
                <p className="mt-1 text-xs leading-relaxed text-[#54656f]">
                  Answers strictly from the Alumnx overview PDF with citations,
                  tracks tokens &amp; cost per step, and matches uploaded PDF/DOCX
                  resumes to live jobs via read-only MCP.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {QUICK_PROMPTS.map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => handleSend(q)}
                      className="rounded-full border border-[#d1d7db] bg-[#f8fafc] px-3 py-1.5 text-left text-[11.5px] font-medium text-[#111b21] transition hover:border-[#008069] hover:bg-[#d9fdd3]/40"
                    >
                      {q}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-[#008069] px-4 py-2 text-xs font-medium text-white shadow-sm transition hover:bg-[#006e5a]"
                >
                  <Paperclip className="h-3.5 w-3.5" />
                  Upload Resume (PDF or DOCX)
                </button>
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-4xl space-y-3">
              {messages.map((m) => {
                const isUser = m.role === "user";
                const costOpen = expandedCostId === m.id;
                return (
                  <div
                    key={m.id}
                    className={`flex ${isUser ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`max-w-[90%] rounded-xl px-3.5 py-2.5 shadow-sm sm:max-w-[82%] ${
                        isUser
                          ? "rounded-tr-none bg-[#d9fdd3]"
                          : "rounded-tl-none border border-[#e9edef] bg-white"
                      }`}
                    >
                      <MessageText text={m.content} />

                      {/* Resume summary chips */}
                      {!isUser && m.resume_summary?.skills && m.resume_summary.skills.length > 0 && (
                        <div className="mt-2 rounded-lg border border-[#e9edef] bg-[#f8fafc] p-2.5">
                          <div className="text-[11px] font-semibold text-[#111b21]">
                            Extracted Profile ({m.resume_summary.file_type},{" "}
                            {m.resume_summary.experience_years} yrs exp)
                          </div>
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {m.resume_summary.skills.map((sk) => (
                              <span
                                key={sk}
                                className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-[#3b4a54] ring-1 ring-[#d1d7db]"
                              >
                                {sk}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      {/* Job cards */}
                      {!isUser && m.jobs && m.jobs.length > 0 && (
                        <JobCards jobs={m.jobs} />
                      )}

                      {/* Grounding / Refusal / Sources */}
                      {!isUser && (m.sources?.length > 0 || m.refused) && (
                        <div className="mt-2 flex flex-wrap items-center gap-1.5">
                          {m.refused ? (
                            <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800 ring-1 ring-amber-200">
                              Out of Knowledge Base (Refused)
                            </span>
                          ) : (
                            m.sources.slice(0, 3).map((s, idx) => (
                              <span
                                key={idx}
                                className="rounded-full bg-[#f0f2f5] px-2 py-0.5 text-[10px] text-[#54656f]"
                              >
                                {s.section}
                                {s.page_start ? ` (p.${s.page_start})` : ""}
                              </span>
                            ))
                          )}
                        </div>
                      )}

                      {/* Assistant footer: Feedback + Cost drawer + Timestamp */}
                      {!isUser ? (
                        <div className="mt-2.5 border-t border-[#f0f2f5] pt-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            {/* Feedback buttons */}
                            <div className="flex items-center gap-1">
                              {(
                                [
                                  { key: "happy", label: "Happy", Icon: Smile },
                                  { key: "neutral", label: "Neutral", Icon: Meh },
                                  { key: "not_happy", label: "Not happy", Icon: Frown },
                                ] as const
                              ).map(({ key, label, Icon }) => {
                                const selected = m.human_feedback === key;
                                return (
                                  <button
                                    key={key}
                                    type="button"
                                    onClick={() => handleFeedback(m.id, key)}
                                    title={`Mark as ${label}`}
                                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10.5px] font-medium transition ${
                                      selected
                                        ? key === "happy"
                                          ? "bg-emerald-100 text-emerald-800 ring-1 ring-emerald-300"
                                          : key === "neutral"
                                          ? "bg-amber-100 text-amber-800 ring-1 ring-amber-300"
                                          : "bg-red-100 text-red-800 ring-1 ring-red-300"
                                        : "bg-[#f8fafc] text-[#667781] hover:bg-[#e9edef]"
                                    }`}
                                  >
                                    <Icon className="h-3 w-3" />
                                    {label}
                                  </button>
                                );
                              })}
                              {m.human_feedback ? (
                                <span className="ml-1 text-[9.5px] font-semibold text-emerald-700">
                                  Human
                                </span>
                              ) : m.ai_sentiment ? (
                                <span className="ml-1 text-[9.5px] text-[#667781]">
                                  AI: {m.ai_sentiment.sentiment}
                                </span>
                              ) : null}
                            </div>

                            {/* Token & cost toggle + time */}
                            <div className="flex items-center gap-2 text-[10px] text-[#667781]">
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedCostId(costOpen ? null : m.id)
                                }
                                className="inline-flex items-center gap-1 rounded bg-[#f0f2f5] px-1.5 py-0.5 font-medium text-[#54656f] hover:bg-[#e9edef]"
                              >
                                <Coins className="h-2.5 w-2.5 text-[#008069]" />
                                {m.tokens_in + m.tokens_out} tok • {formatCost(m.cost_usd)}
                                {costOpen ? (
                                  <ChevronUp className="h-2.5 w-2.5" />
                                ) : (
                                  <ChevronDown className="h-2.5 w-2.5" />
                                )}
                              </button>
                              <span>{formatTime(m.created_at)}</span>
                            </div>
                          </div>

                          {costOpen && (
                            <div className="mt-2 rounded-lg border border-[#e9edef] bg-[#f8fafc] p-2 text-[10.5px] text-[#3b4a54]">
                              <div className="flex flex-wrap gap-x-4 gap-y-1 font-medium">
                                <span>In: {m.tokens_in} tok</span>
                                <span>Out: {m.tokens_out} tok</span>
                                <span>Est. Cost: {formatCost(m.cost_usd)} (₹{m.cost_inr.toFixed(4)})</span>
                                <span>Latency: {m.latency_ms} ms</span>
                                <span>Category: {m.category || "General"}</span>
                              </div>
                              {m.usage_breakdown?.length > 0 && (
                                <div className="mt-1.5 space-y-0.5 border-t border-[#e9edef] pt-1 text-[10px] text-[#54656f]">
                                  {m.usage_breakdown.map((u, i) => (
                                    <div key={i} className="flex justify-between gap-2">
                                      <span>
                                        {u.stage} ({u.model})
                                      </span>
                                      <span>
                                        {u.tokens_in}/{u.tokens_out} tok • {formatCost(u.cost_usd)}
                                      </span>
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>
                          )}
                        </div>
                      ) : (
                        <div className="mt-1 text-right text-[10px] text-[#54656f]">
                          {formatTime(m.created_at)}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

              {(sending || uploading) && (
                <div className="flex justify-start">
                  <div className="inline-flex items-center gap-2 rounded-xl rounded-tl-none border border-[#e9edef] bg-white px-4 py-2.5 text-xs text-[#54656f] shadow-sm">
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-[#008069]" />
                    {uploading
                      ? "Parsing resume & ranking Alumnx MCP jobs..."
                      : "Searching Alumnx Knowledge Base..."}
                  </div>
                </div>
              )}
              <div ref={endRef} />
            </div>
          )}
        </div>

        {/* Error banner */}
        {error && (
          <div className="flex items-center justify-between border-t border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">
            <span>{error}</span>
            <button type="button" onClick={() => setError("")}>
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {/* WhatsApp Light Mode Composer */}
        <div className="flex items-center gap-2 border-t border-[#d1d7db] bg-[#f0f2f5] px-3 py-2.5 md:px-6">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            className="hidden"
            onChange={handleResumeSelected}
          />
          <button
            type="button"
            disabled={sending || uploading}
            onClick={() => fileInputRef.current?.click()}
            title="Upload PDF or DOCX resume for job matching"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-[#54656f] transition hover:bg-black/5 disabled:opacity-50"
          >
            <Paperclip className="h-5 w-5" />
          </button>

          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder="Ask about Alumnx programs, fees, jobs, or attach a PDF/DOCX resume..."
            className="h-10 flex-1 rounded-full border border-[#e9edef] bg-white px-4 text-[13.5px] text-[#111b21] outline-none placeholder:text-[#8696a0] focus:border-[#008069]"
            disabled={sending || uploading}
          />

          <button
            type="button"
            onClick={() => handleSend()}
            disabled={!input.trim() || sending || uploading}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#008069] text-white transition hover:bg-[#006e5a] disabled:opacity-40"
            aria-label="Send message"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
      </section>
    </div>
  );
}
