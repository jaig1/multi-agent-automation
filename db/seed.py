"""
Database seeder for Multi-Agent Business Process Automation Platform.
Seeds all tables with realistic demo data.
"""

import os
import json
import uuid
import random
from datetime import datetime, timedelta, date
from decimal import Decimal

import psycopg2
from psycopg2.extras import RealDictCursor, Json
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise ValueError("DATABASE_URL environment variable is required")
    return psycopg2.connect(database_url)


def seed():
    conn = get_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)

    try:
        print("Seeding database...")

        # ── Roles ─────────────────────────────────────────────────────────────
        print("Seeding roles...")
        roles = [
            {
                "id": str(uuid.uuid4()),
                "name": "admin",
                "permissions": [
                    "run_workflows", "approve_workflows", "view_audit",
                    "view_metrics", "manage_users", "manage_documents",
                    "view_own_workflows", "manage_roles"
                ],
            },
            {
                "id": str(uuid.uuid4()),
                "name": "manager",
                "permissions": [
                    "run_workflows", "approve_workflows", "view_audit",
                    "view_metrics", "view_own_workflows"
                ],
            },
            {
                "id": str(uuid.uuid4()),
                "name": "employee",
                "permissions": ["run_workflows", "view_own_workflows"],
            },
        ]
        role_map = {}
        for role in roles:
            cur.execute(
                """
                INSERT INTO roles (id, name, permissions)
                VALUES (%s, %s, %s)
                ON CONFLICT (name) DO UPDATE SET permissions = EXCLUDED.permissions
                RETURNING id, name
                """,
                (role["id"], role["name"], Json(role["permissions"])),
            )
            row = cur.fetchone()
            role_map[row["name"]] = row["id"]
        conn.commit()
        print(f"  Seeded {len(roles)} roles")

        # ── Users ──────────────────────────────────────────────────────────────
        print("Seeding users...")
        # Use a fixed UUID for admin to match DEMO_ADMIN_USER in api/auth/rbac.py
        DEMO_ADMIN_UUID = "00000000-0000-0000-0000-000000000001"
        users_data = [
            ("admin@company.com", "Alex Administrator", "admin", "IT"),
            ("sarah.manager@company.com", "Sarah Johnson", "manager", "HR"),
            ("mike.manager@company.com", "Mike Chen", "manager", "Finance"),
            ("lisa.hr@company.com", "Lisa Brown", "employee", "HR"),
            ("tom.it@company.com", "Tom Wilson", "employee", "IT"),
            ("emma.finance@company.com", "Emma Davis", "employee", "Finance"),
            ("chris.ops@company.com", "Chris Martinez", "employee", "Customer Ops"),
            ("anna.hr@company.com", "Anna Lee", "employee", "HR"),
            ("david.it@company.com", "David Kim", "employee", "IT"),
            ("rachel.finance@company.com", "Rachel Green", "employee", "Finance"),
        ]
        user_map = {}
        for email, name, role_name, dept in users_data:
            uid = DEMO_ADMIN_UUID if email == "admin@company.com" else str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO users (id, email, name, role_id, department)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name
                RETURNING id, email
                """,
                (uid, email, name, role_map[role_name], dept),
            )
            row = cur.fetchone()
            user_map[row["email"]] = row["id"]
        conn.commit()
        print(f"  Seeded {len(users_data)} users")

        # ── Prompt Templates ───────────────────────────────────────────────────
        print("Seeding prompt templates...")
        templates = [
            {
                "name": "orchestrator_system",
                "domain": "orchestrator",
                "template": (
                    "You are an intelligent business process orchestrator for an enterprise automation platform. "
                    "Your role is to analyze incoming tasks, classify them by business domain (hr, it, finance, customer), "
                    "assess risk scores (0-10 scale), and coordinate specialized AI agents to complete the work. "
                    "Always consider compliance requirements, data privacy, and business impact when routing tasks. "
                    "Provide clear step-by-step reasoning and flag any tasks that require human approval. "
                    "Output your classification as JSON: {\"domain\": \"hr|it|finance|customer\", \"risk_score\": 0-10, \"reasoning\": \"...\", \"requires_approval\": bool}"
                ),
            },
            {
                "name": "hr_agent_system",
                "domain": "hr",
                "template": (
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
            },
            {
                "name": "it_agent_system",
                "domain": "it",
                "template": (
                    "You are an expert IT Service Management Agent responsible for handling technical support requests, "
                    "access provisioning, asset management, and security incidents. "
                    "Available tools: create_ticket, update_ticket, get_ticket, list_tickets, get_assets, assign_asset. "
                    "Follow ITIL best practices for incident and change management. "
                    "ALWAYS require approval for: admin access, root privileges, firewall changes, production deployments. "
                    "Standard access requests (email, VPN, standard software) can be auto-provisioned. "
                    "Assign tickets based on category: networking → net-ops team, hardware → desktop team, software → app-support team. "
                    "Provide estimated resolution times based on priority: critical=4h, high=8h, medium=24h, low=72h."
                ),
            },
            {
                "name": "finance_agent_system",
                "domain": "finance",
                "template": (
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
            },
            {
                "name": "customer_agent_system",
                "domain": "customer",
                "template": (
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
            },
        ]
        for tmpl in templates:
            cur.execute(
                """
                INSERT INTO prompt_templates (name, domain, template, version)
                VALUES (%s, %s, %s, 1)
                ON CONFLICT (name) DO UPDATE SET template = EXCLUDED.template
                """,
                (tmpl["name"], tmpl["domain"], tmpl["template"]),
            )
        conn.commit()
        print(f"  Seeded {len(templates)} prompt templates")

        # ── Knowledge Documents ────────────────────────────────────────────────
        print("Seeding knowledge documents...")
        documents = [
            {
                "title": "Employee Onboarding Policy",
                "domain": "hr",
                "content": (
                    "EMPLOYEE ONBOARDING POLICY\n\n"
                    "1. PRE-START REQUIREMENTS\n"
                    "All new employees must complete background verification, sign the offer letter, and submit required documentation "
                    "(government ID, tax forms, direct deposit authorization) at least 3 business days before their start date. "
                    "HR must create the employee record in HRIS within 24 hours of offer acceptance.\n\n"
                    "2. FIRST DAY PROCEDURES\n"
                    "The hiring manager is responsible for meeting the new employee at the entrance and providing a full office tour. "
                    "IT must provision laptop, email account, and required software access on Day 1. "
                    "Access to sensitive systems (financial data, customer PII) requires separate security training completion.\n\n"
                    "3. FIRST 30 DAYS\n"
                    "New employees must complete mandatory compliance training (Code of Conduct, Data Privacy, Information Security) "
                    "within 30 days. A 30-day check-in meeting with HR is required. Probationary review occurs at 90 days.\n\n"
                    "4. BUDDY PROGRAM\n"
                    "Each new hire is assigned a buddy from their team for the first 60 days to assist with cultural integration "
                    "and answer day-to-day questions. Buddies receive a $50 gift card upon program completion.\n\n"
                    "5. SYSTEM ACCESS PROVISIONING\n"
                    "Standard access (email, Slack, HR portal, expense system) is auto-provisioned. "
                    "Role-specific access requires manager approval via IT ticketing system. "
                    "Administrative or privileged access requires security team review and CISO sign-off."
                ),
            },
            {
                "title": "Information Security Policy",
                "domain": "it",
                "content": (
                    "INFORMATION SECURITY POLICY\n\n"
                    "1. ACCESS CONTROL\n"
                    "All system access must follow the principle of least privilege. Users receive only the minimum access "
                    "required to perform their job functions. Access reviews are conducted quarterly. "
                    "Shared accounts are prohibited. Multi-factor authentication (MFA) is mandatory for all corporate systems.\n\n"
                    "2. PASSWORD REQUIREMENTS\n"
                    "Passwords must be minimum 12 characters, including uppercase, lowercase, numbers, and special characters. "
                    "Passwords expire every 90 days. Password reuse of last 12 passwords is prohibited. "
                    "Use of company-approved password manager is strongly encouraged.\n\n"
                    "3. DATA CLASSIFICATION\n"
                    "Data is classified as: Public, Internal, Confidential, or Restricted. "
                    "Customer PII, financial records, and HR data are classified as Restricted and require encryption at rest and in transit. "
                    "Confidential data must not be stored on personal devices or unauthorized cloud services.\n\n"
                    "4. INCIDENT RESPONSE\n"
                    "Security incidents must be reported to the IT Security team within 1 hour of discovery. "
                    "Data breaches involving customer PII must be escalated to the CISO and Legal within 2 hours. "
                    "Regulatory notification deadlines: GDPR requires 72-hour notification to supervisory authority.\n\n"
                    "5. REMOTE WORK SECURITY\n"
                    "VPN is required when accessing corporate resources from non-office locations. "
                    "Corporate devices must have approved endpoint security software installed. "
                    "Public WiFi access to corporate systems requires VPN tunnel."
                ),
            },
            {
                "title": "Expense Reimbursement Policy",
                "domain": "finance",
                "content": (
                    "EXPENSE REIMBURSEMENT POLICY\n\n"
                    "1. ELIGIBLE EXPENSES\n"
                    "The company reimburses reasonable business expenses including: travel (flights, hotel, ground transport), "
                    "meals during business travel (up to $75/day domestic, $100/day international), client entertainment, "
                    "professional development, required tools and software subscriptions, and home office equipment (first year only).\n\n"
                    "2. APPROVAL THRESHOLDS\n"
                    "Expenses under $500: Auto-approved, submit within 30 days. "
                    "Expenses $500-$10,000: Direct manager approval required within 5 business days. "
                    "Expenses over $10,000: Finance committee approval required, allow 10 business days. "
                    "International travel over $5,000: Additional VP approval required.\n\n"
                    "3. SUBMISSION REQUIREMENTS\n"
                    "All expenses require original receipts (digital acceptable). Receipts must show: vendor name, date, amount, items purchased. "
                    "Business purpose must be clearly stated. For meals with others, list all attendees and their companies. "
                    "Submit expenses within 60 days of incurrence (exceptions require CFO approval).\n\n"
                    "4. NON-REIMBURSABLE EXPENSES\n"
                    "Personal entertainment, fines/penalties, personal grooming, gym memberships (unless job-required), "
                    "alcohol (except client entertainment up to $50/person), first-class travel (unless flight >6 hours and approved).\n\n"
                    "5. REIMBURSEMENT TIMING\n"
                    "Approved expenses are reimbursed via direct deposit on the next payroll cycle (bi-weekly). "
                    "Expenses submitted after the 15th are processed in the following cycle."
                ),
            },
            {
                "title": "Customer Service Guidelines",
                "domain": "customer",
                "content": (
                    "CUSTOMER SERVICE GUIDELINES\n\n"
                    "1. SERVICE STANDARDS\n"
                    "All customer interactions must reflect our core values: empathy, efficiency, and excellence. "
                    "Phone response target: answer within 2 rings or 30 seconds. Email response: within 4 business hours. "
                    "Chat response: within 60 seconds. Customer satisfaction target: 4.5/5.0 or above.\n\n"
                    "2. COMMUNICATION PRINCIPLES\n"
                    "Always greet customers by name when known. Use clear, jargon-free language. "
                    "Never argue with a customer; focus on solutions. "
                    "Acknowledge feelings before providing solutions ('I understand how frustrating this must be...'). "
                    "End every interaction with a satisfaction check.\n\n"
                    "3. ESCALATION MATRIX\n"
                    "Level 1: Standard support agents handle routine inquiries, order status, basic returns. "
                    "Level 2: Senior agents handle complex complaints, technical issues, policy exceptions. "
                    "Level 3: Manager handles VIP customers, legal threats, media inquiries, refunds >$1,000. "
                    "Escalate immediately: threats of legal action, social media threats, health/safety concerns.\n\n"
                    "4. CASE DOCUMENTATION\n"
                    "Every customer interaction requires a case record. Include: customer ID, issue summary, "
                    "steps taken, resolution provided, follow-up required. Cases must be updated within 30 minutes of resolution. "
                    "Customer-impacting outages require post-incident reports within 48 hours.\n\n"
                    "5. EMPOWERMENT GUIDELINES\n"
                    "Agents are empowered to: waive fees up to $100, issue credits up to $250, "
                    "provide replacement items up to $500 value, extend service periods up to 30 days. "
                    "All empowerment actions must be documented in the case."
                ),
            },
            {
                "title": "New Employee Onboarding Checklist",
                "domain": "hr",
                "content": (
                    "NEW EMPLOYEE ONBOARDING CHECKLIST\n\n"
                    "PRE-START (HR Actions):\n"
                    "□ Send welcome email with start date, location, and first-day instructions\n"
                    "□ Create HRIS employee record with all compensation details\n"
                    "□ Submit IT provisioning request (laptop, email, required software)\n"
                    "□ Assign buddy and notify them\n"
                    "□ Prepare workspace (desk, supplies, name placard)\n"
                    "□ Schedule 30-day check-in meeting\n"
                    "□ Enroll in benefits (health, dental, vision, 401k) - eligible after 30 days\n\n"
                    "DAY 1 (Manager Actions):\n"
                    "□ Meet new hire at entrance and introduce to team\n"
                    "□ Provide office/facilities tour\n"
                    "□ Review role expectations and 90-day goals\n"
                    "□ Ensure technology is set up and working\n"
                    "□ Lunch with team\n"
                    "□ Complete I-9 verification (legal requirement, must be done Day 1)\n\n"
                    "WEEK 1:\n"
                    "□ Complete Code of Conduct training\n"
                    "□ Complete Data Privacy training\n"
                    "□ Complete Information Security Awareness training\n"
                    "□ Set up direct deposit\n"
                    "□ Review company handbook\n"
                    "□ Schedule 1:1s with key stakeholders\n\n"
                    "30 DAYS:\n"
                    "□ Complete all mandatory compliance training\n"
                    "□ HR 30-day check-in meeting completed\n"
                    "□ Benefits enrollment finalized\n"
                    "□ Performance goals documented in system\n"
                    "□ Complete any role-specific certifications"
                ),
            },
            {
                "title": "Paid Time Off (PTO) Policy",
                "domain": "hr",
                "content": (
                    "PAID TIME OFF (PTO) POLICY\n\n"
                    "1. PTO ACCRUAL\n"
                    "Full-time employees accrue PTO based on years of service: "
                    "0-2 years: 15 days/year (1.25 days/month), "
                    "2-5 years: 20 days/year (1.67 days/month), "
                    "5+ years: 25 days/year (2.08 days/month). "
                    "Part-time employees accrue PTO on a pro-rated basis. "
                    "PTO accrual begins on the first day of employment.\n\n"
                    "2. PTO REQUEST PROCESS\n"
                    "Submit PTO requests in HRIS at least 5 business days in advance for requests up to 3 days. "
                    "Requests of 4+ consecutive days require 2 weeks advance notice. "
                    "Manager approval is required. During blackout periods (quarter-end, peak season), "
                    "requests may be denied based on business needs.\n\n"
                    "3. PTO CARRYOVER\n"
                    "Maximum carryover: 10 days into the new calendar year. "
                    "Unused PTO above the carryover limit is forfeited on December 31st. "
                    "In states where PTO payout is required by law, accrued PTO is paid upon termination.\n\n"
                    "4. SICK LEAVE\n"
                    "Sick leave is separate from PTO: 10 days/year, does not carry over, not paid out upon termination. "
                    "3+ consecutive sick days require a doctor's note. FMLA applies for qualifying conditions.\n\n"
                    "5. HOLIDAYS\n"
                    "Company observes 11 federal holidays plus 2 floating holidays. "
                    "Floating holidays must be used within the calendar year."
                ),
            },
            {
                "title": "IT Asset Management Policy",
                "domain": "it",
                "content": (
                    "IT ASSET MANAGEMENT POLICY\n\n"
                    "1. ASSET PROVISIONING\n"
                    "Standard laptop configuration: 16GB RAM, 512GB SSD, company-managed OS image with security controls. "
                    "Engineers receive MacBook Pro 14-inch or Dell XPS 15. Standard employees receive MacBook Air or Dell Latitude. "
                    "All assets are tagged and registered in ITSM within 24 hours of receipt. "
                    "New employees receive assets on Day 1 via IT provisioning workflow.\n\n"
                    "2. ASSET USAGE\n"
                    "Corporate assets are for business use. Limited personal use is permitted if it does not: "
                    "interfere with work, involve illegal activities, or compromise security. "
                    "Connecting personal devices to corporate networks requires IT registration and MDM enrollment. "
                    "Corporate data must not be transferred to personal devices without IT approval.\n\n"
                    "3. ASSET RETURN\n"
                    "Assets must be returned within 2 business days of employment termination. "
                    "Remote employees must ship assets back within 5 business days (prepaid label provided). "
                    "Damaged assets: accidental damage covered by company; negligent damage charged to employee at depreciated value. "
                    "Lost assets must be reported to IT Security immediately; may result in remote wipe.\n\n"
                    "4. ASSET REFRESH CYCLE\n"
                    "Laptops: replaced every 3 years. Monitors: replaced every 5 years. "
                    "Mobile phones (if provided): replaced every 2 years. "
                    "Refresh requests submitted via ITSM; approval required for out-of-cycle replacements.\n\n"
                    "5. SOFTWARE LICENSING\n"
                    "All software must be IT-approved and tracked in the software asset management system. "
                    "Installing unlicensed software is grounds for disciplinary action. "
                    "Software requests: submit ticket to IT with business justification and required license count."
                ),
            },
            {
                "title": "Refund and Return Policy",
                "domain": "customer",
                "content": (
                    "REFUND AND RETURN POLICY\n\n"
                    "1. STANDARD RETURN WINDOW\n"
                    "Products may be returned within 30 days of purchase for a full refund to the original payment method. "
                    "Items must be in original condition with all packaging and accessories. "
                    "Digital products and software licenses are non-refundable once activated unless defective. "
                    "Custom orders are non-refundable unless defective.\n\n"
                    "2. PARTIAL REFUND POLICY\n"
                    "Returns between 31-90 days qualify for store credit or 50% refund to original payment method. "
                    "Items showing signs of use may receive reduced refund (20-80% based on condition). "
                    "Customer service agents may waive restocking fees for premium/enterprise tier customers.\n\n"
                    "3. DEFECTIVE PRODUCTS\n"
                    "Defective products are covered under 12-month manufacturer warranty. "
                    "Full replacement or refund provided regardless of return window. "
                    "Customer must provide proof of defect (photos, description). "
                    "For high-value items (>$500), we may arrange on-site inspection before processing.\n\n"
                    "4. REFUND PROCESSING TIME\n"
                    "Credit card refunds: 5-10 business days. "
                    "Bank transfer: 3-5 business days. "
                    "Store credit: immediate. "
                    "Check (for cash purchases): 7-14 business days.\n\n"
                    "5. EXCEPTIONS AND ESCALATIONS\n"
                    "Refund requests over $1,000 require manager approval. "
                    "Suspected fraud: escalate to security team before processing. "
                    "International returns: customer responsible for return shipping costs unless defective. "
                    "Exceptions to this policy require written approval from the Customer Service Director."
                ),
            },
        ]
        doc_ids = {}
        for doc in documents:
            doc_id = str(uuid.uuid4())
            cur.execute(
                """
                INSERT INTO documents (id, title, domain, content, metadata)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, title
                """,
                (doc_id, doc["title"], doc["domain"], doc["content"], Json({"source": "policy_manual", "version": "2024"})),
            )
            row = cur.fetchone()
            doc_ids[row["title"]] = row["id"]
        conn.commit()
        print(f"  Seeded {len(documents)} knowledge documents")

        # ── HRIS Employees ─────────────────────────────────────────────────────
        print("Seeding HRIS employees...")
        admin_user_id = user_map.get("admin@company.com")
        departments = ["Engineering", "HR", "Finance", "Customer Ops", "IT", "Sales", "Marketing", "Operations"]
        titles_by_dept = {
            "Engineering": ["Software Engineer", "Senior Software Engineer", "Staff Engineer", "Engineering Manager"],
            "HR": ["HR Coordinator", "HR Business Partner", "HR Manager", "Recruiter"],
            "Finance": ["Financial Analyst", "Senior Financial Analyst", "Finance Manager", "Controller"],
            "Customer Ops": ["Customer Success Manager", "Support Specialist", "Support Lead", "VP Customer Success"],
            "IT": ["IT Specialist", "Systems Administrator", "IT Manager", "Security Engineer"],
            "Sales": ["Account Executive", "Sales Manager", "Business Development Rep", "VP Sales"],
            "Marketing": ["Marketing Coordinator", "Content Strategist", "Marketing Manager", "CMO"],
            "Operations": ["Operations Analyst", "Operations Manager", "Process Improvement Specialist"],
        }

        emp_ids = []
        manager_emp_id = None
        for i in range(15):
            dept = departments[i % len(departments)]
            titles = titles_by_dept[dept]
            title = titles[i % len(titles)]
            emp_id = str(uuid.uuid4())
            emp_ids.append(emp_id)
            user_id = admin_user_id if i == 0 else None
            salary = round(random.uniform(65000, 180000), 2)
            start_date = date.today() - timedelta(days=random.randint(30, 1825))
            manager_id = manager_emp_id if i > 0 and random.random() > 0.4 else None

            cur.execute(
                """
                INSERT INTO hris_employees (id, user_id, name, email, department, title, manager_id, salary, start_date, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'active')
                RETURNING id
                """,
                (
                    emp_id, user_id,
                    f"Employee {i+1}",
                    f"employee{i+1}@company.com",
                    dept, title, manager_id, salary, start_date,
                ),
            )
            if i == 0:
                manager_emp_id = emp_id

        conn.commit()
        print(f"  Seeded 15 HRIS employees")

        # Payroll records
        for emp_id in emp_ids[:10]:
            for month_offset in range(3):
                period = (date.today().replace(day=1) - timedelta(days=30 * month_offset)).strftime("%Y-%m")
                cur.execute(
                    """
                    INSERT INTO hris_payroll (employee_id, period, amount, status, processed_at)
                    VALUES (%s, %s, %s, 'processed', %s)
                    """,
                    (emp_id, period, round(random.uniform(5000, 15000), 2), datetime.now() - timedelta(days=30 * month_offset)),
                )
        conn.commit()

        # ── CRM Customers ──────────────────────────────────────────────────────
        print("Seeding CRM customers...")
        companies = [
            "Acme Corp", "TechStart Inc", "Global Retail Ltd", "MedTech Solutions",
            "FinServ Partners", "EduLearn Platform", "ManufacturePro", "RetailChain Co",
            "LogiTrans LLC", "HealthFirst Group", "DataDriven Co", "CloudFirst Inc",
            "GreenEnergy Ltd", "SmartBuild Corp", "AgriTech Farm", "AutoDrive Motors",
            "MediaStream Co", "TravelEase Inc", "FoodTech Ventures", "PropTech Realty",
        ]
        tiers = ["standard", "premium", "enterprise"]
        customer_ids = []
        for i, company in enumerate(companies):
            cid = str(uuid.uuid4())
            customer_ids.append(cid)
            cur.execute(
                """
                INSERT INTO crm_customers (id, name, email, phone, company, tier)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    cid,
                    f"Contact {i+1} at {company}",
                    f"contact{i+1}@{company.lower().replace(' ', '').replace(',', '')}.com",
                    f"+1-555-{random.randint(1000,9999)}",
                    company,
                    tiers[i % 3],
                ),
            )
        conn.commit()
        print(f"  Seeded 20 CRM customers")

        # ── CRM Cases ──────────────────────────────────────────────────────────
        print("Seeding CRM cases...")
        case_subjects = [
            "Cannot access account after password reset",
            "Billing discrepancy on latest invoice",
            "Product not working as described",
            "Request for refund - order #12345",
            "Integration API returning 500 errors",
            "Need to upgrade subscription plan",
            "Missing items in shipment",
            "Wrong product delivered",
            "Service outage affecting our team",
            "Data export not working",
            "Feature request: bulk export",
            "Slow performance on dashboard",
            "Security concern - suspicious activity",
            "Training request for new team members",
            "Contract renewal inquiry",
            "SLA breach notification",
            "Duplicate charges on account",
            "Cancellation request",
            "Technical specification questions",
            "Custom integration support needed",
            "Mobile app crashing on iOS",
            "Report generation failing",
            "User permissions not working correctly",
            "Need data migration assistance",
            "Compliance documentation request",
            "White-labeling configuration help",
            "Webhook not triggering",
            "SSO setup assistance",
            "Audit log access request",
            "Multi-region deployment question",
        ]
        statuses = ["open", "in_progress", "resolved", "closed"]
        priorities = ["low", "medium", "high", "critical"]
        for i in range(30):
            cur.execute(
                """
                INSERT INTO crm_cases (customer_id, subject, status, priority, description)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    customer_ids[i % len(customer_ids)],
                    case_subjects[i],
                    statuses[i % 4],
                    priorities[i % 4],
                    f"Customer reported: {case_subjects[i]}. Requires immediate attention from support team.",
                ),
            )
        conn.commit()
        print(f"  Seeded 30 CRM cases")

        # ── ITSM Tickets ───────────────────────────────────────────────────────
        print("Seeding ITSM tickets...")
        ticket_data = [
            ("VPN access not working from home office", "networking", "high"),
            ("New software installation request - Adobe Creative Suite", "software", "medium"),
            ("Laptop keyboard stopped working", "hardware", "high"),
            ("Email not syncing on mobile device", "software", "medium"),
            ("Request admin access for deployment pipeline", "access", "critical"),
            ("Printer not connecting to network", "hardware", "low"),
            ("Need access to production database for audit", "access", "high"),
            ("Slack notifications stopped working", "software", "low"),
            ("Second monitor not detected", "hardware", "medium"),
            ("Zoom audio issues during calls", "software", "medium"),
            ("Password reset for service account", "access", "high"),
            ("Antivirus alert on workstation", "security", "critical"),
            ("WiFi dropping connection frequently", "networking", "high"),
            ("New hire laptop setup needed", "hardware", "high"),
            ("GitHub access request for new developer", "access", "medium"),
            ("Server disk space running low", "infrastructure", "high"),
            ("SSL certificate expiring in 7 days", "security", "critical"),
            ("Docker not running on dev machine", "software", "medium"),
            ("Cloud backup failing", "infrastructure", "high"),
            ("Request for AWS IAM role changes", "access", "critical"),
        ]
        user_ids = list(user_map.values())
        for i, (title, category, priority) in enumerate(ticket_data):
            cur.execute(
                """
                INSERT INTO itsm_tickets (requester_id, title, description, category, priority, status)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    user_ids[i % len(user_ids)],
                    title,
                    f"User reported: {title}. This requires IT team attention.",
                    category,
                    priority,
                    statuses[i % 4],
                ),
            )
        conn.commit()
        print(f"  Seeded 20 ITSM tickets")

        # ── ITSM Assets ────────────────────────────────────────────────────────
        asset_types = ["laptop", "monitor", "keyboard", "mouse", "headset", "docking_station", "phone"]
        for i in range(20):
            cur.execute(
                """
                INSERT INTO itsm_assets (name, type, assigned_to, status, serial_number)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    f"Asset-{asset_types[i % len(asset_types)]}-{i+1:03d}",
                    asset_types[i % len(asset_types)],
                    emp_ids[i % len(emp_ids)] if i < 15 else None,
                    "assigned" if i < 15 else "available",
                    f"SN{random.randint(100000, 999999)}",
                ),
            )
        conn.commit()

        # ── Expense Requests ───────────────────────────────────────────────────
        print("Seeding expense requests...")
        expense_categories = ["travel", "meals", "software", "hardware", "training", "marketing", "office_supplies"]
        exp_statuses = ["pending", "approved", "rejected", "reimbursed"]
        for i in range(15):
            amount = round(random.uniform(50, 12000), 2)
            cur.execute(
                """
                INSERT INTO expense_requests (employee_id, amount, category, description, status)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    emp_ids[i % len(emp_ids)],
                    amount,
                    expense_categories[i % len(expense_categories)],
                    f"Business expense for {expense_categories[i % len(expense_categories)]} - Q{(i % 4) + 1} activity",
                    exp_statuses[i % 4],
                ),
            )
        conn.commit()
        print(f"  Seeded 15 expense requests")

        # ── ERP Orders ─────────────────────────────────────────────────────────
        print("Seeding ERP orders...")
        order_statuses = ["pending", "processing", "shipped", "delivered", "cancelled"]
        for i in range(10):
            items = [
                {"product_id": str(uuid.uuid4()), "name": f"Product {j+1}", "qty": random.randint(1, 5), "unit_price": round(random.uniform(99, 999), 2)}
                for j in range(random.randint(1, 4))
            ]
            total = sum(item["qty"] * item["unit_price"] for item in items)
            cur.execute(
                """
                INSERT INTO erp_orders (customer_id, items, total_amount, status)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    customer_ids[i % len(customer_ids)],
                    Json(items),
                    round(total, 2),
                    order_statuses[i % len(order_statuses)],
                ),
            )
        conn.commit()
        print(f"  Seeded 10 ERP orders")

        # ── Sessions ───────────────────────────────────────────────────────────
        session_ids = []
        for uid in list(user_map.values())[:5]:
            sid = str(uuid.uuid4())
            session_ids.append(sid)
            cur.execute(
                "INSERT INTO sessions (id, user_id) VALUES (%s, %s)",
                (sid, uid),
            )
        conn.commit()

        # ── Workflows ──────────────────────────────────────────────────────────
        print("Seeding completed workflows...")
        workflow_scenarios = [
            {
                "title": "Onboard new software engineer - John Doe",
                "domain": "hr",
                "status": "completed",
                "risk_score": 3.5,
                "input": {"task": "Onboard new software engineer John Doe starting Monday. Need HRIS record, laptop, GitHub access, and Slack."},
                "output": {"summary": "Successfully onboarded John Doe. Created HRIS record, submitted IT provisioning request for MacBook Pro and standard software suite. GitHub and Slack access granted. Buddy assigned: Sarah Chen. 30-day check-in scheduled.", "status": "success"},
                "steps": [
                    {"agent": "orchestrator", "action": "classify_task", "result": "domain=hr, risk=3.5"},
                    {"agent": "hr_agent", "action": "create_employee", "result": "Employee record created"},
                    {"agent": "it_agent", "action": "create_ticket", "result": "IT provisioning ticket #IT-2024-0892 created"},
                    {"agent": "hr_agent", "action": "assign_buddy", "result": "Buddy program enrollment complete"},
                ],
            },
            {
                "title": "Expense approval - AWS conference attendance $4,200",
                "domain": "finance",
                "status": "completed",
                "risk_score": 6.2,
                "input": {"task": "Submit expense request for AWS re:Invent conference: flight $1,200, hotel $2,500, registration $500. Total: $4,200"},
                "output": {"summary": "Expense request submitted for manager approval. Amount $4,200 exceeds auto-approval threshold. Manager Sarah Johnson has been notified. Estimated processing: 3-5 business days.", "approval_required": True, "approval_id": "APR-2024-0234"},
                "steps": [
                    {"agent": "orchestrator", "action": "classify_task", "result": "domain=finance, risk=6.2"},
                    {"agent": "finance_agent", "action": "submit_expense", "result": "Expense request created"},
                    {"agent": "finance_agent", "action": "check_threshold", "result": "Amount $4,200 requires manager approval"},
                ],
            },
            {
                "title": "IT ticket - VPN connectivity issue",
                "domain": "it",
                "status": "completed",
                "risk_score": 2.0,
                "input": {"task": "My VPN stopped working after the Windows update last night. I need access to internal systems to complete a critical deployment."},
                "output": {"summary": "ITSM ticket #IT-2024-1205 created with HIGH priority. Assigned to Network Operations team. Recommended immediate workaround: use mobile hotspot with direct RDP. Estimated resolution: 2 hours.", "ticket_id": "IT-2024-1205"},
                "steps": [
                    {"agent": "orchestrator", "action": "classify_task", "result": "domain=it, risk=2.0"},
                    {"agent": "it_agent", "action": "create_ticket", "result": "Ticket created with high priority"},
                    {"agent": "it_agent", "action": "assign_ticket", "result": "Assigned to net-ops team"},
                ],
            },
            {
                "title": "Customer complaint - order not delivered after 15 days",
                "domain": "customer",
                "status": "completed",
                "risk_score": 4.1,
                "input": {"task": "Customer Acme Corp (enterprise tier) ordered products 15 days ago, tracking shows delivered but they say they never received it. $2,800 order."},
                "output": {"summary": "Case #CRM-2024-0567 created for Acme Corp (Enterprise). Investigation initiated with shipping carrier. Proactive replacement order authorized given enterprise SLA. Customer contacted with apology and resolution timeline.", "case_id": "CRM-2024-0567"},
                "steps": [
                    {"agent": "orchestrator", "action": "classify_task", "result": "domain=customer, risk=4.1"},
                    {"agent": "customer_agent", "action": "get_customer", "result": "Enterprise tier customer verified"},
                    {"agent": "customer_agent", "action": "create_case", "result": "Case created"},
                    {"agent": "customer_agent", "action": "draft_response", "result": "Resolution email drafted"},
                ],
            },
            {
                "title": "Request admin access to production Kubernetes cluster",
                "domain": "it",
                "status": "awaiting_approval",
                "risk_score": 9.2,
                "input": {"task": "I need cluster-admin access to the production Kubernetes cluster to debug a critical issue affecting customer data."},
                "output": {"summary": "Admin access request flagged as HIGH RISK (score: 9.2). Approval required from IT Security team and CISO. Ticket #IT-2024-1891 created. Temporary read-only access granted for initial investigation.", "requires_approval": True},
                "steps": [
                    {"agent": "orchestrator", "action": "classify_task", "result": "domain=it, risk=9.2 - high risk"},
                    {"agent": "it_agent", "action": "create_ticket", "result": "Privileged access ticket created"},
                    {"agent": "orchestrator", "action": "check_approval", "result": "Approval required - pausing workflow"},
                ],
            },
        ]

        wf_ids = []
        for i, wf in enumerate(workflow_scenarios):
            wf_id = str(uuid.uuid4())
            wf_ids.append(wf_id)
            completed_at = (datetime.now() - timedelta(hours=random.randint(1, 72))) if wf["status"] == "completed" else None
            cur.execute(
                """
                INSERT INTO workflows (id, session_id, user_id, title, status, domain, input, output, steps, risk_score, completed_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    wf_id,
                    session_ids[i % len(session_ids)],
                    list(user_map.values())[i % len(user_map)],
                    wf["title"],
                    wf["status"],
                    wf["domain"],
                    Json(wf["input"]),
                    Json(wf["output"]),
                    Json(wf["steps"]),
                    wf["risk_score"],
                    completed_at,
                ),
            )
        conn.commit()
        print(f"  Seeded 5 workflows")

        # ── Approvals ──────────────────────────────────────────────────────────
        print("Seeding approvals...")
        approvals_data = [
            {
                "workflow_id": wf_ids[4],  # high-risk k8s access
                "requested_by": list(user_map.values())[4],
                "assigned_to_role": "admin",
                "status": "pending",
                "reason": "Production cluster-admin access requires security review per Information Security Policy section 1.",
            },
            {
                "workflow_id": wf_ids[1],  # finance expense
                "requested_by": list(user_map.values())[2],
                "assigned_to_role": "manager",
                "status": "approved",
                "reason": "Expense within budget allocation for Q4 training and conference attendance.",
            },
            {
                "workflow_id": wf_ids[0],  # onboarding
                "requested_by": list(user_map.values())[0],
                "assigned_to_role": "manager",
                "status": "pending",
                "reason": "New hire onboarding requires manager sign-off on access permissions per security policy.",
            },
        ]
        for appr in approvals_data:
            cur.execute(
                """
                INSERT INTO approvals (workflow_id, requested_by, assigned_to_role, status, reason, resolved_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    appr["workflow_id"],
                    appr["requested_by"],
                    appr["assigned_to_role"],
                    appr["status"],
                    appr["reason"],
                    datetime.now() - timedelta(hours=2) if appr["status"] != "pending" else None,
                ),
            )
        conn.commit()
        print(f"  Seeded 3 approvals")

        # ── Audit Log ──────────────────────────────────────────────────────────
        print("Seeding audit log...")
        audit_actions = [
            ("login", "user", None),
            ("workflow_started", "workflow", None),
            ("workflow_completed", "workflow", None),
            ("approval_requested", "approval", None),
            ("approval_granted", "approval", None),
            ("approval_rejected", "approval", None),
            ("rag_query", "document", None),
            ("agent_invoked", "agent", None),
            ("tool_called", "tool", None),
            ("document_ingested", "document", None),
        ]
        all_user_ids = list(user_map.values())
        for i in range(50):
            action, entity_type, _ = audit_actions[i % len(audit_actions)]
            wf_id = wf_ids[i % len(wf_ids)] if "workflow" in action or "approval" in action else None
            cur.execute(
                """
                INSERT INTO audit_log (user_id, session_id, workflow_id, action, entity_type, entity_id, details, ip_address, created_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    all_user_ids[i % len(all_user_ids)],
                    session_ids[i % len(session_ids)],
                    wf_id,
                    action,
                    entity_type,
                    str(uuid.uuid4()),
                    Json({"source": "demo_seed", "index": i, "agent": ["hr_agent", "it_agent", "finance_agent", "customer_agent"][i % 4]}),
                    f"192.168.{random.randint(1, 254)}.{random.randint(1, 254)}",
                    datetime.now() - timedelta(hours=random.randint(1, 720)),
                ),
            )
        conn.commit()
        print(f"  Seeded 50 audit log entries")

        print("\n✓ Database seeding complete!")
        print("Note: Run the API's /api/rag/ingest endpoints or embed_and_store() to generate document embeddings.")

    except Exception as e:
        conn.rollback()
        print(f"Error during seeding: {e}")
        raise
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    seed()
