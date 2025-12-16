"""
Services package.

Keep this module import-light: importing `services.*` should not eagerly import heavy optional
dependencies (e.g., pandas/openai) or require environment variables.
Import concrete services directly from their modules, e.g.:
`from services.llm_service import NemotronService`.
"""

__all__ = []

