"""
Accurate Statement Parser for Financial Documents
Supports: PDF, CSV, Images
Parallel processing, accurate date extraction, strict deduplication
"""
import re
import io
import os
import base64
from typing import List, Dict, Optional, Set, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import pdfplumber
import pandas as pd


class StatementParser:
    """
    High-accuracy parser for financial statements
    Handles PDFs, CSVs, and images with parallel processing
    """
    
    def __init__(self):
        self.seen_transactions: Set[Tuple] = set()  # Global dedup across files
    
    def parse_multiple_files(self, files: List[Dict]) -> List[Dict]:
        """
        Parse multiple files in parallel and deduplicate
        
        Args:
            files: List of dicts with 'type', 'bytes', 'filename'
        
        Returns:
            Deduplicated list of all transactions
        """
        all_transactions = []
        
        print(f"📂 Processing {len(files)} file(s) in parallel...")
        
        # Process files in parallel
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = {}
            
            for file_info in files:
                file_type = file_info.get("type", "").lower()
                file_bytes = file_info.get("bytes")
                filename = file_info.get("filename", "unknown")
                
                if file_type == "pdf":
                    future = executor.submit(self.parse_pdf, file_bytes, filename)
                elif file_type == "csv":
                    future = executor.submit(self.parse_csv, file_bytes, filename)
                elif file_type in ["image", "jpg", "jpeg", "png"]:
                    future = executor.submit(self.parse_image, file_bytes, filename)
                else:
                    continue
                
                futures[future] = filename
            
            # Collect results
            for future in as_completed(futures):
                filename = futures[future]
                try:
                    txns = future.result()
                    print(f"   ✅ {filename}: {len(txns)} transactions")
                    all_transactions.extend(txns)
                except Exception as e:
                    print(f"   ❌ {filename}: Error - {e}")
        
        # Global deduplication
        unique = self._deduplicate_strict(all_transactions)
        print(f"✅ Total unique transactions: {len(unique)}")
        
        return unique
    
    def parse_pdf(self, pdf_bytes: bytes, filename: str = "document.pdf") -> List[Dict]:
        """Parse PDF and extract ALL transactions accurately"""
        transactions = []
        
        print(f"📄 Parsing PDF: {filename}")
        
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                # Process all pages
                for page_num, page in enumerate(pdf.pages, 1):
                    page_txns = self._extract_page_transactions(page, page_num)
                    transactions.extend(page_txns)
            
            print(f"   📊 Extracted {len(transactions)} raw transactions")
            
        except Exception as e:
            print(f"   ❌ PDF parsing error: {e}")
        
        return transactions
    
    def _extract_page_transactions(self, page, page_num: int) -> List[Dict]:
        """Extract transactions from a single page"""
        transactions = []
        current_date = ""
        
        # Method 1: Try table extraction first
        try:
            tables = page.extract_tables()
            if tables:
                for table in tables:
                    for row in table:
                        if not row:
                            continue
                        
                        row_text = " ".join(str(c) if c else "" for c in row)
                        
                        # Skip headers and metadata
                        if self._should_skip(row_text):
                            continue
                        
                        # Extract date
                        date = self._extract_date(row_text)
                        if date:
                            current_date = date
                        
                        # Extract transaction
                        txn = self._extract_transaction(row_text, current_date)
                        if txn:
                            transactions.append(txn)
        except:
            pass
        
        # Method 2: Text extraction as backup
        if not transactions:
            try:
                text = page.extract_text()
                if text:
                    lines = text.split('\n')
                    for line in lines:
                        if self._should_skip(line):
                            continue
                        
                        date = self._extract_date(line)
                        if date:
                            current_date = date
                        
                        txn = self._extract_transaction(line, current_date)
                        if txn:
                            transactions.append(txn)
            except:
                pass
        
        return transactions
    
    def _extract_transaction(self, text: str, current_date: str) -> Optional[Dict]:
        """Extract a single transaction from text"""
        if not text or len(text) < 5:
            return None
        
        # Look for "Paid to X" pattern
        paid_match = re.search(r'Paid to\s+(.+?)(?:\s+DEBIT|\s+CREDIT|\s*₹|\s*$)', text, re.IGNORECASE)
        
        # Look for bill payment pattern
        bill_match = re.search(r'(.+?)\s+bill\s+paid', text, re.IGNORECASE)
        
        # Extract amount
        amount = self._extract_amount(text)
        if not amount or amount <= 0:
            return None
        
        # Get description
        if paid_match:
            description = paid_match.group(1).strip()
        elif bill_match:
            description = bill_match.group(1).strip() + " Bill"
        else:
            # Try to extract from text
            description = self._extract_description(text)
            if not description:
                return None
        
        # Clean description
        description = re.sub(r'₹[\d,\.]+', '', description)
        description = re.sub(r'\s*(DEBIT|CREDIT)\s*', '', description, flags=re.IGNORECASE)
        description = re.sub(r'\s+', ' ', description).strip()[:100]
        
        if len(description) < 2:
            return None
        
        # Determine type
        txn_type = "credit" if "CREDIT" in text.upper() else "debit"
        
        # Extract date from this line or use current
        date = self._extract_date(text) or current_date
        
        return {
            "description": description,
            "amount": round(amount, 2),
            "date": date,
            "type": txn_type
        }
    
    def _extract_amount(self, text: str) -> Optional[float]:
        """Extract amount with ₹ symbol handling"""
        if not text:
            return None
        
        # Patterns in order of preference
        patterns = [
            r'₹\s*([\d,]+\.?\d*)',
            r'Rs\.?\s*([\d,]+\.?\d*)',
            r'INR\s*([\d,]+\.?\d*)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                try:
                    return float(match.group(1).replace(',', ''))
                except:
                    continue
        
        # Fallback: find standalone amounts
        amounts = re.findall(r'(\d{1,3}(?:,\d{2,3})*\.?\d*)', text)
        valid_amounts = []
        for amt in amounts:
            try:
                val = float(amt.replace(',', ''))
                if 1 <= val <= 10000000:  # Reasonable range
                    valid_amounts.append(val)
            except:
                continue
        
        # Return first reasonable amount (not balance)
        if valid_amounts and len(valid_amounts) <= 3:
            return valid_amounts[0]
        
        return None
    
    def _extract_date(self, text: str) -> Optional[str]:
        """Extract and normalize date"""
        if not text:
            return None
        
        patterns = [
            # Dec 13, 2025
            (r'((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4})', None),
            # 13 Dec 2025
            (r'(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*,?\s+\d{4})', None),
            # 13/12/2025 or 13-12-2025
            (r'(\d{1,2}[-/]\d{1,2}[-/]\d{4})', None),
            # 13/12/25
            (r'(\d{1,2}[-/]\d{1,2}[-/]\d{2})', None),
        ]
        
        for pattern, _ in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        
        return None
    
    def _extract_description(self, text: str) -> Optional[str]:
        """Extract description from general text"""
        # Remove amounts and dates
        clean = re.sub(r'₹[\d,\.]+', '', text)
        clean = re.sub(r'\d{1,2}[-/]\d{1,2}[-/]\d{2,4}', '', clean)
        clean = re.sub(r'(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2},?\s+\d{4}', '', clean, flags=re.IGNORECASE)
        clean = re.sub(r'\s*(DEBIT|CREDIT)\s*', '', clean, flags=re.IGNORECASE)
        clean = re.sub(r'\s+', ' ', clean).strip()
        
        if len(clean) >= 3:
            return clean[:100]
        return None
    
    def _should_skip(self, text: str) -> bool:
        """Check if text should be skipped"""
        if not text:
            return True
        
        text_lower = text.lower()
        
        skip_patterns = [
            'transaction id', 'utr no', 'utr:', 'transaction statement',
            'page ', 'system generated', 'disclaimer', 'contact us',
            'privacy policy', 'terms', 'conditions', 'support.phonepe',
            'date transaction details type amount',
            'paid by salary', 'paid by 0964', 'paid by ',
            'this is a', 'customer(s) are', 'for any queries',
        ]
        
        for pattern in skip_patterns:
            if pattern in text_lower:
                return True
        
        if len(text.strip()) < 5:
            return True
        
        return False
    
    def parse_csv(self, csv_bytes: bytes, filename: str = "data.csv") -> List[Dict]:
        """Parse CSV file for transactions"""
        transactions = []
        
        print(f"📊 Parsing CSV: {filename}")
        
        try:
            df = pd.read_csv(io.BytesIO(csv_bytes))
            
            # Identify relevant columns
            desc_cols = [c for c in df.columns if any(x in c.lower() for x in ['description', 'narration', 'particular', 'detail', 'merchant', 'name'])]
            amount_cols = [c for c in df.columns if any(x in c.lower() for x in ['amount', 'debit', 'credit', 'withdrawal', 'deposit'])]
            date_cols = [c for c in df.columns if any(x in c.lower() for x in ['date', 'time', 'when'])]
            
            desc_col = desc_cols[0] if desc_cols else None
            amount_col = amount_cols[0] if amount_cols else None
            date_col = date_cols[0] if date_cols else None
            
            for _, row in df.iterrows():
                desc = str(row[desc_col]) if desc_col else ""
                
                # Get amount
                amount = 0
                if amount_col:
                    try:
                        amt_val = str(row[amount_col])
                        amount = float(re.sub(r'[^\d.]', '', amt_val) or 0)
                    except:
                        pass
                
                # Get date
                date = str(row[date_col]) if date_col else ""
                
                if desc and amount > 0:
                    transactions.append({
                        "description": desc[:100],
                        "amount": round(amount, 2),
                        "date": date,
                        "type": "debit"
                    })
            
            print(f"   📊 Extracted {len(transactions)} transactions from CSV")
            
        except Exception as e:
            print(f"   ❌ CSV parsing error: {e}")
        
        return transactions
    
    def parse_image(self, image_bytes: bytes, filename: str = "image.png") -> List[Dict]:
        """Parse image using NVIDIA Vision model"""
        transactions = []
        
        print(f"🖼️ Parsing image: {filename}")
        
        api_key = os.getenv("NGC_API_KEY")
        if not api_key:
            print("   ⚠️ No NGC_API_KEY for image processing")
            return transactions
        
        try:
            from openai import OpenAI
            
            client = OpenAI(
                base_url="https://integrate.api.nvidia.com/v1",
                api_key=api_key
            )
            
            # Encode image
            b64_image = base64.b64encode(image_bytes).decode('utf-8')
            
            # Determine image type
            if filename.lower().endswith('.png'):
                mime_type = "image/png"
            else:
                mime_type = "image/jpeg"
            
            response = client.chat.completions.create(
                model="nvidia/nemotron-nano-12b-v2-vl",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": """Extract ALL financial transactions from this image.
For each transaction return: description, amount (number only), date, type (debit/credit), transaction_id (if visible; else empty).
Return ONLY a JSON array:
[{"description": "Merchant", "amount": 123.45, "date": "Dec 13, 2025", "type": "debit", "transaction_id": ""}]
Return [] if no transactions found."""
                            },
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime_type};base64,{b64_image}"}
                            }
                        ]
                    }
                ],
                max_tokens=4096,
                temperature=0.1
            )
            
            result = response.choices[0].message.content
            
            # Parse JSON
            start = result.find('[')
            end = result.rfind(']') + 1
            if start != -1 and end > start:
                import json
                parsed = json.loads(result[start:end])
                for item in parsed:
                    if item.get('description') and item.get('amount'):
                        try:
                                transactions.append({
                                "description": str(item['description'])[:100],
                                "amount": round(float(str(item['amount']).replace(',', '')), 2),
                                "date": str(item.get('date', '')),
                                    "type": str(item.get('type', 'debit')).lower(),
                                    "transaction_id": str(item.get("transaction_id", "") or "")[:64],
                            })
                        except:
                            pass
            
            print(f"   📊 Extracted {len(transactions)} transactions from image")
            
        except Exception as e:
            print(f"   ❌ Image parsing error: {e}")
        
        return transactions
    
    def _deduplicate_strict(self, transactions: List[Dict]) -> List[Dict]:
        """
        Strict deduplication - no duplicates allowed
        Uses multiple matching criteria
        """
        seen = set()
        unique = []
        
        for txn in transactions:
            desc = txn.get("description", "").lower().strip()
            amount = round(txn.get("amount", 0), 2)
            date = txn.get("date", "").strip()
            
            # Create strict key
            key1 = (desc[:50], amount)  # By description + amount
            key2 = (desc[:30], amount, date[:10] if date else "")  # With date
            
            # Check both keys
            if key1 in seen or key2 in seen:
                continue
            
            seen.add(key1)
            seen.add(key2)
            unique.append(txn)
        
        # Sort by date (most recent first) then by amount
        unique.sort(key=lambda x: (x.get("date", ""), -x.get("amount", 0)), reverse=True)
        
        return unique
