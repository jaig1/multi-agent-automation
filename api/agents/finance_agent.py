"""
Finance Agent - Handles expense management and financial workflows via Anthropic tool use API.

Capabilities:
  - Expense submission with automatic risk-based approval routing
  - Expense list and status queries
  - Order status lookups
  - Financial compliance checking
"""

import json
import logging
import os

import anthropic

from api.prompts.registry import prompt_registry
from api.integrations.erp import erp
from api.audit.logger import audit_logger

logger = logging.getLogger(__name__)

# ── Tool Definitions ───────────────────────────────────────────────────────────

FINANCE_TOOLS = [
    {
        "name": "submit_expense",
        "description": (
            "Submit an expense reimbursement request. Automatically determines risk level and approval requirements "
            "based on amount: <$500 auto-approved, $500-$10k needs manager, >$10k needs finance committee."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "UUID of the employee submitting the expense"},
                "amount": {"type": "number", "description": "Expense amount in USD"},
                "category": {
                    "type": "string",
                    "enum": ["travel", "meals", "software", "hardware", "training", "marketing", "office_supplies", "other"],
                    "description": "Expense category",
                },
                "description": {"type": "string", "description": "Business justification for the expense"},
                "receipt_url": {"type": "string", "description": "Optional URL to uploaded receipt"},
            },
            "required": ["employee_id", "amount", "category", "description"],
        },
    },
    {
        "name": "list_expenses",
        "description": "List expense requests with optional filters by employee, status, or category.",
        "input_schema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "Optional employee UUID to filter"},
                "status": {"type": "string", "enum": ["pending", "approved", "rejected", "reimbursed"]},
                "category": {"type": "string", "description": "Optional category filter"},
                "limit": {"type": "integer", "description": "Maximum results (default 20)"},
            },
        },
    },
    {
        "name": "update_expense",
        "description": "Update an expense request status (approve, reject, or mark as reimbursed).",
        "input_schema": {
            "type": "object",
            "properties": {
                "expense_id": {"type": "string", "description": "UUID of the expense to update"},
                "status": {
                    "type": "string",
                    "enum": ["pending", "approved", "rejected", "reimbursed"],
                    "description": "New expense status",
                },
                "approver_id": {"type": "string", "description": "Optional UUID of the approving user"},
            },
            "required": ["expense_id", "status"],
        },
    },
    {
        "name": "get_order",
        "description": "Retrieve a specific order by its ID, including line items and customer info.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "UUID of the order to retrieve"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "list_orders",
        "description": "List orders with optional filters by customer or status.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "Optional customer UUID to filter"},
                "status": {
                    "type": "string",
                    "enum": ["pending", "processing", "shipped", "delivered", "cancelled"],
                },
                "limit": {"type": "integer", "description": "Maximum results (default 20)"},
            },
        },
    },
]


def _execute_finance_tool(tool_name: str, tool_input: dict) -> dict:
    """Execute a finance tool call and return the result."""
    if tool_name == "submit_expense":
        return erp.submit_expense(
            employee_id=tool_input["employee_id"],
            amount=float(tool_input["amount"]),
            category=tool_input["category"],
            description=tool_input["description"],
            receipt_url=tool_input.get("receipt_url"),
        )

    elif tool_name == "list_expenses":
        results = erp.list_expenses(
            employee_id=tool_input.get("employee_id"),
            status=tool_input.get("status"),
            category=tool_input.get("category"),
            limit=tool_input.get("limit", 20),
        )
        return {"expenses": results, "count": len(results)}

    elif tool_name == "update_expense":
        result = erp.update_expense(
            expense_id=tool_input["expense_id"],
            status=tool_input["status"],
            approver_id=tool_input.get("approver_id"),
        )
        return result or {"error": f"Expense {tool_input['expense_id']} not found"}

    elif tool_name == "get_order":
        result = erp.get_order(tool_input["order_id"])
        return result or {"error": f"Order {tool_input['order_id']} not found"}

    elif tool_name == "list_orders":
        results = erp.list_orders(
            customer_id=tool_input.get("customer_id"),
            status=tool_input.get("status"),
            limit=tool_input.get("limit", 20),
        )
        return {"orders": results, "count": len(results)}

    else:
        return {"error": f"Unknown finance tool: {tool_name}"}


class FinanceAgent:
    """
    Finance Agent that uses the Anthropic tool use API to handle expense and order workflows.
    Implements risk-based approval thresholds per company policy.
    """

    domain = "finance"

    def __init__(self):
        self.client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model = "claude-haiku-4-5"

    def run(
        self,
        task: str,
        context: str = "",
        user_id: str = "",
        workflow_id: str = "",
        session_id: str = "",
    ) -> dict:
        """
        Execute a finance task using the LLM + tool use loop.

        Args:
            task: The finance task description
            context: RAG context from expense/finance policy knowledge base
            user_id: UUID of the requesting user
            workflow_id: UUID of the parent workflow
            session_id: UUID of the conversation session

        Returns:
            dict with: output, tool_calls, steps, approval_required, risk_level, domain
        """
        system_prompt = prompt_registry.get("finance_agent_system")
        if context:
            system_prompt += f"\n\n{context}"

        messages = [{"role": "user", "content": task}]
        tool_calls = []
        steps = []
        approval_required = False
        risk_level = "low"
        max_iterations = 6

        audit_logger.log_agent_invoked(
            user_id=user_id,
            agent_name="finance_agent",
            workflow_id=workflow_id,
            task_preview=task,
            session_id=session_id,
        )

        for iteration in range(max_iterations):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=system_prompt,
                tools=FINANCE_TOOLS,
                messages=messages,
            )

            steps.append({
                "iteration": iteration + 1,
                "stop_reason": response.stop_reason,
                "agent": "finance_agent",
            })

            if response.stop_reason == "end_turn":
                final_text = ""
                for block in response.content:
                    if hasattr(block, "text"):
                        final_text += block.text
                return {
                    "output": final_text,
                    "tool_calls": tool_calls,
                    "steps": steps,
                    "approval_required": approval_required,
                    "risk_level": risk_level,
                    "domain": self.domain,
                }

            if response.stop_reason == "tool_use":
                messages.append({"role": "assistant", "content": response.content})

                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        tool_name = block.name
                        tool_input = block.input

                        audit_logger.log_tool_called(
                            user_id=user_id,
                            tool_name=tool_name,
                            workflow_id=workflow_id,
                            args_preview=tool_input,
                            session_id=session_id,
                        )

                        try:
                            result = _execute_finance_tool(tool_name, dict(tool_input))

                            # Capture approval requirements from submit_expense results
                            if tool_name == "submit_expense" and isinstance(result, dict):
                                if result.get("approval_required"):
                                    approval_required = True
                                    risk_level = result.get("risk_level", "medium")
                                    logger.info(
                                        "Finance agent: expense requires approval. Risk=%s, Amount=%.2f",
                                        risk_level, tool_input.get("amount", 0)
                                    )

                        except Exception as e:
                            logger.error("Finance tool %s failed: %s", tool_name, e)
                            result = {"error": str(e)}

                        tool_calls.append({
                            "tool": tool_name,
                            "input": tool_input,
                            "output": result,
                        })

                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result, default=str),
                        })

                        steps.append({
                            "agent": "finance_agent",
                            "tool_call": tool_name,
                            "tool_input": tool_input,
                            "tool_result_preview": str(result)[:200],
                        })

                messages.append({"role": "user", "content": tool_results})

        return {
            "output": "Finance task processing complete. Review tool calls for details.",
            "tool_calls": tool_calls,
            "steps": steps,
            "approval_required": approval_required,
            "risk_level": risk_level,
            "domain": self.domain,
        }
