"""
Audit logger for recording all significant actions in the platform.
Writes structured audit records to the audit_log table.
"""

import logging
import traceback
from typing import Optional, Any
from datetime import datetime

from psycopg2.extras import Json

logger = logging.getLogger(__name__)


class AuditLogger:
    """
    Records audit events to the audit_log table.

    Action taxonomy:
      - login, logout
      - workflow_started, workflow_completed, workflow_failed, workflow_paused
      - approval_requested, approval_granted, approval_rejected
      - rag_query, document_ingested
      - agent_invoked, tool_called
      - user_created, user_updated
      - access_granted, access_denied
    """

    def log(
        self,
        user_id: Optional[str],
        action: str,
        entity_type: Optional[str] = None,
        entity_id: Optional[str] = None,
        details: Optional[dict] = None,
        session_id: Optional[str] = None,
        workflow_id: Optional[str] = None,
        ip: Optional[str] = None,
    ) -> Optional[str]:
        """
        Write an audit log entry to the database.

        Args:
            user_id: UUID of the user performing the action
            action: Action identifier (e.g. 'workflow_started', 'approval_granted')
            entity_type: Type of entity being acted upon (e.g. 'workflow', 'approval', 'document')
            entity_id: UUID or identifier of the entity
            details: Additional context as a dict (stored as JSONB)
            session_id: UUID of the current session
            workflow_id: UUID of the related workflow (if applicable)
            ip: IP address of the client

        Returns:
            The UUID of the created audit log entry, or None on failure.
        """
        try:
            from api.db.connection import execute_write
            row = execute_write(
                """
                INSERT INTO audit_log
                    (user_id, session_id, workflow_id, action, entity_type, entity_id, details, ip_address)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    user_id,
                    session_id,
                    workflow_id,
                    action,
                    entity_type,
                    str(entity_id) if entity_id else None,
                    Json(details or {}),
                    ip,
                ),
            )
            if row:
                return str(row["id"])
            return None
        except Exception as e:
            # Never let audit logging crash the main application
            logger.error("Failed to write audit log entry: %s\n%s", e, traceback.format_exc())
            return None

    def log_workflow_started(self, user_id: str, workflow_id: str, task: str, domain: str,
                              session_id: Optional[str] = None, ip: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="workflow_started",
            entity_type="workflow",
            entity_id=workflow_id,
            details={"task_preview": task[:200], "domain": domain},
            session_id=session_id,
            workflow_id=workflow_id,
            ip=ip,
        )

    def log_workflow_completed(self, user_id: str, workflow_id: str, domain: str,
                                duration_seconds: Optional[float] = None,
                                session_id: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="workflow_completed",
            entity_type="workflow",
            entity_id=workflow_id,
            details={"domain": domain, "duration_seconds": duration_seconds},
            session_id=session_id,
            workflow_id=workflow_id,
        )

    def log_workflow_failed(self, user_id: str, workflow_id: str, error: str,
                             session_id: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="workflow_failed",
            entity_type="workflow",
            entity_id=workflow_id,
            details={"error": error[:500]},
            session_id=session_id,
            workflow_id=workflow_id,
        )

    def log_approval_requested(self, user_id: str, approval_id: str, workflow_id: str,
                                assigned_role: str, risk_score: float,
                                session_id: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="approval_requested",
            entity_type="approval",
            entity_id=approval_id,
            details={"assigned_to_role": assigned_role, "risk_score": risk_score},
            session_id=session_id,
            workflow_id=workflow_id,
        )

    def log_approval_granted(self, user_id: str, approval_id: str, workflow_id: str,
                              reason: Optional[str] = None, ip: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="approval_granted",
            entity_type="approval",
            entity_id=approval_id,
            details={"reason": reason},
            workflow_id=workflow_id,
            ip=ip,
        )

    def log_approval_rejected(self, user_id: str, approval_id: str, workflow_id: str,
                               reason: str, ip: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="approval_rejected",
            entity_type="approval",
            entity_id=approval_id,
            details={"reason": reason},
            workflow_id=workflow_id,
            ip=ip,
        )

    def log_rag_query(self, user_id: str, query: str, domain: Optional[str],
                       result_count: int, session_id: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="rag_query",
            entity_type="document",
            details={"query_preview": query[:200], "domain": domain, "result_count": result_count},
            session_id=session_id,
        )

    def log_agent_invoked(self, user_id: str, agent_name: str, workflow_id: str,
                           task_preview: str, session_id: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="agent_invoked",
            entity_type="agent",
            entity_id=agent_name,
            details={"agent": agent_name, "task_preview": task_preview[:200]},
            session_id=session_id,
            workflow_id=workflow_id,
        )

    def log_tool_called(self, user_id: str, tool_name: str, workflow_id: str,
                         args_preview: Optional[dict] = None, session_id: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="tool_called",
            entity_type="tool",
            entity_id=tool_name,
            details={"tool": tool_name, "args": args_preview or {}},
            session_id=session_id,
            workflow_id=workflow_id,
        )

    def log_login(self, user_id: str, email: str, ip: Optional[str] = None) -> None:
        self.log(
            user_id=user_id,
            action="login",
            entity_type="user",
            entity_id=user_id,
            details={"email": email},
            ip=ip,
        )

    def log_document_ingested(self, user_id: str, document_id: str, title: str, domain: str,
                               chunk_count: int) -> None:
        self.log(
            user_id=user_id,
            action="document_ingested",
            entity_type="document",
            entity_id=document_id,
            details={"title": title, "domain": domain, "chunk_count": chunk_count},
        )


# Singleton instance
audit_logger = AuditLogger()
