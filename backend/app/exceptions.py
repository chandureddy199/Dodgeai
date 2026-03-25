"""API-facing validation errors with stable codes (logs + clients)."""


class IntentValidationError(Exception):
    """Intent failed JSON schema, Pydantic, or semantic rules."""

    def __init__(self, code: str, reason: str) -> None:
        self.code = code
        self.reason = reason
        super().__init__(f"{code}: {reason}")
