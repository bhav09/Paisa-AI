import unittest
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.rag_service import RAGService  # noqa: E402


class TestRAGService(unittest.TestCase):
    def test_indexes_and_retrieves_relevant_chunks(self):
        rag = RAGService(max_context_chars=5000)
        doc = {
            "id": "doc_1",
            "filename": "sample.pdf",
            "type": "pdf",
            "content": """
=== PAGE 1 TEXT ===
Dec 13, 2025 Paid to Swiggy DEBIT ₹450
Dec 14, 2025 Paid to Upstox DEBIT ₹5000

=== PAGE 2 TEXT ===
[TABLE 1 - Page 2]
Date | Description | Amount
Dec 15, 2025 | Paid to Blinkit | ₹263
""".strip(),
        }
        added = rag.index_document(doc)
        self.assertGreater(added, 0)

        ctx, sources = rag.retrieve("What did I pay to Swiggy?", document_ids=["doc_1"], top_k=5)
        self.assertIn("Swiggy", ctx)
        self.assertTrue(any("sample.pdf" in s for s in sources))

    def test_empty_index(self):
        rag = RAGService()
        ctx, sources = rag.retrieve("hello")
        self.assertIn("No documents", ctx)
        self.assertEqual(sources, [])


if __name__ == "__main__":
    unittest.main()


