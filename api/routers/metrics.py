"""
Metrics router - provides platform observability metrics for the dashboard.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException

from api.auth.rbac import get_current_user, User
from api.db.connection import execute_query, execute_one

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("")
async def get_metrics(
    current_user: User = Depends(get_current_user),
):
    """
    Return aggregated platform metrics for the observability dashboard.
    Requires admin or manager role.
    """
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(
            status_code=403,
            detail="Only admins and managers can view metrics",
        )

    # ── Workflows by status ───────────────────────────────────────────────────
    status_rows = execute_query(
        """
        SELECT status, COUNT(*) as count
        FROM workflows
        GROUP BY status
        """
    )
    workflows_by_status = {
        "pending": 0,
        "running": 0,
        "awaiting_approval": 0,
        "completed": 0,
        "failed": 0,
    }
    for row in status_rows:
        workflows_by_status[row["status"]] = int(row["count"])

    # ── Workflows by domain ───────────────────────────────────────────────────
    domain_rows = execute_query(
        """
        SELECT domain, COUNT(*) as count
        FROM workflows
        WHERE domain IS NOT NULL
        GROUP BY domain
        """
    )
    workflows_by_domain = {"hr": 0, "it": 0, "finance": 0, "customer": 0}
    for row in domain_rows:
        if row["domain"] in workflows_by_domain:
            workflows_by_domain[row["domain"]] = int(row["count"])

    # ── Average completion time ───────────────────────────────────────────────
    avg_time_row = execute_one(
        """
        SELECT AVG(EXTRACT(EPOCH FROM (completed_at - created_at))) as avg_seconds
        FROM workflows
        WHERE status = 'completed'
          AND completed_at IS NOT NULL
          AND created_at IS NOT NULL
        """
    )
    avg_completion_time = float(avg_time_row["avg_seconds"] or 0) if avg_time_row else 0.0

    # ── Approvals ─────────────────────────────────────────────────────────────
    approvals_pending_row = execute_one(
        "SELECT COUNT(*) as count FROM approvals WHERE status = 'pending'"
    )
    approvals_pending = int(approvals_pending_row["count"] or 0) if approvals_pending_row else 0

    approvals_today_row = execute_one(
        """
        SELECT COUNT(*) as count
        FROM approvals
        WHERE status IN ('approved', 'rejected')
          AND resolved_at >= CURRENT_DATE
        """
    )
    approvals_resolved_today = int(approvals_today_row["count"] or 0) if approvals_today_row else 0

    # ── Top agents by invocations ─────────────────────────────────────────────
    agent_rows = execute_query(
        """
        SELECT
            details->>'agent' as agent,
            COUNT(*) as count
        FROM audit_log
        WHERE action = 'agent_invoked'
          AND details->>'agent' IS NOT NULL
        GROUP BY details->>'agent'
        ORDER BY count DESC
        LIMIT 10
        """
    )
    top_agents = [
        {"agent": row["agent"], "count": int(row["count"])}
        for row in agent_rows
        if row["agent"]
    ]

    # ── Recent errors ─────────────────────────────────────────────────────────
    error_rows = execute_query(
        """
        SELECT
            w.id as workflow_id,
            w.title,
            w.output->>'error' as error,
            w.created_at
        FROM workflows w
        WHERE w.status = 'failed'
        ORDER BY w.created_at DESC
        LIMIT 5
        """
    )
    recent_errors = []
    for row in error_rows:
        recent_errors.append({
            "workflow_id": str(row["workflow_id"]),
            "title": row["title"],
            "error": row["error"] or "Unknown error",
            "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        })

    # ── RAG queries today ─────────────────────────────────────────────────────
    rag_row = execute_one(
        """
        SELECT COUNT(*) as count
        FROM audit_log
        WHERE action = 'rag_query'
          AND created_at >= CURRENT_DATE
        """
    )
    rag_queries_today = int(rag_row["count"] or 0) if rag_row else 0

    # ── Total workflows today ─────────────────────────────────────────────────
    today_workflows_row = execute_one(
        "SELECT COUNT(*) as count FROM workflows WHERE created_at >= CURRENT_DATE"
    )
    workflows_today = int(today_workflows_row["count"] or 0) if today_workflows_row else 0

    # ── Active sessions ───────────────────────────────────────────────────────
    active_sessions_row = execute_one(
        "SELECT COUNT(*) as count FROM sessions WHERE last_active >= NOW() - INTERVAL '30 minutes'"
    )
    active_sessions = int(active_sessions_row["count"] or 0) if active_sessions_row else 0

    # ── Total documents and chunks ────────────────────────────────────────────
    doc_row = execute_one("SELECT COUNT(*) as count FROM documents")
    total_documents = int(doc_row["count"] or 0) if doc_row else 0

    chunk_row = execute_one("SELECT COUNT(*) as count FROM document_chunks")
    total_chunks = int(chunk_row["count"] or 0) if chunk_row else 0

    return {
        "workflows_by_status": workflows_by_status,
        "workflows_by_domain": workflows_by_domain,
        "avg_completion_time_seconds": round(avg_completion_time, 2),
        "approvals_pending": approvals_pending,
        "approvals_resolved_today": approvals_resolved_today,
        "top_agents_by_invocations": top_agents,
        "recent_errors": recent_errors,
        "rag_queries_today": rag_queries_today,
        "workflows_today": workflows_today,
        "active_sessions": active_sessions,
        "total_documents": total_documents,
        "total_chunks": total_chunks,
    }


@router.get("/summary")
async def get_summary(
    current_user: User = Depends(get_current_user),
):
    """Lightweight metrics summary for dashboard header cards."""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="Access denied")

    total_workflows = execute_one("SELECT COUNT(*) as count FROM workflows")
    pending_approvals = execute_one("SELECT COUNT(*) as count FROM approvals WHERE status = 'pending'")
    rag_today = execute_one(
        "SELECT COUNT(*) as count FROM audit_log WHERE action = 'rag_query' AND created_at >= CURRENT_DATE"
    )

    return {
        "total_workflows": int(total_workflows["count"] or 0) if total_workflows else 0,
        "pending_approvals": int(pending_approvals["count"] or 0) if pending_approvals else 0,
        "active_agents": 4,  # Static: HR, IT, Finance, Customer agents
        "rag_queries_today": int(rag_today["count"] or 0) if rag_today else 0,
    }
