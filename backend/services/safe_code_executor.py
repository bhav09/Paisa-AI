"""
Safe code execution for table-based Q&A.

We let a model generate a *restricted* Python snippet that operates on a provided pandas DataFrame
and a small set of safe helper functions. The snippet is parsed and validated via AST before exec.

Security model:
- No imports, no filesystem, no network, no attribute access starting with "_"
- No loops, no function/class defs, no with/try/raise
- Only a small allowlist of names and safe builtins
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any, Dict, Optional


class UnsafeCodeError(Exception):
    pass


ALLOWED_BUILTINS = {
    "len": len,
    "min": min,
    "max": max,
    "sum": sum,
    "sorted": sorted,
    "round": round,
    "str": str,
    # Common harmless helpers that LLM-generated code may use
    "int": int,
    "float": float,
    "abs": abs,
}


DISALLOWED_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.With,
    ast.Try,
    ast.Raise,
    ast.Lambda,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
    ast.While,
    ast.For,
    ast.AsyncFor,
    ast.Global,
    ast.Nonlocal,
    ast.Delete,
    ast.Await,
    ast.Yield,
    ast.YieldFrom,
)


@dataclass
class ExecResult:
    final_answer: str
    generated_code: str
    error: Optional[str] = None


def _strip_code_fences(s: str) -> str:
    s = (s or "").strip()
    if s.startswith("```"):
        s = s.split("```", 2)[1] if "```" in s else s
        # remove optional language line
        s = s.lstrip()
        if s.startswith("python"):
            s = s.split("\n", 1)[1] if "\n" in s else ""
        if "```" in s:
            s = s.split("```", 1)[0]
    return s.strip()


def validate_code(code: str, allowed_names: set[str]) -> None:
    code = code.strip()
    if len(code) > 4000:
        raise UnsafeCodeError("Generated code too long.")

    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as e:
        raise UnsafeCodeError(f"Invalid python syntax: {e.msg}") from e

    # Allow locally assigned variable names (e.g., d, row) in addition to the global allowlist.
    local_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    local_names.add(t.id)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name):
                local_names.add(node.target.id)
        elif isinstance(node, ast.comprehension):
            # Allow comprehension target variables like `m` in `[... for m in ...]`
            tgt = node.target
            if isinstance(tgt, ast.Name):
                local_names.add(tgt.id)
            elif isinstance(tgt, (ast.Tuple, ast.List)):
                for elt in tgt.elts:
                    if isinstance(elt, ast.Name):
                        local_names.add(elt.id)

    for node in ast.walk(tree):
        if isinstance(node, DISALLOWED_NODES):
            raise UnsafeCodeError(f"Disallowed construct: {type(node).__name__}")

        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_"):
                raise UnsafeCodeError("Disallowed private attribute access.")

        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load) and node.id not in allowed_names and node.id not in local_names:
                raise UnsafeCodeError(f"Use of unknown name: {node.id}")

        if isinstance(node, ast.Call):
            # Disallow calling dunder names via attribute chains like obj.__getattribute__
            if isinstance(node.func, ast.Attribute) and node.func.attr.startswith("_"):
                raise UnsafeCodeError("Disallowed call to private attribute.")


def _uses_dataframe_or_tools(code: str) -> bool:
    """
    Reject code that fabricates answers without referencing df/tools at all.
    We consider it “uses data” if it references `df` OR calls any `tools.*` attribute.
    """
    try:
        tree = ast.parse(code, mode="exec")
    except Exception:
        return False

    saw_df = False
    saw_tools_call = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "df":
            saw_df = True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "tools":
                saw_tools_call = True

    return saw_df or saw_tools_call


def exec_generated_code(code: str, *, df, tools) -> ExecResult:
    code = _strip_code_fences(code)
    if not code:
        return ExecResult(final_answer="I don't know.", generated_code="")

    # force users to set final_answer
    if "final_answer" not in code:
        code = code + "\n\nfinal_answer = str(result)\n" if "result" in code else code + "\n\nfinal_answer = ''\n"

    allowed_names = {"df", "tools", "final_answer", "result"} | set(ALLOWED_BUILTINS.keys())
    try:
        validate_code(code, allowed_names=allowed_names)
    except UnsafeCodeError as e:
        return ExecResult(
            final_answer="I don't know.",
            generated_code=code,
            error=str(e),
        )

    if not _uses_dataframe_or_tools(code):
        return ExecResult(
            final_answer="I don't know.",
            generated_code=code,
            error="Generated code did not reference df/tools.",
        )

    env: Dict[str, Any] = {"df": df, "tools": tools}
    exec_globals = {"__builtins__": ALLOWED_BUILTINS}
    exec_locals = env

    try:
        exec(code, exec_globals, exec_locals)
        final_answer = str(exec_locals.get("final_answer") or "").strip()
        if not final_answer:
            final_answer = "I don't know."
        return ExecResult(final_answer=final_answer, generated_code=code)
    except Exception as e:
        return ExecResult(
            final_answer="I don't know.",
            generated_code=code,
            error=str(e),
        )


