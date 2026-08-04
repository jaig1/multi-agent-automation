"""
HR Agent - Handles human resources workflows via the Anthropic tool use API.

Capabilities:
  - New hire onboarding: creates HRIS record, coordinates IT access
  - Policy questions: uses RAG context to answer with citations
  - Offboarding: updates employee status, flags for IT access revocation
  - Payroll queries: looks up payroll history
  - Employee search and org chart queries
"""

import json
import logging
import os
from typing import Optional, AsyncGenerator

import anthropic

from api.prompts.registry import prompt_registry
from api.integrations.hris import hris
from api.rag.retriever import rag_retriever
from api.audit.logger import audit_logger

logger = logging.getLogger(__name__)

# ── Tool Definitions ───────────────────────────────────────────────────────────

HR_TOOLS = [
    {
        "name": "get_employee",
        "description": "Retrieve a single employee record by their ID. Returns full profile including department, title, manager, and salary.",
        "input_schema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "UUID of the employee to retrieve"},
            },
            "required": ["employee_id"],
        },
    },
    {
        "name": "search_employees",
        "description": "Search for employees by name, email, title, or department. Returns matching records.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query (name, email, title, or keyword)"},
                "department": {"type": "string", "description": "Optional department filter (HR, IT, Finance, etc.)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "create_employee",
        "description": "Create a new employee record in the HRIS system. Use for new hire onboarding.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Full name of the employee"},
                "email": {"type": "string", "description": "Work email address"},
                "department": {"type": "string", "description": "Department (Engineering, HR, Finance, etc.)"},
                "title": {"type": "string", "description": "Job title"},
                "start_date": {"type": "string", "description": "Employment start date (YYYY-MM-DD)"},
                "salary": {"type": "number", "description": "Annual salary in USD"},
                "manager_id": {"type": "string", "description": "Optional UUID of the employee's manager"},
            },
            "required": ["name", "email", "department", "title", "start_date"],
        },
    },
    {
        "name": "update_employee",
        "description": "Update an existing employee record (status, title, department, manager, salary).",
        "input_schema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "UUID of the employee to update"},
                "status": {"type": "string", "enum": ["active", "inactive", "terminated"]},
                "title": {"type": "string", "description": "New job title"},
                "department": {"type": "string", "description": "New department"},
                "salary": {"type": "number", "description": "New salary amount"},
                "manager_id": {"type": "string", "description": "New manager UUID"},
            },
            "required": ["employee_id"],
        },
    },
    {
        "name": "get_org_chart",
        "description": "Get the organizational chart, optionally filtered by department.",
        "input_schema": {
            "type": "object",
            "properties": {
                "department": {"type": "string", "description": "Optional department to filter (returns all if omitted)"},
            },
        },
    },
    {
        "name": "process_payroll",
        "description": "Create a payroll record for an employee for a specific period.",
        "input_schema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string", "description": "UUID of the employee"},
                "period": {"type": "string", "description": "Pay period in YYYY-MM format"},
                "amount": {"type": "number", "description": "Gross pay amount in USD"},
            },
            "required": ["employee_id", "period", "amount"],
        },
    },
]


def _execute_hr_tool(tool_name: str, tool_input: dict) -> dict:
    """Execute an HR tool call and return the result."""
    if tool_name == "get_employee":
        result = hris.get_employee(tool_input["employee_id"])
        return result or {"error": f"Employee {tool_input['employee_id']} not found"}

    elif tool_name == "search_employees":
        results = hris.search_employees(
            query=tool_input["query"],
            department=tool_input.get("department"),
        )
        return {"employees": results, "count": len(results)}

    elif tool_name == "create_employee":
        result = hris.create_employee(tool_input)
        return result

    elif tool_name == "update_employee":
        employee_id = tool_input.pop("employee_id")
        result = hris.update_employee(employee_id, tool_input)
        return result or {"error": f"Employee {employee_id} not found"}

    elif tool_name == "get_org_chart":
        return hris.get_org_chart(tool_input.get("department"))

    elif tool_name == "process_payroll":
        return hris.process_payroll(
            tool_input["employee_id"],
            tool_input["period"],
            tool_input["amount"],
        )

    else:
        return {"error": f"Unknown HR tool: {tool_name}"}


class HRAgent:
    """
    HR Agent that uses the Anthropic tool use API to handle HR workflows.
    Integrates with HRIS, policy RAG, and audit logging.
    """

    domain = "hr"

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
        Execute an HR task using the LLM + tool use loop.

        Args:
            task: The HR task description
            context: RAG context string from knowledge base retrieval
            user_id: UUID of the requesting user (for audit)
            workflow_id: UUID of the parent workflow
            session_id: UUID of the conversation session

        Returns:
            dict with keys: output (str), tool_calls (list), steps (list)
        """
        system_prompt = prompt_registry.get("hr_agent_system")
        if context:
            system_prompt += f"\n\n{context}"

        messages = [{"role": "user", "content": task}]
        tool_calls = []
        steps = []
        max_iterations = 6

        audit_logger.log_agent_invoked(
            user_id=user_id,
            agent_name="hr_agent",
            workflow_id=workflow_id,
            task_preview=task,
            session_id=session_id,
        )

        for iteration in range(max_iterations):
            response = self.client.messages.create(
                model=self.model,
                max_tokens=4096,
                system=system_prompt,
                tools=HR_TOOLS,
                messages=messages,
            )

            steps.append({
                "iteration": iteration + 1,
                "stop_reason": response.stop_reason,
                "agent": "hr_agent",
            })

            # If no more tool calls, we have the final answer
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

            # Process tool use blocks
            if response.stop_reason == "tool_use":
                # Add assistant response to messages
                messages.append({"role": "assistant", "content": response.content})

                # Process each tool call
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
                            result = _execute_hr_tool(tool_name, dict(tool_input))
                        except Exception as e:
                            logger.error("HR tool %s failed: %s", tool_name, e)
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
                            "agent": "hr_agent",
                            "tool_call": tool_name,
                            "tool_input": tool_input,
                            "tool_result_preview": str(result)[:200],
                        })

                # Feed tool results back to the model
                messages.append({"role": "user", "content": tool_results})

        # Fallback: return what we have
        return {
            "output": "HR task processing complete. Please review the tool calls above for details.",
            "tool_calls": tool_calls,
            "steps": steps,
            "domain": self.domain,
        }
