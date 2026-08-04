import { useState, useRef, useCallback } from 'react'
import {
  Play, Square, ChevronDown, ChevronRight, AlertTriangle,
  CheckCircle, Clock, Zap, Bot, Wrench, ExternalLink,
} from 'lucide-react'
import { streamWorkflow } from '../api/client'
import type { SSEEvent, SSEAgentStepEvent, SSEStepEvent, WorkflowDomain } from '../types'
import StatusBadge, { RiskBadge } from '../components/StatusBadge'
import clsx from 'clsx'
import { Link } from 'react-router-dom'

// ── Example Tasks ─────────────────────────────────────────────────────────────

const DOMAIN_EXAMPLES: Record<WorkflowDomain, { label: string; task: string }[]> = {
  hr: [
    {
      label: 'Onboard New Engineer',
      task: 'Onboard a new software engineer named Jordan Lee who starts Monday. Set up their HRIS record in the Engineering department, arrange laptop provisioning, GitHub access, and Slack workspace. Manager is the IT department head.',
    },
    {
      label: 'PTO Policy Question',
      task: 'How many PTO days does an employee with 3 years of service accrue per month? What is the carryover limit?',
    },
    {
      label: 'Offboard Employee',
      task: 'Process offboarding for employee ID 12345 who is leaving the company at end of month. Update their status, notify IT to revoke access, and process final payroll.',
    },
    {
      label: 'Search Engineering Team',
      task: 'Show me the organizational chart for the Engineering department and list all active software engineers.',
    },
  ],
  it: [
    {
      label: 'VPN Access Issue',
      task: "My VPN stopped working after today's Windows update. I need to access internal systems urgently for a client deployment. Please create a ticket with high priority.",
    },
    {
      label: 'Laptop Provisioning',
      task: 'Provision a MacBook Pro for new hire Jordan Lee in Engineering starting Monday. They need GitHub, Slack, VS Code, and standard developer tooling.',
    },
    {
      label: 'Admin Access Request',
      task: 'I need cluster-admin access to the production Kubernetes cluster to debug a critical performance issue affecting customer SLA.',
    },
    {
      label: 'Security Incident',
      task: 'There is a suspicious login alert on the admin service account from an IP in Eastern Europe. Please create a critical security incident ticket.',
    },
  ],
  finance: [
    {
      label: 'Conference Expense',
      task: 'Submit expense request for AWS re:Invent conference attendance: flight $1,200, hotel $2,500 (4 nights), conference registration $500. Total $4,200. Business purpose: annual cloud computing conference for technical team upskilling.',
    },
    {
      label: 'Small Software Expense',
      task: 'Submit expense for a $299 annual Figma Pro subscription needed for UI design work on the new customer portal project.',
    },
    {
      label: 'Check Expense Status',
      task: 'What is the status of my pending expense requests? Show me all expenses submitted in the last 30 days.',
    },
    {
      label: 'Large Training Budget',
      task: 'Request approval for $15,000 team training budget for Q1: online courses platform ($5,000), external workshop ($7,000), certification exams ($3,000).',
    },
  ],
  customer: [
    {
      label: 'Missing Shipment',
      task: 'Enterprise customer Acme Corp says their order placed 15 days ago shows as delivered in our system but they never received it. Order value is $2,800. Please investigate and resolve.',
    },
    {
      label: 'Refund Request',
      task: 'Customer TechStart Inc wants a refund for a product ordered 20 days ago. They say it does not match the description on the website. Order total was $450.',
    },
    {
      label: 'API Integration Help',
      task: 'Premium customer FinServ Partners is getting 500 errors from our webhook API. They have been unable to process transactions for 2 hours and it is impacting their business.',
    },
    {
      label: 'SLA Complaint',
      task: 'Customer Global Retail Ltd is threatening to cancel their enterprise contract citing 3 SLA breaches this month. Please create a critical case and draft a resolution plan.',
    },
  ],
}

// ── Component ─────────────────────────────────────────────────────────────────

interface StreamEvent {
  id: string
  raw: SSEEvent
  timestamp: Date
}

export default function WorkflowRunner() {
  const [domain, setDomain] = useState<WorkflowDomain>('hr')
  const [task, setTask] = useState('')
  const [running, setRunning] = useState(false)
  const [events, setEvents] = useState<StreamEvent[]>([])
  const [finalOutput, setFinalOutput] = useState<string | null>(null)
  const [approvalId, setApprovalId] = useState<string | null>(null)
  const [workflowId, setWorkflowId] = useState<string | null>(null)
  const [expandedTools, setExpandedTools] = useState<Set<string>>(new Set())
  const abortRef = useRef<AbortController | null>(null)
  const outputRef = useRef<HTMLDivElement>(null)

  const appendEvent = useCallback((event: SSEEvent) => {
    const id = `${event.type}-${Date.now()}-${Math.random()}`
    setEvents((prev) => [...prev, { id, raw: event, timestamp: new Date() }])

    if (event.type === 'complete') {
      setFinalOutput(event.output)
      setWorkflowId(event.workflow_id)
    }
    if (event.type === 'requires_approval') {
      setApprovalId(event.approval_id)
    }

    // Auto-scroll output
    setTimeout(() => {
      outputRef.current?.scrollTo({ top: outputRef.current.scrollHeight, behavior: 'smooth' })
    }, 50)
  }, [])

  const handleRun = () => {
    if (!task.trim() || running) return

    setRunning(true)
    setEvents([])
    setFinalOutput(null)
    setApprovalId(null)
    setWorkflowId(null)
    setExpandedTools(new Set())

    abortRef.current = streamWorkflow(
      task.trim(),
      undefined,
      appendEvent,
      () => setRunning(false),
    )
  }

  const handleStop = () => {
    abortRef.current?.abort()
    setRunning(false)
  }

  const toggleTool = (id: string) => {
    setExpandedTools((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const examples = DOMAIN_EXAMPLES[domain]

  return (
    <div className="grid grid-cols-1 xl:grid-cols-5 gap-6 h-[calc(100vh-120px)]">
      {/* Left Panel: Configuration */}
      <div className="xl:col-span-2 flex flex-col gap-4">
        {/* Domain Selector */}
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Select Domain</h3>
          <div className="grid grid-cols-2 gap-2">
            {(['hr', 'it', 'finance', 'customer'] as WorkflowDomain[]).map((d) => {
              const colors: Record<WorkflowDomain, string> = {
                hr: 'border-pink-300 bg-pink-50 text-pink-700',
                it: 'border-cyan-300 bg-cyan-50 text-cyan-700',
                finance: 'border-emerald-300 bg-emerald-50 text-emerald-700',
                customer: 'border-orange-300 bg-orange-50 text-orange-700',
              }
              const labels: Record<WorkflowDomain, string> = {
                hr: 'HR',
                it: 'IT',
                finance: 'Finance',
                customer: 'Customer Ops',
              }
              const icons: Record<WorkflowDomain, string> = {
                hr: '👥',
                it: '💻',
                finance: '💰',
                customer: '🤝',
              }
              return (
                <button
                  key={d}
                  onClick={() => { setDomain(d); setTask('') }}
                  className={clsx(
                    'flex flex-col items-center gap-1 p-3 rounded-lg border-2 text-sm font-semibold transition-all',
                    domain === d
                      ? colors[d]
                      : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300',
                  )}
                >
                  <span className="text-xl">{icons[d]}</span>
                  {labels[d]}
                </button>
              )
            })}
          </div>
        </div>

        {/* Example Tasks */}
        <div className="card p-5">
          <h3 className="text-sm font-semibold text-gray-700 mb-3">Example Tasks</h3>
          <div className="space-y-2">
            {examples.map(({ label, task: exTask }) => (
              <button
                key={label}
                onClick={() => setTask(exTask)}
                className={clsx(
                  'w-full text-left px-3 py-2 rounded-lg border text-sm transition-colors',
                  task === exTask
                    ? 'border-brand-300 bg-brand-50 text-brand-700'
                    : 'border-gray-200 hover:border-gray-300 hover:bg-gray-50 text-gray-700',
                )}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* Task Input */}
        <div className="card p-5 flex flex-col gap-3">
          <h3 className="text-sm font-semibold text-gray-700">Task Description</h3>
          <textarea
            value={task}
            onChange={(e) => setTask(e.target.value)}
            placeholder={`Describe your ${domain.toUpperCase()} task in detail...`}
            rows={5}
            className="input resize-none text-sm"
          />
          <div className="flex gap-2">
            <button
              onClick={handleRun}
              disabled={running || !task.trim()}
              className="btn-primary flex-1 flex items-center justify-center gap-2"
            >
              {running ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Running...
                </>
              ) : (
                <>
                  <Play className="w-4 h-4" />
                  Run Workflow
                </>
              )}
            </button>
            {running && (
              <button onClick={handleStop} className="btn-danger flex items-center gap-1 px-3">
                <Square className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Right Panel: Streaming Output */}
      <div className="xl:col-span-3 flex flex-col gap-4 min-h-0">
        {/* Workflow Info Header */}
        {workflowId && (
          <div className="flex items-center gap-2 text-sm text-gray-500">
            <Zap className="w-3.5 h-3.5" />
            <span>Workflow ID: <code className="font-mono text-gray-700">{workflowId.slice(0, 8)}...</code></span>
          </div>
        )}

        {/* Approval Banner */}
        {approvalId && (
          <div className="bg-purple-50 border border-purple-200 rounded-xl p-4 flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 text-purple-600 flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <p className="font-semibold text-purple-900">Approval Required</p>
              <p className="text-sm text-purple-700 mt-0.5">
                This workflow has been paused pending human approval due to elevated risk.
              </p>
              <Link
                to="/approvals"
                className="inline-flex items-center gap-1.5 mt-2 text-sm font-medium text-purple-700 hover:text-purple-900"
              >
                View Approval Queue <ExternalLink className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        )}

        {/* Event Stream */}
        <div ref={outputRef} className="card flex-1 overflow-y-auto p-4 space-y-3 min-h-0">
          {events.length === 0 && !running ? (
            <div className="flex flex-col items-center justify-center h-full text-gray-400 gap-3">
              <Bot className="w-12 h-12 text-gray-200" />
              <p className="text-sm">Select a domain, choose an example task, and click Run Workflow</p>
            </div>
          ) : (
            events.map(({ id, raw, timestamp }) => (
              <EventCard
                key={id}
                event={raw}
                timestamp={timestamp}
                expandedTools={expandedTools}
                onToggleTool={toggleTool}
                eventId={id}
              />
            ))
          )}

          {running && (
            <div className="flex items-center gap-2 text-sm text-gray-500 animate-pulse">
              <div className="w-2 h-2 bg-brand-500 rounded-full animate-bounce" />
              Agent processing...
            </div>
          )}
        </div>

        {/* Final Output Card */}
        {finalOutput && !running && (
          <div className="card p-5">
            <div className="flex items-center gap-2 mb-3">
              <CheckCircle className="w-5 h-5 text-green-500" />
              <h3 className="font-semibold text-gray-900">Workflow Result</h3>
            </div>
            <div className="prose prose-sm max-w-none text-gray-700 whitespace-pre-wrap leading-relaxed">
              {finalOutput}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

// ── Event Card Component ───────────────────────────────────────────────────────

function EventCard({
  event,
  timestamp,
  expandedTools,
  onToggleTool,
  eventId,
}: {
  event: SSEEvent
  timestamp: Date
  expandedTools: Set<string>
  onToggleTool: (id: string) => void
  eventId: string
}) {
  if (event.type === 'step') {
    const stepEvent = event as SSEStepEvent
    const nodeIcons: Record<string, React.ReactNode> = {
      classify_task: <Bot className="w-3.5 h-3.5" />,
      retrieve_context: <Zap className="w-3.5 h-3.5" />,
      route_to_agent: <ChevronRight className="w-3.5 h-3.5" />,
      check_approval: <AlertTriangle className="w-3.5 h-3.5" />,
    }
    return (
      <div className="flex items-start gap-2.5 relative step-line">
        <div className="w-6 h-6 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center flex-shrink-0 mt-0.5">
          {nodeIcons[stepEvent.node] ?? <Clock className="w-3.5 h-3.5" />}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-semibold text-gray-700 capitalize">
              {stepEvent.node.replace(/_/g, ' ')}
            </span>
            {stepEvent.data.domain && <StatusBadge status={stepEvent.data.domain} />}
            {stepEvent.data.risk_score !== undefined && (
              <RiskBadge score={stepEvent.data.risk_score} />
            )}
            <span className="text-xs text-gray-400 ml-auto">
              {timestamp.toLocaleTimeString()}
            </span>
          </div>
          {stepEvent.data.message && (
            <p className="text-xs text-gray-500 mt-0.5">{stepEvent.data.message}</p>
          )}
          {stepEvent.data.reasoning && (
            <p className="text-xs text-gray-600 mt-1 italic">{stepEvent.data.reasoning}</p>
          )}
          {stepEvent.data.chunks_found !== undefined && (
            <p className="text-xs text-gray-500 mt-0.5">
              {stepEvent.data.chunks_found} knowledge chunks retrieved
            </p>
          )}
        </div>
      </div>
    )
  }

  if (event.type === 'agent_step') {
    const agentEvent = event as SSEAgentStepEvent
    const tc = agentEvent.tool_call
    const isExpanded = expandedTools.has(eventId)

    if (tc) {
      return (
        <div className="relative step-line">
          <button
            onClick={() => onToggleTool(eventId)}
            className="flex items-start gap-2.5 w-full text-left hover:bg-gray-50 rounded-lg p-1 -m-1 transition-colors"
          >
            <div className="w-6 h-6 rounded-full bg-amber-100 text-amber-700 flex items-center justify-center flex-shrink-0 mt-0.5">
              <Wrench className="w-3.5 h-3.5" />
            </div>
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-gray-700">Tool: {tc.name}</span>
                <span className="text-xs text-gray-400">{agentEvent.agent}</span>
                {isExpanded ? <ChevronDown className="w-3 h-3 text-gray-400 ml-auto" /> : <ChevronRight className="w-3 h-3 text-gray-400 ml-auto" />}
              </div>
            </div>
          </button>
          {isExpanded && (
            <div className="ml-8 mt-2 space-y-2">
              <div className="bg-gray-50 rounded-lg p-3">
                <div className="text-xs font-semibold text-gray-500 mb-1">Input</div>
                <pre className="text-xs text-gray-700 overflow-x-auto whitespace-pre-wrap">
                  {JSON.stringify(tc.input, null, 2)}
                </pre>
              </div>
              <div className="bg-green-50 rounded-lg p-3">
                <div className="text-xs font-semibold text-gray-500 mb-1">Output</div>
                <pre className="text-xs text-gray-700 overflow-x-auto whitespace-pre-wrap">
                  {JSON.stringify(tc.output, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </div>
      )
    }

    // Agent text output
    return (
      <div className="flex items-start gap-2.5 relative step-line">
        <div className="w-6 h-6 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center flex-shrink-0 mt-0.5">
          <Bot className="w-3.5 h-3.5" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="text-xs font-semibold text-gray-600 mb-1">{agentEvent.agent}</div>
          {agentEvent.content && (
            <div className="text-sm text-gray-700 leading-relaxed whitespace-pre-wrap">
              {agentEvent.content}
            </div>
          )}
        </div>
      </div>
    )
  }

  if (event.type === 'requires_approval') {
    return (
      <div className="flex items-start gap-2.5 relative step-line">
        <div className="w-6 h-6 rounded-full bg-purple-100 text-purple-700 flex items-center justify-center flex-shrink-0 mt-0.5">
          <AlertTriangle className="w-3.5 h-3.5" />
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-purple-700">Approval Required</span>
            <RiskBadge score={event.risk_score} />
          </div>
          <p className="text-xs text-gray-600 mt-0.5">{event.message}</p>
        </div>
      </div>
    )
  }

  if (event.type === 'complete') {
    return (
      <div className="flex items-center gap-2 py-2 border-t border-gray-100 mt-2">
        <CheckCircle className="w-4 h-4 text-green-500" />
        <span className="text-xs font-semibold text-green-700">Workflow complete</span>
        <span className="text-xs text-gray-400">
          in {event.duration_seconds.toFixed(1)}s
        </span>
      </div>
    )
  }

  if (event.type === 'error') {
    return (
      <div className="flex items-start gap-2 text-red-700 bg-red-50 rounded-lg p-3">
        <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
        <span className="text-sm">{event.message}</span>
      </div>
    )
  }

  return null
}
