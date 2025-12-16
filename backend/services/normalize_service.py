"""
Normalization helpers: convert extracted transactions into a canonical table schema.

Canonical columns (user-facing):
- Date
- Transaction Details
- Type (Debit/Credit)
- Amount
- Category

Internal fields (for provenance):
- source_doc_id
- source_filename
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional
import hashlib


@dataclass(frozen=True)
class NormalizedRow:
    date: str
    transaction_details: str
    paid_to: str
    transaction_id: str
    txn_type: str  # "Debit" | "Credit"
    amount: float
    category: str
    source_doc_id: str
    source_filename: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "date": self.date,
            "transaction_details": self.transaction_details,
            "paid_to": self.paid_to,
            "transaction_id": self.transaction_id,
            "type": self.txn_type,
            "amount": self.amount,
            "category": self.category,
            "source_doc_id": self.source_doc_id,
            "source_filename": self.source_filename,
        }


def _extract_paid_to(desc: str) -> str:
    """
    Best-effort extraction of payee/merchant/person.
    If the text contains 'Paid to X', extract X; otherwise use the description itself.
    """
    import re

    d = (desc or "").strip().lower()
    if not d:
        return ""
    m = re.search(r"paid to\s+(.+?)(?:\s+(?:debit|credit)\b|\s*₹|\s*\||$)", d, re.IGNORECASE)
    if m:
        return m.group(1).strip().lower()[:120]
    return d.lower()[:120]


def _extract_transaction_id(txn: Dict[str, Any]) -> str:
    """
    Best-effort extraction from common fields found in statements.
    """
    for k in ("transaction_id", "txn_id", "txnid", "utr", "utr_no", "reference", "reference_id", "id"):
        v = txn.get(k)
        if v:
            s = str(v).strip()
            if s and len(s) >= 6:
                return s[:64]
    return ""


def _generate_transaction_id(
    *,
    date: str,
    paid_to: str,
    txn_type: str,
    amount: float,
) -> str:
    """
    Deterministic ID so duplicates collapse consistently.
    """
    base = f"{date}|{paid_to.lower()}|{txn_type.lower()}|{round(amount,2)}"
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:16]


def _norm_type(t: str) -> str:
    t = (t or "").strip().lower()
    if t in ("credit", "cr", "c"):
        return "Credit"
    return "Debit"


def normalize_transactions(
    *,
    transactions: Iterable[Dict[str, Any]],
    source_doc_id: str,
    source_filename: str,
    categorize_fn,
) -> List[NormalizedRow]:
    rows: List[NormalizedRow] = []

    for txn in transactions:
        desc = (
            txn.get("description")
            or txn.get("transaction_details")
            or txn.get("narration")
            or ""
        )
        desc = str(desc).strip().lower()

        date = str(txn.get("date", "") or "").strip()

        amt = txn.get("amount", None)
        if amt is None:
            amt = txn.get("debit", None)
        if amt is None:
            amt = txn.get("credit", None)

        try:
            amount = float(str(amt).replace(",", "").replace("₹", "").strip())
        except Exception:
            continue

        if amount <= 0:
            continue

        txn_type = _norm_type(str(txn.get("type", "debit")))
        category_id = categorize_fn(desc) if desc else "miscellaneous"
        paid_to = _extract_paid_to(desc)
        tid = _extract_transaction_id(txn)
        if not tid:
            tid = _generate_transaction_id(date=date, paid_to=paid_to, txn_type=txn_type, amount=round(amount, 2))

        rows.append(
            NormalizedRow(
                date=date,
                transaction_details=desc[:180],
                paid_to=paid_to,
                transaction_id=tid,
                txn_type=txn_type,
                amount=round(amount, 2),
                category=category_id,
                source_doc_id=source_doc_id,
                source_filename=source_filename,
            )
        )

    return rows


def rows_to_csv_preview(rows: List[Dict[str, Any]], max_rows: int = 200) -> str:
    import csv
    import io

    headers = ["Date", "Transaction Details", "Paid to", "Type", "Amount", "Category", "Transaction ID"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(headers)
    for r in rows[:max_rows]:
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
    if len(rows) > max_rows:
        w.writerow(["...", f"(showing first {max_rows} of {len(rows)} rows)", "", "", ""])
    return buf.getvalue()


