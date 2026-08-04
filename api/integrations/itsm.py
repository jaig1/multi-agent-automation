"""
ITSM Integration - IT Service Management.
Wraps itsm_tickets and itsm_assets database tables.
"""

import uuid
import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# Category → team assignment mapping
CATEGORY_TEAM_MAP = {
    "networking": "net-ops",
    "hardware": "desktop",
    "software": "app-support",
    "access": "security",
    "security": "security",
    "infrastructure": "infra",
    "database": "dba",
    "cloud": "infra",
    "other": "general-it",
}

# Priority → SLA hours
PRIORITY_SLA_HOURS = {
    "critical": 4,
    "high": 8,
    "medium": 24,
    "low": 72,
}


class ITSMIntegration:
    """Provides ticket and asset management operations for IT Service Management."""

    def create_ticket(
        self,
        requester_id: str,
        title: str,
        description: str,
        category: str = "other",
        priority: str = "medium",
    ) -> dict:
        """
        Create a new IT service ticket.

        Args:
            requester_id: UUID of the user submitting the ticket
            title: Brief description of the issue/request
            description: Full description with context
            category: Issue category (networking, hardware, software, access, security, etc.)
            priority: Ticket priority (low, medium, high, critical)

        Returns:
            Created ticket dict with assignee team and SLA
        """
        from api.db.connection import execute_write

        ticket_id = str(uuid.uuid4())
        row = execute_write(
            """
            INSERT INTO itsm_tickets
                (id, requester_id, title, description, category, priority, status)
            VALUES (%s, %s, %s, %s, %s, %s, 'open')
            RETURNING id, requester_id, title, description, category, priority, status, assignee_id, created_at, resolved_at
            """,
            (ticket_id, requester_id, title, description, category, priority),
        )
        if not row:
            raise RuntimeError("Failed to create ITSM ticket")

        result = self._serialize_ticket(row)
        result["assigned_team"] = CATEGORY_TEAM_MAP.get(category, "general-it")
        result["sla_hours"] = PRIORITY_SLA_HOURS.get(priority, 24)
        result["ticket_number"] = f"IT-{ticket_id[:8].upper()}"

        logger.info("Created ITSM ticket: %s (priority=%s, category=%s)", result["ticket_number"], priority, category)
        return result

    def get_ticket(self, ticket_id: str) -> Optional[dict]:
        """
        Retrieve a ticket by ID with requester and assignee details.

        Args:
            ticket_id: UUID of the ticket

        Returns:
            Ticket dict or None if not found
        """
        from api.db.connection import execute_one

        row = execute_one(
            """
            SELECT
                t.id, t.requester_id, t.title, t.description, t.category,
                t.priority, t.status, t.assignee_id, t.created_at, t.resolved_at,
                u.name as requester_name, u.email as requester_email,
                a.name as assignee_name
            FROM itsm_tickets t
            LEFT JOIN users u ON t.requester_id = u.id
            LEFT JOIN users a ON t.assignee_id = a.id
            WHERE t.id = %s
            """,
            (ticket_id,),
        )
        if not row:
            return None
        return self._serialize_ticket(row)

    def update_ticket(
        self,
        ticket_id: str,
        status: str,
        assignee_id: Optional[str] = None,
        resolution: Optional[str] = None,
    ) -> Optional[dict]:
        """
        Update ticket status, assignee, and/or add resolution notes.

        Args:
            ticket_id: UUID of the ticket to update
            status: New status (open, in_progress, resolved, closed)
            assignee_id: Optional UUID of the user to assign
            resolution: Optional resolution text (required when status=resolved)

        Returns:
            Updated ticket dict or None if not found
        """
        from api.db.connection import execute_write

        resolved_at = datetime.now() if status in ("resolved", "closed") else None

        if assignee_id:
            row = execute_write(
                """
                UPDATE itsm_tickets
                SET status = %s, assignee_id = %s, resolved_at = %s
                WHERE id = %s
                RETURNING id, requester_id, title, description, category, priority, status, assignee_id, created_at, resolved_at
                """,
                (status, assignee_id, resolved_at, ticket_id),
            )
        else:
            row = execute_write(
                """
                UPDATE itsm_tickets
                SET status = %s, resolved_at = %s
                WHERE id = %s
                RETURNING id, requester_id, title, description, category, priority, status, assignee_id, created_at, resolved_at
                """,
                (status, resolved_at, ticket_id),
            )

        if not row:
            return None

        result = self._serialize_ticket(row)
        if resolution:
            result["resolution"] = resolution
        logger.info("Updated ticket %s to status=%s", ticket_id, status)
        return result

    def list_tickets(
        self,
        status: Optional[str] = None,
        assignee_id: Optional[str] = None,
        requester_id: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict]:
        """
        List tickets with optional filters.

        Args:
            status: Filter by status
            assignee_id: Filter by assignee
            requester_id: Filter by requester
            category: Filter by category
            limit: Maximum results

        Returns:
            List of ticket dicts
        """
        from api.db.connection import execute_query

        conditions = []
        params = []

        if status:
            conditions.append("t.status = %s")
            params.append(status)
        if assignee_id:
            conditions.append("t.assignee_id = %s")
            params.append(assignee_id)
        if requester_id:
            conditions.append("t.requester_id = %s")
            params.append(requester_id)
        if category:
            conditions.append("t.category = %s")
            params.append(category)

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        params.append(limit)

        rows = execute_query(
            f"""
            SELECT
                t.id, t.requester_id, t.title, t.description, t.category,
                t.priority, t.status, t.assignee_id, t.created_at, t.resolved_at,
                u.name as requester_name
            FROM itsm_tickets t
            LEFT JOIN users u ON t.requester_id = u.id
            {where_clause}
            ORDER BY
                CASE t.priority
                    WHEN 'critical' THEN 1
                    WHEN 'high' THEN 2
                    WHEN 'medium' THEN 3
                    WHEN 'low' THEN 4
                END,
                t.created_at DESC
            LIMIT %s
            """,
            tuple(params),
        )
        return [self._serialize_ticket(row) for row in rows]

    def get_assets(self, assigned_to: Optional[str] = None, asset_type: Optional[str] = None) -> list[dict]:
        """
        List IT assets with optional filters.

        Args:
            assigned_to: Filter by employee UUID
            asset_type: Filter by asset type (laptop, monitor, etc.)

        Returns:
            List of asset dicts
        """
        from api.db.connection import execute_query

        conditions = []
        params = []

        if assigned_to:
            conditions.append("a.assigned_to = %s")
            params.append(assigned_to)
        if asset_type:
            conditions.append("a.type = %s")
            params.append(asset_type)

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

        rows = execute_query(
            f"""
            SELECT a.id, a.name, a.type, a.assigned_to, a.status, a.serial_number,
                   e.name as assigned_to_name, e.department as assigned_to_department
            FROM itsm_assets a
            LEFT JOIN hris_employees e ON a.assigned_to = e.id
            {where_clause}
            ORDER BY a.type, a.name
            """,
            tuple(params) if params else (),
        )
        return [self._serialize_asset(row) for row in rows]

    def assign_asset(self, asset_id: str, employee_id: str) -> Optional[dict]:
        """
        Assign an asset to an employee.

        Args:
            asset_id: UUID of the asset
            employee_id: UUID of the employee to assign to

        Returns:
            Updated asset dict or None if asset not found
        """
        from api.db.connection import execute_write

        row = execute_write(
            """
            UPDATE itsm_assets
            SET assigned_to = %s, status = 'assigned'
            WHERE id = %s
            RETURNING id, name, type, assigned_to, status, serial_number
            """,
            (employee_id, asset_id),
        )
        if not row:
            return None

        logger.info("Assigned asset %s to employee %s", asset_id, employee_id)
        return self._serialize_asset(row)

    def return_asset(self, asset_id: str) -> Optional[dict]:
        """Mark an asset as returned (available)."""
        from api.db.connection import execute_write

        row = execute_write(
            """
            UPDATE itsm_assets
            SET assigned_to = NULL, status = 'available'
            WHERE id = %s
            RETURNING id, name, type, assigned_to, status, serial_number
            """,
            (asset_id,),
        )
        return self._serialize_asset(row) if row else None

    @staticmethod
    def _serialize_ticket(row: dict) -> dict:
        result = dict(row)
        for field in ("id", "requester_id", "assignee_id"):
            if result.get(field):
                result[field] = str(result[field])
        for field in ("created_at", "resolved_at"):
            if result.get(field) and hasattr(result[field], "isoformat"):
                result[field] = result[field].isoformat()
        return result

    @staticmethod
    def _serialize_asset(row: dict) -> dict:
        result = dict(row)
        for field in ("id", "assigned_to"):
            if result.get(field):
                result[field] = str(result[field])
        return result


# Singleton instance
itsm = ITSMIntegration()
