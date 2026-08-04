"""
Customer Agent - Handles customer service workflows via Anthropic tool use API.

Capabilities:
  - Customer lookup and profile retrieval
  - Case creation and management
  - Refund and complaint processing with policy-guided decisions
  - Order status inquiries
  - Resolution drafting with empathetic tone
"""

import json
import logging
import os

import anthropic

from api.prompts.registry import prompt_registry
from api.integrations.crm import crm
from api.integrations.erp import erp
from api.audit.logger import audit_logger

logger = logging.getLogger(__name__)

# ── Tool Definitions ───────────────────────────────────────────────────────────

CUSTOMER_TOOLS = [
    {
        "name": "get_customer",
        "description": "Look up a customer by their ID or email address. Returns profile, tier, and case history summary.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "Customer UUID (use this or email)"},
                "email": {"type": "string", "description": "Customer email address (use this or customer_id)"},
            },
        },
    },
    {
        "name": "create_case",
        "description": "Create a new support case for a customer to track their issue.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "UUID of the customer"},
                "subject": {"type": "string", "description": "Brief case subject (under 100 chars)"},
                "description": {"type": "string", "description": "Full description of the customer's issue"},
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "Case priority based on severity and customer tier",
                },
            },
            "required": ["customer_id", "subject", "description", "priority"],
        },
    },
    {
        "name": "update_case",
        "description": "Update a case status, add resolution notes, or assign it to an agent.",
        "input_schema": {
            "type": "object",
            "properties": {
                "case_id": {"type": "string", "description": "UUID of the case to update"},
                "status": {
                    "type": "string",
                    "enum": ["open", "in_progress", "resolved", "closed"],
                    "description": "New case status",
                },
                "resolution": {"type": "string", "description": "Resolution summary or steps taken"},
                "agent_id": {"type": "string", "description": "Optional UUID of the handling agent"},
            },
            "required": ["case_id", "status"],
        },
    },
    {
        "name": "list_cases",
        "description": "List support cases for a customer or with status/priority filters.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "string", "description": "Filter by customer UUID"},
                "status": {"type": "string", "enum": ["open", "in_progress", "resolved", "closed"]},
                "priority": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
                "limit": {"type": "integer", "description": "Maximum results (default 20)"},
            },
        },
    },
    {
        "name": "get_order",
        "description": "Retrieve order details by order ID, including line items, status, and customer info.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "UUID of the order"},
            },
            "required": ["order_id"],
        },
    },
]


def _execute_customer_tool(tool_name: str, tool_input: dict) -> dict:
    """Execute a customer service tool call and return the result."""
    if tool_name == "get_customer":
        result = crm.get_customer(
            customer_id=tool_input.get("customer_id"),
            email=tool_input.get("email"),
        )
        return result or {"error": "Customer not found"}

    elif tool_name == "create_case":
        return crm.create_case(
            customer_id=tool_input["customer_id"],
            subject=tool_input["subject"],
            description=tool_input["description"],
            priority=tool_input.get("priority", "medium"),
        )

    elif tool_name == "update_case":
        result = crm.update_case(
            case_id=tool_input["case_id"],
            status=tool_input["status"],
            resolution=tool_input.get("resolution"),
            agent_id=tool_input.get("agent_id"),
        )
        return result or {"error": f"Case {tool_input['case_id']} not found"}

    elif tool_name == "list_cases":
        results = crm.list_cases(
            customer_id=tool_input.get("customer_id"),
            status=tool_input.get("status"),
            priority=tool_input.get("priority"),
            limit=tool_input.get("limit", 20),
        )
        return {"cases": results, "count": len(results)}

    elif tool_name == "get_order":
        result = erp.get_order(tool_input["order_id"])
        return result or {"error": f"Order {tool_input['order_id']} not found"}

    else:
        return {"error": f"Unknown customer tool: {tool_name}"}


class CustomerAgent:
    """
    Customer Service Agent that uses the Anthropic tool use API.
    Handles complaints, orders, refunds, and case management
    with empathetic, policy-guided responses.
    """

    domain = "customer"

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
        Execute a customer service task using the LLM + tool use loop.

        Args:
            task: The customer service task description
            context: RAG context from customer/refund policy knowledge base
            user_id: UUID of the handling agent (for audit)
            workflow_id: UUID of the parent workflow
            session_id: UUID of the conversation session

        Returns:
            dict with: output, tool_calls, steps, domain
        """
        system_prompt = prompt_registry.get("customer_agent_system")
        if context:
            system_prompt += f"\n\n{context}"

        messages = [{"role": "user", "content": task}]
        tool_calls = []
        steps = []
        max_iterations = 6

        audit_logger.log_agent_invoked(
            user_id=user_id,
            agent_name="customer_agent",
            workflow_id=workflow_id,
            task_preview=task,
            session_id=session_id,
        )

        for iteration in range(max_iterations):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=system_prompt,
                tools=CUSTOMER_TOOLS,
                messages=messages,
            )

            steps.append({
                "iteration": iteration + 1,
                "stop_reason": response.stop_reason,
                "agent": "customer_agent",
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
                            result = _execute_customer_tool(tool_name, dict(tool_input))
                        except Exception as e:
                            logger.error("Customer tool %s failed: %s", tool_name, e)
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
                            "agent": "customer_agent",
                            "tool_call": tool_name,
                            "tool_input": tool_input,
                            "tool_result_preview": str(result)[:200],
                        })

                messages.append({"role": "user", "content": tool_results})

        return {
            "output": "Customer service task processing complete.",
            "tool_calls": tool_calls,
            "steps": steps,
            "domain": self.domain,
        }
