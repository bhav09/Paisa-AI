"""
Transaction Categorization Service for INR financial data
Fixed 8 categories with Individual Payments support
"""
import re
from typing import Dict, List


class TransactionCategorizer:
    """
    Categorizes financial transactions into exactly 8 categories
    """
    
    # Fixed 8 categories
    CATEGORIES = [
        "individual_payments",  # Payments to individuals/persons
        "grocery_food",         # Food, groceries, restaurants
        "investments",          # Stocks, mutual funds, trading
        "travel",               # Transport, travel, fuel
        "utilities",            # Bills, recharge, subscriptions
        "shopping",             # E-commerce, retail
        "healthcare",           # Medical, pharmacy, insurance
        "miscellaneous",        # Everything else
    ]
    
    CATEGORY_DISPLAY_NAMES = {
        "individual_payments": "Individual Payments",
        "grocery_food": "Grocery & Food",
        "investments": "Investments",
        "travel": "Travel & Transport",
        "utilities": "Utilities & Bills",
        "shopping": "Shopping",
        "healthcare": "Healthcare",
        "miscellaneous": "Miscellaneous",
    }
    
    # Keywords for each category (lowercase)
    CATEGORY_KEYWORDS = {
        "grocery_food": [
            "swiggy", "zomato", "blinkit", "zepto", "bigbasket", "dmart",
            "grocery", "food", "restaurant", "cafe", "bakery", "supermarket",
            "instamart", "dunzo", "burger", "pizza", "kfc", "mcdonalds",
            "dominos", "starbucks", "eatclub", "box8", "faasos", "behrouz",
            "california burrito", "udupi", "kenko", "coconut", "fresh",
            "meal", "kitchen", "biryani", "chinese", "italian", "south indian"
        ],
        "investments": [
            "mutual fund", "sip", "stocks", "shares", "zerodha", "groww",
            "upstox", "investment", "equity", "demat", "trading", "nse", "bse",
            "securities", "clearing", "indianclearingcorporation", "etf",
            "portfolio", "fd", "fixed deposit", "ppf", "nps", "gold",
            "crypto", "bitcoin", "binance", "wazirx", "coin"
        ],
        "travel": [
            "uber", "ola", "rapido", "metro", "train", "flight", "bus",
            "irctc", "makemytrip", "goibibo", "airbnb", "oyo", "hotel",
            "booking", "travel", "cab", "taxi", "petrol", "fuel", "parking",
            "toll", "airline", "indigo", "spicejet", "vistara", "redbus"
        ],
        "utilities": [
            "electricity", "water", "gas", "lpg", "internet", "broadband",
            "mobile", "recharge", "airtel", "jio", "vi", "vodafone", "bsnl",
            "bill", "maintenance", "google", "apple", "microsoft", "adobe",
            "netflix", "prime", "hotstar", "spotify", "youtube", "subscription",
            "digital services", "premium", "membership"
        ],
        "shopping": [
            "amazon", "flipkart", "myntra", "ajio", "nykaa", "meesho",
            "shopping", "mall", "clothing", "electronics", "furniture",
            "decor", "appliances", "gadgets", "fashion", "shoes", "accessories",
            "apparel", "mobiles", "crystal", "enterprise", "store", "mart"
        ],
        "healthcare": [
            "hospital", "doctor", "clinic", "pharmacy", "medicine", "medical",
            "health", "insurance", "apollo", "max", "fortis", "netmeds",
            "pharmeasy", "1mg", "lab", "diagnostic", "dental", "eye", "care"
        ],
    }
    
    # Common Indian names for individual detection
    INDIAN_NAMES = [
        "raj", "kumar", "singh", "sharma", "gupta", "verma", "anil", "sunil",
        "rahul", "amit", "vijay", "sanjay", "ravi", "suresh", "ramesh", "mahesh",
        "priya", "riya", "neha", "pooja", "sneha", "divya", "shreya", "ananya",
        "himanshu", "imran", "khan", "mahadeva", "prasad", "john", "mary",
        "jenifer", "bapan", "chandra", "saha", "kabir", "hussain", "devappa",
        "aynul", "hoque", "jegadeesh", "mohankumar", "raghu", "sai", "hansh"
    ]
    
    def _is_individual(self, description: str) -> bool:
        """Quick check if payment is to an individual"""
        if not description:
            return False
        
        desc_lower = description.lower()
        
        # Check if any company keyword exists - if yes, not individual
        for keywords in self.CATEGORY_KEYWORDS.values():
            for kw in keywords:
                if kw in desc_lower:
                    return False
        
        # Check for individual name patterns
        for name in self.INDIAN_NAMES:
            if name in desc_lower:
                return True
        
        # Check for person name pattern (2-3 capitalized words, no company suffix)
        words = description.strip().split()
        if 1 <= len(words) <= 4:
            company_words = ['ltd', 'pvt', 'private', 'limited', 'inc', 'llp', 
                           'services', 'solutions', 'enterprise', 'mart', 'store']
            if not any(cw in desc_lower for cw in company_words):
                # All words capitalized = likely a person name
                if all(w[0].isupper() for w in words if w and len(w) > 1):
                    return True
        
        return False
    
    def categorize(self, description: str) -> str:
        """Categorize a transaction into one of 8 categories"""
        if not description:
            return "miscellaneous"
        
        # Check individual first
        if self._is_individual(description):
            return "individual_payments"
        
        desc_lower = description.lower()
        
        # Check each category's keywords
        for category, keywords in self.CATEGORY_KEYWORDS.items():
            for kw in keywords:
                if kw in desc_lower:
                    return category
        
        # Default to miscellaneous
        return "miscellaneous"
    
    def analyze_transactions(self, transactions: List[Dict]) -> Dict:
        """Analyze transactions into exactly 8 categories"""
        
        # Initialize all 8 categories
        totals = {cat: 0.0 for cat in self.CATEGORIES}
        counts = {cat: 0 for cat in self.CATEGORIES}
        txn_lists = {cat: [] for cat in self.CATEGORIES}
        
        total_spent = 0.0
        
        for txn in transactions:
            desc = txn.get("description") or txn.get("narration") or ""
            amount = txn.get("amount") or txn.get("debit") or 0
            
            # Convert amount
            if isinstance(amount, str):
                amount = float(re.sub(r'[^\d.]', '', amount) or 0)
            
            if amount <= 0:
                continue
            
            # Categorize
            cat = self.categorize(desc)
            
            totals[cat] += amount
            counts[cat] += 1
            txn_lists[cat].append({
                "description": desc[:100],
                "amount": amount,
                "date": txn.get("date", ""),
                "type": txn.get("type", "debit")
            })
            total_spent += amount
        
        # Build exactly 8 categories response
        categories = []
        for cat in self.CATEGORIES:
            pct = (totals[cat] / total_spent * 100) if total_spent > 0 else 0
            
            # Sort transactions by amount desc
            sorted_txns = sorted(txn_lists[cat], key=lambda x: x["amount"], reverse=True)
            
            categories.append({
                "id": cat,
                "name": self.CATEGORY_DISPLAY_NAMES[cat],
                "total": round(totals[cat], 2),
                "percentage": round(pct, 1),
                "transaction_count": counts[cat],
                "transactions": sorted_txns[:10]
            })
        
        # Sort by total desc for display
        categories.sort(key=lambda x: x["total"], reverse=True)
        
        # Generate insights
        insights = self._generate_insights(totals, total_spent, sum(counts.values()))
        
        return {
            "summary": {
                "total_expenditure": round(total_spent, 2),
                "total_transactions": sum(counts.values()),
                "average_transaction": round(total_spent / max(sum(counts.values()), 1), 2),
                "currency": "INR"
            },
            "categories": categories,
            "insights": insights
        }
    
    def _generate_insights(self, totals: Dict, total: float, count: int) -> List[str]:
        """Generate quick insights"""
        if total == 0:
            return ["No transactions to analyze"]
        
        insights = []
        
        # Top category
        top = max(totals.items(), key=lambda x: x[1])
        if top[1] > 0:
            pct = (top[1] / total) * 100
            name = self.CATEGORY_DISPLAY_NAMES.get(top[0], top[0])
            insights.append(f"Highest: {name} - ₹{top[1]:,.0f} ({pct:.0f}%)")
        
        # Individual payments
        if totals["individual_payments"] > 0:
            pct = (totals["individual_payments"] / total) * 100
            insights.append(f"Individual payments: ₹{totals['individual_payments']:,.0f} ({pct:.0f}%)")
        
        # Investments
        if totals["investments"] > 0:
            pct = (totals["investments"] / total) * 100
            insights.append(f"Investments: ₹{totals['investments']:,.0f} ({pct:.0f}%)")
        
        # Average
        insights.append(f"Average transaction: ₹{total/max(count,1):,.0f}")
        
        return insights
