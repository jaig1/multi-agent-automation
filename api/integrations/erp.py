"""
ERP Integration - Enterprise Resource Planning.
Wraps erp_orders and expense_requests database tables.
"""

import uuid
import logging
from typing import Optional
from datetime import datetime

from psycopg2.extras import Json

logger = logging.getLogger(__name__)

# Expense approval thresholds
EXPENSE_THRESHOLDS = {
    "low": 500,        # auto-approve
    "medium": 10000,   # manager approval
    "high": float("inf"),  # finance committee approval
}


def _get_expense_risk_level(amount: float) -> tuple[str, str]:
    """
    Determine risk level and required approver role for an expense.

    Returns:
        (risk_level, required_role) tuple
    """
    if amount < EXPENSE_THRESHOLDS["low"]:
        return "low", "auto"
    elif amount < EXPENSE_THRESHOLDS["medium"]:
        return "medium", "manager"
    else:
        return "high", "admin"


class ERPIntegration:
    """Provides order and expense management operations."""

    def get_order(self, order_id: str) -> Optional[dict]:
        """
        Retrieve a single order by ID.

        Args:
            order_id: UUID of the order

        Returns:
            Order dict with customer info, or None if not found
        """
        from api.db.connection import execute_one

        row = execute_one(
            """
            SELECT
                o.id, o.customer_id, o.items, o.total_amount, o.status, o.created_at,
                c.name as customer_name, c.email as customer_email, c.tier as customer_tier
            FROM erp_orders o
            JOIN crm_customers c ON o.customer_id = c.id
            WHERE o.id = %s
            """,
            (order_id,),
        )
        return self._serialize_order(row) if row else None

    def list_orders(
        self,
        customer_id: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict]:
        """
        List orders with optional filters.

        Args:
            customer_id: Filter by customer UUID
            status: Filter by order status
            limit: Maximum results

        Returns:
            List of order dicts
        """
        from api.db.connection import execute_query

        conditions = []
        params: list = []

        if customer_id:
            conditions.append("o.customer_id = %s")
            params.append(customer_id)
        if status:
            conditions.append("o.status = %s")
            params.append(status)

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        params.append(limit)

        rows = execute_query(
            f"""
            SELECT
                o.id, o.customer_id, o.items, o.total_amount, o.status, o.created_at,
                c.name as customer_name, c.tier as customer_tier
            FROM erp_orders o
            JOIN crm_customers c ON o.customer_id = c.id
            {where_clause}
            ORDER BY o.created_at DESC
            LIMIT %s
            """,
            tuple(params),
        )
        return [self._serialize_order(row) for row in rows]

    def create_order(
        self,
        customer_id: str,
        items: list[dict],
        total_amount: float,
    ) -> dict:
        """
        Create a new order record.

        Args:
            customer_id: UUID of the customer
            items: List of order line items [{"name": str, "qty": int, "unit_price": float}]
            total_amount: Total order amount

        Returns:
            Created order dict
        """
        from api.db.connection import execute_write

        order_id = str(uuid.uuid4())
        row = execute_write(
            """
            INSERT INTO erp_orders (id, customer_id, items, total_amount, status)
            VALUES (%s, %s, %s, %s, 'pending')
            RETURNING id, customer_id, items, total_amount, status, created_at
            """,
            (order_id, customer_id, Json(items), total_amount),
        )
        if not row:
            raise RuntimeError(f"Failed to create order for customer {customer_id}")

        logger.info("Created order %s for customer %s, amount=%.2f", order_id, customer_id, total_amount)
        return self._serialize_order(row)

    def submit_expense(
        self,
        employee_id: str,
        amount: float,
        category: str,
        description: str,
        receipt_url: Optional[str] = None,
    ) -> dict:
        """
        Submit a new expense reimbursement request.

        Applies automatic risk scoring and determines if approval is required.

        Args:
            employee_id: UUID of the employee submitting the expense
            amount: Expense amount in USD
            category: Expense category (travel, meals, software, hardware, training, etc.)
            description: Business justification for the expense
            receipt_url: Optional URL to the uploaded receipt

        Returns:
            Created expense dict including approval_required flag and risk level
        """
        from api.db.connection import execute_write

        risk_level, required_role = _get_expense_risk_level(amount)

        exp_id = str(uuid.uuid4())
        # Auto-approve low-risk expenses
        initial_status = "approved" if risk_level == "low" else "pending"

        row = execute_write(
            """
            INSERT INTO expense_requests
                (id, employee_id, amount, category, description, status, receipt_url)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, employee_id, amount, category, description, status, receipt_url, approver_id, created_at
            """,
            (exp_id, employee_id, amount, category, description, initial_status, receipt_url),
        )
        if not row:
            raise RuntimeError(f"Failed to submit expense for employee {employee_id}")

        result = self._serialize_expense(row)
        result["risk_level"] = risk_level
        result["approval_required"] = risk_level != "low"
        result["required_approver_role"] = required_role
        result["policy_note"] = self._get_policy_note(risk_level, amount)

        logger.info(
            "Submitted expense %s: $%.2f (%s) - risk=%s, approval_required=%s",
            exp_id, amount, category, risk_level, result["approval_required"]
        )
        return result

    def update_expense(
        self,
        expense_id: str,
        status: str,
        approver_id: Optional[str] = None,
    ) -> Optional[dict]:
        """
        Update expense status (approve, reject, or mark as reimbursed).

        Args:
            expense_id: UUID of the expense request
            status: New status (pending, approved, rejected, reimbursed)
            approver_id: Optional UUID of the approving user

        Returns:
            Updated expense dict or None if not found
        """
        from api.db.connection import execute_write

        if approver_id:
            row = execute_write(
                """
                UPDATE expense_requests
                SET status = %s, approver_id = %s
                WHERE id = %s
                RETURNING id, employee_id, amount, category, description, status, receipt_url, approver_id, created_at
                """,
                (status, approver_id, expense_id),
            )
        else:
            row = execute_write(
                """
                UPDATE expense_requests
                SET status = %s
                WHERE id = %s
                RETURNING id, employee_id, amount, category, description, status, receipt_url, approver_id, created_at
                """,
                (status, expense_id),
            )

        if not row:
            return None

        logger.info("Updated expense %s to status=%s", expense_id, status)
        return self._serialize_expense(row)

    def list_expenses(
        self,
        employee_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
        limit: int = 50,
    ) -> list[dict]:
        """
        List expense requests with optional filters.

        Args:
            employee_id: Filter by submitting employee
            status: Filter by status
            category: Filter by expense category
            limit: Maximum results

        Returns:
            List of expense dicts ordered by created_at DESC
        """
        from api.db.connection import execute_query

        conditions = []
        params: list = []

        if employee_id:
            conditions.append("e.employee_id = %s")
            params.append(employee_id)
        if status:
            conditions.append("e.status = %s")
            params.append(status)
        if category:
            conditions.append("e.category = %s")
            params.append(category)

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        params.append(limit)

        rows = execute_query(
            f"""
            SELECT
                e.id, e.employee_id, e.amount, e.category, e.description,
                e.status, e.receipt_url, e.approver_id, e.created_at,
                emp.name as employee_name, emp.department
            FROM expense_requests e
            LEFT JOIN hris_employees emp ON e.employee_id = emp.id
            {where_clause}
            ORDER BY e.created_at DESC
            LIMIT %s
            """,
            tuple(params),
        )
        return [self._serialize_expense(row) for row in rows]

    @staticmethod
    def _get_policy_note(risk_level: str, amount: float) -> str:
        if risk_level == "low":
            return f"Amount ${amount:.2f} is within auto-approval threshold ($500). Expense approved automatically."
        elif risk_level == "medium":
            return f"Amount ${amount:.2f} exceeds $500 threshold. Direct manager approval required within 5 business days."
        else:
            return f"Amount ${amount:.2f} exceeds $10,000 threshold. Finance committee approval required within 10 business days."

    @staticmethod
    def _serialize_order(row: dict) -> dict:
        result = dict(row)
        for field in ("id", "customer_id"):
            if result.get(field):
                result[field] = str(result[field])
        if result.get("created_at") and hasattr(result["created_at"], "isoformat"):
            result["created_at"] = result["created_at"].isoformat()
        if result.get("total_amount"):
            result["total_amount"] = float(result["total_amount"])
        return result

    @staticmethod
    def _serialize_expense(row: dict) -> dict:
        result = dict(row)
        for field in ("id", "employee_id", "approver_id"):
            if result.get(field):
                result[field] = str(result[field])
        if result.get("created_at") and hasattr(result["created_at"], "isoformat"):
            result["created_at"] = result["created_at"].isoformat()
        if result.get("amount"):
            result["amount"] = float(result["amount"])
        return result


# Singleton instance
erp = ERPIntegration()
