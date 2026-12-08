"""Unified number formatting. All money in DB is 백만원 (KRW million)."""


def is_na(v) -> bool:
    return v is None or (isinstance(v, float) and v != v)


def krw(v_million, digits=1) -> str:
    """백만원 → compact KRW: ₩553.5B / ₩920.0M / ₩1.2T"""
    if is_na(v_million):
        return "—"
    v = float(v_million)
    sign = "-" if v < 0 else ""
    a = abs(v)
    if a >= 1_000_000:
        return f"{sign}₩{a / 1_000_000:,.{digits}f}T"
    if a >= 1_000:
        return f"{sign}₩{a / 1_000:,.{digits}f}B"
    return f"{sign}₩{a:,.0f}M"


def eok(v_million) -> str:
    """백만원 → 억원 (Korean reporting unit)"""
    return "—" if is_na(v_million) else f"{float(v_million) / 100:,.0f}억원"


def num(v, digits=0) -> str:
    return "—" if is_na(v) else f"{float(v):,.{digits}f}"


def pct(v, digits=1, signed=False) -> str:
    if is_na(v):
        return "—"
    return f"{float(v):+.{digits}f}%" if signed else f"{float(v):.{digits}f}%"
