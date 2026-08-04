/**
 * API client for the Multi-Agent Business Process Automation Platform.
 * Handles auth token management, request formatting, and SSE streaming.
 */

import type {
  LoginRequest,
  LoginResponse,
  DemoTokenResponse,
  User,
  Workflow,
  WorkflowListResponse,
  ApprovalListResponse,
  Approval,
  RAGQueryResponse,
  DocumentListResponse,
  Document,
  IngestResponse,
  AuditListResponse,
  MetricsResponse,
  MetricsSummary,
  HealthResponse,
  SSEEvent,
} from '../types';

// ── Base URL ───────────────────────────────────────────────────────────────────

const API_BASE = import.meta.env.VITE_API_URL ?? '/api';

// Normalize: strip trailing slash
const baseUrl = API_BASE.replace(/\/$/, '');

// ── Auth Token Management ──────────────────────────────────────────────────────

const TOKEN_KEY = 'agentops_token';
const USER_KEY = 'agentops_user';

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export function getStoredUser(): User | null {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? (JSON.parse(raw) as User) : null;
  } catch {
    return null;
  }
}

export function setStoredUser(user: User): void {
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

// ── Core Fetch Helper ──────────────────────────────────────────────────────────

interface FetchOptions extends RequestInit {
  skipAuth?: boolean;
}

async function apiFetch<T>(path: string, options: FetchOptions = {}): Promise<T> {
  const { skipAuth = false, ...fetchOptions } = options;
  const token = getToken();

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(fetchOptions.headers as Record<string, string> | undefined),
  };

  if (token && !skipAuth) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const url = path.startsWith('http') ? path : `${baseUrl}${path}`;

  const response = await fetch(url, {
    ...fetchOptions,
    headers,
  });

  if (!response.ok) {
    let errorDetail = `HTTP ${response.status}`;
    try {
      const errorBody = await response.json();
      errorDetail = errorBody.detail ?? errorBody.message ?? errorDetail;
    } catch {
      // ignore parse error
    }
    throw new Error(errorDetail);
  }

  // Handle 204 No Content
  if (response.status === 204) {
    return undefined as unknown as T;
  }

  return response.json() as Promise<T>;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const qs = Object.entries(params)
    .filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
    .join('&');
  return qs ? `?${qs}` : '';
}

// ── Auth API ───────────────────────────────────────────────────────────────────

export const authApi = {
  login: (data: LoginRequest): Promise<LoginResponse> =>
    apiFetch('/auth/login', {
      method: 'POST',
      body: JSON.stringify(data),
      skipAuth: true,
    }),

  getDemoToken: (): Promise<DemoTokenResponse> =>
    apiFetch('/auth/demo-token', { skipAuth: true }),

  getMe: (): Promise<User> => apiFetch('/auth/me'),

  listUsers: (): Promise<{ users: User[] }> => apiFetch('/auth/users'),
};

// ── Workflows API ──────────────────────────────────────────────────────────────

export interface WorkflowFilters {
  status?: string;
  domain?: string;
  limit?: number;
  offset?: number;
  [key: string]: string | number | boolean | null | undefined;
}

export const workflowsApi = {
  list: (filters: WorkflowFilters = {}): Promise<WorkflowListResponse> =>
    apiFetch(`/workflows${buildQuery(filters)}`),

  get: (workflowId: string): Promise<Workflow> =>
    apiFetch(`/workflows/${workflowId}`),

  /**
   * Run a workflow and return the raw Response for SSE streaming.
   * The caller is responsible for reading response.body as a ReadableStream.
   */
  runRaw: async (task: string, sessionId?: string): Promise<Response> => {
    const token = getToken();
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
    };
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    const response = await fetch(`${baseUrl}/workflows/run`, {
      method: 'POST',
      headers,
      body: JSON.stringify({ task, session_id: sessionId }),
    });

    if (!response.ok) {
      let errorDetail = `HTTP ${response.status}`;
      try {
        const body = await response.json();
        errorDetail = body.detail ?? body.message ?? errorDetail;
      } catch {
        // ignore
      }
      throw new Error(errorDetail);
    }

    return response;
  },
};

// ── Approvals API ──────────────────────────────────────────────────────────────

export interface ApprovalFilters {
  status?: string;
  domain?: string;
  limit?: number;
  offset?: number;
  [key: string]: string | number | boolean | null | undefined;
}

export const approvalsApi = {
  list: (filters: ApprovalFilters = {}): Promise<ApprovalListResponse> =>
    apiFetch(`/approvals${buildQuery(filters)}`),

  get: (approvalId: string): Promise<Approval> =>
    apiFetch(`/approvals/${approvalId}`),

  approve: (approvalId: string, reason?: string): Promise<unknown> =>
    apiFetch(`/approvals/${approvalId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  reject: (approvalId: string, reason: string): Promise<unknown> =>
    apiFetch(`/approvals/${approvalId}/reject`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
};

// ── RAG API ────────────────────────────────────────────────────────────────────

export const ragApi = {
  query: (query: string, domain?: string, topK = 3): Promise<RAGQueryResponse> =>
    apiFetch('/rag/query', {
      method: 'POST',
      body: JSON.stringify({ query, domain, top_k: topK }),
    }),

  listDocuments: (domain?: string): Promise<DocumentListResponse> =>
    apiFetch(`/rag/documents${buildQuery({ domain })}`),

  getDocument: (documentId: string): Promise<Document> =>
    apiFetch(`/rag/documents/${documentId}`),

  ingest: (title: string, domain: string, content: string): Promise<IngestResponse> =>
    apiFetch('/rag/ingest', {
      method: 'POST',
      body: JSON.stringify({ title, domain, content }),
    }),

  deleteDocument: (documentId: string): Promise<unknown> =>
    apiFetch(`/rag/documents/${documentId}`, { method: 'DELETE' }),
};

// ── Audit API ──────────────────────────────────────────────────────────────────

export interface AuditFilters {
  user_id?: string;
  action?: string;
  entity_type?: string;
  start_date?: string;
  end_date?: string;
  workflow_id?: string;
  limit?: number;
  offset?: number;
  [key: string]: string | number | boolean | null | undefined;
}

export const auditApi = {
  list: (filters: AuditFilters = {}): Promise<AuditListResponse> =>
    apiFetch(`/audit${buildQuery(filters)}`),

  listActions: (): Promise<{ actions: string[] }> =>
    apiFetch('/audit/actions'),

  getStats: (): Promise<unknown> => apiFetch('/audit/stats'),
};

// ── Metrics API ────────────────────────────────────────────────────────────────

export const metricsApi = {
  get: (): Promise<MetricsResponse> => apiFetch('/metrics'),
  getSummary: (): Promise<MetricsSummary> => apiFetch('/metrics/summary'),
};

// ── Health API ─────────────────────────────────────────────────────────────────

export const healthApi = {
  check: (): Promise<HealthResponse> => apiFetch('/health', { skipAuth: true }),
};

// ── SSE Streaming Helper ───────────────────────────────────────────────────────

/**
 * Stream workflow execution events via Server-Sent Events.
 *
 * @param task - The workflow task description
 * @param sessionId - Optional session ID for conversation continuity
 * @param onEvent - Callback invoked for each parsed SSE event
 * @param onDone - Callback invoked when the stream closes
 * @returns AbortController to cancel the stream
 */
export function streamWorkflow(
  task: string,
  sessionId: string | undefined,
  onEvent: (event: SSEEvent) => void,
  onDone: () => void,
): AbortController {
  const controller = new AbortController();

  (async () => {
    try {
      const token = getToken();
      const headers: Record<string, string> = {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      };
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      const response = await fetch(`${baseUrl}/workflows/run`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ task, session_id: sessionId }),
        signal: controller.signal,
      });

      if (!response.ok) {
        let detail = `HTTP ${response.status}`;
        try {
          const body = await response.json();
          detail = body.detail ?? body.message ?? detail;
        } catch {
          // ignore
        }
        onEvent({ type: 'error', message: detail });
        onDone();
        return;
      }

      if (!response.body) {
        onEvent({ type: 'error', message: 'No response body (SSE not supported)' });
        onDone();
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      // eslint-disable-next-line no-constant-condition
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        // Process complete SSE lines (lines ending with \n\n)
        const parts = buffer.split('\n\n');
        buffer = parts.pop() ?? '';

        for (const part of parts) {
          for (const line of part.split('\n')) {
            if (line.startsWith('data: ')) {
              const raw = line.slice(6).trim();
              if (raw) {
                try {
                  const event = JSON.parse(raw) as SSEEvent;
                  onEvent(event);
                } catch {
                  // ignore malformed SSE line
                }
              }
            }
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof Error && err.name !== 'AbortError') {
        onEvent({ type: 'error', message: err.message });
      }
    } finally {
      onDone();
    }
  })();

  return controller;
}

// ── Mock Data for Demo Mode (no backend) ──────────────────────────────────────

/**
 * Returns true when the app is in offline demo mode (no backend connection).
 * Check by trying to reach /api/health.
 */
let _demoMode: boolean | null = null;

export async function checkDemoMode(): Promise<boolean> {
  if (_demoMode !== null) return _demoMode;
  try {
    await healthApi.check();
    _demoMode = false;
  } catch {
    _demoMode = true;
  }
  return _demoMode;
}

export const MOCK_METRICS: MetricsResponse = {
  workflows_by_status: { pending: 2, running: 1, awaiting_approval: 3, completed: 28, failed: 4 },
  workflows_by_domain: { hr: 12, it: 15, finance: 8, customer: 3 },
  avg_completion_time_seconds: 45.8,
  approvals_pending: 3,
  approvals_resolved_today: 2,
  top_agents_by_invocations: [
    { agent: 'it_agent', count: 47 },
    { agent: 'hr_agent', count: 31 },
    { agent: 'finance_agent', count: 22 },
    { agent: 'customer_agent', count: 18 },
  ],
  recent_errors: [],
  rag_queries_today: 14,
  workflows_today: 8,
  active_sessions: 3,
  total_documents: 8,
  total_chunks: 42,
};

export const MOCK_SUMMARY: MetricsSummary = {
  total_workflows: 38,
  pending_approvals: 3,
  active_agents: 4,
  rag_queries_today: 14,
};
