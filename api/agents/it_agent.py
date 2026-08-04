"""
IT Agent - Handles IT service management workflows via the Anthropic tool use API.

Capabilities:
  - Access provisioning (with auto-approval for standard, requires approval for privileged)
  - Ticket creation and management
  - Asset assignment
  - Security incident handling
"""

import json
import logging
import os
from typing import Optional

import anthropic

from api.prompts.registry import prompt_registry
from api.integrations.itsm import itsm
from api.audit.logger import audit_logger

logger = logging.getLogger(__name__)

# ── Tool Definitions ───────────────────────────────────────────────────────────

IT_TOOLS = [
    {
        "name": "create_ticket",
        "description": "Create a new IT service ticket for technical issues, access requests, hardware problems, etc.",
        "input_schema": {
            "type": "object",
            "properties": {
                "requester_id": {"type": "string", "description": "UUID of the user requesting support"},
                "title": {"type": "string", "description": "Short description of the issue or request"},
                "description": {"type": "string", "description": "Full description with all relevant details"},
                "category": {
                    "type": "string",
                    "enum": ["networking", "hardware", "software", "access", "security", "infrastructure", "database", "cloud", "other"],
                    "description": "Category of the issue",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "Ticket priority level",
                },
            },
            "required": ["requester_id", "title", "description", "category", "priority"],
        },
    },
    {
        "name": "get_ticket",
        "description": "Retrieve a ticket by its ID including status, assignee, and requester information.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string", "description": "UUID of the ticket to retrieve"},
            },
            "required": ["ticket_id"],
        },
    },
    {
        "name": "update_ticket",
        "description": "Update a ticket's status, assign it to a team member, or add resolution notes.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {"type": "string", "description": "UUID of the ticket to update"},
                "status": {
                    "type": "string",
                    "enum": ["open", "in_progress", "resolved", "closed"],
                    "description": "New ticket status",
                },
                "assignee_id": {"type": "string", "description": "Optional UUID of the user to assign the ticket to"},
                "resolution": {"type": "string", "description": "Optional resolution notes or steps taken"},
            },
            "required": ["ticket_id", "status"],
        },
    },
    {
        "name": "list_tickets",
        "description": "List IT tickets with optional filters by status, category, or assignee.",
        "input_schema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["open", "in_progress", "resolved", "closed"]},
                "category": {"type": "string"},
                "limit": {"type": "integer", "description": "Maximum number of tickets to return (default 20)"},
            },
        },
    },
    {
        "name": "get_assets",
        "description": "List IT assets (laptops, monitors, etc.) with optional filters by employee or type.",
        "input_schema": {
            "type": "object",
            "properties": {
                "assigned_to": {"type": "string", "description": "Optional employee UUID to filter by assignee"},
                "asset_type": {"type": "string", "description": "Optional asset type filter (laptop, monitor, phone, etc.)"},
            },
        },
    },
    {
        "name": "assign_asset",
        "description": "Assign an IT asset to an employee (e.g., provision a laptop for a new hire).",
        "input_schema": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string", "description": "UUID of the asset to assign"},
                "employee_id": {"type": "string", "description": "UUID of the employee to assign the asset to"},
            },
            "required": ["asset_id", "employee_id"],
        },
    },
]

# High-risk keywords that trigger approval requirement
HIGH_RISK_KEYWORDS = [
    "admin", "root", "sudo", "production", "prod", "cluster-admin",
    "administrator", "superuser", "privileged", "firewall", "security group",
    "iam", "aws", "gcp", "azure", "kubernetes", "k8s", "database admin",
]


def _requires_approval(task: str, category: str) -> bool:
    """Check if this IT task requires human approval."""
    task_lower = task.lower()
    return (
        category == "access"
        and any(keyword in task_lower for keyword in HIGH_RISK_KEYWORDS)
    )


def _execute_it_tool(tool_name: str, tool_input: dict) -> dict:
    """Execute an IT tool call and return the result."""
    if tool_name == "create_ticket":
        return itsm.create_ticket(
            requester_id=tool_input["requester_id"],
            title=tool_input["title"],
            description=tool_input["description"],
            category=tool_input.get("category", "other"),
            priority=tool_input.get("priority", "medium"),
        )

    elif tool_name == "get_ticket":
        result = itsm.get_ticket(tool_input["ticket_id"])
        return result or {"error": f"Ticket {tool_input['ticket_id']} not found"}

    elif tool_name == "update_ticket":
        return itsm.update_ticket(
            ticket_id=tool_input["ticket_id"],
            status=tool_input["status"],
            assignee_id=tool_input.get("assignee_id"),
            resolution=tool_input.get("resolution"),
        ) or {"error": "Ticket not found"}

    elif tool_name == "list_tickets":
        return {
            "tickets": itsm.list_tickets(
                status=tool_input.get("status"),
                category=tool_input.get("category"),
                limit=tool_input.get("limit", 20),
            )
        }

    elif tool_name == "get_assets":
        return {
            "assets": itsm.get_assets(
                assigned_to=tool_input.get("assigned_to"),
                asset_type=tool_input.get("asset_type"),
            )
        }

    elif tool_name == "assign_asset":
        result = itsm.assign_asset(tool_input["asset_id"], tool_input["employee_id"])
        return result or {"error": "Asset not found or already assigned"}

    else:
        return {"error": f"Unknown IT tool: {tool_name}"}


class ITAgent:
    """
    IT Agent that uses the Anthropic tool use API to handle IT service management workflows.
    Automatically flags privileged access requests for human approval.
    """

    domain = "it"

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
        Execute an IT service management task using the LLM + tool use loop.

        Args:
            task: The IT task description
            context: RAG context string from IT knowledge base
            user_id: UUID of the requesting user (for audit)
            workflow_id: UUID of the parent workflow
            session_id: UUID of the conversation session

        Returns:
            dict with: output, tool_calls, steps, approval_required, domain
        """
        system_prompt = prompt_registry.get("it_agent_system")
        if context:
            system_prompt += f"\n\n{context}"

        messages = [{"role": "user", "content": task}]
        tool_calls = []
        steps = []
        approval_required = False
        max_iterations = 6

        audit_logger.log_agent_invoked(
            user_id=user_id,
            agent_name="it_agent",
            workflow_id=workflow_id,
            task_preview=task,
            session_id=session_id,
        )

        for iteration in range(max_iterations):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=system_prompt,
                tools=IT_TOOLS,
                messages=messages,
            )

            steps.append({
                "iteration": iteration + 1,
                "stop_reason": response.stop_reason,
                "agent": "it_agent",
            })

            if response.stop_reason == "end_turn":
                final_text = ""
                for block in response.content:
                    if hasattr(block, "text"):
                        final_text += block.text

                # Check if the response mentions approval being required
                if any(kw in final_text.lower() for kw in ["approval required", "requires approval", "escalat"]):
                    approval_required = True

                return {
                    "output": final_text,
                    "tool_calls": tool_calls,
                    "steps": steps,
                    "approval_required": approval_required,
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

                        # Check for privileged access requests
                        if tool_name == "create_ticket" and _requires_approval(
                            tool_input.get("description", "") + tool_input.get("title", ""),
                            tool_input.get("category", ""),
                        ):
                            approval_required = True
                            logger.info("IT agent flagged privileged access request for approval")

                        try:
                            result = _execute_it_tool(tool_name, dict(tool_input))
                        except Exception as e:
                            logger.error("IT tool %s failed: %s", tool_name, e)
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
                            "agent": "it_agent",
                            "tool_call": tool_name,
                            "tool_input": tool_input,
                            "tool_result_preview": str(result)[:200],
                        })

                messages.append({"role": "user", "content": tool_results})

        return {
            "output": "IT task processing complete. Review tool calls for details.",
            "tool_calls": tool_calls,
            "steps": steps,
            "approval_required": approval_required,
            "domain": self.domain,
        }
