import type {
  AdminConversationDetail,
  AdminSession,
  AnalyticsData,
  ChatMessage,
  ConversationSummary,
  FeedbackRating,
  UsageStage,
} from "@/types/app";

const WS_KEY = "skillbridge_workspace_id";

export function getWorkspaceId(): string {
  if (typeof window === "undefined") return "ssr-workspace";
  let id = window.localStorage.getItem(WS_KEY);
  if (!id) {
    id = "ws-" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
    window.localStorage.setItem(WS_KEY, id);
  }
  return id;
}

function headers(extra: Record<string, string> = {}): Record<string, string> {
  return {
    "X-Workspace-Id": getWorkspaceId(),
    ...extra,
  };
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const res = await fetch("/api/py/conversations", { headers: headers() });
  if (!res.ok) throw new Error("Failed to load conversations");
  const data = await res.json();
  return data.conversations || [];
}

export async function getConversation(conversationId: string): Promise<{
  conversation: ConversationSummary;
  messages: ChatMessage[];
  usage_by_stage: UsageStage[];
}> {
  const res = await fetch(`/api/py/conversations/${conversationId}`, {
    headers: headers(),
  });
  if (!res.ok) throw new Error("Failed to load conversation");
  return res.json();
}

export async function deleteConversation(conversationId: string): Promise<void> {
  const res = await fetch(`/api/py/conversations/${conversationId}`, {
    method: "DELETE",
    headers: headers(),
  });
  if (!res.ok) throw new Error("Failed to delete conversation");
}

export async function clearAllConversations(): Promise<{ deleted_conversations: number }> {
  const res = await fetch("/api/py/conversations", {
    method: "DELETE",
    headers: headers(),
  });
  if (!res.ok) throw new Error("Failed to clear all chats");
  return res.json();
}

export async function sendChatMessage(
  message: string,
  conversationId?: string | null
): Promise<{
  conversation_id: string;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}> {
  const res = await fetch("/api/py/chat", {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify({ message, conversation_id: conversationId || null }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Request failed" }));
    throw new Error(err.detail || "Chat request failed");
  }
  return res.json();
}

export async function uploadResume(
  file: File,
  conversationId?: string | null
): Promise<{
  conversation_id: string;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}> {
  const fd = new FormData();
  fd.append("file", file);
  if (conversationId) fd.append("conversation_id", conversationId);

  const res = await fetch("/api/py/resume", {
    method: "POST",
    headers: headers(),
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Upload failed" }));
    throw new Error(err.detail || "Resume upload failed");
  }
  return res.json();
}

export async function submitFeedback(
  messageId: string,
  rating: FeedbackRating
): Promise<void> {
  const res = await fetch("/api/py/feedback", {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify({ message_id: messageId, rating }),
  });
  if (!res.ok) throw new Error("Failed to save feedback");
}

export async function fetchAnalytics(): Promise<AnalyticsData> {
  const res = await fetch("/api/py/analytics", { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load analytics");
  return res.json();
}

export async function fetchAdminSessions(): Promise<{
  total_sessions: number;
  sessions: AdminSession[];
}> {
  const res = await fetch("/api/py/analytics/sessions", { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load browser sessions");
  return res.json();
}

export async function fetchAdminConversationDetail(
  conversationId: string
): Promise<AdminConversationDetail> {
  const res = await fetch(`/api/py/analytics/conversations/${conversationId}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Failed to load conversation trace");
  return res.json();
}

export async function fetchKbChunk(chunkId: string): Promise<{
  id: string;
  section: string;
  page_start: number;
  page_end: number;
  content: string;
  source?: string;
}> {
  const res = await fetch(`/api/py/kb/${chunkId}`);
  if (!res.ok) throw new Error("Source excerpt not found");
  return res.json();
}

export async function createEscalation(payload: {
  conversation_id: string;
  reason: string;
  contact_name?: string;
  contact_channel?: string;
}): Promise<{ ok: boolean; summary: string }> {
  const res = await fetch("/api/py/escalate", {
    method: "POST",
    headers: headers({ "Content-Type": "application/json" }),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to request callback" }));
    throw new Error(err.detail || "Escalation failed");
  }
  return res.json();
}

export async function fetchMyEscalations(): Promise<{
  escalations: {
    id: number;
    conversation_id: string;
    chat_title?: string;
    reason: string;
    contact_name?: string;
    contact_channel?: string;
    summary_text?: string;
    status: "open" | "resolved";
    created_at: string;
  }[];
}> {
  const res = await fetch("/api/py/escalations/mine", {
    cache: "no-store",
    headers: headers(),
  });
  if (!res.ok) throw new Error("Failed to load callback history");
  return res.json();
}

export async function fetchBudgetStatus() {
  const res = await fetch("/api/py/budget", { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load budget");
  return res.json();
}

export async function fetchEvalsReport() {
  const res = await fetch("/api/py/analytics/evals", { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load evals");
  return res.json();
}

export async function fetchEscalations() {
  const res = await fetch("/api/py/analytics/escalations", { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load escalations");
  return res.json();
}

export async function updateEscalationStatus(id: number, status: "open" | "resolved") {
  const res = await fetch(`/api/py/analytics/escalations/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new Error("Failed to update escalation");
  return res.json();
}

export function formatCost(usd: number): string {
  if (!usd || usd <= 0) return "$0.0000";
  if (usd < 0.01) return `$${usd.toFixed(5)}`;
  return `$${usd.toFixed(4)}`;
}

export function formatTime(iso: string): string {
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export function formatShortTimestamp(iso?: string): string {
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
