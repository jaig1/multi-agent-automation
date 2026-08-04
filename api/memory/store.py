"""
Conversation memory store backed by the messages and sessions tables.
Provides session lifecycle management and message history retrieval.
"""

import uuid
import logging
from typing import Optional
from datetime import datetime

from psycopg2.extras import Json

logger = logging.getLogger(__name__)


class Session:
    def __init__(self, id: str, user_id: str, created_at: datetime, last_active: datetime):
        self.id = id
        self.user_id = user_id
        self.created_at = created_at
        self.last_active = last_active

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_active": self.last_active.isoformat() if self.last_active else None,
        }


class Message:
    def __init__(self, id: str, session_id: str, role: str, content: str,
                 agent_name: Optional[str], created_at: datetime):
        self.id = id
        self.session_id = session_id
        self.role = role
        self.content = content
        self.agent_name = agent_name
        self.created_at = created_at

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content,
            "agent_name": self.agent_name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def to_anthropic_format(self) -> dict:
        """Convert to Anthropic messages API format."""
        return {
            "role": self.role if self.role in ("user", "assistant") else "user",
            "content": self.content,
        }


class ConversationMemory:
    """
    Manages conversation sessions and message history.
    Backed by the sessions and messages PostgreSQL tables.
    """

    def get_session(self, session_id: str) -> Optional[Session]:
        """Retrieve a session by ID and update last_active timestamp."""
        from api.db.connection import execute_write, execute_one
        row = execute_write(
            """
            UPDATE sessions SET last_active = NOW()
            WHERE id = %s
            RETURNING id, user_id, created_at, last_active
            """,
            (session_id,),
        )
        if not row:
            return None
        return Session(
            id=str(row["id"]),
            user_id=str(row["user_id"]),
            created_at=row["created_at"],
            last_active=row["last_active"],
        )

    def create_session(self, user_id: str) -> Session:
        """Create a new conversation session for a user."""
        from api.db.connection import execute_write
        session_id = str(uuid.uuid4())
        row = execute_write(
            """
            INSERT INTO sessions (id, user_id)
            VALUES (%s, %s)
            RETURNING id, user_id, created_at, last_active
            """,
            (session_id, user_id),
        )
        if not row:
            raise RuntimeError(f"Failed to create session for user {user_id}")
        return Session(
            id=str(row["id"]),
            user_id=str(row["user_id"]),
            created_at=row["created_at"],
            last_active=row["last_active"],
        )

    def get_or_create_session(self, session_id: Optional[str], user_id: str) -> Session:
        """Get an existing session or create a new one."""
        if session_id:
            session = self.get_session(session_id)
            if session:
                return session
        return self.create_session(user_id)

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        agent_name: Optional[str] = None,
    ) -> Message:
        """
        Add a message to the conversation history.

        Args:
            session_id: UUID of the session
            role: 'user', 'assistant', or 'system'
            content: Message text content
            agent_name: Optional name of the agent that produced this message

        Returns:
            The created Message object
        """
        from api.db.connection import execute_write
        msg_id = str(uuid.uuid4())
        row = execute_write(
            """
            INSERT INTO messages (id, session_id, role, content, agent_name)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id, session_id, role, content, agent_name, created_at
            """,
            (msg_id, session_id, role, content, agent_name),
        )
        if not row:
            raise RuntimeError(f"Failed to insert message into session {session_id}")
        return Message(
            id=str(row["id"]),
            session_id=str(row["session_id"]),
            role=row["role"],
            content=row["content"],
            agent_name=row["agent_name"],
            created_at=row["created_at"],
        )

    def get_history(self, session_id: str, limit: int = 10) -> list[Message]:
        """
        Retrieve the most recent messages for a session.

        Args:
            session_id: UUID of the session
            limit: Maximum number of messages to return (most recent first, reversed for chronological order)

        Returns:
            List of Message objects in chronological order
        """
        from api.db.connection import execute_query
        rows = execute_query(
            """
            SELECT id, session_id, role, content, agent_name, created_at
            FROM messages
            WHERE session_id = %s
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (session_id, limit),
        )
        # Reverse to return chronological order
        messages = []
        for row in reversed(rows):
            messages.append(Message(
                id=str(row["id"]),
                session_id=str(row["session_id"]),
                role=row["role"],
                content=row["content"],
                agent_name=row["agent_name"],
                created_at=row["created_at"],
            ))
        return messages

    def get_history_for_llm(self, session_id: str, limit: int = 10) -> list[dict]:
        """
        Get conversation history formatted for the Anthropic API messages parameter.
        Filters to only user/assistant roles and ensures alternating pattern.
        """
        messages = self.get_history(session_id, limit)
        formatted = []
        last_role = None
        for msg in messages:
            if msg.role in ("user", "assistant"):
                # Skip duplicate consecutive roles (LLM requirement)
                if msg.role != last_role:
                    formatted.append({"role": msg.role, "content": msg.content})
                    last_role = msg.role
        return formatted

    def clear_session(self, session_id: str) -> int:
        """Delete all messages for a session. Returns count deleted."""
        from api.db.connection import execute_write, get_db
        with get_db() as cur:
            cur.execute(
                "DELETE FROM messages WHERE session_id = %s",
                (session_id,),
            )
            return cur.rowcount


# Singleton instance
memory_store = ConversationMemory()
