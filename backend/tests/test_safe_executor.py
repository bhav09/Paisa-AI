import unittest
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


class TestSafeExecutor(unittest.TestCase):
    def test_exec_runs_and_returns_answer(self):
        import pandas as pd
        from services.safe_code_executor import exec_generated_code
        from services.table_tools import TableTools

        df = pd.DataFrame(
            [
                {"date": "2025-12-01", "transaction_details": "Swiggy", "type": "Debit", "amount": 450.0, "category": "grocery_food"},
                {"date": "2025-12-02", "transaction_details": "Upstox", "type": "Debit", "amount": 5000.0, "category": "investments"},
            ]
        )
        code = "final_answer = f\"Total: ₹{tools.total_spent(df):,.0f}\""
        res = exec_generated_code(code, df=df, tools=TableTools())
        self.assertIn("Total:", res.final_answer)

    def test_exec_allows_local_variable(self):
        import pandas as pd
        from services.safe_code_executor import exec_generated_code
        from services.table_tools import TableTools

        df = pd.DataFrame(
            [
                {"date": "2025-12-01", "transaction_details": "paid to uber", "paid_to": "uber", "type": "Debit", "amount": 250.0, "category": "travel", "transaction_id": "utr_1"},
                {"date": "2025-12-02", "transaction_details": "paid to uber", "paid_to": "uber", "type": "Debit", "amount": 350.0, "category": "travel", "transaction_id": "utr_2"},
            ]
        )
        code = (
            "d = df[df['paid_to'].str.contains('uber', case=False, na=False)]\n"
            "final_answer = f\"Count: {len(d)}\""
        )
        res = exec_generated_code(code, df=df, tools=TableTools())
        self.assertEqual(res.final_answer, "Count: 2")

    def test_disallows_import(self):
        import pandas as pd
        from services.safe_code_executor import exec_generated_code
        from services.table_tools import TableTools

        df = pd.DataFrame([{"date": "", "transaction_details": "", "type": "Debit", "amount": 1.0, "category": "miscellaneous"}])
        code = "import os\nfinal_answer='x'"
        res = exec_generated_code(code, df=df, tools=TableTools())
        self.assertEqual(res.final_answer, "I don't know.")

    def test_rejects_constant_answer_without_df_usage(self):
        import pandas as pd
        from services.safe_code_executor import exec_generated_code
        from services.table_tools import TableTools

        df = pd.DataFrame([{"date": "2025-12-01", "transaction_details": "Swiggy", "type": "Debit", "amount": 450.0, "category": "grocery_food"}])
        code = "final_answer = '₹999999'"  # fabricated constant, no df/tools usage
        res = exec_generated_code(code, df=df, tools=TableTools())
        self.assertEqual(res.final_answer, "I don't know.")


if __name__ == "__main__":
    unittest.main()


