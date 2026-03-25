from __future__ import annotations


def parse_node_id(typed: str) -> tuple[str, str]:
    if ":" not in typed:
        raise ValueError("invalid typed id")
    kind, rest = typed.split(":", 1)
    if not kind or not rest:
        raise ValueError("invalid typed id")
    return kind, rest


def compose_node_id(kind: str, raw_id: str) -> str:
    return f"{kind}:{raw_id}"
