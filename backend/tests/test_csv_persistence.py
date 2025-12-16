import unittest
import sys
from pathlib import Path
import tempfile
import os


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


class TestCsvPersistence(unittest.TestCase):
    def test_write_canonical_csv_creates_file(self):
        from services.csv_persistence import write_canonical_csv

        tmpdir = tempfile.mkdtemp()
        out = write_canonical_csv(
            output_dir=tmpdir,
            doc_id="doc_123",
            source_filename="My Statement.pdf",
            rows=[
                {"date": "2025-12-01", "transaction_details": "Paid to Swiggy", "paid_to": "Swiggy", "type": "Debit", "amount": 450, "category": "grocery_food", "transaction_id": "utr_123456"},
            ],
        )
        self.assertTrue(os.path.exists(out))
        with open(out, "r", encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("Transaction Details", txt)
        self.assertIn("Paid to", txt)
        self.assertIn("Transaction ID", txt)


if __name__ == "__main__":
    unittest.main()


