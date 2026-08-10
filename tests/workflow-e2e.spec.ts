import { test, expect } from '@playwright/test';

const API_BASE = 'http://localhost:8000/api';

async function getToken(request: any): Promise<string> {
  const resp = await request.get(`${API_BASE}/auth/demo-token`);
  const body = await resp.json();
  return body.token;
}

interface WorkflowResult {
  domain: string;
  task: string;
  events: any[];
  error: string | null;
  completed: boolean;
  requiresApproval: boolean;
  finalOutput: any;
  duration: number;
}

async function runWorkflow(request: any, token: string, task: string, domain: string): Promise<WorkflowResult> {
  const start = Date.now();
  const result: WorkflowResult = {
    domain,
    task,
    events: [],
    error: null,
    completed: false,
    requiresApproval: false,
    finalOutput: null,
    duration: 0,
  };

  try {
    const resp = await request.post(`${API_BASE}/workflows/run`, {
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'text/event-stream',
      },
      data: { task },
      timeout: 60000,
    });

    if (!resp.ok()) {
      result.error = `HTTP ${resp.status()}: ${await resp.text()}`;
      result.duration = Date.now() - start;
      return result;
    }

    const body = await resp.text();
    const lines = body.split('\n');

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        const raw = line.slice(6).trim();
        if (raw) {
          try {
            const event = JSON.parse(raw);
            result.events.push(event);

            if (event.type === 'error') {
              result.error = event.message || event.error || JSON.stringify(event);
            }
            if (event.type === 'complete') {
              result.completed = true;
              result.finalOutput = event;
            }
            if (event.type === 'requires_approval') {
              result.requiresApproval = true;
            }
          } catch {
            // skip malformed
          }
        }
      }
    }
  } catch (e: any) {
    result.error = e.message;
  }

  result.duration = Date.now() - start;
  return result;
}

const WORKFLOW_TASKS = {
  hr: [
    { name: 'Onboard New Engineer', task: 'Onboard new software engineer John Doe starting Monday. Need laptop, email, GitHub access, and Slack setup.' },
    { name: 'PTO Policy Question', task: 'What is our PTO accrual policy for employees with 3 years of service?' },
    { name: 'Search Engineering Team', task: 'Show me the current Engineering team org chart and members.' },
  ],
  it: [
    { name: 'VPN Access Issue', task: 'My VPN stopped working after the latest update. I cannot connect to internal systems.' },
    { name: 'Laptop Provisioning', task: 'New hire starting next week needs a MacBook Pro with standard developer tools.' },
    { name: 'Security Incident', task: 'Received suspicious login alert from unknown IP address on a production server.' },
  ],
  finance: [
    { name: 'Small Software Expense', task: 'Submit expense for $49.99 monthly subscription to Figma for design work.' },
    { name: 'Conference Expense', task: 'Submit expense for AWS re:Invent conference: flight $1200, hotel $2500, registration $500.' },
    { name: 'Check Expense Status', task: 'What is the status of my pending expense reports from last month?' },
  ],
  customer: [
    { name: 'Refund Request', task: 'Customer requesting full refund for order placed 15 days ago - product arrived damaged.' },
    { name: 'Missing Shipment', task: 'Enterprise customer Acme Corp reports order not delivered after 2 weeks, tracking shows delivered.' },
    { name: 'API Integration Help', task: 'Customer needs help integrating our REST API with their internal systems.' },
  ],
};

test.describe('End-to-End Workflow Runs', () => {
  let token: string;

  test.beforeAll(async ({ request }) => {
    token = await getToken(request);
  });

  for (const [domain, tasks] of Object.entries(WORKFLOW_TASKS)) {
    for (const { name, task } of tasks) {
      test(`[${domain.toUpperCase()}] ${name}`, async ({ request }) => {
        const result = await runWorkflow(request, token, task, domain);

        console.log(`\n=== [${domain.toUpperCase()}] ${name} ===`);
        console.log(`  Duration: ${result.duration}ms`);
        console.log(`  Events: ${result.events.length}`);
        console.log(`  Event types: ${result.events.map(e => e.type).join(' → ')}`);
        console.log(`  Completed: ${result.completed}`);
        console.log(`  Requires approval: ${result.requiresApproval}`);
        if (result.error) {
          console.log(`  ERROR: ${result.error}`);
        }
        if (result.finalOutput) {
          console.log(`  Final status: ${result.finalOutput.status || 'N/A'}`);
        }

        // Assertions
        expect(result.events.length, 'Should have at least one event').toBeGreaterThan(0);
        expect(result.error, `Workflow errored: ${result.error}`).toBeNull();
        expect(result.completed || result.requiresApproval, 'Should complete or request approval').toBeTruthy();
      });
    }
  }
});
