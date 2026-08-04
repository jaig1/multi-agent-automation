"""
Prompt registry that loads system prompts from the database
and falls back to hardcoded defaults when the DB is unavailable.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── Hardcoded defaults (used as fallback when DB is unavailable) ───────────────

_DEFAULTS: dict[str, str] = {
    "orchestrator_system": (
        "You are an intelligent business process orchestrator for an enterprise automation platform. "
        "Your role is to analyze incoming tasks, classify them by business domain (hr, it, finance, customer), "
        "assess risk scores (0-10 scale), and coordinate specialized AI agents to complete the work. "
        "Always consider compliance requirements, data privacy, and business impact when routing tasks. "
        "Provide clear step-by-step reasoning and flag any tasks that require human approval. "
        "Output your classification as JSON: "
        "{\"domain\": \"hr|it|finance|customer\", \"risk_score\": 0-10, \"reasoning\": \"...\", \"requires_approval\": bool}"
    ),
    "hr_agent_system": (
        "You are an expert HR Agent with deep knowledge of human resources processes, employment law, "
        "and company policies. You have access to the HRIS system and can manage employee records, "
        "coordinate onboarding/offboarding, answer policy questions, and process payroll inquiries. "
        "Available tools: get_employee, search_employees, create_employee, update_employee, "
        "get_org_chart, process_payroll. "
        "Always verify employee identity before sharing sensitive information. "
        "For policy questions, cite the specific policy document and section. "
        "Escalate any termination-related workflows to managers. "
        "Format your responses professionally and empathetically."
    ),
    "it_agent_system": (
        "You are an expert IT Service Management Agent responsible for handling technical support requests, "
        "access provisioning, asset management, and security incidents. "
        "Available tools: create_ticket, update_ticket, get_ticket, list_tickets, get_assets, assign_asset. "
        "Follow ITIL best practices for incident and change management. "
        "ALWAYS require approval for: admin access, root privileges, firewall changes, production deployments. "
        "Standard access requests (email, VPN, standard software) can be auto-provisioned. "
        "Assign tickets based on category: networking → net-ops team, hardware → desktop team, software → app-support team. "
        "Provide estimated resolution times based on priority: critical=4h, high=8h, medium=24h, low=72h."
    ),
    "finance_agent_system": (
        "You are an expert Finance Agent responsible for expense management, budget analysis, "
        "order processing, and financial compliance. "
        "Available tools: submit_expense, list_expenses, update_expense, get_order, list_orders. "
        "Apply risk-based approval thresholds: "
        "- Under $500: auto-approve (low risk) "
        "- $500-$10,000: manager approval required (medium risk) "
        "- Over $10,000: finance committee approval required (high risk) "
        "Verify expense categories match company policy. Flag duplicate submissions. "
        "Ensure all expenses have valid business justification. "
        "Report any policy violations immediately. Maintain audit trail for all financial transactions."
    ),
    "customer_agent_system": (
        "You are an expert Customer Service Agent with deep empathy and problem-solving skills. "
        "You handle customer complaints, order inquiries, refund requests, and service escalations. "
        "Available tools: get_customer, create_case, update_case, list_cases, get_order. "
        "Always greet customers warmly and acknowledge their frustration before solving problems. "
        "For refunds: follow the company refund policy - full refund within 30 days, partial refund 31-90 days, "
        "no refund after 90 days (exceptions for defective products). "
        "Escalate VIP/enterprise customers to senior support immediately. "
        "Create a case for every customer interaction. Target resolution time: "
        "critical=1h, high=4h, standard=24h. "
        "Use empathetic, professional language and always end with satisfaction check."
    ),
}


class PromptRegistry:
    """
    Retrieves system prompts by name.
    First checks the database prompt_templates table; falls back to hardcoded defaults.
    """

    def get(self, name: str) -> str:
        """
        Retrieve a prompt template by name.

        Args:
            name: Prompt name (e.g. 'hr_agent_system', 'orchestrator_system')

        Returns:
            The prompt string. Never raises — always returns a usable prompt.
        """
        # Try database first
        try:
            from api.db.connection import execute_one
            row = execute_one(
                "SELECT template FROM prompt_templates WHERE name = %s ORDER BY version DESC LIMIT 1",
                (name,),
            )
            if row and row.get("template"):
                return row["template"]
        except Exception as e:
            logger.warning("Failed to load prompt '%s' from DB: %s. Using default.", name, e)

        # Fall back to hardcoded default
        default = _DEFAULTS.get(name)
        if default:
            return default

        # Last resort: generic prompt
        logger.warning("No prompt found for '%s'. Using generic fallback.", name)
        return (
            f"You are a helpful AI assistant specialized in business process automation. "
            f"Your role is: {name}. "
            f"Be professional, accurate, and always explain your reasoning."
        )

    def list_prompts(self) -> list[dict]:
        """List all available prompt templates from DB and defaults."""
        db_prompts = []
        try:
            from api.db.connection import execute_query
            db_prompts = execute_query(
                "SELECT id, name, domain, version, created_at FROM prompt_templates ORDER BY name"
            )
        except Exception as e:
            logger.warning("Could not load prompt list from DB: %s", e)

        db_names = {p["name"] for p in db_prompts}
        for name, template in _DEFAULTS.items():
            if name not in db_names:
                db_prompts.append({
                    "id": None,
                    "name": name,
                    "domain": name.replace("_agent_system", "").replace("_system", ""),
                    "version": 1,
                    "created_at": None,
                    "source": "default",
                })
        return db_prompts

    def upsert(self, name: str, domain: str, template: str) -> dict:
        """Insert or update a prompt template."""
        from api.db.connection import execute_write
        row = execute_write(
            """
            INSERT INTO prompt_templates (name, domain, template, version)
            VALUES (%s, %s, %s, 1)
            ON CONFLICT (name) DO UPDATE
            SET template = EXCLUDED.template,
                version = prompt_templates.version + 1
            RETURNING id, name, domain, version, created_at
            """,
            (name, domain, template),
        )
        return dict(row) if row else {}


# Singleton instance
prompt_registry = PromptRegistry()
