from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class EntityRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["order", "delivery", "invoice", "payment", "customer", "product"]
    id: str = Field(min_length=1, max_length=256)


class QueryIntent(BaseModel):
    """Validated by JSON Schema + Pydantic; execution is whitelist-only."""

    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    intent: Literal[
        "aggregate.top_products_by_billing",
        "aggregate.top_customers_by_revenue",
        "trace.document_flow",
        "anomaly.broken_flows",
    ]
    entity: Optional[EntityRef] = None
    filters: dict[str, Any] = Field(default_factory=dict)
    metrics: list[str] = Field(default_factory=list)
    limit: int = Field(ge=1, le=500)


class NaturalLanguageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)
