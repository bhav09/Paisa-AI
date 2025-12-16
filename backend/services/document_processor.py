"""
Document processing service for PDF and CSV files
Uses comprehensive extraction to capture ALL financial transactions
"""
import io
import os
import re
import pandas as pd
import pdfplumber
from typing import Dict, Any, List, Optional
import base64


class DocumentProcessor:
    """
    Process PDF and CSV documents to extract ALL financial data
    Uses multiple extraction strategies for maximum coverage
    """
    
    def __init__(self):
        """Initialize the document processor"""
        self._vision_client = None
    
    def _get_vision_client(self):
        """Get NVIDIA VL/Vision client for document understanding"""
        if self._vision_client is None:
            api_key = os.getenv("NGC_API_KEY")
            if api_key:
                try:
                    from openai import OpenAI
                    self._vision_client = OpenAI(
                        base_url="https://integrate.api.nvidia.com/v1",
                        api_key=api_key
                    )
                except Exception as e:
                    print(f"⚠️ Vision client init failed: {e}")
        return self._vision_client
    
    def process_pdf(self, content: bytes, filename: str = "document.pdf") -> Dict[str, Any]:
        """
        Extract ALL financial data from PDF files using multiple strategies
        
        Args:
            content: PDF file content as bytes
            filename: Original filename
        
        Returns:
            Dictionary with extracted financial data and metadata
        """
        try:
            all_text = []
            all_tables = []
            page_count = 0
            
            print(f"📄 Processing PDF: {filename}")
            
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                page_count = len(pdf.pages)
                print(f"📃 Total pages: {page_count}")
                
                for page_num, page in enumerate(pdf.pages, start=1):
                    print(f"   Processing page {page_num}/{page_count}...")
                    
                    # Strategy 1: Extract ALL text (not filtered)
                    page_text = page.extract_text()
                    if page_text:
                        all_text.append(f"\n=== PAGE {page_num} TEXT ===\n{page_text}")
                    
                    # Strategy 2: Extract ALL tables with proper formatting
                    tables = page.extract_tables()
                    if tables:
                        for table_idx, table in enumerate(tables, start=1):
                            if table and len(table) > 0:
                                formatted = self._format_table_comprehensive(table, page_num, table_idx)
                                if formatted:
                                    all_tables.append(formatted)
                    
                    # Strategy 3: Extract tables with different settings
                    # Try with explicit vertical/horizontal lines
                    try:
                        tables_alt = page.extract_tables({
                            "vertical_strategy": "text",
                            "horizontal_strategy": "text",
                            "snap_tolerance": 3,
                            "join_tolerance": 3,
                        })
                        if tables_alt and len(tables_alt) > len(tables if tables else []):
                            for table_idx, table in enumerate(tables_alt, start=1):
                                if table and len(table) > 0:
                                    formatted = self._format_table_comprehensive(table, page_num, table_idx, "alt")
                                    if formatted and formatted not in all_tables:
                                        all_tables.append(formatted)
                    except:
                        pass
                    
                    # Strategy 4: Extract text with layout preservation
                    try:
                        words = page.extract_words(keep_blank_chars=True)
                        if words:
                            lines = self._words_to_lines(words)
                            if lines:
                                all_text.append(f"\n=== PAGE {page_num} STRUCTURED ===\n" + "\n".join(lines))
                    except:
                        pass
            
            # Combine all extracted content
            full_text = "\n".join(all_text)
            table_text = "\n\n".join(all_tables) if all_tables else ""
            
            if table_text:
                full_text += f"\n\n=== EXTRACTED TABLES ===\n{table_text}"
            
            # Count transactions found
            transaction_count = self._estimate_transaction_count(full_text)
            print(f"✅ Extracted ~{transaction_count} potential transactions from {page_count} pages")
            
            metadata = {
                "pages": page_count,
                "filename": filename,
                "extraction_type": "comprehensive",
                "tables_found": len(all_tables),
                "estimated_transactions": transaction_count
            }
            
            return {
                "text": full_text,
                "metadata": metadata,
                "pages": page_count
            }
        
        except Exception as e:
            print(f"❌ PDF processing error: {e}")
            raise Exception(f"Error processing PDF: {str(e)}")
    
    def _format_table_comprehensive(self, table: list, page_num: int, table_idx: int, suffix: str = "") -> Optional[str]:
        """Format extracted table with maximum detail preservation"""
        if not table or len(table) < 2:
            return None
        
        try:
            # Clean up table cells
            cleaned = []
            for row in table:
                if row:
                    cleaned_row = []
                    for cell in row:
                        if cell is not None:
                            cell_str = str(cell).strip()
                            # Preserve important data
                            cleaned_row.append(cell_str if cell_str else "")
                        else:
                            cleaned_row.append("")
                    # Skip completely empty rows
                    if any(c for c in cleaned_row):
                        cleaned.append(cleaned_row)
            
            if len(cleaned) < 2:
                return None
            
            # Create header
            header = f"[TABLE {table_idx}{suffix} - Page {page_num}]"
            
            # Format as structured text
            lines = [header]
            
            # Try to identify header row
            header_row = cleaned[0]
            data_rows = cleaned[1:]
            
            # Format each data row with column labels if headers are meaningful
            has_headers = any(h and not h.replace('.', '').replace(',', '').isdigit() for h in header_row)
            
            if has_headers:
                lines.append("Columns: " + " | ".join(header_row))
                lines.append("-" * 50)
                for row in data_rows:
                    # Format as key-value pairs
                    row_parts = []
                    for i, cell in enumerate(row):
                        if cell and i < len(header_row):
                            col_name = header_row[i] if header_row[i] else f"Col{i+1}"
                            row_parts.append(f"{col_name}: {cell}")
                    if row_parts:
                        lines.append(" | ".join(row_parts))
            else:
                # Just format as rows
                for row in cleaned:
                    row_str = " | ".join(row)
                    if row_str.strip(" |"):
                        lines.append(row_str)
            
            return "\n".join(lines)
        
        except Exception as e:
            # Simple fallback
            try:
                return f"[TABLE {table_idx} - Page {page_num}]\n" + "\n".join([" | ".join(map(str, row)) for row in table if row])
            except:
                return None
    
    def _words_to_lines(self, words: list) -> List[str]:
        """Convert extracted words to lines preserving layout"""
        if not words:
            return []
        
        # Group words by y-position (same line)
        lines_dict = {}
        for word in words:
            y = round(word['top'], 0)
            if y not in lines_dict:
                lines_dict[y] = []
            lines_dict[y].append(word)
        
        # Sort by y-position and then by x-position within each line
        lines = []
        for y in sorted(lines_dict.keys()):
            line_words = sorted(lines_dict[y], key=lambda w: w['x0'])
            line_text = " ".join(w['text'] for w in line_words)
            if line_text.strip():
                lines.append(line_text)
        
        return lines
    
    def _estimate_transaction_count(self, text: str) -> int:
        """Estimate number of transactions in extracted text"""
        if not text:
            return 0
        
        # Count lines that look like transactions (contain date-like patterns and amounts)
        count = 0
        lines = text.split('\n')
        
        # Date patterns
        date_pattern = r'\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)'
        # Amount patterns
        amount_pattern = r'\d{1,3}(?:,\d{2,3})*(?:\.\d{2})?'
        
        for line in lines:
            has_date = re.search(date_pattern, line, re.IGNORECASE)
            has_amount = re.search(amount_pattern, line)
            if has_date and has_amount:
                count += 1
        
        return count
    
    def process_csv(self, content: bytes) -> Dict[str, Any]:
        """
        Process CSV files and extract ALL data
        
        Args:
            content: CSV file content as bytes
        
        Returns:
            Dictionary with extracted text and metadata
        """
        try:
            # Read CSV into pandas DataFrame
            df = pd.read_csv(io.BytesIO(content))
            
            print(f"📊 Processing CSV: {len(df)} rows, {len(df.columns)} columns")
            
            # Generate metadata
            metadata = {
                "rows": len(df),
                "columns": len(df.columns),
                "column_names": df.columns.tolist()
            }
            
            # Format ALL data (not just preview)
            text_parts = [
                "=== CSV Financial Data ===",
                f"Total Rows: {metadata['rows']}",
                f"Columns: {', '.join(metadata['column_names'])}",
                "",
                "=== ALL TRANSACTIONS ===",
            ]
            
            # Include ALL rows for financial analysis
            for idx, row in df.iterrows():
                row_parts = []
                for col in df.columns:
                    val = row[col]
                    if pd.notna(val):
                        row_parts.append(f"{col}: {val}")
                if row_parts:
                    text_parts.append(f"Row {idx + 1}: " + " | ".join(row_parts))
            
            # Also add as structured table
            text_parts.extend([
                "",
                "=== TABULAR VIEW ===",
                df.to_string(index=False)
            ])
            
            full_text = "\n".join(text_parts)
            
            print(f"✅ Extracted {len(df)} rows from CSV")
            
            return {
                "text": full_text,
                "metadata": metadata,
                "pages": 1
            }
        
        except Exception as e:
            raise Exception(f"Error processing CSV: {str(e)}")
    
    @staticmethod
    def _format_table(table: list) -> str:
        """Format extracted table as readable text"""
        if not table:
            return ""
        
        try:
            df = pd.DataFrame(table[1:], columns=table[0])
            return df.to_string(index=False)
        except Exception:
            return "\n".join([" | ".join(map(str, row)) for row in table])
