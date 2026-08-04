import { useState, useEffect, useCallback } from 'react'
import {
  CheckCircle, XCircle, ChevronDown, ChevronRight,
  AlertTriangle, Clock, RefreshCw, Filter,
} from 'lucide-react'
import { approvalsApi } from '../api/client'
import type { Approval } from '../types'
import StatusBadge, { RiskBadge } from '../components/StatusBadge'
import clsx from 'clsx'

type Tab = 'pending' | 'resolved'

interface ModalState {
  type: 'approve' | 'reject'
  approvalId: string
  workflowTitle: string
}

export default function ApprovalQueue() {
  const [tab, setTab] = useState<Tab>('pending')
  const [approvals, setApprovals] = useState<Approval[]>([])
  const [loading, setLoading] = useState(true)
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [modal, setModal] = useState<ModalState | null>(null)
  const [modalReason, setModalReason] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fetchApprovals = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const status = tab === 'pending' ? 'pending' : undefined
      const data = await approvalsApi.list({ status, limit: 100 })
      const filtered = tab === 'resolved'
        ? data.approvals.filter((a) => a.status !== 'pending')
        : data.approvals
      setApprovals(filtered)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load approvals'
      setError(msg)
      // Mock data for demo
      setApprovals(MOCK_APPROVALS.filter(
        (a) => tab === 'pending' ? a.status === 'pending' : a.status !== 'pending'
      ))
    } finally {
      setLoading(false)
    }
  }, [tab])

  useEffect(() => {
    fetchApprovals()
  }, [fetchApprovals])

  const handleApprove = async () => {
    if (!modal) return
    setSubmitting(true)
    try {
      await approvalsApi.approve(modal.approvalId, modalReason)
      setModal(null)
      setModalReason('')
      fetchApprovals()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to approve')
    } finally {
      setSubmitting(false)
    }
  }

  const handleReject = async () => {
    if (!modal || !modalReason.trim()) return
    setSubmitting(true)
    try {
      await approvalsApi.reject(modal.approvalId, modalReason)
      setModal(null)
      setModalReason('')
      fetchApprovals()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to reject')
    } finally {
      setSubmitting(false)
    }
  }

  const pendingCount = approvals.filter((a) => a.status === 'pending').length

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900">Approval Queue</h2>
          <p className="text-sm text-gray-500">Review and manage high-risk workflow approvals</p>
        </div>
        <button onClick={fetchApprovals} disabled={loading} className="btn-secondary flex items-center gap-2">
          <RefreshCw className={clsx('w-4 h-4', loading && 'animate-spin')} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 text-sm text-amber-800 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 flex-shrink-0" />
          {error}
        </div>
      )}

      {/* Tabs */}
      <div className="flex gap-1 bg-gray-100 p-1 rounded-xl w-fit">
        {(['pending', 'resolved'] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={clsx(
              'px-4 py-2 rounded-lg text-sm font-medium transition-colors capitalize flex items-center gap-2',
              tab === t ? 'bg-white text-gray-900 shadow-sm' : 'text-gray-600 hover:text-gray-800',
            )}
          >
            {t}
            {t === 'pending' && pendingCount > 0 && (
              <span className="bg-purple-600 text-white text-xs font-bold rounded-full w-5 h-5 flex items-center justify-center">
                {pendingCount}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Approvals List */}
      {loading ? (
        <div className="card p-12 text-center text-gray-400">
          <div className="w-8 h-8 border-2 border-brand-500 border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          Loading approvals...
        </div>
      ) : approvals.length === 0 ? (
        <div className="card p-12 text-center text-gray-400">
          <CheckCircle className="w-12 h-12 mx-auto mb-3 text-gray-200" />
          <p className="font-medium">No {tab} approvals</p>
          {tab === 'pending' && <p className="text-sm mt-1">All workflows are proceeding normally</p>}
        </div>
      ) : (
        <div className="space-y-3">
          {approvals.map((approval) => (
            <ApprovalCard
              key={approval.id}
              approval={approval}
              expanded={expandedId === approval.id}
              onToggle={() => setExpandedId(expandedId === approval.id ? null : approval.id)}
              onApprove={() => setModal({ type: 'approve', approvalId: approval.id, workflowTitle: approval.workflow_title })}
              onReject={() => setModal({ type: 'reject', approvalId: approval.id, workflowTitle: approval.workflow_title })}
            />
          ))}
        </div>
      )}

      {/* Modal */}
      {modal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md">
            <div className="p-6">
              <h3 className="text-lg font-bold text-gray-900 mb-1">
                {modal.type === 'approve' ? 'Approve Workflow' : 'Reject Workflow'}
              </h3>
              <p className="text-sm text-gray-500 mb-4 line-clamp-2">{modal.workflowTitle}</p>

              {modal.type === 'approve' ? (
                <div className="bg-green-50 border border-green-200 rounded-lg p-3 mb-4">
                  <p className="text-sm text-green-800">
                    Approving will mark the workflow as completed and allow it to proceed.
                  </p>
                </div>
              ) : (
                <div className="bg-red-50 border border-red-200 rounded-lg p-3 mb-4">
                  <p className="text-sm text-red-800">
                    Rejecting will mark the workflow as failed. This action cannot be undone.
                  </p>
                </div>
              )}

              <div className="mb-4">
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  {modal.type === 'reject' ? 'Rejection reason (required)' : 'Notes (optional)'}
                </label>
                <textarea
                  value={modalReason}
                  onChange={(e) => setModalReason(e.target.value)}
                  rows={3}
                  placeholder={modal.type === 'reject' ? 'Explain why this workflow is being rejected...' : 'Add approval notes...'}
                  className="input text-sm"
                />
              </div>

              <div className="flex gap-3">
                <button
                  onClick={() => { setModal(null); setModalReason('') }}
                  disabled={submitting}
                  className="btn-secondary flex-1"
                >
                  Cancel
                </button>
                <button
                  onClick={modal.type === 'approve' ? handleApprove : handleReject}
                  disabled={submitting || (modal.type === 'reject' && !modalReason.trim())}
                  className={clsx('flex-1 btn', modal.type === 'approve' ? 'btn-primary' : 'btn-danger')}
                >
                  {submitting ? (
                    <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  ) : modal.type === 'approve' ? (
                    <>
                      <CheckCircle className="w-4 h-4" /> Approve
                    </>
                  ) : (
                    <>
                      <XCircle className="w-4 h-4" /> Reject
                    </>
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ── Approval Card ─────────────────────────────────────────────────────────────

function ApprovalCard({
  approval,
  expanded,
  onToggle,
  onApprove,
  onReject,
}: {
  approval: Approval
  expanded: boolean
  onToggle: () => void
  onApprove: () => void
  onReject: () => void
}) {
  const isPending = approval.status === 'pending'

  return (
    <div className={clsx('card overflow-hidden', isPending && 'border-purple-200')}>
      {/* Card Header */}
      <div className="p-5">
        <div className="flex items-start gap-4">
          <div className={clsx(
            'w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0',
            isPending ? 'bg-purple-100 text-purple-700' : 'bg-gray-100 text-gray-500',
          )}>
            {isPending
              ? <AlertTriangle className="w-5 h-5" />
              : approval.status === 'approved'
                ? <CheckCircle className="w-5 h-5 text-green-600" />
                : <XCircle className="w-5 h-5 text-red-600" />
            }
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex items-start gap-2 flex-wrap">
              <h4 className="font-semibold text-gray-900 truncate flex-1 min-w-0">
                {approval.workflow_title}
              </h4>
              <div className="flex items-center gap-2 flex-shrink-0">
                {approval.domain && <StatusBadge status={approval.domain} />}
                {approval.risk_score && <RiskBadge score={approval.risk_score} />}
                <StatusBadge status={approval.status} />
              </div>
            </div>

            <div className="flex items-center gap-4 mt-1.5 text-xs text-gray-500 flex-wrap">
              <span className="flex items-center gap-1">
                <Clock className="w-3 h-3" />
                {new Date(approval.created_at).toLocaleString()}
              </span>
              {approval.requested_by_name && (
                <span>Requested by: <strong>{approval.requested_by_name}</strong></span>
              )}
              <span>Assigned to: <strong>{approval.assigned_to_role}</strong></span>
              {approval.approved_by_name && (
                <span>
                  {approval.status === 'approved' ? 'Approved' : 'Rejected'} by:{' '}
                  <strong>{approval.approved_by_name}</strong>
                </span>
              )}
            </div>

            {approval.task_preview && (
              <p className="mt-2 text-sm text-gray-600 line-clamp-2">{approval.task_preview}</p>
            )}
          </div>
        </div>

        {/* Actions */}
        <div className="flex items-center justify-between mt-4">
          <button
            onClick={onToggle}
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700"
          >
            {expanded ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
            {expanded ? 'Hide details' : 'View details'}
          </button>

          {isPending && (
            <div className="flex gap-2">
              <button onClick={onReject} className="btn-danger text-xs py-1.5 px-3">
                <XCircle className="w-3.5 h-3.5" />
                Reject
              </button>
              <button onClick={onApprove} className="btn-primary text-xs py-1.5 px-3">
                <CheckCircle className="w-3.5 h-3.5" />
                Approve
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Expanded Detail */}
      {expanded && (
        <div className="border-t border-gray-100 bg-gray-50 p-5 space-y-4">
          {approval.reason && (
            <div>
              <h5 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                Approval Reason / Risk Justification
              </h5>
              <p className="text-sm text-gray-700">{approval.reason}</p>
            </div>
          )}

          {approval.input && (
            <div>
              <h5 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">
                Workflow Input
              </h5>
              <pre className="text-xs bg-white border border-gray-200 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap text-gray-700">
                {JSON.stringify(approval.input, null, 2)}
              </pre>
            </div>
          )}

          {approval.resolved_at && (
            <div className="text-xs text-gray-500">
              Resolved at: {new Date(approval.resolved_at).toLocaleString()}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

// ── Mock Data ─────────────────────────────────────────────────────────────────

const MOCK_APPROVALS: Approval[] = [
  {
    id: '1',
    workflow_id: '101',
    workflow_title: 'Request cluster-admin access to production Kubernetes cluster',
    domain: 'it',
    risk_score: 9.2,
    status: 'pending',
    assigned_to_role: 'admin',
    reason: 'Risk score 9.2 exceeds threshold. Privileged access to production infrastructure requires security review.',
    requested_by: 'u1',
    requested_by_name: 'Tom Wilson',
    requested_by_email: 'tom.it@company.com',
    approved_by: null,
    approved_by_name: null,
    task_preview: 'I need cluster-admin access to the production Kubernetes cluster to debug a critical issue.',
    created_at: new Date(Date.now() - 3600000).toISOString(),
    resolved_at: null,
  },
  {
    id: '2',
    workflow_id: '102',
    workflow_title: 'Expense approval - AWS re:Invent conference $4,200',
    domain: 'finance',
    risk_score: 6.2,
    status: 'approved',
    assigned_to_role: 'manager',
    reason: 'Amount $4,200 exceeds auto-approval threshold.',
    requested_by: 'u2',
    requested_by_name: 'Emma Davis',
    requested_by_email: 'emma.finance@company.com',
    approved_by: 'u3',
    approved_by_name: 'Mike Chen',
    task_preview: 'Submit expense request for AWS re:Invent conference attendance.',
    created_at: new Date(Date.now() - 86400000).toISOString(),
    resolved_at: new Date(Date.now() - 43200000).toISOString(),
  },
]
