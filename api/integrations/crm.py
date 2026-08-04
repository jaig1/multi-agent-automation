"""
CRM Integration - Customer Relationship Management.
Wraps crm_customers and crm_cases database tables.
"""

import uuid
import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class CRMIntegration:
    """Provides customer and case management operations."""

    def get_customer(
        self,
        customer_id: Optional[str] = None,
        email: Optional[str] = None,
    ) -> Optional[dict]:
        """
        Retrieve a customer by ID or email address.

        Args:
            customer_id: UUID of the customer (optional)
            email: Customer email address (optional)

        Returns:
            Customer dict with case count, or None if not found
        """
        from api.db.connection import execute_one

        if customer_id:
            row = execute_one(
                """
                SELECT
                    c.id, c.name, c.email, c.phone, c.company, c.tier, c.created_at,
                    COUNT(cs.id) as total_cases,
                    SUM(CASE WHEN cs.status IN ('open', 'in_progress') THEN 1 ELSE 0 END) as open_cases
                FROM crm_customers c
                LEFT JOIN crm_cases cs ON c.id = cs.customer_id
                WHERE c.id = %s
                GROUP BY c.id, c.name, c.email, c.phone, c.company, c.tier, c.created_at
                """,
                (customer_id,),
            )
        elif email:
            row = execute_one(
                """
                SELECT
                    c.id, c.name, c.email, c.phone, c.company, c.tier, c.created_at,
                    COUNT(cs.id) as total_cases,
                    SUM(CASE WHEN cs.status IN ('open', 'in_progress') THEN 1 ELSE 0 END) as open_cases
                FROM crm_customers c
                LEFT JOIN crm_cases cs ON c.id = cs.customer_id
                WHERE c.email = %s
                GROUP BY c.id, c.name, c.email, c.phone, c.company, c.tier, c.created_at
                """,
                (email,),
            )
        else:
            raise ValueError("Either customer_id or email must be provided")

        return self._serialize_customer(row) if row else None

    def list_customers(
        self, tier: Optional[str] = None, search: Optional[str] = None, limit: int = 50
    ) -> list[dict]:
        """List customers with optional filtering."""
        from api.db.connection import execute_query

        conditions = []
        params: list = []

        if tier:
            conditions.append("c.tier = %s")
            params.append(tier)
        if search:
            conditions.append("(c.name ILIKE %s OR c.email ILIKE %s OR c.company ILIKE %s)")
            term = f"%{search}%"
            params.extend([term, term, term])

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        params.append(limit)

        rows = execute_query(
            f"""
            SELECT
                c.id, c.name, c.email, c.phone, c.company, c.tier, c.created_at,
                COUNT(cs.id) as total_cases
            FROM crm_customers c
            LEFT JOIN crm_cases cs ON c.id = cs.customer_id
            {where_clause}
            GROUP BY c.id, c.name, c.email, c.phone, c.company, c.tier, c.created_at
            ORDER BY c.tier DESC, c.name
            LIMIT %s
            """,
            tuple(params),
        )
        return [self._serialize_customer(row) for row in rows]

    def create_case(
        self,
        customer_id: str,
        subject: str,
        description: str,
        priority: str = "medium",
    ) -> dict:
        """
        Create a new support case for a customer.

        Args:
            customer_id: UUID of the customer
            subject: Brief case subject line
            description: Full description of the issue
            priority: Case priority (low, medium, high, critical)

        Returns:
            Created case dict
        """
        from api.db.connection import execute_write

        case_id = str(uuid.uuid4())
        row = execute_write(
            """
            INSERT INTO crm_cases (id, customer_id, subject, status, priority, description)
            VALUES (%s, %s, %s, 'open', %s, %s)
            RETURNING id, customer_id, subject, status, priority, description, resolution, agent_id, created_at, resolved_at
            """,
            (case_id, customer_id, subject, priority, description),
        )
        if not row:
            raise RuntimeError(f"Failed to create case for customer {customer_id}")

        result = self._serialize_case(row)
        result["case_number"] = f"CRM-{case_id[:8].upper()}"
        logger.info("Created CRM case: %s for customer %s", result["case_number"], customer_id)
        return result

    def update_case(
        self,
        case_id: str,
        status: str,
        resolution: Optional[str] = None,
        agent_id: Optional[str] = None,
    ) -> Optional[dict]:
        """
        Update a case status and optionally add resolution notes.

        Args:
            case_id: UUID of the case to update
            status: New status (open, in_progress, resolved, closed)
            resolution: Optional resolution summary
            agent_id: Optional UUID of the agent handling the case

        Returns:
            Updated case dict or None if not found
        """
        from api.db.connection import execute_write

        resolved_at = datetime.now() if status in ("resolved", "closed") else None

        set_parts = ["status = %s", "resolved_at = %s"]
        params: list = [status, resolved_at]

        if resolution:
            set_parts.append("resolution = %s")
            params.append(resolution)
        if agent_id:
            set_parts.append("agent_id = %s")
            params.append(agent_id)

        params.append(case_id)

        row = execute_write(
            f"""
            UPDATE crm_cases
            SET {', '.join(set_parts)}
            WHERE id = %s
            RETURNING id, customer_id, subject, status, priority, description, resolution, agent_id, created_at, resolved_at
            """,
            tuple(params),
        )
        if not row:
            return None

        logger.info("Updated case %s to status=%s", case_id, status)
        return self._serialize_case(row)

    def list_cases(
        self,
        customer_id: Optional[str] = None,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        agent_id: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict]:
        """
        List cases with optional filters.

        Args:
            customer_id: Filter by customer
            status: Filter by status
            priority: Filter by priority
            agent_id: Filter by assigned agent
            limit: Maximum results

        Returns:
            List of case dicts ordered by priority then created_at
        """
        from api.db.connection import execute_query

        conditions = []
        params: list = []

        if customer_id:
            conditions.append("c.customer_id = %s")
            params.append(customer_id)
        if status:
            conditions.append("c.status = %s")
            params.append(status)
        if priority:
            conditions.append("c.priority = %s")
            params.append(priority)
        if agent_id:
            conditions.append("c.agent_id = %s")
            params.append(agent_id)

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        params.append(limit)

        rows = execute_query(
            f"""
            SELECT
                c.id, c.customer_id, c.subject, c.status, c.priority,
                c.description, c.resolution, c.agent_id, c.created_at, c.resolved_at,
                cu.name as customer_name, cu.company, cu.tier
            FROM crm_cases c
            LEFT JOIN crm_customers cu ON c.customer_id = cu.id
            {where_clause}
            ORDER BY
                CASE c.priority
                    WHEN 'critical' THEN 1
                    WHEN 'high' THEN 2
                    WHEN 'medium' THEN 3
                    WHEN 'low' THEN 4
                END,
                c.created_at DESC
            LIMIT %s
            """,
            tuple(params),
        )
        return [self._serialize_case(row) for row in rows]

    @staticmethod
    def _serialize_customer(row: dict) -> dict:
        result = dict(row)
        if result.get("id"):
            result["id"] = str(result["id"])
        if result.get("created_at") and hasattr(result["created_at"], "isoformat"):
            result["created_at"] = result["created_at"].isoformat()
        result["total_cases"] = int(result.get("total_cases") or 0)
        result["open_cases"] = int(result.get("open_cases") or 0)
        return result

    @staticmethod
    def _serialize_case(row: dict) -> dict:
        result = dict(row)
        for field in ("id", "customer_id", "agent_id"):
            if result.get(field):
                result[field] = str(result[field])
        for field in ("created_at", "resolved_at"):
            if result.get(field) and hasattr(result[field], "isoformat"):
                result[field] = result[field].isoformat()
        return result


# Singleton instance
crm = CRMIntegration()
