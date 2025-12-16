"""
RAG (Retrieval Augmented Generation) Service

This repo’s frontend expects streaming answers from `POST /api/chat`. To ensure answers are
grounded in the uploaded documents (including tables/charts), the backend needs a document-level
retrieval index rather than only a transaction keyword filter.

This module implements:
- In-memory per-document chunk index (text + tables + optional vision page summaries)
- Lightweight BM25-style lexical retrieval (no external embedding dependency)
- Context building with citations (filename + page + chunk type)
"""

from __future__ import annotations

import math
import re
import threading
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Tuple


@dataclass(frozen=True)
class RagChunk:
    chunk_id: str
    doc_id: str
    filename: str
    page: Optional[int]
    kind: str  # "text" | "table" | "vision" | "csv" | "image"
    text: str


class RAGService:
    """
    In-memory RAG index with lexical retrieval.

    Notes:
    - Designed to work without external embedding services.
    - Supports per-document filtering by doc_id.
    - Thread-safe for concurrent upload/query in FastAPI.
    """

    def __init__(self, max_context_chars: int = 14000):
        self.max_context_chars = max_context_chars

        self._lock = threading.RLock()
        self._chunks: List[RagChunk] = []
        self._chunks_by_doc: Dict[str, List[int]] = {}

        # BM25-ish stats
        self._tf: List[Dict[str, int]] = []  # per chunk term frequency
        self._dl: List[int] = []  # per chunk document length (token count)
        self._df: Dict[str, int] = {}  # document frequency
        self._avgdl: float = 1.0

    # -------------------------
    # Public API
    # -------------------------

    def has_doc(self, doc_id: str) -> bool:
        with self._lock:
            return doc_id in self._chunks_by_doc and len(self._chunks_by_doc[doc_id]) > 0

    def index_document(
        self,
        doc: Dict[str, Any],
        *,
        include_vision_pages: Optional[List[int]] = None,
        vision_page_summaries: Optional[Dict[int, str]] = None,
    ) -> int:
        """
        Index a single document into chunks.

        Args:
            doc: documents_store record containing id/filename/type/content/raw_bytes
            include_vision_pages: optional list of page numbers to expect vision summaries for
            vision_page_summaries: optional mapping {page_num: summary_text} (already computed)
        Returns:
            Number of chunks added for this doc.
        """
        doc_id = doc.get("id") or ""
        filename = doc.get("filename") or "unknown"
        doc_type = (doc.get("type") or "").lower()
        content = doc.get("content") or ""

        if not doc_id:
            return 0

        chunks_to_add: List[RagChunk] = []

        # 1) Primary content chunking
        if doc_type == "pdf":
            chunks_to_add.extend(self._chunk_pdf_like_text(doc_id, filename, content))
        elif doc_type == "csv":
            chunks_to_add.extend(self._chunk_generic(doc_id, filename, content, kind="csv", page=None))
        elif doc_type == "image":
            chunks_to_add.extend(self._chunk_generic(doc_id, filename, content, kind="image", page=None))
        else:
            chunks_to_add.extend(self._chunk_generic(doc_id, filename, content, kind="text", page=None))

        # 2) Optional vision summaries (charts/scans)
        if vision_page_summaries:
            for page_num, summary in vision_page_summaries.items():
                summary = (summary or "").strip()
                if not summary:
                    continue
                chunks_to_add.extend(
                    self._chunk_generic(
                        doc_id,
                        filename,
                        summary,
                        kind="vision",
                        page=page_num,
                        chunk_prefix=f"{doc_id}:vision:p{page_num}:",
                    )
                )
        else:
            # Reserve capability: caller can compute and re-index vision later.
            _ = include_vision_pages  # not used directly here

        # 3) Commit to index (replace existing doc chunks)
        with self._lock:
            # Remove old chunks for this doc (re-index)
            if doc_id in self._chunks_by_doc:
                self._remove_doc_locked(doc_id)

            start_idx = len(self._chunks)
            self._chunks_by_doc[doc_id] = []

            for i, ch in enumerate(chunks_to_add):
                idx = start_idx + i
                self._chunks.append(ch)
                self._chunks_by_doc[doc_id].append(idx)
                tf, dl = self._tf_for_text(ch.text)
                self._tf.append(tf)
                self._dl.append(dl)

            self._recompute_df_locked()
            return len(chunks_to_add)

    def retrieve(
        self,
        query: str,
        *,
        document_ids: Optional[List[str]] = None,
        top_k: int = 8,
    ) -> Tuple[str, List[str]]:
        """
        Retrieve a grounded context string + list of source citations.
        """
        query = (query or "").strip()
        if not query:
            return "No query provided.", []

        with self._lock:
            if not self._chunks:
                return "No documents have been indexed yet.", []

            candidate_indices = self._candidate_indices_locked(document_ids)
            if not candidate_indices:
                return "No documents have been indexed yet.", []

            q_terms = self._tokenize(query)
            scored = []
            for idx in candidate_indices:
                score = self._bm25_score(q_terms, idx)
                if score > 0:
                    scored.append((score, idx))

            scored.sort(key=lambda x: x[0], reverse=True)
            top = [idx for _, idx in scored[:top_k]] if scored else candidate_indices[: min(top_k, len(candidate_indices))]

            return self._build_context_locked(top)

    # -------------------------
    # Internal: chunking
    # -------------------------

    def _chunk_pdf_like_text(self, doc_id: str, filename: str, text: str) -> List[RagChunk]:
        """
        Split on `=== PAGE {n}` markers produced by DocumentProcessor.
        """
        if not text:
            return []

        # Capture patterns like "=== PAGE 1 TEXT ===" or "=== PAGE 1 STRUCTURED ==="
        page_header = re.compile(r"===\s*PAGE\s+(\d+)\s+.*?===", re.IGNORECASE)
        parts: List[Tuple[Optional[int], str]] = []

        matches = list(page_header.finditer(text))
        if not matches:
            parts.append((None, text))
        else:
            for i, m in enumerate(matches):
                page = int(m.group(1))
                start = m.end()
                end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
                chunk_text = text[start:end].strip()
                if chunk_text:
                    parts.append((page, chunk_text))

        chunks: List[RagChunk] = []
        for page, page_text in parts:
            chunks.extend(
                self._chunk_generic(
                    doc_id,
                    filename,
                    page_text,
                    kind="text",
                    page=page,
                    chunk_prefix=f"{doc_id}:p{page or 0}:",
                )
            )
        return chunks

    def _chunk_generic(
        self,
        doc_id: str,
        filename: str,
        text: str,
        *,
        kind: str,
        page: Optional[int],
        chunk_size: int = 900,
        overlap: int = 150,
        chunk_prefix: Optional[str] = None,
    ) -> List[RagChunk]:
        text = (text or "").strip()
        if not text:
            return []

        chunk_prefix = chunk_prefix or f"{doc_id}:{kind}:p{page or 0}:"

        chunks: List[RagChunk] = []
        start = 0
        n = len(text)
        c = 0
        while start < n:
            end = min(n, start + chunk_size)
            slice_ = text[start:end].strip()
            if slice_:
                chunks.append(
                    RagChunk(
                        chunk_id=f"{chunk_prefix}{c}",
                        doc_id=doc_id,
                        filename=filename,
                        page=page,
                        kind=kind,
                        text=slice_,
                    )
                )
                c += 1
            if end >= n:
                break
            start = max(0, end - overlap)

        return chunks

    # -------------------------
    # Internal: retrieval (BM25-ish)
    # -------------------------

    def _tokenize(self, s: str) -> List[str]:
        # Keep currency markers and digits, but normalize.
        s = s.lower()
        s = s.replace("₹", " rs ")
        tokens = re.findall(r"[a-z0-9]+", s)
        return [t for t in tokens if len(t) >= 2]

    def _tf_for_text(self, text: str) -> Tuple[Dict[str, int], int]:
        tf: Dict[str, int] = {}
        terms = self._tokenize(text)
        for t in terms:
            tf[t] = tf.get(t, 0) + 1
        return tf, len(terms)

    def _recompute_df_locked(self) -> None:
        df: Dict[str, int] = {}
        for tf in self._tf:
            for term in tf.keys():
                df[term] = df.get(term, 0) + 1
        self._df = df
        self._avgdl = (sum(self._dl) / len(self._dl)) if self._dl else 1.0

    def _bm25_score(self, q_terms: List[str], idx: int) -> float:
        """
        Basic BM25 scoring over chunks.
        """
        k1 = 1.2
        b = 0.75
        tf = self._tf[idx]
        dl = self._dl[idx] or 1
        N = len(self._tf) or 1

        score = 0.0
        for term in q_terms:
            f = tf.get(term, 0)
            if f <= 0:
                continue
            df = self._df.get(term, 0)
            # idf with +0.5 smoothing
            idf = math.log(1.0 + (N - df + 0.5) / (df + 0.5))
            denom = f + k1 * (1 - b + b * (dl / (self._avgdl or 1.0)))
            score += idf * (f * (k1 + 1) / (denom or 1.0))
        return score

    def _candidate_indices_locked(self, doc_ids: Optional[List[str]]) -> List[int]:
        if not doc_ids:
            # all chunks
            return list(range(len(self._chunks)))
        indices: List[int] = []
        for doc_id in doc_ids:
            indices.extend(self._chunks_by_doc.get(doc_id, []))
        return indices

    def _build_context_locked(self, indices: List[int]) -> Tuple[str, List[str]]:
        # preserve retrieval order as provided
        parts: List[str] = []
        sources: List[str] = []
        used_chars = 0

        for idx in indices:
            ch = self._chunks[idx]
            cite = f"{ch.filename}" + (f" (page {ch.page})" if ch.page else "")
            header = f"[SOURCE: {cite} | {ch.kind}]\n"
            body = ch.text.strip()
            block = header + body + "\n"

            if used_chars + len(block) > self.max_context_chars:
                break

            parts.append(block)
            used_chars += len(block)
            if cite not in sources:
                sources.append(cite)

        if not parts:
            return "No relevant content found in indexed documents.", []

        context = "=== RETRIEVED CONTEXT (use as the ONLY source of truth) ===\n\n" + "\n".join(parts)
        return context, sources

    def _remove_doc_locked(self, doc_id: str) -> None:
        # For simplicity (and small scale), rebuild index lists by filtering.
        keep_chunks: List[RagChunk] = []
        keep_tf: List[Dict[str, int]] = []
        keep_dl: List[int] = []

        for i, ch in enumerate(self._chunks):
            if ch.doc_id != doc_id:
                keep_chunks.append(ch)
                keep_tf.append(self._tf[i])
                keep_dl.append(self._dl[i])

        self._chunks = keep_chunks
        self._tf = keep_tf
        self._dl = keep_dl
        self._chunks_by_doc = {}
        for i, ch in enumerate(self._chunks):
            self._chunks_by_doc.setdefault(ch.doc_id, []).append(i)

    # -------------------------
    # Back-compat helpers (transaction-only)
    # -------------------------

    def retrieve_context(self, query: str, all_transactions: Optional[List[Dict]] = None) -> str:
        """
        Backward compatible method used by older code paths.
        Prefer `retrieve()` with document indexing.
        """
        if not all_transactions:
            return "No transactions available."
        # Simple formatting to avoid breaking callers
        lines = ["=== TRANSACTIONS (legacy) ==="]
        for t in all_transactions[:50]:
            lines.append(f"- {t.get('date','')}: {t.get('description','')} ₹{t.get('amount',0)} [{t.get('type','debit')}]")
        lines.append(f"(Showing {min(len(all_transactions), 50)} of {len(all_transactions)})")
        return "\n".join(lines)


# Module-level singleton (keeps index in-memory across requests)
rag_service = RAGService()

