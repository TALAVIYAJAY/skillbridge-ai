"use client";

import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Coins,
  FileText,
  Frown,
  Loader2,
  Meh,
  Menu,
  MessageSquarePlus,
  MoreVertical,
  Paperclip,
  PhoneCall,
  Send,
  Smile,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  clearAllConversations,
  createEscalation,
  deleteConversation,
  fetchKbChunk,
  fetchMyEscalations,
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

const ACTIVE_CHAT_KEY = "skillbridge_active_chat_id";

function saveActiveChatId(id: string | null) {
  if (typeof window === "undefined") return;
  try {
    if (id) window.sessionStorage.setItem(ACTIVE_CHAT_KEY, id);
    else window.sessionStorage.removeItem(ACTIVE_CHAT_KEY);
  } catch {
    // ignore storage errors
  }
}

function getSavedActiveChatId(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(ACTIVE_CHAT_KEY);
  } catch {
    return null;
  }
}

function formatChatTimestamp(iso?: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const startOfThatDay = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((startOfToday - startOfThatDay) / 86_400_000);
  if (diffDays === 0) {
    return d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }
  if (diffDays === 1) {
    return "Yesterday";
  }
  return d.toLocaleDateString([], { day: "numeric", month: "short" });
}

type ConfirmAction =
  | { type: "delete_one"; id: string; title: string }
  | { type: "clear_all" }
  | null;

export function ChatView() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [activeSummary, setActiveSummary] = useState<ConversationSummary | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loadingList, setLoadingList] = useState(true);
  const [loadingChat, setLoadingChat] = useState(false);
  const [restoringCheck, setRestoringCheck] = useState(true);
  const [sending, setSending] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [expandedCostId, setExpandedCostId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [sidebarMenuOpen, setSidebarMenuOpen] = useState(false);
  const [chatMenuOpen, setChatMenuOpen] = useState(false);
  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [busyConfirm, setBusyConfirm] = useState(false);
  const [sourceModal, setSourceModal] = useState<{
    section: string;
    page_start: number;
    page_end: number;
    content: string;
    source?: string;
  } | null>(null);
  const [escalateOpen, setEscalateOpen] = useState(false);
  const [escName, setEscName] = useState("");
  const [escChannel, setEscChannel] = useState("");
  const [escReason, setEscReason] = useState("Want to speak with the Alumnx team");
  const [escBusy, setEscBusy] = useState(false);
  const [escDone, setEscDone] = useState(false);
  const [promptsOpen, setPromptsOpen] = useState(false);
  const [pendingUserText, setPendingUserText] = useState<string | null>(null);
  const [callbacksOpen, setCallbacksOpen] = useState(false);
  const [myCallbacks, setMyCallbacks] = useState<
    {
      id: number;
      conversation_id: string;
      chat_title?: string;
      reason: string;
      contact_name?: string;
      contact_channel?: string;
      summary_text?: string;
      status: "open" | "resolved";
      created_at: string;
    }[]
  >([]);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  async function refreshMyCallbacks() {
    try {
      const res = await fetchMyEscalations();
      setMyCallbacks(res.escalations || []);
    } catch {
      // ignore cleanly
    }
  }

  useEffect(() => {
    const savedId = getSavedActiveChatId();
    void refreshMyCallbacks();
    if (savedId) {
      // Restore saved chat immediately in parallel with sidebar list (no New Chat flash!)
      setLoadingChat(true);
      setRestoringCheck(false);
      void refreshConversations();
      void openConversation(savedId).then((ok) => {
        if (!ok) saveActiveChatId(null);
      });
    } else {
      setRestoringCheck(false);
      void refreshConversations();
    }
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
        setActiveSummary(list.find((c) => c.id === selectId) || null);
      } else if (activeId) {
        setActiveSummary(list.find((c) => c.id === activeId) || null);
      }
    } catch {
      // ignore initial load error cleanly
    } finally {
      setLoadingList(false);
    }
  }

  async function openConversation(id: string): Promise<boolean> {
    setSidebarOpen(false);
    setChatMenuOpen(false);
    setError("");
    setActiveId(id);
    saveActiveChatId(id);
    setLoadingChat(true);
    try {
      const data = await getConversation(id);
      setActiveSummary(data.conversation);
      setMessages(data.messages || []);
      return true;
    } catch (err) {
      setActiveId(null);
      setActiveSummary(null);
      setMessages([]);
      setError(err instanceof Error ? err.message : "Could not load chat.");
      return false;
    } finally {
      setLoadingChat(false);
    }
  }

  function startNewChat() {
    setSidebarOpen(false);
    setSidebarMenuOpen(false);
    setChatMenuOpen(false);
    setActiveId(null);
    saveActiveChatId(null);
    setActiveSummary(null);
    setMessages([]);
    setError("");
  }

  async function runConfirmedAction() {
    if (!confirmAction) return;
    setBusyConfirm(true);
    setError("");
    try {
      if (confirmAction.type === "delete_one") {
        await deleteConversation(confirmAction.id);
        if (activeId === confirmAction.id) startNewChat();
        await refreshConversations();
      } else if (confirmAction.type === "clear_all") {
        await clearAllConversations();
        startNewChat();
        setConversations([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.");
    } finally {
      setBusyConfirm(false);
      setConfirmAction(null);
    }
  }

  async function handleSend(textOverride?: string) {
    const text = (textOverride ?? input).trim();
    if (!text || sending || uploading) return;
    setError("");
    if (!textOverride) setInput("");
    setSending(true);
    setPendingUserText(text);
    try {
      const res = await sendChatMessage(text, activeId);
      setActiveId(res.conversation_id);
      saveActiveChatId(res.conversation_id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      await refreshConversations(res.conversation_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send message.");
    } finally {
      setPendingUserText(null);
      setSending(false);
    }
  }

  async function handleResumeSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setError("");
    setUploading(true);
    setPendingUserText(`Uploaded resume: ${file.name}`);
    try {
      const res = await uploadResume(file, activeId);
      setActiveId(res.conversation_id);
      saveActiveChatId(res.conversation_id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      await refreshConversations(res.conversation_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Resume upload failed.");
    } finally {
      setPendingUserText(null);
      setUploading(false);
    }
  }

  async function openSourceExcerpt(chunkId?: string, fallbackSection?: string) {
    if (!chunkId) return;
    try {
      const ch = await fetchKbChunk(chunkId);
      setSourceModal(ch);
    } catch {
      setError(`Could not load excerpt for ${fallbackSection || chunkId}`);
    }
  }

  async function handleEscalateSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!activeId) return;
    setEscBusy(true);
    try {
      await createEscalation({
        conversation_id: activeId,
        reason: escReason.trim() || "Request callback",
        contact_name: escName.trim(),
        contact_channel: escChannel.trim(),
      });
      await refreshMyCallbacks();
      setEscDone(true);
      setTimeout(() => {
        setEscalateOpen(false);
        setEscDone(false);
        setEscName("");
        setEscChannel("");
      }, 1400);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit callback request.");
    } finally {
      setEscBusy(false);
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
    <div
      className="flex h-[calc(100vh-3.5rem)] w-full overflow-hidden bg-[#f0f2f5]"
      onClick={() => {
        if (sidebarMenuOpen) setSidebarMenuOpen(false);
        if (chatMenuOpen) setChatMenuOpen(false);
        if (promptsOpen) setPromptsOpen(false);
      }}
    >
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
        <div className="relative flex h-14 items-center justify-between border-b border-[#e9edef] bg-[#f0f2f5] px-3">
          <div className="flex items-center gap-2">
            <div className="text-sm font-semibold text-[#111b21]">Chats</div>
            {myCallbacks.length > 0 && (
              <button
                type="button"
                onClick={() => {
                  void refreshMyCallbacks();
                  setCallbacksOpen(true);
                }}
                className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800 ring-1 ring-amber-200 transition hover:bg-amber-100"
                title="View callback requests from this browser"
              >
                <PhoneCall className="h-2.5 w-2.5" />
                {myCallbacks.length}
              </button>
            )}
          </div>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={startNewChat}
              className="inline-flex items-center gap-1 rounded-full bg-[#008069] px-3 py-1.5 text-xs font-medium text-white transition hover:bg-[#006e5a]"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" />
              New
            </button>

            {/* WhatsApp-style sidebar settings menu */}
            <div className="relative" onClick={(e) => e.stopPropagation()}>
              <button
                type="button"
                onClick={() => setSidebarMenuOpen((v) => !v)}
                className="rounded-full p-1.5 text-[#54656f] transition hover:bg-black/5"
                title="Chat options"
                aria-label="Chat options"
              >
                <MoreVertical className="h-4 w-4" />
              </button>
              {sidebarMenuOpen && (
                <div className="absolute right-0 top-9 z-40 w-52 rounded-xl border border-[#e9edef] bg-white py-1.5 shadow-lg">
                  <button
                    type="button"
                    onClick={startNewChat}
                    className="flex w-full items-center gap-2.5 px-3.5 py-2 text-left text-xs text-[#111b21] hover:bg-[#f5f6f6]"
                  >
                    <MessageSquarePlus className="h-3.5 w-3.5 text-[#54656f]" />
                    New chat
                  </button>
                  <button
                    type="button"
                    disabled={conversations.length === 0}
                    onClick={() => {
                      setSidebarMenuOpen(false);
                      setConfirmAction({ type: "clear_all" });
                    }}
                    className="flex w-full items-center gap-2.5 px-3.5 py-2 text-left text-xs text-red-600 hover:bg-red-50 disabled:opacity-40"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Clear all chats
                  </button>
                </div>
              )}
            </div>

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
            <div className="p-5 text-center text-xs text-[#667781]">
              No chats yet.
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
                    <div className="flex items-center justify-between gap-2">
                      <div className="truncate text-[13px] font-medium text-[#111b21]">
                        {c.title}
                      </div>
                      <span className="shrink-0 text-[10.5px] text-[#667781]">
                        {formatChatTimestamp(c.updated_at || c.created_at)}
                      </span>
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
                    onClick={(e) => {
                      e.stopPropagation();
                      setConfirmAction({ type: "delete_one", id: c.id, title: c.title });
                    }}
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
              <div className="truncate text-[11px] text-[#54656f]">Online</div>
            </div>
          </div>

          <div className="flex items-center gap-2">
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

            {activeSummary && (
              <div className="relative" onClick={(e) => e.stopPropagation()}>
                <button
                  type="button"
                  onClick={() => setChatMenuOpen((v) => !v)}
                  className="rounded-full p-1.5 text-[#54656f] transition hover:bg-black/5"
                  aria-label="Active chat options"
                >
                  <MoreVertical className="h-4 w-4" />
                </button>
                {chatMenuOpen && (
                  <div className="absolute right-0 top-9 z-40 w-48 rounded-xl border border-[#e9edef] bg-white py-1.5 shadow-lg">
                    <button
                      type="button"
                      onClick={() => {
                        setChatMenuOpen(false);
                        setConfirmAction({
                          type: "delete_one",
                          id: activeSummary.id,
                          title: activeSummary.title,
                        });
                      }}
                      className="flex w-full items-center gap-2.5 px-3.5 py-2 text-left text-xs text-red-600 hover:bg-red-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Delete this chat
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setChatMenuOpen(false);
                        setEscalateOpen(true);
                      }}
                      className="flex w-full items-center gap-2.5 px-3.5 py-2 text-left text-xs text-[#008069] hover:bg-emerald-50"
                    >
                      <PhoneCall className="h-3.5 w-3.5" />
                      Request callback
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setChatMenuOpen(false);
                        setConfirmAction({ type: "clear_all" });
                      }}
                      className="flex w-full items-center gap-2.5 px-3.5 py-2 text-left text-xs text-[#111b21] hover:bg-[#f5f6f6]"
                    >
                      <Trash2 className="h-3.5 w-3.5 text-[#54656f]" />
                      Clear all chats
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Messages Canvas */}
        <div className="wa-chat-bg flex-1 overflow-y-auto px-4 py-4 md:px-10">
          {restoringCheck || loadingChat ? (
            <div className="flex h-full items-center justify-center text-sm text-[#54656f]">
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Loading messages...
            </div>
          ) : messages.length === 0 && !sending && !uploading ? (
            <div className="mx-auto flex h-full max-w-xl flex-col items-center justify-center text-center">
              <div className="rounded-2xl border border-[#e9edef] bg-white px-6 py-5 shadow-sm">
                <div className="mx-auto mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-[#d9fdd3] text-[#008069]">
                  <FileText className="h-5 w-5" />
                </div>
                <h2 className="text-base font-semibold text-[#111b21]">
                  Alumnx AI Assistant
                </h2>
                <p className="mt-1 text-xs text-[#54656f]">
                  Ask about programs, fees, and jobs — or upload a resume.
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
            <div className="mx-auto max-w-4xl space-y-2.5">
              {messages.map((m) => {
                const isUser = m.role === "user";
                const detailsOpen = expandedCostId === m.id;
                return (
                  <div
                    key={m.id}
                    className={`flex ${isUser ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`max-w-[90%] rounded-xl px-3.5 py-2 shadow-sm sm:max-w-[80%] ${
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
                            {m.resume_summary.experience_years} yrs work exp)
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

                      {/* Resume Gap -> Alumnx 6-Week Curriculum Roadmap */}
                      {!isUser &&
                        m.resume_summary?.curriculum_roadmap &&
                        m.resume_summary.curriculum_roadmap.length > 0 && (
                          <div className="mt-2 rounded-lg border border-emerald-200 bg-emerald-50/60 p-2.5">
                            <div className="text-[11px] font-semibold text-emerald-900">
                              Recommended Alumnx Roadmap (for your job gaps)
                            </div>
                            <div className="mt-1.5 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                              {m.resume_summary.curriculum_roadmap.map((rm) => (
                                <div
                                  key={rm.week}
                                  className="rounded-lg bg-white px-2.5 py-1.5 text-[10.5px] ring-1 ring-emerald-200/70"
                                >
                                  <div className="font-semibold text-[#008069]">
                                    {rm.week}: {rm.title}
                                  </div>
                                  <div className="mt-0.5 text-[#54656f]">{rm.reason}</div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                      {/* Job cards */}
                      {!isUser && m.jobs && m.jobs.length > 0 && (
                        <JobCards jobs={m.jobs} />
                      )}

                      {/* Subtle refused badge only when out of KB */}
                      {!isUser && m.refused && (
                        <div className="mt-1.5">
                          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800 ring-1 ring-amber-200">
                            Out of Knowledge Base
                          </span>
                        </div>
                      )}

                      {/* Clean, subtle single footer row */}
                      {!isUser ? (
                        <div className="mt-2 border-t border-[#f0f2f5] pt-1.5">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-0.5">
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
                                    title={label}
                                    className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] transition ${
                                      selected
                                        ? key === "happy"
                                          ? "bg-emerald-100 font-semibold text-emerald-800"
                                          : key === "neutral"
                                          ? "bg-amber-100 font-semibold text-amber-800"
                                          : "bg-red-100 font-semibold text-red-800"
                                        : "text-[#8696a0] hover:bg-[#f0f2f5] hover:text-[#3b4a54]"
                                    }`}
                                  >
                                    <Icon className="h-3 w-3" />
                                    <span className="hidden sm:inline">{label}</span>
                                  </button>
                                );
                              })}
                              {m.human_feedback && (
                                <span className="ml-1 text-[9.5px] font-medium text-emerald-700">
                                  Human
                                </span>
                              )}
                            </div>

                            <div className="flex items-center gap-2 text-[10px] text-[#8696a0]">
                              <button
                                type="button"
                                onClick={() =>
                                  setExpandedCostId(detailsOpen ? null : m.id)
                                }
                                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[#667781] transition hover:bg-[#f0f2f5]"
                              >
                                <Coins className="h-2.5 w-2.5 text-[#008069]" />
                                {m.tokens_in + m.tokens_out} tok • {formatCost(m.cost_usd)}
                                {detailsOpen ? (
                                  <ChevronUp className="h-2.5 w-2.5" />
                                ) : (
                                  <ChevronDown className="h-2.5 w-2.5" />
                                )}
                              </button>
                              <span>{formatTime(m.created_at)}</span>
                            </div>
                          </div>

                          {/* Expandable drawer: Sources + Stage-wise token/cost + AI sentiment */}
                          {detailsOpen && (
                            <div className="mt-2 space-y-1.5 rounded-lg border border-[#e9edef] bg-[#f8fafc] p-2.5 text-[10.5px] text-[#3b4a54]">
                              <div className="flex flex-wrap gap-x-4 gap-y-1 font-medium">
                                <span>In: {m.tokens_in} tok</span>
                                <span>Out: {m.tokens_out} tok</span>
                                <span>
                                  Cost: {formatCost(m.cost_usd)} (₹{m.cost_inr.toFixed(4)})
                                </span>
                                <span>Latency: {m.latency_ms} ms</span>
                                <span>Category: {m.category || "General"}</span>
                                {!m.human_feedback && m.ai_sentiment && (
                                  <span>
                                    AI Sentiment: {m.ai_sentiment.sentiment.replace("_", " ")} (
                                    {Math.round(m.ai_sentiment.confidence * 100)}%)
                                  </span>
                                )}
                              </div>

                              {m.sources?.length > 0 && (
                                <div className="flex flex-wrap items-center gap-1 border-t border-[#e9edef] pt-1.5">
                                  <span className="font-semibold text-[#54656f]">Sources:</span>
                                  {m.sources.map((s, idx) =>
                                    s.id ? (
                                      <button
                                        key={idx}
                                        type="button"
                                        onClick={() => openSourceExcerpt(s.id, s.section)}
                                        className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-[#008069] underline decoration-dotted ring-1 ring-[#d1d7db] hover:bg-emerald-50"
                                      >
                                        {s.section}
                                        {s.page_start ? ` (p.${s.page_start})` : ""}
                                      </button>
                                    ) : (
                                      <span key={idx} className="text-[#54656f]">
                                        {s.section}
                                        {s.page_start ? ` (p.${s.page_start})` : ""}
                                      </span>
                                    )
                                  )}
                                </div>
                              )}

                              {m.usage_breakdown?.length > 0 && (
                                <div className="space-y-0.5 border-t border-[#e9edef] pt-1.5 text-[10px] text-[#54656f]">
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
                <>
                  {pendingUserText && (
                    <div className="flex justify-end">
                      <div className="max-w-[90%] rounded-xl rounded-tr-none bg-[#d9fdd3] px-3.5 py-2 text-[13px] text-[#111b21] shadow-sm sm:max-w-[80%]">
                        {pendingUserText}
                      </div>
                    </div>
                  )}
                  <div className="flex justify-start">
                    <div className="inline-flex items-center gap-2 rounded-xl rounded-tl-none border border-[#e9edef] bg-white px-4 py-2.5 text-xs text-[#54656f] shadow-sm">
                      <Loader2 className="h-3.5 w-3.5 animate-spin text-[#008069]" />
                      {uploading ? "Analyzing resume & matching jobs..." : "Thinking..."}
                    </div>
                  </div>
                </>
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

          {/* Compact Quick-Prompts popover for effortless 1-click follow-ups */}
          {messages.length > 0 && (
            <div className="relative" onClick={(e) => e.stopPropagation()}>
              <button
                type="button"
                disabled={sending || uploading}
                onClick={() => setPromptsOpen((v) => !v)}
                title="Quick prompts"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-[#008069] transition hover:bg-[#008069]/10 disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
              </button>
              {promptsOpen && (
                <div className="absolute bottom-12 left-0 z-40 w-72 rounded-xl border border-[#e9edef] bg-white p-1.5 shadow-lg">
                  <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-[#667781]">
                    Quick Prompts
                  </div>
                  {[...QUICK_PROMPTS, "When does it start?"].map((q) => (
                    <button
                      key={q}
                      type="button"
                      onClick={() => {
                        setPromptsOpen(false);
                        handleSend(q);
                      }}
                      className="block w-full rounded-lg px-2.5 py-1.5 text-left text-xs text-[#111b21] hover:bg-[#f0fdf4]"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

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
            placeholder="Ask a question or upload a resume..."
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

      {/* Verbatim PDF Source Excerpt Modal */}
      {sourceModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          onClick={() => setSourceModal(null)}
        >
          <div
            className="max-h-[80vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-5 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-2 border-b border-[#e9edef] pb-2.5">
              <div>
                <div className="text-sm font-semibold text-[#111b21]">
                  {sourceModal.section}
                </div>
                <div className="text-[11px] text-[#667781]">
                  {sourceModal.source || "Alumnx-AI-Labs-Overview.pdf"} · p.{sourceModal.page_start}
                  {sourceModal.page_end > sourceModal.page_start ? `-${sourceModal.page_end}` : ""}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setSourceModal(null)}
                className="rounded-full p-1 text-[#54656f] hover:bg-[#f0f2f5]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <pre className="mt-3 whitespace-pre-wrap font-sans text-xs leading-relaxed text-[#3b4a54]">
              {sourceModal.content}
            </pre>
          </div>
        </div>
      )}

      {/* Human Handoff / Callback Modal */}
      {escalateOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          onClick={() => !escBusy && setEscalateOpen(false)}
        >
          <form
            onSubmit={handleEscalateSubmit}
            className="w-full max-w-sm rounded-2xl bg-white p-5 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[#111b21]">
                Request Callback
              </h3>
              <button
                type="button"
                onClick={() => setEscalateOpen(false)}
                className="rounded-full p-1 text-[#54656f] hover:bg-[#f0f2f5]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {escDone ? (
              <div className="py-6 text-center text-sm font-medium text-[#008069]">
                Sent! The team has your chat summary.
              </div>
            ) : (
              <div className="mt-3 space-y-2.5 text-xs">
                <input
                  type="text"
                  value={escName}
                  onChange={(e) => setEscName(e.target.value)}
                  placeholder="Your name (optional)"
                  className="w-full rounded-lg border border-[#d1d7db] px-3 py-2 outline-none focus:border-[#008069]"
                />
                <input
                  type="text"
                  value={escChannel}
                  onChange={(e) => setEscChannel(e.target.value)}
                  placeholder="Email or WhatsApp (optional)"
                  className="w-full rounded-lg border border-[#d1d7db] px-3 py-2 outline-none focus:border-[#008069]"
                />
                <textarea
                  value={escReason}
                  onChange={(e) => setEscReason(e.target.value)}
                  rows={2}
                  required
                  className="w-full rounded-lg border border-[#d1d7db] px-3 py-2 outline-none focus:border-[#008069]"
                />
                <div className="flex justify-end gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setEscalateOpen(false)}
                    className="rounded-full border border-[#d1d7db] px-4 py-1.5 font-medium text-[#3b4a54]"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={escBusy}
                    className="inline-flex items-center gap-1.5 rounded-full bg-[#008069] px-4 py-1.5 font-medium text-white hover:bg-[#006e5a] disabled:opacity-60"
                  >
                    {escBusy && <Loader2 className="h-3 w-3 animate-spin" />}
                    Send
                  </button>
                </div>
              </div>
            )}
          </form>
        </div>
      )}

      {/* My Callback History Modal (per browser workspace_id) */}
      {callbacksOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          onClick={() => setCallbacksOpen(false)}
        >
          <div
            className="w-full max-w-md rounded-2xl bg-white p-5 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[#e9edef] pb-3">
              <div className="inline-flex items-center gap-2 text-sm font-semibold text-[#111b21]">
                <PhoneCall className="h-4 w-4 text-[#008069]" />
                Your Callback Requests ({myCallbacks.length})
              </div>
              <button
                type="button"
                onClick={() => setCallbacksOpen(false)}
                className="rounded-full p-1 text-[#54656f] hover:bg-[#f0f2f5]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-3 max-h-[60vh] space-y-2.5 overflow-y-auto pr-1">
              {myCallbacks.length === 0 ? (
                <div className="py-6 text-center text-xs text-[#667781]">
                  No callback requests submitted from this browser yet.
                </div>
              ) : (
                myCallbacks.map((cb) => (
                  <div
                    key={cb.id}
                    className="rounded-xl border border-[#e9edef] bg-[#fafbfc] p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          cb.status === "resolved"
                            ? "bg-emerald-100 text-emerald-800"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {cb.status === "resolved" ? "Resolved" : "Open"}
                      </span>
                      <span className="text-[10.5px] text-[#667781]">
                        {formatChatTimestamp(cb.created_at)}
                      </span>
                    </div>
                    <div className="mt-1.5 font-medium text-[#111b21]">{cb.reason}</div>
                    {cb.summary_text && (
                      <div className="mt-1 text-[11px] leading-relaxed text-[#54656f]">
                        {cb.summary_text}
                      </div>
                    )}
                    <div className="mt-2 flex items-center justify-between text-[10.5px]">
                      <span className="truncate text-[#667781]">
                        {cb.chat_title || "Chat"}
                      </span>
                      {conversations.some((c) => c.id === cb.conversation_id) && (
                        <button
                          type="button"
                          onClick={() => {
                            setCallbacksOpen(false);
                            void openConversation(cb.conversation_id);
                          }}
                          className="shrink-0 font-semibold text-[#008069] hover:underline"
                        >
                          Open chat →
                        </button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* Professional Confirmation Modal */}
      {confirmAction && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
          onClick={() => !busyConfirm && setConfirmAction(null)}
        >
          <div
            className="w-full max-w-sm rounded-2xl bg-white p-5 shadow-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-red-50 text-red-600">
                <AlertTriangle className="h-4 w-4" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-[#111b21]">
                  {confirmAction.type === "delete_one"
                    ? "Delete this chat?"
                    : "Clear all chats?"}
                </h3>
                <p className="mt-1 text-xs leading-relaxed text-[#54656f]">
                  {confirmAction.type === "delete_one"
                    ? `"${confirmAction.title}" will be removed from your chat list. Anonymized token/cost analytics remain preserved for reporting.`
                    : "All chats will be removed from your private chat list. Other users are unaffected, and anonymized token/cost analytics remain preserved."}
                </p>
              </div>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                disabled={busyConfirm}
                onClick={() => setConfirmAction(null)}
                className="rounded-full border border-[#d1d7db] bg-white px-4 py-1.5 text-xs font-medium text-[#3b4a54] hover:bg-[#f5f6f6]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={busyConfirm}
                onClick={runConfirmedAction}
                className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-60"
              >
                {busyConfirm && <Loader2 className="h-3 w-3 animate-spin" />}
                {confirmAction.type === "delete_one" ? "Delete" : "Clear all"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
