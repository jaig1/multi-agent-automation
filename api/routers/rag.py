"""
RAG router - document ingestion, querying, and management.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.auth.rbac import get_current_user, require_role, User
from api.rag.retriever import rag_retriever
from api.rag.embeddings import chunk_document, embed_and_store
from api.audit.logger import audit_logger
from api.db.connection import execute_query, execute_one, execute_write

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/rag", tags=["rag"])


class QueryRequest(BaseModel):
    query: str
    domain: Optional[str] = None
    top_k: int = 3


class IngestRequest(BaseModel):
    title: str
    domain: str
    content: str
    metadata: Optional[dict] = None


# ── Routes ─────────────────────────────────────────────────────────────────────

@router.post("/query")
async def query_rag(
    request: QueryRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Query the knowledge base and return the most relevant document chunks.
    """
    if not request.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    if request.top_k < 1 or request.top_k > 20:
        raise HTTPException(status_code=400, detail="top_k must be between 1 and 20")

    chunks = rag_retriever.query(
        text=request.query,
        domain=request.domain,
        top_k=request.top_k,
    )

    # Log the RAG query
    audit_logger.log_rag_query(
        user_id=current_user.id,
        query=request.query,
        domain=request.domain,
        result_count=len(chunks),
    )

    formatted_context = rag_retriever.format_context(chunks)

    return {
        "query": request.query,
        "domain": request.domain,
        "results": [chunk.to_dict() for chunk in chunks],
        "formatted_context": formatted_context,
        "total_results": len(chunks),
    }


@router.post("/ingest")
async def ingest_document(
    request: IngestRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Ingest a new document: chunk it, embed each chunk, and store in the database.
    Requires admin role.
    """
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can ingest documents")

    if not request.title.strip():
        raise HTTPException(status_code=400, detail="Title cannot be empty")

    if not request.content.strip():
        raise HTTPException(status_code=400, detail="Content cannot be empty")

    valid_domains = {"hr", "it", "finance", "customer", "general"}
    if request.domain not in valid_domains:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid domain. Must be one of: {', '.join(sorted(valid_domains))}",
        )

    from psycopg2.extras import Json

    # Create document record
    doc_row = execute_write(
        """
        INSERT INTO documents (title, domain, content, metadata)
        VALUES (%s, %s, %s, %s)
        RETURNING id, title, domain, created_at
        """,
        (request.title.strip(), request.domain, request.content.strip(), Json(request.metadata or {})),
    )

    if not doc_row:
        raise HTTPException(status_code=500, detail="Failed to create document record")

    document_id = str(doc_row["id"])

    # Chunk the document
    chunks = chunk_document(request.content.strip())
    logger.info("Document %s: %d chunks generated", document_id, len(chunks))

    # Embed and store chunks
    try:
        stored_count = embed_and_store(document_id, chunks)
    except Exception as e:
        logger.error("Failed to embed document %s: %s", document_id, e)
        # Still return success for the document creation; embeddings can be retried
        stored_count = 0

    # Audit log
    audit_logger.log_document_ingested(
        user_id=current_user.id,
        document_id=document_id,
        title=request.title,
        domain=request.domain,
        chunk_count=stored_count,
    )

    logger.info("Ingested document '%s' (%s): %d chunks embedded", request.title, document_id, stored_count)

    return {
        "document_id": document_id,
        "title": doc_row["title"],
        "domain": doc_row["domain"],
        "chunks_created": len(chunks),
        "chunks_embedded": stored_count,
        "created_at": doc_row["created_at"].isoformat() if doc_row["created_at"] else None,
        "message": f"Document ingested successfully with {stored_count} embedded chunks.",
    }


@router.get("/documents")
async def list_documents(
    domain: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    """
    List all documents with their chunk counts and metadata.
    """
    if domain:
        rows = execute_query(
            """
            SELECT
                d.id, d.title, d.domain, d.metadata, d.created_at,
                COUNT(dc.id) as chunk_count
            FROM documents d
            LEFT JOIN document_chunks dc ON d.id = dc.document_id
            WHERE d.domain = %s
            GROUP BY d.id, d.title, d.domain, d.metadata, d.created_at
            ORDER BY d.created_at DESC
            """,
            (domain,),
        )
    else:
        rows = execute_query(
            """
            SELECT
                d.id, d.title, d.domain, d.metadata, d.created_at,
                COUNT(dc.id) as chunk_count
            FROM documents d
            LEFT JOIN document_chunks dc ON d.id = dc.document_id
            GROUP BY d.id, d.title, d.domain, d.metadata, d.created_at
            ORDER BY d.created_at DESC
            """
        )

    documents = []
    for row in rows:
        doc = dict(row)
        doc["id"] = str(doc["id"])
        if doc.get("created_at") and hasattr(doc["created_at"], "isoformat"):
            doc["created_at"] = doc["created_at"].isoformat()
        doc["chunk_count"] = int(doc.get("chunk_count") or 0)
        documents.append(doc)

    return {"documents": documents, "total": len(documents)}


@router.get("/documents/{document_id}")
async def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
):
    """Get a single document with its chunks (without embeddings)."""
    row = execute_one(
        "SELECT id, title, domain, content, metadata, created_at FROM documents WHERE id = %s",
        (document_id,),
    )

    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    doc = dict(row)
    doc["id"] = str(doc["id"])
    if doc.get("created_at") and hasattr(doc["created_at"], "isoformat"):
        doc["created_at"] = doc["created_at"].isoformat()

    # Get chunk info (without embeddings)
    chunks = execute_query(
        "SELECT id, chunk_index, content, created_at FROM document_chunks WHERE document_id = %s ORDER BY chunk_index",
        (document_id,),
    )
    doc["chunks"] = [
        {
            "id": str(c["id"]),
            "chunk_index": c["chunk_index"],
            "content": c["content"],
        }
        for c in chunks
    ]
    doc["chunk_count"] = len(chunks)

    return doc


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
):
    """Delete a document and all its chunks. Admin only."""
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only admins can delete documents")

    row = execute_one("SELECT id, title FROM documents WHERE id = %s", (document_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Document not found")

    execute_write("DELETE FROM documents WHERE id = %s", (document_id,))

    return {"message": f"Document '{row['title']}' and all chunks deleted successfully"}
