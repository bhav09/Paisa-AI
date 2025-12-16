"""
Ollama Local LLM Service
Allows running models locally without API costs
"""
import os
import requests
from typing import Optional, Dict, List


class OllamaService:
    """
    Service for interacting with locally running Ollama models
    Supports: llama3, mistral, phi3, etc.
    """
    
    def __init__(self, base_url: str = None, model: str = None):
        """
        Initialize Ollama service
        
        Args:
            base_url: Ollama server URL (default: http://localhost:11434)
            model: Model to use (default: llama3)
        """
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.model = model or os.getenv("OLLAMA_MODEL", "llama3")
        self._available = None
    
    def is_available(self) -> bool:
        """Check if Ollama is running and accessible"""
        if self._available is not None:
            return self._available
        
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=2)
            self._available = response.status_code == 200
            return self._available
        except:
            self._available = False
            return False
    
    def list_models(self) -> List[str]:
        """List available models in Ollama"""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            if response.status_code == 200:
                data = response.json()
                return [m.get("name", "") for m in data.get("models", [])]
        except:
            pass
        return []
    
    def query(
        self,
        query: str,
        context: str,
        enable_thinking: bool = True,
        reasoning_budget: Optional[int] = None,
        stream: bool = False
    ) -> Dict[str, str]:
        """
        Query the local Ollama model
        
        Args:
            query: User's question
            context: Document context
            enable_thinking: Enable chain-of-thought (simulated via prompt)
            reasoning_budget: Not used for Ollama
            stream: Whether to stream response
        
        Returns:
            Dictionary with 'answer' and optionally 'reasoning'
        """
        # Build prompt
        system_prompt = """You are a financial analysis assistant. Answer questions about the user's financial transactions accurately and concisely.

Rules:
- Be precise with amounts (use ₹ symbol)
- Include dates when relevant
- Give direct answers, not vague responses
- If you can't find information, say so clearly"""

        if enable_thinking:
            user_prompt = f"""Financial Data:
{context[:8000]}

Question: {query}

Think step by step, then provide a clear answer."""
        else:
            user_prompt = f"""Financial Data:
{context[:8000]}

Question: {query}

Answer directly and concisely."""

        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": f"System: {system_prompt}\n\nUser: {user_prompt}",
                    "stream": False,
                    "options": {
                        "temperature": 0.3 if not enable_thinking else 0.7,
                        "num_predict": 2048,
                    }
                },
                timeout=120
            )
            
            if response.status_code == 200:
                data = response.json()
                answer = data.get("response", "")
                
                # Try to separate reasoning from answer
                reasoning = None
                if "Answer:" in answer:
                    parts = answer.split("Answer:", 1)
                    reasoning = parts[0].strip()
                    answer = parts[1].strip()
                
                return {
                    "answer": answer,
                    "reasoning": reasoning
                }
            else:
                return {"answer": f"Ollama error: {response.status_code}"}
                
        except requests.exceptions.ConnectionError:
            return {"answer": "Error: Ollama is not running. Please start Ollama first."}
        except Exception as e:
            return {"answer": f"Error: {str(e)}"}

    def query_stream(
        self,
        query: str,
        context: str,
        enable_thinking: bool = True
    ):
        """Stream response from Ollama with reasoning filtration"""
        
        system_prompt = """You are a restricted financial assistant.
RULES:
1. Answer ONLY using the provided financial data.
2. If the answer is not in the context, say "I cannot find this information."
3. Do NOT output internal thoughts, reasoning, or <think> tags. Just the final answer.
4. Do not hallucinate transactions."""

        user_prompt = f"""Data:
{context[:8000]}

Question: {query}"""

        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "stream": True,
                    "options": {
                        "temperature": 0.3,
                    }
                },
                stream=True,
                timeout=120
            )
            
            # Simple state machine for filtering <think> blocks
            in_think_block = False
            
            for line in response.iter_lines():
                if line:
                    import json
                    try:
                        data = json.loads(line)
                        if 'message' in data and 'content' in data['message']:
                            content = data['message']['content']
                            
                            # Filter <think> tags
                            if '<think>' in content:
                                in_think_block = True
                                content = content.split('<think>')[0]
                            
                            if '</think>' in content:
                                in_think_block = False
                                content = content.split('</think>')[-1]
                            
                            if in_think_block:
                                continue
                                
                            if content:
                                yield content
                    except:
                        pass
                        
        except Exception as e:
            yield f"Error: {str(e)}"
    
    def extract_transactions(self, context: str) -> str:
        """Use local model to extract transactions"""
        prompt = """Extract ALL financial transactions from this data.
Return a JSON array with each transaction having: description, amount, date, type (debit/credit).
Example: [{"description": "Swiggy", "amount": 450, "date": "Dec 13, 2025", "type": "debit"}]
Return [] if no transactions found.

Data:
""" + context[:6000]
        
        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0.1, "num_predict": 4096}
                },
                timeout=120
            )
            
            if response.status_code == 200:
                return response.json().get("response", "[]")
        except:
            pass
        
        return "[]"


def check_ollama_available() -> bool:
    """Quick check if Ollama is running"""
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=2)
        return response.status_code == 200
    except:
        return False

