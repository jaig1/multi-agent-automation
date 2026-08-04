"""
Workflow router - handles workflow creation, execution (SSE streaming), and retrieval.
"""

import json
import uuid
import logging
from datetime import datetime
from typing import Optional, AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from psycopg2.extras import Json

from api.auth.rbac import get_current_user, User
from api.agents.orchestrator import WorkflowOrchestrator
from api.memory.store import memory_store
from api.audit.logger import audit_logger
from api.db.connection import execute_query, execute_one, execute_write

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


class RunWorkflowRequest(BaseModel):
    task: str
    session_id: Optional[str] = None


# ── SSE Helpers ────────────────────────────────────────────────────────────────

def _sse_event(data: dict) -> str:
    """Format a dict as an SSE event string."""
    return f"data: {json.dumps(data, default=str)}\n\n"


async def _stream_workflow(
    task: str,
    user_id: str,
    session_id: str,
    workflow_id: str,
    ip: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    """
    Async generator that runs the workflow and yields SSE-formatted events.
    """
    orchestrator = WorkflowOrchestrator()
    try:
        async for event in orchestrator.run(
            task=task,
            user_id=user_id,
            session_id=session_id,
            workflow_id=workflow_id,
        ):
            yield _sse_event(event)
    except Exception as e:
        logger.error("Workflow streaming error for %s: %s", workflow_id, e)
        yield _sse_event({"type": "error", "message": str(e), "workflow_id": workflow_id})
        # Mark workflow as failed
        try:
            execute_write(
                "UPDATE workflows SET status = 'failed', completed_at = NOW() WHERE id = %s",
                (workflow_id,),
            )
        except Exception:
            pass


# ── Routes ─────────────────────────────────────────────────────────────────────

@router.post("/run")
async def run_workflow(
    request_body: RunWorkflowRequest,
    http_request: Request,
    current_user: User = Depends(get_current_user),
):
    """
    Start a workflow and stream execution events via SSE.

    The workflow_id is created immediately and included in the first SSE event.
    Events include: step, agent_step, requires_approval, complete, error.
    """
    task = request_body.task.strip()
    if not task:
        raise HTTPException(status_code=400, detail="Task cannot be empty")

    if len(task) > 10000:
        raise HTTPException(status_code=400, detail="Task too long (max 10,000 characters)")

    # Get or create session
    session = memory_store.get_or_create_session(
        session_id=request_body.session_id,
        user_id=current_user.id,
    )

    # Create workflow record
    workflow_id = str(uuid.uuid4())
    execute_write(
        """
        INSERT INTO workflows (id, session_id, user_id, title, status, input)
        VALUES (%s, %s, %s, %s, 'pending', %s)
        """,
        (
            workflow_id,
            session.id,
            current_user.id,
            task[:200],  # title = first 200 chars of task
            Json({"task": task}),
        ),
    )

    # Store user message in conversation memory
    try:
        memory_store.add_message(
            session_id=session.id,
            role="user",
            content=task,
        )
    except Exception as e:
        logger.warning("Failed to store user message: %s", e)

    # Log audit event
    ip = http_request.client.host if http_request.client else None
    audit_logger.log_workflow_started(
        user_id=current_user.id,
        workflow_id=workflow_id,
        task=task,
        domain="unknown",  # will be determined during execution
        session_id=session.id,
        ip=ip,
    )

    # Return SSE stream
    headers = {
        "Cache-Control": "no-cache",
        "X-Workflow-Id": workflow_id,
        "X-Session-Id": session.id,
        "Access-Control-Expose-Headers": "X-Workflow-Id, X-Session-Id",
    }

    return StreamingResponse(
        _stream_workflow(
            task=task,
            user_id=current_user.id,
            session_id=session.id,
            workflow_id=workflow_id,
            ip=ip,
        ),
        media_type="text/event-stream",
        headers=headers,
    )


@router.get("")
async def list_workflows(
    status: Optional[str] = Query(None, description="Filter by status"),
    domain: Optional[str] = Query(None, description="Filter by domain"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    """
    List workflows. Admins see all; managers/employees see their own.
    """
    conditions = []
    params: list = []

    # Role-based visibility
    if current_user.role not in ("admin",):
        conditions.append("w.user_id = %s")
        params.append(current_user.id)

    if status:
        conditions.append("w.status = %s")
        params.append(status)

    if domain:
        conditions.append("w.domain = %s")
        params.append(domain)

    where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
    params.extend([limit, offset])

    rows = execute_query(
        f"""
        SELECT
            w.id, w.title, w.status, w.domain, w.risk_score,
            w.created_at, w.completed_at, w.user_id,
            u.name as user_name, u.email as user_email,
            w.input->>'task' as task_preview
        FROM workflows w
        LEFT JOIN users u ON w.user_id = u.id
        {where_clause}
        ORDER BY w.created_at DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params),
    )

    # Get total count
    count_params = params[:-2]  # Remove limit/offset
    count_row = execute_one(
        f"SELECT COUNT(*) as total FROM workflows w {where_clause}",
        tuple(count_params) if count_params else (),
    )

    return {
        "workflows": [_serialize_workflow(row) for row in rows],
        "total": count_row["total"] if count_row else 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{workflow_id}")
async def get_workflow(
    workflow_id: str,
    current_user: User = Depends(get_current_user),
):
    """Get full workflow detail including steps."""
    row = execute_one(
        """
        SELECT
            w.id, w.session_id, w.user_id, w.title, w.status, w.domain,
            w.input, w.output, w.steps, w.risk_score, w.created_at, w.completed_at,
            u.name as user_name, u.email as user_email
        FROM workflows w
        LEFT JOIN users u ON w.user_id = u.id
        WHERE w.id = %s
        """,
        (workflow_id,),
    )

    if not row:
        raise HTTPException(status_code=404, detail="Workflow not found")

    # Access control: non-admins can only see their own workflows
    if current_user.role != "admin" and str(row["user_id"]) != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    result = _serialize_workflow(row)

    # Include related approvals
    approvals = execute_query(
        "SELECT id, assigned_to_role, status, reason, created_at, resolved_at FROM approvals WHERE workflow_id = %s",
        (workflow_id,),
    )
    result["approvals"] = [
        {
            **dict(a),
            "id": str(a["id"]),
            "created_at": a["created_at"].isoformat() if a["created_at"] else None,
            "resolved_at": a["resolved_at"].isoformat() if a["resolved_at"] else None,
        }
        for a in approvals
    ]

    return result


def _serialize_workflow(row: dict) -> dict:
    result = dict(row)
    for field in ("id", "user_id", "session_id"):
        if result.get(field):
            result[field] = str(result[field])
    for field in ("created_at", "completed_at"):
        if result.get(field) and hasattr(result[field], "isoformat"):
            result[field] = result[field].isoformat()
    if result.get("risk_score"):
        result["risk_score"] = float(result["risk_score"])
    return result
