"""
Persistence helper for canonical per-document CSV files.
"""

from __future__ import annotations

import os
import re
import csv
import json
from typing import Any, Dict, List


def _sanitize_filename(name: str) -> str:
    name = (name or "").strip()
    name = os.path.basename(name)
    name = re.sub(r"[^a-zA-Z0-9._-]+", "_", name)
    return name[:120] or "document"


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def write_canonical_csv(
    *,
    output_dir: str,
    doc_id: str,
    source_filename: str,
    rows: List[Dict[str, Any]],
) -> str:
    """
    Writes a unique canonical CSV for the given document and returns the absolute file path.
    Expected row keys: date, transaction_details, type, amount, category
    """
    ensure_dir(output_dir)

    safe_name = _sanitize_filename(source_filename)
    base = os.path.splitext(safe_name)[0]
    out_name = f"{doc_id}__{base}__canonical.csv"
    out_path = os.path.join(output_dir, out_name)

    headers = ["Date", "Transaction Details", "Paid to", "Type", "Amount", "Category", "Transaction ID"]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        for r in rows:
            w.writerow(
                [
                    r.get("date", ""),
                    r.get("transaction_details", ""),
                    r.get("paid_to", ""),
                    r.get("type", ""),
                    r.get("amount", ""),
                    r.get("category", ""),
                    r.get("transaction_id", ""),
                ]
            )

    return out_path


def build_data_dictionary() -> Dict[str, Any]:
    """
    Canonical column descriptions used for code generation and user understanding.
    """
    return {
        "version": 1,
        "notes": [
            "All amounts are in INR (₹) as numbers.",
            "Text fields `transaction_details` and `paid_to` are stored in lowercase for matching.",
            "Rows represent financial transactions extracted from uploaded documents.",
        ],
        "columns": [
            {
                "name": "date",
                "csv_header": "Date",
                "type": "string",
                "description": "Transaction date as shown in the statement (format varies by source).",
                "examples": ["Dec 13, 2025", "2025-12-01", "13/12/2025"],
            },
            {
                "name": "transaction_details",
                "csv_header": "Transaction Details",
                "type": "string",
                "description": "Description/narration for the transaction (lowercase). Often includes 'paid to <merchant>' text.",
                "examples": ["paid to zomato", "uber trip", "upi transfer to venugopal"],
            },
            {
                "name": "paid_to",
                "csv_header": "Paid to",
                "type": "string",
                "description": "Best-effort extracted payee/merchant/person name (lowercase). Use this for entity matching, but also check transaction_details.",
                "examples": ["zomato", "uber", "venugopal"],
            },
            {
                "name": "type",
                "csv_header": "Type",
                "type": "string",
                "description": "Transaction direction: 'Debit' for money out, 'Credit' for money in.",
                "examples": ["Debit", "Credit"],
            },
            {
                "name": "amount",
                "csv_header": "Amount",
                "type": "number",
                "description": "Numeric amount for the transaction in INR.",
                "examples": [450, 1200.5],
            },
            {
                "name": "category",
                "csv_header": "Category",
                "type": "string",
                "description": "One of the fixed spending categories assigned during analysis (8 fixed categories; out-of-set goes to 'miscellaneous').",
                "examples": ["grocery_food", "travel", "investments", "miscellaneous"],
            },
            {
                "name": "transaction_id",
                "csv_header": "Transaction ID",
                "type": "string",
                "description": "Stable transaction identifier (from statement if present, otherwise generated) used for deduplication.",
                "examples": ["utr_123456789", "a1b2c3d4e5f6a7b8"],
            },
        ],
    }


def write_data_dictionary_json(
    *,
    output_dir: str,
    doc_id: str,
    source_filename: str,
    data_dictionary: Dict[str, Any],
) -> str:
    """
    Writes a per-document data dictionary JSON file and returns the absolute file path.
    """
    ensure_dir(output_dir)

    safe_name = _sanitize_filename(source_filename)
    base = os.path.splitext(safe_name)[0]
    out_name = f"{doc_id}__{base}__data_dictionary.json"
    out_path = os.path.join(output_dir, out_name)

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data_dictionary, f, ensure_ascii=False, indent=2)

    return out_path


def read_data_dictionary_json(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


