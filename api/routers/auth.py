"""
Authentication router - login, current user, and demo token endpoints.
"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from api.auth.rbac import (
    create_token,
    verify_token,
    get_current_user,
    ROLE_PERMISSIONS,
    DEMO_ADMIN_USER,
)
from api.audit.logger import audit_logger
from api.db.connection import execute_one, execute_write

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    token: str
    user: dict


# ── Routes ─────────────────────────────────────────────────────────────────────

@router.post("/login")
async def login(request_body: LoginRequest, http_request: Request):
    """
    Authenticate a user and return a JWT token.

    In demo mode, any password works for seeded users.
    Returns a token valid for 24 hours.
    """
    email = request_body.email.strip().lower()

    if not email:
        raise HTTPException(status_code=400, detail="Email is required")

    # Look up user in database
    user_row = execute_one(
        """
        SELECT u.id, u.email, u.name, u.department, r.name as role
        FROM users u
        JOIN roles r ON u.role_id = r.id
        WHERE LOWER(u.email) = %s
        """,
        (email,),
    )

    if not user_row:
        # For demo purposes, return a helpful error
        raise HTTPException(
            status_code=401,
            detail="User not found. Try one of the seeded accounts: admin@company.com, sarah.manager@company.com, etc.",
        )

    user_id = str(user_row["id"])
    role = user_row["role"]
    name = user_row["name"]
    department = user_row.get("department", "")

    # Create JWT token (demo mode: any password accepted)
    token = create_token(
        user_id=user_id,
        role=role,
        email=email,
        name=name,
        department=department or "",
    )

    # Log the login event
    ip = http_request.client.host if http_request.client else None
    audit_logger.log_login(user_id=user_id, email=email, ip=ip)

    return {
        "token": token,
        "user": {
            "id": user_id,
            "email": email,
            "name": name,
            "role": role,
            "department": department,
            "permissions": ROLE_PERMISSIONS.get(role, []),
        },
    }


@router.get("/me")
async def get_me(http_request: Request):
    """Return current user information from JWT token."""
    from fastapi import Request as FastAPIRequest
    user = await get_current_user(http_request)
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "department": user.department,
        "permissions": user.permissions,
    }


@router.get("/demo-token")
async def get_demo_token():
    """
    Return a demo admin token without requiring credentials.
    Useful for quickly exploring the platform in demo environments.
    """
    token = create_token(
        user_id=DEMO_ADMIN_USER.id,
        role="admin",
        email=DEMO_ADMIN_USER.email,
        name=DEMO_ADMIN_USER.name,
        department=DEMO_ADMIN_USER.department or "IT",
    )

    return {
        "token": token,
        "user": {
            "id": DEMO_ADMIN_USER.id,
            "email": DEMO_ADMIN_USER.email,
            "name": DEMO_ADMIN_USER.name,
            "role": "admin",
            "department": "IT",
            "permissions": ROLE_PERMISSIONS["admin"],
        },
        "note": "This is a demo token with admin access. It expires in 24 hours.",
    }


@router.get("/users")
async def list_users(http_request: Request):
    """List all users (admin only). Used for the demo login selector."""
    current_user = await get_current_user(http_request)

    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    from api.db.connection import execute_query
    rows = execute_query(
        """
        SELECT u.id, u.email, u.name, u.department, r.name as role
        FROM users u
        JOIN roles r ON u.role_id = r.id
        ORDER BY r.name, u.name
        """
    )

    return {
        "users": [
            {
                "id": str(row["id"]),
                "email": row["email"],
                "name": row["name"],
                "role": row["role"],
                "department": row["department"],
            }
            for row in rows
        ]
    }
