"""
NVIDIA Vision-Language Model for Document Extraction
Uses nemotron-nano-12b-v2-vl for accurate table/chart reading
Processes pages in parallel for speed
"""
import os
import io
import base64
import asyncio
from concurrent.futures import ThreadPoolExecutor
import time
from typing import List, Dict, Any, Optional, Tuple
import fitz  # PyMuPDF for PDF to image conversion


class VisionExtractor:
    """
    Extract financial data from PDFs using NVIDIA Vision-Language model
    Converts pages to images and processes them in parallel
    """
    
    def __init__(self):
        self.api_key = os.getenv("NGC_API_KEY")
        if not self.api_key:
            raise ValueError("NGC_API_KEY not set")
        
        # NVIDIA Vision-Language model
        self.model = "nvidia/nemotron-nano-12b-v2-vl"
        self.base_url = "https://integrate.api.nvidia.com/v1"
        
        # Thread pool for parallel processing (10 workers for speed)
        self.executor = ThreadPoolExecutor(max_workers=10)
    
    def _pdf_page_to_base64(self, pdf_bytes: bytes, page_num: int) -> Optional[str]:
        """Convert a single PDF page to base64 encoded image"""
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            page = doc[page_num]
            
            # Render page to image (higher DPI for better OCR)
            mat = fitz.Matrix(2, 2)  # 2x zoom for better quality
            pix = page.get_pixmap(matrix=mat)
            
            # Convert to PNG bytes
            img_bytes = pix.tobytes("png")
            
            # Encode to base64
            b64_string = base64.b64encode(img_bytes).decode('utf-8')
            
            doc.close()
            return b64_string
        except Exception as e:
            print(f"❌ Error converting page {page_num} to image: {e}")
            return None
    
    def _extract_page_transactions(self, pdf_bytes: bytes, page_num: int) -> Dict[str, Any]:
        """Extract transactions from a single page using Vision model"""
        from openai import OpenAI
        
        print(f"   🔍 Processing page {page_num + 1} with Vision model...")
        
        # Convert page to image
        img_b64 = self._pdf_page_to_base64(pdf_bytes, page_num)
        if not img_b64:
            return {"page": page_num + 1, "transactions": [], "error": "Failed to convert page"}
        
        try:
            client = OpenAI(
                base_url=self.base_url,
                api_key=self.api_key
            )
            
            # Vision model prompt for financial extraction
            prompt = """Look at this financial statement image. Extract ALL transactions you can see.

For each transaction, extract:
- description: The merchant/payee name (e.g., "EATCLUB", "Blinkit", "UPSTOX")
- amount: Just the number (e.g., 183, 1234.56)
- date: Date as shown (e.g., "Dec 13, 2025")
- type: "debit" or "credit"
- transaction_id: if visible (e.g., UTR/Transaction ID/Reference); otherwise empty string

Return ONLY a JSON array, nothing else:
[{"description": "EATCLUB", "amount": 183, "date": "Dec 13, 2025", "type": "debit", "transaction_id": ""}]

If no transactions visible, return: []"""

            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{img_b64}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=2048,
                temperature=0.1
            )
            
            result_text = response.choices[0].message.content
            
            # Parse JSON response
            import json
            import re
            
            # Find JSON array in response
            start = result_text.find('[')
            end = result_text.rfind(']') + 1
            
            if start != -1 and end > start:
                json_str = result_text[start:end]
                # Clean up common issues
                json_str = re.sub(r',\s*]', ']', json_str)
                transactions = json.loads(json_str)
                
                # Validate and clean transactions
                valid_txns = []
                for txn in transactions:
                    if isinstance(txn, dict) and txn.get('description') and txn.get('amount'):
                        try:
                            amt = float(str(txn['amount']).replace(',', ''))
                            if amt > 0:
                                valid_txns.append({
                                    "description": str(txn.get('description', ''))[:100],
                                    "amount": amt,
                                    "date": str(txn.get('date', '')),
                                    "type": str(txn.get('type', 'debit')).lower(),
                                    "transaction_id": str(txn.get("transaction_id", "") or "")[:64],
                                })
                        except:
                            pass
                
                print(f"   ✅ Page {page_num + 1}: Found {len(valid_txns)} transactions")
                return {"page": page_num + 1, "transactions": valid_txns}
            else:
                print(f"   ⚠️ Page {page_num + 1}: No JSON found in response")
                return {"page": page_num + 1, "transactions": []}
                
        except Exception as e:
            print(f"   ❌ Page {page_num + 1} error: {e}")
            return {"page": page_num + 1, "transactions": [], "error": str(e)}

    def _extract_page_summary(self, pdf_bytes: bytes, page_num: int) -> Tuple[int, str]:
        """
        Extract a page-level summary for charts/tables/text that may not be captured by pdfplumber.
        Returns (1-based page_num, summary_text).
        """
        from openai import OpenAI

        img_b64 = self._pdf_page_to_base64(pdf_bytes, page_num)
        if not img_b64:
            return page_num + 1, ""

        try:
            client = OpenAI(base_url=self.base_url, api_key=self.api_key)
            prompt = """You are reading a financial statement page image.
Extract ONLY financial information visible on the page, including:
- Any tables (rows/columns with amounts/dates/descriptions)
- Any chart values/axes/legends and what the chart indicates (numbers if visible)
- Any totals, balances, fees, credits/debits

Return plain text (no markdown), concise but information-dense.
If nothing financial is visible, return an empty string."""

            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}" }},
                        ],
                    }
                ],
                max_tokens=1024,
                temperature=0.1,
            )

            txt = (response.choices[0].message.content or "").strip()
            return page_num + 1, txt
        except Exception as e:
            print(f"   ❌ Page {page_num + 1} summary error: {e}")
            return page_num + 1, ""

    def summarize_pdf_pages(self, pdf_bytes: bytes, pages: List[int]) -> Dict[int, str]:
        """
        Produce summaries for specific 1-based pages.
        Returns {page_num: summary_text}
        """
        if not pages:
            return {}

        # convert to 0-based for internal rendering
        zero_based = [max(0, p - 1) for p in pages]
        out: Dict[int, str] = {}

        from config import settings
        stagger = float(getattr(settings, "VISION_REQUEST_STAGGER_SECONDS", 1.0) or 0.0)

        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = []
            for p0 in zero_based:
                futures.append(executor.submit(self._extract_page_summary, pdf_bytes, p0))
                if stagger > 0:
                    time.sleep(stagger)
            from concurrent.futures import as_completed

            for fut in as_completed(futures):
                page_num, txt = fut.result()
                if txt and txt.strip():
                    out[page_num] = txt.strip()

        return out
    
    def extract_all_transactions(self, pdf_bytes: bytes) -> List[Dict]:
        """
        Extract all transactions from PDF using parallel page processing
        """
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            page_count = len(doc)
            doc.close()
            
            print(f"📄 Vision extraction: {page_count} pages to process")
            
            # Process pages in parallel (10 workers for speed)
            all_transactions = []
            
            from config import settings
            stagger = float(getattr(settings, "VISION_REQUEST_STAGGER_SECONDS", 1.0) or 0.0)

            # Use ThreadPoolExecutor for parallel processing (but stagger submissions to avoid 429 bursts)
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = {}
                for i in range(page_count):
                    futures[executor.submit(self._extract_page_transactions, pdf_bytes, i)] = i
                    if stagger > 0:
                        time.sleep(stagger)
                
                # Collect results as they complete
                from concurrent.futures import as_completed
                for future in as_completed(futures):
                    result = future.result()
                    if result and result.get("transactions"):
                        all_transactions.extend(result["transactions"])
            
            # Deduplicate transactions
            seen = set()
            unique = []
            for txn in all_transactions:
                key = (txn["description"].lower()[:30], round(txn["amount"], 2))
                if key not in seen:
                    seen.add(key)
                    unique.append(txn)
            
            print(f"✅ Vision extraction complete: {len(unique)} unique transactions")
            return unique
            
        except Exception as e:
            print(f"❌ Vision extraction failed: {e}")
            return []

    def extract_transactions_from_image_bytes(self, image_bytes: bytes, filename: str = "image.png") -> List[Dict]:
        """
        Extract transactions from a single image (receipt/statement screenshot) using the Vision model.
        Reuses the existing JSON extraction prompt.
        """
        # This method uses the same structure as _extract_page_transactions, but with direct image bytes.
        from openai import OpenAI
        import base64
        import json
        import re

        if not image_bytes:
            return []

        b64 = base64.b64encode(image_bytes).decode("utf-8")
        prompt = """Look at this financial statement image. Extract ALL transactions you can see.

For each transaction, extract:
- description: The merchant/payee name
- amount: Just the number
- date: Date as shown
- type: "debit" or "credit"

Return ONLY a JSON array, nothing else:
[{"description": "EATCLUB", "amount": 183, "date": "Dec 13, 2025", "type": "debit"}]

If no transactions visible, return: []"""

        client = OpenAI(base_url=self.base_url, api_key=self.api_key)
        resp = client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}" }},
                    ],
                }
            ],
            max_tokens=2048,
            temperature=0.1,
        )

        result_text = resp.choices[0].message.content or ""
        start = result_text.find("[")
        end = result_text.rfind("]") + 1
        if start == -1 or end <= start:
            return []
        json_str = result_text[start:end]
        json_str = re.sub(r",\s*]", "]", json_str)
        try:
            parsed = json.loads(json_str)
        except Exception:
            return []

        out = []
        for txn in parsed:
            if isinstance(txn, dict) and txn.get("description") and txn.get("amount"):
                try:
                    amt = float(str(txn["amount"]).replace(",", ""))
                except Exception:
                    continue
                if amt <= 0:
                    continue
                out.append(
                    {
                        "description": str(txn.get("description", ""))[:100],
                        "amount": amt,
                        "date": str(txn.get("date", "")),
                        "type": str(txn.get("type", "debit")).lower(),
                    }
                )
        return out


def check_pymupdf_available():
    """Check if PyMuPDF is available for PDF to image conversion"""
    try:
        import fitz
        return True
    except ImportError:
        return False

