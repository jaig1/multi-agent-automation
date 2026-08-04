"""
HRIS Integration - Human Resources Information System.
Wraps hris_employees and hris_payroll database tables.
"""

import uuid
import logging
from typing import Optional
from datetime import datetime

from psycopg2.extras import Json

logger = logging.getLogger(__name__)


class HRISIntegration:
    """Provides CRUD operations for HR employee and payroll data."""

    def get_employee(self, employee_id: str) -> Optional[dict]:
        """
        Retrieve a single employee by ID.

        Args:
            employee_id: UUID of the employee

        Returns:
            Employee dict or None if not found
        """
        from api.db.connection import execute_one
        row = execute_one(
            """
            SELECT
                e.id, e.user_id, e.name, e.email, e.department, e.title,
                e.manager_id, e.salary, e.start_date, e.status,
                m.name as manager_name
            FROM hris_employees e
            LEFT JOIN hris_employees m ON e.manager_id = m.id
            WHERE e.id = %s
            """,
            (employee_id,),
        )
        if not row:
            return None
        return self._serialize_employee(row)

    def search_employees(self, query: str, department: Optional[str] = None,
                         status: str = "active") -> list[dict]:
        """
        Search employees by name, email, title, or department.

        Args:
            query: Search string
            department: Optional department filter
            status: Employee status filter (default: active)

        Returns:
            List of matching employee dicts
        """
        from api.db.connection import execute_query

        search_term = f"%{query}%"
        if department:
            rows = execute_query(
                """
                SELECT e.id, e.user_id, e.name, e.email, e.department, e.title,
                       e.manager_id, e.salary, e.start_date, e.status,
                       m.name as manager_name
                FROM hris_employees e
                LEFT JOIN hris_employees m ON e.manager_id = m.id
                WHERE e.status = %s
                  AND e.department = %s
                  AND (e.name ILIKE %s OR e.email ILIKE %s OR e.title ILIKE %s)
                ORDER BY e.name
                LIMIT 20
                """,
                (status, department, search_term, search_term, search_term),
            )
        else:
            rows = execute_query(
                """
                SELECT e.id, e.user_id, e.name, e.email, e.department, e.title,
                       e.manager_id, e.salary, e.start_date, e.status,
                       m.name as manager_name
                FROM hris_employees e
                LEFT JOIN hris_employees m ON e.manager_id = m.id
                WHERE e.status = %s
                  AND (e.name ILIKE %s OR e.email ILIKE %s OR e.title ILIKE %s)
                ORDER BY e.name
                LIMIT 20
                """,
                (status, search_term, search_term, search_term),
            )
        return [self._serialize_employee(row) for row in rows]

    def create_employee(self, data: dict) -> dict:
        """
        Create a new employee record.

        Required fields: name, email, department, title, start_date
        Optional: user_id, manager_id, salary, status

        Args:
            data: Employee data dict

        Returns:
            Created employee dict
        """
        from api.db.connection import execute_write
        emp_id = str(uuid.uuid4())
        row = execute_write(
            """
            INSERT INTO hris_employees
                (id, user_id, name, email, department, title, manager_id, salary, start_date, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, user_id, name, email, department, title, manager_id, salary, start_date, status
            """,
            (
                emp_id,
                data.get("user_id"),
                data["name"],
                data["email"],
                data["department"],
                data["title"],
                data.get("manager_id"),
                data.get("salary"),
                data.get("start_date", datetime.now().date()),
                data.get("status", "active"),
            ),
        )
        if not row:
            raise RuntimeError("Failed to create employee record")

        logger.info("Created employee record: %s (%s)", row["name"], emp_id)
        return self._serialize_employee(row)

    def update_employee(self, employee_id: str, data: dict) -> Optional[dict]:
        """
        Update an existing employee record.

        Args:
            employee_id: UUID of the employee to update
            data: Fields to update (only provided fields are changed)

        Returns:
            Updated employee dict or None if not found
        """
        from api.db.connection import execute_write

        # Build dynamic SET clause from provided fields
        allowed_fields = {"name", "email", "department", "title", "manager_id", "salary", "status", "user_id"}
        updates = {k: v for k, v in data.items() if k in allowed_fields}

        if not updates:
            return self.get_employee(employee_id)

        set_clause = ", ".join(f"{field} = %s" for field in updates.keys())
        values = list(updates.values()) + [employee_id]

        row = execute_write(
            f"""
            UPDATE hris_employees
            SET {set_clause}
            WHERE id = %s
            RETURNING id, user_id, name, email, department, title, manager_id, salary, start_date, status
            """,
            tuple(values),
        )
        if not row:
            return None

        logger.info("Updated employee record: %s", employee_id)
        return self._serialize_employee(row)

    def get_org_chart(self, department: Optional[str] = None) -> dict:
        """
        Build an organizational chart, optionally filtered by department.

        Args:
            department: Optional department name to filter

        Returns:
            Dict with tree structure: {employee, reports: [...]}
        """
        from api.db.connection import execute_query

        if department:
            rows = execute_query(
                """
                SELECT id, name, email, department, title, manager_id, status
                FROM hris_employees
                WHERE department = %s AND status = 'active'
                ORDER BY name
                """,
                (department,),
            )
        else:
            rows = execute_query(
                """
                SELECT id, name, email, department, title, manager_id, status
                FROM hris_employees
                WHERE status = 'active'
                ORDER BY name
                """
            )

        # Build adjacency list
        employees = {str(row["id"]): dict(row) for row in rows}
        children: dict[str, list] = {eid: [] for eid in employees}

        roots = []
        for eid, emp in employees.items():
            mid = str(emp.get("manager_id") or "")
            if mid and mid in employees:
                children[mid].append(eid)
            else:
                roots.append(eid)

        def build_tree(eid: str) -> dict:
            emp = employees[eid]
            return {
                "id": eid,
                "name": emp["name"],
                "title": emp["title"],
                "department": emp["department"],
                "email": emp["email"],
                "reports": [build_tree(child_id) for child_id in children.get(eid, [])],
            }

        return {
            "department": department or "All Departments",
            "total_employees": len(employees),
            "org_chart": [build_tree(root_id) for root_id in roots],
        }

    def process_payroll(self, employee_id: str, period: str, amount: float) -> dict:
        """
        Create a payroll record for an employee.

        Args:
            employee_id: UUID of the employee
            period: Pay period string (e.g. '2024-01', '2024-Q1')
            amount: Gross pay amount

        Returns:
            Created payroll record dict
        """
        from api.db.connection import execute_write

        row = execute_write(
            """
            INSERT INTO hris_payroll (employee_id, period, amount, status)
            VALUES (%s, %s, %s, 'pending')
            RETURNING id, employee_id, period, amount, status, processed_at
            """,
            (employee_id, period, amount),
        )
        if not row:
            raise RuntimeError(f"Failed to create payroll record for employee {employee_id}")

        result = dict(row)
        result["id"] = str(result["id"])
        result["employee_id"] = str(result["employee_id"])
        logger.info("Created payroll record for employee %s, period %s, amount %.2f", employee_id, period, amount)
        return result

    def get_payroll_history(self, employee_id: str, limit: int = 12) -> list[dict]:
        """Get payroll history for an employee."""
        from api.db.connection import execute_query
        rows = execute_query(
            """
            SELECT id, employee_id, period, amount, status, processed_at
            FROM hris_payroll
            WHERE employee_id = %s
            ORDER BY period DESC
            LIMIT %s
            """,
            (employee_id, limit),
        )
        result = []
        for row in rows:
            r = dict(row)
            r["id"] = str(r["id"])
            r["employee_id"] = str(r["employee_id"])
            result.append(r)
        return result

    @staticmethod
    def _serialize_employee(row: dict) -> dict:
        """Convert a DB row dict to a clean employee dict."""
        result = dict(row)
        for field in ("id", "user_id", "manager_id"):
            if result.get(field):
                result[field] = str(result[field])
        if result.get("start_date"):
            result["start_date"] = result["start_date"].isoformat() if hasattr(result["start_date"], "isoformat") else result["start_date"]
        if result.get("salary"):
            result["salary"] = float(result["salary"])
        return result


# Singleton instance
hris = HRISIntegration()
