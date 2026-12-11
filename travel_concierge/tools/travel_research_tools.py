"""Travel research tools backed by free public APIs and synthetic catalog data."""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import ValidationError

from travel_concierge.catalog import CITY_COORDINATES, MOCK_FLIGHTS, MOCK_HOTELS
from travel_concierge.observability import trace_external_call
from travel_concierge.schemas import (
    CabinClass,
    CurrencyCode,
    CurrencyConversionRequest,
    FlightSearchRequest,
    HotelSearchRequest,
    WeatherRequest,
)


def get_destination_weather(city: str, days: int = 3) -> dict[str, Any]:
    """Fetches a public multi-day weather forecast for a destination city using Open-Meteo.

    Use this tool whenever the traveler asks about weather, packing or seasonal
    conditions at a destination city.

    Args:
        city: Destination city name (for example, "London", "Munich", "Tokyo").
        days: Number of forecast days to retrieve between 1 and 7 (default 3).

    Returns:
        A dict with "status", "city", "forecast" (daily min/max Celsius and
        precipitation probability) or "error_message" and "recovery_hint" on failure.
    """
    try:
        req = WeatherRequest(city=city, days=days)
    except ValidationError as exc:
        return {
            "status": "error",
            "error_message": f"Invalid weather request: {exc.errors()[0]['msg']}",
            "recovery_hint": "Provide a valid city name and forecast days between 1 and 7.",
        }

    coords = CITY_COORDINATES.get(req.city.strip().lower())
    if not coords:
        supported = ", ".join(c["name"] for c in CITY_COORDINATES.values())
        return {
            "status": "error",
            "error_message": f"City '{req.city}' is not in the supported destination list.",
            "recovery_hint": f"Ask the user to pick one of the supported cities: {supported}.",
        }

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": coords["lat"],
        "longitude": coords["lon"],
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": req.days,
        "timezone": "auto",
    }

    try:
        with trace_external_call("open_meteo.get_forecast", {"city": coords["name"]}):
            response = httpx.get(url, params=params, timeout=8.0)
            response.raise_for_status()
            payload = response.json()
        daily = payload.get("daily", {})
        dates = daily.get("time", [])
        max_temps = daily.get("temperature_2m_max", [])
        min_temps = daily.get("temperature_2m_min", [])
        precip = daily.get("precipitation_probability_max", [])

        forecast = [
            {
                "date": dates[i],
                "temp_min_c": min_temps[i],
                "temp_max_c": max_temps[i],
                "precip_prob_pct": precip[i],
            }
            for i in range(len(dates))
        ]
        return {
            "status": "ok",
            "city": coords["name"],
            "source": "open-meteo.com",
            "forecast": forecast,
        }
    except httpx.HTTPError as exc:
        return {
            "status": "error",
            "error_message": f"Public weather API request failed: {type(exc).__name__}.",
            "recovery_hint": (
                "Inform the user that live weather is temporarily unreachable and continue "
                "planning flights and hotels."
            ),
        }


def convert_currency(
    amount: float,
    from_currency: CurrencyCode,
    to_currency: CurrencyCode = "EUR",
) -> dict[str, Any]:
    """Converts an amount between currencies using the public Frankfurter ECB exchange rate API.

    Use this tool whenever an expense or travel quote needs conversion to EUR
    for policy evaluation or budget reporting.

    Args:
        amount: Positive monetary amount to convert.
        from_currency: Source ISO 4217 currency code (EUR, USD, GBP, CHF, JPY, CAD, AUD).
        to_currency: Target ISO 4217 currency code (default "EUR").

    Returns:
        A dict containing "status", "converted_amount", "rate", "from_currency",
        "to_currency" and "rate_date", or "error_message" and "recovery_hint".
    """
    try:
        req = CurrencyConversionRequest(
            amount=amount,
            from_currency=from_currency,
            to_currency=to_currency,
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_message": f"Invalid currency conversion input: {exc.errors()[0]['msg']}",
            "recovery_hint": (
                "Confirm a positive amount and supported codes: EUR, USD, GBP, CHF, JPY, CAD, AUD."
            ),
        }

    if req.from_currency == req.to_currency:
        return {
            "status": "ok",
            "original_amount": req.amount,
            "from_currency": req.from_currency,
            "to_currency": req.to_currency,
            "converted_amount": round(req.amount, 2),
            "rate": 1.0,
            "source": "identity",
        }

    url = "https://api.frankfurter.app/latest"
    params = {
        "amount": req.amount,
        "from": req.from_currency,
        "to": req.to_currency,
    }
    try:
        with trace_external_call(
            "frankfurter.convert_currency",
            {"from": req.from_currency, "to": req.to_currency},
        ):
            response = httpx.get(url, params=params, timeout=8.0)
            response.raise_for_status()
            payload = response.json()
        converted = float(payload["rates"][req.to_currency])
        return {
            "status": "ok",
            "original_amount": req.amount,
            "from_currency": req.from_currency,
            "to_currency": req.to_currency,
            "converted_amount": round(converted, 2),
            "rate": round(converted / req.amount, 6),
            "rate_date": payload.get("date", "latest"),
            "source": "frankfurter.app",
        }
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        return {
            "status": "error",
            "error_message": f"FX API lookup failed: {type(exc).__name__}.",
            "recovery_hint": (
                "Ask the user to provide an approximate EUR amount or retry conversion shortly."
            ),
        }


def search_mock_flights(
    origin_city: str,
    destination_city: str,
    cabin_class: CabinClass = CabinClass.ECONOMY,
    max_price_eur: float | None = None,
) -> dict[str, Any]:
    """Searches the synthetic flight catalog for flights matching route and cabin class.

    Use this tool to find valid `FLT-xxxx` flight IDs, flight durations and EUR fares
    before running policy validation or booking.

    Args:
        origin_city: Departure city name (for example, "Munich").
        destination_city: Arrival city name (for example, "London").
        cabin_class: Cabin tier ("economy", "premium_economy" or "business").
        max_price_eur: Optional maximum fare filter in EUR.

    Returns:
        A dict with "status", "count" and "flights" (list of matching flight dicts),
        or "error_message" and "recovery_hint" when no flights match.
    """
    try:
        req = FlightSearchRequest(
            origin_city=origin_city,
            destination_city=destination_city,
            cabin_class=cabin_class,
            max_price_eur=max_price_eur,
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_message": f"Invalid flight search parameters: {exc.errors()[0]['msg']}",
            "recovery_hint": "Verify origin_city, destination_city and cabin_class.",
        }

    matches = [
        flight
        for flight in MOCK_FLIGHTS
        if flight["origin"].lower() == req.origin_city.strip().lower()
        and flight["destination"].lower() == req.destination_city.strip().lower()
        and flight["cabin_class"] == req.cabin_class.value
        and (req.max_price_eur is None or flight["price_eur"] <= req.max_price_eur)
    ]

    if not matches:
        return {
            "status": "error",
            "error_message": (
                f"No {req.cabin_class.value} flights found from {req.origin_city} "
                f"to {req.destination_city}."
            ),
            "recovery_hint": (
                "Try removing max_price_eur, switching cabin_class to 'economy' or checking "
                "available routes (Munich -> London/Zurich/New York/Tokyo, London -> Paris)."
            ),
        }

    return {"status": "ok", "count": len(matches), "flights": matches}


def search_mock_hotels(
    city: str,
    nights: int = 2,
    max_nightly_rate_eur: float | None = None,
) -> dict[str, Any]:
    """Searches the synthetic hotel catalog for accommodations in a target city.

    Use this tool to retrieve valid `HTL-xxxx` hotel IDs, nightly EUR rates and
    estimated stay totals before validating travel policy or booking.

    Args:
        city: Destination city name (for example, "London", "Zurich").
        nights: Number of nights for the stay between 1 and 30 (default 2).
        max_nightly_rate_eur: Optional maximum nightly rate cap in EUR.

    Returns:
        A dict with "status", "count" and "hotels" (each with estimated total_eur),
        or "error_message" and "recovery_hint" if none match.
    """
    try:
        req = HotelSearchRequest(
            city=city,
            nights=nights,
            max_nightly_rate_eur=max_nightly_rate_eur,
        )
    except ValidationError as exc:
        return {
            "status": "error",
            "error_message": f"Invalid hotel search parameters: {exc.errors()[0]['msg']}",
            "recovery_hint": "Check city name and ensure nights is between 1 and 30.",
        }

    matches = []
    for hotel in MOCK_HOTELS:
        if hotel["city"].lower() != req.city.strip().lower():
            continue
        if req.max_nightly_rate_eur is not None and hotel["nightly_rate_eur"] > req.max_nightly_rate_eur:
            continue
        item = dict(hotel)
        item["nights"] = req.nights
        item["total_eur"] = round(hotel["nightly_rate_eur"] * req.nights, 2)
        matches.append(item)

    if not matches:
        return {
            "status": "error",
            "error_message": f"No hotels found in {req.city} matching your rate filter.",
            "recovery_hint": (
                "Relax max_nightly_rate_eur or choose a supported city "
                "(London, Zurich, New York, Paris, Tokyo)."
            ),
        }

    return {"status": "ok", "count": len(matches), "hotels": matches}
