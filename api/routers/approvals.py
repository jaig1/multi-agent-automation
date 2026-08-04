"""
Approvals router - manages workflow approval requests.
Managers and admins can approve or reject pending approvals.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel

from api.auth.rbac import get_current_user, require_role, User
from api.audit.logger import audit_logger
from api.db.connection import execute_query, execute_one, execute_write

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


class ApproveRequest(BaseModel):
    reason: Optional[str] = None


class RejectRequest(BaseModel):
    reason: str


# ── Routes ─────────────────────────────────────────────────────────────────────

@router.get("")
async def list_approvals(
    status: Optional[str] = Query(None, description="Filter by status (pending, approved, rejected)"),
    domain: Optional[str] = Query(None, description="Filter by workflow domain"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    """
    List approvals. Managers/admins see approvals assigned to their role.
    Employees do not have access to this endpoint.
    """
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(
            status_code=403,
            detail="Only managers and admins can view approvals",
        )

    conditions = []
    params: list = []

    # Managers see approvals assigned to 'manager' or 'admin' roles
    # Admins see all
    if current_user.role == "manager":
        conditions.append("a.assigned_to_role IN ('manager', 'employee')")

    if status:
        conditions.append("a.status = %s")
        params.append(status)

    if domain:
        conditions.append("w.domain = %s")
        params.append(domain)

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    params.extend([limit, offset])

    rows = execute_query(
        f"""
        SELECT
            a.id, a.workflow_id, a.requested_by, a.assigned_to_role,
            a.status, a.reason, a.approved_by, a.created_at, a.resolved_at,
            w.title as workflow_title, w.domain, w.risk_score,
            w.input->>'task' as task_preview,
            u.name as requested_by_name, u.email as requested_by_email,
            ab.name as approved_by_name
        FROM approvals a
        JOIN workflows w ON a.workflow_id = w.id
        LEFT JOIN users u ON a.requested_by = u.id
        LEFT JOIN users ab ON a.approved_by = ab.id
        {where_clause}
        ORDER BY
            CASE a.status WHEN 'pending' THEN 0 ELSE 1 END,
            a.created_at DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )

    return {
        "approvals": [_serialize_approval(row) for row in rows],
        "total": len(rows),
        "limit": limit,
        "offset": offset,
    }


@router.get("/{approval_id}")
async def get_approval(
    approval_id: str,
    current_user: User = Depends(get_current_user),
):
    """Get approval detail with the linked workflow information."""
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="Only managers and admins can view approvals")

    row = execute_one(
        """
        SELECT
            a.id, a.workflow_id, a.requested_by, a.assigned_to_role,
            a.status, a.reason, a.approved_by, a.created_at, a.resolved_at,
            w.title as workflow_title, w.domain, w.risk_score,
            w.input, w.output, w.steps,
            u.name as requested_by_name, u.email as requested_by_email,
            u.department as requested_by_department,
            ab.name as approved_by_name
        FROM approvals a
        JOIN workflows w ON a.workflow_id = w.id
        LEFT JOIN users u ON a.requested_by = u.id
        LEFT JOIN users ab ON a.approved_by = ab.id
        WHERE a.id = %s
        """,
        (approval_id,),
    )

    if not row:
        raise HTTPException(status_code=404, detail="Approval not found")

    return _serialize_approval(row, include_workflow_detail=True)


@router.post("/{approval_id}/approve")
async def approve_workflow(
    approval_id: str,
    body: ApproveRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Approve a pending workflow approval.
    Updates the approval record and resumes the workflow.
    """
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="Only managers and admins can approve workflows")

    # Get the approval
    approval = execute_one(
        "SELECT id, workflow_id, status, assigned_to_role FROM approvals WHERE id = %s",
        (approval_id,),
    )

    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")

    if approval["status"] != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Approval is already {approval['status']}, cannot approve again",
        )

    # Check role authorization (managers can only approve manager-level approvals)
    if current_user.role == "manager" and approval["assigned_to_role"] == "admin":
        raise HTTPException(
            status_code=403,
            detail="This approval requires admin authorization",
        )

    workflow_id = str(approval["workflow_id"])

    # Update approval record
    execute_write(
        """
        UPDATE approvals
        SET status = 'approved', approved_by = %s, reason = %s, resolved_at = NOW()
        WHERE id = %s
        """,
        (current_user.id, body.reason or "Approved", approval_id),
    )

    # Update workflow status to completed
    execute_write(
        "UPDATE workflows SET status = 'completed', completed_at = NOW() WHERE id = %s",
        (workflow_id,),
    )

    # Audit
    ip = http_request.client.host if http_request.client else None
    audit_logger.log_approval_granted(
        user_id=current_user.id,
        approval_id=approval_id,
        workflow_id=workflow_id,
        reason=body.reason,
        ip=ip,
    )

    logger.info("Approval %s approved by %s (%s)", approval_id, current_user.name, current_user.role)

    return {
        "message": "Workflow approved successfully",
        "approval_id": approval_id,
        "workflow_id": workflow_id,
        "approved_by": current_user.name,
        "status": "approved",
    }


@router.post("/{approval_id}/reject")
async def reject_workflow(
    approval_id: str,
    body: RejectRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Reject a pending workflow approval.
    Marks the workflow as failed with the rejection reason.
    """
    if current_user.role not in ("admin", "manager"):
        raise HTTPException(status_code=403, detail="Only managers and admins can reject workflows")

    if not body.reason or not body.reason.strip():
        raise HTTPException(status_code=400, detail="Rejection reason is required")

    approval = execute_one(
        "SELECT id, workflow_id, status, assigned_to_role FROM approvals WHERE id = %s",
        (approval_id,),
    )

    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")

    if approval["status"] != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Approval is already {approval['status']}, cannot reject again",
        )

    workflow_id = str(approval["workflow_id"])

    # Update approval record
    execute_write(
        """
        UPDATE approvals
        SET status = 'rejected', approved_by = %s, reason = %s, resolved_at = NOW()
        WHERE id = %s
        """,
        (current_user.id, body.reason, approval_id),
    )

    # Mark workflow as failed
    execute_write(
        """
        UPDATE workflows
        SET status = 'failed',
            output = jsonb_set(COALESCE(output, '{}'), '{rejection_reason}', %s::jsonb),
            completed_at = NOW()
        WHERE id = %s
        """,
        (f'"{body.reason}"', workflow_id),
    )

    # Audit
    ip = http_request.client.host if http_request.client else None
    audit_logger.log_approval_rejected(
        user_id=current_user.id,
        approval_id=approval_id,
        workflow_id=workflow_id,
        reason=body.reason,
        ip=ip,
    )

    logger.info("Approval %s rejected by %s: %s", approval_id, current_user.name, body.reason)

    return {
        "message": "Workflow rejected",
        "approval_id": approval_id,
        "workflow_id": workflow_id,
        "rejected_by": current_user.name,
        "reason": body.reason,
        "status": "rejected",
    }


def _serialize_approval(row: dict, include_workflow_detail: bool = False) -> dict:
    result = dict(row)
    for field in ("id", "workflow_id", "requested_by", "approved_by"):
        if result.get(field):
            result[field] = str(result[field])
    for field in ("created_at", "resolved_at"):
        if result.get(field) and hasattr(result[field], "isoformat"):
            result[field] = result[field].isoformat()
    if result.get("risk_score"):
        result["risk_score"] = float(result["risk_score"])
    return result
