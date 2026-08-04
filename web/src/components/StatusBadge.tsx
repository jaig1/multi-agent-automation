import clsx from 'clsx'
import type { WorkflowStatus, ApprovalStatus } from '../types'

interface StatusBadgeProps {
  status: WorkflowStatus | ApprovalStatus | string
  className?: string
}

const STATUS_CONFIG: Record<string, { label: string; classes: string; dot?: string }> = {
  // Workflow statuses
  pending: { label: 'Pending', classes: 'bg-yellow-100 text-yellow-800', dot: 'bg-yellow-400' },
  running: { label: 'Running', classes: 'bg-blue-100 text-blue-800', dot: 'bg-blue-400' },
  awaiting_approval: { label: 'Awaiting Approval', classes: 'bg-purple-100 text-purple-800', dot: 'bg-purple-400' },
  completed: { label: 'Completed', classes: 'bg-green-100 text-green-800', dot: 'bg-green-400' },
  failed: { label: 'Failed', classes: 'bg-red-100 text-red-800', dot: 'bg-red-400' },

  // Approval statuses
  approved: { label: 'Approved', classes: 'bg-green-100 text-green-800', dot: 'bg-green-400' },
  rejected: { label: 'Rejected', classes: 'bg-red-100 text-red-800', dot: 'bg-red-400' },

  // Generic
  open: { label: 'Open', classes: 'bg-blue-100 text-blue-800', dot: 'bg-blue-400' },
  in_progress: { label: 'In Progress', classes: 'bg-indigo-100 text-indigo-800', dot: 'bg-indigo-400' },
  resolved: { label: 'Resolved', classes: 'bg-green-100 text-green-800', dot: 'bg-green-400' },
  closed: { label: 'Closed', classes: 'bg-gray-100 text-gray-600', dot: 'bg-gray-400' },

  // Priority
  low: { label: 'Low', classes: 'bg-gray-100 text-gray-600', dot: 'bg-gray-400' },
  medium: { label: 'Medium', classes: 'bg-yellow-100 text-yellow-800', dot: 'bg-yellow-400' },
  high: { label: 'High', classes: 'bg-orange-100 text-orange-800', dot: 'bg-orange-400' },
  critical: { label: 'Critical', classes: 'bg-red-100 text-red-800', dot: 'bg-red-500' },

  // Domain badges
  hr: { label: 'HR', classes: 'bg-pink-100 text-pink-800' },
  it: { label: 'IT', classes: 'bg-cyan-100 text-cyan-800' },
  finance: { label: 'Finance', classes: 'bg-emerald-100 text-emerald-800' },
  customer: { label: 'Customer', classes: 'bg-orange-100 text-orange-800' },
  general: { label: 'General', classes: 'bg-gray-100 text-gray-700' },
}

export default function StatusBadge({ status, className }: StatusBadgeProps) {
  const config = STATUS_CONFIG[status] ?? {
    label: status.replace(/_/g, ' '),
    classes: 'bg-gray-100 text-gray-700',
  }

  const isPulsing = status === 'running'

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold uppercase tracking-wide',
        config.classes,
        className,
      )}
    >
      {config.dot && (
        <span
          className={clsx(
            'w-1.5 h-1.5 rounded-full flex-shrink-0',
            config.dot,
            isPulsing && 'animate-pulse',
          )}
        />
      )}
      {config.label}
    </span>
  )
}

// ── Risk Score Badge ──────────────────────────────────────────────────────────

interface RiskBadgeProps {
  score: number
  className?: string
}

export function RiskBadge({ score, className }: RiskBadgeProps) {
  const level =
    score >= 9 ? 'critical' :
    score >= 7 ? 'high' :
    score >= 4 ? 'medium' : 'low'

  const config = STATUS_CONFIG[level]

  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold',
        config.classes,
        className,
      )}
    >
      Risk: {score.toFixed(1)}
    </span>
  )
}
