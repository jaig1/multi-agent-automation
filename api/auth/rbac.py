"""
JWT-based authentication and role-based access control (RBAC).
Supports admin, manager, and employee roles with permission matrix.
Demo mode: returns admin user when no Authorization header is present.
"""

import os
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Request, HTTPException, status
from jose import JWTError, jwt
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────
JWT_SECRET = os.getenv("JWT_SECRET", "demo-secret-key-change-in-production-please")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

# ── Permission Matrix ──────────────────────────────────────────────────────────
ROLE_PERMISSIONS: dict[str, list[str]] = {
    "admin": [
        "run_workflows",
        "approve_workflows",
        "view_audit",
        "view_metrics",
        "manage_users",
        "manage_documents",
        "view_own_workflows",
        "manage_roles",
    ],
    "manager": [
        "run_workflows",
        "approve_workflows",
        "view_audit",
        "view_metrics",
        "view_own_workflows",
    ],
    "employee": [
        "run_workflows",
        "view_own_workflows",
    ],
}

# ── Data Models ────────────────────────────────────────────────────────────────

class User(BaseModel):
    id: str
    email: str
    name: str
    role: str
    department: Optional[str] = None
    permissions: list[str] = []


DEMO_ADMIN_USER = User(
    id="00000000-0000-0000-0000-000000000001",
    email="admin@company.com",
    name="Demo Admin",
    role="admin",
    department="IT",
    permissions=ROLE_PERMISSIONS["admin"],
)


# ── Token Functions ────────────────────────────────────────────────────────────

def create_token(user_id: str, role: str, email: str, name: str = "", department: str = "") -> str:
    """Create a JWT token for the given user."""
    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_HOURS)
    payload = {
        "sub": user_id,
        "role": role,
        "email": email,
        "name": name,
        "department": department,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str) -> dict:
    """Verify a JWT token and return the payload."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _extract_token(request: Request) -> Optional[str]:
    """Extract JWT token from Authorization header."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:]
    return None


async def get_current_user(request: Request) -> User:
    """
    FastAPI dependency that returns the current authenticated user.
    In demo mode (no Authorization header), returns the demo admin user.
    """
    token = _extract_token(request)

    # Demo mode: no token provided → return demo admin
    if not token:
        return DEMO_ADMIN_USER

    payload = verify_token(token)
    role = payload.get("role", "employee")

    user = User(
        id=payload.get("sub", DEMO_ADMIN_USER.id),
        email=payload.get("email", ""),
        name=payload.get("name", ""),
        role=role,
        department=payload.get("department"),
        permissions=ROLE_PERMISSIONS.get(role, []),
    )
    return user


def require_role(*roles: str):
    """
    FastAPI dependency factory that requires the user to have one of the given roles.

    Usage:
        @router.get("/admin-only", dependencies=[Depends(require_role("admin"))])
    """
    async def _dependency(request: Request) -> User:
        user = await get_current_user(request)
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This endpoint requires one of these roles: {', '.join(roles)}. Your role: {user.role}",
            )
        return user
    return _dependency


def require_permission(permission: str):
    """
    FastAPI dependency factory that requires the user to have a specific permission.

    Usage:
        @router.post("/workflows/run", dependencies=[Depends(require_permission("run_workflows"))])
    """
    async def _dependency(request: Request) -> User:
        user = await get_current_user(request)
        role_perms = ROLE_PERMISSIONS.get(user.role, [])
        if permission not in role_perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission '{permission}' required. Your role '{user.role}' does not have this permission.",
            )
        return user
    return _dependency


def get_user_from_db(email: str) -> Optional[dict]:
    """Look up a user by email. Returns dict with id, name, role, department."""
    try:
        from api.db.connection import execute_one
        row = execute_one(
            """
            SELECT u.id, u.email, u.name, u.department, r.name as role
            FROM users u
            JOIN roles r ON u.role_id = r.id
            WHERE u.email = %s
            """,
            (email,),
        )
        return row
    except Exception as e:
        logger.warning("DB lookup for user %s failed: %s", email, e)
        return None
