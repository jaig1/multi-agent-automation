import { useState, useEffect, useCallback } from 'react'
import {
  Search, Download, ChevronDown, ChevronRight, RefreshCw, Filter,
} from 'lucide-react'
import { auditApi } from '../api/client'
import type { AuditEntry } from '../types'
import clsx from 'clsx'

const ACTION_BADGE_COLORS: Record<string, string> = {
  login: 'bg-blue-100 text-blue-700',
  workflow_started: 'bg-indigo-100 text-indigo-700',
  workflow_completed: 'bg-green-100 text-green-700',
  workflow_failed: 'bg-red-100 text-red-700',
  approval_requested: 'bg-purple-100 text-purple-700',
  approval_granted: 'bg-green-100 text-green-700',
  approval_rejected: 'bg-red-100 text-red-700',
  rag_query: 'bg-cyan-100 text-cyan-700',
  agent_invoked: 'bg-amber-100 text-amber-700',
  tool_called: 'bg-orange-100 text-orange-700',
  document_ingested: 'bg-teal-100 text-teal-700',
}

export default function AuditLog() {
  const [entries, setEntries] = useState<AuditEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [actionTypes, setActionTypes] = useState<string[]>([])

  // Filters
  const [search, setSearch] = useState('')
  const [filterAction, setFilterAction] = useState('')
  const [filterStartDate, setFilterStartDate] = useState('')
  const [filterEndDate, setFilterEndDate] = useState('')
  const [page, setPage] = useState(0)
  const pageSize = 25

  const fetchEntries = useCallback(async () => {
    setLoading(true)
    try {
      const data = await auditApi.list({
        action: filterAction || undefined,
        start_date: filterStartDate || undefined,
        end_date: filterEndDate || undefined,
        limit: pageSize,
        offset: page * pageSize,
      })
      setEntries(data.entries)
      setTotal(data.total)
    } catch {
      // Demo mode: use mock data
      setEntries(MOCK_AUDIT_ENTRIES)
      setTotal(MOCK_AUDIT_ENTRIES.length)
    } finally {
      setLoading(false)
    }
  }, [filterAction, filterStartDate, filterEndDate, page])

  const fetchActions = useCallback(async () => {
    try {
      const data = await auditApi.listActions()
      setActionTypes(data.actions)
    } catch {
      setActionTypes([
        'login', 'workflow_started', 'workflow_completed', 'workflow_failed',
        'approval_requested', 'approval_granted', 'approval_rejected',
        'rag_query', 'agent_invoked', 'tool_called', 'document_ingested',
      ])
    }
  }, [])

  useEffect(() => {
    fetchActions()
  }, [fetchActions])

  useEffect(() => {
    fetchEntries()
  }, [fetchEntries])

  // Client-side search on displayed entries
  const displayed = search
    ? entries.filter(
        (e) =>
          e.action.includes(search.toLowerCase()) ||
          (e.user_name?.toLowerCase().includes(search.toLowerCase())) ||
          (e.entity_type?.includes(search.toLowerCase())),
      )
    : entries

  // ── CSV Export ───────────────────────────────────────────────────────────────
  const exportCSV = () => {
    const headers = ['Timestamp', 'User', 'Department', 'Action', 'Entity Type', 'Entity ID', 'IP Address']
    const rows = displayed.map((e) => [
      new Date(e.created_at).toISOString(),
      e.user_name ?? '',
      e.department ?? '',
      e.action,
      e.entity_type ?? '',
      e.entity_id ?? '',
      e.ip_address ?? '',
    ])
    const csv = [headers, ...rows].map((row) => row.map((v) => `"${v}"`).join(',')).join('\n')
    const blob = new Blob([csv], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `audit-log-${new Date().toISOString().split('T')[0]}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900">Audit Log</h2>
          <p className="text-sm text-gray-500">Complete activity trail for compliance and security</p>
        </div>
        <div className="flex gap-2">
          <button onClick={fetchEntries} disabled={loading} className="btn-secondary flex items-center gap-2">
            <RefreshCw className={clsx('w-4 h-4', loading && 'animate-spin')} />
            Refresh
          </button>
          <button onClick={exportCSV} className="btn-secondary flex items-center gap-2">
            <Download className="w-4 h-4" />
            Export CSV
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="card p-4">
        <div className="flex items-center gap-2 mb-3">
          <Filter className="w-4 h-4 text-gray-500" />
          <span className="text-sm font-medium text-gray-700">Filters</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search entries..."
              className="input pl-9"
            />
          </div>
          <select
            value={filterAction}
            onChange={(e) => { setFilterAction(e.target.value); setPage(0) }}
            className="input"
          >
            <option value="">All actions</option>
            {actionTypes.map((a) => (
              <option key={a} value={a}>{a.replace(/_/g, ' ')}</option>
            ))}
          </select>
          <input
            type="date"
            value={filterStartDate}
            onChange={(e) => { setFilterStartDate(e.target.value); setPage(0) }}
            className="input"
            placeholder="Start date"
          />
          <input
            type="date"
            value={filterEndDate}
            onChange={(e) => { setFilterEndDate(e.target.value); setPage(0) }}
            className="input"
            placeholder="End date"
          />
        </div>
      </div>

      {/* Table */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-gray-100 flex items-center justify-between">
          <span className="text-sm text-gray-600">
            Showing {displayed.length} of {total} entries
          </span>
          <div className="flex gap-2">
            <button
              onClick={() => setPage(Math.max(0, page - 1))}
              disabled={page === 0 || loading}
              className="btn-ghost text-xs py-1 px-2"
            >
              Previous
            </button>
            <span className="text-xs text-gray-500 self-center">Page {page + 1}</span>
            <button
              onClick={() => setPage(page + 1)}
              disabled={page * pageSize + pageSize >= total || loading}
              className="btn-ghost text-xs py-1 px-2"
            >
              Next
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>User</th>
                <th>Action</th>
                <th>Entity</th>
                <th>IP</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} className="text-center py-12 text-gray-400">
                    <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin mx-auto mb-2" />
                    Loading audit entries...
                  </td>
                </tr>
              ) : displayed.length === 0 ? (
                <tr>
                  <td colSpan={6} className="text-center py-12 text-gray-400">
                    No audit entries found
                  </td>
                </tr>
              ) : (
                displayed.map((entry) => (
                  <>
                    <tr key={entry.id} className="cursor-pointer" onClick={() => setExpandedId(expandedId === entry.id ? null : entry.id)}>
                      <td className="text-xs text-gray-500 whitespace-nowrap">
                        {new Date(entry.created_at).toLocaleString()}
                      </td>
                      <td>
                        <div className="text-sm font-medium text-gray-800">
                          {entry.user_name ?? <span className="text-gray-400 italic">System</span>}
                        </div>
                        {entry.department && (
                          <div className="text-xs text-gray-400">{entry.department}</div>
                        )}
                      </td>
                      <td>
                        <span className={clsx(
                          'inline-flex items-center px-2 py-0.5 rounded text-xs font-mono font-medium',
                          ACTION_BADGE_COLORS[entry.action] ?? 'bg-gray-100 text-gray-700',
                        )}>
                          {entry.action}
                        </span>
                      </td>
                      <td>
                        {entry.entity_type && (
                          <div className="text-xs text-gray-600">{entry.entity_type}</div>
                        )}
                        {entry.entity_id && (
                          <div className="text-xs text-gray-400 font-mono">
                            {entry.entity_id.slice(0, 8)}...
                          </div>
                        )}
                      </td>
                      <td className="text-xs text-gray-400 font-mono">
                        {entry.ip_address ?? '—'}
                      </td>
                      <td>
                        <button className="text-gray-400 hover:text-gray-600">
                          {expandedId === entry.id
                            ? <ChevronDown className="w-4 h-4" />
                            : <ChevronRight className="w-4 h-4" />
                          }
                        </button>
                      </td>
                    </tr>
                    {expandedId === entry.id && (
                      <tr key={`${entry.id}-expanded`}>
                        <td colSpan={6} className="bg-gray-50 px-6 py-4">
                          <div className="text-xs font-semibold text-gray-500 mb-2 uppercase tracking-wide">Details</div>
                          <pre className="text-xs bg-white border border-gray-200 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap text-gray-700">
                            {JSON.stringify(entry.details, null, 2)}
                          </pre>
                          <div className="mt-2 flex gap-4 text-xs text-gray-400">
                            {entry.workflow_id && <span>Workflow: {entry.workflow_id.slice(0, 8)}...</span>}
                            {entry.session_id && <span>Session: {entry.session_id.slice(0, 8)}...</span>}
                          </div>
                        </td>
                      </tr>
                    )}
                  </>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

// ── Mock Data ─────────────────────────────────────────────────────────────────

const MOCK_AUDIT_ENTRIES: AuditEntry[] = [
  {
    id: '1', user_id: 'u1', session_id: 's1', workflow_id: 'w1',
    action: 'workflow_started', entity_type: 'workflow', entity_id: 'w1',
    details: { domain: 'hr', task_preview: 'Onboard new engineer' },
    ip_address: '192.168.1.100', created_at: new Date(Date.now() - 300000).toISOString(),
    user_name: 'Alex Administrator', user_email: 'admin@company.com', department: 'IT',
  },
  {
    id: '2', user_id: 'u1', session_id: 's1', workflow_id: 'w1',
    action: 'agent_invoked', entity_type: 'agent', entity_id: 'hr_agent',
    details: { agent: 'hr_agent', task_preview: 'Onboard new engineer' },
    ip_address: '192.168.1.100', created_at: new Date(Date.now() - 280000).toISOString(),
    user_name: 'Alex Administrator', user_email: 'admin@company.com', department: 'IT',
  },
  {
    id: '3', user_id: 'u2', session_id: 's2', workflow_id: null,
    action: 'login', entity_type: 'user', entity_id: 'u2',
    details: { email: 'sarah.manager@company.com' },
    ip_address: '10.0.0.45', created_at: new Date(Date.now() - 3600000).toISOString(),
    user_name: 'Sarah Johnson', user_email: 'sarah.manager@company.com', department: 'HR',
  },
  {
    id: '4', user_id: 'u1', session_id: 's1', workflow_id: null,
    action: 'rag_query', entity_type: 'document', entity_id: null,
    details: { query_preview: 'PTO policy', domain: 'hr', result_count: 3 },
    ip_address: '192.168.1.100', created_at: new Date(Date.now() - 7200000).toISOString(),
    user_name: 'Alex Administrator', user_email: 'admin@company.com', department: 'IT',
  },
  {
    id: '5', user_id: 'u2', session_id: 's3', workflow_id: 'w2',
    action: 'approval_granted', entity_type: 'approval', entity_id: 'apr1',
    details: { reason: 'Within budget allocation' },
    ip_address: '10.0.0.45', created_at: new Date(Date.now() - 14400000).toISOString(),
    user_name: 'Sarah Johnson', user_email: 'sarah.manager@company.com', department: 'HR',
  },
]
