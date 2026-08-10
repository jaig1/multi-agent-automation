import { test, expect } from '@playwright/test';

const API_BASE = 'http://localhost:8000/api';

async function getToken(request: any): Promise<string> {
  const resp = await request.get(`${API_BASE}/auth/demo-token`);
  const body = await resp.json();
  return body.token;
}

test.describe('Backend API Health & Endpoints', () => {
  test('GET /health should return healthy status', async ({ request }) => {
    const resp = await request.get(`${API_BASE}/health`);
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.status).toBe('healthy');
    expect(body.database).toBe('connected');
    expect(body.agents).toContain('hr_agent');
    expect(body.agents).toContain('it_agent');
    expect(body.agents).toContain('finance_agent');
    expect(body.agents).toContain('customer_agent');
  });

  test('POST /auth/demo-token should return a valid token', async ({ request }) => {
    const resp = await request.get(`${API_BASE}/auth/demo-token`);
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.token).toBeTruthy();
    expect(body.user).toBeTruthy();
    expect(body.user.email).toBe('admin@company.com');
    expect(body.user.name).toBe('Demo Admin');
    expect(body.user.role).toBe('admin');
  });

  test('GET /metrics should return platform metrics', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.get(`${API_BASE}/metrics`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.workflows_by_status).toBeTruthy();
    expect(body.workflows_by_domain).toBeTruthy();
  });

  test('GET /audit should return audit entries', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.get(`${API_BASE}/audit?limit=10`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.entries).toBeTruthy();
    expect(body.entries.length).toBeGreaterThan(0);
  });

  test('GET /audit/actions should return action types', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.get(`${API_BASE}/audit/actions`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.actions).toBeTruthy();
    expect(body.actions.length).toBeGreaterThan(0);
  });

  test('GET /approvals should return approvals list', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.get(`${API_BASE}/approvals?status=pending&limit=100`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.approvals).toBeTruthy();
  });

  test('GET /rag/documents should return documents', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.get(`${API_BASE}/rag/documents`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.documents).toBeTruthy();
    expect(body.documents.length).toBeGreaterThan(0);
  });

  test('POST /rag/query should return search results', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.post(`${API_BASE}/rag/query`, {
      headers: { Authorization: `Bearer ${token}` },
      data: { query: 'PTO policy', top_k: 3 },
    });
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.results).toBeTruthy();
  });

  test('POST /rag/ingest should accept a new document', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.post(`${API_BASE}/rag/ingest`, {
      headers: { Authorization: `Bearer ${token}` },
      data: {
        title: 'E2E Test Document',
        domain: 'it',
        content: 'This is a test document ingested via E2E API testing.',
      },
    });
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.document_id).toBeTruthy();
  });

  test('POST /workflows/run should start a workflow', async ({ request }) => {
    const token = await getToken(request);
    const resp = await request.post(`${API_BASE}/workflows/run`, {
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'text/event-stream',
      },
      data: { task: 'What is the PTO policy?' },
    });
    expect(resp.ok()).toBeTruthy();
  });

  test('Unauthenticated requests fall back to demo mode', async ({ request }) => {
    // Backend allows unauthenticated access by falling back to demo admin user
    const resp = await request.get(`${API_BASE}/metrics`);
    expect(resp.ok()).toBeTruthy();
    const body = await resp.json();
    expect(body.workflows_by_status).toBeTruthy();
  });
});
