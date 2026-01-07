"""
FastAPI backend for financial document Q&A using NVIDIA Nemotron 3 Nano
"""
from fastapi import FastAPI, UploadFile, File, HTTPException, Form, BackgroundTasks, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List
import os
import re
import json
import logging
import mimetypes
import threading
import time
from datetime import datetime, timedelta
from collections import defaultdict

from services.document_processor import DocumentProcessor
from services.categorizer import TransactionCategorizer
from config import settings
from services.normalize_service import normalize_transactions, rows_to_csv_preview
from services.csv_persistence import write_canonical_csv, build_data_dictionary, write_data_dictionary_json, read_data_dictionary_json
from services.table_tools import TableTools
from services.safe_code_executor import exec_generated_code
from services.codegen_service import generate_code_deterministic

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
# Silence noisy pdfminer warnings (harmless but distracting)
logging.getLogger("pdfminer.pdffont").setLevel(logging.ERROR)
if not settings.NGC_API_KEY:
    logger.warning("⚠️ NGC_API_KEY is not set. API mode (NVIDIA) will be unavailable; Local (Ollama) can still work.")

app = FastAPI(title="Financial Q&A API", version="1.0.0")

# CORS middleware for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
document_processor = DocumentProcessor()
categorizer = TransactionCategorizer()

# In-memory storage (replace with database in production)
documents_store = {}

# Where we persist per-document canonical CSVs (analysis runs from these)
CANONICAL_CSV_DIR = os.path.join(os.path.dirname(__file__), "output", "normalized")

# Ensure output directory exists at startup so it's visible even before first analysis run.
os.makedirs(CANONICAL_CSV_DIR, exist_ok=True)

# Rate limiting (simple in-memory implementation)
rate_limit_store = defaultdict(list)

# Security: Maximum concurrent requests per IP
MAX_CONCURRENT_REQUESTS = 5

# Memory management: Maximum documents in memory
MAX_DOCUMENTS_IN_MEMORY = 50
# Document cleanup: Remove documents older than this (hours)
DOCUMENT_MAX_AGE_HOURS = 24


def validate_file_upload(file: UploadFile) -> None:
    """Validate uploaded file for security"""
    # Check file size
    file_size = 0
    content = file.file.read()
    file_size = len(content)

    if file_size > settings.MAX_UPLOAD_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {settings.MAX_UPLOAD_SIZE // (1024*1024)}MB"
        )

    # Reset file pointer for subsequent reads
    file.file.seek(0)

    # Validate MIME type if available
    if hasattr(file, 'content_type') and file.content_type:
        if file.content_type not in settings.ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed types: {', '.join(settings.ALLOWED_MIME_TYPES)}"
            )

    # Basic content validation for known file types
    if file.filename.lower().endswith('.csv'):
        # Check if it's actually CSV-like content
        try:
            sample = content[:1024].decode('utf-8', errors='ignore')
            if not any(char in sample for char in [',', ';', '\t', '|']):
                raise HTTPException(
                    status_code=400,
                    detail="File doesn't appear to be a valid CSV format"
                )
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=400,
                detail="Invalid CSV file encoding"
            )


def rate_limit_check(client_ip: str, endpoint: str, max_requests: int = 10, window_seconds: int = 60) -> bool:
    """Simple rate limiting check"""
    now = datetime.now()
    window_start = now - timedelta(seconds=window_seconds)

    # Clean old entries
    rate_limit_store[client_ip] = [
        req_time for req_time in rate_limit_store[client_ip]
        if req_time > window_start
    ]

    # Check if under limit
    if len(rate_limit_store[client_ip]) >= max_requests:
        return False

    # Add current request
    rate_limit_store[client_ip].append(now)
    return True


def cleanup_old_documents():
    """Clean up old documents from memory to prevent memory leaks"""
    try:
        current_time = datetime.now()
        cutoff_time = current_time - timedelta(hours=DOCUMENT_MAX_AGE_HOURS)

        docs_to_remove = []
        for doc_id, doc in documents_store.items():
            uploaded_at = doc.get("uploaded_at")
            if uploaded_at:
                try:
                    upload_time = datetime.fromisoformat(uploaded_at)
                    if upload_time < cutoff_time:
                        docs_to_remove.append(doc_id)
                except (ValueError, TypeError):
                    # Invalid timestamp, remove it
                    docs_to_remove.append(doc_id)

        # Remove old documents
        for doc_id in docs_to_remove:
            del documents_store[doc_id]

        # If still too many documents, remove oldest ones
        if len(documents_store) > MAX_DOCUMENTS_IN_MEMORY:
            # Sort by upload time and keep only the newest ones
            sorted_docs = sorted(
                documents_store.items(),
                key=lambda x: x[1].get("uploaded_at", "1970-01-01T00:00:00"),
                reverse=True
            )
            docs_to_remove = [doc_id for doc_id, _ in sorted_docs[MAX_DOCUMENTS_IN_MEMORY:]]
            for doc_id in docs_to_remove:
                del documents_store[doc_id]

        if docs_to_remove:
            logger.info(f"Cleaned up {len(docs_to_remove)} old documents")

    except Exception as e:
        logger.warning(f"Document cleanup failed: {e}")


def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent path traversal and injection"""
    # Remove any path separators and dangerous characters
    filename = re.sub(r'[<>:"/\\|?*]', '', filename)
    # Limit length
    filename = filename[:255]
    # Ensure it has an extension
    if '.' not in filename:
        filename += '.unknown'
    return filename


def _find_canonical_csv_for_doc_id(doc_id: str) -> Optional[str]:
    """Find a canonical CSV on disk for a given doc_id prefix."""
    try:
        import glob
        pattern = os.path.join(CANONICAL_CSV_DIR, f"{doc_id}__*__canonical.csv")
        matches = sorted(glob.glob(pattern))
        return matches[0] if matches else None
    except Exception:
        return None


def _find_data_dictionary_for_doc_id(doc_id: str) -> Optional[str]:
    """Find a data dictionary JSON on disk for a given doc_id prefix."""
    try:
        import glob
        pattern = os.path.join(CANONICAL_CSV_DIR, f"{doc_id}__*__data_dictionary.json")
        matches = sorted(glob.glob(pattern))
        return matches[0] if matches else None
    except Exception:
        return None


def resolve_doc(doc_id: str) -> Optional[dict]:
    """
    Resolve a doc either from in-memory store or by rehydrating from the canonical CSV on disk.
    This prevents 'No documents found' after backend restarts.
    """
    if doc_id in documents_store:
        return documents_store[doc_id]

    csv_path = _find_canonical_csv_for_doc_id(doc_id)
    if not csv_path:
        return None
    dd_path = _find_data_dictionary_for_doc_id(doc_id)

    # Derive a friendly filename from the persisted CSV name
    base = os.path.basename(csv_path)
    # docid__orig__canonical.csv
    parts = base.split("__")
    orig = parts[1] if len(parts) >= 3 else "document"
    filename = f"{orig}.csv" if not orig.lower().endswith(".csv") else orig

    doc = {
        "id": doc_id,
        "filename": filename,
        "type": "csv",
        "content": "",
        "raw_bytes": b"",
        "metadata": {},
        "uploaded_at": datetime.now().isoformat(),
        "normalized_csv_path": csv_path,
        "data_dictionary_path": dd_path,
    }
    documents_store[doc_id] = doc
    return doc


_llm_service_instance = None


def get_llm_service():
    global _llm_service_instance
    if _llm_service_instance is None:
        from services.llm_service import NemotronService
        _llm_service_instance = NemotronService()
    return _llm_service_instance


def ensure_doc_indexed(doc_id: str) -> None:
    """Legacy no-op (RAG removed in favor of structured table computation)."""
    return


def build_dataframe_for_docs(doc_ids: List[str]):
    import pandas as pd

    frames = []
    for doc_id in doc_ids:
        doc = documents_store.get(doc_id)
        if not doc:
            continue
        csv_path = doc.get("normalized_csv_path")
        if csv_path and os.path.exists(csv_path):
            d = pd.read_csv(csv_path)
            # normalize column names from persisted CSV
            d = d.rename(
                columns={
                    "Date": "date",
                    "Transaction Details": "transaction_details",
                    "Paid to": "paid_to",
                    "Type": "type",
                    "Amount": "amount",
                    "Category": "category",
                    "Transaction ID": "transaction_id",
                }
            )
            # Back-compat: older CSVs may not have Paid to
            if "paid_to" not in d.columns:
                d["paid_to"] = d.get("transaction_details", "")
            if "transaction_id" not in d.columns:
                d["transaction_id"] = ""
            frames.append(d[["date", "transaction_details", "paid_to", "type", "amount", "category", "transaction_id"]])

    if not frames:
        return pd.DataFrame(columns=["date", "transaction_details", "paid_to", "type", "amount", "category", "transaction_id"])

    df = pd.concat(frames, ignore_index=True)
    # ensure canonical column order
    for col in ["date", "transaction_details", "paid_to", "type", "amount", "category", "transaction_id"]:
        if col not in df.columns:
            df[col] = ""
    df = df[["date", "transaction_details", "paid_to", "type", "amount", "category", "transaction_id"]]
    # normalize types
    df["type"] = df["type"].astype(str)
    df["transaction_details"] = df["transaction_details"].astype(str)
    df["paid_to"] = df["paid_to"].astype(str)
    df["category"] = df["category"].astype(str)
    df["transaction_id"] = df["transaction_id"].astype(str)
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce").fillna(0.0)
    # Enforce lowercase for these text columns (per requirement), even for older CSVs.
    df["transaction_details"] = df["transaction_details"].str.lower()
    df["paid_to"] = df["paid_to"].str.lower()
    return df


def _df_schema_string(data_dictionary: Optional[dict] = None) -> str:
    """
    Build a schema string from the data dictionary (preferred) for Nemotron codegen prompts.
    """
    dd = data_dictionary or {}
    cols = dd.get("columns") if isinstance(dd, dict) else None
    if isinstance(cols, list) and cols:
        lines = ["Columns:"]
        for c in cols:
            try:
                lines.append(f"- {c.get('name')}: {c.get('type')} — {c.get('description')}")
            except Exception:
                continue
        return "\n".join(lines)
    return "Columns: date, transaction_details, paid_to, type, amount, category, transaction_id"


def _get_data_dictionary_for_docs(docs: List[dict]) -> dict:
    """
    Prefer a persisted per-doc dictionary if available; otherwise return the canonical default.
    """
    for d in docs:
        p = d.get("data_dictionary_path")
        if p and os.path.exists(p):
            dd = read_data_dictionary_json(p)
            if isinstance(dd, dict) and dd.get("columns"):
                return dd
    return build_data_dictionary()


def generate_code_dynamic(
    *,
    query: str,
    df,
    mode: str,
    data_dictionary: Optional[dict] = None,
    enable_thinking: bool = False,
    reasoning_budget: Optional[int] = None,
) -> str:
    """
    Prefer Nemotron for codegen in API mode (as requested), but keep deterministic fallback.
    """
    mode = (mode or "api").lower()

    # Build a small preview for the codegen prompt.
    try:
        df_head_csv = df.head(30).to_csv(index=False)
    except Exception:
        df_head_csv = ""

    if mode == "api" and settings.NGC_API_KEY and getattr(settings, "NEMOTRON_CODEGEN_ENABLED", True):
        try:
            llm = get_llm_service()
            code = llm.generate_code(
                question=query,
                df_schema=_df_schema_string(data_dictionary),
                df_head_csv=df_head_csv,
                data_dictionary_json=json.dumps(data_dictionary or {}, ensure_ascii=False),
                enable_thinking=bool(enable_thinking),
                reasoning_budget=reasoning_budget,
            )
            if code and code.strip():
                logger.info(f"🧾 Codegen (/api/*) source=nemotron query='{query[:120]}'")
                logger.info(f"🧾 Codegen (/api/*) code:\n{code}")
                return code
        except Exception as e:
            logger.warning(f"⚠️ Nemotron codegen failed, falling back to deterministic: {e}")

    # Fallback: deterministic templates (still executed in sandbox)
    code = generate_code_deterministic(query)
    logger.info(f"🧾 Codegen (/api/*) source=deterministic query='{query[:120]}'")
    logger.info(f"🧾 Codegen (/api/*) code:\n{code}")
    return code


class QueryRequest(BaseModel):
    query: str
    document_ids: Optional[List[str]] = None
    enable_thinking: bool = True
    reasoning_budget: Optional[int] = None
    mode: Optional[str] = "api"  # "api" or "local"


class AnalyzeRequest(BaseModel):
    document_ids: Optional[List[str]] = None
    mode: Optional[str] = "api"  # "api" or "local"


class QueryResponse(BaseModel):
    answer: str
    reasoning: Optional[str] = None
    sources: List[str]
    timestamp: str


@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "Financial Q&A API",
        "model": "NVIDIA Nemotron 3 Nano"
    }


@app.post("/api/upload")
async def upload_document(request: Request, background_tasks: BackgroundTasks, file: UploadFile = File(...)):
    """
    Upload financial documents - supports PDF, CSV, and images (JPG, PNG)
    """
    try:
        # Rate limiting
        client_ip = request.client.host if request.client else "unknown"
        if not rate_limit_check(client_ip, "upload", max_requests=5, window_seconds=300):  # 5 uploads per 5 minutes
            raise HTTPException(
                status_code=429,
                detail="Too many uploads. Please wait before uploading more files."
            )
        # Security: Validate file before processing
        validate_file_upload(file)

        # Sanitize filename
        sanitized_filename = sanitize_filename(file.filename)
        filename = sanitized_filename.lower()

        # Determine file type
        if filename.endswith('.pdf'):
            file_type = "pdf"
        elif filename.endswith('.csv'):
            file_type = "csv"
        elif filename.endswith(('.jpg', '.jpeg', '.png')):
            file_type = "image"
        else:
            raise HTTPException(
                status_code=400,
                detail="Supported formats: PDF, CSV, JPG, PNG"
            )

        # Read file content (already validated in validate_file_upload)
        content = await file.read()
        
        # Process document based on type
        if file_type == "pdf":
            extracted_data = document_processor.process_pdf(content, file.filename)
        elif file_type == "csv":
            extracted_data = document_processor.process_csv(content)
        else:  # image
            extracted_data = {"text": "[Image uploaded - will be processed during analysis]", "pages": 1}
        
        # Generate document ID
        doc_id = f"doc_{datetime.now().timestamp()}"
        
        # Store document with raw bytes for accurate extraction
        documents_store[doc_id] = {
            "id": doc_id,
            "filename": file.filename,
            "type": file_type,
            "content": extracted_data.get("text", ""),
            "raw_bytes": content,
            "metadata": extracted_data.get("metadata", {}),
            "uploaded_at": datetime.now().isoformat()
        }

        # Index in background for document-grounded Q&A
        documents_store[doc_id]["rag_indexed"] = False
        documents_store[doc_id]["rag_chunks"] = 0
        background_tasks.add_task(ensure_doc_indexed, doc_id)
        
        print(f"📁 Uploaded: {file.filename} ({file_type}) → {doc_id}")
        
        return {
            "document_id": doc_id,
            "filename": file.filename,
            "type": file_type,
            "status": "uploaded",
            "pages": extracted_data.get("pages", 1)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="File processing failed. Please check your file format and try again.")


@app.post("/api/query", response_model=QueryResponse)
async def query_documents(req: Request, request: QueryRequest):
    """
    Ask questions about uploaded financial documents
    Uses RAG for intelligent context retrieval and supports Local/API modes
    """
    try:
        # Rate limiting
        client_ip = req.client.host if req.client else "unknown"
        if not rate_limit_check(client_ip, "query", max_requests=20, window_seconds=60):  # 20 queries per minute
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please wait before making more queries."
            )

        # Input validation
        if not request.query or len(request.query.strip()) == 0:
            raise HTTPException(
                status_code=400,
                detail="Query cannot be empty"
            )
        if len(request.query) > 1000:  # Reasonable limit
            raise HTTPException(
                status_code=400,
                detail="Query too long. Maximum 1000 characters allowed."
            )
        # Get relevant documents
        if request.document_ids:
            docs = [resolve_doc(doc_id) for doc_id in request.document_ids]
            docs = [d for d in docs if d]
        else:
            docs = list(documents_store.values())
        
        if not docs:
            raise HTTPException(
                status_code=404,
                detail="No documents found. Please upload documents first."
            )
        
        df = build_dataframe_for_docs([d["id"] for d in docs])
        if df.empty:
            # Strict policy: if we can't compute from table, we don't know.
            return QueryResponse(
                answer="I don't know.",
                reasoning=None,
                sources=[doc["filename"] for doc in docs],
                timestamp=datetime.now().isoformat(),
            )

        tools = TableTools()

        dd = _get_data_dictionary_for_docs(docs)
        code = generate_code_dynamic(
            query=request.query,
            df=df,
            mode=request.mode or "api",
            data_dictionary=dd,
            enable_thinking=bool(request.enable_thinking),
            reasoning_budget=request.reasoning_budget,
        )
        result = exec_generated_code(code, df=df, tools=tools)
        if result.error:
            logger.warning(f"⚠️ Code execution failed, falling back to deterministic: {result.error}")
            code2 = generate_code_deterministic(request.query)
            logger.info(f"🧾 Codegen (/api/query) source=deterministic-fallback code:\n{code2}")
            result = exec_generated_code(code2, df=df, tools=tools)

        return QueryResponse(
            answer=result.final_answer,
            reasoning=None,
            sources=[doc["filename"] for doc in docs],
            timestamp=datetime.now().isoformat(),
        )
        
    except KeyError as e:
        raise HTTPException(status_code=404, detail="Document not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Query error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Query processing failed. Please try again.")


@app.post("/api/query/stream")
async def query_documents_stream(request: QueryRequest):
    """
    Streaming variant of /api/query.
    Frontend chat uses /api/chat already; this endpoint exists to satisfy
    "streaming by all means" for programmatic clients too.
    """
    # Reuse the existing chat streaming implementation for a single-shot query
    return await chat_stream(request)


@app.post("/api/chat")
async def chat_stream(request: QueryRequest):
    """
    Stream response for chat
    """
    try:
        # Get relevant documents
        if request.document_ids:
            docs = [resolve_doc(doc_id) for doc_id in request.document_ids]
            docs = [d for d in docs if d]
        else:
            docs = list(documents_store.values())
        
        if not docs:
            raise HTTPException(status_code=404, detail="No documents found")
        
        print(f"🧮 Table Chat: '{request.query[:50]}...' (Mode: {request.mode})")

        doc_ids = [d["id"] for d in docs]
        df = build_dataframe_for_docs(doc_ids)
        tools = TableTools()
        dd = _get_data_dictionary_for_docs(docs)

        async def event_generator():
            if df.empty:
                yield "I don't know."
                return

            # Small progress marker (still grounded: no claims)
            yield ""

            code = generate_code_dynamic(
                query=request.query,
                df=df,
                mode=request.mode or "api",
                data_dictionary=dd,
                enable_thinking=bool(request.enable_thinking),
                reasoning_budget=request.reasoning_budget,
            )
            exec_res = exec_generated_code(code, df=df, tools=tools)
            if exec_res.error:
                logger.warning(f"⚠️ Code execution failed, falling back to deterministic: {exec_res.error}")
                code2 = generate_code_deterministic(request.query)
                logger.info(f"🧾 Codegen (/api/chat) source=deterministic-fallback code:\n{code2}")
                exec_res = exec_generated_code(code2, df=df, tools=tools)
            text = exec_res.final_answer

            # Stream in small chunks so the UI updates smoothly
            chunk_size = 180
            for i in range(0, len(text), chunk_size):
                yield text[i : i + chunk_size]

        return StreamingResponse(event_generator(), media_type="text/plain")

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/ollama/status")
async def check_ollama_status():
    """Check if Ollama is running and available"""
    try:
        from services.ollama_service import OllamaService
        
        ollama = OllamaService()
        available = ollama.is_available()
        models = ollama.list_models() if available else []
        
        return {
            "available": available,
            "models": models,
            "base_url": ollama.base_url
        }
    except Exception as e:
        return {
            "available": False,
            "error": str(e)
        }


@app.get("/api/documents")
async def list_documents():
    """
    List all uploaded documents
    """
    # Include in-memory docs + any persisted canonical CSVs on disk (survive restarts)
    docs = []
    seen_ids = set()

    for doc in documents_store.values():
        docs.append(
            {
                "id": doc["id"],
                "filename": doc["filename"],
                "type": doc.get("type", "unknown"),
                "uploaded_at": doc.get("uploaded_at"),
                "normalized_csv_path": doc.get("normalized_csv_path"),
                "data_dictionary_path": doc.get("data_dictionary_path"),
            }
        )
        seen_ids.add(doc["id"])

    try:
        import glob
        import os as _os

        for path in sorted(glob.glob(_os.path.join(CANONICAL_CSV_DIR, "*__*__canonical.csv"))):
            base = _os.path.basename(path)
            parts = base.split("__")
            if len(parts) < 3:
                continue
            doc_id = parts[0]
            if doc_id in seen_ids:
                continue
            orig = parts[1]
            filename = f"{orig}.csv" if not orig.lower().endswith(".csv") else orig
            docs.append(
                {
                    "id": doc_id,
                    "filename": filename,
                    "type": "csv",
                    "uploaded_at": None,
                    "normalized_csv_path": path,
                    "data_dictionary_path": _find_data_dictionary_for_doc_id(doc_id),
                }
            )
            seen_ids.add(doc_id)
    except Exception:
        pass

    return {
        "documents": docs
    }


@app.delete("/api/documents/{document_id}")
async def delete_document(document_id: str):
    """
    Delete a specific document
    """
    if document_id not in documents_store:
        raise HTTPException(status_code=404, detail="Document not found")
    
    deleted_doc = documents_store.pop(document_id)
    return {
        "status": "deleted",
        "document_id": document_id,
        "filename": deleted_doc["filename"]
    }


def extract_transactions_fallback(text: str) -> list:
    """
    Specialized parser for PhonePe/UPI/Bank statement formats
    Handles "Paid to X" and tabular transaction formats
    """
    transactions = []
    lines = text.split('\n')
    
    # Date patterns
    date_patterns = [
        r'((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4})',  # Dec 13, 2025
        r'(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*,?\s+\d{4})',  # 13 Dec, 2025
        r'(\d{1,2}[-/]\d{1,2}[-/]\d{2,4})',  # DD/MM/YYYY
    ]
    
    # Amount pattern with ₹ symbol
    amount_pattern = r'₹?\s*(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?)'
    
    current_date = ""
    
    print("🔍 Parsing PhonePe/UPI statement format...")
    
    for i, line in enumerate(lines):
        line = line.strip()
        if len(line) < 3:
            continue
        
        # Skip metadata lines
        skip_keywords = ['transaction id', 'utr no', 'paid by', 'page ', 'this is a system', 
                        'disclaimer', 'generated statement', 'transaction statement for']
        if any(kw in line.lower() for kw in skip_keywords):
            continue
        
        # Check for date line (PhonePe format: "Dec 13, 2025")
        for dp in date_patterns:
            date_match = re.search(dp, line, re.IGNORECASE)
            if date_match:
                current_date = date_match.group(1)
                break
        
        # Look for "Paid to X" pattern (PhonePe format)
        paid_to_match = re.search(r'Paid to\s+(.+?)(?:\s*\||\s*$)', line, re.IGNORECASE)
        
        # Look for amount with ₹
        amount_match = re.search(amount_pattern, line)
        
        # Check transaction type
        is_debit = 'debit' in line.lower()
        is_credit = 'credit' in line.lower()
        
        if paid_to_match and amount_match:
            merchant = paid_to_match.group(1).strip()
            try:
                amount = float(amount_match.group(1).replace(',', ''))
                if amount > 0 and len(merchant) > 1:
                    transactions.append({
                        "description": merchant[:100],
                        "amount": amount,
                        "date": current_date,
                        "type": "credit" if is_credit else "debit"
                    })
            except:
                pass
        
        # Also check for bill payment format
        elif 'bill paid' in line.lower() and amount_match:
            try:
                amount = float(amount_match.group(1).replace(',', ''))
                desc = re.sub(r'₹?\s*\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?', '', line)
                desc = desc.strip()[:100]
                if amount > 0 and len(desc) > 3:
                    transactions.append({
                        "description": desc,
                        "amount": amount,
                        "date": current_date,
                        "type": "debit"
                    })
            except:
                pass
        
        # Handle pipe-separated table format
        elif '|' in line:
            parts = [p.strip() for p in line.split('|') if p.strip()]
            if len(parts) >= 2:
                # Find amount in parts
                for part in parts:
                    amt_match = re.search(amount_pattern, part)
                    if amt_match:
                        try:
                            amount = float(amt_match.group(1).replace(',', ''))
                            # Get description from other parts
                            desc_parts = [p for p in parts if not re.search(r'^\s*₹?\s*[\d,.]+\s*$', p)]
                            desc_parts = [p for p in desc_parts if p.lower() not in ['debit', 'credit', 'type', 'amount']]
                            desc = ' '.join(desc_parts)[:100]
                            
                            # Check for date in parts
                            for p in parts:
                                for dp in date_patterns:
                                    dm = re.search(dp, p, re.IGNORECASE)
                                    if dm:
                                        current_date = dm.group(1)
                            
                            if amount > 0 and len(desc) > 2:
                                # Check if this is a duplicate
                                is_dup = any(
                                    t["description"].lower() == desc.lower() and abs(t["amount"] - amount) < 0.01
                                    for t in transactions
                                )
                                if not is_dup:
                                    txn_type = "credit" if any('credit' in p.lower() for p in parts) else "debit"
                                    transactions.append({
                                        "description": desc,
                                        "amount": amount,
                                        "date": current_date,
                                        "type": txn_type
                                    })
                            break
                        except:
                            pass
    
    # Deduplicate
    seen = set()
    unique = []
    for t in transactions:
        key = (t["description"].lower()[:50], round(t["amount"], 2))
        if key not in seen:
            seen.add(key)
            unique.append(t)
    
    print(f"✅ Fallback parser extracted {len(unique)} transactions")
    return unique


@app.post("/api/analyze")
async def analyze_transactions(req: Request, request: AnalyzeRequest):
    """
    Analyze financial transactions and categorize spending
    Uses NVIDIA Vision model for accurate table extraction, falls back to LLM
    """
    logger = logging.getLogger(__name__)
    logging.basicConfig(level=logging.INFO)

    try:
        # Rate limiting
        client_ip = req.client.host if req.client else "unknown"
        if not rate_limit_check(client_ip, "analyze", max_requests=10, window_seconds=300):  # 10 analyses per 5 minutes
            raise HTTPException(
                status_code=429,
                detail="Too many analysis requests. Please wait before analyzing more documents."
            )
        logger.info("📊 Starting document analysis...")
        
        # Get relevant documents
        if request.document_ids:
            logger.info(f"📄 Processing {len(request.document_ids)} document(s): {request.document_ids}")
            docs = [resolve_doc(doc_id) for doc_id in request.document_ids]
            docs = [d for d in docs if d]
        else:
            logger.info("📄 No specific documents requested, using all uploaded documents")
            docs = list(documents_store.values())
        
        if not docs:
            logger.warning("❌ No documents found in store")
            raise HTTPException(
                status_code=404,
                detail="No documents found. Please upload documents first."
            )
        
        logger.info(f"✅ Found {len(docs)} document(s) to analyze")
        
        # Parse each document (so we can build a canonical table with provenance)
        from services.statement_parser import StatementParser
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        parser = StatementParser()
        per_doc_txns = {}
        all_transactions = []
        
        def parse_one(d):
            t = (d.get("type") or "").lower()
            b = d.get("raw_bytes") or b""
            fn = d.get("filename", "unknown")
            if t == "pdf":
                # VL-only extraction (parallel pages)
                if not settings.NGC_API_KEY:
                    raise RuntimeError("NGC_API_KEY is required for PDF extraction (VL-only mode).")
                from services.vision_extractor import VisionExtractor
                tx = VisionExtractor().extract_all_transactions(b)
            elif t == "csv":
                tx = parser.parse_csv(b, fn)
            elif t == "image":
                # VL-only extraction for images
                if not settings.NGC_API_KEY:
                    raise RuntimeError("NGC_API_KEY is required for image extraction (VL-only mode).")
                from services.vision_extractor import VisionExtractor
                tx = VisionExtractor().extract_transactions_from_image_bytes(b, fn)
            else:
                tx = []
            return d["id"], fn, tx
        
        logger.info(f"📊 Parsing {len(docs)} document(s) in parallel...")
        with ThreadPoolExecutor(max_workers=5) as ex:
            futures = [ex.submit(parse_one, d) for d in docs]
            for fut in as_completed(futures):
                doc_id, fn, tx = fut.result()
                per_doc_txns[doc_id] = tx
                all_transactions.extend(tx)
                logger.info(f"   ✅ {fn}: {len(tx)} transactions")
        
        # Global deduplication (best-effort)
        seen = set()
        transactions = []
        for t in all_transactions:
            try:
                key = (
                    str(t.get("description", "")).lower()[:60],
                    round(float(t.get("amount", 0) or 0), 2),
                    str(t.get("date", ""))[:16],
                    str(t.get("type", ""))[:8],
                )
            except Exception:
                continue
            if key in seen:
                continue
            seen.add(key)
            transactions.append(t)
        
        logger.info(f"✅ Extracted {len(transactions)} unique transactions (deduplicated)")
        
        # VL-only mode: no LLM/parse fallback
        raw_data_preview = "Extracted using NVIDIA VL"

        # No LLM fallback => keep per_doc_txns as extracted per file
        
        # Store per-document transactions and build canonical normalized rows
        all_rows = []
        for doc in docs:
            doc_tx = per_doc_txns.get(doc["id"], [])
            doc["transactions"] = doc_tx

            norm_rows = normalize_transactions(
                transactions=doc_tx,
                source_doc_id=doc["id"],
                source_filename=doc["filename"],
                categorize_fn=categorizer.categorize,
            )
            doc_rows = [
                {
                    "date": r.date,
                    "transaction_details": r.transaction_details,
                    "paid_to": r.paid_to,
                    "type": r.txn_type,
                    "amount": r.amount,
                    "category": r.category,
                    "transaction_id": r.transaction_id,
                    "source_doc_id": r.source_doc_id,
                    "source_filename": r.source_filename,
                }
                for r in norm_rows
            ]
            # Dedup within the document using transaction_id
            dedup = {}
            for row in doc_rows:
                dedup[row["transaction_id"]] = row
            doc_rows = list(dedup.values())
            doc["normalized_rows"] = doc_rows
            all_rows.extend(doc_rows)

            # Persist per-document canonical CSV (unique per uploaded file)
            try:
                csv_path = write_canonical_csv(
                    output_dir=CANONICAL_CSV_DIR,
                    doc_id=doc["id"],
                    source_filename=doc["filename"],
                    rows=doc_rows,
                )
                doc["normalized_csv_path"] = csv_path
                doc["normalized_csv_error"] = None
                if not os.path.exists(csv_path):
                    raise RuntimeError("CSV write reported success but file does not exist.")
                logger.info(f"🧾 Wrote canonical CSV: {csv_path}")
            except Exception as e:
                logger.warning(f"⚠️ Failed to write canonical CSV for {doc.get('filename')}: {e}")
                doc["normalized_csv_path"] = None
                doc["normalized_csv_error"] = str(e)

            # Persist per-document data dictionary (column descriptions)
            try:
                dd = build_data_dictionary()
                dd_path = write_data_dictionary_json(
                    output_dir=CANONICAL_CSV_DIR,
                    doc_id=doc["id"],
                    source_filename=doc["filename"],
                    data_dictionary=dd,
                )
                doc["data_dictionary_path"] = dd_path
                doc["data_dictionary_error"] = None
                logger.info(f"📘 Wrote data dictionary: {dd_path}")
            except Exception as e:
                logger.warning(f"⚠️ Failed to write data dictionary for {doc.get('filename')}: {e}")
                doc["data_dictionary_path"] = None
                doc["data_dictionary_error"] = str(e)

        logger.info(f"💾 Stored canonical table rows: {len(all_rows)} total")
        
        # Categorize transactions
        logger.info("🏷️ Categorizing transactions...")
        analysis = categorizer.analyze_transactions(transactions)
        
        logger.info(f"📋 Categorizer returned: {list(analysis.keys())}")
        
        # Format response for frontend - categorizer returns 'categories' as a list
        categories = {}
        categories_list = analysis.get("categories", [])
        
        for cat_data in categories_list:
            cat_name = cat_data.get("name", "Unknown")
            categories[cat_name] = {
                "total": cat_data.get("total", 0),
                "count": cat_data.get("transaction_count", 0),
                "percentage": cat_data.get("percentage", 0),
                "transactions": cat_data.get("transactions", [])[:5]
            }
        
        insights = analysis.get("insights", [])
        summary = analysis.get("summary", {})
        
        logger.info(f"✅ Analysis complete: {len(categories)} categories, {len(insights)} insights")
        logger.info(f"📊 Summary: {summary}")
        
        canonical_csv_preview = rows_to_csv_preview(all_rows, max_rows=200)
        csv_files = [doc.get("normalized_csv_path") for doc in docs if doc.get("normalized_csv_path")]
        csv_errors = {doc["id"]: doc.get("normalized_csv_error") for doc in docs if doc.get("normalized_csv_error")}
        data_dictionary_files = [doc.get("data_dictionary_path") for doc in docs if doc.get("data_dictionary_path")]
        data_dictionary_errors = {doc["id"]: doc.get("data_dictionary_error") for doc in docs if doc.get("data_dictionary_error")}

        return {
            "status": "success",
            "categories": categories,
            "insights": insights,
            "raw_data": canonical_csv_preview,
            "csv_files": csv_files,
            "csv_errors": csv_errors,
            "data_dictionary_files": data_dictionary_files,
            "data_dictionary_errors": data_dictionary_errors,
            "data_dictionary": build_data_dictionary(),
            "sources": [doc["filename"] for doc in docs],
            "transaction_count": len(transactions),
            "timestamp": datetime.now().isoformat()
        }
        
    except KeyError as e:
        raise HTTPException(status_code=404, detail="Document not found")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Analysis error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Analysis failed. Please check your documents and try again.")


def start_cleanup_thread():
    """Start background thread for periodic cleanup"""
    def cleanup_worker():
        while True:
            try:
                cleanup_old_documents()
            except Exception as e:
                logger.error(f"Cleanup thread error: {e}")
            time.sleep(3600)  # Run cleanup every hour

    cleanup_thread = threading.Thread(target=cleanup_worker, daemon=True)
    cleanup_thread.start()
    logger.info("Started document cleanup thread")


if __name__ == "__main__":
    import uvicorn

    # Start cleanup thread
    start_cleanup_thread()

    print("=" * 60)
    print("🚀 Starting Financial Q&A Backend")
    print("=" * 60)
    print(f"📍 Server: http://{settings.API_HOST}:{settings.API_PORT}")
    print(f"📚 API Docs: http://{settings.API_HOST}:{settings.API_PORT}/docs")
    print(f"🤖 Model: {settings.NEMOTRON_MODEL}")
    print("=" * 60)
    uvicorn.run(app, host=settings.API_HOST, port=settings.API_PORT)

