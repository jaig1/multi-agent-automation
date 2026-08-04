import { useState, useEffect, useCallback } from 'react'
import { Link } from 'react-router-dom'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend,
} from 'recharts'
import {
  Zap, Clock, CheckCircle, AlertCircle, RefreshCw,
  TrendingUp, Database, Users, FileSearch,
} from 'lucide-react'
import { metricsApi, auditApi, MOCK_METRICS } from '../api/client'
import type { MetricsResponse, AuditEntry } from '../types'
import StatusBadge from '../components/StatusBadge'
import clsx from 'clsx'

const DOMAIN_COLORS: Record<string, string> = {
  hr: '#ec4899',
  it: '#06b6d4',
  finance: '#10b981',
  customer: '#f97316',
}

const STATUS_COLORS: Record<string, string> = {
  completed: '#10b981',
  running: '#6272f1',
  awaiting_approval: '#a855f7',
  pending: '#f59e0b',
  failed: '#ef4444',
}

function MetricCard({
  icon: Icon,
  label,
  value,
  sub,
  color,
  trend,
}: {
  icon: React.ElementType
  label: string
  value: string | number
  sub?: string
  color: string
  trend?: string
}) {
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between mb-3">
        <div className={clsx('w-10 h-10 rounded-xl flex items-center justify-center', color)}>
          <Icon className="w-5 h-5" />
        </div>
        {trend && (
          <span className="text-xs font-medium text-green-600 bg-green-50 px-2 py-0.5 rounded-full">
            {trend}
          </span>
        )}
      </div>
      <div className="text-2xl font-bold text-gray-900 mb-0.5">{value}</div>
      <div className="text-sm font-medium text-gray-700">{label}</div>
      {sub && <div className="text-xs text-gray-400 mt-0.5">{sub}</div>}
    </div>
  )
}

export default function Dashboard() {
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null)
  const [auditEntries, setAuditEntries] = useState<AuditEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [lastRefresh, setLastRefresh] = useState<Date>(new Date())
  const [error, setError] = useState<string | null>(null)

  const fetchData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [metricsData, auditData] = await Promise.all([
        metricsApi.get(),
        auditApi.list({ limit: 10 }),
      ])
      setMetrics(metricsData)
      setAuditEntries(auditData.entries)
      setLastRefresh(new Date())
    } catch {
      // Fall back to mock data
      setMetrics(MOCK_METRICS)
      setAuditEntries([])
      setError('Using demo data (backend not connected)')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchData()
    const interval = setInterval(fetchData, 30_000) // poll every 30s
    return () => clearInterval(interval)
  }, [fetchData])

  const domainData = metrics
    ? Object.entries(metrics.workflows_by_domain).map(([domain, count]) => ({
        domain: domain.toUpperCase(),
        count,
        fill: DOMAIN_COLORS[domain] ?? '#94a3b8',
      }))
    : []

  const statusData = metrics
    ? Object.entries(metrics.workflows_by_status)
        .filter(([, v]) => v > 0)
        .map(([status, value]) => ({
          name: status.replace(/_/g, ' '),
          value,
          fill: STATUS_COLORS[status] ?? '#94a3b8',
        }))
    : []

  const totalWorkflows = metrics
    ? Object.values(metrics.workflows_by_status).reduce((a, b) => a + b, 0)
    : 0

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900">Platform Overview</h2>
          <p className="text-sm text-gray-500">
            Last updated: {lastRefresh.toLocaleTimeString()}
            {error && <span className="ml-2 text-amber-500">· {error}</span>}
          </p>
        </div>
        <button
          onClick={fetchData}
          disabled={loading}
          className="btn-secondary flex items-center gap-2"
        >
          <RefreshCw className={clsx('w-4 h-4', loading && 'animate-spin')} />
          Refresh
        </button>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          icon={Zap}
          label="Total Workflows"
          value={loading ? '...' : totalWorkflows}
          sub={`${metrics?.workflows_today ?? 0} today`}
          color="bg-brand-100 text-brand-700"
          trend="+8 today"
        />
        <MetricCard
          icon={AlertCircle}
          label="Pending Approvals"
          value={loading ? '...' : (metrics?.approvals_pending ?? 0)}
          sub="Awaiting human review"
          color="bg-purple-100 text-purple-700"
        />
        <MetricCard
          icon={Users}
          label="Active Agents"
          value="4"
          sub="HR · IT · Finance · Customer"
          color="bg-cyan-100 text-cyan-700"
        />
        <MetricCard
          icon={FileSearch}
          label="RAG Queries Today"
          value={loading ? '...' : (metrics?.rag_queries_today ?? 0)}
          sub={`${metrics?.total_documents ?? 0} documents indexed`}
          color="bg-emerald-100 text-emerald-700"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Workflows by Domain */}
        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold text-gray-900">Workflows by Domain</h3>
            <TrendingUp className="w-4 h-4 text-gray-400" />
          </div>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={domainData} margin={{ top: 0, right: 10, left: -20, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
              <XAxis dataKey="domain" tick={{ fontSize: 12 }} />
              <YAxis tick={{ fontSize: 12 }} />
              <Tooltip
                contentStyle={{ borderRadius: '8px', border: '1px solid #e5e7eb', fontSize: 12 }}
              />
              <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                {domainData.map((entry, index) => (
                  <Cell key={index} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Workflow Status Distribution */}
        <div className="card p-5">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold text-gray-900">Status Distribution</h3>
            <CheckCircle className="w-4 h-4 text-gray-400" />
          </div>
          {statusData.length > 0 ? (
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie
                  data={statusData}
                  cx="50%"
                  cy="50%"
                  innerRadius={55}
                  outerRadius={85}
                  paddingAngle={2}
                  dataKey="value"
                >
                  {statusData.map((entry, index) => (
                    <Cell key={index} fill={entry.fill} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ borderRadius: '8px', border: '1px solid #e5e7eb', fontSize: 12 }}
                />
                <Legend iconSize={10} wrapperStyle={{ fontSize: '12px' }} />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="h-48 flex items-center justify-center text-gray-400 text-sm">
              No workflow data yet
            </div>
          )}
        </div>
      </div>

      {/* Second row: Agent invocations + Recent errors */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Agent Leaderboard */}
        <div className="card p-5">
          <h3 className="font-semibold text-gray-900 mb-4">Agent Invocations</h3>
          {metrics?.top_agents_by_invocations.length ? (
            <div className="space-y-3">
              {metrics.top_agents_by_invocations.slice(0, 5).map(({ agent, count }) => {
                const maxCount = metrics.top_agents_by_invocations[0]?.count ?? 1
                const pct = Math.round((count / maxCount) * 100)
                const domain = agent.replace('_agent', '')
                return (
                  <div key={agent}>
                    <div className="flex items-center justify-between mb-1">
                      <span className="text-sm text-gray-700 font-medium capitalize">
                        {agent.replace(/_/g, ' ')}
                      </span>
                      <span className="text-sm font-bold text-gray-900">{count}</span>
                    </div>
                    <div className="w-full h-2 bg-gray-100 rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all duration-500"
                        style={{
                          width: `${pct}%`,
                          backgroundColor: DOMAIN_COLORS[domain] ?? '#6272f1',
                        }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="text-sm text-gray-400 py-8 text-center">No invocations yet</div>
          )}
        </div>

        {/* Platform Stats */}
        <div className="card p-5">
          <h3 className="font-semibold text-gray-900 mb-4">Platform Stats</h3>
          <div className="space-y-3">
            {[
              {
                label: 'Avg Completion Time',
                value: metrics ? `${metrics.avg_completion_time_seconds.toFixed(1)}s` : '...',
                icon: Clock,
              },
              {
                label: 'Approvals Today',
                value: metrics ? metrics.approvals_resolved_today : '...',
                icon: CheckCircle,
              },
              {
                label: 'Active Sessions',
                value: metrics ? metrics.active_sessions : '...',
                icon: Users,
              },
              {
                label: 'Knowledge Chunks',
                value: metrics ? metrics.total_chunks : '...',
                icon: Database,
              },
            ].map(({ label, value, icon: Icon }) => (
              <div key={label} className="flex items-center justify-between py-2 border-b border-gray-100 last:border-0">
                <div className="flex items-center gap-2 text-sm text-gray-600">
                  <Icon className="w-4 h-4 text-gray-400" />
                  {label}
                </div>
                <span className="text-sm font-bold text-gray-900">{value}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Recent Errors */}
        <div className="card p-5">
          <h3 className="font-semibold text-gray-900 mb-4">Recent Errors</h3>
          {metrics?.recent_errors.length ? (
            <div className="space-y-2">
              {metrics.recent_errors.map((err) => (
                <div key={err.workflow_id} className="p-3 bg-red-50 rounded-lg border border-red-100">
                  <div className="text-sm font-medium text-red-800 truncate">{err.title}</div>
                  <div className="text-xs text-red-600 mt-0.5 line-clamp-2">{err.error}</div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-sm text-green-600 bg-green-50 rounded-lg p-4 text-center">
              No recent errors
            </div>
          )}
        </div>
      </div>

      {/* Recent Audit Log */}
      <div className="card">
        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-100">
          <h3 className="font-semibold text-gray-900">Recent Audit Activity</h3>
          <Link to="/audit" className="text-sm text-brand-600 hover:text-brand-700 font-medium">
            View all →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th>Time</th>
                <th>User</th>
                <th>Action</th>
                <th>Entity</th>
              </tr>
            </thead>
            <tbody>
              {auditEntries.length === 0 ? (
                <tr>
                  <td colSpan={4} className="text-center text-gray-400 py-8">
                    No audit entries available
                  </td>
                </tr>
              ) : (
                auditEntries.map((entry) => (
                  <tr key={entry.id}>
                    <td className="text-gray-500 text-xs whitespace-nowrap">
                      {new Date(entry.created_at).toLocaleString()}
                    </td>
                    <td>
                      <div className="text-sm font-medium text-gray-800">
                        {entry.user_name ?? 'System'}
                      </div>
                      {entry.department && (
                        <div className="text-xs text-gray-400">{entry.department}</div>
                      )}
                    </td>
                    <td>
                      <span className="inline-flex items-center px-2 py-0.5 rounded bg-gray-100 text-gray-700 text-xs font-mono">
                        {entry.action}
                      </span>
                    </td>
                    <td className="text-xs text-gray-500">
                      {entry.entity_type ?? '—'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
