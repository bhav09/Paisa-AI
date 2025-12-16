import unittest
import os
import sys
from pathlib import Path
import tempfile


class TestChatStreaming(unittest.TestCase):
    def test_streaming_endpoint_returns_bytes(self):
        # Avoid importing the real NVIDIA client in tests if not configured.
        # This test focuses on FastAPI streaming mechanics, not model quality.
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "1")

        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        # Monkeypatch Nemotron codegen to avoid network
        class DummyLLM:
            def generate_code(self, **kwargs):
                # Ensure data dictionary is provided to the LLM codegen call
                assert "data_dictionary_json" in kwargs
                # Return python code that uses tools to compute total debit
                return "total = tools.total_spent(df, txn_type='Debit')\nfinal_answer = f\"You’ve spent a total of ₹{total:,.0f} (debits) in the uploaded statements.\""

        main._llm_service_instance = DummyLLM()

        # Seed an indexed doc
        doc_id = "doc_test"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "doc.txt",
            "type": "csv",
            "content": "Date,Description,Amount\n2025-12-01,Swiggy,450\n",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
        }
        # Simulate analysis having produced a per-doc canonical CSV
        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            f.write("2025-12-01,paid to swiggy,swiggy,Debit,450,grocery_food,utr_1\n")
            f.write("2025-12-02,paid to upstox,upstox,Debit,5000,investments,utr_2\n")
        main.documents_store[doc_id]["normalized_csv_path"] = csv_path

        client = TestClient(main.app)
        resp = client.post(
            "/api/chat",
            json={"query": "total spending", "document_ids": [doc_id], "enable_thinking": False, "mode": "api"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("spent a total", resp.text.lower())

    def test_unknown_question_returns_idk(self):
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "0")
        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        # Force codegen fallback by disabling llm service instance
        main._llm_service_instance = None

        import tempfile
        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            f.write("2025-12-01,paid to swiggy,swiggy,Debit,450,grocery_food,utr_3\n")

        doc_id = "doc_test2"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "doc2.csv",
            "type": "csv",
            "content": "",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
            "normalized_csv_path": csv_path,
        }

        client = TestClient(main.app)
        resp = client.post(
            "/api/chat",
            json={"query": "What is my favorite color?", "document_ids": [doc_id], "enable_thinking": False, "mode": "api"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.text.strip(), "I don't know.")

    def test_payments_to_short_query(self):
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "0")
        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        import tempfile
        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            f.write("2025-12-01,paid to zomato,zomato,Debit,300,grocery_food,utr_10\n")
            f.write("2025-12-02,paid to zomato,zomato,Debit,200,grocery_food,utr_11\n")

        doc_id = "doc_z"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "docz.csv",
            "type": "csv",
            "content": "",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
            "normalized_csv_path": csv_path,
        }

        client = TestClient(main.app)
        resp = client.post("/api/chat", json={"query": "Payments to zomato?", "document_ids": [doc_id], "enable_thinking": False, "mode": "api"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("zomato", resp.text.lower())

    def test_entity_queries_search_paid_to_and_details(self):
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "0")
        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        import tempfile
        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            # match via paid_to
            f.write("2025-12-01,paid to uber,uber,Debit,120,travel,utr_u1\n")
            # match via transaction_details (paid_to is empty)
            f.write("2025-12-02,uber trip, ,Debit,220,travel,utr_u2\n")
            # match via single-token entity query
            f.write("2025-12-03,paid to eatclub,eatclub,Debit,180,grocery_food,utr_e1\n")

        doc_id = "doc_entities"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "doc_entities.csv",
            "type": "csv",
            "content": "",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
            "normalized_csv_path": csv_path,
        }

        client = TestClient(main.app)

        resp = client.post("/api/chat", json={"query": "how many to uber?", "document_ids": [doc_id], "enable_thinking": False, "mode": "api"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("uber", resp.text.lower())
        self.assertNotEqual(resp.text.strip(), "I don't know.")

        resp = client.post("/api/chat", json={"query": "eatclub?", "document_ids": [doc_id], "enable_thinking": False, "mode": "api"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("eatclub", resp.text.lower())
        self.assertNotEqual(resp.text.strip(), "I don't know.")

        resp = client.post("/api/chat", json={"query": "average transction amount to uber?", "document_ids": [doc_id], "enable_thinking": False, "mode": "api"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("average", resp.text.lower())
        self.assertIn("uber", resp.text.lower())

    def test_compound_question_count_and_total(self):
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "0")
        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        import tempfile
        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            f.write("2025-12-01,paid to zomato,zomato,Debit,300,grocery_food,utr_10\n")
            f.write("2025-12-02,paid to zomato,zomato,Debit,200,grocery_food,utr_11\n")

        doc_id = "doc_z2"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "docz2.csv",
            "type": "csv",
            "content": "",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
            "normalized_csv_path": csv_path,
        }

        client = TestClient(main.app)
        resp = client.post(
            "/api/chat",
            json={
                "query": "how many payments made to zomato? And what is the total amount?",
                "document_ids": [doc_id],
                "enable_thinking": False,
                "mode": "api",
            },
        )
        self.assertEqual(resp.status_code, 200)
        t = resp.text.lower()
        self.assertIn("zomato", t)
        # Should contain both count and a rupee total
        self.assertTrue(("transaction" in t) or ("payment" in t))
        self.assertIn("₹", resp.text)

    def test_month_wise_spend_for_entity(self):
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "0")
        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            f.write("2025-11-05,paid to zomato,zomato,Debit,300,grocery_food,utr_z1\n")
            f.write("2025-11-20,paid to zomato,zomato,Debit,200,grocery_food,utr_z2\n")
            f.write("2025-12-01,paid to zomato,zomato,Debit,150,grocery_food,utr_z3\n")

        doc_id = "doc_monthly"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "doc_monthly.csv",
            "type": "csv",
            "content": "",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
            "normalized_csv_path": csv_path,
        }

        client = TestClient(main.app)
        resp = client.post(
            "/api/chat",
            json={"query": "total money spent on zomato by month wise", "document_ids": [doc_id], "enable_thinking": False, "mode": "api"},
        )
        self.assertEqual(resp.status_code, 200)
        t = resp.text.lower()
        self.assertIn("month-wise", t)
        self.assertIn("2025-11", resp.text)
        self.assertIn("2025-12", resp.text)
        self.assertIn("₹", resp.text)

    def test_unusual_new_payees_early_months(self):
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "0")
        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            # early months: payee 'oldpayee' only
            f.write("2025-01-05,paid to oldpayee,oldpayee,Debit,50,grocery_food,utr_o1\n")
            f.write("2025-02-10,paid to oldpayee,oldpayee,Debit,70,grocery_food,utr_o2\n")
            # later: newpayee appears with a big debit
            f.write("2025-03-01,paid to newpayee,newpayee,Debit,5000,miscellaneous,utr_n1\n")
            f.write("2025-03-15,paid to newpayee,newpayee,Debit,200,miscellaneous,utr_n2\n")

        doc_id = "doc_unusual"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "doc_unusual.csv",
            "type": "csv",
            "content": "",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
            "normalized_csv_path": csv_path,
        }

        client = TestClient(main.app)
        resp = client.post(
            "/api/chat",
            json={
                "query": "Have I paid any unusal amount to some one which I Had never paid in the early months?",
                "document_ids": [doc_id],
                "enable_thinking": False,
                "mode": "api",
            },
        )
        self.assertEqual(resp.status_code, 200)
        t = resp.text.lower()
        self.assertNotEqual(resp.text.strip(), "I don't know.")
        self.assertIn("early month", t)
        self.assertIn("newpayee", t)
        self.assertIn("utr_n1", resp.text)

    def test_weekday_insights_for_zepto(self):
        os.environ.setdefault("NGC_API_KEY", "test_key")
        os.environ.setdefault("NEMOTRON_CODEGEN_ENABLED", "0")
        from fastapi.testclient import TestClient

        BACKEND_DIR = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(BACKEND_DIR))
        import main as main

        tmpdir = tempfile.mkdtemp()
        csv_path = os.path.join(tmpdir, "canonical.csv")
        with open(csv_path, "w", encoding="utf-8") as f:
            f.write("Date,Transaction Details,Paid to,Type,Amount,Category,Transaction ID\n")
            # Monday (2025-01-06), Wednesday (2025-01-08), Saturday (2025-01-11)
            f.write("2025-01-06,zepto order,zepto,Debit,120,grocery_food,utr_z1\n")
            f.write("2025-01-08,zepto order,zepto,Debit,250,grocery_food,utr_z2\n")
            f.write("2025-01-11,zepto order,zepto,Debit,90,grocery_food,utr_z3\n")

        doc_id = "doc_zepto_weekdays"
        main.documents_store[doc_id] = {
            "id": doc_id,
            "filename": "zepto.csv",
            "type": "csv",
            "content": "",
            "raw_bytes": b"",
            "metadata": {},
            "uploaded_at": "now",
            "normalized_csv_path": csv_path,
        }

        client = TestClient(main.app)
        resp = client.post(
            "/api/chat",
            json={
                "query": "Give me hidden insights related to payments made to zepto. Like on what days do I make the payments?",
                "document_ids": [doc_id],
                "enable_thinking": True,
                "mode": "api",
            },
        )
        self.assertEqual(resp.status_code, 200)
        t = resp.text.lower()
        self.assertNotEqual(resp.text.strip(), "I don't know.")
        # should contain at least one weekday name
        self.assertTrue(any(w in t for w in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]))
        # should include example transaction ids
        self.assertIn("utr_z", t)


if __name__ == "__main__":
    unittest.main()


