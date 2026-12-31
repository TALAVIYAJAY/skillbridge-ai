export type FeedbackRating = "happy" | "neutral" | "not_happy";

export interface SourceCitation {
  id?: string;
  section: string;
  page_start: number;
  page_end: number;
  bm25?: number;
  rrf?: number;
}

export interface JobMatch {
  id: string;
  title: string;
  mode: string;
  location: string;
  experience: string;
  apply_url: string;
  source_tools: string[];
  match_score: number;
  experience_fit: string;
  matched_skills: string[];
  missing_skills: string[];
  why_it_fits: string;
}

export interface CurriculumRoadmapItem {
  week: string;
  title: string;
  project: string;
  gap_skill: string;
  job_hits: number;
  reason: string;
}

export interface ResumeSummary {
  file_type?: string;
  experience_years?: number;
  skills?: string[];
  target_roles?: string[];
  total_candidates?: number;
  tools_called?: string[];
  curriculum_roadmap?: CurriculumRoadmapItem[];
}

export interface UsageStage {
  stage: string;
  model: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  latency_ms?: number;
  calls?: number;
}

export interface AISentiment {
  sentiment: FeedbackRating;
  confidence: number;
  reason: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  category: string;
  sources: SourceCitation[];
  jobs: JobMatch[];
  resume_summary: ResumeSummary;
  grounded: boolean;
  refused: boolean;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  cost_inr: number;
  latency_ms: number;
  created_at: string;
  human_feedback: FeedbackRating | null;
  ai_sentiment: AISentiment | null;
  usage_breakdown: UsageStage[];
}

export interface ConversationSummary {
  id: string;
  title: string;
  message_count: number;
  total_tokens_in: number;
  total_tokens_out: number;
  total_cost_usd: number;
  total_cost_inr: number;
  created_at: string;
  updated_at: string;
}

export interface SentimentBucket {
  label: string;
  key: FeedbackRating;
  count: number;
}

export interface AnalyticsData {
  privacy_mode: string;
  kpis: {
    total_sessions?: number;
    total_conversations: number;
    total_queries: number;
    refused_count: number;
    avg_latency_ms: number;
    total_tokens_in: number;
    total_tokens_out: number;
    total_tokens: number;
    total_cost_usd: number;
    total_cost_inr: number;
    total_resumes: number;
    avg_job_matches: number;
    human_satisfaction_pct: number | null;
  };
  question_categories: { category: string; count: number }[];
  feedback_human_provided: {
    source_label: string;
    total: number;
    distribution: SentimentBucket[];
  };
  sentiment_ai_evaluated: {
    source_label: string;
    total: number;
    distribution: SentimentBucket[];
  };
  usage_by_stage: {
    stage: string;
    calls: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
    cost_inr: number;
    avg_latency_ms: number;
  }[];
  usage_by_model: {
    model: string;
    calls: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
  }[];
  usage_by_provider?: {
    provider: string;
    calls: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
    cost_inr: number;
  }[];
  conversations: {
    id: string;
    full_id?: string;
    workspace_short?: string;
    title: string;
    message_count: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
    cost_inr: number;
    is_deleted?: boolean;
    feedback_source: string;
    sentiment: string;
    updated_at: string;
  }[];
}

export interface AdminChatSummary {
  id: string;
  short_id: string;
  title: string;
  message_count: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  cost_inr: number;
  is_deleted: boolean;
  has_resume: boolean;
  feedback_source: string;
  sentiment: string;
  created_at: string;
  updated_at: string;
}

export interface AdminSession {
  workspace_id: string;
  label: string;
  short_id: string;
  active_chats: number;
  cleared_chats: number;
  total_chats: number;
  total_messages: number;
  total_tokens_in: number;
  total_tokens_out: number;
  total_cost_usd: number;
  total_cost_inr: number;
  resume_count: number;
  last_active_at: string;
  chats: AdminChatSummary[];
}

export interface AdminConversationDetail {
  conversation: {
    id: string;
    short_id: string;
    workspace_short: string;
    title: string;
    message_count: number;
    total_tokens_in: number;
    total_tokens_out: number;
    total_cost_usd: number;
    total_cost_inr: number;
    is_deleted: boolean;
    created_at: string;
    updated_at: string;
  };
  messages: ChatMessage[];
  usage_by_stage: {
    stage: string;
    model: string;
    calls: number;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
    cost_inr: number;
    avg_latency_ms: number;
  }[];
  summaries?: {
    start_msg_index: number;
    end_msg_index: number;
    summary_text: string;
    model: string;
    tokens_in: number;
    tokens_out: number;
    cost_usd: number;
    cost_inr: number;
    latency_ms: number;
    created_at: string;
  }[];
}
