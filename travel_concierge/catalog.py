"""100% synthetic flights, hotels, city coordinates and travel policy data.

Contains zero Google-internal or customer data. Safe for public repositories.
"""

from __future__ import annotations

from typing import Any

CITY_COORDINATES: dict[str, dict[str, Any]] = {
    "munich": {"name": "Munich", "country": "DE", "lat": 48.1351, "lon": 11.5820},
    "london": {"name": "London", "country": "UK", "lat": 51.5072, "lon": -0.1276},
    "zurich": {"name": "Zurich", "country": "CH", "lat": 47.3769, "lon": 8.5417},
    "paris": {"name": "Paris", "country": "FR", "lat": 48.8566, "lon": 2.3522},
    "amsterdam": {"name": "Amsterdam", "country": "NL", "lat": 52.3676, "lon": 4.9041},
    "new york": {"name": "New York", "country": "US", "lat": 40.7128, "lon": -74.0060},
    "tokyo": {"name": "Tokyo", "country": "JP", "lat": 35.6762, "lon": 139.6503},
    "san francisco": {"name": "San Francisco", "country": "US", "lat": 37.7749, "lon": -122.4194},
}

MOCK_FLIGHTS: list[dict[str, Any]] = [
    {
        "flight_id": "FLT-1001",
        "origin": "Munich",
        "destination": "London",
        "carrier": "EuroAir",
        "cabin_class": "economy",
        "duration_hours": 2.0,
        "price_eur": 210.0,
    },
    {
        "flight_id": "FLT-1002",
        "origin": "Munich",
        "destination": "London",
        "carrier": "AlpineWings",
        "cabin_class": "business",
        "duration_hours": 2.0,
        "price_eur": 680.0,
    },
    {
        "flight_id": "FLT-1003",
        "origin": "Munich",
        "destination": "Zurich",
        "carrier": "AlpineWings",
        "cabin_class": "economy",
        "duration_hours": 1.0,
        "price_eur": 165.0,
    },
    {
        "flight_id": "FLT-1004",
        "origin": "Munich",
        "destination": "New York",
        "carrier": "TransAtlantic",
        "cabin_class": "economy",
        "duration_hours": 9.5,
        "price_eur": 690.0,
    },
    {
        "flight_id": "FLT-1005",
        "origin": "Munich",
        "destination": "New York",
        "carrier": "TransAtlantic",
        "cabin_class": "business",
        "duration_hours": 9.5,
        "price_eur": 2450.0,
    },
    {
        "flight_id": "FLT-1006",
        "origin": "London",
        "destination": "Paris",
        "carrier": "ChannelJet",
        "cabin_class": "economy",
        "duration_hours": 1.2,
        "price_eur": 140.0,
    },
    {
        "flight_id": "FLT-1007",
        "origin": "Munich",
        "destination": "Tokyo",
        "carrier": "PacificStar",
        "cabin_class": "premium_economy",
        "duration_hours": 12.5,
        "price_eur": 1320.0,
    },
]

MOCK_HOTELS: list[dict[str, Any]] = [
    {
        "hotel_id": "HTL-2001",
        "city": "London",
        "name": "Thames Business Inn",
        "nightly_rate_eur": 195.0,
        "rating": 4.4,
        "free_cancellation": True,
    },
    {
        "hotel_id": "HTL-2002",
        "city": "London",
        "name": "Mayfair Grand Palace",
        "nightly_rate_eur": 420.0,
        "rating": 4.9,
        "free_cancellation": False,
    },
    {
        "hotel_id": "HTL-2003",
        "city": "Zurich",
        "name": "Limmat Central Suites",
        "nightly_rate_eur": 235.0,
        "rating": 4.6,
        "free_cancellation": True,
    },
    {
        "hotel_id": "HTL-2004",
        "city": "New York",
        "name": "Midtown Tech Hotel",
        "nightly_rate_eur": 245.0,
        "rating": 4.5,
        "free_cancellation": True,
    },
    {
        "hotel_id": "HTL-2005",
        "city": "Paris",
        "name": "Seine Executive Residence",
        "nightly_rate_eur": 215.0,
        "rating": 4.5,
        "free_cancellation": True,
    },
    {
        "hotel_id": "HTL-2006",
        "city": "Tokyo",
        "name": "Shibuya Business Tower",
        "nightly_rate_eur": 185.0,
        "rating": 4.7,
        "free_cancellation": True,
    },
]

# Synthetic corporate travel & expense policy caps (EUR)
POLICY_LIMITS: dict[str, Any] = {
    "hotel_max_per_night_eur": 250.0,
    "meals_max_per_day_eur": 85.0,
    "ground_transport_max_eur": 120.0,
    "conference_max_eur": 1500.0,
    "business_class_min_flight_hours": 6.0,
    "disallowed_categories": {"gambling", "luxury_gifts", "personal_entertainment"},
}
