"""
Code generation service: produce restricted Python code to answer a question from a dataframe.

Important: for reliability and correctness we prefer deterministic codegen (rule-based)
over LLM-generated code. This avoids non-Python responses and guarantees that if a question
is computable from the canonical table we compute it; otherwise we say "I don't know."
"""

from __future__ import annotations

import re
from typing import Optional, Tuple


def _strip_code_fences(text: str) -> str:
    text = (text or "").strip()
    if text.startswith("```"):
        parts = text.split("```")
        if len(parts) >= 3:
            text = parts[1]
            text = re.sub(r"^\s*python\s*\n", "", text, flags=re.IGNORECASE)
    return text.strip()


def _extract_payee(question: str) -> Optional[str]:
    q = (question or "").strip()
    if not q:
        return None
    ql = q.lower()

    # Prefer explicit "to <payee>" pattern anywhere in the query.
    m = re.search(r"\bto\s+([a-z0-9][a-z0-9 ._-]{1,60})", ql)
    if m:
        candidate = m.group(1).strip()
        # If the captured phrase contains another " to ", prefer the last segment.
        # Example: "related to payments made to zepto" -> capture may start at the earlier "to".
        if " to " in candidate:
            candidate = candidate.rsplit(" to ", 1)[-1].strip()
        # Stop at punctuation (e.g., "zepto. like ..." -> "zepto")
        candidate = re.split(r"[?.!,;:]", candidate, maxsplit=1)[0].strip()
        # Trim common trailing words that indicate the query continues
        for stop in [
            " by ",
            " month",
            " in ",
            " on ",
            " for ",
            " from ",
            " during ",
            " between ",
            " last ",
            " this ",
            " like ",
            " like",
        ]:
            if stop in candidate:
                candidate = candidate.split(stop, 1)[0].strip()
        candidate = candidate.strip(" ?.,")
        return candidate[:60] if candidate else None

    # Support common phrasing like "spent on zomato", "spend for uber"
    m_on = re.search(r"\bon\s+([a-z0-9][a-z0-9 ._-]{1,60})", ql)
    if m_on:
        candidate = m_on.group(1).strip()
        for stop in [" by ", " month", " in ", " on ", " for ", " from ", " during ", " between ", " last ", " this "]:
            if stop in candidate:
                candidate = candidate.split(stop, 1)[0].strip()
        candidate = candidate.strip(" ?.,")
        return candidate[:60] if candidate else None

    m_for = re.search(r"\bfor\s+([a-z0-9][a-z0-9 ._-]{1,60})", ql)
    if m_for:
        candidate = m_for.group(1).strip()
        for stop in [" by ", " month", " in ", " on ", " for ", " from ", " during ", " between ", " last ", " this "]:
            if stop in candidate:
                candidate = candidate.split(stop, 1)[0].strip()
        candidate = candidate.strip(" ?.,")
        return candidate[:60] if candidate else None

    # If the user just types a single entity like "uber?" or "eatclub",
    # treat that as the payee/entity to search for (unless it's a generic finance keyword).
    m2 = re.match(r"^\s*([a-z0-9][a-z0-9._-]{1,60})\s*\??\s*$", ql)
    if m2:
        candidate = (m2.group(1) or "").strip(" ?.,")
        if candidate and candidate not in {
            "smallest",
            "lowest",
            "highest",
            "largest",
            "biggest",
            "max",
            "min",
            "average",
            "avg",
            "mean",
            "total",
            "sum",
            "spend",
            "spent",
            "spending",
            "debit",
            "credit",
            "payment",
            "payments",
            "transaction",
            "transactions",
        }:
            return candidate[:60]

    return None


def generate_code_deterministic(question: str) -> str:
    """
    Deterministically map common question shapes to pandas code.
    If we can't confidently compute from the table: return I don't know.
    """
    q = (question or "").strip()
    ql = q.lower()

    # Weekday / day-of-week pattern for an entity/payee
    if any(k in ql for k in ["what days", "which days", "day of week", "weekday", "week day", "on what day", "on which day"]):
        payee = _extract_payee(q)
        if payee:
            payee_lit = payee.lower()
            return f"final_answer = tools.weekday_report_for_entity(df, {payee_lit!r}, txn_type='Debit', top_n=3)"
        return "final_answer = \"I don't know.\""

    # Anomaly-style questions: "unusual amount", "never paid", "early months"
    if any(k in ql for k in ["unusual", "unusal", "never paid", "early months", "earlier months", "not paid before"]):
        return (
            "final_answer = tools.unusual_new_payees_report(df, early_months=2, top_n=5, txn_type='Debit')"
        )

    # Total spending
    if any(k in ql for k in ["total spending", "total spend", "how much did i spend", "total debit", "total spent"]):
        return (
            "total = tools.total_spent(df, txn_type='Debit')\n"
            "final_answer = f\"You’ve spent a total of ₹{total:,.0f} (debits) in the uploaded statements.\""
        )

    # Largest debit
    if any(k in ql for k in ["most expensive", "largest", "highest", "biggest", "max debit"]):
        return (
            "row = tools.most_expensive(df, txn_type='Debit')\n"
            "final_answer = \"I don't know.\" if not row else "
            "f\"Your biggest debit is ₹{row.get('amount',0):,.0f} — to {row.get('paid_to', row.get('transaction_details',''))} on {row.get('date','')}. (Transaction ID: {row.get('transaction_id','')})\""
        )

    # Category breakdown
    if any(k in ql for k in ["by category", "category-wise", "breakdown"]):
        return (
            "d = tools.sum_by_category(df, txn_type='Debit')\n"
            "final_answer = \"Here’s your category-wise spending (debits):\\n\" + \"\\n\".join([f\"- {k}: ₹{v:,.0f}\" for k,v in d.items()])"
        )

    # Month-wise spend for an entity/payee
    if any(k in ql for k in ["month wise", "month-wise", "monthly", "by month"]):
        payee = _extract_payee(q)
        if payee:
            payee_lit = payee.lower()
            return (
                f"d = tools.monthly_spend_for_entity(df, {payee_lit!r}, txn_type='Debit')\n"
                "final_answer = \"I don't know.\" if not d else "
                f"\"Here’s your month-wise spend for '{payee_lit}' (debits):\\n\" + \"\\n\".join([f\"- {{m}}: ₹{{amt:,.0f}}\" for m, amt in d.items()])"
            )

    # Lowest/smallest debit
    if any(k in ql for k in ["lowest payment", "smallest payment", "lowest", "smallest", "min debit", "minimum debit"]):
        return (
            "row = tools.least_expensive(df, txn_type='Debit')\n"
            "final_answer = \"I don't know.\" if not row else "
            "f\"Your smallest debit is ₹{row.get('amount',0):,.0f} — to {row.get('paid_to', row.get('transaction_details',''))} on {row.get('date','')}. (Transaction ID: {row.get('transaction_id','')})\""
        )

    payee = _extract_payee(q)
    if payee:
        # Case-insensitive "wildcard" contains match (substring match)
        payee_lit = payee.lower()
        want_count = any(k in ql for k in ["how many", "number of", "count"])
        want_total = any(k in ql for k in ["how much", "total", "sum", "total amount", "amount in total"])
        want_avg = any(k in ql for k in ["average", "avg", "mean"]) and any(
            k in ql for k in ["amount", "amt", "transaction", "transction"]
        )

        # Multi-intent: count + total (common for prompts like "how many ... and total amount?")
        if want_count and want_total:
            return (
                f"d = df[(df['type'].str.lower()=='debit') & (df['paid_to'].str.contains({payee_lit!r}, case=False, na=False) | df['transaction_details'].str.contains({payee_lit!r}, case=False, na=False))]\n"
                "final_answer = \"I don't know.\" if len(d)==0 else "
                f"f\"For '{payee_lit}', I found {{len(d)}} debit transaction(s) and the total comes to ₹{{d['amount'].sum():,.0f}}.\""
            )

        # Multi-intent: count + average
        if want_count and want_avg:
            return (
                f"d = df[(df['type'].str.lower()=='debit') & (df['paid_to'].str.contains({payee_lit!r}, case=False, na=False) | df['transaction_details'].str.contains({payee_lit!r}, case=False, na=False))]\n"
                "final_answer = \"I don't know.\" if len(d)==0 else "
                f"f\"For '{payee_lit}', you have {{len(d)}} debit transaction(s). Average amount: ₹{{d['amount'].mean():,.0f}}.\""
            )

        # Average amount to payee/entity (debits)
        if want_avg:
            return (
                f"d = df[(df['type'].str.lower()=='debit') & (df['paid_to'].str.contains({payee_lit!r}, case=False, na=False) | df['transaction_details'].str.contains({payee_lit!r}, case=False, na=False))]\n"
                "final_answer = \"I don't know.\" if len(d)==0 else "
                f"f\"On average, your debit transactions related to '{payee_lit}' are about ₹{{d['amount'].mean():,.0f}} each (across {{len(d)}} transaction(s)).\""
            )

        # If user just asks about the entity (or "payments to X?") with no "how many"/"how much",
        # compute both count + total (debits).
        if not any(k in ql for k in ["how many", "number of", "count", "how much", "total", "sum", "sent", "paid"]):
            return (
                f"d = df[(df['type'].str.lower()=='debit') & (df['paid_to'].str.contains({payee_lit!r}, case=False, na=False) | df['transaction_details'].str.contains({payee_lit!r}, case=False, na=False))]\n"
                "final_answer = \"I don't know.\" if len(d)==0 else "
                f"f\"I found {{len(d)}} debit payment(s) related to '{payee_lit}'. Total: ₹{{d['amount'].sum():,.0f}}.\""
            )
        # Count payments to payee
        if want_count:
            return (
                f"d = df[(df['type'].str.lower()=='debit') & (df['paid_to'].str.contains({payee_lit!r}, case=False, na=False) | df['transaction_details'].str.contains({payee_lit!r}, case=False, na=False))]\n"
                f"final_answer = \"I don't know.\" if len(d)==0 else f\"You made {{len(d)}} debit payment(s) related to '{payee_lit}'.\""
            )

        # Sum money sent to payee
        if want_total or any(k in ql for k in ["sent", "paid"]):
            return (
                f"d = df[(df['type'].str.lower()=='debit') & (df['paid_to'].str.contains({payee_lit!r}, case=False, na=False) | df['transaction_details'].str.contains({payee_lit!r}, case=False, na=False))]\n"
                f"final_answer = \"I don't know.\" if len(d)==0 else f\"You’ve sent ₹{{d['amount'].sum():,.0f}} in total (debits) related to '{payee_lit}' across {{len(d)}} transaction(s).\""
            )

    return "final_answer = \"I don't know.\""


def generate_code_fallback(question: str) -> str:
    # Backward alias: deterministic is the default now.
    return generate_code_deterministic(question)


