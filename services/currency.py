"""Currency conversion. Base unit in DB: 백만원 (KRW million). Rates are user-entered KRW per 1 unit."""
from __future__ import annotations

import pandas as pd


class FxError(ValueError):
    pass


def rate_table(fx: pd.DataFrame) -> dict:
    t = {"KRW": 1.0}
    if fx is not None and len(fx):
        t.update(dict(zip(fx.currency, fx.krw_per_unit.astype(float))))
    return t


def from_krw_million(amount_million, currency: str, rates: dict):
    """백만원 → 대상 통화 백만 단위 (예: USD million). 환율 미등록 시 FxError."""
    if amount_million is None or (isinstance(amount_million, float) and amount_million != amount_million):
        return None
    if currency not in rates:
        raise FxError(f"{currency} 환율이 등록되지 않았습니다.")
    r = rates[currency]
    if r <= 0:
        raise FxError("환율은 0보다 커야 합니다.")
    return float(amount_million) / r


def to_krw_million(amount_million_local, currency: str, rates: dict):
    if currency not in rates:
        raise FxError(f"{currency} 환율이 등록되지 않았습니다.")
    return float(amount_million_local) * rates[currency]


SYMBOL = {"KRW": "₩", "USD": "$", "EUR": "€", "PLN": "zł", "SGD": "S$", "JPY": "¥", "GBP": "£", "CNY": "¥"}


def fmt(amount_million, currency: str) -> str:
    if amount_million is None:
        return "—"
    s = SYMBOL.get(currency, currency + " ")
    a = abs(amount_million)
    sign = "-" if amount_million < 0 else ""
    if a >= 1000:
        return f"{sign}{s}{a / 1000:,.2f}B"
    return f"{sign}{s}{a:,.1f}M"
