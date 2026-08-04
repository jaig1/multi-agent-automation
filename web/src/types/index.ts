// ── Shared Enums ──────────────────────────────────────────────────────────────

export type UserRole = 'admin' | 'manager' | 'employee';
export type WorkflowStatus = 'pending' | 'running' | 'awaiting_approval' | 'completed' | 'failed';
export type ApprovalStatus = 'pending' | 'approved' | 'rejected';
export type WorkflowDomain = 'hr' | 'it' | 'finance' | 'customer';
export type MessageRole = 'user' | 'assistant' | 'system';
export type TicketPriority = 'low' | 'medium' | 'high' | 'critical';
export type TicketStatus = 'open' | 'in_progress' | 'resolved' | 'closed';
export type CasePriority = 'low' | 'medium' | 'high' | 'critical';
export type CaseStatus = 'open' | 'in_progress' | 'resolved' | 'closed';
export type ExpenseStatus = 'pending' | 'approved' | 'rejected' | 'reimbursed';
export type OrderStatus = 'pending' | 'processing' | 'shipped' | 'delivered' | 'cancelled';

// ── Auth & Users ──────────────────────────────────────────────────────────────

export interface User {
  id: string;
  email: string;
  name: string;
  role: UserRole;
  department: string | null;
  permissions: string[];
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  token: string;
  user: User;
}

export interface DemoTokenResponse {
  token: string;
  user: User;
  note: string;
}

// ── Workflows ─────────────────────────────────────────────────────────────────

export interface WorkflowStep {
  node?: string;
  agent?: string;
  action?: string;
  tool_call?: string;
  tool_input?: Record<string, unknown>;
  tool_result_preview?: string;
  domain?: string;
  risk_score?: number;
  reasoning?: string;
  chunks_found?: number;
  error?: string;
  iteration?: number;
  stop_reason?: string;
}

export interface Workflow {
  id: string;
  session_id: string | null;
  user_id: string;
  title: string;
  status: WorkflowStatus;
  domain: WorkflowDomain | null;
  input: {
    task?: string;
    [key: string]: unknown;
  };
  output: {
    summary?: string;
    error?: string;
    rejection_reason?: string;
    [key: string]: unknown;
  };
  steps: WorkflowStep[];
  risk_score: number;
  created_at: string;
  completed_at: string | null;
  user_name?: string;
  user_email?: string;
  task_preview?: string;
  approvals?: ApprovalSummary[];
}

export interface WorkflowListResponse {
  workflows: Workflow[];
  total: number;
  limit: number;
  offset: number;
}

// ── SSE Events ────────────────────────────────────────────────────────────────

export type SSEEventType = 'step' | 'agent_step' | 'requires_approval' | 'complete' | 'error';

export interface SSEStepEvent {
  type: 'step';
  node: string;
  data: {
    message?: string;
    domain?: WorkflowDomain;
    risk_score?: number;
    reasoning?: string;
    requires_approval?: boolean;
    chunks_found?: number;
    has_context?: boolean;
    agent?: string;
  };
}

export interface SSEAgentStepEvent {
  type: 'agent_step';
  agent: string;
  content: string;
  tool_call?: {
    name: string;
    input: Record<string, unknown>;
    output: Record<string, unknown>;
  };
  tool_calls?: Array<{
    tool: string;
    input: Record<string, unknown>;
    output: Record<string, unknown>;
  }>;
}

export interface SSERequiresApprovalEvent {
  type: 'requires_approval';
  approval_id: string | null;
  risk_score: number;
  message: string;
}

export interface SSECompleteEvent {
  type: 'complete';
  output: string;
  steps: WorkflowStep[];
  domain: WorkflowDomain;
  risk_score: number;
  requires_approval: boolean;
  approval_id: string | null;
  duration_seconds: number;
  workflow_id: string;
}

export interface SSEErrorEvent {
  type: 'error';
  message: string;
  workflow_id?: string;
}

export type SSEEvent =
  | SSEStepEvent
  | SSEAgentStepEvent
  | SSERequiresApprovalEvent
  | SSECompleteEvent
  | SSEErrorEvent;

// ── Approvals ─────────────────────────────────────────────────────────────────

export interface ApprovalSummary {
  id: string;
  workflow_id?: string;
  assigned_to_role: string;
  status: ApprovalStatus;
  reason: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface Approval extends ApprovalSummary {
  requested_by: string;
  approved_by: string | null;
  workflow_title: string;
  domain: WorkflowDomain | null;
  risk_score: number;
  task_preview: string | null;
  requested_by_name: string | null;
  requested_by_email: string | null;
  approved_by_name: string | null;
  // Full workflow detail (when expanded)
  input?: Record<string, unknown>;
  output?: Record<string, unknown>;
  steps?: WorkflowStep[];
}

export interface ApprovalListResponse {
  approvals: Approval[];
  total: number;
  limit: number;
  offset: number;
}

// ── RAG / Knowledge Base ──────────────────────────────────────────────────────

export interface ChunkResult {
  chunk_id: string;
  document_id: string;
  document_title: string;
  domain: string;
  content: string;
  chunk_index: number;
  similarity_score: number;
}

export interface RAGQueryResponse {
  query: string;
  domain: string | null;
  results: ChunkResult[];
  formatted_context: string;
  total_results: number;
}

export interface Document {
  id: string;
  title: string;
  domain: string;
  metadata: Record<string, unknown>;
  created_at: string;
  chunk_count: number;
  content?: string;
  chunks?: Array<{
    id: string;
    chunk_index: number;
    content: string;
  }>;
}

export interface DocumentListResponse {
  documents: Document[];
  total: number;
}

export interface IngestResponse {
  document_id: string;
  title: string;
  domain: string;
  chunks_created: number;
  chunks_embedded: number;
  created_at: string;
  message: string;
}

// ── Audit Log ─────────────────────────────────────────────────────────────────

export interface AuditEntry {
  id: string;
  user_id: string | null;
  session_id: string | null;
  workflow_id: string | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
  user_name: string | null;
  user_email: string | null;
  department: string | null;
}

export interface AuditListResponse {
  entries: AuditEntry[];
  total: number;
  limit: number;
  offset: number;
}

// ── Metrics ───────────────────────────────────────────────────────────────────

export interface MetricsResponse {
  workflows_by_status: {
    pending: number;
    running: number;
    awaiting_approval: number;
    completed: number;
    failed: number;
  };
  workflows_by_domain: {
    hr: number;
    it: number;
    finance: number;
    customer: number;
  };
  avg_completion_time_seconds: number;
  approvals_pending: number;
  approvals_resolved_today: number;
  top_agents_by_invocations: Array<{
    agent: string;
    count: number;
  }>;
  recent_errors: Array<{
    workflow_id: string;
    title: string;
    error: string;
    created_at: string;
  }>;
  rag_queries_today: number;
  workflows_today: number;
  active_sessions: number;
  total_documents: number;
  total_chunks: number;
}

export interface MetricsSummary {
  total_workflows: number;
  pending_approvals: number;
  active_agents: number;
  rag_queries_today: number;
}

// ── Health ────────────────────────────────────────────────────────────────────

export interface HealthResponse {
  status: 'healthy' | 'degraded';
  database: string;
  version: string;
  agents: string[];
  features: string[];
}
