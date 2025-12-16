"""
Safe helper functions exposed to the code-execution engine.
These functions operate on the canonical transaction dataframe.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional, List


@dataclass
class TableTools:
    def schema(self, df) -> str:
        cols = list(df.columns)
        return "Columns: " + ", ".join(cols)

    def total_spent(self, df, txn_type: str = "Debit") -> float:
        d = df
        if "type" in d.columns:
            d = d[d["type"].str.lower() == txn_type.lower()]
        return float(d["amount"].sum())

    def most_expensive(self, df, txn_type: str = "Debit") -> Dict[str, Any]:
        d = df
        if "type" in d.columns:
            d = d[d["type"].str.lower() == txn_type.lower()]
        if d.empty:
            return {}
        row = d.sort_values("amount", ascending=False).iloc[0].to_dict()
        return row

    def least_expensive(self, df, txn_type: str = "Debit") -> Dict[str, Any]:
        d = df
        if "type" in d.columns:
            d = d[d["type"].str.lower() == txn_type.lower()]
        if d.empty:
            return {}
        row = d.sort_values("amount", ascending=True).iloc[0].to_dict()
        return row

    def sum_by_category(self, df, txn_type: str = "Debit", top_n: int = 20):
        d = df
        if "type" in d.columns:
            d = d[d["type"].str.lower() == txn_type.lower()]
        out = (
            d.groupby("category", dropna=False)["amount"]
            .sum()
            .sort_values(ascending=False)
            .head(int(top_n))
        )
        return out.to_dict()

    def monthly_spend_for_entity(self, df, entity: str, txn_type: str = "Debit") -> Dict[str, float]:
        """
        Month-wise totals for a given entity, searching both paid_to and transaction_details.
        Returns dict like {"2025-11": 1200.0, "2025-12": 850.0}
        """
        import pandas as pd

        ent = (entity or "").strip().lower()
        if not ent:
            return {}

        d = df
        if "type" in d.columns:
            d = d[d["type"].str.lower() == txn_type.lower()]

        # entity match across both columns
        d = d[
            d["paid_to"].astype(str).str.contains(ent, case=False, na=False)
            | d["transaction_details"].astype(str).str.contains(ent, case=False, na=False)
        ]
        if d.empty:
            return {}

        # Robust-ish date parsing in trusted code (sandboxed code avoids imports).
        # Handle ISO-like `YYYY-MM-DD` with yearfirst to avoid dayfirst mis-parsing.
        s = d["date"].astype(str)
        iso_mask = s.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$", na=False)
        dt = pd.Series([pd.NaT] * len(d), index=d.index)
        if iso_mask.any():
            dt.loc[iso_mask] = pd.to_datetime(s.loc[iso_mask], errors="coerce", yearfirst=True)
        if (~iso_mask).any():
            dt.loc[~iso_mask] = pd.to_datetime(s.loc[~iso_mask], errors="coerce", dayfirst=True)
        d = d.assign(_dt=dt)
        d = d[~d["_dt"].isna()]
        if d.empty:
            return {}

        d = d.assign(_month=d["_dt"].dt.strftime("%Y-%m"))
        out = d.groupby("_month")["amount"].sum().sort_index()
        return {str(k): float(v) for k, v in out.to_dict().items()}

    def unusual_new_payees_report(self, df, early_months: int = 2, top_n: int = 5, txn_type: str = "Debit") -> str:
        """
        Heuristic anomaly detector:
        - Define "early months" as the first N months present in the data.
        - Find payees that do NOT appear in early months but appear later (new payees).
        - Rank by max debit amount (then total) and return a conversational report.
        """
        import pandas as pd

        d = df.copy()
        if d.empty:
            return "I don't know."

        if "type" in d.columns:
            d = d[d["type"].astype(str).str.lower() == str(txn_type).lower()]
        if d.empty:
            return "I don't know."

        # Choose a payee label (paid_to preferred; fallback to transaction_details)
        paid = d.get("paid_to", pd.Series([""] * len(d), index=d.index)).astype(str).str.strip()
        details = d.get("transaction_details", pd.Series([""] * len(d), index=d.index)).astype(str).str.strip()
        d = d.assign(_payee=paid.where(paid != "", details))
        d = d[d["_payee"].astype(str).str.strip() != ""]
        if d.empty:
            return "I don't know."

        # Parse dates -> month bucket
        s = d["date"].astype(str)
        iso_mask = s.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$", na=False)
        dt = pd.Series([pd.NaT] * len(d), index=d.index)
        if iso_mask.any():
            dt.loc[iso_mask] = pd.to_datetime(s.loc[iso_mask], errors="coerce", yearfirst=True)
        if (~iso_mask).any():
            dt.loc[~iso_mask] = pd.to_datetime(s.loc[~iso_mask], errors="coerce", dayfirst=True)
        d = d.assign(_dt=dt)
        d = d[~d["_dt"].isna()]
        if d.empty:
            return "I don't know."

        d = d.assign(_month=d["_dt"].dt.strftime("%Y-%m"))
        months = sorted([m for m in d["_month"].dropna().unique().tolist() if m])
        if not months:
            return "I don't know."

        early_n = max(1, int(early_months))
        early = set(months[:early_n])
        later = set(months[early_n:])
        if not later:
            return "I don't know."

        early_payees = set(d[d["_month"].isin(early)]["_payee"].str.lower().unique().tolist())
        later_df = d[d["_month"].isin(later)].copy()
        later_df["_payee_l"] = later_df["_payee"].str.lower()

        new_df = later_df[~later_df["_payee_l"].isin(early_payees)]
        if new_df.empty:
            return "I don't know."

        # Aggregate and rank
        agg = (
            new_df.groupby("_payee_l")["amount"]
            .agg(["count", "sum", "max"])
            .sort_values(["max", "sum"], ascending=False)
            .head(int(top_n))
        )
        if agg.empty:
            return "I don't know."

        # Build report
        lines = []
        lines.append(
            f"I checked the first {early_n} month(s) as your “early months” baseline ({', '.join(sorted(early))}). "
            f"Then I looked for payees that show up only later and flagged the biggest debits."
        )
        lines.append("")
        lines.append("Here are the top unusual ‘new payees’ I found:")

        for payee_l, row in agg.iterrows():
            sub = new_df[new_df["_payee_l"] == payee_l].sort_values("amount", ascending=False)
            first = sub.sort_values("_dt", ascending=True).head(1)
            first_date = str(first["date"].iloc[0]) if not first.empty else ""
            first_id = str(first.get("transaction_id", [""]).iloc[0]) if not first.empty and "transaction_id" in first.columns else ""
            max_amt = float(row["max"])
            total_amt = float(row["sum"])
            cnt = int(row["count"])

            title = f"- {payee_l}: max debit ₹{max_amt:,.0f}, total ₹{total_amt:,.0f} across {cnt} txn(s)"
            if first_date:
                title += f" (first seen: {first_date}"
                if first_id and first_id != "nan":
                    title += f", id: {first_id}"
                title += ")"
            lines.append(title)
            # include 2 example txns (date + id + amount)
            lines.append(self.examples(sub[["date", "paid_to", "transaction_details", "amount", "transaction_id"]], max_rows=2))

        return "\n".join([ln for ln in lines if ln is not None]).strip()

    def weekday_report_for_entity(self, df, entity: str, txn_type: str = "Debit", top_n: int = 3) -> str:
        """
        Compute day-of-week pattern for an entity (searching paid_to OR transaction_details).
        Returns a conversational report grounded in df, with a few examples including date + transaction_id.
        """
        import pandas as pd

        ent = (entity or "").strip().lower()
        if not ent:
            return "I don't know."

        d = df.copy()
        if d.empty:
            return "I don't know."

        if "type" in d.columns:
            d = d[d["type"].astype(str).str.lower() == str(txn_type).lower()]

        d = d[
            d["paid_to"].astype(str).str.contains(ent, case=False, na=False)
            | d["transaction_details"].astype(str).str.contains(ent, case=False, na=False)
        ]
        if d.empty:
            return "I don't know."

        # Parse dates robustly (trusted code).
        s = d["date"].astype(str)
        iso_mask = s.str.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}$", na=False)
        dt = pd.Series([pd.NaT] * len(d), index=d.index)
        if iso_mask.any():
            dt.loc[iso_mask] = pd.to_datetime(s.loc[iso_mask], errors="coerce", yearfirst=True)
        if (~iso_mask).any():
            dt.loc[~iso_mask] = pd.to_datetime(s.loc[~iso_mask], errors="coerce", dayfirst=True)
        d = d.assign(_dt=dt)
        d = d[~d["_dt"].isna()]
        if d.empty:
            return "I don't know."

        # Day-of-week counts (Mon..Sun)
        d = d.assign(_dow=d["_dt"].dt.day_name())
        order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        counts = d["_dow"].value_counts().to_dict()
        counts = {k: int(counts.get(k, 0)) for k in order}

        total = int(len(d))
        ranked = sorted([(k, v) for k, v in counts.items() if v > 0], key=lambda x: x[1], reverse=True)
        top = ranked[: int(top_n)]

        # A small “insight” heuristic: are they mostly on weekdays vs weekends?
        weekend = counts.get("Saturday", 0) + counts.get("Sunday", 0)
        weekday = total - weekend
        bias = "weekdays" if weekday >= weekend else "weekends"

        lines = []
        lines.append(f"For '{ent}', I found {total} debit transaction(s). Here’s the day-of-week pattern:")
        lines.append("")
        for day in order:
            if counts.get(day, 0) > 0:
                lines.append(f"- {day}: {counts[day]}")
        if top:
            top_str = ", ".join([f"{day} ({cnt})" for day, cnt in top])
            lines.append("")
            lines.append(f"Quick insight: these payments lean more toward **{bias}**. Most common day(s): {top_str}.")

        # Include a couple examples (metadata)
        ex_df = d.sort_values("_dt", ascending=False)
        cols = [c for c in ["date", "paid_to", "transaction_details", "amount", "transaction_id"] if c in ex_df.columns]
        if cols:
            lines.append("")
            lines.append("Examples:")
            lines.append(self.examples(ex_df[cols], max_rows=3))

        return "\n".join(lines).strip()

    def filter_contains(self, df, text: str):
        text = (text or "").strip().lower()
        if not text:
            return df
        # Keep behavior consistent with entity matching: search both paid_to and transaction_details.
        return df[
            df["transaction_details"].str.lower().str.contains(text, na=False)
            | df["paid_to"].str.lower().str.contains(text, na=False)
        ]

    def to_markdown_table(self, df, max_rows: int = 10) -> str:
        d = df.head(int(max_rows))
        # avoid dependency on tabulate; simple markdown
        cols = list(d.columns)
        lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
        for _, r in d.iterrows():
            lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")
        return "\n".join(lines)

    def examples(self, df, max_rows: int = 3) -> str:
        """
        Format a few example transactions (date + amount + transaction_id + payee).
        Intended for conversational answers (metadata snippets).
        """
        d = df.head(int(max_rows))
        if d.empty:
            return ""
        lines: List[str] = []
        for _, r in d.iterrows():
            date = str(r.get("date", "") or "").strip()
            amt = r.get("amount", "")
            txn_id = str(r.get("transaction_id", "") or "").strip()
            paid_to = str(r.get("paid_to", "") or "").strip()
            details = str(r.get("transaction_details", "") or "").strip()
            who = paid_to or details
            bits = []
            if date:
                bits.append(date)
            if who:
                bits.append(who)
            if amt != "":
                try:
                    bits.append(f"₹{float(amt):,.0f}")
                except Exception:
                    bits.append(f"₹{amt}")
            if txn_id:
                bits.append(f"id: {txn_id}")
            lines.append("- " + " | ".join(bits))
        return "\n".join(lines)


