"""Reference exchange rates from the Frankfurter API."""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from math import isfinite
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


API_BASE_URL = "https://api.frankfurter.dev/v2"


@dataclass(frozen=True)
class ExchangeRate:
    """A dated reference rate: quote-currency units per one base-currency unit."""

    base_currency: str
    quote_currency: str
    rate: float
    rate_date: date | None
    fetched_at: datetime
    source: str = "Frankfurter"


def get_exchange_rate(
    base_currency: str,
    quote_currency: str,
    *,
    timeout: float = 10.0,
) -> ExchangeRate:
    """Fetch a dated reference rate from Frankfurter.

    The returned rate is the number of quote-currency units for one unit
    of base_currency. Rates are reference rates, not live trading bid/ask
    prices. The API's observation date is preserved separately from the
    local UTC retrieval timestamp.
    """
    if not isinstance(base_currency, str) or not base_currency.strip():
        raise ValueError("base_currency must be a non-empty currency code")
    if not isinstance(quote_currency, str) or not quote_currency.strip():
        raise ValueError("quote_currency must be a non-empty currency code")

    base = base_currency.strip().upper()
    quote = quote_currency.strip().upper()
    for name, code in (("base_currency", base), ("quote_currency", quote)):
        if len(code) != 3 or not code.isascii() or not code.isalpha():
            raise ValueError(f"{name} must be a three-letter ASCII currency code")

    try:
        request_timeout = float(timeout)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("timeout must be a positive finite number") from exc
    if not isfinite(request_timeout) or request_timeout <= 0:
        raise ValueError("timeout must be a positive finite number")

    if base == quote:
        now = datetime.now(timezone.utc)
        return ExchangeRate(
            base_currency=base,
            quote_currency=quote,
            rate=1.0,
            rate_date=None,
            fetched_at=now,
            source="Identity (no external rate)",
        )

    url = f"{API_BASE_URL}/rate/{base.lower()}/{quote.lower()}"
    request = Request(url, headers={"Accept": "application/json"})

    try:
        with urlopen(request, timeout=request_timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"could not retrieve exchange rate: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("exchange-rate provider returned invalid JSON") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("exchange-rate provider returned an unexpected response")

    try:
        raw_base = payload["base"]
        raw_quote = payload["quote"]
        raw_rate = payload["rate"]
        raw_date = payload["date"]
        if not isinstance(raw_base, str) or not isinstance(raw_quote, str):
            raise TypeError("currency codes must be strings")
        if isinstance(raw_rate, bool) or not isinstance(raw_rate, (int, float)):
            raise TypeError("rate must be a JSON number")
        if not isinstance(raw_date, str):
            raise TypeError("date must be a string")
        returned_base = raw_base.upper()
        returned_quote = raw_quote.upper()
        rate = float(raw_rate)
        rate_date = date.fromisoformat(raw_date)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise RuntimeError("exchange-rate provider response is missing valid rate data or contains an invalid rate") from exc

    if returned_base != base or returned_quote != quote:
        raise RuntimeError("exchange-rate provider returned a different currency pair")
    if not isfinite(rate) or rate <= 0:
        raise RuntimeError("exchange-rate provider returned an invalid rate")

    return ExchangeRate(
        base_currency=base,
        quote_currency=quote,
        rate=rate,
        rate_date=rate_date,
        fetched_at=datetime.now(timezone.utc),
    )
