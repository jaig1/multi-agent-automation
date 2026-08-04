"""
Audit log router - provides paginated, filterable audit trail access.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from api.auth.rbac import get_current_user, User
from api.db.connection import execute_query, execute_one

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
async def list_audit_entries(
    user_id: Optional[str] = Query(None, description="Filter by user UUID"),
    action: Optional[str] = Query(None, description="Filter by action type"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    start_date: Optional[str] = Query(None, description="Start date (ISO format: YYYY-MM-DD)"),
    end_date: Optional[str] = Query(None, description="End date (ISO format: YYYY-MM-DD)"),
    workflow_id: Optional[str] = Query(None, description="Filter by workflow UUID"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieve paginated audit log entries with optional filtering.
    Requires admin or manager role.
    """
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(
            status_code=403,
            detail="Only admins and managers can access the audit log",
        )

    conditions = []
    params: list = []

    # Managers can see all audit entries; could be further restricted if needed
    if user_id:
        conditions.append("al.user_id = %s")
        params.append(user_id)

    if action:
        conditions.append("al.action = %s")
        params.append(action)

    if entity_type:
        conditions.append("al.entity_type = %s")
        params.append(entity_type)

    if workflow_id:
        conditions.append("al.workflow_id = %s")
        params.append(workflow_id)

    if start_date:
        conditions.append("al.created_at >= %s::timestamptz")
        params.append(start_date)

    if end_date:
        conditions.append("al.created_at <= (%s::timestamptz + INTERVAL '1 day')")
        params.append(end_date)

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    params.extend([limit, offset])

    rows = execute_query(
        f"""
        SELECT
            al.id, al.user_id, al.session_id, al.workflow_id,
            al.action, al.entity_type, al.entity_id,
            al.details, al.ip_address, al.created_at,
            u.name as user_name, u.email as user_email, u.department
        FROM audit_log al
        LEFT JOIN users u ON al.user_id = u.id
        {where_clause}
        ORDER BY al.created_at DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )

    # Total count
    count_row = execute_one(
        f"SELECT COUNT(*) as total FROM audit_log al {where_clause}",
        tuple(params[:-2]) if params[:-2] else (),
    )

    return {
        "entries": [_serialize_audit_entry(row) for row in rows],
        "total": count_row["total"] if count_row else 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/actions")
async def list_action_types(
    current_user: User = Depends(get_current_user),
):
    """Get distinct action types in the audit log (for filter UI)."""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="Access denied")

    rows = execute_query(
        "SELECT DISTINCT action FROM audit_log ORDER BY action"
    )
    return {"actions": [row["action"] for row in rows]}


@router.get("/stats")
async def audit_stats(
    current_user: User = Depends(get_current_user),
):
    """Get summary statistics for the audit log."""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="Access denied")

    stats_rows = execute_query(
        """
        SELECT action, COUNT(*) as count
        FROM audit_log
        WHERE created_at >= NOW() - INTERVAL '7 days'
        GROUP BY action
        ORDER BY count DESC
        """
    )

    users_rows = execute_query(
        """
        SELECT u.name, u.email, COUNT(al.id) as action_count
        FROM audit_log al
        JOIN users u ON al.user_id = u.id
        WHERE al.created_at >= NOW() - INTERVAL '7 days'
        GROUP BY u.id, u.name, u.email
        ORDER BY action_count DESC
        LIMIT 10
        """
    )

    return {
        "actions_last_7_days": [{"action": r["action"], "count": int(r["count"])} for r in stats_rows],
        "top_users_last_7_days": [
            {"name": r["name"], "email": r["email"], "count": int(r["action_count"])}
            for r in users_rows
        ],
    }


def _serialize_audit_entry(row: dict) -> dict:
    result = dict(row)
    for field in ("id", "user_id", "session_id", "workflow_id"):
        if result.get(field):
            result[field] = str(result[field])
    if result.get("created_at") and hasattr(result["created_at"], "isoformat"):
        result["created_at"] = result["created_at"].isoformat()
    return result
