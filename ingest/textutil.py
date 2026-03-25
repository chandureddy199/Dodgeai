from __future__ import annotations


def norm_line(value: str | None) -> str:
    """Align SAP line keys like '000010' with order line '10'."""
    if value is None:
        return ""
    s = str(value).strip()
    if not s:
        return ""
    if s.isdigit():
        return str(int(s))
    return s


def parse_decimal(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None
