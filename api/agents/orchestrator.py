"""
LangGraph-style StateGraph orchestrator for multi-agent business process automation.

Flow:
  1. classify_task   → LLM determines domain + risk_score
  2. retrieve_context → RAG query for relevant knowledge
  3. route_to_agent  → dispatches to domain-specific agent
  4. check_approval  → creates approval record if risk_score > 6
  5. finalize        → assembles final response

Streams SSE events throughout the workflow execution.
"""

import json
import uuid
import logging
import os
from datetime import datetime
from typing import AsyncGenerator, Optional

import anthropic
from psycopg2.extras import Json

from api.prompts.registry import prompt_registry
from api.rag.retriever import rag_retriever
from api.memory.store import memory_store
from api.audit.logger import audit_logger

logger = logging.getLogger(__name__)

APPROVAL_RISK_THRESHOLD = 6.0


# ── State Schema ───────────────────────────────────────────────────────────────

class WorkflowState:
    """Mutable state passed between orchestrator nodes."""

    def __init__(self, task: str, user_id: str, session_id: str, workflow_id: str):
        self.task = task
        self.user_id = user_id
        self.session_id = session_id
        self.workflow_id = workflow_id
        self.domain: Optional[str] = None
        self.risk_score: float = 0.0
        self.classification_reasoning: str = ""
        self.requires_approval: bool = False
        self.context: str = ""
        self.agent_output: Optional[dict] = None
        self.steps: list[dict] = []
        self.error: Optional[str] = None
        self.approval_id: Optional[str] = None


# ── Orchestrator Nodes ─────────────────────────────────────────────────────────

def _build_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))


async def _classify_task(state: WorkflowState) -> WorkflowState:
    """
    Node 1: Use LLM to classify the task domain and assess risk score.
    Returns the state with domain, risk_score, and classification_reasoning populated.
    """
    client = _build_client()
    system_prompt = prompt_registry.get("orchestrator_system")

    classification_prompt = f"""
Analyze this business task and classify it:

Task: {state.task}

Respond with ONLY a JSON object in this exact format:
{{
  "domain": "hr|it|finance|customer",
  "risk_score": <float 0-10>,
  "reasoning": "<brief explanation>",
  "requires_approval": <true|false>
}}

Risk scoring guide:
- 0-3: Low risk (read-only, informational, simple status)
- 4-6: Medium risk (data modifications, standard access)
- 7-8: High risk (financial transactions, access provisioning)
- 9-10: Critical risk (privileged access, bulk data changes, production changes)
"""

    try:
        response = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=512,
            system=system_prompt,
            messages=[{"role": "user", "content": classification_prompt}],
        )

        raw = response.content[0].text.strip()
        # Strip markdown code block if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]

        classification = json.loads(raw)
        state.domain = classification.get("domain", "it")
        state.risk_score = float(classification.get("risk_score", 3.0))
        state.classification_reasoning = classification.get("reasoning", "")
        state.requires_approval = state.risk_score > APPROVAL_RISK_THRESHOLD

        state.steps.append({
            "node": "classify_task",
            "domain": state.domain,
            "risk_score": state.risk_score,
            "reasoning": state.classification_reasoning,
        })

    except Exception as e:
        logger.error("Task classification failed: %s", e)
        state.domain = "it"  # safe default
        state.risk_score = 5.0
        state.classification_reasoning = f"Classification error: {e}"
        state.steps.append({"node": "classify_task", "error": str(e)})

    return state


async def _retrieve_context(state: WorkflowState) -> WorkflowState:
    """
    Node 2: Retrieve relevant knowledge base context via RAG.
    """
    try:
        chunks = rag_retriever.query(
            text=state.task,
            domain=state.domain,
            top_k=3,
        )
        state.context = rag_retriever.format_context(chunks)
        state.steps.append({
            "node": "retrieve_context",
            "chunks_found": len(chunks),
            "domains_covered": list({c.domain for c in chunks}),
        })
    except Exception as e:
        logger.warning("RAG retrieval failed: %s", e)
        state.context = ""
        state.steps.append({"node": "retrieve_context", "error": str(e)})

    return state


async def _route_to_agent(state: WorkflowState) -> WorkflowState:
    """
    Node 3: Dispatch the task to the appropriate domain agent.
    """
    from api.agents.hr_agent import HRAgent
    from api.agents.it_agent import ITAgent
    from api.agents.finance_agent import FinanceAgent
    from api.agents.customer_agent import CustomerAgent

    agent_map = {
        "hr": HRAgent,
        "it": ITAgent,
        "finance": FinanceAgent,
        "customer": CustomerAgent,
    }

    agent_class = agent_map.get(state.domain, ITAgent)
    agent = agent_class()

    state.steps.append({
        "node": "route_to_agent",
        "agent": f"{state.domain}_agent",
        "domain": state.domain,
    })

    try:
        result = agent.run(
            task=state.task,
            context=state.context,
            user_id=state.user_id,
            workflow_id=state.workflow_id,
            session_id=state.session_id,
        )
        state.agent_output = result

        # Check if agent also flagged approval requirement
        if result.get("approval_required"):
            state.requires_approval = True
            state.risk_score = max(state.risk_score, APPROVAL_RISK_THRESHOLD + 1)

        state.steps.append({
            "node": "agent_complete",
            "agent": f"{state.domain}_agent",
            "tool_calls_count": len(result.get("tool_calls", [])),
        })

    except Exception as e:
        logger.error("Agent execution failed for domain=%s: %s", state.domain, e)
        state.error = str(e)
        state.agent_output = {
            "output": f"Agent encountered an error: {e}",
            "tool_calls": [],
            "steps": [],
        }
        state.steps.append({"node": "agent_error", "error": str(e)})

    return state


async def _check_approval(state: WorkflowState) -> WorkflowState:
    """
    Node 4: If risk_score > APPROVAL_RISK_THRESHOLD, create an approval record
    and mark the workflow as awaiting_approval.
    """
    if not state.requires_approval:
        return state

    try:
        from api.db.connection import execute_write

        approval_id = str(uuid.uuid4())
        assigned_role = "admin" if state.risk_score >= 9.0 else "manager"

        reason = (
            f"Workflow risk score {state.risk_score:.1f} exceeds threshold {APPROVAL_RISK_THRESHOLD}. "
            f"Domain: {state.domain}. "
            f"Classification reasoning: {state.classification_reasoning}"
        )

        row = execute_write(
            """
            INSERT INTO approvals
                (id, workflow_id, requested_by, assigned_to_role, status, reason)
            VALUES (%s, %s, %s, %s, 'pending', %s)
            RETURNING id
            """,
            (approval_id, state.workflow_id, state.user_id, assigned_role, reason),
        )

        if row:
            state.approval_id = str(row["id"])
            audit_logger.log_approval_requested(
                user_id=state.user_id,
                approval_id=state.approval_id,
                workflow_id=state.workflow_id,
                assigned_role=assigned_role,
                risk_score=state.risk_score,
                session_id=state.session_id,
            )

        state.steps.append({
            "node": "check_approval",
            "approval_required": True,
            "approval_id": state.approval_id,
            "assigned_role": assigned_role,
            "risk_score": state.risk_score,
        })

    except Exception as e:
        logger.error("Failed to create approval record: %s", e)
        state.steps.append({"node": "check_approval", "error": str(e)})

    return state


# ── Main Orchestrator ──────────────────────────────────────────────────────────

class WorkflowOrchestrator:
    """
    Orchestrates multi-agent workflows with streaming SSE event emission.

    Implements a LangGraph-style directed graph:
      classify_task → retrieve_context → route_to_agent → check_approval → finalize
    """

    async def run(
        self,
        task: str,
        user_id: str,
        session_id: str,
        workflow_id: str,
    ) -> AsyncGenerator[dict, None]:
        """
        Execute the full workflow pipeline and yield streaming events.

        Yields dicts representing SSE events:
          {"type": "step", "node": str, "data": dict}
          {"type": "agent_step", "agent": str, "content": str, "tool_calls": list}
          {"type": "requires_approval", "approval_id": str, "risk_score": float}
          {"type": "complete", "output": str, "steps": list, "domain": str}
          {"type": "error", "message": str}
        """
        state = WorkflowState(
            task=task,
            user_id=user_id,
            session_id=session_id,
            workflow_id=workflow_id,
        )

        started_at = datetime.now()

        # Update workflow status to 'running'
        try:
            from api.db.connection import execute_write
            execute_write(
                "UPDATE workflows SET status = 'running' WHERE id = %s",
                (workflow_id,),
            )
        except Exception as e:
            logger.error("Failed to update workflow status: %s", e)

        # ── Node 1: Classify Task ─────────────────────────────────────────────
        yield {"type": "step", "node": "classify_task", "data": {"message": "Analyzing task and determining domain..."}}

        state = await _classify_task(state)

        yield {
            "type": "step",
            "node": "classify_task",
            "data": {
                "domain": state.domain,
                "risk_score": state.risk_score,
                "reasoning": state.classification_reasoning,
                "requires_approval": state.requires_approval,
            },
        }

        # ── Node 2: Retrieve Context ──────────────────────────────────────────
        yield {"type": "step", "node": "retrieve_context", "data": {"message": f"Retrieving {state.domain} knowledge base context..."}}

        state = await _retrieve_context(state)

        yield {
            "type": "step",
            "node": "retrieve_context",
            "data": {
                "chunks_found": state.steps[-1].get("chunks_found", 0) if state.steps else 0,
                "has_context": bool(state.context),
            },
        }

        # ── Node 3: Route to Agent ────────────────────────────────────────────
        yield {
            "type": "step",
            "node": "route_to_agent",
            "data": {"message": f"Routing to {state.domain} agent...", "agent": f"{state.domain}_agent"},
        }

        state = await _route_to_agent(state)

        if state.agent_output:
            # Emit individual tool calls as agent steps
            for tc in state.agent_output.get("tool_calls", []):
                yield {
                    "type": "agent_step",
                    "agent": f"{state.domain}_agent",
                    "content": f"Called tool: {tc['tool']}",
                    "tool_call": {
                        "name": tc["tool"],
                        "input": tc["input"],
                        "output": tc["output"],
                    },
                }

            yield {
                "type": "agent_step",
                "agent": f"{state.domain}_agent",
                "content": state.agent_output.get("output", ""),
                "tool_calls": state.agent_output.get("tool_calls", []),
            }

        # ── Node 4: Check Approval ────────────────────────────────────────────
        if state.requires_approval:
            state = await _check_approval(state)

            # Update workflow to awaiting_approval
            try:
                from api.db.connection import execute_write
                execute_write(
                    "UPDATE workflows SET status = 'awaiting_approval' WHERE id = %s",
                    (workflow_id,),
                )
            except Exception as e:
                logger.error("Failed to update workflow status to awaiting_approval: %s", e)

            yield {
                "type": "requires_approval",
                "approval_id": state.approval_id,
                "risk_score": state.risk_score,
                "message": (
                    f"This workflow requires approval due to high risk score ({state.risk_score:.1f}/10). "
                    f"An approval request has been sent to the appropriate team."
                ),
            }

        # ── Node 5: Finalize ──────────────────────────────────────────────────
        final_output = ""
        if state.agent_output:
            final_output = state.agent_output.get("output", "")

        if state.error and not final_output:
            final_output = f"Workflow encountered an error: {state.error}"

        duration = (datetime.now() - started_at).total_seconds()

        # Persist final state to DB
        try:
            from api.db.connection import execute_write
            final_status = "awaiting_approval" if state.requires_approval else ("failed" if state.error else "completed")
            execute_write(
                """
                UPDATE workflows
                SET status = %s, output = %s, steps = %s, risk_score = %s,
                    domain = %s, completed_at = %s
                WHERE id = %s
                """,
                (
                    final_status,
                    Json({"summary": final_output, "agent_output": state.agent_output or {}}),
                    Json(state.steps),
                    state.risk_score,
                    state.domain,
                    datetime.now() if final_status == "completed" else None,
                    workflow_id,
                ),
            )

            if final_status == "completed":
                audit_logger.log_workflow_completed(
                    user_id=user_id,
                    workflow_id=workflow_id,
                    domain=state.domain or "unknown",
                    duration_seconds=duration,
                    session_id=session_id,
                )
            elif final_status == "failed":
                audit_logger.log_workflow_failed(
                    user_id=user_id,
                    workflow_id=workflow_id,
                    error=state.error or "unknown error",
                    session_id=session_id,
                )

        except Exception as e:
            logger.error("Failed to finalize workflow in DB: %s", e)

        # Store final message in conversation memory
        try:
            memory_store.add_message(
                session_id=session_id,
                role="assistant",
                content=final_output,
                agent_name=f"{state.domain}_agent",
            )
        except Exception as e:
            logger.warning("Failed to store final message in memory: %s", e)

        yield {
            "type": "complete",
            "output": final_output,
            "steps": state.steps,
            "domain": state.domain,
            "risk_score": state.risk_score,
            "requires_approval": state.requires_approval,
            "approval_id": state.approval_id,
            "duration_seconds": duration,
            "workflow_id": workflow_id,
        }
