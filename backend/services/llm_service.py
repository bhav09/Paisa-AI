"""
NVIDIA Nemotron Nano V3 LLM Service
Based on the example notebook provided
"""
import os
from openai import OpenAI
from typing import Optional, Dict
import re


class NemotronService:
    """
    Service for interacting with NVIDIA Nemotron Nano V3
    """
    
    def __init__(self):
        """Initialize the OpenAI client with NVIDIA NGC API"""
        self.api_key = os.getenv("NGC_API_KEY")
        if not self.api_key:
            raise ValueError(
                "NGC_API_KEY environment variable not set. "
                "Please set it with your NVIDIA NGC API key."
            )
        
        self.client = OpenAI(
            base_url="https://integrate.api.nvidia.com/v1",
            api_key=self.api_key
        )
        
        self.model = "private/nvidia/nemotron-nano-3-30b-a3b"
    
    def query(
        self,
        query: str,
        context: str,
        enable_thinking: bool = True,
        reasoning_budget: Optional[int] = None,
        stream: bool = False
    ) -> Dict[str, str]:
        """
        Query the LLM with financial document context
        
        Args:
            query: User's question
            context: Document context to provide to the LLM
            enable_thinking: Enable reasoning mode (default: True)
            reasoning_budget: Optional token budget for reasoning
            stream: Whether to stream the response
        
        Returns:
            Dictionary with 'answer' and optionally 'reasoning'
        """
        # Strict system prompt (grounded answering only)
        system_prompt = """You are a restricted financial analysis assistant.
RULES:
1. Answer ONLY using the provided context from the user's uploaded documents.
2. If the answer is not in the context, say: "I cannot find this information in your documents."
3. Do NOT invent transactions, totals, or dates.
4. Be precise with ₹ amounts and dates. If needed, show a short calculation.
5. Keep the answer concise and factual."""

        # Build user message with context
        user_message = f"""Context from the user's uploaded documents (the ONLY source of truth):

{context}

---

Question: {query}

Please answer the question based on the provided context."""

        # Prepare extra body parameters
        extra_body = {
            "chat_template_kwargs": {
                "enable_thinking": enable_thinking
            }
        }
        
        if reasoning_budget is not None:
            extra_body["chat_template_kwargs"]["reasoning_budget"] = reasoning_budget
        
        # Set temperature based on thinking mode (as per notebook recommendations)
        temperature = 1.0 if enable_thinking else 0.0
        top_p = 0.95 if enable_thinking else 1.0
        
        try:
            if stream:
                return self._stream_query(
                    system_prompt, user_message, extra_body, temperature, top_p
                )
            else:
                return self._non_stream_query(
                    system_prompt, user_message, extra_body, temperature, top_p
                )
        except Exception as e:
            raise Exception(f"Error querying Nemotron model: {str(e)}")

    def generate_code(
        self,
        *,
        question: str,
        df_schema: str,
        df_head_csv: str,
        data_dictionary_json: str = "",
        enable_thinking: bool = False,
        reasoning_budget: Optional[int] = None,
        max_tokens: int = 768,
    ) -> str:
        """
        Generate a restricted Python snippet to answer the user's question by computing over `df`.
        The returned string MUST be Python code only and MUST set `final_answer` (string).
        """
        # Keep the prompt extremely strict to reduce non-code output.
        system_prompt = """You are a Python code generator.
You MUST output ONLY valid Python code (no markdown, no explanations).

You are given:
- `df`: a pandas DataFrame containing the user's canonical transaction table
- `tools`: safe helper functions operating on df

Hard rules (security + sandbox constraints):
- No imports.
- No filesystem or network access.
- No function/class definitions.
- No loops (for/while) and no try/except.
- Do not access private attributes (anything starting with _).
- Use only vectorized pandas operations on df (filter, groupby, sort_values, sum, mean, min/max) and/or tools.* helpers.
- Always set `final_answer` to a human-readable string.
- If the question cannot be computed from df columns, set `final_answer = \"I don't know.\"`.

Thinking (important):
- You MAY think step-by-step internally to plan the computation, but you MUST NOT output your chain-of-thought.
- Output ONLY the final Python code.

Answer style rules:
- Be conversational and direct (like a helpful finance assistant).
- When it helps, include up to 3 example transactions with date + transaction_id using: `tools.examples(d, max_rows=3)`
  where `d` is your filtered dataframe for the relevant subset.

Tips for time-based questions:
- For “month-wise / monthly / by month” spend, prefer calling `tools.monthly_spend_for_entity(df, entity, txn_type='Debit')`
  and format the dict into lines.

Tips for anomaly / “unusual” questions:
- If the user asks about “unusual amounts”, “new payees”, or “never paid in early months”, prefer:
  `final_answer = tools.unusual_new_payees_report(df, early_months=2, top_n=5, txn_type='Debit')`

Tips for weekday / “what days” questions:
- If the user asks “what days do I pay <entity>?” / “day of week” / “weekday pattern”, prefer:
  `final_answer = tools.weekday_report_for_entity(df, entity, txn_type='Debit', top_n=3)`
"""

        # Provide schema and a small preview so the model can infer column names and values.
        # Keep preview short to reduce tokens.
        df_head_csv = (df_head_csv or "")[:6000]
        df_schema = (df_schema or "")[:2000]
        data_dictionary_json = (data_dictionary_json or "")[:8000]
        user_message = f"""DATA_DICTIONARY_JSON (column descriptions; use this to pick columns correctly):
{data_dictionary_json}

DF_SCHEMA:
{df_schema}

DF_HEAD_CSV (preview, not full data):
{df_head_csv}

QUESTION:
{question}
"""

        extra_body = {"chat_template_kwargs": {"enable_thinking": bool(enable_thinking)}}
        if reasoning_budget is not None:
            extra_body["chat_template_kwargs"]["reasoning_budget"] = reasoning_budget

        completion = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            extra_body=extra_body,
            temperature=0.0,
            top_p=1.0,
            max_tokens=int(max_tokens),
            stream=False,
        )

        raw = (completion.choices[0].message.content or "").strip()
        # Strip code fences if the model returns them anyway.
        if raw.startswith("```"):
            parts = raw.split("```")
            if len(parts) >= 2:
                raw = parts[1]
            raw = re.sub(r"^\s*python\s*\n", "", raw, flags=re.IGNORECASE).strip()
        return raw.strip()
    
    def _non_stream_query(
        self, system_prompt: str, user_message: str,
        extra_body: dict, temperature: float, top_p: float,
        max_tokens: int = 8192
    ) -> Dict[str, str]:
        """Non-streaming query"""
        completion = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message}
            ],
            extra_body=extra_body,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
            frequency_penalty=1.0,
            stream=False
        )
        
        result = {
            "answer": completion.choices[0].message.content.replace("**","")
        }
        
        # Check if reasoning content is available
        if hasattr(completion.choices[0].message, 'reasoning_content'):
            result["reasoning"] = completion.choices[0].message.reasoning_content
        
        return result
    
    def query_stream(
        self,
        query: str,
        context: str,
        enable_thinking: bool = True,
        reasoning_budget: Optional[int] = None
    ):
        """
        Stream response from the LLM
        Yields chunks of the answer
        """
        # Strict system prompt
        system_prompt = """You are a restricted financial analysis assistant.
RULES:
1. Answer ONLY using the provided financial data.
2. If the answer is not in the context, say "I cannot find this information in your documents."
3. Do NOT output internal thoughts or reasoning in the answer text.
4. Be precise with numbers and dates."""

        user_message = f"""Context:
{context}

Question: {query}

Answer based ONLY on the context above."""

        # Prepare extra body parameters
        extra_body = {
            "chat_template_kwargs": {
                "enable_thinking": enable_thinking
            }
        }
        
        if reasoning_budget is not None:
            extra_body["chat_template_kwargs"]["reasoning_budget"] = reasoning_budget
        
        temperature = 0.5 if enable_thinking else 0.0
        top_p = 0.95 if enable_thinking else 1.0
        
        try:
            completion = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                extra_body=extra_body,
                temperature=temperature,
                top_p=top_p,
                max_tokens=2048,
                stream=True
            )
            
            for chunk in completion:
                delta = chunk.choices[0].delta
                
                # Check for content
                if delta.content:
                    yield delta.content.replace("**", "")
                    
        except Exception as e:
            yield f"Error: {str(e)}"

