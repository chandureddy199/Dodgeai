"""Compose typed graph node IDs for API responses (highlights, cross-links)."""

from __future__ import annotations

from typing import Optional

from app.services.nodeid import compose_node_id


def product(pid: Optional[str]) -> Optional[str]:
    return compose_node_id("product", pid) if pid else None


def customer(cid: Optional[str]) -> Optional[str]:
    return compose_node_id("customer", cid) if cid else None


def order(oid: Optional[str]) -> Optional[str]:
    return compose_node_id("order", oid) if oid else None


def delivery(did: Optional[str]) -> Optional[str]:
    return compose_node_id("delivery", did) if did else None


def invoice(iid: Optional[str]) -> Optional[str]:
    return compose_node_id("invoice", iid) if iid else None


def payment(company: str, fiscal_year: str, accounting_document: str) -> str:
    return compose_node_id("payment", f"{company}|{fiscal_year}|{accounting_document}")
