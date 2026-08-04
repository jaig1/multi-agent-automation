"""
Text embedding utilities for the RAG (Retrieval Augmented Generation) system.

Primary: OpenAI text-embedding-ada-002 (1536-dim) via openai library.
Fallback: TF-IDF cosine similarity for demo environments without an API key.
"""

import os
import re
import math
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Detect which embedding backend to use
_OPENAI_AVAILABLE = False
_openai_client = None

try:
    from openai import OpenAI
    _api_key = os.getenv("OPENAI_API_KEY")
    if _api_key:
        _openai_client = OpenAI(api_key=_api_key)
        _OPENAI_AVAILABLE = True
        logger.info("OpenAI embedding client initialized")
    else:
        logger.info("OPENAI_API_KEY not set; using TF-IDF fallback for embeddings")
except ImportError:
    logger.info("openai library not available; using TF-IDF fallback for embeddings")

EMBEDDING_DIM = 1536  # OpenAI ada-002 dimension; TF-IDF pads/truncates to match


# ── Text Chunking ──────────────────────────────────────────────────────────────

def chunk_document(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """
    Split a document into overlapping chunks by word count.

    Args:
        text: The full document text
        chunk_size: Target words per chunk
        overlap: Words to overlap between adjacent chunks

    Returns:
        List of text chunks
    """
    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text.strip())
    words = text.split()

    if len(words) <= chunk_size:
        return [text]

    chunks = []
    step = chunk_size - overlap
    i = 0
    while i < len(words):
        chunk_words = words[i: i + chunk_size]
        chunks.append(' '.join(chunk_words))
        i += step
        if i + chunk_size > len(words) and i < len(words):
            # Capture the final tail without creating a tiny sliver
            remaining = words[i:]
            if len(remaining) > overlap:
                chunks.append(' '.join(remaining))
            break

    return chunks


# ── TF-IDF Fallback ────────────────────────────────────────────────────────────

def _tokenize(text: str) -> list[str]:
    """Simple tokenizer: lowercase, split on non-alphanumeric."""
    return re.findall(r'[a-z0-9]+', text.lower())


def _tfidf_vector(text: str, vocab: Optional[list[str]] = None) -> list[float]:
    """
    Compute a TF-IDF-inspired vector for the text.
    Produces a fixed-dimension vector by hashing terms into EMBEDDING_DIM buckets.
    """
    tokens = _tokenize(text)
    if not tokens:
        return [0.0] * EMBEDDING_DIM

    # Term frequency
    tf: dict[str, float] = {}
    for token in tokens:
        tf[token] = tf.get(token, 0) + 1
    total = len(tokens)
    for token in tf:
        tf[token] /= total

    # Hash terms into embedding dimensions using polynomial hashing
    vec = [0.0] * EMBEDDING_DIM
    for token, weight in tf.items():
        # Two different hash functions to reduce collision impact
        h1 = hash(token) % EMBEDDING_DIM
        h2 = hash(token + "_b") % EMBEDDING_DIM
        vec[h1] += weight
        vec[h2] += weight * 0.5

    # L2 normalize
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]

    return vec


# ── Public API ─────────────────────────────────────────────────────────────────

def embed_text(text: str) -> list[float]:
    """
    Embed a text string into a vector representation.

    Uses OpenAI text-embedding-ada-002 if OPENAI_API_KEY is set,
    otherwise falls back to TF-IDF hashing approach.

    Args:
        text: Input text to embed

    Returns:
        List of floats representing the embedding vector (length = EMBEDDING_DIM)
    """
    if _OPENAI_AVAILABLE and _openai_client:
        try:
            response = _openai_client.embeddings.create(
                model="text-embedding-ada-002",
                input=text[:8000],  # API limit
            )
            return response.data[0].embedding
        except Exception as e:
            logger.warning("OpenAI embedding failed: %s. Falling back to TF-IDF.", e)

    # TF-IDF fallback
    return _tfidf_vector(text)


def embed_texts_batch(texts: list[str]) -> list[list[float]]:
    """
    Embed multiple texts. Uses batch API for OpenAI, sequential for TF-IDF.

    Args:
        texts: List of text strings

    Returns:
        List of embedding vectors
    """
    if _OPENAI_AVAILABLE and _openai_client and texts:
        try:
            # OpenAI supports batch embedding
            truncated = [t[:8000] for t in texts]
            response = _openai_client.embeddings.create(
                model="text-embedding-ada-002",
                input=truncated,
            )
            # Responses are ordered
            return [item.embedding for item in sorted(response.data, key=lambda x: x.index)]
        except Exception as e:
            logger.warning("OpenAI batch embedding failed: %s. Falling back to TF-IDF.", e)

    return [_tfidf_vector(t) for t in texts]


def embed_and_store(document_id: str, chunks: list[str]) -> int:
    """
    Compute embeddings for all chunks and store them in the document_chunks table.

    Args:
        document_id: UUID of the parent document
        chunks: List of text chunks to embed and store

    Returns:
        Number of chunks stored
    """
    from api.db.connection import get_db

    if not chunks:
        return 0

    # Batch embed all chunks
    embeddings = embed_texts_batch(chunks)

    stored = 0
    with get_db() as cur:
        for idx, (chunk_text, embedding) in enumerate(zip(chunks, embeddings)):
            # Format embedding as PostgreSQL vector literal: '[0.1, 0.2, ...]'
            embedding_str = "[" + ",".join(str(v) for v in embedding) + "]"
            cur.execute(
                """
                INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
                VALUES (%s, %s, %s, %s::vector)
                """,
                (document_id, idx, chunk_text, embedding_str),
            )
            stored += 1

    logger.info("Stored %d chunks for document %s", stored, document_id)
    return stored


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)
