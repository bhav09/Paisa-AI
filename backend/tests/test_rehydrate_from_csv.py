import unittest
import sys
from pathlib import Path
import tempfile
import os


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))


class TestRehydrateFromCsv(unittest.TestCase):
    def test_resolve_doc_rehydrates_from_disk(self):
        import main as main

        tmpdir = tempfile.mkdtemp()
        main.CANONICAL_CSV_DIR = tmpdir

        doc_id = "doc_abc"
        csv_path = os.path.join(tmpdir, f"{doc_id}__TestFile__canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Type,Amount,Category\n")
            f.write("2025-12-01,Swiggy,Debit,450,grocery_food\n")

        # Ensure not already in store
        if doc_id in main.documents_store:
            del main.documents_store[doc_id]

        doc = main.resolve_doc(doc_id)
        self.assertIsNotNone(doc)
        self.assertEqual(doc.get("id"), doc_id)
        self.assertTrue(doc.get("normalized_csv_path").endswith("__canonical.csv"))


if __name__ == "__main__":
    unittest.main()


