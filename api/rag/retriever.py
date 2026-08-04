"""
RAG (Retrieval Augmented Generation) retriever.
Queries document chunks using pgvector cosine similarity,
with full-text search (tsvector) as fallback.
"""

import logging
from typing import Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ChunkResult:
    chunk_id: str
    document_id: str
    document_title: str
    domain: str
    content: str
    chunk_index: int
    similarity_score: float

    def to_dict(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "document_title": self.document_title,
            "domain": self.domain,
            "content": self.content,
            "chunk_index": self.chunk_index,
            "similarity_score": round(self.similarity_score, 4),
        }


class RAGRetriever:
    """
    Retrieves relevant document chunks for a query using:
    1. pgvector cosine similarity (primary)
    2. PostgreSQL full-text search tsvector (fallback)
    """

    def query(
        self,
        text: str,
        domain: Optional[str] = None,
        top_k: int = 3,
    ) -> list[ChunkResult]:
        """
        Retrieve the most relevant document chunks for a query.

        Args:
            text: The query text
            domain: Optional domain filter (hr, it, finance, customer)
            top_k: Number of results to return

        Returns:
            List of ChunkResult objects ordered by relevance
        """
        # Try pgvector similarity search first
        try:
            results = self._vector_search(text, domain, top_k)
            if results:
                return results
        except Exception as e:
            logger.warning("pgvector search failed: %s. Trying full-text search.", e)

        # Fall back to full-text search
        try:
            return self._fulltext_search(text, domain, top_k)
        except Exception as e:
            logger.error("Full-text search also failed: %s", e)
            return []

    def _vector_search(
        self, text: str, domain: Optional[str], top_k: int
    ) -> list[ChunkResult]:
        """Perform cosine similarity search using pgvector."""
        from api.rag.embeddings import embed_text
        from api.db.connection import execute_query

        embedding = embed_text(text)
        embedding_str = "[" + ",".join(str(v) for v in embedding) + "]"

        if domain:
            rows = execute_query(
                """
                SELECT
                    dc.id as chunk_id,
                    dc.document_id,
                    d.title as document_title,
                    d.domain,
                    dc.content,
                    dc.chunk_index,
                    1 - (dc.embedding <=> %s::vector) as similarity_score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                WHERE d.domain = %s
                  AND dc.embedding IS NOT NULL
                ORDER BY dc.embedding <=> %s::vector
                LIMIT %s
                """,
                (embedding_str, domain, embedding_str, top_k),
            )
        else:
            rows = execute_query(
                """
                SELECT
                    dc.id as chunk_id,
                    dc.document_id,
                    d.title as document_title,
                    d.domain,
                    dc.content,
                    dc.chunk_index,
                    1 - (dc.embedding <=> %s::vector) as similarity_score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                WHERE dc.embedding IS NOT NULL
                ORDER BY dc.embedding <=> %s::vector
                LIMIT %s
                """,
                (embedding_str, embedding_str, top_k),
            )

        return [
            ChunkResult(
                chunk_id=str(row["chunk_id"]),
                document_id=str(row["document_id"]),
                document_title=row["document_title"],
                domain=row["domain"],
                content=row["content"],
                chunk_index=row["chunk_index"],
                similarity_score=float(row["similarity_score"] or 0.0),
            )
            for row in rows
        ]

    def _fulltext_search(
        self, text: str, domain: Optional[str], top_k: int
    ) -> list[ChunkResult]:
        """Perform full-text search using PostgreSQL tsvector."""
        from api.db.connection import execute_query

        # Prepare tsquery: convert text to plainto_tsquery format
        if domain:
            rows = execute_query(
                """
                SELECT
                    dc.id as chunk_id,
                    dc.document_id,
                    d.title as document_title,
                    d.domain,
                    dc.content,
                    dc.chunk_index,
                    ts_rank(to_tsvector('english', dc.content), plainto_tsquery('english', %s)) as similarity_score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                WHERE d.domain = %s
                  AND to_tsvector('english', dc.content) @@ plainto_tsquery('english', %s)
                ORDER BY similarity_score DESC
                LIMIT %s
                """,
                (text, domain, text, top_k),
            )
        else:
            rows = execute_query(
                """
                SELECT
                    dc.id as chunk_id,
                    dc.document_id,
                    d.title as document_title,
                    d.domain,
                    dc.content,
                    dc.chunk_index,
                    ts_rank(to_tsvector('english', dc.content), plainto_tsquery('english', %s)) as similarity_score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                WHERE to_tsvector('english', dc.content) @@ plainto_tsquery('english', %s)
                ORDER BY similarity_score DESC
                LIMIT %s
                """,
                (text, text, top_k),
            )

        if not rows:
            # If no FTS matches, do a simple ILIKE keyword search
            keyword = f"%{text[:50]}%"
            domain_filter = "AND d.domain = %s" if domain else ""
            params = [keyword, keyword]
            if domain:
                params.insert(1, domain)
            rows = execute_query(
                f"""
                SELECT
                    dc.id as chunk_id,
                    dc.document_id,
                    d.title as document_title,
                    d.domain,
                    dc.content,
                    dc.chunk_index,
                    0.1 as similarity_score
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                WHERE dc.content ILIKE %s {domain_filter}
                LIMIT %s
                """,
                (*params, top_k) if domain else (keyword, top_k),
            )

        return [
            ChunkResult(
                chunk_id=str(row["chunk_id"]),
                document_id=str(row["document_id"]),
                document_title=row["document_title"],
                domain=row["domain"],
                content=row["content"],
                chunk_index=row["chunk_index"],
                similarity_score=float(row["similarity_score"] or 0.1),
            )
            for row in rows
        ]

    def format_context(self, chunks: list[ChunkResult]) -> str:
        """
        Format retrieved chunks into a context string suitable for injection
        into an agent's system prompt or user message.

        Args:
            chunks: List of ChunkResult objects from query()

        Returns:
            Formatted context string with source attribution
        """
        if not chunks:
            return "No relevant knowledge base articles found."

        lines = ["## Relevant Knowledge Base Context\n"]
        for i, chunk in enumerate(chunks, 1):
            lines.append(
                f"### Source {i}: {chunk.document_title} (domain: {chunk.domain}, "
                f"relevance: {chunk.similarity_score:.2%})\n"
            )
            lines.append(chunk.content)
            lines.append("")

        lines.append("---\nUse the above context to inform your response. Cite specific policy sections when applicable.")
        return "\n".join(lines)


# Singleton instance
rag_retriever = RAGRetriever()
