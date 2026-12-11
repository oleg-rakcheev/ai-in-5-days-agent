"""Pydantic schemas and constrained enums for tools and structured agent outputs."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class CabinClass(str, Enum):
    """Supported cabin classes in the synthetic corporate travel policy."""

    ECONOMY = "economy"
    PREMIUM_ECONOMY = "premium_economy"
    BUSINESS = "business"


class ExpenseCategory(str, Enum):
    """Allowed and policy-checked expense categories."""

    FLIGHT = "flight"
    HOTEL = "hotel"
    MEALS = "meals"
    GROUND_TRANSPORT = "ground_transport"
    CONFERENCE = "conference"
    # Explicitly modeled so policy guardrails can reject them deterministically
    GAMBLING = "gambling"
    LUXURY_GIFTS = "luxury_gifts"
    PERSONAL_ENTERTAINMENT = "personal_entertainment"


CurrencyCode = Literal["EUR", "USD", "GBP", "CHF", "JPY", "CAD", "AUD"]


class WeatherRequest(BaseModel):
    """Validated input for destination weather lookup."""

    city: str = Field(..., min_length=2, max_length=80, description="Destination city name.")
    days: int = Field(default=3, ge=1, le=7, description="Forecast horizon in days (1-7).")


class CurrencyConversionRequest(BaseModel):
    """Validated input for public FX currency conversion."""

    amount: float = Field(..., gt=0, le=1_000_000, description="Positive monetary amount.")
    from_currency: CurrencyCode = Field(..., description="ISO 4217 source currency code.")
    to_currency: CurrencyCode = Field(..., description="ISO 4217 target currency code.")


class FlightSearchRequest(BaseModel):
    """Validated input for mock flight search."""

    origin_city: str = Field(..., min_length=2, max_length=60)
    destination_city: str = Field(..., min_length=2, max_length=60)
    cabin_class: CabinClass = Field(default=CabinClass.ECONOMY)
    max_price_eur: float | None = Field(default=None, gt=0, le=20_000)


class HotelSearchRequest(BaseModel):
    """Validated input for mock hotel search."""

    city: str = Field(..., min_length=2, max_length=60)
    nights: int = Field(default=2, ge=1, le=30)
    max_nightly_rate_eur: float | None = Field(default=None, gt=0, le=2_000)


class ExpensePolicyCheckRequest(BaseModel):
    """Validated input for corporate travel expense policy checks."""

    category: ExpenseCategory
    amount_eur: float = Field(..., gt=0, le=100_000)
    nights: int = Field(default=1, ge=1, le=30)
    flight_duration_hours: float = Field(default=2.0, ge=0.5, le=24.0)
    cabin_class: CabinClass = Field(default=CabinClass.ECONOMY)


class TripBookingRequest(BaseModel):
    """Validated input for creating a mock trip booking."""

    traveler_name: str = Field(..., min_length=2, max_length=80)
    flight_id: str = Field(..., pattern=r"^FLT-\d{4}$")
    hotel_id: str = Field(..., pattern=r"^HTL-\d{4}$")
    nights: int = Field(..., ge=1, le=30)
    total_cost_eur: float = Field(..., gt=0, le=50_000)
    business_justification: str = Field(..., min_length=5, max_length=300)


class ExpenseReportRequest(BaseModel):
    """Validated input for submitting a synthetic expense report."""

    category: ExpenseCategory
    amount_eur: float = Field(..., gt=0, le=50_000)
    merchant: str = Field(..., min_length=2, max_length=100)
    trip_reference: str = Field(..., min_length=3, max_length=40)
    notes: str = Field(default="", max_length=300)

    @field_validator("merchant")
    @classmethod
    def strip_merchant(cls, value: str) -> str:
        return value.strip()


class StructuredItinerarySummary(BaseModel):
    """Structured response schema for trip plans and policy verdicts."""

    destination: str
    recommended_flight_id: str | None = None
    recommended_hotel_id: str | None = None
    estimated_total_eur: float = Field(ge=0)
    policy_compliant: bool
    requires_human_approval: bool
    summary: str
