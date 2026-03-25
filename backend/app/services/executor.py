"""Compatibility shim — logic lives in query_dispatch + query_handlers."""

from app.services.query_dispatch import execute_intent

# Legacy name used in early modules
run_intent = execute_intent

__all__ = ["execute_intent", "run_intent"]
